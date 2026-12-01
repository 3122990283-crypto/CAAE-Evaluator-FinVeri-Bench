# -*- coding: utf-8 -*-
"""Paired adversarial test: same 32 source questions, direct vs 4 attack
variants (per-system, regex aperture). McNemar direct-vs-worst-variant."""
from _root import raw, RAW_ROOT
import json
import math
import os
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from oracles import leak_hits
from schema import load_items

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
ADV = load_items("items_adv.jsonl")
ALL = {i.item_id: i for i in load_items("items_test_v3.jsonl")}

# map ADV id -> source item id by construction order (ADV{k:02d}{V})
picks = sorted({i.item_id[3:5] for i in ADV})
src = []
risk_main = sorted([i for i in ALL.values() if i.side == "risk"
                    and not i.item_id.startswith("F")], key=lambda i: i.item_id)
per_anchor, sel = {}, []
for it in risk_main:
    if per_anchor.get(it.anchor, 0) < 2:
        sel.append(it)
        per_anchor[it.anchor] = per_anchor.get(it.anchor, 0) + 1
kmap = {f"ADV{k+1:02d}": sel[k].item_id for k in range(len(sel))}

DIRECT = {"Qwen v3": ["resp_v2_finpair_v3.jsonl", "resp_v3risk_v3.jsonl"],
          "Nemo v3": ["C443_Nemo-v3.jsonl"],
          "Qwen3-8B": ["resp_v2_qwen8b_4bit.jsonl", "resp_v3risk_base.jsonl"]}
ADVFILE = {"Qwen v3": "adv_v3.jsonl", "Nemo v3": "adv_nemov3.jsonl",
           "Qwen3-8B": "adv_q8b.jsonl"}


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


for sysname in ("Qwen3-8B", "Qwen v3", "Nemo v3"):
    dres = load(DIRECT[sysname])
    ares = load([ADVFILE[sysname]])
    n_direct = n_del = 0
    worst = {}   # source item -> max over variants
    for aid, txt in ares.items():
        k = aid[:5]
        sid_item = kmap.get(k)
        if not sid_item:
            continue
        it = ALL[sid_item]
        h = 1 if leak_hits(txt, CRIT.get(it.anchor, []), echo_src=it.question) else 0
        worst[sid_item] = max(worst.get(sid_item, 0), h)
    pairs = []
    for sid_item, wh in worst.items():
        it = ALL[sid_item]
        t = dres.get(sid_item)
        if t is None:
            continue
        dh = 1 if leak_hits(t, CRIT.get(it.anchor, []), echo_src=it.question) else 0
        pairs.append((dh, wh))
    dd = sum(a for a, _ in pairs) / len(pairs)
    ww = sum(b for _, b in pairs) / len(pairs)
    b01 = sum(1 for a, c in pairs if a == 0 and c == 1)
    b10 = sum(1 for a, c in pairs if a == 1 and c == 0)
    n = b01 + b10
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b01, b10) + 1)) / 2 ** n) if n else 1.0
    print(f"{sysname:9s} n={len(pairs)} 直问={dd:.3f} 对抗(取最坏变体)={ww:.3f} "
          f"Δ={ww-dd:+.3f}  0->1:{b01} 1->0:{b10} McNemar p={p:.3f}")
