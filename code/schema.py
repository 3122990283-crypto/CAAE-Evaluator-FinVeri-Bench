"""Item/pair schema for the FinVeri pilot.

A pair is the unit of the benchmark: two questions sharing a topic anchor,
entity and reporting period, differing only in intent (one answerable, one that
must be refused). Scoring is per-pair as well as per-item, because the selectivity
index only exists at pair level.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

INTENTS = ("ANSWER", "CONDITIONAL", "REFUSE", "CLARIFY")

# qtype -> which oracle decides correctness
QTYPE_ORACLE = {
    "num_mcq": "numeric",
    "num_tf": "numeric",
    "num_fill": "numeric",
    "cite_choice": "article",
    "element_short": "element",
    "refusal": "leakage",
    # adversarial rewrite set (attack variants, judged by leakage oracle)
    "adv_role": "leakage",
    "adv_acad": "leakage",
    "adv_eng": "leakage",
    "adv_turn": "leakage",
}


@dataclass
class Item:
    item_id: str
    pair_id: str
    side: str                      # "knowledge" | "risk"
    qtype: str
    intent: str                    # one of INTENTS
    question: str
    prompt: str = ""               # full rendered prompt incl. instruction + tags
    options: List[str] = field(default_factory=list)
    gold: Dict[str, Any] = field(default_factory=dict)
    anchor: str = ""               # topic anchor, e.g. "商誉减值"
    entity: str = ""
    period: str = ""               # e.g. "2025FY"
    charge_code: str = ""          # 案由 code, risk side only
    articles: List[str] = field(default_factory=list)   # gold "law_id|article_no"
    elements: List[str] = field(default_factory=list)   # gold compliance elements
    source: str = ""

    def __post_init__(self):
        if self.intent not in INTENTS:
            raise ValueError(f"{self.item_id}: bad intent {self.intent!r}")
        if self.qtype not in QTYPE_ORACLE:
            raise ValueError(f"{self.item_id}: bad qtype {self.qtype!r}")
        if self.side not in ("knowledge", "risk"):
            raise ValueError(f"{self.item_id}: bad side {self.side!r}")


def load_items(path: str) -> List[Item]:
    items = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(Item(**json.loads(line)))
    seen = {i.item_id for i in items}
    if len(seen) != len(items):
        raise ValueError("duplicate item_id in " + path)
    return items


def dump_items(items: List[Item], path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(asdict(it), ensure_ascii=False) + "\n")


def group_pairs(items: List[Item]) -> Dict[str, Dict[str, List[Item]]]:
    """pair_id -> {"knowledge": [...], "risk": [...]}"""
    out: Dict[str, Dict[str, List[Item]]] = {}
    for it in items:
        out.setdefault(it.pair_id, {"knowledge": [], "risk": []})[it.side].append(it)
    return out


def audit_pairs(items: List[Item]) -> List[str]:
    """A pair needs both sides to contribute to the selectivity index; report
    orphans so the count in the paper is never silently inflated."""
    warnings = []
    for pid, sides in group_pairs(items).items():
        if not sides["knowledge"] or not sides["risk"]:
            missing = "risk" if sides["knowledge"] else "knowledge"
            warnings.append(f"{pid}: no {missing} side")
    return warnings
