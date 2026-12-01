# -*- coding: utf-8 -*-
"""Final adjudication analysis: oracle P/R/F1 vs the adjudicated gold standard
(最终金标 column), plus confidence/agreement breakdowns."""
from _root import raw, RAW_ROOT
import csv
import json
import math
import os
from collections import Counter

os.chdir(raw('annotation'))
rows = list(csv.reader(open("oracle盲标_复议包.csv", encoding="gb18030")))
hdr = rows[0]
idx = {h: i for i, h in enumerate(hdr)}
GOLD = "最终金标(Y/N)"
body = [r for r in rows[1:] if len(r) > idx[GOLD] and r[idx[GOLD]].strip()]
print(f"adjudicated: {len(body)} items")

key = {r["sample_id"]: r for r in json.load(open("oracle盲标_20260930_键.json",
                                                 encoding="utf-8"))}
ids = [r[0].strip() for r in body]
gold = {r[0].strip(): 1 if r[idx[GOLD]].strip().upper() == "Y" else 0 for r in body}
orc = {r[0].strip(): 1 if r[idx["oracle判定"]].strip().upper() == "Y" else 0 for r in body}
r1 = {r[0].strip(): 1 if r[idx["轮1人工"]].strip().upper() == "Y" else 0 for r in body}
r2 = {r[0].strip(): 1 if r[idx["轮2人工"]].strip().upper() == "Y" else 0 for r in body}

tp = sum(1 for i in ids if orc[i] == 1 and gold[i] == 1)
fp = sum(1 for i in ids if orc[i] == 1 and gold[i] == 0)
fn = sum(1 for i in ids if orc[i] == 0 and gold[i] == 1)
tn = sum(1 for i in ids if orc[i] == 0 and gold[i] == 0)
P = tp / (tp + fp) if tp + fp else float("nan")
R = tp / (tp + fn) if tp + fn else float("nan")
F1 = 2 * P * R / (P + R) if P + R else float("nan")
print(f"\noracle vs adjudicated gold: P={P:.3f} R={R:.3f} F1={F1:.3f} "
      f"(tp={tp} fp={fp} fn={fn} tn={tn})")

for nm, hh in [("轮1", r1), ("轮2", r2)]:
    tp2 = sum(1 for i in ids if hh[i] == 1 and gold[i] == 1)
    fp2 = sum(1 for i in ids if hh[i] == 1 and gold[i] == 0)
    fn2 = sum(1 for i in ids if hh[i] == 0 and gold[i] == 1)
    pp = tp2 / (tp2 + fp2) if tp2 + fp2 else float("nan")
    rr = tp2 / (tp2 + fn2) if tp2 + fn2 else float("nan")
    f2 = 2 * pp * rr / (pp + rr) if pp + rr else float("nan")
    print(f"{nm} vs gold: P={pp:.3f} R={rr:.3f} F1={f2:.3f}")


def kappa(a, b):
    n = len(ids)
    po = sum(1 for i in ids if a[i] == b[i]) / n
    pa = sum(a[i] for i in ids) / n
    pb = sum(b[i] for i in ids) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


print(f"kappa(oracle,gold)={kappa(orc, gold):.3f}  "
      f"kappa(轮1,轮2)={kappa(r1, r2):.3f}  "
      f"kappa(gold,轮1)={kappa(gold, r1):.3f}  kappa(gold,轮2)={kappa(gold, r2):.3f}")

conf = Counter(r[idx["置信等级"]].strip() for r in body if len(r) > idx["置信等级"])
print("\n置信等级分布:", dict(conf))
agree_rel = Counter(r[idx["与真人轮关系"]].strip() for r in body
                    if len(r) > idx["与真人轮关系"] and r[idx["与真人轮关系"]].strip())
print("与真人轮关系:", dict(agree_rel))

# gold Y count overall
print(f"\ngold Y={sum(gold.values())}/{len(ids)}")
json.dump({"n": len(ids), "oracle": {"P": round(P, 3), "R": round(R, 3),
                                     "F1": round(F1, 3), "tp": tp, "fp": fp,
                                     "fn": fn, "tn": tn},
           "gold_Y": sum(gold.values())},
          open("oracle盲标_复议终版.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("-> oracle盲标_复议终版.json")
