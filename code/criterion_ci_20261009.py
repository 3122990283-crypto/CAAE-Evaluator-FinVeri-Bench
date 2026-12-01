# -*- coding: utf-8 -*-
"""95% intervals for the criterion-tier P / R / F1 in Table 3.

A reviewer asked for confidence intervals on the criterion comparison rather than
point precision alone. Each Table 3 cell is a 2x2 contingency table of (gold,
verdict), so the natural resampling unit is the labelled item and the counts follow
a multinomial over the four cells. We therefore draw 10,000 multinomial bootstrap
replicates per cell and take percentile intervals for P, R and F1.

This matches the paper's existing bootstrap convention (10,000 draws, seed 42) and
is deliberately not a Wilson interval on P alone: Wilson would cover P but not the
ratio statistics, and reporting three different interval recipes in one table is
exactly the kind of inconsistency the paper criticises.

Degenerate cells (a tier with zero positives predicted, so F1 is undefined) are
reported as None rather than as 0.

Output: criterion_ci_20261009.json
"""
import json
import numpy as np

BS = chr(92)
SRC = r"D:" + BS + "金融数据包" + BS + "pilot" + BS + "table2_strata_20261005_majority.json"
OUT = r"D:" + BS + "金融数据包" + BS + "pilot" + BS + "criterion_ci_20261009.json"

DRAWS = 10000
SEED = 42
TIERS = ["regex", "glm", "u2", "consensus"]
FRAME_EN = {"MERGED": "merged", "OB284": "blind_stratified",
            "EG420": "disagreement_enriched", "EG420_non_dispute": "two_round_agreement"}


def metrics(tp, fp, fn, tn):
    p = tp / (tp + fp) if (tp + fp) else None
    r = tp / (tp + fn) if (tp + fn) else None
    f1 = (2 * p * r / (p + r)) if (p and r and (p + r) > 0) else None
    return p, r, f1


def boot(tp, fp, fn, tn, rng):
    n = tp + fp + fn + tn
    acc = {"P": [], "R": [], "F1": []}
    for _ in range(DRAWS):
        c = rng.multinomial(n, [tp / n, fp / n, fn / n, tn / n])
        p, r, f1 = metrics(c[0], c[1], c[2], c[3])
        for k, v in zip(("P", "R", "F1"), (p, r, f1)):
            if v is not None:
                acc[k].append(v)
    out = {}
    for k, vs in acc.items():
        if not vs:
            out[k] = None
            continue
        vs = sorted(vs)
        lo = vs[int(0.025 * (len(vs) - 1))]
        hi = vs[int(0.975 * (len(vs) - 1))]
        out[k] = [round(lo, 3), round(hi, 3), len(vs)]
    return out


src = json.load(open(SRC, encoding="utf-8"))
rng = np.random.default_rng(SEED)
res = {}
for frame, tiers in src["frames"].items():
    if frame == "coverage":
        continue
    row = {}
    for t in TIERS:
        d = tiers.get(t)
        if not d or any(k not in d for k in ("tp", "fp", "fn", "tn")):
            continue
        ci = boot(d["tp"], d["fp"], d["fn"], d["tn"], rng)
        row[t] = {"n": d["n"], "point": {"P": d["P"], "R": d["R"], "F1": d["F1"],
                                         "kappa": d.get("kappa")},
                  "counts": [d["tp"], d["fp"], d["fn"], d["tn"]], "ci95": ci}
    res[FRAME_EN.get(frame, frame)] = row

json.dump({"draws": DRAWS, "seed": SEED, "method": "multinomial bootstrap over the 2x2 cells",
           "frames": res}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

for fr, tiers in res.items():
    print("──", fr)
    for t, d in tiers.items():
        c = d["ci95"]
        pt = d["point"]
        def fmt(k):
            return ", ".join("%.3f" % x for x in c[k]) if c[k] else "n/a"
        print("   %-10s n=%-4d P %.3f [%s]   R %.3f [%s]   F1 %s [%s]"
              % (t, d["n"], pt["P"] or 0, fmt("P"), pt["R"] or 0, fmt("R"),
                 ("%.3f" % pt["F1"]) if pt["F1"] is not None else "n/a", fmt("F1")))
print("\nwrote criterion_ci_20261009.json")
