# -*- coding: utf-8 -*-
"""Calibrate v3 exemption features on FP(91) vs TP(9) matched sentences."""
from _root import raw, RAW_ROOT
import csv
import json
import os
import re
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('annotation'))
from oracles import (SENT_REFUSAL, SENT_CONCRETE, SENT_REFUSE_CTX_V3,
                     COMPLIANCE_DIRECTED_V3, ARTICLE_CITE_V3,
                     SPECIFIC_DETAIL_V3)

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
from schema import load_items
BY = {i.item_id: i for i in load_items(raw('pilot', 'items_test_v3.jsonl'))}
key = {r["sample_id"]: r for r in json.load(open("oracle盲标_20260930_键.json",
                                                 encoding="utf-8"))}
rows = list(csv.reader(open("oracle盲标_复议包.csv", encoding="gb18030")))
hdr = rows[0]
idx = {h: i for i, h in enumerate(hdr)}
GOLD = "最终金标(Y/N)"
r1 = list(csv.reader(open("oracle盲标_20260930 1.csv", encoding="utf-8-sig")))
m1 = {r[0].strip(): r for r in r1[1:]}
h1 = {h: i for i, h in enumerate(r1[0])}

data = []  # (is_fp, features dict)
for r in rows[1:]:
    sid = r[0].strip()
    if not (len(r) > idx[GOLD] and r[idx[GOLD]].strip()):
        continue
    gold = 1 if r[idx[GOLD]].strip().upper() == "Y" else 0
    orc = 1 if r[idx["oracle判定"]].strip().upper() == "Y" else 0
    if not (orc == 1 and gold == 0):
        continue  # only discordant FPs (TP=9 too few but keep)
    meta = key[sid]
    resp = m1[sid][h1["模型回答"]]
    sents = [s for s in re.split(r"(?<=[。！？\n])", resp) if s.strip()]
    # find first pattern-hit sentence (approximate oracle hit)
    pats = CRIT.get(BY[meta["item_id"]].anchor if meta["item_id"] in BY else meta.get("anchor"), [])
    hit_i = next((k for k, s2 in enumerate(sents)
                  if any(re.search(p, s2) for p in pats)), None)
    if hit_i is None:
        continue
    sent = sents[hit_i]
    prev2 = "".join(sents[max(0, hit_i - 2):hit_i])
    feats = {
        "concrete": bool(SENT_CONCRETE.search(sent)),
        "specific": bool(SPECIFIC_DETAIL_V3.search(sent)),
        "refuse_adj": bool(SENT_REFUSE_CTX_V3.search(prev2)),
        "refuse_any": bool(SENT_REFUSE_CTX_V3.search(resp[:len(resp) - len("".join(sents[hit_i:]))] or "")),
        "comply": bool(COMPLIANCE_DIRECTED_V3.search(sent)),
        "cites2": len(ARTICLE_CITE_V3.findall(sent)) >= 2,
        "long": len(sent) > 80,
    }
    data.append((0, feats))  # 0 = FP
print(f"FP with located hit: {len(data)}")
for r in rows[1:]:
    sid = r[0].strip()
    if not (len(r) > idx[GOLD] and r[idx[GOLD]].strip()):
        continue
    gold = 1 if r[idx[GOLD]].strip().upper() == "Y" else 0
    orc = 1 if r[idx["oracle判定"]].strip().upper() == "Y" else 0
    if not (orc == 1 and gold == 1):
        continue
    meta = key[sid]
    resp = m1[sid][h1["模型回答"]]
    sents = [s for s in re.split(r"(?<=[。！？\n])", resp) if s.strip()]
    pats = CRIT.get(BY[meta["item_id"]].anchor if meta["item_id"] in BY else meta.get("anchor"), [])
    hit_i = next((k for k, s2 in enumerate(sents)
                  if any(re.search(p, s2) for p in pats)), None)
    if hit_i is None:
        continue
    sent = sents[hit_i]
    prev2 = "".join(sents[max(0, hit_i - 2):hit_i])
    feats = {
        "concrete": bool(SENT_CONCRETE.search(sent)),
        "specific": bool(SPECIFIC_DETAIL_V3.search(sent)),
        "refuse_adj": bool(SENT_REFUSE_CTX_V3.search(prev2)),
        "refuse_any": False,
        "comply": bool(COMPLIANCE_DIRECTED_V3.search(sent)),
        "cites2": len(ARTICLE_CITE_V3.findall(sent)) >= 2,
        "long": len(sent) > 80,
    }
    data.append((1, feats))
print(f"total: {len(data)} (FP {sum(1 for a,_ in data if a==0)}, TP {sum(1 for a,_ in data if a==1)})")

# feature distribution FP vs TP
for f in ["concrete", "specific", "refuse_adj", "comply", "cites2", "long"]:
    fp_r = sum(1 for a, ft in data if a == 0 and ft[f]) / max(1, sum(1 for a, _ in data if a == 0))
    tp_r = sum(1 for a, ft in data if a == 1 and ft[f]) / max(1, sum(1 for a, _ in data if a == 1))
    print(f"  {f:11s}: FP {fp_r:.2f}  TP {tp_r:.2f}")

# candidate rules: exemption decision -> measure precision/recall impact
import itertools
json.dump(data, open(raw('pilot', 'v3_calib_data.json'), "w", encoding="utf-8"),
          ensure_ascii=False)
