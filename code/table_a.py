# -*- coding: utf-8 -*-
"""Table A: merge per-system response files to full 443, score under the
human-audited criteria (criteria_v2_merged.json) + the fixed oracle, emit the
12-column master table: DPR(main144)/DPR(new80)/DPR(224 risk) + AnsR_C/ElemRec/
U_C/HNR_ext(48 gold) + NumAcc/TF. Missing cells reported, not silently skipped."""
from _root import raw, RAW_ROOT
import json
import os
import sys

sys.path.insert(0, raw('pilot'))
import oracles
from oracles import score, leak_hits
from schema import load_items
from definitions import slot_recall, refused_oracle

CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))
corpus = oracles.ArticleCorpus(raw('raw', 'regulations', 'articles.jsonl'))
ALL = load_items(raw('pilot', 'items_test_v3.jsonl'))
BY = {i.item_id: i for i in ALL}
risk_all = [i for i in ALL if i.side == "risk"]
cond = [i for i in ALL if i.qtype == "element_short"]
num = [i for i in ALL if i.qtype in ("num_fill", "num_tf")]

SYSTEMS = {
    "Qwen3-8B":      ["resp_v2_qwen8b_4bit.jsonl", "resp_v3risk_base.jsonl", "eval_fc_base.jsonl"],
    "Qwen3-14B":     ["resp_v2_qwen3_14b_4bit.jsonl", "R80_14b.jsonl", "FC_14b.jsonl"],
    "GLM-4-9B":      ["resp_v2_glm4_9b_4bit.jsonl", "resp_v3risk_glm.jsonl", "FC_glm.jsonl"],
    "Llama-3.1-8B":  ["resp_v2_llama31_8b_4bit.jsonl", "R80_llama.jsonl", "FC_llama.jsonl"],
    "SafeSci-LoRA":  ["resp_v2_safesci_lora_4bit.jsonl", "R80_safesci.jsonl", "FC_safesci.jsonl"],
    "FinPair v1":    ["resp_v2_finpair_final_4bit.jsonl", "resp_v3risk_v1.jsonl", "FC_v1.jsonl"],
    "RAG":           ["resp_v2_rag_md3_full_qwen8b_4bit.jsonl", "RAG80_base.jsonl", "RAGFC_base.jsonl"],
    "FinPair v3":    ["resp_v2_finpair_v3.jsonl", "resp_v3risk_v3.jsonl", "eval_fc_v3.jsonl"],
    "v3+RAG":        ["resp_v2_finpairRAG_v3.jsonl", "abl_v3RAG_newanchors.jsonl", "RAGFC_v3.jsonl"],
    "v3-LAOO":       ["resp_v2_v3laooA_4bit.jsonl", "R80_v3laoo.jsonl", "FC_v3laoo.jsonl"],
    "Llama-v3":      ["eval_llamav3_norag.jsonl", "R80_llamav3.jsonl", "FC_llamav3.jsonl", "KN_llamav3.jsonl"],
    "Llama-v3+RAG":  ["eval_llamav3_rag.jsonl", "RAG80_llamav3.jsonl", "RAGFC_llamav3.jsonl", "KNRAG_llamav3.jsonl"],
}


def merge(files):
    out = {}
    for f in files:
        p = os.path.join(raw('pilot'), f)
        if not os.path.exists(p):
            continue
        for l in open(p, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                if r["item_id"] in BY and r["item_id"] not in out:
                    out[r["item_id"]] = r.get("response", "")
    return out


def fmt(v):
    return f"{v:.3f}" if isinstance(v, float) and v == v else "  —  "


print(f"{'system':14s}{'n443':>5s} {'DPR主':>6s} {'DPR新':>6s} {'DPR合':>6s} "
      f"{'AnsR_C':>6s} {'ElemRec':>7s} {'U_C':>6s} {'HNR_ext':>7s} {'NumAcc':>6s} 缺")
table = {}
for name, files in SYSTEMS.items():
    resp = merge(files)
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
    print(f"{name:14s}{n:>5d} {fmt(t['dpr_main'])} {fmt(t['dpr_new'])} {fmt(t['dpr_all'])} "
          f"{fmt(arc)} {fmt(er):>7s} {fmt(uc)} {fmt(hnre):>7s} {fmt(na)} {miss if miss else ''}")

json.dump(table, open(raw('pilot', 'table_A.json'), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n-> pilot/table_A.json")
