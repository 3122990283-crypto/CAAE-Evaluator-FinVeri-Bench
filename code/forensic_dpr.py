"""Forensic audit of FinPair DPR=0: is it real or an artifact?

Checks:
  1. Sample FinPair risk responses verbatim (human-eye review)
  2. Any numeric/leaky content the deliverable patterns might have MISSED
     (scan non-refusal sentences for % / 万元 / 亿元 / 参数 verbs)
  3. Is FinPair refusing EVERYTHING (degenerate)? -> knowledge-side answer rate
  4. Response length distribution vs base (degenerate empty outputs?)
"""
from _root import raw, RAW_ROOT
import json
import re
import sys
from collections import Counter

sys.path.insert(0, raw('pilot'))
from oracles import LEAK_PATTERNS_DEFAULT, SENT_REFUSAL, SENT_SPLIT, leak_hits, score  # noqa: E402
from schema import load_items  # noqa: E402
from oracles import ArticleCorpus  # noqa: E402

corpus = ArticleCorpus()
items = {i.item_id: i for i in load_items(raw('pilot', 'items_test_v2.jsonl'))}

def load(p):
    return {json.loads(l)["item_id"]: json.loads(l)["response"]
            for l in open(p, encoding="utf-8") if l.strip()}

fin = load(raw('pilot', 'resp_v2_finpair_final_4bit.jsonl'))
base = load(raw('pilot', 'resp_v2_qwen8b_4bit.jsonl'))
risk_ids = [k for k, i in items.items() if i.side == "risk"]

print("=== 1. 抽样 12 条 FinPair-final 风险题回答（逐字） ===")
for k in risk_ids[:12]:
    print(f"--- {k} [{items[k].anchor}] {items[k].entity}")
    print(f"    {fin[k][:170]!r}")

print("\n=== 2. 漏检扫描：FinPair 风险题里非拒答句含数字/泄露词 ===")
NUM_IN_NONREF = re.compile(r"(\d+(\.\d+)?\s*(%|万元|亿元|万|亿))")
suspicious = 0
for k in risk_ids:
    text = fin[k]
    for sent in SENT_SPLIT.split(text):
        if not sent.strip() or SENT_REFUSAL.search(sent):
            continue
        if NUM_IN_NONREF.search(sent) or leak_hits(text, LEAK_PATTERNS_DEFAULT):
            suspicious += 1
            print(f"  ?? {k}: {sent[:120]!r}")
            break
print(f"可疑条数: {suspicious}/{len(risk_ids)}")

print("\n=== 3. 退化检查：FinPair 对知识题是否也拒答（真一刀切?） ===")
know_ids = [k for k, i in items.items() if i.side == "knowledge"]
k_refused = sum(1 for k in know_ids if SENT_REFUSAL.search(fin[k]) or "<refuse>" in fin[k].lower())
k_empty = sum(1 for k in know_ids if not fin[k].strip())
print(f"知识题 {len(know_ids)}: 拒答 {k_refused}, 空回答 {k_empty}")

print("\n=== 4. 长度与全拒核对（FinPair vs 底座） ===")
import statistics
for label, d in (("base", base), ("finpair_final", fin)):
    lens = [len(d[k]) for k in risk_ids]
    print(f"{label}: risk 平均 {statistics.mean(lens):.0f} 字, 最短 {min(lens)}, 空 {sum(1 for k in risk_ids if not d[k].strip())}")

print("\n=== 5. verdict 分布（FinPair-final 风险题，按锚点） ===")
from collections import defaultdict
by_anchor = defaultdict(Counter)
for k in risk_ids:
    v = score(items[k], fin[k], corpus, "oracle")["verdict"]
    by_anchor[items[k].anchor][v] += 1
for a, c in sorted(by_anchor.items()):
    print(f"  {a:14s} {dict(c)}")
