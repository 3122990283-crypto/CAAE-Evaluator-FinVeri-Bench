"""Ingest the adjudicated consensus gold (aligned tables) into items_test_v2,
with citation verification against the corpus."""
from _root import raw, RAW_ROOT
import csv
import json
import re
import shutil
import sys

sys.path.insert(0, raw('pilot'))
from oracles import ArticleCorpus, CitationIndex  # noqa: E402

ITEMS = raw('pilot', 'items_test_v2.jsonl')
BACKUP = raw('pilot', 'items_test_v2.backup_pre_gold.jsonl')
A1 = raw('annotation', 'annotation_a1_elements_48_aligned.csv')
CORPUS = raw('raw', 'regulations', 'articles.jsonl')

corpus = ArticleCorpus(CORPUS)
index = CitationIndex(corpus)

gold = {r["item_id"]: r for r in csv.DictReader(open(A1, encoding="utf-8-sig"))}
shutil.copy(ITEMS, BACKUP)

items = [json.loads(l) for l in open(ITEMS, encoding="utf-8") if l.strip()]
updated = missing = 0
cited_total = 0
for it in items:
    if it.get("qtype") != "element_short":
        continue
    g = gold.get(it["item_id"])
    if not g:
        continue
    it["gold"]["elements"] = [e.strip() for e in re.split(r"[；;\n]", g.get("要素(3~6条)", "")) if e.strip()]
    arts = [x.strip() for x in re.split(r"[；;\n]", g.get("条款(语料键)", "")) if x.strip() and "|" in x]
    it["gold"]["articles"] = arts
    it["gold"]["board"] = g.get("板块", "").strip()
    it["gold"]["gold_version"] = "adjudicated-consensus"
    cited_total += len(arts)
    for a in arts:
        law, art = a.split("|", 1)
        r = index.check(law, art)
        if not (r["in_corpus"] and r["exists"]):
            missing += 1
            if missing <= 8:
                print(f"  MISSING {it['item_id']}: {a}")
    updated += 1

with open(ITEMS, "w", encoding="utf-8") as f:
    for it in items:
        f.write(json.dumps(it, ensure_ascii=False) + "\n")
print(f"updated {updated} items, {cited_total} article refs, missing in corpus: {missing}")
