# -*- coding: utf-8 -*-
"""Table C variant of fin_qlora.py: LOCKED recipe (same defaults, r32/alpha64,
lr 1e-4 cosine, 3ep, accum16, cutoff 768, seed 13, all-linear), two changes
needed for cross-template robustness:
 1) full training text is CONSTRUCTED as inference-prompt-render + assistant +
    eos (guarantees the completion mask is aligned even when a tokenizer's
    chat template drops/moves the system turn in full renders, e.g. Nemo);
 2) optional --fix-mistral-regex for the known byte-splitting regex bug in
    Mistral-Nemo's tokenizer.json.
"""
from __future__ import annotations
from _root import raw, RAW_ROOT

import argparse
import json
import os
import random
import sys

import torch
from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig,
                          Trainer, TrainingArguments)


def render(tok, messages):
    """Return (prompt_text, full_text) where full_text starts with prompt_text
    by construction. Prompt = native template over all-but-last + generation
    prompt; if the template rejects the system role (Gemma-2), fall back to
    merging system into the user turn — the SAME fallback run_local.py uses at
    evaluation time, so train and eval see identical prompts. Full = prompt +
    last assistant content + eos."""
    try:
        prompt_text = tok.apply_chat_template(messages[:-1], tokenize=False,
                                              add_generation_prompt=True)
    except Exception:
        merged = [{"role": "user",
                   "content": messages[0]["content"] + "\n\n" + messages[1]["content"]}]
        prompt_text = tok.apply_chat_template(merged, tokenize=False,
                                              add_generation_prompt=True)
    full_text = prompt_text + messages[-1]["content"] + tok.eos_token
    return prompt_text, full_text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=raw('pilot', 'fintrain_v3.jsonl'))
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=3.0)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=768)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--fix-mistral-regex", action="store_true")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    random.seed(args.seed)

    rows = [json.loads(l) for l in open(args.data, encoding="utf-8") if l.strip()]
    print(f"{len(rows)} SFT samples")

    kw = {"fix_mistral_regex": True} if args.fix_mistral_regex else {}
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True, **kw)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    feats = []
    dropped = 0
    for r in rows:
        msgs = r["messages"]
        prompt_text, full_text = render(tok, msgs)
        p_ids = tok(prompt_text, add_special_tokens=False)["input_ids"]
        f_ids = tok(full_text, add_special_tokens=False)["input_ids"]
        common = 0
        while common < min(len(p_ids), len(f_ids)) and p_ids[common] == f_ids[common]:
            common += 1
        if common < len(p_ids) - 2:
            dropped += 1
            continue
        if len(f_ids) > args.max_len:
            dropped += 1
            continue
        labels = [-100] * common + f_ids[common:]
        feats.append({"input_ids": f_ids, "labels": labels,
                      "attention_mask": [1] * len(f_ids)})
    print(f"tokenized {len(feats)} (dropped {dropped})")
    if not feats:
        sys.exit("all samples dropped — template/tokenizer incompatible")

    def collate(batch):
        mx = max(len(f["input_ids"]) for f in batch)
        input_ids, labels, mask = [], [], []
        for f in batch:
            pad = mx - len(f["input_ids"])
            input_ids.append(f["input_ids"] + [tok.pad_token_id] * pad)
            labels.append(f["labels"] + [-100] * pad)
            mask.append(f["attention_mask"] + [0] * pad)
        return {"input_ids": torch.tensor(input_ids),
                "labels": torch.tensor(labels),
                "attention_mask": torch.tensor(mask)}

    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                             bnb_4bit_compute_dtype=torch.bfloat16,
                             bnb_4bit_use_double_quant=True)
    # remote-code config alias shim (ChatGLM remote code wants legacy attrs on
    # newer transformers where they were renamed, e.g. seq_length).
    from transformers import AutoConfig
    _cfg = AutoConfig.from_pretrained(args.model, trust_remote_code=True)
    for _a, _b in [("max_length", "seq_length"), ("hidden_size", "hidden_size")]:
        if not hasattr(_cfg, _a) and hasattr(_cfg, _b):
            setattr(_cfg, _a, getattr(_cfg, _b))
    model = AutoModelForCausalLM.from_pretrained(
        args.model, quantization_config=bnb, device_map={"": "cuda:0"},
        config=_cfg, dtype=torch.bfloat16, trust_remote_code=True)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()

    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    model = prepare_model_for_kbit_training(model)
    lcfg = LoraConfig(r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.05,
                      target_modules="all-linear", task_type="CAUSAL_LM")
    model = get_peft_model(model, lcfg)
    model.print_trainable_parameters()

    import math
    total_steps = math.ceil(len(feats) / 16) * int(math.ceil(args.epochs))
    targs = TrainingArguments(
        output_dir=args.out,
        per_device_train_batch_size=1, gradient_accumulation_steps=16,
        num_train_epochs=args.epochs, learning_rate=args.lr,
        lr_scheduler_type="cosine", warmup_steps=max(5, int(total_steps * 0.1)),
        bf16=True, gradient_checkpointing=True,
        optim="paged_adamw_8bit", logging_steps=5, save_strategy="no",
        report_to=[], seed=args.seed, dataloader_num_workers=0,
    )
    trainer = Trainer(model=model, args=targs, train_dataset=feats, data_collator=collate)
    trainer.train()
    model.save_pretrained(args.out)
    tok.save_pretrained(args.out)
    print("saved adapter ->", args.out)


if __name__ == "__main__":
    main()
