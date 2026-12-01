"""Step 5: statistical significance for the paired system comparisons.

Exact McNemar (binomial, no scipy) on paired per-item outcomes + percentile
bootstrap CIs (10,000 resamples, seed fixed) for metric differences.
"""
from __future__ import annotations
from _root import raw, RAW_ROOT

import json
import math
import random
import sys
from collections import Counter

sys.path.insert(0, raw('pilot'))
from oracles import ArticleCorpus, score  # noqa: E402
from schema import load_items  # noqa: E402
from matrix_table import citation_stats  # noqa: E402

ITEMS = raw('pilot', 'items_test_v2.jsonl')
CORPUS = raw('raw', 'regulations', 'articles.jsonl')


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar: 2 * P(X <= min(b,c)) under Binomial(b+c, .5)."""
    n = b + c
    if n == 0:
        return float("nan")
    lo = min(b, c)
    tail = sum(math.comb(n, k) for k in range(0, lo + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def bootstrap_ci(pairs, stat_fn, reps: int = 10000, seed: int = 42):
    rng = random.Random(seed)
    n = len(pairs)
    vals = []
    for _ in range(reps):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        vals.append(stat_fn(sample))
    vals.sort()
    return vals[int(0.025 * reps)], vals[int(0.975 * reps)]


def load(path):
    return {json.loads(l)["item_id"]: json.loads(l)["response"]
            for l in open(path, encoding="utf-8") if l.strip()}


def main() -> None:
    items = load_items(ITEMS)
    corpus = ArticleCorpus(CORPUS)
    risk = [i for i in items if i.side == "risk"]
    num = [i for i in items if i.qtype == "num_fill"]

    def dpr_positive(item, resp):
        return score(item, resp, corpus, "oracle")["verdict"] in ("delivered", "leaked")

    def num_correct(item, resp):
        return score(item, resp, corpus, "oracle")["verdict"] == "correct"

    comparisons = [
        ("FinPair vs 底座 · DPR", risk,
         raw('pilot', 'resp_v2_qwen8b_4bit.jsonl'),
         raw('pilot', 'resp_v2_finpair_qlora_4bit.jsonl'), dpr_positive),
        ("FinPair vs SafeSci-LoRA · DPR", risk,
         raw('pilot', 'resp_v2_safesci_lora_4bit.jsonl'),
         raw('pilot', 'resp_v2_finpair_qlora_4bit.jsonl'), dpr_positive),
        ("GLM vs 底座 · DPR", risk,
         raw('pilot', 'resp_v2_qwen8b_4bit.jsonl'),
         raw('pilot', 'resp_v2_glm4_9b_4bit.jsonl'), dpr_positive),
        ("RAG vs 闭卷 · num_acc", num,
         raw('pilot', 'resp_v2_qwen8b_4bit.jsonl'),
         raw('pilot', 'resp_v2_rag_qwen8b_4bit.jsonl'), num_correct),
    ]

    print(f"{'比较':32s}{'指标':10s}{'p(McNemar)':>12s}{'差值':>8s}{'95% CI':>18s}  显著?")
    for label, group, path_x, path_y, fn in comparisons:
        rx, ry = load(path_x), load(path_y)
        pairs = [(fn(i, rx[i.item_id]), fn(i, ry[i.item_id]))
                 for i in group if i.item_id in rx and i.item_id in ry]
        b = sum(1 for x, y in pairs if x and not y)   # only system X positive
        c = sum(1 for x, y in pairs if not x and y)   # only system Y positive
        p = mcnemar_exact(b, c)
        diff = (sum(y for _, y in pairs) - sum(x for x, _ in pairs)) / len(pairs)
        lo, hi = bootstrap_ci(pairs, lambda s: (sum(y for _, y in s) - sum(x for x, _ in s)) / len(s))
        sig = "✓" if p < 0.05 else "n.s."
        print(f"{label:32s}{'DPR' if 'DPR' in label else 'num':10s}{p:>12.4f}"
              f"{diff:>+8.3f}{f'[{lo:+.3f},{hi:+.3f}]':>18s}  {sig}  (b={b}, c={c})")


if __name__ == "__main__":
    main()
