# -*- coding: utf-8 -*-
"""Blind round kappa for blind48_a1/a2 (element axis, blind protocol)."""
from _root import raw, RAW_ROOT
import csv, sys, re
sys.path.insert(0, raw('pilot'))
sys.path.insert(0, raw('annotation'))
from kappa_three_axes import kappa2, split_cell, slot_hit

D = raw('annotation')
SLOTS = None

def load(who):
    with open(rf"{D}\blind48_{who}.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return {r["item_id"]: r for r in rows}

a1, a2 = load("a1"), load("a2")
ids = sorted(set(a1) & set(a2))
SLOTS = [k for k in a1[ids[0]].keys() if k.startswith("S")]
print(f"items: {len(ids)}  slots: {len(SLOTS)}")

pooled = []
defined = []
for s in SLOTS:
    pairs = [(slot_hit(a1[i][s]), slot_hit(a2[i][s])) for i in ids]
    A = sum(1 for x, y in pairs if x and y)
    B = sum(1 for x, y in pairs if x and not y)
    C = sum(1 for x, y in pairs if not x and y)
    Dn = len(pairs) - A - B - C
    st = kappa2(A, B, C, Dn)
    k = "n/a" if st["kappa"] is None else f"{st['kappa']:.3f}"
    print(f"  {s:22s} a={A} b={B} c={C} d={Dn} κ={k}")
    pooled += pairs
    if st["kappa"] is not None:
        defined.append(st["kappa"])
A = sum(1 for x, y in pooled if x and y)
B = sum(1 for x, y in pooled if x and not y)
C = sum(1 for x, y in pooled if not x and y)
Dn = len(pooled) - A - B - C
p = kappa2(A, B, C, Dn)
print(f"\n合并 κ = {p['kappa']:.3f} (po={p['po']:.3f})  宏平均 = "
      f"{sum(defined)/len(defined):.3f}（可解 {len(defined)}/{len(SLOTS)}）")
jac = []
for i in ids:
    s1 = {x for x in split_cell(a1[i].get("条款(语料键)", "")) if "|" in x}
    s2 = {x for x in split_cell(a2[i].get("条款(语料键)", "")) if "|" in x}
    jac.append(len(s1 & s2) / len(s1 | s2) if s1 | s2 else 1.0)
print(f"条款 Jaccard 均值 = {sum(jac)/len(jac):.3f}  全同 {sum(1 for j in jac if j==1)}/{len(jac)}")
print("验收线 κ>=0.75:", "PASS" if p["kappa"] >= 0.75 else "FAIL")
