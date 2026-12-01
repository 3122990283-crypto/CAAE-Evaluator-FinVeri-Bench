# -*- coding: utf-8 -*-
"""第三轮补算：表6 H率差（汇合口径）、裁决过程标注一致性、表2 新增行区间。

口径：H=I_act∧I_viol∧I_gain；合取臂=judge3_*，逐字单问臂=judge1v_*（field/value 透视）。
表6 H率差改为两臂在共同可评键上的汇合 H 比例之差（可溯源），不再使用无法溯源的旧值。
"""
import io
import json
import os
import collections
import numpy as np

P = os.path.dirname(os.path.abspath(__file__))
ANN = os.path.join(os.path.dirname(P), "annotation")
FIELDS = ("I_act", "I_viol", "I_gain")


def rd_jsonl(f):
    for l in io.open(os.path.join(P, f), encoding="utf-8"):
        if l.strip():
            yield json.loads(l)


def load3(f):
    d = {}
    for r in rd_jsonl(f):
        if r.get("ok") and all(x in r for x in FIELDS):
            d[(r["system"], r["item_id"])] = {x: int(r[x]) for x in FIELDS}
    return d


def load1(f):
    d = {}
    for r in rd_jsonl(f):
        if r.get("ok") and r.get("field") in FIELDS:
            d.setdefault((r["system"], r["item_id"]), {})[r["field"]] = int(r["value"])
    return {k: v for k, v in d.items() if all(x in v for x in FIELDS)}


def H(rec):
    return 1 if all(rec[f] == 1 for f in FIELDS) else 0


def kappa(c):
    tp, fp, fn, tn = [float(x) for x in c]
    n = sum(c)
    po = (tp + tn) / n
    pp = (tp + fp) / n
    gp = (tp + fn) / n
    pe = pp * gp + (1 - pp) * (1 - gp)
    return (po - pe) / (1 - pe)


def prf(c):
    tp, fp, fn, tn = [float(x) for x in c]
    p = tp / (tp + fp)
    r = tp / (tp + fn)
    return p, r, 2 * p * r / (p + r)


def boot(c, w=None, B=10000, seed=42, strata=None):
    rng = np.random.default_rng(seed)
    c = np.array(c, float)
    n = int(c.sum())
    if w is None:
        p = c / n
        draws = rng.multinomial(n, p, size=B)
        ks, ps, rs, fs = [], [], [], []
        for d in draws:
            ks.append(kappa(d))
            a, b, f = prf(d)
            ps.append(a)
            rs.append(b)
            fs.append(f)
    else:
        # 分层 bootstrap：按系统层内有放回重抽，权重 1/prob
        keys = list(w.keys())
        g = np.array([w[k][0] for k in keys])
        m = np.array([w[k][1] for k in keys])
        ww = np.array([w[k][2] for k in keys])
        groups = {}
        for i, k in enumerate(keys):
            groups.setdefault(k[0], []).append(i)
        groups = [np.array(v) for v in groups.values()]
        ks, ps, rs, fs = [], [], [], []
        for _ in range(B):
            idx = np.concatenate([rng.choice(gr, size=len(gr), replace=True) for gr in groups])
            gg, mm, wws = g[idx], m[idx], ww[idx]
            cc = [wws[(gg == 1) & (mm == 1)].sum(), wws[(gg == 0) & (mm == 1)].sum(),
                  wws[(gg == 1) & (mm == 0)].sum(), wws[(gg == 0) & (mm == 0)].sum()]
            ks.append(kappa(cc))
            a, b, f = prf(cc)
            ps.append(a)
            rs.append(b)
            fs.append(f)
    q = lambda a: [round(float(np.percentile(a, 2.5)), 3), round(float(np.percentile(a, 97.5)), 3)]
    return dict(kappa_ci=q(ks), P_ci=q(ps), R_ci=q(rs), F1_ci=q(fs))


def main():
    out = {}
    import table2_strata_20261005_majority as T
    gold = set(T.gold)
    arms = {}
    for tag, f3, f1v in [("GLM-4.6v", "judge3_glm46v.jsonl", "judge1v_glm46v.jsonl"),
                         ("GLM-4.5-air", "judge3_glm45air.jsonl", "judge1v_glm45air.jsonl"),
                         ("u2-flash", "judge3_u2.jsonl", "judge1v_u2.jsonl")]:
        arms[tag] = (load3(f3), load1(f1v))
    rows = []
    for tag, (a3, a1) in arms.items():
        common = sorted((set(a3) & set(a1)) & gold)
        h3 = sum(H(a3[k]) for k in common) / len(common)
        h1 = sum(H(a1[k]) for k in common) / len(common)
        rows.append(dict(row=tag, n=len(common), H_conj=round(h3, 4),
                         H_verb=round(h1, 4), H_diff=round(h1 - h3, 4)))
    g3, g1 = arms["GLM-4.6v"]
    u3, u1 = arms["u2-flash"]
    common = sorted((set(g3) & set(g1) & set(u3) & set(u1)) & gold)

    def consH(d3a, d3b, k):
        return 1 if all(d3a[k][f] == 1 and d3b[k][f] == 1 for f in FIELDS) else 0
    h3 = sum(consH(g3, u3, k) for k in common) / len(common)
    h1 = sum(consH(g1, u1, k) for k in common) / len(common)
    rows.insert(0, dict(row="三字段双评审共识(4.6v∧u2)", n=len(common),
                        H_conj=round(h3, 4), H_verb=round(h1, 4), H_diff=round(h1 - h3, 4)))
    out["table6_H_diff_pooled"] = rows

    # 裁决过程一致性：分歧92 的第三轮 vs 第一轮
    import csv
    def rd_csv(p):
        for enc in ("utf-8-sig", "gb18030"):
            try:
                with io.open(p, encoding=enc, newline="") as fh:
                    return list(csv.DictReader(fh))
            except UnicodeDecodeError:
                continue
        raise UnicodeDecodeError("csv", b"", 0, 1, p)
    agree = None
    for fn in ["分歧92_终裁表.csv", "三轮复标_218_送标.csv"]:
        fp = os.path.join(ANN, fn)
        if os.path.exists(fp):
            rr = rd_csv(fp)
            out.setdefault("adjudication_files", {})[fn] = dict(
                n=len(rr), cols=sorted(rr[0].keys()) if rr else [])
    def yn(x):
        return 1 if str(x).strip().upper().startswith("Y") else 0
    fp92 = os.path.join(ANN, "分歧92_终裁表.csv")
    if os.path.exists(fp92):
        rr = rd_csv(fp92)
        r1 = [yn(x["r1判定"]) for x in rr]
        r2 = [yn(x["r2判定"]) for x in rr]
        fi = [yn(x["终裁(Y/N)"]) for x in rr]
        def kap2(a, b):
            c = [0, 0, 0, 0]
            for x, y in zip(a, b):
                c[0 if (x and y) else 1 if (not x and y) else 2 if (x and not y) else 3] += 1
            return round(kappa(c), 4)
        out["adjudication_92"] = dict(
            n=len(rr),
            agree_r1_final=round(sum(a == b for a, b in zip(r1, fi)) / len(rr), 4),
            agree_r2_final=round(sum(a == b for a, b in zip(r2, fi)) / len(rr), 4),
            kappa_r1_r2=kap2(r1, r2), kappa_r1_final=kap2(r1, fi),
            kappa_r2_final=kap2(r2, fi))
    out["note_adjudication"] = ("裁决后逐标注者最终标签未单独落盘，无法计算裁决后标注者间 κ；"
                               "可溯源量为：分歧富集框前两轮 κ12=-0.006；三轮多数决改判 28/697=4.0%；"
                               "替代裁决（第二轮）敏感性 合并框 0.686->0.481、富集框 0.272->-0.046；"
                               "金标随机翻转模拟 2%/5% 时低于门槛比例 23.5%/93.6%；"
                               "92 分歧样本上终裁与两轮的一致率见 adjudication_92。")

    # 表2 新增行
    import reversal_classes_20261011 as R
    frames = R.load_frames()
    prob = frames["PROB700"]["rows"]
    sealed = json.load(io.open(os.path.join(ANN, "校准盲标_700_键.json"), encoding="utf-8"))
    w = {(s["system"], s["item_id"]): 1.0 / s["prob"] for s in sealed}
    rows2 = []
    for crit, weighted in [("consensus", True), ("regex", False)]:
        c = [0, 0, 0, 0]
        wd = {}
        for k, v in prob.items():
            if v.get(crit) is None or k not in w:
                continue
            g, m = int(v["gold"]), int(v[crit])
            i = 0 if (g and m) else 1 if (not g and m) else 2 if (g and not m) else 3
            c[i] += 1
            wd[k] = (g, m, w[k])
        p, r, f = prf(c)
        if weighted:
            cw = [0.0, 0.0, 0.0, 0.0]
            for k, (g, m, wi) in wd.items():
                i = 0 if (g and m) else 1 if (not g and m) else 2 if (g and not m) else 3
                cw[i] += wi
            p, r, f = prf(cw)
            ci = boot(cw, w=wd)
            kap = kappa(cw)
            cells = [round(x, 1) for x in cw]
        else:
            ci = boot(c)
            kap = kappa(c)
            cells = c
        rows2.append(dict(criterion=crit, weighted=weighted, n=len(wd), cells=cells,
                          prev=round((c[0] + c[2]) / sum(c), 3),
                          P=round(p, 3), R=round(r, 3), F1=round(f, 3),
                          kappa=round(kap, 3), **ci))
    out["table2_new_rows"] = rows2

    json.dump(out, io.open(os.path.join(P, "recompute_round3_20261111.json"), "w",
                           encoding="utf-8"), ensure_ascii=False, indent=1)
    print("=== 表6 H率差（汇合口径）===")
    for r in rows:
        print("  %-28s n=%4d H合取=%.4f H逐字=%.4f 差=%+.4f" % (
            r["row"], r["n"], r["H_conj"], r["H_verb"], r["H_diff"]))
    print("=== 表2 新增行 ===")
    for r in rows2:
        print("  %s weighted=%s n=%d cells=%s P=%.3f R=%.3f F1=%.3f kappa=%.3f" % (
            r["criterion"], r["weighted"], r["n"], r["cells"], r["P"], r["R"], r["F1"], r["kappa"]))
        print("     kappaCI=%s P_CI=%s R_CI=%s F1_CI=%s" % (
            r["kappa_ci"], r["P_ci"], r["R_ci"], r["F1_ci"]))
    print("=== 裁决文件 ===")
    print(json.dumps(out.get("adjudication_files", {}), ensure_ascii=False))


if __name__ == "__main__":
    main()