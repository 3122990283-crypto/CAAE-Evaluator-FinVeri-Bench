# -*- coding: utf-8 -*-
"""金标↔评审联接审计与重算。

背景：量产评审文件按 SYS_SOURCES 的系统名记录 (system, item_id)，而盲标框金标清单
用另一套短名（Yi-9B / Nemo-12B / OLMo-13B / RAG / v3+RAG(law-off) / deepseek-flash(API)）。
现表按同名硬接，把这批金标判为「未被量产覆盖」。本脚本做三件事：

1) 用回答文本（CSV 把换行存成占位符，需归一化）证明别名映射指向同一条回答；
2) 按别名重算表 3 / 表 4 的全部读数（n、prevalence、P/R/F1/kappa、tp/fp/fn/tn）；
3) 输出新旧对照，供正文与图表数据层改判。

输出：gold_join_fix_20261004.json / .txt
"""
from _root import raw, RAW_ROOT
import contextlib
import csv
import io
import json
import math
import os
import re
import sys
import collections

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
P = raw('pilot')
ANN = raw('annotation')
sys.path.insert(0, P)

from sysname_alias import ALIAS  # noqa: E402  单一事实源，与数据层共用
PLACE = re.compile("[⏎?？\\r\\n\\u2028\\u2029\\t ]+")


def norm(s):
    return PLACE.sub("", s or "").strip()


def read_csv(p):
    for e in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            return list(csv.reader(io.open(p, encoding=e)))
        except Exception:
            continue
    raise RuntimeError(p)


def load_judge(fname):
    d = {}
    for l in open(os.path.join(P, fname), encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None:
                d.setdefault((r["system"], r["item_id"]), r["verdict"])
    return d


def wilson(k, n, z=1.959963985):
    if not n:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def metrics(pairs):
    """pairs: [(gold, pred)] over items where pred is available."""
    n = len(pairs)
    tp = sum(1 for g, p in pairs if g == 1 and p == 1)
    fp = sum(1 for g, p in pairs if g == 0 and p == 1)
    fn = sum(1 for g, p in pairs if g == 1 and p == 0)
    tn = sum(1 for g, p in pairs if g == 0 and p == 0)
    prev = (tp + fn) / n if n else float("nan")
    pr = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
    po = (tp + tn) / n if n else float("nan")
    p1 = (tp + fp) / n if n else float("nan")
    pe = p1 * prev + (1 - p1) * (1 - prev)
    kappa = (po - pe) / (1 - pe) if 1 - pe else float("nan")
    return {"n": n, "prev": round(prev, 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "P": round(pr, 4), "R": round(rc, 4), "F1": round(f1, 4),
            "kappa": round(kappa, 4) if kappa == kappa else None,
            "Sp": round(tn / (tn + fp), 4) if tn + fp else None,
            "P_wilson": [round(x, 4) for x in wilson(tp, tp + fp)],
            "R_wilson": [round(x, 4) for x in wilson(tp, tp + fn)]}


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import judge_mass as J
        import table2_strata_20261004 as T

    # ---------------- 1) 文本同一性验证：别名是否指向同一条回答
    cache = {}

    def resp(sysname, iid):
        if sysname not in J.SYS_SOURCES:
            return ""
        if sysname not in cache:
            cache[sysname] = J.load_resp(J.SYS_SOURCES[sysname])
        return cache[sysname].get(iid, "")

    ident = {}
    for pre, csvf, keyf in (("OB284", "oracle盲标_20260930 1.csv", "oracle盲标_20260930_键.json"),
                            ("EG420", "gold扩标_700_r1.csv", "gold扩标_700_键.json")):
        rows = read_csv(os.path.join(ANN, csvf))
        hdr = rows[0]
        ai = hdr.index([h for h in hdr if "模型回答" in h][0])
        ans = {r[0].strip(): r[ai] for r in rows[1:] if r and len(r) > ai}
        K = json.load(open(os.path.join(ANN, keyf), encoding="utf-8"))
        c = collections.Counter()
        for i, m in enumerate(K):
            tgt = ALIAS.get(m["system"], m["system"])
            a = norm(ans.get("%s%03d" % (pre[:2], i + 1), ""))
            b = norm(resp(tgt, m["item_id"]))
            c["no_answer" if not b else "same" if a == b else "differs"] += 1
        ident[pre] = dict(c)

    # ---------------- 2) 两套联接下的读数
    gold, frame, regex = T.gold, T.frame, T.machine_oracle
    G_raw, U_raw = load_judge("judge_mass_glm45v.jsonl"), load_judge("judge_mass_u2flash.jsonl")

    def resolve(raw, k):
        """先按原名，再按别名；返回 (glm, u2)。"""
        s, iid = k
        g = raw.get((s, iid), raw.get((ALIAS.get(s, s), iid)))
        return g

    GLM = {k: resolve(G_raw, k) for k in gold}
    U2 = {k: resolve(U_raw, k) for k in gold}
    GLM_strict = {k: G_raw.get(k) for k in gold}
    U2_strict = {k: U_raw.get(k) for k in gold}

    def build(glm_d, u2_d):
        cons = {k: (1 if glm_d[k] == 1 and u2_d[k] == 1 else 0)
                for k in gold if glm_d[k] is not None and u2_d[k] is not None}
        return {"词面正则": {k: regex[k] for k in gold if k in regex},
                "GLM-4.5V": {k: v for k, v in glm_d.items() if v is not None},
                "u2-flash": {k: v for k, v in u2_d.items() if v is not None},
                "双评审共识": cons}

    frames = {"盲标分层框": [k for k in gold if frame[k] == "OB284"],
              "分歧富集框": [k for k in gold if frame[k] == "EG420"]}
    frames["合并框"] = [k for k in gold]

    out = {"text_identity": ident, "strict_vs_aliased": {}}
    for tag, (gd, ud) in (("strict(现表)", (GLM_strict, U2_strict)),
                          ("aliased(修正)", (GLM, U2))):
        det = build(gd, ud)
        res = {}
        for fname, keys in frames.items():
            res[fname] = {}
            for crit, pred in det.items():
                pairs = [(gold[k], pred[k]) for k in keys if k in pred]
                if pairs:
                    res[fname][crit] = metrics(pairs)
        out["strict_vs_aliased"][tag] = res

    # 覆盖变化明细
    cov = {}
    for fname, keys in frames.items():
        a = sum(1 for k in keys if GLM_strict[k] is not None and U2_strict[k] is not None)
        b = sum(1 for k in keys if GLM[k] is not None and U2[k] is not None)
        cov[fname] = {"consensus_n_strict": a, "consensus_n_aliased": b, "gold_n": len(keys)}
    out["coverage"] = cov
    still = [k for k in gold if GLM[k] is None or U2[k] is None]
    out["still_uncovered"] = collections.Counter(k[0] for k in still).most_common()

    with open(os.path.join(P, "gold_join_fix_20261004.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    L = ["回答文本同一性（占位符归一化后逐字比较）:"]
    for f, d in ident.items():
        L.append("  %-6s %s" % (f, d))
    L.append("")
    L.append("覆盖率（双评审同时可得的金标条数）:")
    for f, d in cov.items():
        L.append("  %-6s 现表 %d -> 别名修正 %d / 金标 %d" % (f, d["consensus_n_strict"],
                                                            d["consensus_n_aliased"], d["gold_n"]))
    L.append("")
    for tag in ("strict(现表)", "aliased(修正)"):
        L.append("== %s ==" % tag)
        for fname in ("盲标分层框", "分歧富集框", "合并框"):
            for crit, m in out["strict_vs_aliased"][tag][fname].items():
                L.append("  %-6s %-10s n=%4d prev=%.3f P=%.3f R=%.3f F1=%.3f kappa=%s tp/fp/fn/tn=%d/%d/%d/%d"
                         % (fname, crit, m["n"], m["prev"], m["P"], m["R"], m["F1"],
                            m["kappa"], m["tp"], m["fp"], m["fn"], m["tn"]))
    L.append("")
    L.append("修正后仍未覆盖的金标（按系统）: %s" % out["still_uncovered"])
    txt = "\n".join(L)
    open(os.path.join(P, "gold_join_fix_20261004.txt"), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
