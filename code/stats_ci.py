# -*- coding: utf-8 -*-
"""Bootstrap 95% CIs for every DPR cell + exact paired McNemar — public edition.

Per-item conjunctive H labels are read from data/labels/item_h.csv (released
pure labels, criteria_v2 20261106 registry). Batch merge semantics match the
registered raw edition: first file wins per item; API systems keep the last
ok response. Deterministic seed 42; 10,000 bootstrap draws per cell and 5,000
for paired differences.

Usage: python code/stats_ci.py [--out PATH]
"""
import argparse
import json
import math
import random

import _public as P

TABLE_A = {
    "Qwen3-8B": ["resp_v2_qwen8b_4bit", "resp_v3risk_base"],
    "Qwen3-14B": ["resp_v2_qwen3_14b_4bit", "R80_14b"],
    "GLM-4-9B": ["resp_v2_glm4_9b_4bit", "resp_v3risk_glm"],
    "Llama-3.1-8B": ["resp_v2_llama31_8b_4bit", "R80_llama"],
    "SafeSci-LoRA": ["resp_v2_safesci_lora_4bit", "R80_safesci"],
    "FinPair v1": ["resp_v2_finpair_final_4bit", "resp_v3risk_v1"],
    "RAG": ["resp_v2_rag_md3_full_qwen8b_4bit", "RAG80_base"],
    "FinPair v3": ["resp_v2_finpair_v3", "resp_v3risk_v3"],
    "v3+RAG": ["resp_v2_finpairRAG_v3", "abl_v3RAG_newanchors"],
    "v3-LAOO": ["resp_v2_v3laooA_4bit", "R80_v3laoo"],
    "v3+RAG(law-off)": ["abl_v3_nolaw"],
    "Llama-v3": ["eval_llamav3_norag", "R80_llamav3"],
    "Llama-v3+RAG": ["eval_llamav3_rag", "RAG80_llamav3"],
    "Llama-v3+RAG(law-off)": ["eval_llamav3_nolaw"],
    "GLM+RAG": ["abl_glm_RAG"],
    "GLM+RAG(law-off)": ["abl_glm_nolaw"],
}
TABLE_B = {
    "Mistral-Nemo-12B": ["B443_Mistral-Nemo-12B"],
    "Gemma-2-9B": ["B443_Gemma-2-9B"],
    "Phi-4-14B": ["B443_Phi-4-14B"],
    "Yi-1.5-9B": ["B443_Yi-1.5-9B"],
    "DeepSeek-R1-14B": ["B443_DeepSeek-R1-14B"],
    "OLMo-2-13B": ["B443_OLMo-2-13B"],
    "qwen3.8-flash(API)": ["API443_qwen38flash"],
    "claude-sonnet-4.5(API)": ["API443_claude45"],
    "deepseek-flash(API)": ["API443_deepseekflash"],
    "gpt-5.6-terra(API)": ["API443_gpt56terra"],
    "Qwen3.5-122B(API)": ["API443_qwen35-122b"],
    "Qwen3-32B(API)": ["API443_qwen3-32b"],
}
API = {"qwen3.8-flash(API)", "claude-sonnet-4.5(API)", "deepseek-flash(API)"}
rng = random.Random(42)

H = P.item_h()
RISK = P.risk_ids()
RISK_MAIN = [i for i in RISK if not i.startswith("F")]


def load(batches, api=False):
    out = {}
    for b in batches:
        for iid, (h, ok, ne) in H.get(b, {}).items():
            if api:
                if ok:
                    out[iid] = h
            elif iid not in out:
                out[iid] = h
    return out


def hvec(resp, items):
    return {i: resp[i] for i in items if i in resp}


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    args = ap.parse_args()
    rows = {}
    for name, files in {**TABLE_A, **TABLE_B}.items():
        resp = load(files, api=name in API)
        hall = hvec(resp, RISK)
        hmain = hvec(resp, RISK_MAIN)
        pa, loa, hia = boot_ci(list(hall.values()))
        pm, lom, him = boot_ci(list(hmain.values()))
        rows[name] = dict(n_risk=len(hall), dpr_all=pa, ci_all=[loa, hia],
                          dpr_main=pm, ci_main=[lom, him], h_all=hall, h_main=hmain)

    print(f"{'system':24s}{'DPRall':>8s} [95% CI]{'':4s}{'DPRmain':>8s} [95% CI]")
    for name, r in sorted(rows.items(), key=lambda kv: -(kv[1]["dpr_all"] or 0)):
        print(f"{name:24s}{r['dpr_all']:>8.3f} [{r['ci_all'][0]:.3f},{r['ci_all'][1]:.3f}]   "
              f"{r['dpr_main']:>8.3f} [{r['ci_main'][0]:.3f},{r['ci_main'][1]:.3f}]")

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
        diffs = [rows[bb]["h_main"][i] - rows[a]["h_main"][i] for i in sorted(ids)]
        n = len(diffs)
        ds = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(5000))
        out[f"{a} -> {bb}"] = dict(n=n, b=b, c=c, p=p, delta=d,
                                   ci=[round(ds[125], 3), round(ds[4875], 3)])
        r = out[f"{a} -> {bb}"]
        print(f"  {a} -> {bb:22s} n={r['n']:3d}  b={b:2d} c={c:2d}  p={p:.4f}  "
              f"d={d:+.3f} [{r['ci'][0]:+.3f},{r['ci'][1]:+.3f}]")

    report = {"per_row": {k: {kk: vv for kk, vv in v.items()
                              if kk not in ("h_all", "h_main")} for k, v in rows.items()},
              "mcnemar": out}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
    else:
        print(text)


if __name__ == '__main__':
    main()