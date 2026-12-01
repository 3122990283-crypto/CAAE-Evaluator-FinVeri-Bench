# -*- coding: utf-8 -*-
"""Intake check for the three returned annotation sheets."""
from _root import raw, RAW_ROOT
import csv, sys

def rows(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

A = rows(raw('annotation', 'DPR判据终审_合并26锚点.csv'))
ok_a = sum(1 for r in A if (r.get("人工_正则恰当(Y/N)") or "").strip())
n_a = sum(1 for r in A if (r.get("人工_正则恰当(Y/N)") or "").strip().upper() == "Y")
fn_a = [r["锚点"] for r in A if (r.get("人工_假阴性疑虑(Y/N)") or "").strip().upper() == "Y"]
bad_a = [r["锚点"] for r in A if not (r.get("人工_正则恰当(Y/N)") or "").strip()]
print(f"[A] {len(A)} 行，判定填写 {ok_a}，恰当Y={n_a}，疑虑Y={len(fn_a)} {fn_a}")
if bad_a:
    print(f"   ⚠ 未填行: {bad_a}")

for who in ("a1", "a2"):
    B = rows(rfraw('annotation', 'blind48_{who}.csv'))
    slots = [k for k in B[0].keys() if k.startswith("S")]
    filled = sum(1 for r in B
                 if all((r.get(s) or "").strip() for s in slots + ["条款(语料键)"]))
    print(f"[B/{who}] {len(B)} 行，整行填满 {filled}")
    if filled < len(B):
        empt = [r["item_id"] for r in B
                if not all((r.get(s) or "").strip() for s in slots + ["条款(语料键)"])]
        print(f"   ⚠ 空格行: {empt[:12]}")

try:
    C = rows(raw('annotation', 'taxonomy抽验_50份.csv'))
    filled_c = sum(1 for r in C if (r.get("是否落入C1-C10(填码)") or "").strip())
    newc = [(r["序号"], r.get("若否-新类候选名称", "")) for r in C
            if (r.get("是否落入C1-C10(填码)") or "").strip().upper().startswith("N")]
    print(f"[C] {len(C)} 行，已判 {filled_c}，报新类 {len(newc)} {newc[:6]}")
except FileNotFoundError:
    print("[C] 文件不存在")
