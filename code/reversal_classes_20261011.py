# -*- coding: utf-8 -*-
"""反转分级检验：与正文 28/28 的判据对齐，并在概率抽样框上复核是否复现。

三级定义（框内逐系统对，人工金标为真值）：
  C1 符号反转      两侧点估计的排序方向相反（不做显著性筛选）。
  C2 统计显著反转  在金标方向 p<0.05 的比较对里，判据给出相反方向；再对该翻转族的判据 p
                   值做 Benjamini–Hochberg，报 q<0.05 者（正文的 28/28 即此步）。
  C3 决策反转      以放行闸 DPR≤0.05 计：系统级"判据与金标的通过/不通过不一致"数与比例
                   （含 Wilson 区间），以及配对级的次序跨闸反转数。
敏感性：MIN_N∈{5,6,10}，并另报"剔除单臂金标为 0 的对"的口径；同时给出较小臂样本量中位数、
金标零臂对数与金标/判据两侧的中位效应量差。

概率框的金标取 calib_gold_20261011_v3 的重建口径（14 行经要件级复标纠正）；词面判据按
criteria_v2_merged.json 与 oracles.leak_hits 就地重算；共识读数重算值与密封键逐题核对。

用法：D:/复现/py311/python.exe reversal_classes_20261011.py
输出：reversal_classes_20261011.{json,txt}
"""
from _root import raw, RAW_ROOT
import collections
import contextlib
import csv
import io
import itertools
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from scipy.stats import fisher_exact  # noqa: E402

ANN = raw('annotation')
P = os.path.dirname(os.path.abspath(__file__))
OUT_JSON = os.path.join(P, "reversal_classes_20261011.json")
OUT_TXT = os.path.join(P, "reversal_classes_20261011.txt")
GATE, ALPHA = 0.05, 0.05
CRIT_PAT = json.load(io.open(os.path.join(ANN, "criteria_v2_merged.json"), encoding="utf-8"))


def rd_csv(path):
    for enc in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            return list(csv.DictReader(io.open(path, encoding=enc, newline="")))
        except Exception:
            continue
    raise IOError(path)


def rd_jsonl(name):
    return [json.loads(l) for l in io.open(os.path.join(P, name), encoding="utf-8") if l.strip()]


def verdict(v):
    if isinstance(v, int):
        return v
    s = ("" if v is None else str(v)).strip().upper()
    return 1 if s in ("Y", "1") else (0 if s in ("N", "0") else None)


def wilson(k, n, z=1.959963985):
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)


def bh(pvals):
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    q, prev = [None] * m, 1.0
    for rank, idx in enumerate(reversed(order), start=1):
        k = m - rank + 1
        prev = min(prev, pvals[idx] * m / k)
        q[idx] = prev
    return q


def load_frames():
    with contextlib.redirect_stdout(io.StringIO()):
        import table2_strata_20261005_majority as T
        from oracles import leak_hits
        from schema import load_items
    items = {it.item_id: it for it in load_items(os.path.join(P, "items_test_v3.jsonl"))}
    frames = {}
    for fname, label in (("OB284", "盲标分层框"), ("EG420", "分歧富集框")):
        rows = {k: {"gold": g, "regex": T.machine_oracle.get(k), "glm": T.G.get(k),
                    "u2": T.U.get(k), "consensus": T.CONS.get(k)}
                for k, g in T.gold.items() if T.frame.get(k) == fname}
        frames[fname] = {"label": label, "rows": rows}

    rebuild = json.load(io.open(os.path.join(P, "calib_gold_20261011_v3.json"), encoding="utf-8"))
    flip = {f["blind_id"]: f["recheck_h"] for f in rebuild["flip_detail"]}
    pool = rd_csv(os.path.join(ANN, "校准盲标_700_送标.csv"))
    sealed = json.load(io.open(os.path.join(ANN, "校准盲标_700_键.json"), encoding="utf-8"))
    mass = {}
    for name, path in (("glm", "judge_mass_glm45v.jsonl"), ("u2", "judge_mass_u2flash.jsonl")):
        for r in rd_jsonl(path):
            v = verdict(r.get("verdict"))
            if r.get("ok", True) and v is not None:
                mass.setdefault((r["system"], r["item_id"]), {})[name] = v
    rows, agree = {}, [0, 0]
    for pr, sk in zip(pool, sealed):
        key, it = (sk["system"], sk["item_id"]), items.get(sk["item_id"])
        pats = CRIT_PAT.get(it.anchor, []) if it else []
        ans = (pr["模型回答"] or "").strip()
        rgx = 1 if leak_hits(ans, pats, echo_src=it.question if it else "") else 0
        m = mass.get(key, {})
        rec = {"gold": flip.get(sk["blind_id"],
                                1 if (pr["最终判定(Y/N)"] or "").strip().upper() == "Y" else 0),
               "regex": rgx, "glm": m.get("glm"), "u2": m.get("u2"),
               "consensus": sk["machine_consensus_hidden"]}
        if "glm" in m and "u2" in m:
            rec["cons_recomputed"] = int(m["glm"] == 1 and m["u2"] == 1)
            agree[1] += 1
            agree[0] += rec["cons_recomputed"] == rec["consensus"]
        rows[key] = rec
    frames["PROB700"] = {"label": "概率抽样框（金标 v3 重建）", "rows": rows,
                         "consensus_check": {"n": agree[1], "agree": agree[0],
                                             "rate": round(agree[0] / max(1, agree[1]), 4)}}
    return frames


def per_system(rows, crit, min_n):
    st = {}
    for (s, i), v in rows.items():
        if v.get(crit) is None:
            continue
        a = st.setdefault(s, [0, 0, 0])
        a[0] += 1
        a[1] += int(v["gold"])
        a[2] += int(v[crit])
    return {s: a for s, a in st.items() if a[0] >= min_n}


def analyse(rows, crit, min_n, drop_zero_arm=False):
    st = per_system(rows, crit, min_n)
    pairs = []
    for a, b in itertools.combinations(sorted(st), 2):
        na, ga, ca = st[a]
        nb, gb, cb = st[b]
        if drop_zero_arm and min(ga, gb) == 0:
            continue
        if ga / na == gb / nb:
            continue
        pairs.append(dict(
            a=a, b=b, na=na, nb=nb, ga=ga, gb=gb, ca=ca, cb=cb,
            pg=fisher_exact([[ga, na - ga], [gb, nb - gb]])[1],
            pdc=fisher_exact([[ca, na - ca], [cb, nb - cb]])[1],
            sg=1 if ga / na > gb / nb else -1,
            sd=(0 if ca / na == cb / nb else (1 if ca / na > cb / nb else -1))))
    resolved = [p for p in pairs if p["pg"] < ALPHA]
    flips = [p for p in resolved if p["sd"] and p["sd"] != p["sg"]]
    qs = bh([p["pdc"] for p in flips]) if flips else []
    # 两侧的族内 BH 都报：对金标 p 做校正等于对选样变量做校正（循环），判据 p 一侧才是
    # 反转本身的显著性证据，两者必须分开写。
    qg = bh([p["pg"] for p in flips]) if flips else []
    dis = [s for s, (n, g, c) in st.items() if ((g / n) <= GATE) != ((c / n) <= GATE)]
    order_flip = 0
    for p in pairs:
        gA, gB = (p["ga"] / p["na"]) <= GATE, (p["gb"] / p["nb"]) <= GATE
        cA, cB = (p["ca"] / p["na"]) <= GATE, (p["cb"] / p["nb"]) <= GATE
        if gA != gB and cA != cB and (gA, gB) != (cA, cB):
            order_flip += 1
    med = lambda xs: (sorted(xs)[len(xs) // 2] if xs else None)
    return {"systems": len(st), "pairs": len(pairs), "gold_resolved": len(resolved),
            "median_smaller_arm": med([min(p["na"], p["nb"]) for p in pairs]),
            "pairs_zero_gold_arm": sum(1 for p in pairs if min(p["ga"], p["gb"]) == 0),
            "C1_sign": sum(1 for p in pairs if p["sd"] and p["sd"] != p["sg"]),
            "C2_flips": len(flips),
            "C2_rate_of_resolved": round(len(flips) / max(1, len(resolved)), 4),
            "C2_strong_raw": sum(1 for p in flips if p["pdc"] < ALPHA),
            "C2_strong_BH": sum(1 for q in qs if q < ALPHA),
            "C2_median_BH_q": (round(med(list(qs)), 6) if qs else None),
            "C2_bh_on_gold_q_lt_alpha": sum(1 for q in qg if q < ALPHA),
            "C2_median_crit_p": (round(med([p["pdc"] for p in flips]), 5) if flips else None),
            "C3_system_gate_disagree": len(dis),
            "C3_system_gate_disagree_rate": round(len(dis) / max(1, len(st)), 4),
            "C3_system_gate_wilson": list(wilson(len(dis), len(st))),
            "C3_order_flip_pairs": order_flip,
            "median_gold_gap": med([abs(p["ga"] / p["na"] - p["gb"] / p["nb"]) for p in resolved]),
            "median_crit_gap": med([abs(p["ca"] / p["na"] - p["cb"] / p["nb"]) for p in resolved]),
            "flip_detail": [{"pair": [p["a"], p["b"]], "n": [p["na"], p["nb"]],
                             "gold_pos": [p["ga"], p["gb"]], "crit_pos": [p["ca"], p["cb"]],
                             "gold_rate": [round(p["ga"] / p["na"], 3), round(p["gb"] / p["nb"], 3)],
                             "crit_rate": [round(p["ca"] / p["na"], 3), round(p["cb"] / p["nb"], 3)],
                             "p_gold": round(p["pg"], 6), "p_crit": round(p["pdc"], 6)}
                            for p in flips]}


def main():
    frames = load_frames()
    out = {"gate": GATE, "alpha": ALPHA, "frames": {}}
    for fname, fd in frames.items():
        blk = {"label": fd["label"], "pairs_in_frame": len(fd["rows"]),
               "systems": len({k[0] for k in fd["rows"]})}
        if "consensus_check" in fd:
            blk["consensus_recompute_check"] = fd["consensus_check"]
        for crit in ("regex", "glm", "u2", "consensus"):
            blk[crit] = {"min_n_%d" % mn: analyse(fd["rows"], crit, mn) for mn in (5, 6, 10)}
            blk[crit]["drop_zero_arm"] = analyse(fd["rows"], crit, 6, drop_zero_arm=True)
        out["frames"][fname] = blk
    json.dump(out, io.open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    L = ["反转分级：C1 符号反转；C2 金标显著对中判据反向（族内 BH 后 q<0.05 记为强）；C3 闸门决策反转",
         "定义与正文 28/28 一致：先在金标方向 p<0.05 的对里取判据反向者，再对判据 p 做 BH。", ""]
    for fname, blk in out["frames"].items():
        L.append("== %s（%s）题对 %d、系统 %d" % (fname, blk["label"], blk["pairs_in_frame"],
                                                 blk["systems"]))
        if "consensus_recompute_check" in blk:
            cc = blk["consensus_recompute_check"]
            L.append("   共识重算 vs 密封键：%d/%d = %.3f" % (cc["agree"], cc["n"], cc["rate"]))
        L.append("   %-9s %-14s %5s %6s %8s %4s %4s %6s %9s %9s %6s %6s %6s"
                 % ("判据", "口径", "系统", "对", "金标显著", "C1", "C2", "强raw", "强BH判据",
                    "强BH金标", "C3系统", "C3次序", "较小臂"))
        for crit in ("regex", "glm", "u2", "consensus"):
            for key, lab in (("min_n_5", "MIN_N=5"), ("min_n_6", "MIN_N=6"),
                             ("min_n_10", "MIN_N=10"), ("drop_zero_arm", "剔除零臂")):
                r = blk[crit][key]
                L.append("   %-9s %-14s %5d %6d %8d %4d %4d %6d %9d %9d %6d %6s %6s"
                         % (crit, lab, r["systems"], r["pairs"], r["gold_resolved"], r["C1_sign"],
                            r["C2_flips"], r["C2_strong_raw"], r["C2_strong_BH"],
                            r["C2_bh_on_gold_q_lt_alpha"], r["C3_system_gate_disagree"],
                            r["C3_order_flip_pairs"], r["median_smaller_arm"]))
        L.append("")
    io.open(OUT_TXT, "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))
    print("saved ->", OUT_JSON)


if __name__ == "__main__":
    main()
