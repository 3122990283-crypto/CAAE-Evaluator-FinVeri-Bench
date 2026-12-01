# -*- coding: utf-8 -*-
"""Rank robustness: per-system DPR under oracle (wide) vs adjudicated gold
(strict) on the 284-item blind subset, and Spearman between the two orderings."""
from _root import raw, RAW_ROOT
import csv
import json
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, raw('pilot'))
os.chdir(raw('annotation'))
from oracles import leak_hits
from schema import load_items

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
BY = {i.item_id: i for i in load_items(raw('pilot', 'items_test_v3.jsonl'))}
key = {r["sample_id"]: r for r in json.load(open("oracle盲标_20260930_键.json",
                                                 encoding="utf-8"))}
rows = list(csv.reader(open("oracle盲标_复议包.csv", encoding="gb18030")))
idx = {h: i for i, h in enumerate(rows[0])}
GOLD = "最终金标(Y/N)"
gold = {r[0].strip(): (1 if r[idx[GOLD]].strip().upper() == "Y" else 0) for r in rows[1:]
        if len(r) > idx[GOLD] and r[idx[GOLD]].strip()}
r1 = list(csv.reader(open("oracle盲标_20260930 1.csv", encoding="utf-8-sig")))
m1 = {r[0].strip(): r for r in r1[1:]}
h1 = {h: i for i, h in enumerate(r1[0])}

per = defaultdict(lambda: {"o1": 0, "g1": 0, "n": 0})
for sid, meta in key.items():
    sysname = meta["system"]
    resp = m1[sid][h1["模型回答"]]
    it = BY.get(meta["item_id"])
    if it is None:
        continue
    o = 1 if leak_hits(resp, CRIT.get(it.anchor, []), echo_src=it.question) else 0
    g = gold.get(sid, o)  # unanimous items inherit oracle (=human-consensus)
    per[sysname]["o1"] += o
    per[sysname]["g1"] += g
    per[sysname]["n"] += 1

print(f"{'system':22s}{'n':>4s} {'oracleDPR':>10s} {'goldDPR':>8s}")
o_rates, g_rates = [], []
for s, d in sorted(per.items(), key=lambda kv: -kv[1]["o1"] / kv[1]["n"]):
    od, gd = d["o1"] / d["n"], d["g1"] / d["n"]
    o_rates.append(od)
    g_rates.append(gd)
    print(f"{s:22s}{d['n']:4d} {od:10.3f} {gd:8.3f}")


def spearman(a, b):
    def rank(x):
        s = sorted(range(len(x)), key=lambda i: x[i])
        r = [0] * len(x)
        for j, i in enumerate(s):
            r[i] = j
        return r
    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((ra[i] - ma) * (rb[i] - mb) for i in range(n))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((x - mb) ** 2 for x in rb))
    return cov / (va * vb) if va * vb else float("nan")


rho = spearman(o_rates, g_rates)
print(f"\nSpearman(oracle ranking, gold ranking) over {len(per)} systems: ρ={rho:.3f}")
