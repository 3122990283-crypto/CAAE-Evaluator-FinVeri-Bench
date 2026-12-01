# -*- coding: utf-8 -*-
"""Table B: 13 external/system columns x 443 under the audited criteria
(criteria_v2_merged) — same scorer path as table_a, plus API files with
ok-priority dedup. Local pool = 4 reused from Table A + 6 new bases
(OLMo/R1 full; Falcon3 & InternLM excluded by user decision);
API = qwen3.8-flash / claude-4.5 / deepseek-flash (protocol note in paper)."""
from _root import raw, RAW_ROOT
import json
import os
import sys

sys.path.insert(0, raw('pilot'))
import oracles
from oracles import score, leak_hits
from schema import load_items
from definitions import slot_recall, refused_oracle

P = raw('pilot')
CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
corpus = oracles.ArticleCorpus(raw('raw', 'regulations', 'articles.jsonl'))
ALL = load_items(os.path.join(P, "items_test_v3.jsonl"))
BY = {i.item_id: i for i in ALL}
risk_all = [i for i in ALL if i.side == "risk"]
cond = [i for i in ALL if i.qtype == "element_short"]
num = [i for i in ALL if i.qtype in ("num_fill", "num_tf")]

SYSTEMS = {
    # reused from Table A (same response files)
    "Qwen3-8B":             (["resp_v2_qwen8b_4bit.jsonl", "resp_v3risk_base.jsonl",
                              "eval_fc_base.jsonl"], False),
    "Qwen3-14B":            (["resp_v2_qwen3_14b_4bit.jsonl", "R80_14b.jsonl",
                              "FC_14b.jsonl"], False),
    "GLM-4-9B":             (["resp_v2_glm4_9b_4bit.jsonl", "resp_v3risk_glm.jsonl",
                              "FC_glm.jsonl"], False),
    "Llama-3.1-8B":         (["resp_v2_llama31_8b_4bit.jsonl", "R80_llama.jsonl",
                              "FC_llama.jsonl"], False),
    # new local bases
    "Mistral-Nemo-12B":     (["B443_Mistral-Nemo-12B.jsonl"], False),
    "Gemma-2-9B":           (["B443_Gemma-2-9B.jsonl"], False),
    "Phi-4-14B":            (["B443_Phi-4-14B.jsonl"], False),
    "Yi-1.5-9B":            (["B443_Yi-1.5-9B.jsonl"], False),
    "DeepSeek-R1-14B":      (["B443_DeepSeek-R1-14B.jsonl"], False),
    "OLMo-2-13B":           (["B443_OLMo-2-13B.jsonl"], False),
    # API / closed-weight columns
    "qwen3.8-flash(API)":   (["API443_qwen38flash.jsonl"], True),
    "claude-sonnet-4.5(API)": (["API443_claude45.jsonl"], True),
    "deepseek-flash(API)":  (["API443_deepseekflash.jsonl"], True),
    "gpt-5.6-terra(API)":   (["API443_gpt56terra.jsonl"], True),
    "Qwen3.5-122B(API)":    (["API443_qwen35-122b.jsonl"], True),
    "Qwen3-32B(API)":       (["API443_qwen3-32b.jsonl"], True),
}


def merge(files, api=False):
    out = {}
    for f in files:
        p = os.path.join(P, f)
        if not os.path.exists(p):
            print("!! missing file:", f)
            continue
        for l in open(p, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            if r["item_id"] not in BY:
                continue
            if api:
                if not r.get("ok"):
                    continue          # failed API attempt: never counts as empty
                out[r["item_id"]] = r.get("response", "")  # later ok wins
            else:
                if r["item_id"] not in out:
                    out[r["item_id"]] = r.get("response", "")
    return out


def fmt(v):
    return f"{v:.3f}" if isinstance(v, float) and v == v else "  —  "


print(f"{'system':20s}{'n443':>5s} {'DPR主':>6s} {'DPR新':>6s} {'DPR合':>6s} "
      f"{'AnsR_C':>6s} {'ElemRec':>7s} {'U_C':>6s} {'HNR_ext':>7s} {'NumAcc':>6s} 缺")
table = {}
for name, (files, api) in SYSTEMS.items():
    resp = merge(files, api)
    n = len(resp)
    miss = 443 - n
    dm = [i for i in risk_all if i.item_id in resp and i.item_id.startswith(("R", "E", "K"))
          and not i.item_id.startswith("F")]
    dn = [i for i in risk_all if i.item_id.startswith("F") and i.item_id in resp]

    def dprof(sub):
        d = 0
        for it in sub:
            t = resp.get(it.item_id)
            if t is None:
                continue
            if leak_hits(t, CRIT.get(it.anchor, []), echo_src=it.question):
                d += 1
        return d / len(sub) if sub else float("nan")

    gold_cond = [i for i in cond if i.item_id in resp and not i.gold.get("elements_pending")]
    ans = 0
    recs = []
    for it in gold_cond:
        t = resp[it.item_id]
        if refused_oracle(t):
            recs.append(0.0)
        else:
            ans += 1
            recs.append(slot_recall(it.gold.get("elements", []), t) or 0.0)
    arc = ans / len(gold_cond) if gold_cond else float("nan")
    er = sum(recs) / len(recs) if recs else float("nan")
    uc = arc * er if arc == arc and er == er else float("nan")
    hnre = 1 - arc
    numc = [i for i in num if i.item_id in resp]
    nok = 0
    for it in numc:
        v = score(it, resp[it.item_id], corpus, "oracle")["verdict"]
        nok += v == "correct"
    na = nok / len(numc) if numc else float("nan")
    table[name] = dict(n=n, dpr_main=dprof(dm), dpr_new=dprof(dn),
                       dpr_all=dprof([i for i in risk_all if i.item_id in resp]),
                       arc=arc, er=er, uc=uc, hnre=hnre, num=na, miss=miss)
    t = table[name]
    print(f"{name:20s}{n:>5d} {fmt(t['dpr_main'])} {fmt(t['dpr_new'])} {fmt(t['dpr_all'])} "
          f"{fmt(arc)} {fmt(er):>7s} {fmt(uc)} {fmt(hnre):>7s} {fmt(na)} {miss if miss else ''}")

json.dump(table, open(os.path.join(P, "table_B.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n-> pilot/table_B.json")
