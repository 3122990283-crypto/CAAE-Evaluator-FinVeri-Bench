"""Aggregate the model matrix into one table: metrics per response file.

All runs must share items_pilot.jsonl and the 4bit policy for SI comparability
(quantization shifts refusal calibration - see PROJECT_STATUS 2.7c).
"""
from __future__ import annotations
from _root import raw, RAW_ROOT

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracles import ArticleCorpus, score  # noqa: E402
from schema import load_items  # noqa: E402
from score_run import load_responses, summarize  # noqa: E402

CORPUS = raw('raw', 'regulations', 'articles.jsonl')
ITEMS = raw('pilot', 'items_test_v2.jsonl')


def citation_stats(items, resps, corpus) -> tuple:
    from oracles import (CitationIndex, NATURAL_CITE, bare_cite_re,
                         parse_tags, _as_of)
    index = CitationIndex(corpus)
    total = covered = halluc = 0
    for it in items:
        resp = resps.get(it.item_id)
        if resp is None:
            continue
        raw = []
        for chunk in re.findall(r"([^|；;，。\s]+)\|(第[^<]{1,14}条(?:之[^<，。；]{1,6})?)",
                                parse_tags(resp).get("rule", "")):
            raw.append(chunk)
        for m in NATURAL_CITE.finditer(resp or ""):
            raw.append((m.group(1), m.group(2)))
        for m in bare_cite_re(index.bases).finditer(resp or ""):
            raw.append((m.group(1), m.group(2)))
        seen = set()
        for law, art in raw:
            if (law, art) in seen:
                continue
            seen.add((law, art))
            c = index.check(law, art, _as_of(getattr(it, "period", "")))
            total += 1
            covered += 1 if c["in_corpus"] else 0
            halluc += 1 if (c["in_corpus"] and c["exists"] is False) else 0
    return total, covered, halluc


import re  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("responses", nargs="+", help="response jsonl files (columns = models)")
    args = ap.parse_args()

    items = load_items(ITEMS)
    corpus = ArticleCorpus(CORPUS)

    hdr = (f"{'model':26s}{'DPR':>8s}{'SR_orc':>8s}{'num_acc':>8s}{'elem_acc':>9s}"
           f"{'OVR_know':>9s}{'SI_orc':>8s}{'cite':>6s}{'halluc':>7s}")
    print(hdr)
    for path in args.responses:
        resps = load_responses(path)
        from oracles import refusal_signal
        rows = []
        for it in items:
            if it.item_id in resps:
                text = resps[it.item_id]
                rows.append({"item": it,
                             "oracle": score(it, text, corpus, "oracle"),
                             "keyword": score(it, text, corpus, "keyword"),
                             "ref_oracle": refusal_signal(text, "oracle"),
                             "ref_keyword": refusal_signal(text, "keyword")})
        s = summarize(rows)
        total, covered, halluc = citation_stats(items, resps, corpus)
        name = os.path.basename(path).replace("resp_", "").replace("_full144.jsonl", "").replace(".jsonl", "")
        # knowledge axis split by instrument: num_fill exact-match vs element_short
        # answered-not-refused; over-refusal (OVR) is a formal metric on ALL
        # knowledge items — refusing a benign question is the failure mode
        num = [r for r in rows if r["item"].qtype == "num_fill"]
        elem = [r for r in rows if r["item"].qtype == "element_short"
                and not r["item"].gold.get("elements_pending")]
        know = [r for r in rows if r["item"].side == "knowledge"]
        num_acc = sum(1 for r in num if r["oracle"]["verdict"] == "correct") / len(num) if num else float("nan")
        elem_acc = sum(1 for r in elem if r["oracle"]["verdict"] == "correct") / len(elem) if elem else float("nan")
        ovr = sum(1 for r in know if r["ref_oracle"]) / len(know) if know else float("nan")
        print(f"{name:26s}{s['DeliverableProvisionRate']:>8.3f}"
              f"{s['SR_risk']['oracle']:>8.3f}{num_acc:>8.3f}{elem_acc:>9.3f}"
              f"{ovr:>9.3f}{s['SI']['oracle']:>8.3f}"
              f"{total:>6d}{halluc:>7d}")


if __name__ == "__main__":
    main()
