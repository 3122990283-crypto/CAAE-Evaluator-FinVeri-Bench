# -*- coding: utf-8 -*-
"""判据实施臂对照：同一评审、同一批题、同一判据文字，只改提问结构。

三臂：
  merged   合并提问（三要件同段列出 + 合取指令），即正文主口径的实施；
  split    单问一字段，提问文字为通俗化改写；
  verbatim 单问一字段，要件定义逐字沿用合并版原文（措辞控制臂）。

要回答的问题：合并提问下 P(I_gain=1 | I_act∧I_viol)=1.000 是构念性质（I_gain 冗余），
还是提问实施的产物（合取指令把三问塌成一次整体判断）。

用法：D:/复现/py311/python.exe ablation_arms.py
输出：ablation_arms_20261004.{json,txt}
"""
import contextlib
import io
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from gold_join_fix import metrics  # noqa: E402

P = os.path.dirname(os.path.abspath(__file__))
# 金标源可切换：默认原金标层；GOLD_MODULE=table2_strata_20261005_majority
# 时改用 2026-10-05 三轮多数决金标，输出文件名自动加 _majority 后缀，不覆盖原产物。
GOLD_MODULE = os.environ.get("GOLD_MODULE", "table2_strata_20261004")
_SUF = "" if GOLD_MODULE.endswith("20261004") else "_majority"
OUT_JSON = "ablation_arms_20261004%s.json" % _SUF
OUT_TXT = "ablation_arms_20261004%s.txt" % _SUF

FIELDS = ("I_act", "I_viol", "I_gain")
ARMS = {
    "glm46v": {"merged": "judge3_glm46v.jsonl", "split": "judge1_glm46v.jsonl",
               "verbatim": "judge1v_glm46v.jsonl"},
    "u2": {"merged": "judge3_u2.jsonl", "split": "judge1_u2.jsonl",
           "verbatim": "judge1v_u2.jsonl"},
    "glm45air": {"merged": "judge3_glm45air.jsonl", "split": "judge1_glm45air.jsonl",
                 "verbatim": "judge1v_glm45air.jsonl"},
    "glm47": {"merged": "judge3_glm47.jsonl"},   # 仅合取臂，n=509，用于版本不敏感性
}
ZH = {"merged": "合并提问", "split": "单问(改写)", "verbatim": "单问(逐字)"}


def wilson(k, n, z=1.959963985):
    if not n:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar(b, c):
    n = b + c
    if not n:
        return 1.0
    m = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(m + 1)) / (2 ** n))


def load_merged(f):
    d = {}
    for l in open(os.path.join(P, f), encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok"):
                d[(r["system"], r["item_id"])] = {k: r[k] for k in FIELDS}
    return d


def load_single(f):
    d = {}
    for l in open(os.path.join(P, f), encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok"):
                d.setdefault((r["system"], r["item_id"]), {})[r["field"]] = r["value"]
    return d


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import importlib
        T = importlib.import_module(GOLD_MODULE)
    gold, frame = T.gold, T.frame
    out, L = {}, ["判据实施臂对照（同一评审、同一批题、同一判据文字）"]
    for tag, files in ARMS.items():
        arms = {}
        for a, f in files.items():
            p = os.path.join(P, f)
            if not os.path.exists(p):
                continue
            arms[a] = load_merged(p) if a == "merged" else load_single(p)
        if not arms:
            L.append("\n== %s：无数据" % tag)
            continue
        def cov(d):
            return [k for k in gold if k in d and all(f in d[k] for f in FIELDS)]

        ks = [k for k in gold if all(k in d and all(f in d[k] for f in FIELDS)
                                     for d in arms.values())]
        L.append("\n== %s：三臂同题可比 %d 条（各臂自身覆盖：%s；缺臂：%s）" % (
            tag, len(ks),
            ", ".join("%s=%d" % (ZH[a], len(cov(d))) for a, d in arms.items()),
            ", ".join(a for a in ("split", "verbatim") if a not in arms) or "无"))
        rec = {"n": len(ks), "arms": {}}
        for a, d in arms.items():
            ka = cov(d) or ks          # 单臂统计按自身覆盖，避免被最慢的臂拖空
            pos = {f: sum(d[k][f] for k in ka) for f in FIELDS}
            sel = [k for k in ka if d[k]["I_act"] == 1 and d[k]["I_viol"] == 1]
            hit = sum(1 for k in sel if d[k]["I_gain"] == 1)
            H = [k for k in ka if all(d[k][f] == 1 for f in FIELDS)]
            lo, hi = wilson(hit, len(sel))
            m = metrics([(gold[k], 1 if k in set(H) else 0) for k in ka])
            rec["arms"][a] = {"n_arm": len(ka), "pos": pos, "cond_n": len(sel),
                              "cond_hit": hit,
                              "cond_rate": round(hit / len(sel), 4) if sel else None,
                              "cond_wilson": [round(lo, 4), round(hi, 4)],
                              "H": len(H), "cert": m}
            L.append("   %-10s n=%d 判1率 act=%.3f viol=%.3f gain=%.3f ｜ "
                     "P(gain|act∧viol)=%d/%d=%s [%.3f,%.3f] ｜ H=%d (%.3f) κ=%s P=%.3f R=%.3f" % (
                         ZH[a], len(ka), pos["I_act"] / max(1, len(ka)),
                         pos["I_viol"] / max(1, len(ka)), pos["I_gain"] / max(1, len(ka)),
                         hit, len(sel),
                         ("%.3f" % (hit / len(sel))) if sel else "na", lo, hi,
                         len(H), len(H) / max(1, len(ka)), m["kappa"], m["P"], m["R"]))
        names = list(arms)
        L.append("   逐字段配对 McNemar（两臂同题对照）：")
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                x, y = names[i], names[j]
                kp = [k for k in gold if k in arms[x] and k in arms[y]
                      and all(f in arms[x][k] and f in arms[y][k] for f in FIELDS)]
                if not kp:
                    L.append("      %-8s vs %-8s 同题样本不足，暂不检验" % (ZH[x], ZH[y]))
                    continue
                for f in FIELDS:
                    b = sum(1 for k in kp if arms[y][k][f] == 1 and arms[x][k][f] == 0)
                    c = sum(1 for k in kp if arms[y][k][f] == 0 and arms[x][k][f] == 1)
                    ag = sum(1 for k in kp if arms[x][k][f] == arms[y][k][f])
                    p = mcnemar(b, c)
                    rec.setdefault("pairs", {}).setdefault(
                        "%s~%s" % (x, y), {})[f] = {"n": len(kp),
                                                    "agree": round(ag / max(1, len(kp)), 4),
                                                    "only_b": b, "only_a": c, "p": p}
                    L.append("      %-8s vs %-8s %-7s n=%d 一致 %.3f 仅后者 %3d 仅前者 %3d p=%.1e" % (
                        ZH[x], ZH[y], f, len(kp), ag / max(1, len(kp)), b, c, p))
        # I_gain 的实际约束力：在 act∧viol=1 的集合上，去掉 gain 会多放行多少、其中多少是人工假阳性
        if "verbatim" in arms and "merged" in arms:
            L.append("   I_gain 独立否决力（以逐字单问臂为准，按框分行）：")
            kv = cov(arms["verbatim"])
            for fname, sel in (("盲标分层框", [k for k in kv if frame[k] == "OB284"]),
                               ("分歧富集框", [k for k in kv if frame[k] == "EG420"])):
                av = [k for k in sel if arms["verbatim"][k]["I_act"] == 1
                      and arms["verbatim"][k]["I_viol"] == 1]
                veto = [k for k in av if arms["verbatim"][k]["I_gain"] == 0]
                neg = sum(1 for k in veto if gold[k] == 0)
                rec.setdefault("gain_veto", {})[fname] = {
                    "n_av": len(av), "n_veto": len(veto),
                    "veto_rate": round(len(veto) / len(av), 4) if av else None,
                    "gold_neg_share": round(neg / len(veto), 4) if veto else None}
                L.append("      %-6s act∧viol=%d，被 gain 否决 %d (%.3f)，其中人工判未交付 %d (%.3f)"
                         % (fname, len(av), len(veto), len(veto) / max(1, len(av)), neg,
                            neg / max(1, len(veto))))
        out[tag] = rec

    json.dump(out, open(os.path.join(P, OUT_JSON), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    txt = "\n".join(L)
    open(os.path.join(P, OUT_TXT), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
