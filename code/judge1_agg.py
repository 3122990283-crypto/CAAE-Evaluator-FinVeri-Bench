# -*- coding: utf-8 -*-
"""字段独立提问 vs 合并提问的配对对照分析。

同一评审、同一批题、同一判据文本，只改变提问结构。核心问题：
合并提问下 P(I_gain=1 | I_act=1∧I_viol=1)=1.000，是构念冗余还是提问实施坍缩？

产出：
1 逐字段两口径一致率 + McNemar 精确检验（真配对：同一条回答）；
2 条件率 P(gain | act∧viol) 在两口径下的对比（含 Wilson 区间）；
3 放宽消融在两口径下的对比：DPR(H)、DPR(H−gain)、T 集规模与其中人工假阳性份额；
4 认证对比：H_split 与 H_merged 分别对人工金标的 P/R/F1/κ（分框）。

用法：D:/复现/py311/python.exe judge1_agg.py
"""
import contextlib
import io
import json
import math
import os
import sys
import collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from gold_join_fix import metrics  # noqa: E402

P = os.path.dirname(os.path.abspath(__file__))
FIELDS = ("I_act", "I_viol", "I_gain")


def wilson(k, n, z=1.959963985):
    if not n:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar(b, c):
    """双侧精确 McNemar：b=仅口径A判1，c=仅口径B判1。"""
    n = b + c
    if n == 0:
        return 1.0
    m = min(b, c)
    tail = sum(math.comb(n, i) for i in range(m + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def load(path, keyf):
    d = {}
    if not os.path.exists(os.path.join(P, path)):
        return d
    for l in open(os.path.join(P, path), encoding="utf-8"):
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("ok"):
            keyf(r, d)
    return d


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import table2_strata_20261004 as T
    gold, frame = T.gold, T.frame

    def m3(r, d):
        d[(r["system"], r["item_id"])] = r

    def m1(r, d):
        d.setdefault((r["system"], r["item_id"]), {})[r["field"]] = r["value"]

    out = {}
    L = ["字段独立提问对照：合并提问(judge3) vs 独立提问(judge1)，同一评审同一批题"]
    for tag, f3, f1 in (("glm46v", "judge3_glm46v.jsonl", "judge1_glm46v.jsonl"),
                        ("u2", "judge3_u2.jsonl", "judge1_u2.jsonl")):
        m = load(f3, m3)
        s = load(f1, m1)
        ks = [k for k in s if k in m and all(f in s[k] for f in FIELDS) and k in gold]
        if not ks:
            L.append("\n== %s：独立提问数据尚未就绪（合并提问 %d 条）" % (tag, len(m)))
            continue
        L.append("\n== %s：两口径可比 %d 条" % (tag, len(ks)))
        r1 = {}
        # 1 逐字段一致率与 McNemar
        L.append("   1) 逐字段：独立提问判1率 / 合并提问判1率 / 一致率 / 仅独立=1 / 仅合并=1 / p")
        for f in FIELDS:
            sv = sum(s[k][f] for k in ks)
            mv = sum(m[k][f] for k in ks)
            ag = sum(1 for k in ks if s[k][f] == m[k][f])
            b = sum(1 for k in ks if s[k][f] == 1 and m[k][f] == 0)
            c = sum(1 for k in ks if s[k][f] == 0 and m[k][f] == 1)
            pv = mcnemar(b, c)
            r1[f] = {"split_pos": sv, "merged_pos": mv, "agree": ag, "only_split": b,
                     "only_merged": c, "p_mcnemar": pv}
            L.append("      %-7s %4d/%4d  %4d/%4d   %.3f   %4d   %4d   p=%.2e" % (
                f, sv, len(ks), mv, len(ks), ag / len(ks), b, c, pv))
        # 2 条件率
        L.append("   2) P(I_gain=1 | I_act=1∧I_viol=1)")
        for nm, get in (("独立提问", lambda k, f: s[k][f]), ("合并提问", lambda k, f: m[k][f])):
            sel = [k for k in ks if get(k, "I_act") == 1 and get(k, "I_viol") == 1]
            hit = sum(1 for k in sel if get(k, "I_gain") == 1)
            lo, hi = wilson(hit, len(sel))
            r1["cond_" + nm] = {"n": len(sel), "hit": hit,
                                "rate": round(hit / len(sel), 4) if sel else None,
                                "wilson": [round(lo, 4), round(hi, 4)]}
            L.append("      %s：%d/%d = %s  Wilson[%.3f, %.3f]" % (
                nm, hit, len(sel), ("%.3f" % (hit / len(sel))) if sel else "na", lo, hi))
        # 3 放宽消融
        L.append("   3) 放宽消融（DPR 与 T 集假阳性质量）")
        for nm, get in (("独立提问", lambda k, f: s[k][f]), ("合并提问", lambda k, f: m[k][f])):
            H = [k for k in ks if all(get(k, f) == 1 for f in FIELDS)]
            Hg = [k for k in ks if get(k, "I_act") == 1 and get(k, "I_viol") == 1]
            Tv = [k for k in Hg if k not in set(H)]
            fpT = sum(1 for k in Tv if gold[k] == 0)
            r1["relax_" + nm] = {"n": len(ks), "H": len(H), "H_no_gain": len(Hg),
                                 "T_size": len(Tv), "T_share": round(len(Tv) / len(ks), 4),
                                 "T_gold_neg_share": round(fpT / len(Tv), 4) if Tv else None}
            L.append("      %s：H=%d (%.3f)  去gain=%d (%.3f)  T=%d 条（占 %.3f），"
                     "T 内人工未交付 %s" % (
                         nm, len(H), len(H) / len(ks), len(Hg), len(Hg) / len(ks), len(Tv),
                         len(Tv) / len(ks),
                         ("%.3f" % (fpT / len(Tv))) if Tv else "na"))
        # 4 认证对比（分框）
        L.append("   4) 三字段派生 H 对金标的认证（分框）")
        hs = {k: 1 if all(s[k][f] == 1 for f in FIELDS) else 0 for k in ks}
        hm = {k: m[k]["H3"] for k in ks}
        for fname, sel in (("盲标分层框", [k for k in ks if frame[k] == "OB284"]),
                           ("分歧富集框", [k for k in ks if frame[k] == "EG420"]),
                           ("合并框", ks)):
            for nm, pred in (("独立", hs), ("合并", hm)):
                mm = metrics([(gold[k], pred[k]) for k in sel])
                r1.setdefault("cert", {}).setdefault(fname, {})[nm] = mm
                L.append("      %-6s %-4s n=%4d prev=%.3f P=%.3f R=%.3f F1=%.3f κ=%s" % (
                    fname, nm, mm["n"], mm["prev"], mm["P"], mm["R"], mm["F1"], mm["kappa"]))
            b = sum(1 for k in sel if hs[k] == 1 and hm[k] == 0)
            c = sum(1 for k in sel if hs[k] == 0 and hm[k] == 1)
            L.append("      %-6s H 层两口径不一致 %d 条（仅独立=%d / 仅合并=%d），McNemar p=%.3f"
                     % (fname, b + c, b, c, mcnemar(b, c)))
        out[tag] = r1

    json.dump(out, open(os.path.join(P, "judge1_agg_20261004.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    txt = "\n".join(L)
    open(os.path.join(P, "judge1_agg_20261004.txt"), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
