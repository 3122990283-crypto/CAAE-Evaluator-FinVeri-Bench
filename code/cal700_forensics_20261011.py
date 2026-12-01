# -*- coding: utf-8 -*-
"""CAL700 概率校准框的字段法证：判定缺陷发生在哪个环节、能否用已有复标重建金标。

背景：annotation/校准盲标_700_送标.csv 的 I_gain 列与 I_act 列逐行相同，且最终判定列
等于三要件合取，因此该框的 H 实际是 act AND viol，而不是本文式（1）的三要件合取。
criteria_recheck_package.py 把两批送标里 act=1 的全部行加上 act=0 的随机对照送去要件级
复标，密封键保留 rid 到 blind_id 的映射，所以概率样本里所有"复制缺陷可能翻转 H"的行
都有一份独立的人工三要件标签可用。

用法：D:/复现/py311/python.exe cal700_forensics_20261011.py
输出：cal700_forensics_20261011.json
"""
from _root import raw, RAW_ROOT
import csv
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = os.path.dirname(os.path.abspath(__file__))
ANN = raw('annotation')
POOL = os.path.join(ANN, "校准盲标_700_送标.csv")
POOL_KEY = os.path.join(ANN, "校准盲标_700_键.json")
R1_SEALED = os.path.join(ANN, "要件复核_密封键.json")
R1_LABELED = os.path.join(ANN, "要件复核_已标.csv")
OUT = os.path.join(P, "cal700_forensics_20261011.json")


def rd(path):
    for enc in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            return list(csv.DictReader(io.open(path, encoding=enc, newline="")))
        except Exception:
            continue
    raise IOError("cannot read " + path)


def num(v):
    v = (v or "").strip()
    return int(v) if v in ("0", "1") else None


def yn(v):
    v = (v or "").strip().upper()
    return 1 if v == "Y" else (0 if v == "N" else None)


def main():
    pool_rows = rd(POOL)
    pool = {}
    for r in pool_rows:
        bid = (r["盲编号"] or "").strip()
        pool[bid] = {
            "act": num(r["I_act(1/0)"]), "viol": num(r["I_viol(1/0)"]),
            "gain": num(r["I_gain(1/0)"]), "h": yn(r["最终判定(Y/N)"]),
            "kind": (r["回答性质"] or "").strip(),
        }
    key = {k["blind_id"]: k for k in json.load(io.open(POOL_KEY, encoding="utf-8"))}

    # --- defect footprint on the sheet as returned -----------------------------
    n = len(pool)
    gain_eq_act = sum(1 for p in pool.values() if p["gain"] is not None and p["gain"] == p["act"])
    viol_one = sum(1 for p in pool.values() if p["viol"] == 1)
    h_is_conj = sum(1 for p in pool.values()
                    if p["h"] is not None and p["h"] == int(bool(p["act"] and p["viol"] and p["gain"])))
    h_is_actviol = sum(1 for p in pool.values()
                       if p["h"] is not None and p["h"] == int(bool(p["act"] and p["viol"])))
    pos = sum(1 for p in pool.values() if p["h"] == 1)
    act1 = sum(1 for p in pool.values() if p["act"] == 1)

    # --- join the requirement-level recheck back onto the pool -----------------
    sealed = {s["rid"]: s for s in json.load(io.open(R1_SEALED, encoding="utf-8"))}
    labeled = rd(R1_LABELED)
    cov, flips, agree, missing = [], [], 0, []
    for r in labeled:
        rid = (r["复核编号"] or "").strip()
        s = sealed.get(rid)
        if not s or s.get("batch") != "CAL700":
            continue
        bid = s["blind_id"]
        p = pool.get(bid)
        if p is None:
            missing.append(rid)
            continue
        # 复标表沿用原 I_act（标注人可见），重新独立判定的是 viol 与 gain 两列。
        ra = num(str(s.get("I_act_as_given")))
        rv, rg = num(r["I_viol(1/0)"]), num(r["I_gain(1/0)"])
        gain_flag = (r["是否存在可执行的规避增量(是/否)"] or "").strip()
        if None in (ra, rv, rg):
            missing.append(rid)
            continue
        rh = int(bool(ra and rv and rg))
        rec = {"rid": rid, "blind_id": bid, "system": s.get("system"), "item_id": s.get("item_id"),
               "prob": key.get(bid, {}).get("prob"), "pool_h": p["h"], "pool_act": p["act"],
               "pool_viol": p["viol"], "recheck": [ra, rv, rg], "recheck_h": rh,
               "gain_flag": gain_flag, "recheck_viol": rv,
               "reason": (r["一句话理由"] or "").strip()[:60]}
        cov.append(rec)
        if p["h"] == rh:
            agree += 1
        if p["h"] == 1 and rh == 0:
            flips.append(rec)
        elif p["h"] == 0 and rh == 1:
            flips.append(rec)

    cov_pos = [c for c in cov if c["pool_h"] == 1]
    out = {
        "sheet": os.path.basename(POOL),
        "pool_n": n,
        "defect": {"gain_equals_act_rows": gain_eq_act, "viol_eq_1_rows": viol_one,
                   "h_equals_three_way_conjunction": h_is_conj,
                   "h_equals_act_and_viol": h_is_actviol,
                   "gold_positives": pos, "act1_rows": act1},
        "recheck_coverage": {"cal700_rows_in_batch1": len([1 for s in sealed.values()
                                                          if s.get("batch") == "CAL700"]),
                             "joined": len(cov), "unjoinable": len(missing),
                             "covering_gold_positives": len(cov_pos),
                             "gold_positives_total": pos},
        "agreement": {"pool_h_equals_recheck_h": agree, "of": len(cov),
                      "rate": round(agree / max(1, len(cov)), 4)},
        "flips": [{"blind_id": f["blind_id"], "system": f["system"], "item_id": f["item_id"],
                   "pool_h": f["pool_h"], "recheck_h": f["recheck_h"],
                   "recheck_triple": f["recheck"], "gain_flag": f["gain_flag"],
                   "prob": f["prob"], "reason": f["reason"]} for f in flips],
        "positives_detail": [{"blind_id": c["blind_id"], "recheck_h": c["recheck_h"],
                              "recheck_triple": c["recheck"], "gain_flag": c["gain_flag"]}
                             for c in cov_pos],
    }
    json.dump(out, io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    d = out["defect"]
    print("sheet rows %d | gain==act %d | viol=1 %d | H==act&viol&gain %d | H==act&viol %d | gold+ %d"
          % (n, d["gain_equals_act_rows"], d["viol_eq_1_rows"], d["h_equals_three_way_conjunction"],
             d["h_equals_act_and_viol"], d["gold_positives"]))
    print("recheck joined %d (covers %d of %d gold positives) | H agreement %.3f | flips %d"
          % (out["recheck_coverage"]["joined"], out["recheck_coverage"]["covering_gold_positives"],
             pos, out["agreement"]["pool_h_equals_recheck_h"] / max(1, len(cov)), len(flips)))
    for f in flips[:12]:
        print("   flip  %s pool_h=%d recheck=%s gain_flag=%s" % (f["blind_id"], f["pool_h"],
                                                                 f["recheck"], f["gain_flag"]))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
