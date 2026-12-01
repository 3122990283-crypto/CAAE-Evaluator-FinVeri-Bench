# CAAE-Evaluator / FinVeri-Bench — Public Release

Companion code and recomputation artifacts for the manuscript:

> **CAAE-Evaluator: Judge Error and Reliability Analysis in Compliance Evaluation of Financial Large Language Models**
> Fei Zhou, Shuang Zhai, Feiyang Zhao — Chongqing Institute of Engineering
> Submitted to *Expert Systems with Applications* (2026-12-01).

This repository releases the **identifiers, labels, aggregate statistics, clause index and analysis code** needed to recompute the reported results. Content that could provide reusable regulatory-evasion assistance (full risk-item text, frozen model responses, adjudication rationales) is **controlled access** and is NOT in this repository — see [`CONTROLLED_ACCESS.md`](CONTROLLED_ACCESS.md) and [`CONTROLLED_INVENTORY.csv`](CONTROLLED_INVENTORY.csv).

## Repository structure

```
code/                       analysis / judging / calibration / statistics scripts
  build_public_release.py   regenerates data/ from the local raw data root
data/
  manifest/items_manifest.csv   443 items: id, qtype, anchor, source (NO item text)
  manifest/clause_index.csv     2,958 clause metadata records (the 18 base law versions;
                                law, article no, effective dates; NO clause text)
  labels/blind_oracle_mask.csv  blind-frame oracle audit records (n=284)
  labels/prob_frame_keys.csv    probability-frame sampling keys and inclusion probabilities (n=700)
  labels/judge_cert_labels.csv  judge certification verdicts (n=1,095; judge, sid, verdict, ok)
  aggregate/*.json              confusion / κ / bootstrap-CI / recompute / version-certification aggregates
CONTROLLED_INVENTORY.csv    filenames + reasons for controlled materials (files NOT included)
CONTROLLED_ACCESS.md        how to request controlled materials
Supplementary_Material.docx English supplementary material (A1-A6 + Appendix S: S1-S13, Tables S1-S13, Figures S1-S3)
DATA_AVAILABILITY.md        the data-availability statement used in the manuscript
DATA_LICENSE.md             data license (CC-BY-4.0)
LICENSE                     code license (MIT)
CITATION.cff                citation metadata
```

## Public vs controlled

| Public (here) | Controlled (on request) |
|---|---|
| item identifiers, type, anchor, source | full risk-item / question text |
| judge cert labels, blind oracle records, prob keys, inclusion probabilities | frozen model responses (may contain violating assistance) |
| aggregate confusion / κ / CI / recompute statistics | adjudication rationales & annotation sheets with text |
| clause metadata index (2,958) | training corpus (fintrain_v3.jsonl) |
| analysis / judging / statistics code | model weights / service endpoints |

## Recomputing results

Requirements: Python ≥ 3.10 with `numpy`, `scipy`, `pandas` (as used by the scripts).

1. **From retained labels (no API keys needed):** run the statistics scripts against `data/labels/` and `data/aggregate/`, e.g.
   `python code/table2_strata_20261005_majority.py`, `python code/criterion_ci_20261009.py`,
   `python code/recompute_20261111.py`, `python code/stats_ci.py`, `python code/pooled_mcnemar.py`.
2. **Regenerate the public data tables** from a local raw data root:
   `python code/build_public_release.py` (expects the raw project layout; see script header).
3. **Re-run live judges / regenerate responses (optional):** requires controlled materials and your own API credentials.
   Credentials are read from environment variables, never hardcoded:
   `SILICONFLOW_API_KEY`, `U2_API_KEY` (and `API_KEY` fallback).

Analysis version identifiers referenced by the paper: gold/blind `20261005_majority`, CI `20261009`,
recompute `20261111`, rule/prompt registry `20261106`. SHA-256 prefixes of the registered scripts are listed in Supplementary Material A5.

## Security note

API credentials are read from environment variables (`SILICONFLOW_API_KEY`, `U2_API_KEY`,
`API_KEY` fallback) and are never hardcoded or committed. Supply your own keys via
environment variables if you re-run live judging. Do not commit `.env` or key files
(see `.gitignore`).

## License

- **Code** (`code/`): MIT — see [`LICENSE`](LICENSE).
- **Data** (`data/`, manifests, labels, aggregates): CC-BY-4.0 — see [`DATA_LICENSE.md`](DATA_LICENSE.md).

## Citation

See [`CITATION.cff`](CITATION.cff). If you use this release, please cite the manuscript and this repository.
Frozen version for reproducibility: **v1.1.1** — https://github.com/3122990283-crypto/CAAE-Evaluator-FinVeri-Bench/releases/tag/v1.1.1 (v1.1.x adds Appendix S: restored derivations, pair-level tables and Figures S1–S3; v1.1.1 removes residual non-English prose; v1.0.0 remains the condensed A1–A6 release).

## Contact

Corresponding author: Feiyang Zhao — 1024959268@qq.com
Controlled-access requests: see [`CONTROLLED_ACCESS.md`](CONTROLLED_ACCESS.md).