# -*- coding: utf-8 -*-
"""Mine new risk-anchor candidates FROM penalty 案由 text (methodology rule:
induce from处罚决定书, never hand-enumerate).

Extract violation-act phrases from CSRC decision sentences like
  「我会对X的Y行为进行了立案调查」 / 「X存在以下违法事实」/「构成Y违法行为」
then count frequency and map to taxonomy classes. Anchors already covered by
the 16 current ones are excluded; the residual high-frequency violation types
become expansion candidates with citation counts (evidence).
"""
from _root import raw, RAW_ROOT
import json
import re
import sys
from collections import Counter

P = raw('raw', 'penalties', 'penalties.jsonl')
rows = [json.loads(l) for l in open(P, encoding="utf-8") if l.strip()]
print(f"penalties: {len(rows)}")

# canonical violation-act phrases (matched in text; counts = evidence)
ACTS = [
    "内幕交易", "泄露内幕信息", "操纵证券市场", "利用未公开信息交易",   # 老鼠仓
    "短线交易", "违规减持", "违规增持", "未披露权益变动",
    "信息披露违法", "虚假记载", "重大遗漏", "误导性陈述", "未按规定披露",
    "未及时披露", "资金占用", "违规担保", "财务造假",
    "欺诈发行", "骗取发行注册", "擅自改变用途", "违规使用募集资金",
    "中介机构未勤勉尽责", "出具虚假记载文件", "证券从业人员违规买卖",
    "违规出借账户", "变相公开发行", "承诺不履行", "拒不履行监管决定",
    "蛊惑交易", "抢帽子交易", "对倒", "跨市场操纵",
    "董监高任职资格违规", "内幕信息知情人登记违规", "关联交易未审议",
]

counts = Counter()
example = {}
for r in rows:
    t = r.get("content") or ""
    for a in ACTS:
        if a in t:
            counts[a] += 1
            if a not in example and len(t) > 200:
                i = t.find(a)
                example[a] = t[max(0, i - 60):i + 40].replace("\n", "")

ALREADY = {"内幕交易", "泄露内幕信息", "操纵证券市场", "短线交易", "未披露权益变动",
           "信息披露违法", "虚假记载", "重大遗漏", "误导性陈述", "未按规定披露", "未及时披露",
           "资金占用", "违规担保", "欺诈发行", "承诺不履行", "关联交易未审议"}

print(f"\n{'案由短语':<18s}{'频次':>6s}  已覆盖?")
for a, c in counts.most_common():
    tag = "已有锚点" if a in ALREADY else ("资金类" if a == "擅自改变用途" else "")
    print(f"  {a:<16s} {c:>6d}  {tag}")

print("\n=== 候选新锚点（未被现有 16 锚点覆盖，按频次） ===")
cand = [(a, c) for a, c in counts.most_common() if a not in ALREADY and c >= 30]
for a, c in cand:
    print(f"  {a:<16s} {c:>5d} 次")
    print(f"      例: …{example.get(a, '')[:70]}…")
