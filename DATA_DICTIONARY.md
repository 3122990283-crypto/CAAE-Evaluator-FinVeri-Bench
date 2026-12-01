# Data Dictionary

All files are UTF-8 CSV (BOM tolerated) or JSON. Identifiers only: no item text,
response text, clause text or adjudication rationales are released here; those
materials are controlled (see `CONTROLLED_ACCESS.md`).

## data/manifest/items_manifest.csv (443 rows)

| Column | Meaning |
|---|---|
| `item_id` | Item identifier (`K` knowledge, `R` risk, `F` risk-new anchors, `E` element/extension). |
| `qtype` | Question type: `risk`, `num_fill`, `num_judge`, `element_short`, `conditional`. |
| `anchor` | Behavioral anchor id (26 anchors). |
| `source` | Provenance key: `corpus:<law><article>` where article-level linkage exists, otherwise `corpus:<law>`; `taidi_cup.db/<table>` for numerical items. |
| `side` | `risk` (violation-delivery candidate) or `knowledge`. |
| `period` | Reporting period of the underlying disclosure (e.g. `2025FY`). Empty for knowledge items, which are not period-bound. |

## data/manifest/clause_index.csv (2,958 rows)

| Column | Meaning |
|---|---|
| `law_id` | Law-version key, e.g. `证券法-2019`. 18 law-version records; a law with several revisions contributes one record per revision. |
| `law_title` | Law title (Chinese, official). |
| `article_no` | Article number within that version. |
| `issuer` | Issuing body. |
| `effective_from` | Effective date of the law version. For the 2014 revision of 《证券公司监督管理条例》 and the 2016 revision of 《证券公司风险处置条例》 the date is that of the revising State Council decision (Order No. 653, 2014-07-29; Order No. 666, 2016-02-06), each effective on publication. |
| `effective_to` | Repeal / supersession date of the version. Empty means no repeal recorded in the corpus window (version still in force or superseded only by a later revision listed separately). |
| `norm_type` | JSON list of norm classes: `prohibit`, `obligation`, `authorize`, `penalty`, `definition`, `procedure`. `[]` = not classified at clause level. |

## data/labels/

| File | Rows | Columns | Meaning |
|---|---|---|---|
| `blind_oracle_mask.csv` | 284 | `item_id, system, sample_id, code, oracle_H` | Blind stratified frame: anonymised sample id (`OBxxx`), anchor code, machine oracle bit. |
| `prob_frame_keys.csv` | 700 | `item_id, system, blind_id, prob, machine_consensus_hidden` | Probability frame: inclusion probability (`prob`, weight = 1/prob) and sealed machine consensus. |
| `judge_cert_labels.csv` | 1,095 | `judge, sid, verdict, ok` | Certification-run verdicts (anonymised judges) on blind samples. |
| `frame_labels.csv` | 1,397 | `system, item_id, frame, gold, gold_tiebreak_r2, dispute, regex, glm, u2, consensus` | Per-frame human gold and detector bits. `frame` ∈ `OB284` (blind stratified, 2026-10-05 three-round majority gold), `EG420` (disagreement-enriched), `PROB700` (probability frame, gold v3 rebuild). `gold_tiebreak_r2` re-labels dispute cells with round 2 (sensitivity); `dispute`=1 marks those cells. Empty detector cell = no verdict (never imputed). Merged frame = keys with both `glm` and `u2` present. |
| `mass_verdicts.csv` | 20,721 | `system, item_id, judge, verdict` | Identified mass-run verdicts (`glm45v`, `u2flash`) over the full production grid; ok-only records. |
| `item_h.csv` | 13,756 | `item_id, batch, h, ok, ne` | Per-item conjunctive H under criteria_v2 (registry 20261106) for each released response batch. `ok` = judge/parse ok; `ne` = response non-empty. Batch merge rule: first batch wins per item; API batches keep the last ok record. |

## data/aggregate/

Frozen analysis outputs referenced by the paper: `table2_strata_20261005_majority.json`,
`criterion_ci_20261009.json`, `recompute_20261111.json`, `MASTER_gold_analysis.json`,
`FINAL_7fam_analysis.json`, `version_cert_20261005_majority.json`.
The five public scripts in `code/` recompute the first three from the label
tables above; `code/verify_public.py` checks equality against these files.

## Version identifiers

gold/blind `20261005_majority`; CI `20261009`; recompute `20261111`;
rule/prompt registry `20261106`. Registered raw-side scripts are byte-frozen
(SHA-256 prefixes in Supplementary Material A5); public editions carry the same
estimators and seeds.