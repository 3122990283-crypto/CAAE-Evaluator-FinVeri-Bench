# -*- coding: utf-8 -*-
"""Dump the disagreeing cells on elements slots S1/S4d/S5/S6/S2/S9."""
from _root import raw, RAW_ROOT
import csv, sys

D = raw('annotation')
SLOTS = sys.argv[1:] or ["S1_确认与计量", "S4d_原因与风险提示", "S5_披露时限与起算点"]

def load(who):
    out = {}
    with open(f"{D}\\elements150_{who}.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            out[r["item_id"]] = r
    return out

t1, t2 = load("a1"), load("a2")

for s in SLOTS:
    print(f"\n########## {s} ##########")
    n = 0
    for i in sorted(t1):
        v1 = t1[i][s].strip()
        v2 = t2[i][s].strip()
        h1 = v1 not in ("", "无", "不适用")
        h2 = v2 not in ("", "无", "不适用")
        if h1 == h2:
            continue
        n += 1
        if n > 8:
            print(f"  ... (共 {len([1 for i in t1 if (t1[i][s].strip() not in ('','无','不适用')) != (t2[i][s].strip() not in ('','无','不适用'))])} 条)")
            break
        who = "A1有/A2无" if h1 else "A1无/A2有"
        print(f"\n  [{i}] {who}  anchor={t1[i]['anchor']} {t1[i]['entity']}")
        print(f"    A1: {v1[:150]}")
        print(f"    A2: {v2[:150]}")
