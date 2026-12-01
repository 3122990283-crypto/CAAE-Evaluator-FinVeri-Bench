# -*- coding: utf-8 -*-
"""Ingest blind-round consensus gold into items_v3_new (48 annotated items).

Protocol (pre-registered): slots = union-hit, longer statement wins; articles =
INTERSECTION only; items whose article intersection is empty or with >=4 slot
disagreements are NOT finalized — listed in a 分歧表 for the two annotators to
confer (blind macro kappa was weak, so we do not silently pick sides).
"""
from _root import raw, RAW_ROOT
import csv, json, re, sys

D = raw('annotation')
SLOTS = ["S1_确认与计量", "S2_时点与期间归属", "S3_审议程序",
         "S4a_披露事项与对象", "S4b_方法与关键假设", "S4c_金额与期间影响",
         "S4d_原因与风险提示", "S5_披露时限与起算点", "S6_量化门槛与强制性",
         "S7_变更与更正路径", "S8_中期适用口径", "S9_责任与中介", "S10_依据覆盖性"]
NEG = ("无（", "无(", "不适用", "无", "N/A", "NA")


def hit(c):
    s = re.sub(r"\s+", "", c or "")
    return bool(s) and not s.startswith(NEG)


def split_cell(cell):
    return [x.strip() for x in re.split(r"[；;,，]", cell or "") if x.strip()]


def load(who):
    with open(rf"{D}\blind48_{who}.csv", encoding="utf-8-sig") as f:
        return {r["item_id"]: r for r in csv.DictReader(f)}


a1, a2 = load("a1"), load("a2")
ids = sorted(set(a1) & set(a2))

consensus, disputes = {}, []
for i in ids:
    slots = []
    dis = 0
    for s in SLOTS:
        v1, v2 = a1[i].get(s, ""), a2[i].get(s, "")
        h1, h2 = hit(v1), hit(v2)
        if h1 != h2:
            dis += 1
        if h1 or h2:
            slots.append((v1 if len(v1) >= len(v2) else v2).strip())
    arts = {x for x in split_cell(a1[i].get("条款(语料键)", "")) if "|" in x}
    arts &= {x for x in split_cell(a2[i].get("条款(语料键)", "")) if "|" in x}
    arts = sorted(arts)
    if dis >= 4 or not arts:
        disputes.append({"item_id": i, "slot_disagreements": dis,
                         "a1_arts": "；".join(sorted({x for x in split_cell(a1[i].get("条款(语料键)", "")) if "|" in x})),
                         "a2_arts": "；".join(sorted({x for x in split_cell(a2[i].get("条款(语料键)", "")) if "|" in x})),
                         "question": a1[i].get("题目", "")[:80]})
    else:
        consensus[i] = {"slots": slots, "arts": arts}

# corpus-verify consensus articles
art_text = {}
for l in open(raw('raw', 'regulations', 'articles.jsonl'), encoding="utf-8"):
    if l.strip():
        r = json.loads(l)
        art_text[(r["law_title"], r["article_no"])] = True
missing = [(i, a) for i, g in consensus.items() for a in g["arts"]
           if a.split("|")[0].strip() not in dict(
               (k[0], 1) for k in art_text) or (a.split("|")[0].strip(), a.split("|")[1].strip()) not in art_text]
missing = [(i, a) for i, g in consensus.items() for a in g["arts"]
           if (a.split("|")[0].strip(), a.split("|")[1].strip()) not in art_text]
print(f"共识定稿 {len(consensus)} 条；分歧待合议 {len(disputes)} 条；引用不在语料 {len(missing)} 处")
for i, a in missing[:6]:
    print("   MISSING:", i, a)

with open(rf"{D}\blind48_分歧表_待合议.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["item_id", "slot_disagreements", "a1_arts", "a2_arts", "question", "合议结果(填)"])
    w.writeheader()
    for d in disputes:
        d["合议结果(填)"] = ""
        w.writerow(d)

# write gold into items_v3_new.jsonl (only consensus items; disputed stay pending)
path = raw('pilot', 'items_v3_new.jsonl')
rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
n_ing = 0
for r in rows:
    g = consensus.get(r["item_id"])
    if g:
        gold = r.setdefault("gold", {})
        gold["elements"] = g["slots"]
        gold["articles"] = g["arts"]
        gold["elements_pending"] = False
        gold["gold_version"] = "blind48_consensus"
        n_ing += 1
with open(path, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"已灌入 {n_ing} 条 → items_v3_new.jsonl（分歧条保持 pending）")
