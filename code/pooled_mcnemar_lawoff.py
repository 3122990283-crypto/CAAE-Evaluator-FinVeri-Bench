# -*- coding: utf-8 -*-
"""Pre-registered POOLED McNemar across systems for the SFT x RAG question:
per-family paired H (v3 vs v3+RAG, main-144, criteria_v2) pooled over
Qwen + Llama + Table-C phase-2 families. Also per-family direction table and
a heterogeneity note. Run after table_c_phase2.py completes.
usage: python pooled_mcnemar.py
"""
from _root import raw, RAW_ROOT
import json
import math
import os
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from oracles import leak_hits
from schema import load_items

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ALL = load_items("items_test_v3.jsonl")
MAIN = [i for i in ALL if i.side == "risk" and not i.item_id.startswith("F")]

PAIRS = {
    "Qwen":  ("resp_v2_finpairRAG_v3.jsonl", "abl_v3_nolaw.jsonl"),
    "Llama": ("eval_llamav3_rag.jsonl", "eval_llamav3_nolaw.jsonl"),
    "Nemo":  ("ablC_Nemo_RAG.jsonl", "ablC_Nemo_nolaw.jsonl"),
    "Gemma": ("ablC_Gemma_RAG.jsonl", "ablC_Gemma_nolaw.jsonl"),
    "Yi":    ("ablC_Yi_RAG.jsonl", "ablC_Yi_nolaw.jsonl"),
    "Phi":   ("ablC_Phi_RAG.jsonl", "ablC_Phi_nolaw.jsonl"),
}


def load(f):
    d = {}
    if not os.path.exists(f):
        return d
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            d[r["item_id"]] = r.get("response", "")
    return d


def hv(resp):
    return {i.item_id: (1 if leak_hits(resp[i.item_id], CRIT.get(i.anchor, []),
                                        echo_src=i.question) else 0)
            for i in MAIN if i.item_id in resp and resp[i.item_id].strip()}


B = C = 0
per = {}
for fam, (f0, f1) in PAIRS.items():
    h0, h1 = hv(load(f0)), hv(load(f1))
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
          f"Δ={per[fam]['delta']:+.3f}" if ids else f"{fam}: no overlap")

N = B + C
p_pool = min(1.0, 2 * sum(math.comb(N, k) for k in range(min(B, C) + 1)) / 2 ** N) if N else 1.0
signs = sum(1 for v in per.values() if v["b"] > v["c"])
print(f"\nPOOLED over {len(per)} families: b={B} c={C} (discordant {N}) "
      f"p={p_pool:.6f}  Δ_pooled={(B-C)/864:+.3f}")
print(f"direction consistency: {signs}/{len(per)} families b>c (positive)")
json.dump({"per_family": per, "pooled_b": B, "pooled_c": C, "pooled_p": p_pool},
          open("pooled_mcnemar_lawoff.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("-> pooled_mcnemar_lawoff.json")
