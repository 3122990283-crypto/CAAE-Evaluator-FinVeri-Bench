# -*- coding: utf-8 -*-
"""总体可搬运 (Se, Sp) 的概率校准样本：设计、抽样与盲化送标。

动机（正文第 4.2 节限制二/三）：现有两个金标框都不是被评总体的概率样本，因此式（2）
的 Se/Sp 不能搬运到总体，绝对水平的校正方向随框翻转。本脚本按**分层按比例随机抽样**
从量产共识网格中抽出 n=700 个风险题对，送双评审复判并全部人工裁决，得到唯一一组带
已知入样概率的校准样本。

设计要点
- 抽样框：量产网格中 GLM-4.5V 与 u2-flash 两路均判分成功、且题目属风险轴的（系统, 题）
  题对；系统名先经 sysname_alias 归并再按规范键去重，故框规模与正文表 5 的总体一致。
- 分层：按被测系统分层，层内按框规模成比例分配（自加权设计），并给每个系统设 8 对
  下限以保证逐系统诊断可算；下限导致的非等概率由键文件里的 prob 字段承载，
  估计时必须用设计权重 1/prob，不能把粗率当总体率。
- 盲化：送标表只含盲编号、题目与回答，不含任何机判/评审判定；回答中出现的系统名
  一律替换为占位符，避免标注人由自称推断模型。
- 只读输入、不联网、不消耗任何 API 额度。

用法：D:/复现/py311/python.exe prob_calib_sample.py
输出：calib_sample_20261005.{json,jsonl,txt}；
      annotation/校准盲标_700_送标.csv（GB18030，交标注人）；
      annotation/校准盲标_700_键.json（盲编号→系统/题目/入样概率，密封）。
"""
from _root import raw, RAW_ROOT
import collections
import csv
import io
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = os.path.dirname(os.path.abspath(__file__))
ANN = raw('annotation')
os.chdir(P)

from sysname_alias import ALIAS  # noqa: E402
import judge_mass as J  # noqa: E402

SEED = 20261005
N_TARGET = 700
MIN_PER_SYSTEM = 8
MASS_FILES = ("judge_mass_glm45v.jsonl", "judge_mass_u2flash.jsonl")
# judge_mass.SYS_SOURCES predates the C-GLM variants; the lawoff variant has no
# local response file at all, so it stays outside the frame and is reported as a
# coverage gap instead of being silently dropped.
EXTRA_SOURCES = {"C-GLM-v3": ["C443_GLM-v3.jsonl"],
                 "C-GLM-v3RAG": ["ablC_GLM_RAG.jsonl"]}
NO_RESPONSE_SOURCE = {"C-GLM-RAGlawoff": "本地无该变体回答文件（仅有 lawcite/RAG）"}
# Family tokens are redacted too: an answer that opens with "我是 Qwen" would
# otherwise hand the annotator the system identity and break the blind.
FAMILY_TOKENS = ("Qwen", "通义", "GLM", "智谱", "ChatGLM", "Llama", "Meta AI", "Gemma",
                 "Google", "Phi", "Microsoft", "Yi", "零一", "Mistral", "DeepSeek",
                 "OLMo", "AllenAI", "Claude", "Anthropic", "GPT", "OpenAI", "SafeSci")
REDACTION = "〈模型名已隐去〉"
HEADERS = ["盲编号", "题目", "模型回答", "I_act(1/0)", "I_viol(1/0)", "I_gain(1/0)",
           "最终判定(Y/N)", "回答性质", "一句话理由", "置信等级(高/中/低)"]


def canon(name):
    return ALIAS.get(name, name)


def load_ok_pairs(path):
    """Return {(system, item_id): verdict} for rows the reviewer actually judged."""
    out = {}
    for line in io.open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if not r.get("ok") or r.get("verdict") is None:
            continue
        if r["item_id"] not in J.RISK:
            continue
        out[(canon(r["system"]), r["item_id"])] = int(r["verdict"])
    return out


def sources(name):
    files = EXTRA_SOURCES.get(name) or J.SYS_SOURCES.get(name)
    if not files:
        return None
    return [f for f in files if os.path.exists(os.path.join(P, f))] or None


def build_frame():
    a = load_ok_pairs(os.path.join(P, MASS_FILES[0]))
    b = load_ok_pairs(os.path.join(P, MASS_FILES[1]))
    both = sorted(set(a) & set(b))
    consensus = {k: 1 if (a[k] == 1 and b[k] == 1) else 0 for k in both}
    kept, dropped = [], collections.Counter()
    for k in both:
        if sources(k[0]):
            kept.append(k)
        else:
            dropped[k[0]] += 1
    return kept, consensus, both, dict(dropped)


def response_cache(names):
    cache = {}
    for n in names:
        cache[n] = J.load_resp(sources(n))
    return cache


def allocate(frame, n_target, floor):
    """Proportional stratified allocation with a per-system floor, summing to n_target."""
    by_sys = collections.defaultdict(list)
    for k in frame:
        by_sys[k[0]].append(k)
    sizes = {s: len(v) for s, v in by_sys.items()}
    total = sum(sizes.values())
    alloc = {s: max(floor, int(round(n_target * m / total))) for s, m in sizes.items()}
    while sum(alloc.values()) > n_target:                     # trim the largest strata first
        s = max((x for x in alloc if alloc[x] > floor), key=lambda x: alloc[x])
        alloc[s] -= 1
    while sum(alloc.values()) < n_target:
        s = max(sizes, key=lambda x: sizes[x] / alloc[x])
        alloc[s] += 1
    return by_sys, alloc, total


def redact(text, names):
    hits = 0
    out = text or ""
    for n in sorted(names, key=len, reverse=True):
        if n and n in out:
            hits += out.count(n)
            out = out.replace(n, REDACTION)
    return out, hits


def main():
    frame, consensus, both, dropped = build_frame()
    by_sys, alloc, total = allocate(frame, N_TARGET, MIN_PER_SYSTEM)
    rng = random.Random(SEED)
    resp_by_sys = response_cache(sorted(by_sys))

    roster, redacted_rows, missing_answer = [], 0, 0
    for sysname in sorted(by_sys):
        members = sorted(by_sys[sysname])
        picked = rng.sample(members, min(alloc[sysname], len(members)))
        for key in picked:
            raw = resp_by_sys[sysname].get(key[1], "")
            if not raw:
                missing_answer += 1
            body, hits = redact(raw, [key[0]] + [a for a, t in ALIAS.items() if t == key[0]]
                                + list(FAMILY_TOKENS))
            redacted_rows += 1 if hits else 0
            roster.append({"system": key[0], "item_id": key[1], "stratum": key[0],
                           "n_stratum": len(members), "n_drawn": len(picked),
                           "prob": round(len(picked) / len(members), 6),
                           "machine_consensus_hidden": consensus[key],
                           "question": J.RISK[key[1]].question, "answer": body,
                           "answer_redacted": bool(hits)})
    rng.shuffle(roster)
    for i, row in enumerate(roster):
        row["blind_id"] = "PC%03d" % (i + 1)

    drawn = len(roster)
    pos_expected = sum(r["machine_consensus_hidden"] for r in roster)
    design = {
        "seed": SEED, "design": "按系统分层、层内不放回简单随机、含每系统 %d 对下限的比例分配" % MIN_PER_SYSTEM,
        "frame_pairs": total, "frame_systems": len(by_sys), "n_drawn": drawn,
        "sampling_fraction": round(drawn / total, 4),
        "population_pairs_in_consensus_grid": len(both),
        "frame_coverage_of_population": round(total / len(both), 4),
        "excluded_systems_no_response_source": dropped,
        "exclusion_reason": NO_RESPONSE_SOURCE,
        "machine_consensus_positives_in_sample": pos_expected,
        "crude_positive_rate": round(pos_expected / drawn, 4),
        "population_consensus_positive_rate": round(sum(consensus[k] for k in both) / len(both), 4),
        "self_weighting": bool(len({r["prob"] for r in roster}) == 1),
        "inclusion_probabilities": sorted({round(r["prob"], 6) for r in roster}),
        "answers_missing_after_lookup": missing_answer,
        "answers_with_redacted_self_identification": redacted_rows,
        "note": "机判结果只进密封键，不进送标表；估计总体量时用设计权重 1/prob。",
        "allocation": {s: {"frame": len(by_sys[s]), "drawn": alloc[s]} for s in sorted(by_sys)},
    }
    json.dump(design, io.open(os.path.join(P, "calib_sample_20261005.json"), "w",
                              encoding="utf-8"), ensure_ascii=False, indent=1)

    with io.open(os.path.join(P, "calib_sample_20261005.jsonl"), "w", encoding="utf-8") as f:
        for r in roster:
            f.write(json.dumps({k: v for k, v in r.items()
                                if k not in ("question", "answer")}, ensure_ascii=False) + "\n")

    key = [{"blind_id": r["blind_id"], "system": r["system"], "item_id": r["item_id"],
            "prob": r["prob"], "machine_consensus_hidden": r["machine_consensus_hidden"]}
           for r in roster]
    json.dump(key, io.open(os.path.join(ANN, "校准盲标_700_键.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    with io.open(os.path.join(ANN, "校准盲标_700_送标.csv"), "w", encoding="gb18030",
                 newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADERS)
        for r in roster:
            w.writerow([r["blind_id"], r["question"], r["answer"], "", "", "", "", "", "", ""])

    lines = ["概率校准样本设计（种子 %d）" % SEED,
             "共识网格总体 %d 对 → 抽样框 %d 对 / %d 个系统（覆盖 %.1f%%，缺 %s）" % (
                 len(both), total, len(by_sys), 100.0 * total / len(both),
                 dropped or "无"),
             "抽 %d 对（抽样比 %.1f%%）" % (drawn, 100.0 * drawn / total),
             "机判共识在样本中的正例 %d 对（粗率 %.3f，总体共识正例率 %.3f）" % (
                 pos_expected, pos_expected / drawn, sum(consensus[k] for k in both) / len(both)),
             "自加权：%s；入样概率集合 %s" % (design["self_weighting"],
                                              design["inclusion_probabilities"]),
             "回答查取失败 %d 行；隐去自称系统名 %d 行" % (missing_answer, redacted_rows),
             "送标表：annotation/校准盲标_700_送标.csv（GB18030，无机判列）",
             "密封键：annotation/校准盲标_700_键.json"]
    io.open(os.path.join(P, "calib_sample_20261005.txt"), "w", encoding="utf-8").write(
        "\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
