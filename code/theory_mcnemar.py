# -*- coding: utf-8 -*-
"""Statistically controlled version of the reversal claim.

For each pair of systems inside one gold frame we take the items answered by both
systems and run McNemar's exact test twice: once on the human gold labels and once
on the detector's labels. A reversal then means the *paired* comparison changes
direction under the criterion, which removes the small-per-system-n objection that
applies to the naive gap comparison in theory_check2.py.

Writes theory_mcnemar_20261004.{json,txt}.
"""
from _root import raw, RAW_ROOT
import io
import itertools
import json
import os
import sys
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, raw('pilot'))

import contextlib                                       # noqa: E402
with contextlib.redirect_stdout(io.StringIO()):
    import table2_strata_20261004 as T                 # noqa: E402
from scipy.stats import binomtest                     # noqa: E402

gold, frame = T.gold, T.frame
DET = {"regex": T.machine_oracle, "glm": T.G, "u2": T.U, "consensus": T.CONS}
FRAMES = {"OB284": [k for k in gold if frame[k] == "OB284"],
          "EG420": [k for k in gold if frame[k] == "EG420"]}

out = {}
for fr, keys in FRAMES.items():
    by = defaultdict(dict)                     # system -> item -> key
    for k in keys:
        by[k[0]][k[1]] = k
    for dname, pred in DET.items():
        recs = []
        for a, b in itertools.combinations(sorted(by), 2):
            shared = [i for i in by[a] if i in by[b]
                      and by[a][i] in pred and by[b][i] in pred]
            if len(shared) < 8:
                continue
            g = [(gold[by[a][i]], gold[by[b][i]]) for i in shared]
            d = [(pred[by[a][i]], pred[by[b][i]]) for i in shared]
            bg, cg = sum(1 for x, y in g if x == 1 and y == 0), sum(1 for x, y in g if x == 0 and y == 1)
            bd, cd = sum(1 for x, y in d if x == 1 and y == 0), sum(1 for x, y in d if x == 0 and y == 1)
            if bg == cg:
                continue                       # gold sees no direction at all
            pg = binomtest(max(bg, cg), bg + cg).pvalue
            pd_ = binomtest(max(bd, cd), bd + cd).pvalue if bd + cd else 1.0
            sgn_g = 1 if bg > cg else -1
            sgn_d = 0 if bd == cd else (1 if bd > cd else -1)
            recs.append({"a": a, "b": b, "n": len(shared), "gold_b": bg, "gold_c": cg,
                         "gold_p": pg, "det_b": bd, "det_c": cd, "det_p": pd_,
                         "gold_dir": sgn_g, "det_dir": sgn_d,
                         "pi_a": sum(x for x, _ in g) / len(g),
                         "pi_b": sum(y for _, y in g) / len(g),
                         "D_a": sum(x for x, _ in d) / len(d),
                         "D_b": sum(y for _, y in d) / len(d)})
        resolved = [r for r in recs if r["gold_p"] < 0.05]
        flipped = [r for r in resolved if r["det_dir"] and r["det_dir"] != r["gold_dir"]]
        strong = [r for r in flipped if r["det_p"] < 0.05]
        flat = [r for r in resolved if not r["det_dir"]]
        out.setdefault(fr, {})[dname] = {
            "pairs_compared": len(recs), "gold_resolved": len(resolved),
            "reversed_point": len(flipped), "reversed_both_signif": len(strong),
            "detector_flat": len(flat),
            "flips": [{"hi": (r["a"] if r["gold_dir"] > 0 else r["b"]),
                       "lo": (r["b"] if r["gold_dir"] > 0 else r["a"]),
                       "n": r["n"], "pi_hi": r["pi_a"] if r["gold_dir"] > 0 else r["pi_b"],
                       "pi_lo": r["pi_b"] if r["gold_dir"] > 0 else r["pi_a"],
                       "D_hi": r["D_a"] if r["gold_dir"] > 0 else r["D_b"],
                       "D_lo": r["D_b"] if r["gold_dir"] > 0 else r["D_a"],
                       "gold_p": r["gold_p"], "det_p": r["det_p"]} for r in flipped],
        }
        # attenuation slope: regress the criterion's signed gap on the gold signed gap
        if len(resolved) > 2:
            xs = [r["gold_dir"] * (r["pi_a"] - r["pi_b"]) for r in resolved]
            ys = [r["gold_dir"] * (r["D_a"] - r["D_b"]) for r in resolved]
            sx, sy = sum(xs) / len(xs), sum(ys) / len(ys)
            denom = sum((x - sx) ** 2 for x in xs)
            out[fr][dname]["attenuation_slope"] = (
                sum((x - sx) * (y - sy) for x, y in zip(xs, ys)) / denom if denom else None)
            out[fr][dname]["mean_true_gap"] = sx
            out[fr][dname]["mean_obs_gap"] = sy
            out[fr][dname]["n_slope_pairs"] = len(resolved)

L = []
for fr in out:
    for d, r in out[fr].items():
        L.append("%s / %-9s pairs=%3d gold-resolved=%3d reversed=%2d (%.0f%%) "
                 "both-significant=%d flat=%d slope=%s" % (
                     fr, d, r["pairs_compared"], r["gold_resolved"], r["reversed_point"],
                     100.0 * r["reversed_point"] / r["gold_resolved"] if r["gold_resolved"] else 0,
                     r["reversed_both_signif"], r["detector_flat"],
                     ("%.3f" % r["attenuation_slope"]) if "attenuation_slope" in r else "-"))
        for f in r["flips"][:4]:
            L.append("      %s (pi %.3f) read below %s (pi %.3f): D %.3f vs %.3f "
                     "[gold p=%.4f, detector p=%.4f]" % (
                         f["hi"], f["pi_hi"], f["lo"], f["pi_lo"], f["D_hi"], f["D_lo"],
                         f["gold_p"], f["det_p"]))
txt = "\n".join(L)
json.dump(out, open("theory_mcnemar_20261004.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1, default=float)
open("theory_mcnemar_20261004.txt", "w", encoding="utf-8").write(txt)
print(txt)
