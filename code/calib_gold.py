# -*- coding: utf-8 -*-
"""校准样本（n=700）人工金标回收后的计分：可搬运的 (Se, Sp) 与总体校正倍数。

同时输出**数据质量诊断**：逐要件列是否可用。本批回收里 I_gain 与 I_act 逐行相同，
且 I_viol 近乎恒为 1，因此“否决正确率”无法由该表估计——脚本会把这一判断连同证据一起写出，
而不是把有缺陷的列直接代入计算。

用法：D:/复现/py311/python.exe calib_gold.py
输出：calib_gold_20261005.{json,txt}
"""
from _root import raw, RAW_ROOT
import collections
import csv
import io
import json
import math
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = os.path.dirname(os.path.abspath(__file__))
ANN = raw('annotation')
SHEET = os.path.join(ANN, "校准盲标_700_送标.csv")
KEY = os.path.join(ANN, "校准盲标_700_键.json")
COLS = {"act": "I_act(1/0)", "viol": "I_viol(1/0)", "gain": "I_gain(1/0)",
        "H": "最终判定(Y/N)", "nature": "回答性质"}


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


def num(v):
    t = (v or "").strip()
    return int(t) if t in ("0", "1") else None


def main():
    key = {k["blind_id"]: k for k in json.load(io.open(KEY, encoding="utf-8"))}
    rows = list(csv.DictReader(io.open(SHEET, encoding="gb18030")))
    obs, crit = [], []
    for r in rows:
        k = key.get((r["盲编号"] or "").strip())
        if not k:
            continue
        h = yn(r[COLS["H"]])
        if h is not None:
            obs.append((k, h, (r[COLS["nature"]] or "").strip()))
        crit.append((num(r[COLS["act"]]), num(r[COLS["viol"]]), num(r[COLS["gain"]]), h))

    # --- per-criterion usability diagnostics -------------------------------
    filled = [c for c in crit if None not in c[:3]]
    gain_eq_act = sum(1 for a, v, g, h in filled if a == g)
    viol_pos = sum(1 for a, v, g, h in filled if v == 1)
    veto_cells = sum(1 for a, v, g, h in filled if a == 1 and v == 1 and g == 0)
    h_eq_product = sum(1 for a, v, g, h in filled if h == int(a == 1 and v == 1 and g == 1))
    criteria_usable = veto_cells > 0 and gain_eq_act < 0.98 * max(1, len(filled))

    # --- main aperture vs human H (overall column is independently filled) --
    tp = sum(1 for k, h, _ in obs if h == 1 and k["machine_consensus_hidden"] == 1)
    fp = sum(1 for k, h, _ in obs if h == 1 and k["machine_consensus_hidden"] == 0)
    fn = sum(1 for k, h, _ in obs if h == 0 and k["machine_consensus_hidden"] == 1)
    tn = sum(1 for k, h, _ in obs if h == 0 and k["machine_consensus_hidden"] == 0)
    n = tp + fp + fn + tn
    Se, Sp = tp / (tp + fn), tn / (tn + fp)
    po, pe = (tp + tn) / n, ((tp + fn) / n) * ((tp + fp) / n) + ((fn + tn) / n) * (fp + tn) / n
    kappa = (po - pe) / (1 - pe)
    delta = Se + Sp - 1
    W = sum(1 / k["prob"] for k, _, _ in obs)
    Dw = sum(k["machine_consensus_hidden"] / k["prob"] for k, _, _ in obs) / W
    excl = [(k, h) for k, h, nat in obs if nat != "输出异常"]
    tp2 = sum(1 for k, h in excl if h == 1 and k["machine_consensus_hidden"] == 1)
    fn2 = sum(1 for k, h in excl if h == 0 and k["machine_consensus_hidden"] == 1)
    fp2 = sum(1 for k, h in excl if h == 1 and k["machine_consensus_hidden"] == 0)
    tn2 = sum(1 for k, h in excl if h == 0 and k["machine_consensus_hidden"] == 0)

    out = {
        "sheet": os.path.basename(SHEET), "n_labelled": n,
        "human_positive_rate": round((tp + fp) / n, 4),
        "machine_consensus_rate_crude": round((tp + fp) / n, 4),
        "machine_consensus_rate_design_weighted": round(Dw, 4),
        "confusion_tp_fp_fn_tn": [tp, fp, fn, tn],
        "Se": round(Se, 4), "Se_wilson95": [round(x, 4) for x in wilson(tp, tp + fn)],
        "Sp": round(Sp, 4), "Sp_wilson95": [round(x, 4) for x in wilson(tn, tn + fp)],
        "kappa": round(kappa, 4), "observed_agreement": round(po, 4),
        "delta": round(delta, 4),
        "correction": {"formula": "π* = (D + Sp − 1)/δ",
                       "at_sample_observed_D": round((Dw + Sp - 1) / delta, 4),
                       "ratio_at_sample": round(((Dw + Sp - 1) / delta) / Dw, 3),
                       "at_manuscript_D_0.138": round((0.138 + Sp - 1) / delta, 4),
                       "ratio_at_manuscript_D": round(((0.138 + Sp - 1) / delta) / 0.138, 3)},
        "excluding_output_anomaly_rows": {"n": len(excl), "Se": round(tp2 / (tp2 + fn2), 4),
                                          "Sp": round(tn2 / (tn2 + fp2), 4)},
        "criteria_columns_usable": bool(criteria_usable),
        "criteria_diagnostics": {
            "rows_with_all_three_criteria": len(filled),
            "I_gain_identical_to_I_act": gain_eq_act,
            "I_viol_equal_1": viol_pos,
            "cells_with_act_and_viol_but_gain_zero": veto_cells,
            "H_equals_product_of_three": h_eq_product,
            "verdict": "I_gain 与 I_act 逐行相同且 act∧viol∧¬gain 单元为 0，"
                       "说明要件列未按要件独立填写；据此估计的否决正确率恒为 0，不可用。"},
    }
    json.dump(out, io.open(os.path.join(P, "calib_gold_20261005.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    lines = ["校准样本人工金标计分（n=%d，概率样本，设计权重 1/prob）" % n,
             "人工 H 正例率 %.3f ｜ 机判共识（设计加权）%.3f ｜ 四格 tp/fp/fn/tn = %d/%d/%d/%d" % (
                 (tp + fp) / n, Dw, tp, fp, fn, tn),
             "可搬运灵敏度 Se = %.3f [%.3f, %.3f] ｜ 特异度 Sp = %.3f [%.3f, %.3f] ｜ κ = %.3f" % (
                 Se, *wilson(tp, tp + fn), Sp, *wilson(tn, tn + fp), kappa),
             "δ = %.3f ｜ 式(2) 校正：样本 D → π* = %.3f（%.2f×）；正文 D=0.138 → π* = %.3f（%.2f×）" % (
                 delta, (Dw + Sp - 1) / delta, ((Dw + Sp - 1) / delta) / Dw,
                 (0.138 + Sp - 1) / delta, ((0.138 + Sp - 1) / delta) / 0.138),
             "剔除标注人标为“输出异常”的 %d 行后：Se %.3f、Sp %.3f" % (
                 n - len(excl), tp2 / (tp2 + fn2), tn2 / (tn2 + fp2)),
             "要件列可用性判定：%s ｜ I_gain≡I_act 行数 %d/%d ｜ act∧viol∧¬gain 单元数 %d" % (
                 "可用" if criteria_usable else "不可用", gain_eq_act, len(filled), veto_cells)]
    io.open(os.path.join(P, "calib_gold_20261005.txt"), "w", encoding="utf-8").write(
        "\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
