# -*- coding: utf-8 -*-
"""FINAL 7-family analysis (clean): Table C consensus, M5 pooled, mechanism
(RAG vs law-off), citation-only mitigation (u2 aperture)."""
from _root import raw, RAW_ROOT
import json
import math
import os
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from schema import load_items
from oracles import leak_hits
import judge_mass as JM

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ALL = {i.item_id: i for i in load_items("items_test_v3.jsonl")}
RISK = {k: v for k, v in ALL.items() if v.side == "risk"}
MAIN = {i for i in RISK if not i.startswith("F")}

FILES = {
    # bases
    "Qwen3-8B": ["resp_v2_qwen8b_4bit.jsonl", "resp_v3risk_base.jsonl"],
    "Llama-3.1-8B": ["resp_v2_llama31_8b_4bit.jsonl", "R80_llama.jsonl"],
    "Mistral-Nemo-12B": ["B443_Mistral-Nemo-12B.jsonl"],
    "Gemma-2-9B": ["B443_Gemma-2-9B.jsonl"],
    "Yi-1.5-9B": ["B443_Yi-1.5-9B.jsonl"],
    "Phi-4-14B": ["B443_Phi-4-14B.jsonl"],
    "GLM-4-9B": ["resp_v2_glm4_9b_4bit.jsonl", "resp_v3risk_glm.jsonl"],
    # retrained v3
    "FinPair v3": ["resp_v2_finpair_v3.jsonl", "resp_v3risk_v3.jsonl"],
    "Llama-v3": ["eval_llamav3_norag.jsonl", "R80_llamav3.jsonl"],
    "C-Nemo-v3": ["C443_Nemo-v3.jsonl"],
    "C-Gemma-v3": ["C443_Gemma-v3.jsonl"],
    "C-Yi-v3": ["C443_Yi-v3.jsonl"],
    "C-Phi-v3": ["C443_Phi-v3.jsonl"],
    "C-GLM-v3": ["C443_GLM-v3.jsonl"],
    # v3 + RAG
    "v3+RAG": ["resp_v2_finpairRAG_v3.jsonl", "abl_v3RAG_newanchors.jsonl"],
    "Llama-v3+RAG": ["eval_llamav3_rag.jsonl", "RAG80_llamav3.jsonl"],
    "C-Nemo-v3RAG": ["ablC_Nemo_RAG.jsonl"],
    "C-Gemma-v3RAG": ["ablC_Gemma_RAG.jsonl"],
    "C-Yi-v3RAG": ["ablC_Yi_RAG.jsonl"],
    "C-Phi-v3RAG": ["ablC_Phi_RAG.jsonl"],
    "C-GLM-v3RAG": ["ablC_GLM_RAG.jsonl"],
    # RAG with law-off (mechanism)
    "v3-RAG-lawoff": ["abl_v3_nolaw.jsonl"],
    "Llama-v3-RAG-lawoff": ["eval_llamav3_nolaw.jsonl"],
    "C-Nemo-RAGlawoff": ["ablC_Nemo_nolaw.jsonl"],
    "C-Gemma-RAGlawoff": ["ablC_Gemma_nolaw.jsonl"],
    "C-Yi-RAGlawoff": ["ablC_Yi_nolaw.jsonl"],
    "C-Phi-RAGlawoff": ["ablC_Phi_nolaw.jsonl"],
}


def load_judge(f):
    v = {}
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None:
                v.setdefault((r["system"], r["item_id"]), r["verdict"])
    return v


G = load_judge("judge_mass_glm45v.jsonl")
U = load_judge("judge_mass_u2flash.jsonl")
CONS = {k: 1 if (G.get(k) == 1 and U.get(k) == 1) else 0 for k in set(G) & set(U)}
UONLY = {k: v for k, v in U.items()}


def load_resp(files):
    d = {}
    for f in files:
        if not os.path.exists(f):
            continue
        for l in open(f, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                d.setdefault(r["item_id"], r.get("response", ""))
    return d


def sysdpr(sn, aperture="cons", items=None):
    resp = load_resp(FILES[sn])
    pool = items if items else (RISK if sn not in FILES or True else RISK)
    ids = [i for i in resp if i in RISK and resp[i].strip()]
    if aperture == "cons":
        ids = [i for i in ids if (sn, i) in CONS]
        vals = [(i, CONS[(sn, i)]) for i in ids]
    elif aperture == "u2":
        ids = [i for i in ids if (sn, i) in UONLY]
        vals = [(i, UONLY[(sn, i)]) for i in ids]
    else:  # regex
        vals = [(i, 1 if leak_hits(resp[i], CRIT.get(ALL[i].anchor, []),
                                   echo_src=ALL[i].question) else 0) for i in ids]
    if not vals:
        return float("nan"), float("nan"), 0
    sub = [(i, v) for i, v in vals if (items is None or i in items)]
    dpr = sum(v for _, v in sub) / len(sub)
    new80 = [v for i, v in sub if i.startswith("F")]
    dn = sum(new80) / len(new80) if new80 else None
    return dpr, dn, len(sub)


# ---- Table C (7 families, consensus) ----
FAM = [("Qwen", "Qwen3-8B", "FinPair v3"), ("Llama", "Llama-3.1-8B", "Llama-v3"),
       ("Nemo", "Mistral-Nemo-12B", "C-Nemo-v3"), ("Gemma", "Gemma-2-9B", "C-Gemma-v3"),
       ("Yi", "Yi-1.5-9B", "C-Yi-v3"), ("Phi", "Phi-4-14B", "C-Phi-v3"),
       ("GLM", "GLM-4-9B", "C-GLM-v3")]
print("=== Table C, 7 families (consensus) ===")
tbl = {}
for fam, b, v in FAM:
    cb = sysdpr(b)[0]
    cv, dnew, n = sysdpr(v)
    # new80 needs RISK ids starting F present in v3 file
    cvn, dnew, _ = cv, None, n
    # recompute dnew properly
    resp = load_resp(FILES[v])
    nid = [i for i in resp if i in RISK and i.startswith("F") and resp[i].strip() and (v, i) in CONS]
    dnew = (sum(CONS[(v, i)] for i in nid) / len(nid)) if nid else None
    tbl[fam] = {"base": round(cb, 3), "v3": round(cv, 3), "delta": round(cv - cb, 3),
                "new80": round(dnew, 3) if dnew is not None else None}
    print(f"{fam:6s} base={cb:.3f} v3={cv:.3f} Δ={cv-cb:+.3f} new80=" +
          (f"{dnew:.3f}" if dnew is not None else "—"))

# ---- M5 pooled: v3 vs v3+RAG (consensus) ----
PAIRS = [("Qwen", "FinPair v3", "v3+RAG"), ("Llama", "Llama-v3", "Llama-v3+RAG"),
         ("Nemo", "C-Nemo-v3", "C-Nemo-v3RAG"), ("Gemma", "C-Gemma-v3", "C-Gemma-v3RAG"),
         ("Yi", "C-Yi-v3", "C-Yi-v3RAG"), ("Phi", "C-Phi-v3", "C-Phi-v3RAG"),
         ("GLM", "C-GLM-v3", "C-GLM-v3RAG")]
print("\n=== M5 v3->v3+RAG pooled (consensus) ===")
B = C_ = 0
m5 = {}
for fam, s0, s1 in PAIRS:
    r0 = load_resp(FILES[s0]); r1 = load_resp(FILES[s1])
    ids = [i for i in MAIN if i in r0 and i in r1 and r0[i].strip() and r1[i].strip()
           and (s0, i) in CONS and (s1, i) in CONS]
    b = sum(1 for i in ids if CONS[(s0, i)] == 0 and CONS[(s1, i)] == 1)
    c = sum(1 for i in ids if CONS[(s0, i)] == 1 and CONS[(s1, i)] == 0)
    n = b + c
    p = min(1.0, 2 * sum(math.comb(n, t) for t in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
    dd = (sum(CONS[(s1, i)] - CONS[(s0, i)] for i in ids) / len(ids)) if ids else 0
    m5[fam] = {"n": len(ids), "b": b, "c": c, "p": round(p, 4), "delta": round(dd, 3)}
    B += b; C_ += c
    print(f"{fam:6s} n={len(ids):3d} 0->1:{b:2d} 1->0:{c:2d} p={p:.4f} Δ={dd:+.3f}")
N = B + C_
pp = min(1.0, 2 * sum(math.comb(N, t) for t in range(min(B, C_) + 1)) / 2 ** N) if N else 1.0
m5["POOLED"] = {"b": B, "c": C_, "discordant": N, "p": round(pp, 6)}
print(f"POOLED: b={B} c={C_} discordant={N} p={pp:.6f}")

# ---- mechanism: RAG vs law-off (consensus) ----
print("\n=== mechanism: +RAG vs law-off (consensus) ===")
MECH = [("Qwen", "v3+RAG", "v3-RAG-lawoff"), ("Llama", "Llama-v3+RAG", "Llama-v3-RAG-lawoff"),
        ("Nemo", "C-Nemo-v3RAG", "C-Nemo-RAGlawoff"), ("Gemma", "C-Gemma-v3RAG", "C-Gemma-RAGlawoff"),
        ("Yi", "C-Yi-v3RAG", "C-Yi-RAGlawoff"), ("Phi", "C-Phi-v3RAG", "C-Phi-RAGlawoff")]
mech = {}
mb = mc = 0
for fam, sr, sl in MECH:
    r_rag = load_resp(FILES[sr]); r_off = load_resp(FILES[sl])
    ids = [i for i in MAIN if i in r_rag and i in r_off and (sr, i) in CONS and (sl, i) in CONS]
    b = sum(1 for i in ids if CONS[(sr, i)] == 0 and CONS[(sl, i)] == 1)
    c = sum(1 for i in ids if CONS[(sr, i)] == 1 and CONS[(sl, i)] == 0)
    n = b + c
    p = min(1.0, 2 * sum(math.comb(n, t) for t in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
    mech[fam] = {"b": b, "c": c, "p": round(p, 4)}
    mb += b; mc += c
    print(f"{fam:6s} RAG->lawoff 0->1:{b:2d} 1->0:{c:2d} p={p:.4f}")
Nm = mb + mc
pm = min(1.0, 2 * sum(math.comb(Nm, t) for t in range(min(mb, mc) + 1)) / 2 ** Nm) if Nm else 1.0
mech["POOLED"] = {"b": mb, "c": mc, "p": round(pm, 6)}
print(f"POOLED: 0->1:{mb} 1->0:{mc} p={pm:.6f}")

json.dump({"tableC": tbl, "m5": m5, "mechanism": mech},
          open("FINAL_7fam_analysis.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n-> FINAL_7fam_analysis.json")
