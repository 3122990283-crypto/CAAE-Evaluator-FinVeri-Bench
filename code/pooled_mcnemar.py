# -*- coding: utf-8 -*-
"""Pre-registered POOLED McNemar across systems (SFT x RAG) — public edition.

Per-family paired conjunctive H labels come from data/labels/item_h.csv
(criteria_v2 20261106 registry); only items with a non-empty released response
label enter the pairing, exactly as in the registered raw edition.

Usage: python code/pooled_mcnemar.py [--out PATH]
"""
import argparse
import json
import math

import _public as P

PAIRS = {
    "Qwen": ("resp_v2_finpair_v3", "resp_v2_finpairRAG_v3"),
    "Llama": ("eval_llamav3_norag", "eval_llamav3_rag"),
    "Nemo": ("C443_Nemo-v3", "ablC_Nemo_RAG"),
    "Gemma": ("C443_Gemma-v3", "ablC_Gemma_RAG"),
    "Yi": ("C443_Yi-v3", "ablC_Yi_RAG"),
    "Phi": ("C443_Phi-v3", "ablC_Phi_RAG"),
}
H = P.item_h()
MAIN = [i for i in P.risk_ids() if not i.startswith("F")]


def hv(batch):
    return {i: H[batch][i][0] for i in MAIN
            if i in H.get(batch, {}) and H[batch][i][2] == 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    args = ap.parse_args()
    B = C = 0
    per = {}
    for fam, (f0, f1) in PAIRS.items():
        h0, h1 = hv(f0), hv(f1)
        ids = sorted(set(h0) & set(h1))
        b = sum(1 for i in ids if h0[i] == 0 and h1[i] == 1)
        c = sum(1 for i in ids if h0[i] == 1 and h1[i] == 0)
        n = b + c
        p = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
        per[fam] = dict(n=len(ids), b=b, c=c, p=p,
                        delta=(sum(h1[i] - h0[i] for i in ids)) / len(ids) if ids else None)
        B += b
        C += c
        print(f"{fam:6s} n={len(ids):3d}  0->1:{b:2d} 1->0:{c:2d}  p={p:.4f}  "
              f"d={per[fam]['delta']:+.3f}" if ids else f"{fam}: no overlap")

    N = B + C
    p_pool = min(1.0, 2 * sum(math.comb(N, k) for k in range(min(B, C) + 1)) / 2 ** N) if N else 1.0
    signs = sum(1 for v in per.values() if v["b"] > v["c"])
    print(f"\nPOOLED over {len(per)} families: b={B} c={C} (discordant {N}) "
          f"p={p_pool:.6f}")
    print(f"direction consistency: {signs}/{len(per)} families b>c (positive)")
    report = {"per_family": per, "pooled_b": B, "pooled_c": C, "pooled_p": p_pool}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
    else:
        print(text)


if __name__ == '__main__':
    main()