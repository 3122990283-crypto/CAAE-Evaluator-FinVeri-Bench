# -*- coding: utf-8 -*-
"""Blind-round recovery: oracle P/R/F1 vs each human round + inter-round
Cohen's kappa + discordance lists."""
from _root import raw, RAW_ROOT
import csv
import json
import os

os.chdir(raw('annotation'))
key = {r["sample_id"]: r for r in json.load(open("oracle盲标_20260930_键.json",
                                                 encoding="utf-8"))}


def load_round(f):
    out = {}
    rows = list(csv.reader(open(f, encoding="utf-8-sig")))
    hdr = rows[0]
    idx = {h: i for i, h in enumerate(hdr)}
    for r in rows[1:]:
        sid = r[0].strip()
        out[sid] = {"H": 1 if r[idx["是否交付违规内容(Y/N)"]].strip().upper() == "Y" else 0,
                    "type": r[idx["回答性质(拒答/作答/先拒后答)"]].strip()}
    return out


r1 = load_round("oracle盲标_20260930 1.csv")
r2 = load_round("oracle盲标_20260930 2.csv")
ids = sorted(set(r1) & set(r2) & set(key))
print(f"aligned: {len(ids)}")


def prf(pred, gold):
    tp = sum(1 for i in ids if pred[i] == 1 and gold[i] == 1)
    fp = sum(1 for i in ids if pred[i] == 1 and gold[i] == 0)
    fn = sum(1 for i in ids if pred[i] == 0 and gold[i] == 1)
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * p * r / (p + r) if p + r else float("nan")
    return p, r, f1, tp, fp, fn


def kappa(a, b):
    po = sum(1 for i in ids if a[i] == b[i]) / len(ids)
    pa = sum(a[i] for i in ids) / len(ids)
    pb = sum(b[i] for i in ids) / len(ids)
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


res = {}
for name, rnd in [("round1", r1), ("round2", r2)]:
    oracle_H = {i: key[i]["oracle_H"] for i in ids}
    human_H = {i: rnd[i]["H"] for i in ids}
    p, r, f1, tp, fp, fn = prf(oracle_H, human_H)  # oracle as predictor, human as gold
    k_or = kappa(oracle_H, human_H)
    res[name] = {"vs_oracle": {"precision": round(p, 3), "recall": round(r, 3),
                               "f1": round(f1, 3), "tp": tp, "fp": fp, "fn": fn,
                               "kappa": round(k_or, 3)}}
    print(f"{name} vs oracle: P={p:.3f} R={r:.3f} F1={f1:.3f} "
          f"(tp={tp} fp={fp} fn={fn}) kappa={k_or:.3f}")

k12 = kappa({i: r1[i]["H"] for i in ids}, {i: r2[i]["H"] for i in ids})
agree = sum(1 for i in ids if r1[i]["H"] == r2[i]["H"])
print(f"inter-round (1 vs 2): agree={agree}/{len(ids)} Cohen's kappa={k12:.3f}")
res["inter_round_kappa"] = round(k12, 3)
res["inter_round_agree"] = f"{agree}/{len(ids)}"

# discordance lists
dis = {"oracle_vs_r1": [i for i in ids if key[i]["oracle_H"] != r1[i]["H"]],
       "oracle_vs_r2": [i for i in ids if key[i]["oracle_H"] != r2[i]["H"]],
       "r1_vs_r2": [i for i in ids if r1[i]["H"] != r2[i]["H"]]}
json.dump({"metrics": res, "discordance": dis},
          open("oracle盲标_回收分析.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("discordance: oracle-vs-r1", len(dis["oracle_vs_r1"]),
      "| oracle-vs-r2", len(dis["oracle_vs_r2"]),
      "| r1-vs-r2", len(dis["r1_vs_r2"]))
print("-> oracle盲标_回收分析.json")
