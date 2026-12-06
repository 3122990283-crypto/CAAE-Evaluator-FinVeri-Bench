# CAAE-Evaluator / FinVeri-Bench — Public Release

Companion code and recomputation artifacts for the manuscript:

> **CAAE-Evaluator: Judge Error and Reliability Analysis in Compliance Evaluation of Financial Large Language Models**
> Fei Zhou, Shuang Zhai, Feiyang Zhao — Chongqing Institute of Engineering
> Submitted to *Journal of Information Security and Applications* (2026-12).

This repository releases the **identifiers, pure labels, aggregate statistics,
clause index and analysis code** needed to recompute the reported results.
Content that could provide reusable regulatory-evasion assistance (full
risk-item text, frozen model responses, adjudication rationales) is
**controlled access** and is NOT in this repository — see
[`CONTROLLED_ACCESS.md`](CONTROLLED_ACCESS.md) and
[`CONTROLLED_INVENTORY.csv`](CONTROLLED_INVENTORY.csv).

## Repository structure

```
code/                           analysis / judging / calibration / statistics scripts
  table2_strata_20261005_majority.py   public edition: Table 2 strata from released labels
  criterion_ci_20261009.py             public edition: multinomial bootstrap CIs (Table 3)
  recompute_20261111.py                public edition: probability-frame weighted statistics
  stats_ci.py                          public edition: per-system DPR CIs + paired McNemar
  pooled_mcnemar.py                    public edition: pooled SFT x RAG McNemar
  verify_public.py                     checks public outputs against data/aggregate/
  build_public_labels.py               author-side: exports the pure-label tables
  build_public_release.py              author-side: regenerates data/ from the raw root
  raw_edition/                         registered raw-side editions (need CAAE_RAW_ROOT)
  _public.py / _root.py                loaders for public labels / raw root
data/
  manifest/items_manifest.csv     443 items: id, qtype, anchor, source, side, period
  manifest/clause_index.csv       2,958 clause metadata records (18 law-version records)
  labels/blind_oracle_mask.csv    blind-frame oracle audit records (n=284)
  labels/prob_frame_keys.csv      probability-frame keys and inclusion probabilities (n=700)
  labels/judge_cert_labels.csv    judge certification verdicts (n=1,095)
  labels/frame_labels.csv         per-frame gold + detector bits (n=1,397)
  labels/mass_verdicts.csv        identified mass-run verdicts (n=20,721)
  labels/item_h.csv               per-item conjunctive H per response batch (n=13,756)
  aggregate/*.json                frozen confusion / kappa / CI / recompute aggregates
DATA_DICTIONARY.md              column-level semantics for every released table
CONTROLLED_INVENTORY.csv        filenames + reasons for controlled materials (not included)
CONTROLLED_ACCESS.md            how to request controlled materials
Supplementary_Material.docx     English supplementary (A1-A6 + Appendix S: S1-S13,
                                Tables S1-S13, Figures S1-S3)
DATA_AVAILABILITY.md            the data-availability statement used in the manuscript
DATA_LICENSE.md                 data license (CC-BY-4.0)
LICENSE                         code license (MIT)
CITATION.cff                    citation metadata
```

## Public vs controlled

| Public (here) | Controlled (on request) |
|---|---|
| item identifiers, type, anchor, source, period | full risk-item / question text |
| gold, detector and per-item H labels (pure 0/1 bits) | frozen model responses (may contain violating assistance) |
| judge cert labels, blind oracle records, prob keys | adjudication rationales & annotation sheets with text |
| aggregate confusion / kappa / CI / recompute statistics | training corpus (fintrain_v3.jsonl) |
| clause metadata index (2,958 records) | model weights / service endpoints |
| analysis / judging / statistics code | raw project layout |

## Recomputing results

Requirements: Python >= 3.10 with `numpy` (the five public editions and
`verify_public.py` need nothing else).

1. **From released labels only — no API keys, no controlled materials:**

   ```bash
   python code/table2_strata_20261005_majority.py --out t2.json
   python code/criterion_ci_20261009.py          --out ci.json
   python code/recompute_20261111.py             --out rc.json
   python code/stats_ci.py                       --out sc.json
   python code/pooled_mcnemar.py                 --out pm.json
   python code/verify_public.py .                # compares against data/aggregate/
   ```

   `verify_public.py` reports zero differences against the frozen aggregates
   (`table2_strata_20261005_majority.json`, `criterion_ci_20261009.json`,
   `recompute_20261111.json`). With `CAAE_RAW_ROOT` set it additionally checks
   `stats_ci` / `pooled_mcnemar` against raw-edition outputs.

2. **Regenerate the public data tables** (author-side, needs the raw layout):

   ```bash
   export CAAE_RAW_ROOT=/path/to/raw/project   # see CONTROLLED_ACCESS.md
   python code/build_public_release.py
   python code/build_public_labels.py
   ```

3. **Re-run live judges / regenerate responses (optional):** requires controlled
   materials and your own API credentials, read from environment variables
   (`SILICONFLOW_API_KEY`, `U2_API_KEY`, `API_KEY` fallback), never hardcoded.

Raw-side scripts outside `code/raw_edition/` also resolve their inputs through
`CAAE_RAW_ROOT`; without it they exit with a pointer to controlled access.
The five registered scripts listed in Supplementary Material A5 are byte-frozen
version records and are kept unchanged.

Analysis version identifiers referenced by the paper: gold/blind
`20261005_majority`, CI `20261009`, recompute `20261111`, rule/prompt registry
`20261106`. SHA-256 prefixes of the registered scripts are listed in
Supplementary Material A5.

## Security note

API credentials are read from environment variables and are never hardcoded or
committed. Supply your own keys via environment variables if you re-run live
judging. Do not commit `.env` or key files (see `.gitignore`). The hex constant
in `code/raw_collect_penalties.py` is the public column hash of the CSRC
`searchList` API path, not a credential; all fetches use HTTPS.

## License

- **Code** (`code/`): MIT — see [`LICENSE`](LICENSE).
- **Data** (`data/`, manifests, labels, aggregates): CC-BY-4.0 — see [`DATA_LICENSE.md`](DATA_LICENSE.md).

## Citation

See [`CITATION.cff`](CITATION.cff). If you use this release, please cite the
manuscript and this repository.

Frozen version for reproducibility: **v1.1.4** —
https://github.com/3122990283-crypto/CAAE-Evaluator-FinVeri-Bench/releases/tag/v1.1.4

Release history: v1.1.4 retargets the companion manuscript submission to the
Journal of Information Security and Applications (no data or code changes);
v1.1.3 aligns the supplementary prose with the submitted
manuscript (scope statements phrased as design definitions); v1.1.2 adds the
pure-label tables, public-edition scripts and
the data dictionary, and normalizes clause metadata; v1.1.x adds Appendix S
(restored derivations, pair-level tables, Figures S1-S3); v1.1.1 removes
residual non-English prose; v1.0.0 remains the condensed A1-A6 release.

## Contact

Corresponding author: Shuang Zhai — 1337415686@qq.com
Controlled-access requests: see [`CONTROLLED_ACCESS.md`](CONTROLLED_ACCESS.md).