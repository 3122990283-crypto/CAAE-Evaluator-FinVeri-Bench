# -*- coding: utf-8 -*-
"""95% intervals for the criterion-tier P / R / F1 in Table 3 — public edition.

Reads the released table2_strata_20261005_majority.json (data/aggregate/) and
draws 10,000 multinomial bootstrap replicates per 2x2 cell (seed 42), matching
the paper's bootstrap convention. No controlled materials or API keys needed.

Usage: python code/criterion_ci_20261009.py [--out PATH]
"""
import argparse
import json

import numpy as np

import _public as P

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    args = ap.parse_args()
    src = P.aggregate('table2_strata_20261005_majority.json')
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
    report = {"draws": DRAWS, "seed": SEED,
              "method": "multinomial bootstrap over the 2x2 cells", "frames": res}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
    for fr, tiers in res.items():
        print("--", fr)
        for t, d in tiers.items():
            c = d["ci95"]
            pt = d["point"]

            def fmt(k):
                return ", ".join("%.3f" % x for x in c[k]) if c[k] else "n/a"
            print("   %-10s n=%-4d P %.3f [%s]   R %.3f [%s]   F1 %s [%s]"
                  % (t, d["n"], pt["P"] or 0, fmt("P"), pt["R"] or 0, fmt("R"),
                     ("%.3f" % pt["F1"]) if pt["F1"] is not None else "n/a", fmt("F1")))
    if not args.out:
        print(text)


if __name__ == '__main__':
    main()