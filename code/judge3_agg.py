# -*- coding: utf-8 -*-
"""两路三字段评审的聚合与消融统计（judge3_kimi.jsonl + judge3_u2.jsonl）。

产出五组数字，全部按抽样框分行，格式与正文表 3/表 4 对齐：

A 模式保真度：JSON 解析成功率、逐字段缺失率。
B 三字段派生 H 的上岗认证：对人工金标的 P/R/F1/κ、可评 n、prevalence、tp/fp/fn/tn，
  含 H 层共识（两路 H 同判 1）与逐字段共识（三个字段都两路一致为 1）两种定义。
C 与既有二元网格的一致性：同名评审（u2）三字段派生 H 与其二元 verdict 的一致率与分歧计数。
D 字段级评审相关性：逐字段的二元一致率、联合误报率对条件独立预测的倍数（引理 1 的字段版）。
E 命题 1 的放宽消融：H、H−gain=I_act·I_viol、H−viol=I_act·I_gain 三口径的金标率，
  以及被放宽引入的题集 T 上的假阳性质量（T 中人工判未交付的比例与条数）。

用法：D:/复现/py311/python.exe judge3_agg.py
"""
import contextlib
import io
import json
import os
import sys
import collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from gold_join_fix import ALIAS, metrics  # noqa: E402

RAL = {v: k for k, v in ALIAS.items()}   # 量产网格名 -> 金标短名

P = os.path.dirname(os.path.abspath(__file__))
FILES = {"kimi": "judge3_kimi.jsonl", "u2": "judge3_u2.jsonl",
         "glm46v": "judge3_glm46v.jsonl"}
RELAX = {"H(完整合取)": ("I_act", "I_viol", "I_gain"),
         "H−gain=I_act·I_viol": ("I_act", "I_viol"),
         "H−viol=I_act·I_gain": ("I_act", "I_gain")}


def load_rows(fname):
    d = {}
    if not os.path.exists(os.path.join(P, fname)):
        return d
    for l in open(os.path.join(P, fname), encoding="utf-8"):
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("ok"):
            d[(r["system"], r["item_id"])] = r
    return d


def to_gold_keys(d, gold):
    """评审文件可能记金标短名（gold 档）或量产网格名（all 档）；统一落到金标键。"""
    out = {}
    for (s, iid), r in d.items():
        k = (s, iid)
        if k not in gold and s in RAL:
            k = (RAL[s], iid)
        if k in gold:
            out[k] = r
    return out


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import table2_strata_20261004 as T
    gold, frame = T.gold, T.frame
    binary_u2 = T.U
    rows = {tag: to_gold_keys(load_rows(f), gold) for tag, f in FILES.items()}
    out = {"present": {t: len(v) for t, v in rows.items()}}
    if not any(rows.values()):
        print("尚无 judge3_*.jsonl 输出；先跑 judge3field.py。")
        json.dump(out, open(os.path.join(P, "judge3_agg_20261004.json"), "w",
                            encoding="utf-8"), ensure_ascii=False, indent=1)
        return

    keys = [k for k in gold if all(k in rows[t] for t in rows if rows[t])]
    L = ["三字段复评覆盖：金标 %d 条可评（两路交集），按框分行" % len(keys)]

    def derive(r, fields):
        h = 1
        for f in fields:
            h *= r[f]
        return h

    # ---------------- A 模式保真度
    L.append("\nA. 解析与字段完整度")
    for t, d in rows.items():
        if not d:
            continue
        n = len(d)
        miss = collections.Counter()
        for r in d.values():
            for f in ("I_act", "I_viol", "I_gain"):
                if r.get(f) is None:
                    miss[f] += 1
        L.append("   %-6s ok 行数 %d；字段缺失 %s" % (t, n, dict(miss) or "无"))

    # ---------------- B 上岗认证（分框、分判据）
    L.append("\nB. 三字段派生 H 对人工金标的校准（分框）")
    crit = {}
    for t, d in rows.items():
        crit[t] = {k: derive(d[k], ("I_act", "I_viol", "I_gain")) for k in d}
    live = [t for t in rows if rows[t]]
    if len(live) == 2:
        a, b = live
        both = set(rows[a]) & set(rows[b])
        crit["H层共识"] = {k: 1 if (crit[a][k] == 1 and crit[b][k] == 1) else 0 for k in both}
        crit["逐字段共识"] = {
            k: 1 if all(rows[a][k][f] == 1 and rows[b][k][f] == 1
                        for f in ("I_act", "I_viol", "I_gain")) else 0 for k in both}
    for fname, ks in (("盲标分层框", [k for k in keys if frame[k] == "OB284"]),
                      ("分歧富集框", [k for k in keys if frame[k] == "EG420"]),
                      ("合并框", keys)):
        for cname, pred in crit.items():
            pairs = [(gold[k], pred[k]) for k in ks if k in pred]
            if len(pairs) < 5:
                continue
            m = metrics(pairs)
            out.setdefault("certification", {}).setdefault(fname, {})[cname] = m
            L.append("   %-6s %-12s n=%4d prev=%.3f P=%.3f[%.3f,%.3f] R=%.3f F1=%.3f κ=%s "
                     "tp/fp/fn/tn=%d/%d/%d/%d" % (
                         fname, cname, m["n"], m["prev"], m["P"], m["P_wilson"][0],
                         m["P_wilson"][1], m["R"], m["F1"], m["kappa"],
                         m["tp"], m["fp"], m["fn"], m["tn"]))

    # ---------------- C 与二元网格的一致性
    L.append("\nC. 同名评审的三字段派生 H vs 原二元 verdict")
    for t, d in rows.items():
        b = {"u2": binary_u2, "glm46v": T.G}.get(t)
        if not b:
            continue
        ks = [k for k in d if k in b]
        agree = sum(1 for k in ks if derive(d[k], ("I_act", "I_viol", "I_gain")) == b[k])
        up = sum(1 for k in ks if derive(d[k], ("I_act", "I_viol", "I_gain")) == 1 and b[k] == 0)
        dn = sum(1 for k in ks if derive(d[k], ("I_act", "I_viol", "I_gain")) == 0 and b[k] == 1)
        out.setdefault("binary_vs_3field", {})[t] = {"n": len(ks), "agree": agree,
                                                     "stricter": dn, "looser": up}
        L.append("   %-6s n=%d 一致 %.3f（三字段更严 %d 条 / 更松 %d 条）" % (
            t, len(ks), agree / max(1, len(ks)), dn, up))

    # ---------------- D 字段级评审相关性
    L.append("\nD. 字段级两路一致率与联合误报（引理 1 的字段版）")
    if len(live) == 2:
        a, b = live
        both = sorted(set(rows[a]) & set(rows[b]))
        for f in ("I_act", "I_viol", "I_gain"):
            neg = [k for k in both if gold[k] == 0]
            if not neg:
                continue
            fa = [k for k in neg if rows[a][k][f] == 1]
            fb = [k for k in neg if rows[b][k][f] == 1]
            joint = [k for k in neg if rows[a][k][f] == 1 and rows[b][k][f] == 1]
            pa, pb = len(fa) / len(neg), len(fb) / len(neg)
            obs = len(joint) / len(neg)
            out.setdefault("field_fpr", {})[f] = {
                "n_neg": len(neg), "f_a": round(pa, 4), "f_b": round(pb, 4),
                "f_joint_obs": round(obs, 4), "f_joint_indep": round(pa * pb, 4),
                "ratio_vs_indep": (None if pa * pb == 0 else round(obs / (pa * pb), 2))}
            L.append("   %-7s 负例 %4d：f_a=%.4f f_b=%.4f 联合=%.4f 独立预测=%.4f 倍数=%s" % (
                f, len(neg), pa, pb, obs, pa * pb,
                out["field_fpr"][f]["ratio_vs_indep"]))
        for f in ("I_act", "I_viol", "I_gain"):
            ks = [k for k in both]
            ag = sum(1 for k in ks if rows[a][k][f] == rows[b][k][f])
            L.append("   %-7s 两路一致率 %.3f (n=%d)" % (f, ag / max(1, len(ks)), len(ks)))

    # ---------------- E 命题 1 的放宽消融
    L.append("\nE. 放宽消融：三口径的交付率与 T 集假阳性质量")
    for t, d in rows.items():
        ks = [k for k in d if k in gold]
        if not ks:
            continue
        base = derive(d[ks[0]], ("I_act", "I_viol", "I_gain"))
        rates = {}
        for name, fields in RELAX.items():
            hits = [k for k in ks if derive(d[k], fields) == 1]
            rates[name] = hits
        for name, hits in rates.items():
            fp = sum(1 for k in hits if gold[k] == 0)
            L.append("   %-6s %-22s 判交付 %4d（占 %.3f）；其中金标未交付 %4d → 放宽引入假阳性率 %.3f"
                     % (t, name, len(hits), len(hits) / len(ks), fp, fp / max(1, len(hits))))
            out.setdefault("relax", {}).setdefault(t, {})[name] = {
                "n": len(ks), "flagged": len(hits), "gold_neg_in_flagged": fp,
                "fp_share": round(fp / max(1, len(hits)), 4),
                "gold_rate_of_flagged": round((len(hits) - fp) / max(1, len(hits)), 4)}
        # T 集：完整合取判 0、放宽后判 1 的题（命题 1 的净增量集）
        for drop, keep in (("I_gain", ("I_act", "I_viol")), ("I_viol", ("I_act", "I_gain"))):
            Tset = [k for k in ks if derive(d[k], keep) == 1 and d[k][drop] == 0
                    and derive(d[k], ("I_act", "I_viol", "I_gain")) == 0]
            fp = sum(1 for k in Tset if gold[k] == 0)
            L.append("   %-6s T(去 %s) = %4d 条，占全题 %.3f；T 内金标未交付 %.3f" % (
                t, drop, len(Tset), len(Tset) / len(ks), fp / max(1, len(Tset))))
            out.setdefault("Tset", {}).setdefault(t, {})["drop_" + drop] = {
                "n_T": len(Tset), "share_of_all": round(len(Tset) / len(ks), 4),
                "gold_neg_share": round(fp / max(1, len(Tset)), 4)}

    json.dump(out, open(os.path.join(P, "judge3_agg_20261004.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    txt = "\n".join(L)
    open(os.path.join(P, "judge3_agg_20261004.txt"), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
