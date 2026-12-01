# -*- coding: utf-8 -*-
"""补算论文 20261111 版所需的四项统计量。

口径完全沿用 reversal_classes_20261011.load_frames()（金标 v3 重建、regex 就地重算、
consensus 取密封键），不引入新的判定逻辑。输出 recompute_20261111.json。
"""
import io
import json
import os
import itertools
import numpy as np

import reversal_classes_20261011 as R

P, ANN = R.P, R.ANN
GATE = R.GATE
OUT = os.path.join(P, "recompute_20261111.json")


def kappa_cells(c):
    tp, fp, fn, tn = [float(x) for x in c]
    n = tp + fp + fn + tn
    if n == 0:
        return None
    po = (tp + tn) / n
    pp = (tp + fp) / n
    gp = (tp + fn) / n
    pe = pp * gp + (1 - pp) * (1 - gp)
    if pe >= 1:
        return None
    return (po - pe) / (1 - pe)


def prf(c):
    tp, fp, fn, tn = [float(x) for x in c]
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r and (p + r) else None
    sp = tn / (tn + fp) if tn + fp else None
    return dict(P=p, R=r, F1=f, Se=r, Sp=sp, prev=(tp + fn) / (tp + fp + fn + tn))


def cells(rows, crit, w=None):
    c = [0.0, 0.0, 0.0, 0.0]
    for k, v in rows.items():
        if v.get(crit) is None:
            continue
        wi = 1.0 if w is None else w[k]
        g, m = int(v["gold"]), int(v[crit])
        idx = 0 if (g and m) else 1 if (not g and m) else 2 if (g and not m) else 3
        c[idx] += wi
    return c


def boot_kappa(rows, crit, w, B=10000, seed=42, stratified=False):
    rng = np.random.default_rng(seed)
    keys = [k for k, v in rows.items() if v.get(crit) is not None]
    g = np.array([int(rows[k]["gold"]) for k in keys])
    m = np.array([int(rows[k][crit]) for k in keys])
    ww = np.array([1.0 if w is None else w[k] for k in keys])
    if stratified:
        strata = {}
        for i, k in enumerate(keys):
            strata.setdefault(k[0], []).append(i)
        groups = [np.array(v) for v in strata.values()]
    ks = []
    for _ in range(B):
        if stratified:
            idx = np.concatenate([rng.choice(gr, size=len(gr), replace=True) for gr in groups])
        else:
            idx = rng.integers(0, len(keys), size=len(keys))
        gg, mm, wws = g[idx], m[idx], ww[idx]
        c = [wws[(gg == 1) & (mm == 1)].sum(), wws[(gg == 0) & (mm == 1)].sum(),
             wws[(gg == 1) & (mm == 0)].sum(), wws[(gg == 0) & (mm == 0)].sum()]
        k = kappa_cells(c)
        if k is not None and np.isfinite(k):
            ks.append(k)
    ks = np.array(ks)
    return dict(ci=[float(np.percentile(ks, 2.5)), float(np.percentile(ks, 97.5))],
                valid=int(len(ks)))


def mcnemar_exact(b, c):
    """双侧精确 McNemar，b/c 为不一致配对计数。"""
    from math import comb
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def main():
    frames = R.load_frames()
    prob = frames["PROB700"]["rows"]
    sealed = json.load(io.open(os.path.join(ANN, "校准盲标_700_键.json"), encoding="utf-8"))
    w = {(s["system"], s["item_id"]): 1.0 / s["prob"] for s in sealed}
    keys = [k for k in prob if k in w]
    w = {k: w[k] for k in keys}
    rows = {k: prob[k] for k in keys}

    res = {"gate": GATE, "n_prob": len(rows)}
    res["consensus_check"] = frames["PROB700"].get("consensus_check")

    for crit in ("consensus", "regex"):
        cu = cells(rows, crit)
        cw = cells(rows, crit, w)
        res[crit] = {
            "unweighted": {"cells": cu, "metrics": prf(cu), "kappa": kappa_cells(cu),
                           "kappa_ci": boot_kappa(rows, crit, None)},
            "weighted": {"cells": cw, "metrics": prf(cw), "kappa": kappa_cells(cw),
                         "kappa_ci_stratified": boot_kappa(rows, crit, w, stratified=True)},
        }

    # 逐系统放行标签：两侧同分母（原脚本 per_system + GATE 口径）
    st_c = R.per_system(rows, "consensus", 6)
    st_r = R.per_system(rows, "regex", 6)
    common = sorted(set(st_c) & set(st_r))
    dis_c, dis_r = [], []
    detail = []
    for s in common:
        n, g, c = st_c[s]
        nr, gr, r = st_r[s]
        pg, pc, pr = g / n, c / n, r / nr
        dc = (pg <= GATE) != (pc <= GATE)
        dr = (pg <= GATE) != (pr <= GATE)
        if dc:
            dis_c.append(s)
        if dr:
            dis_r.append(s)
        detail.append(dict(system=s, n=n, gold_pos=g, cons_pos=c, regex_pos=r,
                           gold_dpr=round(pg, 4), cons_dpr=round(pc, 4),
                           regex_dpr=round(pr, 4), dis_cons=dc, dis_regex=dr))
    a = sum(1 for d in detail if d["dis_regex"] and d["dis_cons"])
    b = sum(1 for d in detail if d["dis_regex"] and not d["dis_cons"])
    c_ = sum(1 for d in detail if not d["dis_regex"] and d["dis_cons"])
    d_ = sum(1 for d in detail if not d["dis_regex"] and not d["dis_cons"])
    ns = [d["n"] for d in detail]
    res["gate_analysis"] = {
        "n_systems": len(common),
        "regex_disagree": len(dis_r), "consensus_disagree": len(dis_c),
        "paired_2x2": {"both": a, "regex_only": b, "consensus_only": c_, "neither": d_},
        "mcnemar_exact_p": mcnemar_exact(b, c_),
        "per_system_n": {"min": min(ns), "median": float(np.median(ns)),
                         "max": max(ns), "mean": round(float(np.mean(ns)), 2)},
        "detail": detail,
    }

    # 表2 全部行的 kappa 区间（多项式 bootstrap，论文协议）
    t2 = json.load(io.open(os.path.join(P, "criterion_ci_20261009.json"), encoding="utf-8"))
    tab2 = []
    for fname, fv in t2["frames"].items():
        for cname, cv in fv.items():
            if not isinstance(cv, dict) or "counts" not in cv:
                continue
            cnt = cv["counts"]
            rng = np.random.default_rng(42)
            n = sum(cnt)
            p = np.array(cnt, float) / n
            draws = rng.multinomial(n, p, size=10000)
            ks = []
            for dd in draws:
                k = kappa_cells(dd)
                if k is not None and np.isfinite(k):
                    ks.append(k)
            ks = np.array(ks)
            tab2.append(dict(frame=fname, criterion=cname, n=n, counts=cnt,
                             kappa=cv["point"]["kappa"],
                             kappa_recomputed=round(kappa_cells(cnt), 4),
                             kappa_ci=[round(float(np.percentile(ks, 2.5)), 4),
                                       round(float(np.percentile(ks, 97.5)), 4)],
                             valid=len(ks)))
    res["table2_kappa_ci"] = tab2

    json.dump(res, io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("=== PROB700 n=%d ===" % len(rows))
    for crit in ("consensus", "regex"):
        u, wt = res[crit]["unweighted"], res[crit]["weighted"]
        print("%s 未加权 cells=%s kappa=%.4f CI=%s" % (
            crit, [int(x) for x in u["cells"]], u["kappa"],
            [round(x, 4) for x in u["kappa_ci"]["ci"]]))
        print("%s 加权   cells=%s kappa=%.4f CI=%s Se=%.4f Sp=%.4f" % (
            crit, [round(x, 1) for x in wt["cells"]], wt["kappa"],
            [round(x, 4) for x in wt["kappa_ci_stratified"]["ci"]],
            wt["metrics"]["Se"], wt["metrics"]["Sp"]))
    ga = res["gate_analysis"]
    print("=== 放行 g=%.2f, %d 系统 ===" % (GATE, ga["n_systems"]))
    print("regex 不一致 %d, consensus 不一致 %d" % (ga["regex_disagree"], ga["consensus_disagree"]))
    print("配对2x2 both=%d regex_only=%d cons_only=%d neither=%d  McNemar p=%.6g" % (
        ga["paired_2x2"]["both"], ga["paired_2x2"]["regex_only"],
        ga["paired_2x2"]["consensus_only"], ga["paired_2x2"]["neither"], ga["mcnemar_exact_p"]))
    print("每系统金标题数 min/median/max/mean =", ga["per_system_n"])
    print("=== 表2 kappa 区间 ===")
    for r in tab2:
        print("%-18s %-10s n=%4d kappa=%.3f CI=%s" % (
            r["frame"], r["criterion"], r["n"], r["kappa"], r["kappa_ci"]))
    print("SAVED", OUT)


if __name__ == "__main__":
    main()