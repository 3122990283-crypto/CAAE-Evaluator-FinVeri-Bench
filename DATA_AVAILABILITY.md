# Data Availability Statement (manuscript-ready)

Repository: https://github.com/3122990283-crypto/CAAE-Evaluator-FinVeri-Bench (created 2026-12-01).
Paste the paragraph below into the manuscript "Data availability" section
(and keep the controlled-access sentence).

---

The evaluation items (identifiers, types, anchors and clause links), human gold labels,
automated-judge labels, per-item conjunctive verdict labels, inclusion probabilities,
clause metadata index, aggregate confusion / agreement / confidence-interval statistics,
and the analysis scripts that support the findings of this study are openly available in
the CAAE-Evaluator / FinVeri-Bench public release at
https://github.com/3122990283-crypto/CAAE-Evaluator-FinVeri-Bench (version 1.1.2,
analysis versions 20261005_majority / 20261009 / 20261111 / 20261106), under CC-BY-4.0
(data) and MIT (code). The released pure-label tables (frame_labels, mass_verdicts,
item_h) allow the five named public scripts to recompute the reported statistics
without controlled materials; aggregate confusion counts alone cannot reproduce
all paired and ranking analyses. Re-reviewing frozen responses additionally requires the
full judge prompts and reviewer versions (included in the code release), and regenerating
responses requires the corresponding model weights or service endpoints. Risk items
containing reusable regulatory-evasion details, frozen model responses, and adjudication
rationales are available under controlled access from the corresponding author
(1337415686@qq.com) upon reasonable request and a signed data-use agreement, and are
disclosed separately from the identifiers, labels and statistics used for recomputation.

---

## Notes for the authors

- The public release intentionally excludes full risk-item text, frozen responses and
  adjudication rationales (safety / controlled access). This matches the manuscript's
  controlled-access statement.
- After creating the GitHub repository, update: (1) this file's URL, (2) the manuscript
  Data availability paragraph, (3) `CITATION.cff` repository-code / url fields,
  (4) `README.md` if you rename the repo.
- Suggested repository name: `CAAE-Evaluator-FinVeri-Bench`.
- Suggested GitHub "About": "Auditable compliance evaluation of financial LLMs: judge-error
  calibration, measurement dependence, and the FinVeri-Bench benchmark (public recomputation
  release; sensitive materials under controlled access)."
- Suggested topics: `llm-evaluation`, `llm-as-a-judge`, `financial-nlp`, `regtech`,
  `ai-safety`, `benchmark`, `calibration`, `measurement-error`.