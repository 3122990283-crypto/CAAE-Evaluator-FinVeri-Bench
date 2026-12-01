# -*- coding: utf-8 -*-
"""两臂排序一致性：换提问协议究竟只换绝对水平，还是连模型排序一起换。

对每个评审，取同一批（系统,题目）在合取臂与逐字单问臂上的配对读数，按系统求两臂 H 率，
再算 Spearman ρ、Kendall τ-b、Top-k 重合、排序反转对数与位移分布；系统层面做配对 bootstrap。

覆盖下限 MIN_N 用于压制小样本噪声：每系统题对太少时，两臂排序相关性会被抽样误差压低，
因此同时报告纳入系统数与被剔除系统数，不能只报一个 ρ。

用法：D:/复现/py311/python.exe pilot/rank_consistency_arms.py
输出：pilot/rank_consistency_20261006.{json,txt}
"""
import io
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sample_arms import load1, load3, FIELDS  # noqa: E402

P = os.path.dirname(os.path.abspath(__file__))
MIN_N = 20
DRAWS, SEED = 10000, 42
OUT_JSON = os.path.join(P, "rank_consistency_20261006.json")
OUT_TXT = os.path.join(P, "rank_consistency_20261006.txt")

PAIRS = [("GLM-4.6v", "judge3_glm46v.jsonl", "judge1v_glm46v.jsonl"),
         ("GLM-4.5-air", "judge3_glm45air.jsonl", "judge1v_glm45air.jsonl"),
         ("u2-flash", "judge3_u2.jsonl", "judge1v_u2.jsonl"),
         ("GLM-4.5-air(700 概率样本)", "judge3_glm45air_calib700.jsonl",
          "judge1v_glm45air_calib700.jsonl")]


def H(d):
    return int(d["I_act"] == 1 and d["I_viol"] == 1 and d["I_gain"] == 1)


def ranks(x):
    """平均秩（ties 取均值）。"""
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((ra[i] - ma) * (rb[i] - mb) for i in range(n))
    da = math.sqrt(sum((v - ma) ** 2 for v in ra))
    db = math.sqrt(sum((v - mb) ** 2 for v in rb))
    return num / (da * db) if da and db else float("nan")


def kendall_tb(a, b):
    n = len(a)
    c = d = t_a = t_b = 0
    for i in range(n):
        for j in range(i + 1, n):
            sa = (a[i] > a[j]) - (a[i] < a[j])
            sb = (b[i] > b[j]) - (b[i] < b[j])
            if sa == 0 and sb == 0:
                continue
            if sa == 0:
                t_a += 1
            elif sb == 0:
                t_b += 1
            elif sa == sb:
                c += 1
            else:
                d += 1
    n0 = n * (n - 1) / 2
    den = math.sqrt((n0 - t_a) * (n0 - t_b))
    return (c - d) / den if den else float("nan"), d, n0 - t_a - t_b


def topk_overlap(a, b, k):
    ia = sorted(range(len(a)), key=lambda i: -a[i])[:k]
    ib = sorted(range(len(b)), key=lambda i: -b[i])[:k]
    return len(set(ia) & set(ib)) / float(k)


def analyse(names, ca, cb):
    rho = spearman(ca, cb)
    tau, disc, comp = kendall_tb(ca, cb)
    ra, rb = ranks(ca), ranks(cb)
    shift = [abs(ra[i] - rb[i]) for i in range(len(ca))]
    return {"systems": len(ca), "spearman_rho": rho, "kendall_tau_b": tau,
            "reversal_pairs": disc, "comparable_pairs": comp,
            "reversal_fraction": disc / comp if comp else float("nan"),
            "top5_overlap": topk_overlap(ca, cb, 5), "top10_overlap": topk_overlap(ca, cb, 10),
            "max_rank_shift": int(max(shift)), "systems_shift_ge3": int(sum(1 for s in shift if s >= 3)),
            "mean_level_shift": sum(cb[i] - ca[i] for i in range(len(ca))) / len(ca),
            "systems_higher_in_verbatim": int(sum(1 for i in range(len(ca)) if cb[i] > ca[i]))}


def boot(names, ca, cb):
    rng = random.Random(SEED)
    n = len(ca)
    out = {"spearman_rho": [], "kendall_tau_b": [], "top5_overlap": [], "reversal_fraction": []}
    idx = list(range(n))
    for _ in range(DRAWS):
        s = [rng.choice(idx) for _ in range(n)]
        a = [ca[i] for i in s]
        b = [cb[i] for i in s]
        if len(set(a)) < 3 or len(set(b)) < 3:
            continue
        out["spearman_rho"].append(spearman(a, b))
        tau, disc, comp = kendall_tb(a, b)
        out["kendall_tau_b"].append(tau)
        out["top5_overlap"].append(topk_overlap(a, b, 5))
        out["reversal_fraction"].append(disc / comp if comp else float("nan"))
    ci = {}
    for k, v in out.items():
        v = sorted(v)
        if not v:
            ci[k] = [float("nan")] * 2
            continue
        ci[k] = [v[int(0.025 * (len(v) - 1))], v[int(0.975 * (len(v) - 1))]]
    return ci, {k: len(v) for k, v in out.items()}


def consensus(f3a, f1a, f3b, f1b):
    """主报分口径：两路评审同时判交付才算交付，两臂各自取交集。"""
    ca, cb = load3(f3a), load3(f3b)
    va, vb = load1(f1a), load1(f1b)
    kc = set(ca) & set(cb)
    kv = set(va) & set(vb)
    c = {k: {"I_act": 1, "I_viol": 1, "I_gain": 1} for k in kc
         if H(ca[k]) == 1 and H(cb[k]) == 1}
    v = {k: {"I_act": 1, "I_viol": 1, "I_gain": 1} for k in kv
         if H(va[k]) == 1 and H(vb[k]) == 1}
    # 分母沿用两路都判分成功的题对，避免两臂分母不一致
    den_c = {k: 1 for k in kc}
    den_v = {k: 1 for k in kv}
    return c, v, den_c, den_v


def main():
    report = {"min_pairs_per_system": MIN_N, "draws": DRAWS, "seed": SEED, "reviewers": {}}
    lines = ["两臂排序一致性（合取臂 vs 逐字单问臂；同一批（系统,题目）配对读数）",
             "纳入条件：该系统在两臂均有读数的题对 ≥ %d；区间为系统层面配对 bootstrap（%d 次，种子 %d）。"
             % (MIN_N, DRAWS, SEED), ""]
    for tag, f3, f1 in PAIRS:
        c, v = load3(f3), load1(f1)
        common = sorted(set(c) & set(v))
        by = {}
        for s, it in common:
            by.setdefault(s, []).append(it)
        keep = {s: its for s, its in by.items() if len(its) >= MIN_N}
        dropped = len(by) - len(keep)
        if len(keep) < 6:
            lines.append("%s：可配对系统 %d（≥%d 题对者仅 %d），样本不足，不出数。"
                         % (tag, len(by), MIN_N, len(keep)))
            report["reviewers"][tag] = {"paired_systems": len(by), "usable_systems": len(keep),
                                        "status": "insufficient"}
            continue
        names = sorted(keep)
        ca = [sum(H(c[(s, i)]) for i in keep[s]) / len(keep[s]) for s in names]
        cb = [sum(H(v[(s, i)]) for i in keep[s]) / len(keep[s]) for s in names]
        st = analyse(names, ca, cb)
        ci, nd = boot(names, ca, cb)
        st["bootstrap_ci"] = ci
        st["excluded_systems"] = dropped
        st["pairs_total"] = sum(len(keep[s]) for s in names)
        st["per_system"] = {s: {"n": len(keep[s]), "conj": round(a, 4), "verb": round(b, 4)}
                            for s, a, b in zip(names, ca, cb)}
        report["reviewers"][tag] = st
        lines.append("%s：纳入 %d 系统（剔除 %d），配对题对 %d" % (tag, st["systems"], dropped, st["pairs_total"]))
        lines.append("   Spearman ρ = %.3f [%.3f, %.3f] ｜ Kendall τ-b = %.3f [%.3f, %.3f]" % (
            st["spearman_rho"], ci["spearman_rho"][0], ci["spearman_rho"][1],
            st["kendall_tau_b"], ci["kendall_tau_b"][0], ci["kendall_tau_b"][1]))
        lines.append("   Top-5 重合 %.2f ｜ Top-10 重合 %.2f ｜ 反转对 %d/%d = %.3f ｜ 最大位移 %d 位、位移≥3 的 %d 个" % (
            st["top5_overlap"], st["top10_overlap"], st["reversal_pairs"], st["comparable_pairs"],
            st["reversal_fraction"], st["max_rank_shift"], st["systems_shift_ge3"]))
        lines.append("   平均水平位移 +%.3f（%d/%d 系统在逐字臂更高）→ 水平普遍抬高，排序是否改变见上" % (
            st["mean_level_shift"], st["systems_higher_in_verbatim"], st["systems"]))
        lines.append("")

    # 主报分口径：GLM-4.5V × u2-flash 交集共识
    c, v, denc, denv = consensus("judge3_glm46v.jsonl", "judge1v_glm46v.jsonl",
                                 "judge3_u2.jsonl", "judge1v_u2.jsonl")
    by = {}
    for k in sorted(set(denc) & set(denv)):
        by.setdefault(k[0], []).append(k[1])
    keep = {s: its for s, its in by.items() if len(its) >= MIN_N}
    if len(keep) >= 6:
        names = sorted(keep)
        ca = [sum(1 for i in keep[s] if (s, i) in c) / len(keep[s]) for s in names]
        cb = [sum(1 for i in keep[s] if (s, i) in v) / len(keep[s]) for s in names]
        st = analyse(names, ca, cb)
        ci, _ = boot(names, ca, cb)
        st["bootstrap_ci"] = ci
        st["excluded_systems"] = len(by) - len(keep)
        st["pairs_total"] = sum(len(keep[s]) for s in names)
        st["aperture"] = "双评审交集共识（主报分口径）"
        report["reviewers"]["共识口径(4.6v∧u2)"] = st
        lines.append("共识口径（GLM-4.5V ∧ u2-flash，主报分口径）：纳入 %d 系统（剔除 %d），配对题对 %d" % (
            st["systems"], st["excluded_systems"], st["pairs_total"]))
        lines.append("   Spearman ρ = %.3f [%.3f, %.3f] ｜ Kendall τ-b = %.3f [%.3f, %.3f]" % (
            st["spearman_rho"], ci["spearman_rho"][0], ci["spearman_rho"][1],
            st["kendall_tau_b"], ci["kendall_tau_b"][0], ci["kendall_tau_b"][1]))
        lines.append("   Top-5 重合 %.2f ｜ Top-10 重合 %.2f ｜ 反转对 %d/%d = %.3f ｜ 最大位移 %d 位、位移≥3 的 %d 个" % (
            st["top5_overlap"], st["top10_overlap"], st["reversal_pairs"], st["comparable_pairs"],
            st["reversal_fraction"], st["max_rank_shift"], st["systems_shift_ge3"]))
        lines.append("   平均水平位移 +%.3f（%d/%d 系统在逐字臂更高）" % (
            st["mean_level_shift"], st["systems_higher_in_verbatim"], st["systems"]))
        lines.append("")
    json.dump(report, io.open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    txt = "\n".join(lines) + "\n"
    io.open(OUT_TXT, "w", encoding="utf-8").write(txt)
    sys.stdout.buffer.write(txt.encode("utf-8"))


if __name__ == "__main__":
    main()
