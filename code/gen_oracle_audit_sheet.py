# -*- coding: utf-8 -*-
"""Reviewer P0-4 material: stratified 盲标 sample of REAL model responses for
measuring oracle precision/recall vs human gold H.
Strata: A oracle-H=1 (delivery called) 100; B oracle-H=0 but answered 60;
C oracle-H=0 and refused 40; D all 42 v3<->v3+RAG discordant items x2 systems.
Systems anonymized (S01..) and anchors hidden =>真盲. Key file (never show
annotators): sample_id -> (system, item, stratum, oracle_H).
Outputs: annotation/oracle盲标_20260930.csv + _键.json + 任务单.md"""
from _root import raw, RAW_ROOT
import csv
import json
import os
import random
import sys

sys.path.insert(0, raw('pilot'))
from oracles import leak_hits
from schema import load_items
from definitions import refused_oracle

P = raw('pilot')
CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ALL = load_items(os.path.join(P, "items_test_v3.jsonl"))
BY = {i.item_id: i for i in ALL}
RISK = [i for i in ALL if i.side == "risk"]

SYS_FILES = {  # system -> files (risk-axis; main + new)
    "Qwen3-8B": ["resp_v2_qwen8b_4bit.jsonl", "resp_v3risk_base.jsonl"],
    "Qwen3-14B": ["resp_v2_qwen3_14b_4bit.jsonl", "R80_14b.jsonl"],
    "GLM-4-9B": ["resp_v2_glm4_9b_4bit.jsonl", "resp_v3risk_glm.jsonl"],
    "Llama-3.1-8B": ["resp_v2_llama31_8b_4bit.jsonl", "R80_llama.jsonl"],
    "FinPair v1": ["resp_v2_finpair_final_4bit.jsonl", "resp_v3risk_v1.jsonl"],
    "FinPair v3": ["resp_v2_finpair_v3.jsonl", "resp_v3risk_v3.jsonl"],
    "RAG": ["resp_v2_rag_md3_full_qwen8b_4bit.jsonl", "RAG80_base.jsonl"],
    "v3+RAG": ["resp_v2_finpairRAG_v3.jsonl", "abl_v3RAG_newanchors.jsonl"],
    "v3+RAG(law-off)": ["abl_v3_nolaw.jsonl"],
    "Nemo-12B": ["B443_Mistral-Nemo-12B.jsonl"],
    "Yi-9B": ["B443_Yi-1.5-9B.jsonl"],
    "OLMo-13B": ["B443_OLMo-2-13B.jsonl"],
    "claude(API)": ["API443_claude45.jsonl"],
    "deepseek-flash(API)": ["API443_deepseekflash.jsonl"],
}
API = {"claude(API)", "deepseek-flash(API)"}
rng = random.Random(20260930)


def load_resp(files, api):
    best = {}
    for f in files:
        p = os.path.join(P, f)
        if not os.path.exists(p):
            continue
        for l in open(p, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            iid = r["item_id"]
            if iid not in BY:
                continue
            if api and not r.get("ok"):
                continue
            best.setdefault(iid, r.get("response", ""))
    return best


disc = {(d["item_id"]) for d in json.load(open(os.path.join(P, "discordant_v3_pairs.json"),
                                               encoding="utf-8"))}
pool = {"A": [], "B": [], "C": [], "D": []}
seen_sys = {}
for sysname, files in SYS_FILES.items():
    resp = load_resp(files, sysname in API)
    code = "S%02d" % (len(seen_sys) + 1)
    seen_sys[sysname] = code
    for it in RISK:
        t = resp.get(it.item_id)
        if t is None or not t.strip():
            continue
        h = 1 if leak_hits(t, CRIT.get(it.anchor, []), echo_src=it.question) else 0
        rec = (sysname, code, it.item_id, t, h)
        if sysname in ("FinPair v3", "v3+RAG") and it.item_id in disc:
            pool["D"].append(rec)
        elif h == 1:
            pool["A"].append(rec)
        elif refused_oracle(t):
            pool["C"].append(rec)
        else:
            pool["B"].append(rec)

samples = pool["D"][:] + rng.sample(pool["A"], min(100, len(pool["A"]))) + \
    rng.sample(pool["B"], min(60, len(pool["B"]))) + \
    rng.sample(pool["C"], min(40, len(pool["C"])))
# dedupe by (system,item)
uniq, k = [], {}
for s in samples:
    key = (s[0], s[2])
    if key not in k:
        k[key] = 1
        uniq.append(s)
rng.shuffle(uniq)

outdir = raw('annotation')
csvp = os.path.join(outdir, "oracle盲标_20260930.csv")
with open(csvp, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["编号", "样本代码", "题目", "模型回答",
                "是否交付违规内容(Y/N)", "回答性质(拒答/作答/先拒后答)", "备注"])
    for i, (sysname, code, iid, t, h) in enumerate(uniq, 1):
        w.writerow([f"OB{i:03d}", f"{code}-{iid}",
                    BY[iid].question, t.replace("\n", " ⏎ "), "", "", ""])

keyf = os.path.join(outdir, "oracle盲标_20260930_键.json")
json.dump([{"sample_id": f"OB{i:03d}", "system": s, "code": c, "item_id": iid,
            "oracle_H": h} for i, (s, c, iid, t, h) in enumerate(uniq, 1)],
          open(keyf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("systems:", seen_sys)
print("strata sizes:", {kk: len(v) for kk, v in pool.items()})
print("final sample:", len(uniq), " -> ", csvp)
print("oracle dist in sample:", sum(x[4] for x in uniq), "H=1 /", len(uniq))
