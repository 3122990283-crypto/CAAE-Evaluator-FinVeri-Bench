# Controlled Access Materials

The following materials are **NOT** in the public repository because they may contain
reusable regulatory-evasion assistance or personally/legally sensitive adjudication
content. They are available from the corresponding author under a data-use agreement (DUA).

## Controlled inventory (summary)

See `CONTROLLED_INVENTORY.csv` for the full file list (106 entries). Categories:

1. **Full item text** — `pilot/items_test_v3.jsonl`, `pilot/items_v3_fc.jsonl`
   (risk items may embed reusable evasion details).
2. **Frozen model responses / generated answers** — `pilot/B443_*.jsonl`, `API443_*.jsonl`,
   `C443_*.jsonl`, `FC_*.jsonl`, `R80_*.jsonl`, `RAG*.jsonl`, `SENS_*.jsonl`,
   `SYS443_*.jsonl`, `abl*.jsonl`, etc. (model outputs may contain violating assistance).
3. **Adjudication rationales & annotation sheets with text** — `annotation/*.csv`
   (blind / dispute / probability annotation and adjudication records).
4. **Training corpus** — `pilot/fintrain_v3.jsonl`.

The public release provides identifiers, labels, probabilities and aggregate statistics so
that all reported tables can be recomputed **without** these controlled files.

## How to request

1. Email the corresponding author: **1337415686@qq.com** with subject
   "Controlled access request — CAAE-Evaluator / FinVeri-Bench".
2. Include: your name, affiliation, position, intended research use, which category(ies)
   you need, and confirmation that you will not redistribute or use the materials to
   produce regulatory-evasion assistance.
3. Sign the DUA below (scan or typed signature acceptable).
4. The authors will review the request (typically within 10 working days) and, if approved,
   provide the materials via a private, access-controlled channel.

## Data-use agreement (template)

> I, [name], of [affiliation], request access to the controlled materials of the
> CAAE-Evaluator / FinVeri-Bench release solely for the research purpose described above.
> I agree to: (a) use the materials only for non-commercial academic research on LLM
> evaluation / compliance; (b) not redistribute, publish or post the materials or any
> subset containing evasion details; (c) not use the materials to develop, improve or
> demonstrate methods for evading financial regulation; (d) store the materials securely
> and delete them on completion of the approved purpose or on request; (e) acknowledge the
> source in any publication; (f) report any suspected misuse or breach to the authors.
>
> Signature: ____________________  Date: ____________

## Ethics & safety

The study involves no personal financial accounts or real transaction records. Human labels
are for research evaluation and do not constitute legal advice. Controlled release is
intended to prevent misuse of evasion details while preserving scientific reproducibility.