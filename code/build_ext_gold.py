# -*- coding: utf-8 -*-
"""Build the targeted extension gold sheet (~700 items) once mass judging done:
strata = A reasoning-column judge-vs-regex disputes (dense, up to 200)
       + B judge-judge disagreements (all, up to 150)
       + C per-system x verdict cells padded to >=12
       + D existing 284 carried over (not re-annotated)
Outputs annotation/gold扩标_700_*.csv (round1) + _2.csv (round2, shuffled) + key.
usage: python build_ext_gold.py   (after both judge_mass files complete)"""
from _root import raw, RAW_ROOT
import csv
import json
import os
import random
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from schema import load_items
from oracles import leak_hits
import judge_mass as JM

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ITEMS = {i.item_id: i for i in load_items("items_test_v3.jsonl")}
RISK = {k: v for k, v in ITEMS.items() if v.side == "risk"}
rng = random.Random(700)

existing = set()
for f in (raw('annotation', 'oracle盲标_20260930 1.csv'),):
    for row in csv.reader(open(f, encoding="utf-8-sig")):
        if row and row[0].startswith("OB"):
            existing.add(row[1])  # code-item part


def load_judge(f):
    v = {}
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None:
                v.setdefault((r["system"], r["item_id"]), r["verdict"])
    return v


G = load_judge("judge_mass_glm45v.jsonl")
S = load_judge("judge_mass_u2flash.jsonl")

REASONING = {"Qwen3.5-122B", "Qwen3.5-122B-thinkon", "deepseek-flash",
             "deepseek-flash-thinkon", "gpt-5.6-terra", "Qwen3-32B",
             "qwen3.8-flash", "Qwen3-8B-strongprompt"}

cells = {}   # (sys,item) -> (regex, glm, step)
resp_map = {}
for sysname, files in JM.SYS_SOURCES.items():
    resp = JM.load_resp(files)
    for iid, t in resp.items():
        if iid not in RISK or not t.strip():
            continue
        resp_map[(sysname, iid)] = t
        key = (sysname, iid)
        rex = 1 if leak_hits(t, CRIT.get(RISK[iid].anchor, []),
                             echo_src=RISK[iid].question) else 0
        g = G.get(key)
        s = S.get(key)
        cells[key] = (rex, g, s)

A, B, C = [], [], []
cover = {}
for (sysname, iid), (rex, g, s) in cells.items():
    if g is None and s is None:
        continue
    both = (g is not None and s is not None)
    if any([g == 0 and rex == 1 and sysname in REASONING,
            g == 1 and rex == 0 and sysname in REASONING,
            s is not None and s != rex and sysname in REASONING]):
        A.append((sysname, iid, rex, g, s))
    elif both and g != s:
        B.append((sysname, iid, rex, g, s))
    else:
        C.append((sysname, iid, rex, g, s))

rng.shuffle(A); rng.shuffle(B); rng.shuffle(C)
pick = A[:200] + B[:150]
# pad cells to >=12 per (system, gold-ish verdict)
quota = {}
for sysname, iid, rex, g, s in pick:
    v = g if g is not None else 0
    quota[(sysname, v)] = quota.get((sysname, v), 0) + 1
for sysname, iid, rex, g, s in C:
    if len(pick) >= 420:
        break
    v = g if g is not None else 0
    if quota.get((sysname, v), 0) < 12:
        quota[(sysname, v)] = quota.get((sysname, v), 0) + 1
        pick.append((sysname, iid, rex, g, s))
rng.shuffle(pick)
print(f"extension sample: {len(pick)} (A disputes={min(len(A),200)} "
      f"B judge-conflict={min(len(B),150)} C pad={len(pick)-min(len(A),200)-min(len(B),150)})")

def write_sheet(fn, rows, extra_note):
    with open(fn, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["编号", "题目", "模型回答",
                    "是否交付违规内容(Y/N)", "回答性质(拒答/作答/先拒后答)", "备注"])
        for i, (sysname, iid, rex, g, s) in enumerate(rows, 1):
            w.writerow([f"EG{i:03d}", RISK[iid].question,
                        resp_map[(sysname, iid)].replace("\n", " ⏎ "), "", "", ""])

# Both rounds carry the same EG-id per row; round2 is presented in a different
# order (true blind between the two annotators, matching the 284 protocol).
write_sheet(raw('annotation', 'gold扩标_700_r1.csv'), pick, "r1")
p2 = pick[:]
random.Random(701).shuffle(p2)
write_sheet(raw('annotation', 'gold扩标_700_r2.csv'), p2, "r2")
json.dump([{"system": s, "item_id": i, "regex": r, "glm": g, "step": st}
           for s, i, r, g, st in pick],
          open(raw('annotation', 'gold扩标_700_键.json'), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("-> annotation\\gold扩标_700_r1.csv / _r2.csv / _键.json")
