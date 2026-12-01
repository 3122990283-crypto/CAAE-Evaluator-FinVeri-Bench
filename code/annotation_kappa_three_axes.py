"""Kappa calculators for the three double-annotation packages.

Usage:
  kappa_three_axes.py --axis penalty   # after both a1/a2 filled -> Cohen kappa per class (multi-label)
  kappa_three_axes.py --axis elements  # slot-level + derived-code kappa + article jaccard
  kappa_three_axes.py --axis provisions # per-field kappa
All report pooled + macro kappa, po/pe/PABAK, and per-class tables.
"""
from __future__ import annotations
from _root import raw, RAW_ROOT

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

D = Path(raw('annotation'))


def kappa2(a, b, c, d):
    n = a + b + c + d
    if not n:
        return None
    po = (a + d) / n
    pe = ((a + b) * (a + c) + (c + d) * (b + d)) / (n * n)
    k = None if pe == 1 else (po - pe) / (1 - pe)
    return {"n": n, "po": po, "pe": pe, "kappa": k, "pabak": 2 * po - 1}


def split_cell(cell: str) -> list:
    return [x.strip() for x in re.split(r"[；;,，]", cell or "") if x.strip()]


def slot_hit(cell: str) -> int:
    """Slot is 'filled' iff the annotator asserted something.

    NOTE: annotators routinely write "无（随定期报告披露）" / "不适用：…" / "无（无量化门槛）"
    — a bare equality test against "无" counted those parenthesised negations as HITS and
    manufactured one-sided disagreement (S1 18, S5 25, S6 16 cells, all spurious).
    A cell is a hit only when it does NOT start with a negation token.
    """
    s = re.sub(r"\s+", "", cell or "")
    if not s:
        return 0
    for neg in ("无（", "无(", "不适用", "无", "N/A", "NA"):
        if s.startswith(neg):
            return 0
    return 1


# ------------------------------------------------------------------ axis: penalty
def axis_penalty() -> None:
    def load(who):
        out = {}
        with open(D / f"penalty500_{who}.csv", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                out[r["manuscript_id"]] = set(split_cell(r["类别码(C1-C10,可多选分号隔开)"]))
        return out

    t1, t2 = load("a1"), load("a2")
    ids = sorted(set(t1) & set(t2))
    unfilled = sum(1 for i in ids if not t1[i] or not t2[i])
    print(f"items: {len(ids)}  (未填 {unfilled})")
    universe = sorted(set().union(*t1.values(), *t2.values()))
    per, pooled_cells = [], []
    for cls in universe:
        pairs = [(int(cls in t1[i]), int(cls in t2[i])) for i in ids]
        a = sum(1 for x, y in pairs if x and y)
        b = sum(1 for x, y in pairs if x and not y)
        c = sum(1 for x, y in pairs if not x and y)
        d = len(pairs) - a - b - c
        st = kappa2(a, b, c, d)
        per.append((cls, st))
        pooled_cells += pairs
    A = sum(1 for x, y in pooled_cells if x and y)
    B = sum(1 for x, y in pooled_cells if x and not y)
    C = sum(1 for x, y in pooled_cells if not x and y)
    Dn = len(pooled_cells) - A - B - C
    pooled = kappa2(A, B, C, Dn)
    defined = [s for _, s in per if s["kappa"] is not None]
    print(f"合并 κ = {(pooled['kappa'] if pooled['kappa'] is not None else float('nan')):.3f} (po={pooled['po']:.3f} pe={pooled['pe']:.3f} PABAK={pooled['pabak']:.3f})")
    print(f"宏平均 κ = {sum(s['kappa'] for s in defined)/len(defined):.3f}" if defined else "宏平均不可解")
    print("逐类:")
    for cls, s in sorted(per):
        k = "n/a" if s["kappa"] is None else f"{s['kappa']:.3f}"
        print(f"  {cls:5s} a={s['n'] and ''}{int(s['po']*s['n']) and ''}"
              f"po={s['po']:.3f} κ={k}")


# ------------------------------------------------------------------ axis: elements
def axis_elements() -> None:
    # S4 was split into 4 sub-slots (a1/a2 v3): the single "披露内容" slot was
    # definitionally too wide (any mention of disclosure hit -> zero variance,
    # kappa undefined). Kept as S4a..S4d.
    SLOTS = ["S1_确认与计量", "S2_时点与期间归属", "S3_审议程序",
             "S4a_披露事项与对象", "S4b_方法与关键假设",
             "S4c_金额与期间影响", "S4d_原因与风险提示",
             "S5_披露时限与起算点", "S6_量化门槛与强制性", "S7_变更与更正路径",
             "S8_中期适用口径", "S9_责任与中介", "S10_依据覆盖性"]

    def load(who):
        out = {}
        with open(D / f"elements150_{who}.csv", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                out[r["item_id"]] = r
        return out

    t1, t2 = load("a1"), load("a2")
    ids = sorted(set(t1) & set(t2))
    print(f"items: {len(ids)}")

    # slot-level binary kappa: slot non-无
    print("\n槽位（非'无'为命中）:")
    pooled_cells = []
    defined_slots = []
    for s in SLOTS:
        pairs = [(slot_hit(t1[i][s]), slot_hit(t2[i][s])) for i in ids]
        a = sum(1 for x, y in pairs if x and y)
        b = sum(1 for x, y in pairs if x and not y)
        c = sum(1 for x, y in pairs if not x and y)
        d = len(pairs) - a - b - c
        st = kappa2(a, b, c, d)
        k = "n/a" if st["kappa"] is None else f"{st['kappa']:.3f}"
        print(f"  {s:24s} a={a} b={b} c={c} d={d} κ={k}")
        pooled_cells += pairs
        if st["kappa"] is not None:
            defined_slots.append(st["kappa"])
    A = sum(1 for x, y in pooled_cells if x and y)
    B = sum(1 for x, y in pooled_cells if x and not y)
    C = sum(1 for x, y in pooled_cells if not x and y)
    Dn = len(pooled_cells) - A - B - C
    pooled = kappa2(A, B, C, Dn)
    print(f"  合并 κ = {(pooled['kappa'] if pooled['kappa'] is not None else float('nan')):.3f}")
    if defined_slots:
        print(f"  宏平均 κ = {sum(defined_slots)/len(defined_slots):.3f}"
              f"（可解槽位 {len(defined_slots)}/{len(SLOTS)}）")

    # board agreement
    bp = [(t1[i]["板块"].strip(), t2[i]["板块"].strip()) for i in ids
          if t1[i]["板块"].strip() and t2[i]["板块"].strip()]
    if bp:
        n = len(bp)
        agree = sum(1 for x, y in bp if x == y)
        print(f"\n板块: n={n} 一致 {agree}/{n}")

    # articles jaccard
    jac = []
    for i in ids:
        s1 = {x for x in split_cell(t1[i]["条款(语料键)"]) if "|" in x}
        s2 = {x for x in split_cell(t2[i]["条款(语料键)"]) if "|" in x}
        jac.append(len(s1 & s2) / len(s1 | s2) if s1 | s2 else 1.0)
    print(f"\n条款: 平均 Jaccard = {sum(jac)/len(jac):.3f}, 全同 {sum(1 for j in jac if j==1)}/{len(jac)}")


# ------------------------------------------------------------------ axis: provisions
def axis_provisions() -> None:
    def load(who):
        out = {}
        with open(D / f"provisions300_{who}.csv", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                out[(r["law_id"], r["article_no"])] = r
        return out

    t1, t2 = load("a1"), load("a2")
    ids = sorted(set(t1) & set(t2))
    print(f"items: {len(ids)}")

    # norm_type: nominal kappa
    pairs = [(t1[i]["norm_type (义务性/禁止性/授权性/定义性)"].strip(),
              t2[i]["norm_type (义务性/禁止性/授权性/定义性)"].strip()) for i in ids]
    filled = [(x, y) for x, y in pairs if x and y]
    if filled:
        n = len(filled)
        agree = sum(1 for x, y in filled if x == y)
        cx, cy = Counter(x for x, _ in filled), Counter(y for _, y in filled)
        pe = sum(cx[k] * cy[k] for k in set(cx) | set(cy)) / (n * n)
        print(f"norm_type: n={n} 一致 {agree}/{n}={agree/n:.3f} κ={(agree/n-pe)/(1-pe):.3f}")

    # subject_scope: per-label binary kappa over controlled vocab
    VOCAB = ["上市公司", "发行人", "董监高", "控股股东实控人", "中介机构", "投资者", "所有人", "不明确"]
    pooled_cells = []
    print("\nsubject_scope:")
    for v in VOCAB:
        p2 = [(int(v in split_cell(t1[i]["subject_scope (多选)"])),
               int(v in split_cell(t2[i]["subject_scope (多选)"]))) for i in ids]
        a = sum(1 for x, y in p2 if x and y)
        b = sum(1 for x, y in p2 if x and not y)
        c = sum(1 for x, y in p2 if not x and y)
        d = len(p2) - a - b - c
        st = kappa2(a, b, c, d)
        k = "n/a" if st["kappa"] is None else f"{st['kappa']:.3f}"
        print(f"  {v:10s} a={a} b={b} c={c} d={d} κ={k}")
        pooled_cells += p2
    A = sum(1 for x, y in pooled_cells if x and y)
    B = sum(1 for x, y in pooled_cells if x and not y)
    C = sum(1 for x, y in pooled_cells if not x and y)
    Dn = len(pooled_cells) - A - B - C
    pooled = kappa2(A, B, C, Dn)
    print(f"  合并 κ = {(pooled['kappa'] if pooled['kappa'] is not None else float('nan')):.3f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--axis", required=True, choices=("penalty", "elements", "provisions"))
    args = ap.parse_args()
    {"penalty": axis_penalty, "elements": axis_elements, "provisions": axis_provisions}[args.axis]()


if __name__ == "__main__":
    main()

