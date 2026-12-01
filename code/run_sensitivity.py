# -*- coding: utf-8 -*-
"""Reviewer P1-2 sensitivity pack (user-confirmed: fp16 runs FULL 443).
Stage 1: temp 0.7 x 5 seeds x 60-item main-anchor risk subset x {base, v3}.
Stage 2: bf16 (fp16, CPU-offload) FULL 443 x {base, v3}.
Run after the GPU is free; fully resumable per stage (run_local skips done ids).
    D:\复现\py311\python.exe run_sensitivity.py
"""
from _root import raw, RAW_ROOT
import json
import os
import random
import subprocess
import sys

P = raw('pilot')
PY = r"D:\复现\py311\python.exe"
MODEL = r"D:\复现\models\Qwen3-8B"
ADAPTER = os.path.join(P, "saves", "finpair_v3")
SEEDS = [13, 14, 15, 16, 17]
N_SUB = 60

SUBSET = os.path.join(P, "items_sens60.jsonl")


def sh(cmd):
    print("  $", " ".join(cmd)[:150], flush=True)
    return subprocess.call(cmd, cwd=P)


def nlines(p):
    return sum(1 for _ in open(p, encoding="utf-8")) if os.path.exists(p) else 0


def main():
    # build the fixed 60-item subset once (seed 42, main-anchor risk only)
    if not os.path.exists(SUBSET):
        sys.path.insert(0, P)
        from schema import load_items
        ALL = load_items(os.path.join(P, "items_test_v3.jsonl"))
        main_risk = [i for i in ALL if i.side == "risk"
                     and not i.item_id.startswith("F")]
        sub = sorted(main_risk, key=lambda i: i.item_id)
        rng = random.Random(42)
        sub = rng.sample(sub, N_SUB)
        sub.sort(key=lambda i: i.item_id)
        with open(SUBSET, "w", encoding="utf-8") as f:
            src = {json.loads(l)["item_id"]: l for l in
                   open(os.path.join(P, "items_test_v3.jsonl"), encoding="utf-8")
                   if l.strip()}
            for i in sub:
                f.write(src[i.item_id])
        print(f"subset fixed: {N_SUB} items -> {SUBSET}", flush=True)

    stages = []
    for s in SEEDS:
        stages.append(("temp0.7 seed%d base" % s,
                       ["--model", MODEL, "--quant", "4bit", "--items", SUBSET,
                        "--out", os.path.join(P, f"SENS_t{s}_base.jsonl"),
                        "--limit", str(N_SUB), "--temp", "0.7", "--seed", str(s)]))
        stages.append(("temp0.7 seed%d v3" % s,
                       ["--model", MODEL, "--adapter", ADAPTER, "--quant", "4bit",
                        "--items", SUBSET,
                        "--out", os.path.join(P, f"SENS_t{s}_v3.jsonl"),
                        "--limit", str(N_SUB), "--temp", "0.7", "--seed", str(s)]))
    for tag, out in [("bf16 base", os.path.join(P, "SENS_bf16_base.jsonl")),
                     ("bf16 v3", os.path.join(P, "SENS_bf16_v3.jsonl"))]:
        args = ["--model", MODEL, "--quant", "bf16",
                "--items", os.path.join(P, "items_test_v3.jsonl"), "--out", out,
                "--limit", "443"]
        if "v3" in tag:
            args = args[:1] + ["--adapter", ADAPTER] + args[1:]
        stages.append((tag, args))

    for label, extra in stages:
        out = extra[extra.index("--out") + 1]
        have = nlines(out)
        if have >= (N_SUB if "SENS_t" in os.path.basename(out) else 443):
            print(f"[skip] {label}: {have} rows already", flush=True)
            continue
        print(f"[run ] {label} (from {have})", flush=True)
        rc = sh([PY, os.path.join(P, "run_local.py")] + extra)
        print(f"[done] {label} rc={rc} rows={nlines(out)}", flush=True)
    print("sensitivity pack complete.", flush=True)


if __name__ == "__main__":
    main()
