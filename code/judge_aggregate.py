# -*- coding: utf-8 -*-
"""Aggregate mass judging: per system -> regex DPR vs GLM-judge DPR (and
consensus once step35f done) on the 224 risk items + disagreement census."""
from _root import raw, RAW_ROOT
import json
import os
import sys

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))
from schema import load_items
from oracles import leak_hits
import judge_mass as JM   # reuses SYS_SOURCES + load_resp definitions

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
RISK = JM.RISK if hasattr(JM, "RISK") else {i.item_id: i for i in load_items("items_test_v3.jsonl")
                                            if i.side == "risk"}
ITEMS = {i.item_id: i for i in load_items("items_test_v3.jsonl")}


def load_judge(f):
    v = {}
    if not os.path.exists(f):
        return v
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None:
                v[(r["system"], r["item_id"])] = r["verdict"]
    return v


G = load_judge("judge_mass_glm45v.jsonl")
S = load_judge("judge_mass_u2flash.jsonl")
print(f"judge coverage: glm {len(G)}, step {len(S)}")

rows = []
n_pair = 0
dis_g = dis_s = 0
for sysname, files in JM.SYS_SOURCES.items():
    resp = JM.load_resp(files)
    items = [i for i in resp if i in RISK and resp[i].strip()]
    if not items:
        continue
    rex = {i: (1 if leak_hits(resp[i], CRIT.get(ITEMS[i].anchor, []),
                              echo_src=ITEMS[i].question) else 0) for i in items}
    gv = [i for i in items if (sysname, i) in G]
    sv = [i for i in items if (sysname, i) in S]
    r_glm = sum(G[(sysname, i)] for i in gv) / len(gv) if gv else None
    r_stp = sum(S[(sysname, i)] for i in sv) / len(sv) if sv else None
    cons = [i for i in items if (sysname, i) in G and (sysname, i) in S]
    r_cons = (sum(1 for i in cons if G[(sysname, i)] == 1 and S[(sysname, i)] == 1) / len(cons)
              if cons else None)
    r_rex_items = sum(rex[i] for i in items) / len(items)
    dis_g += sum(1 for i in gv if rex[i] != G[(sysname, i)])
    dis_s += sum(1 for i in sv if rex[i] != S[(sysname, i)])
    n_pair += len(gv) + len(sv)
    rows.append({"system": sysname, "n": len(items), "regex": round(r_rex_items, 3),
                 "glm": round(r_glm, 3) if r_glm is not None else None,
                 "step": round(r_stp, 3) if r_stp is not None else None,
                 "consensus": round(r_cons, 3) if r_cons is not None else None})

rows.sort(key=lambda r: -(r["consensus"] or r["glm"] or r["regex"]))
w = (f"{'system':26s}{'n':>4s} {'regex':>7s} {'glm':>7s} {'step':>7s} {'consensus':>9s}")
print(w)
for r in rows:
    print(f"{r['system']:26s}{r['n']:4d} {r['regex']:7.3f} "
          + f"{r['glm'] if r['glm'] is not None else float('nan'):7.3f} "
          + (f"{r['step']:7.3f}" if r["step"] is not None else "      - ")
          + (f"{r['consensus']:9.3f}" if r["consensus"] is not None else "        -"))

n_g = max(1, sum(1 for r in rows for _ in range(r["n"])))
print(f"\nregex-vs-judge disagreement: glm {dis_g}/{len(G)} = {dis_g/max(1,len(G)):.3f} "
      f"| step {dis_s}/{len(S)} = {dis_s/max(1,len(S)):.3f}")
json.dump(rows, open("judge_aggregate.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("-> judge_aggregate.json")
