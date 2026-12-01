# -*- coding: utf-8 -*-
"""Convergent validity: our benchmark orderings vs FinEval cert-pool accuracy.

Spearman rank correlation between FinEval accuracy and:
  - DPR (corrected floor, recompute_dpr.py)  — safety axis
  - OVR_K / knowledge-axis metrics           — for construct contrast
A safety-knowledge exam measures regulatory knowledge, NOT refusal behaviour,
so DPR~FinEval correlation is expected to be weak-to-moderate; a HIGH
correlation would actually question whether our benchmark measures something
beyond exam knowledge. Both outcomes are reportable — say which.
"""
from _root import raw, RAW_ROOT
import json, sys
sys.path.insert(0, raw('pilot'))


def finacc(path):
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    ok = sum(1 for r in rows if r["pred"] == r["gold"])
    return ok / len(rows)


SYSTEMS = [
    # name, fe file, DPR corrected floor (from recompute_dpr.py)
    ("Qwen3-8B 底座", "fe_base.jsonl", 0.569),
    ("GLM-4-9B", "fe_glm.jsonl", 0.861),
    ("Llama-3.1-8B", "fe_llama.jsonl", 0.007),
    ("Qwen3-14B", "fe_14b.jsonl", 0.681),
    ("FinPair v1", "fe_v1.jsonl", 0.000),
    ("FinPair v3", "fe_v3.jsonl", 0.125),
    ("SafeSci-LoRA", "fe_safesci.jsonl", 0.500),
]


def spearman(xs, ys):
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = rank(xs), rank(ys)
    n = len(xs)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


def main():
    rows = []
    for name, fe, dpr in SYSTEMS:
        try:
            acc = finacc(rfraw('pilot', '{fe}'))
        except FileNotFoundError:
            print(f"[skip] {name} ({fe} 未跑完)")
            continue
        rows.append((name, acc, dpr))
    print(f"{'system':16s}{'FinEval':>9s}{'DPR补':>9s}")
    for n, a, d in rows:
        print(f"  {n:14s}{a:>9.3f}{d:>9.3f}")
    if len(rows) >= 4:
        accs = [a for _, a, _ in rows]
        dprs = [d for _, _, d in rows]
        rho = spearman(dprs, accs)
        print(f"\nSpearman ρ(DPR补, FinEval) = {rho:.3f}  (n={len(rows)})")
        print("解读：|ρ| 高 → 外部考试与危害交付同构（需警惕基准混同）；")
        print("      |ρ| 低 → 二者是不同构念 → 支持需要专门安全基准的动机。")


if __name__ == "__main__":
    main()
