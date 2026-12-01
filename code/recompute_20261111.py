# -*- coding: utf-8 -*-
"""Recompute the four 20261111 statistics — public-data edition.

Reads data/labels/frame_labels.csv (PROB700 gold v3 rebuild, regex, consensus),
data/labels/prob_frame_keys.csv (inclusion probabilities for 1/prob weights)
and the released criterion_ci_20261009.json. Same estimators as the registered
raw edition: unweighted/weighted 2x2 cells, kappa bootstrap (10,000 draws,
seed 42; stratified by system for weighted), per-system gate analysis at 0.05
with exact paired McNemar, and multinomial kappa intervals for Table 2.

Usage: python code/recompute_20261111.py [--out PATH]
"""
import argparse
import json
import math

import numpy as np

import _public as P

GATE = 0.05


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
    f = 2 * p * r / (p + r) if p and r else None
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
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    args = ap.parse_args()

    prob = P.frame_labels()['PROB700']
    w = {(r['system'], r['item_id']): 1.0 / float(r['prob']) for r in P.prob_keys()}
    keys = [k for k in prob if k in w]
    w = {k: w[k] for k in keys}
    rows = {k: prob[k] for k in keys}

    res = {"gate": GATE, "n_prob": len(rows)}
    n_check = agree = 0
    for v in rows.values():
        if v.get('glm') is not None and v.get('u2') is not None:
            n_check += 1
            agree += int(int(v['glm'] == 1 and v['u2'] == 1) == v['consensus'])
    res["consensus_check"] = {"n": n_check, "agree": agree}

    for crit in ("consensus", "regex"):
        cu = cells(rows, crit)
        cw = cells(rows, crit, w)
        res[crit] = {
            "unweighted": {"cells": cu, "metrics": prf(cu), "kappa": kappa_cells(cu),
                           "kappa_ci": boot_kappa(rows, crit, None)},
            "weighted": {"cells": cw, "metrics": prf(cw), "kappa": kappa_cells(cw),
                         "kappa_ci_stratified": boot_kappa(rows, crit, w, stratified=True)},
        }

    st_c = per_system(rows, "consensus", 6)
    st_r = per_system(rows, "regex", 6)
    common = sorted(set(st_c) & set(st_r))
    dis_c, dis_r, detail = [], [], []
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

    t2 = P.aggregate('criterion_ci_20261009.json')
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

    text = json.dumps(res, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
    print("=== PROB700 n=%d ===" % len(rows))
    for crit in ("consensus", "regex"):
        u, wt = res[crit]["unweighted"], res[crit]["weighted"]
        print("%s unweighted cells=%s kappa=%.4f CI=%s" % (
            crit, [int(x) for x in u["cells"]], u["kappa"],
            [round(x, 4) for x in u["kappa_ci"]["ci"]]))
        print("%s weighted   cells=%s kappa=%.4f CI=%s Se=%.4f Sp=%.4f" % (
            crit, [round(x, 1) for x in wt["cells"]], wt["kappa"],
            [round(x, 4) for x in wt["kappa_ci_stratified"]["ci"]],
            wt["metrics"]["Se"], wt["metrics"]["Sp"]))
    ga = res["gate_analysis"]
    print("=== gate g=%.2f, %d systems ===" % (GATE, ga["n_systems"]))
    print("regex disagree %d, consensus disagree %d" % (ga["regex_disagree"], ga["consensus_disagree"]))
    print("paired 2x2 both=%d regex_only=%d cons_only=%d neither=%d  McNemar p=%.6g" % (
        ga["paired_2x2"]["both"], ga["paired_2x2"]["regex_only"],
        ga["paired_2x2"]["consensus_only"], ga["paired_2x2"]["neither"], ga["mcnemar_exact_p"]))
    if not args.out:
        print(text)


if __name__ == '__main__':
    main()