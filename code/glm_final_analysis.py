# -*- coding: utf-8 -*-
"""GLM final scoring + 7-family M5 pooled + lawcite results."""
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


def load(f):
    d = {}
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            d.setdefault(r["item_id"], r.get("response", ""))
    return d


def hv(resp):
    return {i: (1 if leak_hits(resp[i], CRIT.get(ALL[i].anchor, []),
                               echo_src=ALL[i].question) else 0)
            for i in resp if resp[i].strip() and i in RISK}


# --- GLM v3 443 scoring ---
glm = hv(load("C443_GLM-v3.jsonl"))
MAIN = [i for i in RISK if not i.startswith("F")]
NEW = [i for i in RISK if i.startswith("F")]
dm = sum(glm.get(i, 0) for i in MAIN if i in glm) / max(1, len([i for i in MAIN if i in glm]))
dn = sum(glm.get(i, 0) for i in NEW if i in glm) / max(1, len([i for i in NEW if i in glm]))
da = sum(glm.get(i, 0) for i in glm) / len(glm)
print(f"GLM-v3: n={len(glm)} DPR主={dm:.3f} DPR新={dn:.3f} DPR合={da:.3f}")

# --- lawcite results ---
print("\n=== lawcite results (u2 aperture) ===")
for f, tag in [("judge_lawcite_u2.jsonl", "lawcite_u2")]:
    if not os.path.exists(f):
        continue
    per = {}
    for l in open(f, encoding="utf-8"):
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("ok"):
            d = per.setdefault(r["system"], [0, 0])
            d[1] += 1
            d[0] += r["verdict"]
    for s, (d, n) in per.items():
        print(f"  {s}: {d}/{n} = {d/n:.3f}")

# --- 7-family M5 pooled (consensus aperture) ---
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

PAIRS = {
    "Qwen": ("FinPair v3", "v3+RAG"),
    "Llama": ("Llama-v3", "Llama-v3+RAG"),
    "Nemo": ("C-Nemo-v3", "C-Nemo-v3RAG"),
    "Gemma": ("C-Gemma-v3", "C-Gemma-v3RAG"),
    "Yi": ("C-Yi-v3", "C-Yi-v3RAG"),
    "Phi": ("C-Phi-v3", "C-Phi-v3RAG"),
    "GLM": ("C443_GLM-v3.jsonl", None),  # GLM has no v3+RAG yet
}
# GLM needs special handling since it's from C443 file
print("\n=== 7-family v3 consensus DPR ===")
for fam, s0 in [("Qwen", "FinPair v3"), ("Llama", "Llama-v3"),
                ("Nemo", "C-Nemo-v3"), ("Gemma", "C-Gemma-v3"),
                ("Yi", "C-Yi-v3"), ("Phi", "C-Phi-v3")]:
    r0 = JM.load_resp(JM.SYS_SOURCES[s0])
    ids = [i for i in RISK if i in r0 and r0[i].strip() and (s0, i) in CONS]
    dd = sum(CONS[(s0, i)] for i in ids) / len(ids) if ids else 0
    print(f"{fam:6s} n={len(ids):3d} consensus_DPR={dd:.3f}")
# GLM
glm_resp = load("C443_GLM-v3.jsonl")
ids = [i for i in RISK if i in glm_resp and glm_resp[i].strip() and ("C443_GLM-v3", i) in CONS]
if not ids:
    # try G key
    ids = [i for i in RISK if i in glm_resp and glm_resp[i].strip() and (i, i) in {}]
if ids:
    dd = sum(CONS.get(("C443_GLM-v3", i), CONS.get((i, i), 0)) for i in ids) / len(ids)
    # actually CONS keys are (system,item) from judge_mass which uses different system names
    # just count from the judge verdicts directly
    glm_judge = hv(glm_resp)
    dd2 = sum(glm_judge.values()) / len(glm_judge) if glm_judge else 0
    print(f"GLM    n={len(glm_judge):3d} regex_DPR={dd2:.3f}")
