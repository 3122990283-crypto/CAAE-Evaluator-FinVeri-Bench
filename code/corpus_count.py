"""Current corpus size: total rows, distinct laws/versions, breakdown by block."""
from _root import raw, RAW_ROOT
import json
from collections import Counter, defaultdict

rows = [json.loads(l) for l in open(raw('raw', 'regulations', 'articles.jsonl'), encoding="utf-8") if l.strip()]
print(f"总条文数: {len(rows)}")
print(f"law_id (版本) 数: {len({r['law_id'] for r in rows})}")

blocks = Counter()
per_law = defaultdict(int)
for r in rows:
    lid = r["law_id"]
    per_law[lid] += 1
    if "解释第" in lid:
        blocks["企业会计准则解释 (第1-20号)"] += 1
    elif lid.startswith("企业会计准则"):
        blocks["企业会计准则 CAS (准则正文)"] += 1
    elif "深圳证券交易所" in lid:
        blocks["深交所上市规则"] += 1
    else:
        blocks["法律 / 行政法规 / 证监会令等"] += 1

for k, v in blocks.most_common():
    print(f"  {k}: {v}")

# 人工标注覆盖
human = sum(1 for r in rows if r.get("annotated_by") == "human-v1")
print(f"\n人工确认条文: {human}")
print(f"有 subject_scope 的条文: {sum(1 for r in rows if r.get('subject_scope'))}")

# dist of laws in the generic block
gen = [lid for lid in per_law if not ("解释第" in lid or lid.startswith("企业会计准则") or "深圳证券交易所" in lid)]
print(f"\n基础法律块 ({len(gen)} 个版本):")
for lid in sorted(gen):
    print(f"  {per_law[lid]:4d}  {lid}")
