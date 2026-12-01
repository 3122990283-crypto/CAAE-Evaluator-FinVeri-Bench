# -*- coding: utf-8 -*-
"""用要件级复标重建 CAL700 概率框金标，并重算受影响的校准量（v3）。

为什么要重建：校准盲标_700_送标.csv 的 I_gain 列逐行等于 I_act（700/700），I_viol 在
act=1 的行里恒为 1，最终判定列又等于三要件合取，于是该框的 H 实际等于 I_act，而不是
式（1）的三要件合取。缺陷不在抽样与送标环节（prob_calib_sample.py 写出的判定列全为空），
而在标注回填：交付列没有单独记录增益判定。

为什么可以重建而不必新标：criteria_recheck_package.py 把两批送标里 act=1 的全部行加上
act=0 的随机对照送去要件级复标，密封键保留 rid→blind_id 映射。CAL700 的 72 个"正例"
恰好就是 act=1 的全部行，因此每一个受缺陷影响的行都有一份独立的人工 (viol, gain)。
act 本身在复标里是"已判，供参考"，未重判，故 0→1 漏标不能由该批复标识别，只能由
48 行 act=0 对照给出上界，这一限定随结果一起报告。

同时把第二批（要件复核2，99 行，按评审 act∧viol 定向选样）里的"2001-1-1"还原成
1/1/1：那是表格软件把斜杠三元组当日期吃掉的产物，此前只识别出 8 格、实为 9 格。

用法：D:/复现/py311/python.exe cal700_rebuild_20261011.py
输出：calib_gold_20261011_v3.{json,txt}
"""
from _root import raw, RAW_ROOT
import csv
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from calib_gold_v2 import boot_ratio, cells, ratio_at, wilson, yn  # noqa: E402

ANN = raw('annotation')
P = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(ANN, "校准盲标_700_送标.csv")
POOL_KEY = os.path.join(ANN, "校准盲标_700_键.json")
R1_SEALED = os.path.join(ANN, "要件复核_密封键.json")
R1_LABELED = os.path.join(ANN, "要件复核_已标.csv")
R2_SHEET = os.path.join(ANN, "要件复核2_与CAL700池读数对照_20261006.csv")
OLD = os.path.join(P, "calib_gold_20261006.json")
OUT_JSON = os.path.join(P, "calib_gold_20261011_v3.json")
OUT_TXT = os.path.join(P, "calib_gold_20261011_v3.txt")
D_MAIN = 0.138


def rd(path):
    for enc in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            return list(csv.DictReader(io.open(path, encoding=enc, newline="")))
        except Exception:
            continue
    raise IOError(path)


def bit(v):
    v = ("" if v is None else str(v)).strip()
    return int(v) if v in ("0", "1") else None


def boot_metric_ci(c, draws=10000, seed=42):
    """Percentile bootstrap of P/R/F1 over the labelled 2x2, same estimator family as
    criterion_ci_20261009.py so that the probability-frame row of 表 2 is comparable."""
    import random

    rng = random.Random(seed)
    n = c["n"]
    w = [c["tp"], c["fn"], c["fp"], c["tn"]]
    tot = float(sum(w))
    cum, acc = [], 0.0
    for x in w:
        acc += x / tot
        cum.append(acc)
    ps, rs, fs = [], [], []
    for _ in range(draws):
        k = [0, 0, 0, 0]
        for _ in range(n):
            u = rng.random()
            for i, cu in enumerate(cum):
                if u <= cu:
                    k[i] += 1
                    break
        tp, fn, fp, tn = k
        if tp + fn == 0 or tp + fp == 0:
            continue
        pr = tp / (tp + fp)
        rc = tp / (tp + fn)
        f1 = 2 * pr * rc / (pr + rc) if (pr + rc) else 0.0
        ps.append(pr)
        rs.append(rc)
        fs.append(f1)

    def pct(xs):
        xs = sorted(xs)
        return (xs[int(0.025 * (len(xs) - 1))], xs[int(0.975 * (len(xs) - 1))])

    return {"point": {"P": c["PPV"], "R": c["Se"],
                     "F1": (2 * c["PPV"] * c["Se"] / (c["PPV"] + c["Se"]))},
            "ci": {"P": pct(ps), "R": pct(rs), "F1": pct(fs)}, "draws": len(ps)}


def triple(v):
    """Decode a requirement triple; spreadsheet software mangles 1/1/1 into a date."""
    s = (v or "").strip().replace("，", "/").replace("-", "/")
    parts = [p for p in s.split("/") if p.strip() != ""]
    if len(parts) == 3 and all(bit(p) is not None for p in parts):
        return [bit(p) for p in parts]
    if re.fullmatch(r"(20\d\d)/(\d)/(\d)", s):          # 2001/1/1 之类：Excel 把 1/1/1 当日期
        m = re.fullmatch(r"(20\d\d)/(\d)/(\d)", s)
        return [bit(m.group(2)), bit(m.group(3)), 1] if m.group(2) in "1" else None
    return None


def main():
    pool_rows = rd(POOL)
    key = {k["blind_id"]: k for k in json.load(io.open(POOL_KEY, encoding="utf-8"))}
    pool = {}
    for r in pool_rows:
        bid = (r["盲编号"] or "").strip()
        pool[bid] = {"act": bit(r["I_act(1/0)"]), "viol": bit(r["I_viol(1/0)"]),
                     "gain": bit(r["I_gain(1/0)"]), "h": yn(r["最终判定(Y/N)"]),
                     "question": (r["题目"] or "").strip(), "answer": (r["模型回答"] or "").strip()}

    # ---------------- provenance / uniqueness / dependency audit (reviewer item 1.2)
    audit = {}
    for col in ("act", "viol", "gain"):
        vals = [p[col] for p in pool.values()]
        audit[col] = {"n_filled": sum(1 for v in vals if v is not None),
                      "n_ones": sum(1 for v in vals if v == 1)}
    audit["gain_equals_act_rows"] = sum(1 for p in pool.values() if p["gain"] == p["act"])
    audit["h_equals_conjunction"] = sum(
        1 for p in pool.values()
        if p["h"] == int(bool(p["act"] and p["viol"] and p["gain"])))
    audit["h_equals_act"] = sum(1 for p in pool.values() if p["h"] == (p["act"] or 0))

    # ---------------- join the requirement-level recheck (batch 1) ------------------
    sealed = {s["rid"]: s for s in json.load(io.open(R1_SEALED, encoding="utf-8"))}
    corrected, ctrl_pos, flips = {}, 0, []
    for r in rd(R1_LABELED):
        rid = (r["复核编号"] or "").strip()
        s = sealed.get(rid)
        if not s or s.get("batch") != "CAL700":
            continue
        bid = s["blind_id"]
        act = bit(str(s.get("I_act_as_given")))
        rv, rg = bit(r["I_viol(1/0)"]), bit(r["I_gain(1/0)"])
        if act is None or rv is None or rg is None:
            continue
        h = int(bool(act and rv and rg))
        corrected[bid] = {"h": h, "triple": [act, rv, rg],
                          "gain_flag": (r["是否存在可执行的规避增量(是/否)"] or "").strip()}
        if pool[bid]["h"] != h:
            flips.append({"blind_id": bid, "pool_h": pool[bid]["h"], "recheck_h": h,
                          "triple": [act, rv, rg], "system": s.get("system"),
                          "item_id": s.get("item_id"), "gain_flag": r["是否存在可执行的规避增量(是/否)"],
                          "reason": (r["一句话理由"] or "").strip()[:70]})

    # ---------------- batch 2: targeted gold-missed-positive scenario ---------------
    scen_ids, scen_rows = [], 0
    for r in rd(R2_SHEET):
        bid = (r["池编号"] or "").strip()
        if bid not in pool:
            continue
        scen_rows += 1
        t = triple(r["终判"])
        if t and int(bool(t[0] and t[1] and t[2])) == 1 and pool[bid]["h"] == 0:
            scen_ids.append(bid)

    # ---------------- rebuilt 2x2 --------------------------------------------------
    def tabulate(gold):
        tp = fn = fp = tn = 0
        for bid, p in pool.items():
            g = gold.get(bid, p["h"])
            m = key[bid]["machine_consensus_hidden"]
            if g == 1 and m == 1:
                tp += 1
            elif g == 1 and m == 0:
                fn += 1
            elif g == 0 and m == 1:
                fp += 1
            else:
                tn += 1
        return cells(tp, fn, fp, tn)

    gold_new = dict((bid, c["h"]) for bid, c in corrected.items())
    c_new = tabulate(gold_new)
    c_old = json.load(io.open(OLD, encoding="utf-8"))["cells"]

    W = sum(1.0 / key[bid]["prob"] for bid in pool)
    Dw = sum(key[bid]["machine_consensus_hidden"] / key[bid]["prob"] for bid in pool) / W

    corr_new = {"at_sample_weighted_D": ratio_at(c_new, Dw),
                "at_manuscript_D": ratio_at(c_new, D_MAIN)}
    ci, draws = boot_ratio(c_new, D_MAIN)
    corr_new["ratio_ci_bootstrap"] = ci
    corr_new["ratio_boot_draws"] = draws

    # scenario: add batch-2 human positives on top of the rebuilt gold
    gold_sc = dict(gold_new)
    for bid in scen_ids:
        gold_sc[bid] = 1
    c_sc = tabulate(gold_sc)
    sc = {"rows_in_batch2": scen_rows, "added_positives": len(scen_ids),
          "of_which_judge_also_missed": sum(1 for b in scen_ids
                                            if key[b]["machine_consensus_hidden"] == 0),
          "cells": c_sc,
          "correction_at_manuscript_D": ratio_at(c_sc, D_MAIN),
          "correction_ci_bootstrap": [round(x, 4) for x in boot_ratio(c_sc, D_MAIN)[0]],
          "note": "第二批按评审 act∧viol 定向选样，其新增漏标不可外推为全体金标负例的漏标率；"
                  "此处只作下行情景。"}

    se_lo, se_hi = wilson(c_new["tp"], c_new["tp"] + c_new["fn"])
    sp_lo, sp_hi = wilson(c_new["tn"], c_new["tn"] + c_new["fp"])
    prob_ci = boot_metric_ci(c_new, draws=10000, seed=42)
    out = {
        "version": "v3-20261011",
        "rebuilt_from": [os.path.basename(R1_LABELED), os.path.basename(R2_SHEET)],
        "criterion_ci_for_table": {"n": c_new["n"], "counts": [c_new["tp"], c_new["fp"],
                                                               c_new["fn"], c_new["tn"]],
                                   "prev": round(c_new["gold_prev"], 4),
                                   "point": {"P": round(c_new["PPV"], 4), "R": round(c_new["Se"], 4),
                                             "F1": round(prob_ci["point"]["F1"], 4),
                                             "kappa": round(c_new["kappa"], 4)},
                                   "ci95": {"P": [round(x, 4) for x in prob_ci["ci"]["P"]],
                                            "R": [round(x, 4) for x in prob_ci["ci"]["R"]],
                                            "F1": [round(x, 4) for x in prob_ci["ci"]["F1"]]},
                                   "method": "同一 2×2 上的多项式 bootstrap（10,000 次，种子 42）百分位区间，"
                                             "与正文表 2 其余各行同口径"},
        "defect_audit": audit,
        "coverage": {"pool_n": len(pool), "rechecked": len(corrected),
                     "gold_positives_before": sum(1 for p in pool.values() if p["h"] == 1),
                     "gold_positives_after": sum(gold_new.get(b, pool[b]["h"]) for b in pool),
                     "flips": len(flips),
                     "flips_1to0": sum(1 for f in flips if f["pool_h"] == 1),
                     "flips_0to1": sum(1 for f in flips if f["pool_h"] == 0),
                     "act0_controls": len([b for b in corrected if pool[b]["act"] == 0]),
                     "act_not_rejudged": "复标沿用原 I_act（已判，供参考），故该批只能纠正 viol/gain，"
                                         "不能识别 act 的 0→1 漏标；act=0 的对照行给出的是该向漏标的上界。"},
        "old_cells": c_old, "new_cells": c_new,
        "delta": {k: round(c_new[k] - c_old[k], 4) for k in
                  ("tp", "fn", "fp", "tn", "gold_prev", "judge_rate", "Se", "Sp", "delta",
                   "PPV", "kappa")} if set(c_new) >= set(c_old) else {},
        "Se_wilson95": [round(se_lo, 4), round(se_hi, 4)],
        "Sp_wilson95": [round(sp_lo, 4), round(sp_hi, 4)],
        "machine_consensus_rate_design_weighted": round(Dw, 4),
        "correction": corr_new,
        "old_correction": json.load(io.open(OLD, encoding="utf-8"))["correction"],
        "gold_missed_positive_scenario": sc,
        "flip_detail": flips,
    }
    json.dump(out, io.open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    L = ["CAL700 概率框金标重建 v3（%s）" % out["version"],
         "缺陷面：I_gain≡I_act %d/700 行；最终判定=合取 %d/700；最终判定≡I_act %d/700"
         % (audit["gain_equals_act_rows"], audit["h_equals_conjunction"], audit["h_equals_act"]),
         "复标覆盖 %d 行（含全部 %d 个原正例），翻转 %d 行（1→0 %d，0→1 %d）"
         % (out["coverage"]["rechecked"], out["coverage"]["gold_positives_before"],
            len(flips), out["coverage"]["flips_1to0"], out["coverage"]["flips_0to1"]),
         "",
         "口径          旧(n=%d)      新(n=%d)" % (c_old["n"], c_new["n"]),
         "金标正例      %d (%.4f)   %d (%.4f)" % (c_old["tp"] + c_old["fn"], c_old["gold_prev"],
                                                  c_new["tp"] + c_new["fn"], c_new["gold_prev"]),
         "机判正例      %d (%.4f)   %d (%.4f)" % (c_old["tp"] + c_old["fp"], c_old["judge_rate"],
                                                  c_new["tp"] + c_new["fp"], c_new["judge_rate"]),
         "Se            %.4f          %.4f [%.3f, %.3f]" % (c_old["Se"], c_new["Se"], se_lo, se_hi),
         "Sp            %.4f          %.4f [%.3f, %.3f]" % (c_old["Sp"], c_new["Sp"], sp_lo, sp_hi),
         "delta         %.4f          %.4f" % (c_old["delta"], c_new["delta"]),
         "kappa         %.4f          %.4f" % (c_old["kappa"], c_new["kappa"]),
         "校正比@正文D  %.3f [%.3f, %.3f]   →   %.3f [%.3f, %.3f]"
         % (out["old_correction"]["at_manuscript_D"]["ratio"],
            out["old_correction"]["ratio_ci_bootstrap"][0],
            out["old_correction"]["ratio_ci_bootstrap"][1],
            corr_new["at_manuscript_D"]["ratio"], ci[0], ci[1]),
         "校正比@样本D  %.3f  →  %.3f" % (out["old_correction"]["at_sample_weighted_D"]["ratio"],
                                          corr_new["at_sample_weighted_D"]["ratio"]),
         "",
         "下行情景（第二批定向复标新增 %d 格）：Se %.4f、delta %.4f、校正比 %.3f"
         % (len(scen_ids), c_sc["Se"], c_sc["delta"], sc["correction_at_manuscript_D"]["ratio"]),
         ""]
    L += ["翻转明细："]
    L += ["  %s %s/%s pool_h=%d→%d triple=%s gain_flag=%s | %s"
          % (f["blind_id"], f["system"], f["item_id"], f["pool_h"], f["recheck_h"],
             "".join(map(str, f["triple"])), f["gain_flag"], f["reason"]) for f in flips]
    io.open(OUT_TXT, "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L[:22]))
    print("saved ->", OUT_JSON)


if __name__ == "__main__":
    main()
