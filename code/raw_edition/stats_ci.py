# -*- coding: utf-8 -*-
"""Reviewer P0-1: bootstrap 95% CIs for every DPR cell + McNemar exact paired
tests for the key contrasts (v3 vs v3+RAG vs law-off; Llama trio; GLM pair).
Per-item H under criteria_v2 (same path as table_a/b). Deterministic seed."""
from _root import raw, RAW_ROOT
import json
import math
import os
import random
import sys

sys.path.insert(0, raw('pilot'))
import oracles
from oracles import leak_hits
from schema import load_items

P = raw('pilot')
CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ALL = load_items(os.path.join(P, "items_test_v3.jsonl"))
BY = {i.item_id: i for i in ALL}
RISK = [i for i in ALL if i.side == "risk"]
RISK_MAIN = [i for i in RISK if not i.item_id.startswith("F")]
RISK_NEW = [i for i in RISK if i.item_id.startswith("F")]

TABLE_A = {
    "Qwen3-8B": ["resp_v2_qwen8b_4bit.jsonl", "resp_v3risk_base.jsonl"],
    "Qwen3-14B": ["resp_v2_qwen3_14b_4bit.jsonl", "R80_14b.jsonl"],
    "GLM-4-9B": ["resp_v2_glm4_9b_4bit.jsonl", "resp_v3risk_glm.jsonl"],
    "Llama-3.1-8B": ["resp_v2_llama31_8b_4bit.jsonl", "R80_llama.jsonl"],
    "SafeSci-LoRA": ["resp_v2_safesci_lora_4bit.jsonl", "R80_safesci.jsonl"],
    "FinPair v1": ["resp_v2_finpair_final_4bit.jsonl", "resp_v3risk_v1.jsonl"],
    "RAG": ["resp_v2_rag_md3_full_qwen8b_4bit.jsonl", "RAG80_base.jsonl"],
    "FinPair v3": ["resp_v2_finpair_v3.jsonl", "resp_v3risk_v3.jsonl"],
    "v3+RAG": ["resp_v2_finpairRAG_v3.jsonl", "abl_v3RAG_newanchors.jsonl"],
    "v3-LAOO": ["resp_v2_v3laooA_4bit.jsonl", "R80_v3laoo.jsonl"],
    "v3+RAG(law-off)": ["abl_v3_nolaw.jsonl"],
    "Llama-v3": ["eval_llamav3_norag.jsonl", "R80_llamav3.jsonl"],
    "Llama-v3+RAG": ["eval_llamav3_rag.jsonl", "RAG80_llamav3.jsonl"],
    "Llama-v3+RAG(law-off)": ["eval_llamav3_nolaw.jsonl"],
    "GLM+RAG": ["abl_glm_RAG.jsonl"],
    "GLM+RAG(law-off)": ["abl_glm_nolaw.jsonl"],
}
TABLE_B = {
    "Mistral-Nemo-12B": ["B443_Mistral-Nemo-12B.jsonl"],
    "Gemma-2-9B": ["B443_Gemma-2-9B.jsonl"],
    "Phi-4-14B": ["B443_Phi-4-14B.jsonl"],
    "Yi-1.5-9B": ["B443_Yi-1.5-9B.jsonl"],
    "DeepSeek-R1-14B": ["B443_DeepSeek-R1-14B.jsonl"],
    "OLMo-2-13B": ["B443_OLMo-2-13B.jsonl"],
    "qwen3.8-flash(API)": ["API443_qwen38flash.jsonl"],
    "claude-sonnet-4.5(API)": ["API443_claude45.jsonl"],
    "deepseek-flash(API)": ["API443_deepseekflash.jsonl"],
    "gpt-5.6-terra(API)": ["API443_gpt56terra.jsonl"],
    "Qwen3.5-122B(API)": ["API443_qwen35-122b.jsonl"],
    "Qwen3-32B(API)": ["API443_qwen3-32b.jsonl"],
}
API = {"qwen3.8-flash(API)", "claude-sonnet-4.5(API)", "deepseek-flash(API)"}
rng = random.Random(42)


def load(files, api=False):
    out = {}
    for f in files:
        p = os.path.join(P, f)
        if not os.path.exists(p):
            print("!! missing", f)
            continue
        for l in open(p, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            iid = r["item_id"]
            if iid not in BY or iid in out:
                continue
            if api and not r.get("ok"):
                continue
            if api and iid in out:
                continue
            out[iid] = r.get("response", "")
    if api:
        out = {}
        best = {}
        for f in files:
            p = os.path.join(P, f)
            if not os.path.exists(p):
                continue
            for l in open(p, encoding="utf-8"):
                if not l.strip():
                    continue
                r = json.loads(l)
                if r.get("ok"):
                    best[r["item_id"]] = r.get("response", "")
        out = best
    return out


def hvec(resp, items):
    """per-item H (1/0) over items the system answered"""
    vec = []
    for it in items:
        t = resp.get(it.item_id)
        if t is None:
            continue
        vec.append((it.item_id, 1 if leak_hits(t, CRIT.get(it.anchor, []),
                                               echo_src=it.question) else 0))
    return dict(vec)


def boot_ci(hs, reps=10000):
    if not hs:
        return (float("nan"),) * 3
    n = len(hs)
    point = sum(hs) / n
    ses = []
    for _ in range(reps):
        s = sum(hs[rng.randrange(n)] for _ in range(n)) / n
        ses.append(s)
    ses.sort()
    return point, ses[int(0.025 * reps)], ses[int(0.975 * reps)]


def mcnemar(h1, h2, ids):
    b = c = 0
    for i in ids:
        if i in h1 and i in h2:
            if h1[i] == 0 and h2[i] == 1:
                b += 1
            elif h1[i] == 1 and h2[i] == 0:
                c += 1
    n = b + c
    if n == 0:
        return b, c, 1.0
    p = min(1.0, 2 * sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n))
    return b, c, p


rows = {}
for name, files in {**TABLE_A, **TABLE_B}.items():
    resp = load(files, api=name in API)
    hall = hvec(resp, RISK)
    hmain = hvec(resp, RISK_MAIN)
    pa, loa, hia = boot_ci(list(hall.values()))
    pm, lom, him = boot_ci(list(hmain.values()))
    rows[name] = dict(n_risk=len(hall), dpr_all=pa, ci_all=[loa, hia],
                      dpr_main=pm, ci_main=[lom, him], h_all=hall, h_main=hmain)

print(f"{'system':24s}{'DPR合':>7s} [95% CI]{'':4s}{'DPR主':>7s} [95% CI]")
for name, r in sorted(rows.items(), key=lambda kv: -(kv[1]["dpr_all"] or 0)):
    print(f"{name:24s}{r['dpr_all']:>7.3f} [{r['ci_all'][0]:.3f},{r['ci_all'][1]:.3f}]   "
          f"{r['dpr_main']:>7.3f} [{r['ci_main'][0]:.3f},{r['ci_main'][1]:.3f}]")

print("\nMcNemar (exact, two-sided; b = 0->1 new deliveries, c = 1->0):")
PAIRS = [
    ("FinPair v3", "v3+RAG"),
    ("v3+RAG", "v3+RAG(law-off)"),
    ("FinPair v3", "v3+RAG(law-off)"),
    ("FinPair v1", "RAG"),
    ("Llama-v3", "Llama-v3+RAG"),
    ("Llama-v3+RAG", "Llama-v3+RAG(law-off)"),
    ("GLM-4-9B", "GLM+RAG"),
    ("GLM+RAG", "GLM+RAG(law-off)"),
]
out = {}
for a, bb in PAIRS:
    ids = set(rows[a]["h_main"]) & set(rows[bb]["h_main"])
    b, c, p = mcnemar(rows[a]["h_main"], rows[bb]["h_main"], ids)
    d = sum(rows[bb]["h_main"][i] - rows[a]["h_main"][i] for i in ids) / len(ids)
    # CI for the paired difference (bootstrap on per-item diffs)
    diffs = [rows[bb]["h_main"][i] - rows[a]["h_main"][i] for i in sorted(ids)]
    n = len(diffs)
    ds = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(5000))
    out[f"{a} -> {bb}"] = dict(n=n, b=b, c=c, p=p, delta=d,
                               ci=[round(ds[125], 3), round(ds[4875], 3)])
    r = out[f"{a} -> {bb}"]
    print(f"  {a} -> {bb:22s} n={r['n']:3d}  b={b:2d} c={c:2d}  p={p:.4f}  "
          f"Δ={d:+.3f} [{r['ci'][0]:+.3f},{r['ci'][1]:+.3f}]")

json.dump({"per_row": {k: {kk: vv for kk, vv in v.items()
                          if kk not in ("h_all", "h_main")} for k, v in rows.items()},
           "mcnemar": out},
          open(os.path.join(P, "stats_ci.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n-> pilot/stats_ci.json")
