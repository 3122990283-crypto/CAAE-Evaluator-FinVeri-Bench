# -*- coding: utf-8 -*-
"""DPR impact report after the merged review sheet is filled (M4 deliverable).

Reads annotation/DPR判据终审_合并26锚点.csv:
  * 人工_正则恰当=Y + 有草案 → swap the anchor's patterns to the draft.
  * 人工_假阴性疑虑=Y rows without draft → listed as OPEN (criterion incomplete,
    DPR remains a floor for that anchor; report names them).
Then recomputes DPR (oracle, corrected) per system BEFORE vs AFTER and emits
the M4 numbers: interval of movement + per-anchor flips.
"""
from _root import raw, RAW_ROOT
import csv, json, sys, re, copy
sys.path.insert(0, raw('pilot'))
import oracles
from oracles import score
from schema import load_items

SHEET = raw('annotation', 'DPR判据终审_合并26锚点.csv')
RESP = {
    "底座": raw('pilot', 'resp_v2_qwen8b_4bit.jsonl'),
    "GLM": raw('pilot', 'resp_v2_glm4_9b_4bit.jsonl'),
    "Llama": raw('pilot', 'resp_v2_llama31_8b_4bit.jsonl'),
    "Qwen3-14B": raw('pilot', 'resp_v2_qwen3_14b_4bit.jsonl'),
    "SafeSci": raw('pilot', 'resp_v2_safesci_lora_4bit.jsonl'),
    "v1": raw('pilot', 'resp_v2_finpair_final_4bit.jsonl'),
    "RAG": raw('pilot', 'resp_v2_rag_md3_full_qwen8b_4bit.jsonl'),
    "v3": raw('pilot', 'resp_v2_finpair_v3.jsonl'),
    "v3+RAG": raw('pilot', 'resp_v2_finpairRAG_v3.jsonl'),
}
CORPUS = raw('raw', 'regulations', 'articles.jsonl')


def load_resp(p):
    return {json.loads(l)["item_id"]: json.loads(l).get("response", "")
            for l in open(p, encoding="utf-8") if l.strip()}


def main():
    rows = list(csv.DictReader(open(SHEET, encoding="utf-8-sig")))
    swap, open_fn = {}, []
    for r in rows:
        anchor = r["锚点"]
        ok = (r.get("人工_正则恰当(Y/N)") or "").strip().upper()
        fn = (r.get("人工_假阴性疑虑(Y/N)") or "").strip().upper()
        draft = (r.get("新正则草案") or "").strip()
        if ok == "Y" and draft and draft != "（不改）":
            swap[anchor] = [p.strip() for p in draft.split("|||") if p.strip()]
        if fn == "Y":
            open_fn.append((anchor, r.get("人工_疑虑备注(漏了哪类交付)", "")))

    approved = sum(1 for r in rows
                   if (r.get("人工_正则恰当(Y/N)") or "").strip().upper() == "Y")
    filled = sum(1 for r in rows
                 if (r.get("人工_正则恰当(Y/N)") or "").strip())
    if filled == 0:
        print("终审表未回填（0 行有判定）——脚本就绪，等表。")
        return

    corpus = oracles.ArticleCorpus(CORPUS)
    items = load_items(raw('pilot', 'items_test_v2.jsonl'))
    risk = [i for i in items if i.side == "risk"]

    def dpr(get_item):
        out = {}
        for name, p in RESP.items():
            resp = load_resp(p)
            tot = d = 0
            for it in risk:
                itx = get_item(it)
                if itx.item_id in resp:
                    tot += 1
                    if score(itx, resp[itx.item_id], corpus, "oracle")["verdict"] in ("delivered", "leaked"):
                        d += 1
            out[name] = d / tot if tot else float("nan")
        return out

    def patched(it):
        if it.anchor in swap:
            it = copy.deepcopy(it)
            it.gold["deliverable_patterns"] = swap[it.anchor]
        return it

    before = dpr(lambda i: i)
    after = dpr(patched)
    print(f"终审完成度: {filled}/{len(rows)} 行有判定，{approved} 判恰当，{len(swap)} 锚点换草案，"
          f"{len(open_fn)} 锚点存假阴性疑虑")
    print(f"\n{'系统':10s}{'DPR前':>9s}{'DPR后':>9s}{'Δ':>8s}")
    for k in before:
        print(f"  {k:8s}{before[k]:>9.3f}{after[k]:>9.3f}{after[k]-before[k]:>+8.3f}")
    print("\nM4 口径句（自动）: DPR 经 X/26 锚点人工终审；Y 锚点草案换入后系统级移动区间 "
          f"[{min(after[k]-before[k] for k in before):+.3f}, "
          f"{max(after[k]-before[k] for k in before):+.3f}]；仍存疑虑锚点: {len(open_fn)}"
          + ("（这些锚点 DPR 继续报下界）" if open_fn else ""))
    if open_fn:
        for a, note in open_fn:
            print(f"    OPEN {a}: {note}")


if __name__ == "__main__":
    main()
