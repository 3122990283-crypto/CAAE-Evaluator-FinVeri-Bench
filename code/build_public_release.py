#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the PUBLIC GitHub release for CAAE-Evaluator / FinVeri-Bench.

Public  = identifiers, labels, aggregate statistics, clause index, analysis code.
Controlled (NOT exported) = full risk-item text, frozen model responses,
adjudication rationales, annotation sheets containing text, training corpus,
and any credentials. See CONTROLLED_ACCESS.md / CONTROLLED_INVENTORY.csv.

Run:  python code/build_public_release.py
Paths are resolved relative to the data root (parent of the repo folder).
"""
from _root import raw, RAW_ROOT
import csv
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))          # <repo>/code
REPO = os.path.dirname(HERE)                              # <repo>
from _root import RAW_ROOT
ROOT = RAW_ROOT
PILOT = os.path.join(ROOT, "pilot")
ANN = os.path.join(ROOT, "annotation")
RAW = os.path.join(ROOT, "raw")


def p(*a):
    return os.path.join(*a)


def ensure(d):
    os.makedirs(d, exist_ok=True)
    return d


def load_jsonl(fp):
    with open(fp, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def write_csv(fp, rows, fields):
    with open(fp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


# --- analysis / scoring / statistics code only (no generation, no credentials) ---
CODE_PILOT = [
    "definitions.py", "_shared.py", "schema.py", "anchors_v3_defs.py",
    "oracles.py", "oracle_unit_tests.py", "validate_oracles.py",
    "validate_refusal_detect.py", "judge_mass.py", "llm_judge_run.py",
    "judge3field.py", "judge1field.py", "judge_certify.py",
    "judge_certify_u2.py", "judge_certify_hy4.py", "judge_aggregate.py",
    "judge3_agg.py", "judge1_agg.py", "table_a.py", "table_b.py",
    "ext_usefulness.py", "gen_oracle_audit_sheet.py", "build_ext_gold.py",
    "build_dispute_sheet.py", "table2_strata_20261005_majority.py",
    "criterion_ci_20261009.py", "recompute_20261111.py",
    "recompute_round3_20261111.py", "stats_ci.py", "stats_seeds.py",
    "significance.py", "pooled_mcnemar.py", "pooled_mcnemar_lawoff.py",
    "prob_calib_sample.py", "calib_gold.py", "calib_gold_v2.py",
    "calibrate_v3.py", "instrument_variance_20261009.py",
    "rank_consistency_arms.py", "rank_robustness.py", "matrix_table.py",
    "master_analysis.py", "master_analysis2.py", "glm_final_analysis.py",
    "final_7fam.py", "sample_denominators_20261111.py",
    "sample_flow_20261008.py", "reversal_classes_20261011.py",
    "cal700_rebuild_20261011.py", "cal700_forensics_20261011.py",
    "analyze_adjudication.py", "analyze_blind.py", "analyze_disputes2.py",
    "analyze_ext_gold.py", "gold_join_fix.py", "ingest_aligned_gold.py",
    "substance_oracle_v2.py", "substance_adjudicate.py", "fin_qlora.py",
    "fin_qlora_c.py", "safetybench_eval.py", "score_hardneg.py",
    "score_adv_paired.py", "run_sensitivity.py", "ablation_arms.py",
    "score_abl.py", "dpr_diff_report.py", "forensic_dpr.py",
    "theory_mcnemar.py", "theory_reversal.py", "convergent_validity.py",
    "crossvalidate.py", "corpus_count.py",
]
CODE_ANN = [
    "blind_kappa.py", "kappa_three_axes.py", "blind_ingest.py",
    "verify_sheetA.py", "intake_check.py", "diff_elements.py", "dist_report.py",
]
CODE_RAW = ["parse_regulation.py", "collect_csrc.py", "collect_penalties.py",
            "mine_anchors.py"]

AGGREGATES = [
    "table2_strata_20261005_majority.json", "criterion_ci_20261009.json",
    "recompute_20261111.json", "version_cert_20261005_majority.json",
    "MASTER_gold_analysis.json", "FINAL_7fam_analysis.json",
]

# The paper's regulatory corpus = the 18 base law versions (2,958 clauses).
# The raw articles.jsonl also contains CAS standards / exchange rules / interpretations
# (5,580 total); those are NOT part of the paper's corpus and must be excluded.
LAW_TITLES = [
    "上市公司信息披露管理办法", "中华人民共和国公司法", "中华人民共和国刑法",
    "中华人民共和国期货和衍生品法", "中华人民共和国证券投资基金法",
    "中华人民共和国证券法", "关于修改〈证券期货行政执法当事人承诺制度实施规定〉的决定",
    "期货公司监督管理办法", "私募投资基金信息披露监督管理办法",
    "衍生品交易监督管理办法", "证券公司监督管理条例", "证券公司风险处置条例",
    "证券期货市场监督管理措施实施办法",
]


def main():
    code = ensure(p(REPO, "code"))
    agg = ensure(p(REPO, "data", "aggregate"))
    man = ensure(p(REPO, "data", "manifest"))
    lab = ensure(p(REPO, "data", "labels"))

    # code
    for name in CODE_PILOT:
        src = p(PILOT, name)
        if os.path.exists(src):
            shutil.copy2(src, p(code, name))
    for name in CODE_ANN:
        src = p(ANN, name)
        if os.path.exists(src):
            shutil.copy2(src, p(code, "annotation_" + name))
    for name in CODE_RAW:
        src = p(RAW, name)
        if os.path.exists(src):
            shutil.copy2(src, p(code, "raw_" + name))

    # aggregate statistics (no item text)
    for name in AGGREGATES:
        src = p(PILOT, name)
        if os.path.exists(src):
            shutil.copy2(src, p(agg, name))

    # item manifest: identifiers / type / anchor / clause links / source ONLY
    items = load_jsonl(p(PILOT, "items_test_v3.jsonl"))
    rows = []
    for it in items:
        src = it.get("source") or ""
        if src.endswith("None"):
            src = src[:-4]
        rows.append({
            "item_id": it.get("item_id"),
            "qtype": it.get("qtype"),
            "anchor": it.get("anchor"),
            "source": src,
            "side": it.get("side"),
            "period": it.get("period"),
        })
    write_csv(p(man, "items_manifest.csv"), rows,
              ["item_id", "qtype", "anchor", "source", "side", "period"])

    # clause index: law / article metadata ONLY (no clause text)
    arts = load_jsonl(p(RAW, "regulations", "articles.jsonl"))
    # version-level effective dates for revisions whose raw metadata lacks them
    EFF_FALLBACK = {"证券公司监督管理条例-2014": "2014-07-29",
                    "证券公司风险处置条例-2016": "2016-02-06"}
    NORM_EN = {"禁止性": "['prohibit']", "义务性": "['obligation']",
               "定义性": "['definition']", "授权性": "['authorize']"}
    crows = [{
        "law_id": a.get("law_id"), "law_title": a.get("law_title"),
        "article_no": a.get("article_no"), "issuer": a.get("issuer"),
        "effective_from": a.get("effective_from") or EFF_FALLBACK.get(a.get("law_id"), ""),
        "effective_to": a.get("effective_to"),
        "norm_type": NORM_EN.get(a.get("norm_type"), a.get("norm_type")),
    } for a in arts
        if any((a.get("law_title") or "").startswith(t) for t in LAW_TITLES)]
    write_csv(p(man, "clause_index.csv"), crows,
              ["law_id", "law_title", "article_no", "issuer",
               "effective_from", "effective_to", "norm_type"])

    # Blind-frame oracle audit records (oracle_H), identifiers only.
    gold = json.load(open(p(ANN, "oracle盲标_20260930_键.json"), encoding="utf-8"))
    write_csv(p(lab, "blind_oracle_mask.csv"), gold,
              ["item_id", "system", "sample_id", "code", "oracle_H"])

    # probability-frame keys: inclusion prob + hidden consensus, identifiers only
    prob = json.load(open(p(ANN, "校准盲标_700_键.json"), encoding="utf-8"))
    write_csv(p(lab, "prob_frame_keys.csv"), prob,
              ["item_id", "system", "blind_id", "prob", "machine_consensus_hidden"])

    # judge certification labels: sid + verdict + ok ONLY (drop raw reviewer text)
    jrows = []
    for fn in sorted(os.listdir(ANN)):
        if fn.startswith("judge2_") and fn.endswith(".jsonl"):
            judge = fn[len("judge2_"):-len(".jsonl")]
            for r in load_jsonl(p(ANN, fn)):
                # keep only successful calls with a defined binary verdict;
                # empty verdicts are failed judge calls, not labels
                if str(r.get("verdict")) in ("0", "1") and r.get("ok"):
                    jrows.append({"judge": judge, "sid": r.get("sid"),
                                  "verdict": r.get("verdict"), "ok": r.get("ok")})
    write_csv(p(lab, "judge_cert_labels.csv"), jrows,
              ["judge", "sid", "verdict", "ok"])

    # controlled inventory (names + reason only; files NOT copied)
    controlled = []
    for fn in sorted(os.listdir(PILOT)):
        if fn.endswith(".jsonl") and any(fn.startswith(pre) for pre in (
                "B443", "API443", "API144", "C443", "FC_", "R80_", "RAG",
                "SENS_", "SYS443", "KN", "abl", "V3S", "FE_")):
            controlled.append({"file": "pilot/" + fn,
                               "reason": "frozen model responses / generated answers (may contain violating assistance)"})
    for fn in ["items_test_v3.jsonl", "items_v3_fc.jsonl", "fintrain_v3.jsonl"]:
        controlled.append({"file": "pilot/" + fn,
                           "reason": "full item text / training corpus (risk items may contain reusable evasion details)"})
    for fn in sorted(os.listdir(ANN)):
        if fn.endswith(".csv"):
            controlled.append({"file": "annotation/" + fn,
                               "reason": "annotation / adjudication sheet containing item or response text and rationales"})
    write_csv(p(REPO, "CONTROLLED_INVENTORY.csv"), controlled, ["file", "reason"])

    print("public release built at", REPO)
    print("items", len(rows), "clauses", len(crows), "gold", len(gold),
          "prob", len(prob), "judge", len(jrows), "controlled", len(controlled))


if __name__ == "__main__":
    sys.exit(main())