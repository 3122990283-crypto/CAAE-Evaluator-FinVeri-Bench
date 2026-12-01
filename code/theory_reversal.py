# -*- coding: utf-8 -*-
"""Statistically controlled reversal test for the criterion measurement model.

Items are not shared across systems inside a gold frame (the blind and extension
samples were drawn as distinct system-item pairs), so McNemar's paired test has no
power here. Instead, for every system pair inside a frame we run Fisher's exact
test twice: once on the human gold labels and once on the detector's labels, each
against that system's own gold-covered item count. A reversal then means the
criterion reports the opposite direction, and 'strong reversal' means both
directions are individually significant.

Writes theory_reversal_20261004.{json,txt}.
"""
from _root import raw, RAW_ROOT
import contextlib
import io
import itertools
import json
import os
import sys
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, raw('pilot'))
with contextlib.redirect_stdout(io.StringIO()):
    import importlib
    GOLD_MODULE = os.environ.get("GOLD_MODULE", "table2_strata_20261004")
    T = importlib.import_module(GOLD_MODULE)                       # noqa: E402
from scipy.stats import fisher_exact                   # noqa: E402

_SUF = "" if GOLD_MODULE.endswith("20261004") else "_majority"
gold, frame = T.gold, T.frame
DET = {"regex": T.machine_oracle, "glm": T.G, "u2": T.U, "consensus": T.CONS}
FRAMES = {"OB284": [k for k in gold if frame[k] == "OB284"],
          "EG420": [k for k in gold if frame[k] == "EG420"]}
MIN_N = 6


def fmt(x):
    return "-" if x is None else "%.3f" % x

# how many item ids are shared between systems inside a frame (paired-design check)
by_frame_sys_items = defaultdict(lambda: defaultdict(set))
for k in gold:
    by_frame_sys_items[frame[k]][k[0]].add(k[1])
shared = {}
for fr, d in by_frame_sys_items.items():
    tot = []
    for a, b in itertools.combinations(sorted(d), 2):
        tot.append(len(d[a] & d[b]))
    shared[fr] = {"pairs": len(tot), "max_shared": max(tot) if tot else 0,
                  "pairs_ge_6": sum(1 for x in tot if x >= 6)}

out = {"paired_design_check": shared}
for fr, keys in FRAMES.items():
    agg = defaultdict(list)
    for k in keys:
        agg[k[0]].append(k)
    for dname, pred in DET.items():
        stat = {}
        for s, ks in agg.items():
            kk = [k for k in ks if k in pred]
            if len(kk) < MIN_N:
                continue
            pos = sum(gold[k] for k in kk)
            D = sum(pred[k] for k in kk)
            stat[s] = {"n": len(kk), "gold_pos": pos, "pi": pos / len(kk),
                       "D": D / len(kk), "det_pos": D,
                       "Se": pos and sum(1 for k in kk if gold[k] == 1 and pred[k] == 1) / pos,
                       "Sp": (len(kk) - pos) and sum(
                           1 for k in kk if gold[k] == 0 and pred[k] == 0) / (len(kk) - pos)}
        rows = []
        for a, b in itertools.combinations(sorted(stat), 2):
            A, B = stat[a], stat[b]
            if A["pi"] == B["pi"]:
                continue
            pg = fisher_exact([[A["gold_pos"], A["n"] - A["gold_pos"]],
                               [B["gold_pos"], B["n"] - B["gold_pos"]]])[1]
            pd_ = fisher_exact([[A["det_pos"], A["n"] - A["det_pos"]],
                               [B["det_pos"], B["n"] - B["det_pos"]]])[1]
            sg = 1 if A["pi"] > B["pi"] else -1
            sd = 0 if A["D"] == B["D"] else (1 if A["D"] > B["D"] else -1)
            hi, lo = (a, b) if sg > 0 else (b, a)
            H, L_ = stat[hi], stat[lo]
            rows.append({"a": a, "b": b, "n_a": A["n"], "n_b": B["n"],
                         "pi_a": A["pi"], "pi_b": B["pi"], "D_a": A["D"], "D_b": B["D"],
                         "Se_a": A["Se"], "Se_b": B["Se"], "Sp_a": A["Sp"], "Sp_b": B["Sp"],
                         "gold_p": pg, "det_p": pd_, "gold_dir": sg, "det_dir": sd,
                         "hi": hi, "lo": lo, "pi_hi": H["pi"], "pi_lo": L_["pi"],
                         "D_hi": H["D"], "D_lo": L_["D"], "Sp_hi": H["Sp"], "Sp_lo": L_["Sp"],
                         "Se_hi": H["Se"], "Se_lo": L_["Se"], "n_hi": H["n"], "n_lo": L_["n"]})
        resolved = [r for r in rows if r["gold_p"] < 0.05]
        flip = [r for r in resolved if r["det_dir"] and r["det_dir"] != r["gold_dir"]]
        strong = [r for r in flip if r["det_p"] < 0.05]
        ties = [r for r in resolved if not r["det_dir"]]
        out.setdefault(fr, {})[dname] = {
            "systems": len(stat), "pairs": len(rows), "gold_resolved": len(resolved),
            "reversed": len(flip), "strong_reversed": len(strong),
            "detector_ties": len(ties),
            "gap_pairs": [[r["gold_dir"] * (r["pi_a"] - r["pi_b"]),
                           r["gold_dir"] * (r["D_a"] - r["D_b"]), r["gold_p"], r["det_p"]]
                          for r in resolved],
            "flips": [{"worse": r["hi"], "better": r["lo"],
                       "pi_worse": r["pi_hi"], "pi_better": r["pi_lo"],
                       "D_worse": r["D_hi"], "D_better": r["D_lo"],
                       "Se_worse": r["Se_hi"], "Se_better": r["Se_lo"],
                       "Sp_worse": r["Sp_hi"], "Sp_better": r["Sp_lo"],
                       "n_worse": r["n_hi"], "n_better": r["n_lo"],
                       "gold_p": r["gold_p"], "det_p": r["det_p"]}
                      for r in flip],
            "resolved_pairs_median_true_gap": (
                sorted(abs(r["pi_a"] - r["pi_b"]) for r in resolved)[len(resolved) // 2]
                if resolved else None),
            "resolved_pairs_median_obs_gap": (
                sorted(abs(r["D_a"] - r["D_b"]) for r in resolved)[len(resolved) // 2]
                if resolved else None),
        }

L = ["paired-design check (shared item ids between systems inside a frame):"]
for fr, s in shared.items():
    L.append("  %s: %d system pairs, max shared items %d, pairs with >=6 shared: %d" % (
        fr, s["pairs"], s["max_shared"], s["pairs_ge_6"]))
L.append("")
for fr in ("OB284", "EG420"):
    for d, r in out[fr].items():
        L.append("%s / %-9s systems=%d pairs=%3d gold-resolved=%3d reversed=%2d strong=%d "
                 "criterion-ties=%d  median true gap %s vs median observed gap %s" % (
                     fr, d, r["systems"], r["pairs"], r["gold_resolved"], r["reversed"],
                     r["strong_reversed"], r["detector_ties"],
                     fmt(r["resolved_pairs_median_true_gap"]),
                     fmt(r["resolved_pairs_median_obs_gap"])))
        for f in r["flips"][:6]:
            L.append("      gold: %s (%.3f, n=%d) > %s (%.3f, n=%d) p=%.4f | criterion: %.3f "
                     "vs %.3f p=%.4f ; Sp %.3f vs %.3f, Se %.3f vs %.3f" % (
                         f["worse"], f["pi_worse"], f["n_worse"], f["better"], f["pi_better"],
                         f["n_better"], f["gold_p"], f["D_worse"], f["D_better"], f["det_p"],
                         f["Sp_worse"], f["Sp_better"], f["Se_worse"], f["Se_better"]))
txt = "\n".join(L)
json.dump(out, open("theory_reversal_20261004%s.json" % _SUF, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1, default=float)
open("theory_reversal_20261004%s.txt" % _SUF, "w", encoding="utf-8").write(txt)
print(txt)
