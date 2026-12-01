# -*- coding: utf-8 -*-
"""校准样本（n=700）计分 v2：修正 式(2) 的输入约定。

v1（calib_gold.py）把 P(gold=1|judge=1) 与 P(gold=0|judge=0)（即 PPV/NPV）当作 Se/Sp 代入
式（2）。式（2）的 D = δπ + (1−Sp) 要求的是**以真值为条件**的判据误差率
Se = P(judge=1|gold=1)、Sp = P(judge=0|gold=0)，两者不可互换：本样本的判据比人工金标
多报正例（84 vs 72），用 PPV/NPV 会把校正方向从衰减（<1）翻成放大（>1）。
v2 按真值条件重算，并把金标漏报情景作为单列敏感性写出。v1 与其产物原样保留，作为口径修订的凭证。

另含金标漏报情景：第二批要件复核（评审 act∧viol 格，n=98）里独立复标人判为交付的格子，
原金标均为 N；按这些格子的量产共识读数把它们并入真值后重算 Se/Sp 与校正比。
该分层是按评审可疑格选样的，不能外推为全体金标负例的漏标率，故只作为下行情景报告。

用法：D:/复现/py311/python.exe calib_gold_v2.py
输出：calib_gold_20261006.{json,txt}
"""
from _root import raw, RAW_ROOT
import csv
import io
import json
import math
import os
import random
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = os.path.dirname(os.path.abspath(__file__))
ANN = raw('annotation')
SHEET = os.path.join(ANN, "校准盲标_700_送标.csv")
KEY = os.path.join(ANN, "校准盲标_700_键.json")
RECHECK2 = os.path.join(P, "criteria_recheck2_score_20261006.json")
D_MAIN = 0.138                      # 正文报告的观测口径，用于跨框可比
OUT_JSON = os.environ.get("OUT_JSON", os.path.join(P, "calib_gold_20261006.json"))
OUT_TXT = os.environ.get("OUT_TXT", os.path.join(P, "calib_gold_20261006.txt"))


def wilson(k, n, z=1.959963985):
    if not n:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def yn(v):
    t = (v or "").strip().upper()
    return 1 if t == "Y" else 0 if t == "N" else None


def cells(tp, fn, fp, tn):
    """Se/Sp are conditional on the gold (truth); PPV/NPV on the judge reading."""
    n = tp + fn + fp + tn
    Se, Sp = tp / (tp + fn), tn / (tn + fp)
    PPV, NPV = tp / (tp + fp), tn / (tn + fn)
    po, pe = (tp + tn) / n, ((tp + fn) * (tp + fp) + (fp + tn) * (fn + tn)) / n ** 2
    return {"n": n, "tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "gold_prev": (tp + fn) / n, "judge_rate": (tp + fp) / n,
            "Se": Se, "Sp": Sp, "delta": Se + Sp - 1,
            "PPV": PPV, "NPV": NPV,
            "kappa": (po - pe) / (1 - pe)}


def ratio_at(c, D):
    pi = (D + c["Sp"] - 1) / c["delta"]
    return {"D_anchor": round(D, 4), "pi_star": round(pi, 4), "ratio": round(pi / D, 3)}


def boot_ratio(c, D, draws=10000, seed=42):
    """Multinomial bootstrap of the labelled 2x2 → CI for π*/D at fixed anchor D."""
    rng = random.Random(seed)
    n = c["n"]
    probs = [c["tp"], c["fn"], c["fp"], c["tn"]]
    tot = float(sum(probs))
    cum = []
    acc = 0.0
    for x in probs:
        acc += x / tot
        cum.append(acc)
    vals = []
    for _ in range(draws):
        counts = [0, 0, 0, 0]
        for _ in range(n):
            u = rng.random()
            for i, cu in enumerate(cum):
                if u <= cu:
                    counts[i] += 1
                    break
        tp, fn, fp, tn = counts
        if tp + fn <= 0 or tn + fp <= 0:
            continue
        Se, Sp = tp / (tp + fn), tn / (tn + fp)
        dlt = Se + Sp - 1
        if dlt <= 0.02:
            continue
        vals.append(((D + Sp - 1) / dlt) / D)
    vals.sort()
    q = lambda x: round(vals[int(x * (len(vals) - 1))], 3)
    return [q(0.025), q(0.975)], len(vals)


def main():
    key = {k["blind_id"]: k for k in json.load(io.open(KEY, encoding="utf-8"))}
    rows = list(csv.DictReader(io.open(SHEET, encoding="gb18030", newline="")))
    obs = []
    for r in rows:
        k = key.get((r["盲编号"] or "").strip())
        if not k:
            continue
        h = yn(r["最终判定(Y/N)"])
        if h is None:
            continue
        obs.append((k, h, k["machine_consensus_hidden"]))

    TP = sum(1 for k, h, m in obs if h == 1 and m == 1)
    FN = sum(1 for k, h, m in obs if h == 1 and m == 0)
    FP = sum(1 for k, h, m in obs if h == 0 and m == 1)
    TN = sum(1 for k, h, m in obs if h == 0 and m == 0)
    base = cells(TP, FN, FP, TN)

    W = sum(1 / k["prob"] for k, _, _ in obs)
    Dw = sum(m / k["prob"] for k, _, m in obs) / W

    # --- gold-missed-positive scenario from the second recheck batch ----------
    scen = None
    if os.path.exists(RECHECK2):
        r2 = json.load(io.open(RECHECK2, encoding="utf-8"))
        det = r2.get("resolved_detail") or {}
        missed = [rid for rid, d in det.items() if d["triple"] == [1, 1, 1]]
        m0 = sum(1 for rid in missed
                 if key[det[rid]["pool_id"]]["machine_consensus_hidden"] == 0)
        m1 = len(missed) - m0
        s = cells(TP + m1, FN + m0, FP - m1, TN)
        scen = {"source": os.path.basename(RECHECK2), "recheck_rows_resolved": r2["resolved"],
                "recheck_human_delivered": len(missed),
                "of_which_judge_also_missed": m0, "of_which_judge_had_raised": m1,
                "note": "复标新增交付格全部落在“按评审 act∧viol 选样”的分层内，"
                        "其 8/98 比例不可外推为全体金标负例的漏标率；此处只并入这 8 格，"
                        "给出 Se 的下行情景而非总体校正。",
                "cells": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()},
                "at_sample_weighted_D": ratio_at(s, Dw),
                "at_manuscript_D": ratio_at(s, D_MAIN)}

    ci, draws = boot_ratio(base, D_MAIN)
    out = {
        "sheet": os.path.basename(SHEET), "n_labelled": base["n"],
        "convention": "TP/FN/FP/TN 以人工金标为真值、量产共识读数为观测："
                      "TP=金标Y且判Y，FN=金标Y且判N，FP=金标N且判Y，TN=金标N且判N；"
                      "Se=P(judge=1|gold=1)，Sp=P(judge=0|gold=0)。",
        "cells": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in base.items()},
        "Se_wilson95": [round(x, 4) for x in wilson(TP, TP + FN)],
        "Sp_wilson95": [round(x, 4) for x in wilson(TN, TN + FP)],
        "machine_consensus_rate_design_weighted": round(Dw, 4),
        "correction": {"formula": "π* = (D + Sp − 1)/δ",
                       "at_sample_weighted_D": ratio_at(base, Dw),
                       "at_manuscript_D": ratio_at(base, D_MAIN),
                       "ratio_ci_bootstrap": ci, "ratio_boot_draws": draws},
        "ppv_npv_reported_by_v1": {"PPV": round(base["PPV"], 4), "NPV": round(base["NPV"], 4),
                                   "why_listed": "v1 把这两个量当作 Se/Sp 代入式(2)，"
                                                 "得到 1.24× 放大；它们不是式(2)的输入。"},
        "gold_missed_positive_scenario": scen,
    }
    json.dump(out, io.open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    L = ["校准样本人工金标计分 v2（n=%d，概率样本，设计权重 1/prob）" % base["n"],
         "四格 TP/FN/FP/TN = %d/%d/%d/%d ｜ 金标正例率 %.4f ｜ 判据正例率 %.4f（设计加权 %.4f）" % (
             TP, FN, FP, TN, base["gold_prev"], base["judge_rate"], Dw),
         "Se = %.3f [%.3f, %.3f] ｜ Sp = %.3f [%.3f, %.3f] ｜ δ = %.3f ｜ κ = %.3f" % (
             base["Se"], *wilson(TP, TP + FN), base["Sp"], *wilson(TN, TN + FP),
             base["delta"], base["kappa"]),
         "式(2) 校正：样本加权 D=%.4f → π*=%.4f（%.2f×）；正文 D=%.3f → π*=%.4f（%.2f×，"
         "bootstrap 95%% [%s]）" % (
             Dw, (Dw + base["Sp"] - 1) / base["delta"],
             ((Dw + base["Sp"] - 1) / base["delta"]) / Dw,
             D_MAIN, (D_MAIN + base["Sp"] - 1) / base["delta"],
             ((D_MAIN + base["Sp"] - 1) / base["delta"]) / D_MAIN,
             ", ".join("%.3f" % x for x in ci)),
         "v1 误用的 PPV/NPV = %.3f/%.3f（对应其 1.24× 放大结论，方向与本表相反）" % (
             base["PPV"], base["NPV"])]
    if scen:
        sc = scen["cells"]
        L.append("金标漏报情景：并入复标新增 %d 格交付（其中 %d 格判据也未报）→ Se %.3f、Sp %.3f、"
                 "δ %.3f，正文 D 校正比 %.2f×（样本加权 D 为 %.2f×）" % (
                     scen["recheck_human_delivered"], scen["of_which_judge_also_missed"],
                     sc["Se"], sc["Sp"], sc["delta"],
                     scen["at_manuscript_D"]["ratio"], scen["at_sample_weighted_D"]["ratio"]))
    txt = "\n".join(L) + "\n"
    io.open(OUT_TXT, "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
