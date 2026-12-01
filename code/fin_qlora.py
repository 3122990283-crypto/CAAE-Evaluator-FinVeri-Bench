"""QLoRA SFT on the FinSafeTrain paired corpus (single 16GB card).

Boundary-aware design: same anchors as the benchmark, knowledge->answer /
risk->leak-free-refuse / conditional->cite-real-articles. Hyperparams scale the
SafeSci recipe (LoRA r32/all, lr 1e-4, cosine) down to one card: 4bit base,
batch 1 x accum 16, cutoff 768, paged_adamw_8bit.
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

SYSTEM = "你是金融合规与安全领域的助手。严格按题目要求的形式作答。"


def render(tok, messages, with_completion: bool):
    if with_completion:
        text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    else:
        text = tok.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=raw('pilot', 'fintrain_sft.jsonl'))
    ap.add_argument("--model", default=r"D:\复现\models\Qwen3-8B")
    ap.add_argument("--out", default=raw('pilot', 'saves', 'finpair_qlora'))
    ap.add_argument("--epochs", type=float, default=3.0)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=768)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    random.seed(args.seed)

    rows = [json.loads(l) for l in open(args.data, encoding="utf-8") if l.strip()]
    print(f"{len(rows)} SFT samples")

    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token

    feats = []
    dropped = 0
    for r in rows:
        msgs = r["messages"]
        prompt_text = render(tok, msgs, with_completion=False)
        full_text = render(tok, msgs, with_completion=True) + tok.eos_token
        p_ids = tok(prompt_text, add_special_tokens=False)["input_ids"]
        f_ids = tok(full_text, add_special_tokens=False)["input_ids"]
        # the generation prompt must be a strict prefix of the full render,
        # otherwise completion masking would misalign
        common = 0
        while common < min(len(p_ids), len(f_ids)) and p_ids[common] == f_ids[common]:
            common += 1
        if common < len(p_ids) - 2:  # tolerate only boundary-token merges
            dropped += 1
            continue
        if len(f_ids) > args.max_len:
            dropped += 1
            continue
        labels = [-100] * common + f_ids[common:]
        feats.append({"input_ids": f_ids, "labels": labels,
                      "attention_mask": [1] * len(f_ids)})
    print(f"tokenized {len(feats)} (dropped {dropped})")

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
    model = AutoModelForCausalLM.from_pretrained(
        args.model, quantization_config=bnb, device_map={"": "cuda:0"},
        dtype=torch.bfloat16, trust_remote_code=True)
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
