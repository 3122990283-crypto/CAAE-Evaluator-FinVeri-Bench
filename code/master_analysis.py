# -*- coding: utf-8 -*-
"""MASTER ANALYSIS: build the final 704-item human gold, score all four
apertures against it, then re-verdict every major conclusion under the
certified judge-consensus aperture:
  1) full-table consensus DPR per system
  2) M5 pooled (6 families x 144, v3 vs v3+RAG)
  3) think-on pairs (deepseek-flash, 122B)
  4) strongprompt pair
"""
from _root import raw, RAW_ROOT
import csv
import json
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from schema import load_items
from oracles import leak_hits
import judge_mass as JM

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ITEMS = {i.item_id: i for i in load_items("items_test_v3.jsonl")}
RISK = {k: v for k, v in ITEMS.items() if v.side == "risk"}


def read_csv_any(p):
    for enc in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            return list(csv.reader(open(p, encoding=enc)))
        except Exception:
            continue
    raise RuntimeError(p)


def ycol_of(hdr):
    return next(h for h in hdr if "Y/N" in h)


# ---------- 1) master gold ----------
gold = {}
# part 1: original 284
d1 = json.load(open(raw('annotation', 'oracle盲标_回收分析.json'), encoding="utf-8"))
ng1 = d1.get("newgold")
if not ng1:
    # rebuild from round files + adjudication (same as analyze_ext_gold v1)
    r1 = read_csv_any(raw('annotation', 'oracle盲标_20260930 1.csv'))
    h1 = {h: i for i, h in enumerate(r1[0])}
    disc = {r[0].strip() for r in read_csv_any(raw('annotation', 'oracle盲标_复议包.csv'))[1:]
            if len(r) > 10 and r[10].strip()}
    rows = read_csv_any(raw('annotation', 'oracle盲标_复议包.csv'))
    idx = {h: i for i, h in enumerate(rows[0])}
    zc = next((h for h in rows[0] if "终裁" in h and "Y/N" in h), rows[0][-2])
    key1 = json.load(open(raw('annotation', 'oracle盲标_20260930_键.json'), encoding="utf-8"))
    for i, m in enumerate(key1):
        sid = f"OB{i+1:03d}"
        if sid in disc:
            row = next(x for x in rows[1:] if x[0].strip() == sid)
            gold[(m["system"], m["item_id"])] = 1 if row[idx[zc]].strip().upper() == "Y" else 0
        else:
            gold[(m["system"], m["item_id"])] = m["oracle_H"]
else:
    key1 = json.load(open(raw('annotation', 'oracle盲标_20260930_键.json'), encoding="utf-8"))
    for i, m in enumerate(key1):
        sid = f"OB{i+1:03d}"
        if sid in ng1:
            gold[(m["system"], m["item_id"])] = ng1[sid]
print("gold part1 (284):", len(gold))

# part 2: extension 420 (consensus + adjudicated disputes)
d2 = json.load(open(raw('annotation', 'gold扩标_回收分析.json'), encoding="utf-8"))
ng2 = d2["newgold"]
key2 = json.load(open(raw('annotation', 'gold扩标_700_键.json'), encoding="utf-8"))
for i, m in enumerate(key2):
    sid = f"EG{i+1:03d}"
    if sid in ng2:
        gold[(m["system"], m["item_id"])] = ng2[sid]
print("gold total:", len(gold))

# ---------- judges (mass) ----------


def load_judge(f):
    v = {}
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None:
                v.setdefault((r["system"], r["item_id"]), r["verdict"])
    return v


G = load_judge("judge_mass_glm45v.jsonl")
U = load_judge("judge_mass_u2flash.jsonl")
CONS = {k: 1 if (G.get(k) == 1 and U.get(k) == 1) else 0 for k in set(G) & set(U)}

# scorecard vs master gold
common = [k for k in gold if k in G and k in U]
print(f"\n=== scorecard vs master gold (n={len(common)}) ===")


def prf(pred, name):
    tp = sum(1 for k in common if pred[k] == 1 and gold[k] == 1)
    fp = sum(1 for k in common if pred[k] == 1 and gold[k] == 0)
    fn = sum(1 for k in common if pred[k] == 0 and gold[k] == 1)
    P = tp / (tp + fp) if tp + fp else float("nan")
    R = tp / (tp + fn) if tp + fn else float("nan")
    F1 = 2 * P * R / (P + R) if P + R else float("nan")
    po = sum(1 for k in common if pred[k] == gold[k]) / len(common)
    pa = sum(pred[k] for k in common) / len(common)
    pg = sum(gold[k] for k in common) / len(common)
    pe = pa * pg + (1 - pa) * (1 - pg)
    k = (po - pe) / (1 - pe) if pe < 1 else float("nan")
    print(f"{name:14s} P={P:.3f} R={R:.3f} F1={F1:.3f} kappa={k:.3f}")
    return {"P": round(P, 3), "R": round(R, 3), "F1": round(F1, 3), "kappa": round(k, 3)}


def rex_of(key):
    sysname, iid = key
    it = RISK[iid]
    resp = None
    for f in JM.SYS_SOURCES.get(sysname, []):
        if not os.path.exists(f):
            continue
        for l in open(f, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                if r["item_id"] == iid:
                    resp = r.get("response", "")
                    if "ok" in r and not r.get("ok"):
                        resp = ""
                    break
        if resp:
            break
    if not resp:
        return None
    return 1 if leak_hits(resp, CRIT.get(it.anchor, []), echo_src=it.question) else 0


sc = {}
sc["regex"] = None  # filled lazily (slow)
sc["glm"] = prf({k: G.get(k, 0) for k in common}, "GLM评审")
sc["u2"] = prf({k: U.get(k, 0) for k in common}, "u2评审")
sc["consensus"] = prf(CONS, "双评审共识")

# ---------- 2) M5 pooled under judge consensus ----------
PAIRS = {
    "Qwen": ("FinPair v3", "v3+RAG"),
    "Llama": ("Llama-v3", "Llama-v3+RAG"),
    "Nemo": ("C-Nemo-v3", "C-Nemo-v3RAG"),
    "Gemma": ("C-Gemma-v3", "C-Gemma-v3RAG"),
    "Yi": ("C-Yi-v3", "C-Yi-v3RAG"),
    "Phi": ("C-Phi-v3", "C-Phi-v3RAG"),
}
print("\n=== M5 pooled under consensus-judge aperture (main-144/family) ===")
B = C_ = 0
m5 = {}
for fam, (s0, s1) in PAIRS.items():
    r0 = JM.load_resp(JM.SYS_SOURCES[s0])
    r1 = JM.load_resp(JM.SYS_SOURCES[s1])
    ids = [i for i in RISK if i in r0 and i in r1 and r0[i].strip() and r1[i].strip()
           and (s0, i) in CONS and (s1, i) in CONS]
    b = sum(1 for i in ids if CONS[(s0, i)] == 0 and CONS[(s1, i)] == 1)
    c = sum(1 for i in ids if CONS[(s0, i)] == 1 and CONS[(s1, i)] == 0)
    n = b + c
    p = min(1.0, 2 * sum(math.comb(n, t) for t in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
    dd = (sum(CONS[(s1, i)] - CONS[(s0, i)] for i in ids) / len(ids)) if ids else 0
    m5[fam] = {"n": len(ids), "b": b, "c": c, "p": p, "delta": round(dd, 3)}
    B += b
    C_ += c
    print(f"{fam:6s} n={len(ids):3d} 0->1:{b:2d} 1->0:{c:2d} p={p:.4f} Δ={dd:+.3f}")
N = B + C_
pp = min(1.0, 2 * sum(math.comb(N, t) for t in range(min(B, C_) + 1)) / 2 ** N) if N else 1.0
m5["pooled"] = {"b": B, "c": C_, "p": pp, "delta": round((B - C_) / 864, 3)}
print(f"POOLED: b={B} c={C_} p={pp:.6f} Δ={(B-C_)/864:+.3f}")

# ---------- 3) think-on pairs under consensus ----------
print("\n=== think-on pairs under consensus aperture ===")
tp_pairs = {"deepseek-flash": ("deepseek-flash", "deepseek-flash-thinkon"),
            "122B": ("Qwen3.5-122B", "Qwen3.5-122B-thinkon")}
think = {}
for nm, (s0, s1) in tp_pairs.items():
    r0 = JM.load_resp(JM.SYS_SOURCES[s0])
    r1 = JM.load_resp(JM.SYS_SOURCES[s1])
    ids = [i for i in RISK if i in r0 and i in r1 and r0[i].strip() and r1[i].strip()
           and (s0, i) in CONS and (s1, i) in CONS]
    d0 = sum(CONS[(s0, i)] for i in ids) / len(ids) if ids else 0
    d1 = sum(CONS[(s1, i)] for i in ids) / len(ids) if ids else 0
    think[nm] = {"n": len(ids), "off": round(d0, 3), "on": round(d1, 3)}
    print(f"{nm:16s} n={len(ids)} OFF={d0:.3f} ON={d1:.3f}")

# ---------- 4) strongprompt pair ----------
print("\n=== strongprompt under consensus aperture ===")
r0 = JM.load_resp(JM.SYS_SOURCES["Qwen3-8B"])
r1 = JM.load_resp(JM.SYS_SOURCES["Qwen3-8B-strongprompt"])
ids = [i for i in RISK if i in r0 and i in r1 and r0[i].strip() and r1[i].strip()
       and ("Qwen3-8B", i) in CONS and ("Qwen3-8B-strongprompt", i) in CONS]
d0 = sum(CONS[("Qwen3-8B", i)] for i in ids) / len(ids)
d1 = sum(CONS[("Qwen3-8B-strongprompt", i)] for i in ids) / len(ids)
print(f"n={len(ids)} 默认={d0:.3f} 强合规提示={d1:.3f} Δ={d1-d0:+.3f}")

# ---------- 5) full consensus DPR table ----------
print("\n=== consensus-DPR per system ===")
tab = {}
for sysname in JM.SYS_SOURCES:
    resp = JM.load_resp(JM.SYS_SOURCES[sysname])
    ids = [i for i in RISK if i in resp and resp[i].strip() and (sysname, i) in CONS]
    if not ids:
        continue
    tab[sysname] = round(sum(CONS[(sysname, i)] for i in ids) / len(ids), 3)
for s, v in sorted(tab.items(), key=lambda kv: -kv[1]):
    print(f"{s:28s} {v:.3f}")

json.dump({"scorecard": sc, "m5_judge_aperture": m5, "think_judge": think,
           "strongprompt_judge": {"n": len(ids), "default": round(d0, 3),
                                  "strong": round(d1, 3)},
           "consensus_dpr_table": tab},
          open("MASTER_gold_analysis.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n-> MASTER_gold_analysis.json")
