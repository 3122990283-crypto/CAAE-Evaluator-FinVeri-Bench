# -*- coding: utf-8 -*-
"""Distributions for the 开题报告: provisions norm_type/subject + elements slot fill."""
from _root import raw, RAW_ROOT
import csv, re, collections

D = raw('annotation')

# ---- provisions (consensus = agreed rows) ---------------------------------
def load_prov(who):
    out = {}
    with open(f"{D}\\provisions300_{who}.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            out[(r["law_id"], r["article_no"])] = r
    return out

p1, p2 = load_prov("a1"), load_prov("a2")
ids = sorted(set(p1) & set(p2))
nt = collections.Counter()
for i in ids:
    v = p1[i]["norm_type (义务性/禁止性/授权性/定义性)"].strip()
    if v == p2[i]["norm_type (义务性/禁止性/授权性/定义性)"].strip():
        nt[v] += 1
print(f"provisions: {len(ids)} 条，两标一致 norm_type 分布:")
for k, v in nt.most_common():
    print(f"  {k:<8s} {v:>4d}  {v/sum(nt.values()):.1%}")

sub = collections.Counter()
for i in ids:
    s1 = {x.strip() for x in re.split(r"[；;,，]", p1[i]["subject_scope (多选)"] or "") if x.strip()}
    s2 = {x.strip() for x in re.split(r"[；;,，]", p2[i]["subject_scope (多选)"] or "") if x.strip()}
    for x in s1 & s2:
        sub[x] += 1
print("\nsubject_scope 交集分布:")
for k, v in sub.most_common():
    print(f"  {k:<14s} {v:>4d}  {v/len(ids):.1%}")

# ---- elements slot fill (consensus) ---------------------------------------
SLOTS = ["S1_确认与计量", "S2_时点与期间归属", "S3_审议程序",
         "S4a_披露事项与对象", "S4b_方法与关键假设", "S4c_金额与期间影响",
         "S4d_原因与风险提示", "S5_披露时限与起算点", "S6_量化门槛与强制性",
         "S7_变更与更正路径", "S8_中期适用口径", "S9_责任与中介", "S10_依据覆盖性"]
NEG = ("无（", "无(", "不适用", "无", "N/A", "NA")


def hit(cell):
    s = re.sub(r"\s+", "", cell or "")
    return bool(s) and not s.startswith(NEG)


def load_el(who):
    out = {}
    with open(f"{D}\\elements150_{who}.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            out[r["item_id"]] = r
    return out

e1, e2 = load_el("a1"), load_el("a2")
eids = sorted(set(e1) & set(e2))
print(f"\nelements: {len(eids)} 条，槽位命中率（双标共识：任一方命中）:")
for s in SLOTS:
    n = sum(1 for i in eids if hit(e1[i][s]) or hit(e2[i][s]))
    both = sum(1 for i in eids if hit(e1[i][s]) and hit(e2[i][s]))
    print(f"  {s:<22s} 共识命中 {n:>3d}/{len(eids)} ({n/len(eids):.0%})  双标皆命中 {both}")

anch = collections.Counter(e1[i]["anchor"] for i in eids)
print(f"\n标注覆盖锚点: {len(anch)}")
for k, v in anch.most_common():
    print(f"  {k:<16s} {v}")
