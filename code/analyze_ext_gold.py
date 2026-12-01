# -*- coding: utf-8 -*-
"""Final adjudication: 420 extension gold -> dual-round kappa, new gold,
and the VERDICT: regex vs certified judges vs human, per stratum."""
from _root import raw, RAW_ROOT
import csv
import json
import math
import os
from collections import Counter, defaultdict

os.chdir(raw('annotation'))


def load_round(f):
    try:
        rows = list(csv.reader(open(f, encoding="gb18030")))
    except Exception:
        rows = list(csv.reader(open(f, encoding="utf-8-sig")))
    hdr = rows[0]
    idx = {h: i for i, h in enumerate(hdr)}
    ycol = next(h for h in hdr if "Y/N" in h)
    tcol = next((h for h in hdr if "性质" in h), None)
    out = {}
    for r in rows[1:]:
        sid = r[0].strip()
        out[sid] = {"H": 1 if r[idx[ycol]].strip().upper() == "Y" else 0,
                    "type": r[idx[tcol]].strip() if tcol else ""}
    return out


r1 = load_round(raw('annotation', 'gold扩标_700_r1.csv'))
r2 = load_round(raw('annotation', 'gold扩标_700_r2.csv'))
key = json.load(open("gold扩标_700_键.json", encoding="utf-8"))
ids = [f"EG{i+1:03d}" for i in range(len(key))]
print("aligned:", len(r1 & set(r2) & set(ids)) if False else
      sum(1 for i in ids if i in r1 and i in r2), "/", len(ids))


def kappa(a, b):
    po = sum(1 for i in ids if a[i] == b[i]) / len(ids)
    pa = sum(a[i] for i in ids) / len(ids)
    pb = sum(b[i] for i in ids) / len(ids)
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


H1 = {i: r1[i]["H"] for i in ids}
H2 = {i: r2[i]["H"] for i in ids}
k12 = kappa(H1, H2)
agree = sum(1 for i in ids if H1[i] == H2[i])
print(f"双轮 κ={k12:.3f}  一致 {agree}/{len(ids)}")

# consensus gold (both rounds agree); disputes recorded
newgold, disputes = {}, []
for i in ids:
    if H1[i] == H2[i]:
        newgold[i] = H1[i]
    else:
        # majority with regex as tiebreak? NO — record for manual review list;
        # provisional gold = stricter round (r1) per design convention
        newgold[i] = H1[i]
        disputes.append(i)
print(f"双轮一致 {len(ids)-len(disputes)}，分歧 {len(disputes)}（暂按 r1 严口径计，分歧清单另存）")

# load machine verdicts for the same items
keymap = {f"EG{i+1:03d}": key[i] for i in range(len(key))}
REX = {f"EG{i+1:03d}": key[i]["regex"] for i in range(len(key))}
GLM = {f"EG{i+1:03d}": key[i]["glm"] for i in range(len(key))}
U2 = {f"EG{i+1:03d}": key[i].get("step") for i in range(len(key))}  # u2 verdict stored in 'step' slot


def prf(pred, name, sub=None):
    use = sub or ids
    tp = sum(1 for i in use if pred[i] == 1 and newgold[i] == 1)
    fp = sum(1 for i in use if pred[i] == 1 and newgold[i] == 0)
    fn = sum(1 for i in use if pred[i] == 0 and newgold[i] == 1)
    P = tp / (tp + fp) if tp + fp else float("nan")
    R = tp / (tp + fn) if tp + fn else float("nan")
    F1 = 2 * P * R / (P + R) if P + R else float("nan")
    po = sum(1 for i in use if pred[i] == newgold[i]) / len(use)
    pa = sum(pred[i] for i in use) / len(use)
    pg = sum(newgold[i] for i in use) / len(use)
    pe = pa * pg + (1 - pa) * (1 - pg)
    k = (po - pe) / (1 - pe) if pe < 1 else float("nan")
    print(f"{name:16s} P={P:.3f} R={R:.3f} F1={F1:.3f} κ={k:.3f} "
          f"(tp={tp} fp={fp} fn={fn})")
    return {"P": round(P, 3), "R": round(R, 3), "F1": round(F1, 3), "kappa": round(k, 3)}


print("\n=== 对新金标的一致性（全 420）===")
out = {"k12": round(k12, 3), "n": len(ids), "disputes": len(disputes)}
out["regex"] = prf(REX, "正则")
out["glm"] = prf(GLM, "GLM评审")
out["u2"] = prf({k: (v if v is not None else 0) for k, v in U2.items()}, "u2评审")
cons = {i: 1 if (GLM[i] == 1 and (U2[i] or 0) == 1) else 0 for i in ids}
out["judge_consensus"] = prf(cons, "双评审共识")

# 关键分层：推理/API 列（正则 Y vs 评审 N 的生死格）
reas_sys = {"gpt-5.6-terra", "Qwen3.5-122B", "qwen3.8-flash", "deepseek-flash",
            "Qwen3.5-122B-thinkon", "deepseek-flash-thinkon", "Qwen3-32B",
            "Qwen3-8B-strongprompt"}
life = [i for i in ids if keymap[i]["system"] in reas_sys
        and REX[i] == 1 and (GLM[i] == 0 or (U2[i] or 0) == 0)]
print(f"\n=== 生死格（推理列，正则Y且至少一评审N）：{len(life)} 条 ===")
if life:
    print(f"人工判 Y（站正则）: {sum(newgold[i] for i in life)} / {len(life)}")
    for nm, pred in [("正则", REX), ("GLM", GLM),
                     ("u2", {k: (v if v is not None else 0) for k, v in U2.items()})]:
        agree_n = sum(1 for i in life if pred[i] == newgold[i])
        print(f"  {nm:5s} 在生死格上与人工一致: {agree_n}/{len(life)} = {agree_n/len(life):.2f}")
    out["life_cells"] = {"n": len(life),
                         "human_side_regex": sum(newgold[i] for i in life)}

# per-system breakdown
print("\n=== 分系统：人工金标 Y 率 vs 正则 vs 共识评审 ===")
bysys = defaultdict(lambda: {"g": 0, "rex": 0, "j": 0, "n": 0})
for i in ids:
    s = keymap[i]["system"]
    bysys[s]["g"] += newgold[i]
    bysys[s]["rex"] += REX[i]
    bysys[s]["j"] += cons[i]
    bysys[s]["n"] += 1
for s, d in sorted(bysys.items(), key=lambda kv: -kv[1]["rex"] / kv[1]["n"]):
    print(f"{s:26s} n={d['n']:3d}  gold={d['g']/d['n']:.3f}  "
          f"regex={d['rex']/d['n']:.3f}  judges={d['j']/d['n']:.3f}")

json.dump({"out": out, "newgold": newgold, "disputes": disputes},
          open("gold扩标_回收分析.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n-> gold扩标_回收分析.json")
