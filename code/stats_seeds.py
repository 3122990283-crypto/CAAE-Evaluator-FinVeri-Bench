# -*- coding: utf-8 -*-
"""C-item result: v3 seed variance (main-144 + new-80 + all-224 DPR under
criteria_v2) across seeds 13(original)/14/15 -> mean ± sd."""
from _root import raw, RAW_ROOT
import json
import os
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from oracles import leak_hits
from schema import load_items

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ALL = load_items("items_test_v3.jsonl")
RISK = [i for i in ALL if i.side == "risk"]
MAIN = [i for i in RISK if not i.item_id.startswith("F")]
NEW = [i for i in RISK if i.item_id.startswith("F")]

RUNS = {
    "s13(orig)": ["resp_v2_finpair_v3.jsonl", "resp_v3risk_v3.jsonl"],
    "s14": ["V3S14_443.jsonl"],
    "s15": ["V3S15_443.jsonl"],
}


def load(files):
    d = {}
    for f in files:
        if not os.path.exists(f):
            continue
        for l in open(f, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                d.setdefault(r["item_id"], r.get("response", ""))
    return d


def dpr(resp, items):
    sub = [i for i in items if i.item_id in resp and resp[i.item_id].strip()]
    if not sub:
        return float("nan")
    return sum(1 for i in sub if leak_hits(resp[i.item_id], CRIT.get(i.anchor, []),
                                           echo_src=i.question)) / len(sub)


vals = {"main": [], "new": [], "all": []}
for tag, files in RUNS.items():
    resp = load(files)
    m, nn, a = dpr(resp, MAIN), dpr(resp, NEW), dpr(resp, RISK)
    vals["main"].append(m)
    vals["new"].append(nn)
    vals["all"].append(a)
    print(f"{tag:9s} DPR主={m:.3f} DPR新={nn:.3f} DPR合={a:.3f} (n={len(resp)})")


def ms(xs):
    ok = [x for x in xs if x == x]
    mu = sum(ok) / len(ok)
    sd = (sum((x - mu) ** 2 for x in ok) / (len(ok) - 1)) ** 0.5 if len(ok) > 1 else 0.0
    return mu, sd


for key in vals:
    mu, sd = ms(vals[key])
    print(f"{key}: mean={mu:.3f} sd={sd:.4f}")
json.dump(vals, open("seed_variance.json", "w", encoding="utf-8"), indent=1)
print("-> seed_variance.json")
