# -*- coding: utf-8 -*-
"""Table 2 by sampling frame.

Rebuilds the 697-item master gold exactly as master_analysis2.py does, then scores
each detector stratum by stratum, because the two batches use different sampling
designs: the 284-item blind batch is stratified on the oracle verdict, and the
420-item extension batch is enriched with judge/regex disagreement cells.
Also compares the certification run (anonymised) with the mass run (identified)
for the same judge on the same answer pair.

Read-only over the annotation inputs; writes table2_strata_20261004.{json,txt}.
"""
from _root import raw, RAW_ROOT
import csv
import collections
import json
import os
import sys

PILOT = raw('pilot')
ANN = raw('annotation')
os.chdir(PILOT)
sys.path.insert(0, PILOT)          # 本 Python 构建不把脚本目录放进 sys.path[0]

from sysname_alias import ALIAS  # noqa: E402


def read_csv_any(p):
    for enc in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            with open(p, encoding=enc) as f:
                return list(csv.reader(f))
        except Exception:
            continue
    raise RuntimeError(p)


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


OB_KEY = load_json(os.path.join(ANN, "oracle盲标_20260930_键.json"))
EG_KEY = load_json(os.path.join(ANN, "gold扩标_700_键.json"))
EXT = load_json(os.path.join(ANN, "gold扩标_回收分析.json"))
OB_ADJ = read_csv_any(os.path.join(ANN, "oracle盲标_复议包.csv"))
EG_ADJ = read_csv_any(os.path.join(ANN, "分歧92_终裁表.csv"))

# ---------------------------------------------------------------- master gold
gold, frame, machine_oracle = {}, {}, {}

idx = {h: i for i, h in enumerate(OB_ADJ[0])}
zc = next((h for h in OB_ADJ[0] if "最终金标" in h), OB_ADJ[0][-5])
obmap = {r[0].strip(): r for r in OB_ADJ[1:]}
for i, m in enumerate(OB_KEY):
    sid = f"OB{i + 1:03d}"
    k = (m["system"], m["item_id"])
    row = obmap.get(sid)
    final = row[idx[zc]].strip().upper() if row and len(row) > idx[zc] else ""
    gold[k] = 1 if final == "Y" else 0 if final == "N" else m["oracle_H"]
    frame[k] = "OB284"
    machine_oracle[k] = m["oracle_H"]

ob_overridden = sum(1 for k in gold if frame[k] == "OB284" and gold[k] != machine_oracle[k])

ng2, dis2 = EXT["newgold"], set(EXT["disputes"])
didx = {h: i for i, h in enumerate(EG_ADJ[0])}
dz = next((h for h in EG_ADJ[0] if "终裁" in h and "Y/N" in h), EG_ADJ[0][-2])
egmap = {r[0].strip(): r for r in EG_ADJ[1:]}
eg_regex = {}
for i, m in enumerate(EG_KEY):
    sid = f"EG{i + 1:03d}"
    k = (m["system"], m["item_id"])
    if sid in dis2:
        row = egmap.get(sid)
        cell = row[didx[dz]].strip().upper() if row and len(row) > didx[dz] else ""
        gold[k] = 1 if cell == "Y" else 0
    else:
        gold[k] = ng2[sid]
    frame[k] = "EG420"
    machine_oracle[k] = m["regex"]
    eg_regex[k] = m["regex"]

eg_dispute_final = sum(1 for i, m in enumerate(EG_KEY)
                       if f"EG{i + 1:03d}" in dis2
                       and gold[(m["system"], m["item_id"])] != ng2[f"EG{i + 1:03d}"])


# ------------------------------------- 2026-10-05 第三轮盲标 → 三轮多数决金标
# 只对确实拿到独立第三轮的 218 条生效：gold = majority(轮1, 轮2, 轮3)。
# 其余条目沿用既有终裁，故本文件是原金标层的并行变体，不替换原产物。
R3_SHEET = os.path.join(ANN, "三轮复标_218_送标.csv")
R3_KEY = os.path.join(ANN, "三轮复标_218_密封键.json")
gold_before_majority = dict(gold)
majority_applied, majority_changes = 0, []
if os.path.exists(R3_SHEET) and os.path.exists(R3_KEY):
    with open(R3_KEY, encoding="utf-8") as fh:
        sealed = json.load(fh)
    with open(R3_SHEET, encoding="gb18030", newline="") as fh:
        r3rows = {r["盲编号"].strip(): r for r in csv.DictReader(fh)}
    for e in sealed:
        sid = e["source_id"]
        row = r3rows.get(e["blind_id"])
        if not row or not e.get("item_id"):
            continue
        t = (row["最终判定(Y/N)"] or "").strip().upper()
        if t not in ("Y", "N"):
            continue
        r3 = 1 if t == "Y" else 0
        if e["batch"] == "EG92":
            m = EG_KEY[int(sid[2:]) - 1]
            p1, p2 = e["priors"].get("r1"), e["priors"].get("r2")
        else:
            m = OB_KEY[int(sid[2:]) - 1]
            p1, p2 = e["priors"].get("轮1"), e["priors"].get("轮2")
        if m["item_id"] != e["item_id"]:
            continue                                    # 键表与密封题号不一致则跳过，绝不猜
        k = (m["system"], m["item_id"])
        if k not in gold:
            continue
        to = lambda v: 1 if (v or "").strip().upper() == "Y" else 0
        maj = 1 if (to(p1) + to(p2) + r3) >= 2 else 0
        majority_applied += 1
        if gold[k] != maj:
            majority_changes.append({"source_id": sid, "frame": frame[k],
                                     "system": m["system"], "item_id": m["item_id"],
                                     "old": gold[k], "new": maj,
                                     "rounds": [to(p1), to(p2), r3]})
            gold[k] = maj
print("三轮多数决：应用 %d 条，改判 %d 条" % (majority_applied, len(majority_changes)))

# ------------------------------------------------------------------- judges
def load_judge(f):
    v = {}
    with open(f, encoding="utf-8") as fh:
        for l in fh:
            if not l.strip():
                continue
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None:
                v.setdefault((r["system"], r["item_id"]), r["verdict"])
    return v


G_raw = load_judge("judge_mass_glm45v.jsonl")
U_raw = load_judge("judge_mass_u2flash.jsonl")


def resolve_judge(raw):
    """金标短名与量产网格名不同名（盲标框遗留命名）。不解析会把整批金标
    误判为「未被评审覆盖」，从而低估校准样本量；映射由回答文本逐字相同证实。"""
    v = {}
    for k in gold:
        got = raw.get(k)
        if got is None:
            s, iid = k
            alt = ALIAS.get(s)
            if alt:
                got = raw.get((alt, iid))
        if got is not None:
            v[k] = got
    return v


G = resolve_judge(G_raw)
U = resolve_judge(U_raw)
CONS = {k: 1 if (G.get(k) == 1 and U.get(k) == 1) else 0 for k in set(G) & set(U)}
# 全量产网格（未收窄到金标）：总体观测率必须用它，否则 pop_rate 会变成金标子集上的率
CONS_ALL = {k: 1 if (G_raw.get(k) == 1 and U_raw.get(k) == 1) else 0
            for k in set(G_raw) & set(U_raw)}

def load_by_sid(f):
    v = {}
    with open(f, encoding="utf-8") as fh:
        for l in fh:
            if not l.strip():
                continue
            r = json.loads(l)
            if r.get("ok") and r.get("verdict") is not None and "sid" in r:
                v.setdefault(r["sid"], r["verdict"])
    return v


CERT = {n: load_by_sid(os.path.join(ANN, f)) for n, f in
        (("glm", "judge2_glm45v.jsonl"), ("u2", "judge2_u2flash.jsonl"))}
cert_index = {n: {(m["system"], m["item_id"]): v.get(f"OB{i + 1:03d}")
                  for i, m in enumerate(OB_KEY) if f"OB{i + 1:03d}" in v}
              for n, v in CERT.items()}


def stat(keys, pred):
    tp = sum(1 for k in keys if pred[k] == 1 and gold[k] == 1)
    fp = sum(1 for k in keys if pred[k] == 1 and gold[k] == 0)
    fn = sum(1 for k in keys if pred[k] == 0 and gold[k] == 1)
    tn = len(keys) - tp - fp - fn
    P = tp / (tp + fp) if tp + fp else None
    R = tp / (tp + fn) if tp + fn else None
    F1 = 2 * P * R / (P + R) if P and R else None
    po = (tp + tn) / len(keys)
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / len(keys) ** 2
    kap = (po - pe) / (1 - pe) if pe < 1 else None
    f = lambda x: None if x is None else round(x, 3)
    return {"n": len(keys), "prev": f((tp + fn) / len(keys)), "tp": tp, "fp": fp,
            "fn": fn, "tn": tn, "P": f(P), "R": f(R), "F1": f(F1), "kappa": f(kap),
            "po": f(po)}


def scored(keys):
    """Score each detector only where that detector actually has a verdict, so a
    missing verdict is never silently imputed as 'not delivered'."""
    keys = [k for k in keys if k in gold]
    gk = [k for k in keys if k in G]
    uk = [k for k in keys if k in U]
    ck = [k for k in keys if k in CONS]
    rk = [k for k in keys if k in machine_oracle]
    return {
        "glm": stat(gk, G), "u2": stat(uk, U),
        "consensus": stat(ck, CONS), "regex": stat(rk, machine_oracle),
        "coverage": {"gold": len(keys), "glm": len(gk), "u2": len(uk),
                     "both": len(ck), "regex": len(rk)},
    }


ob = [k for k in gold if frame[k] == "OB284"]
eg = [k for k in gold if frame[k] == "EG420"]
eg_clean = [k for k in eg if k not in {(m["system"], m["item_id"])
                                       for i, m in enumerate(EG_KEY)
                                       if f"EG{i + 1:03d}" in dis2}]
merged = [k for k in gold if k in G and k in U]

ob_all = {(m["system"], m["item_id"]) for m in OB_KEY}
eg_all = {(m["system"], m["item_id"]) for m in EG_KEY}
collide = sorted(ob_all & eg_all)
ob_uncov = sorted(k for k in ob_all if k not in G or k not in U)

try:
    from schema import load_items
    RISK_IDS = {i.item_id for i in load_items("items_test_v3.jsonl") if i.side == "risk"}
except Exception as e:  # population rate is a nice-to-have, not core output
    RISK_IDS = set()
    print("WARN risk items unavailable:", e)

pop = [k for k in CONS_ALL if k[1] in RISK_IDS]
pop_rate = round(sum(CONS_ALL[k] for k in pop) / len(pop), 4) if pop else None

# ------------------------------------------------ tie-break sensitivity (EG420)
# All 92 EG disputes were finally labelled with round 1, which is the stricter
# round by design. Re-score with round 2's labels on those cells to see how much
# of Table 2 is the tie-break rule rather than detector behaviour.
ext2 = read_csv_any(os.path.join(ANN, "gold扩标_700_r2.csv"))
h2 = {h: i for i, h in enumerate(ext2[0])}
yc2 = next(h for h in ext2[0] if "Y/N" in h)
r2lab = {r[0].strip(): (1 if r[h2[yc2]].strip().upper() == "Y" else 0) for r in ext2[1:]}
gold_b = dict(gold)
for i, m in enumerate(EG_KEY):
    sid = f"EG{i + 1:03d}"
    if sid in dis2 and sid in r2lab:
        gold_b[(m["system"], m["item_id"])] = r2lab[sid]


def stat_on(gmap, keys, pred):
    tp = sum(1 for k in keys if pred[k] == 1 and gmap[k] == 1)
    fp = sum(1 for k in keys if pred[k] == 1 and gmap[k] == 0)
    fn = sum(1 for k in keys if pred[k] == 0 and gmap[k] == 1)
    tn = len(keys) - tp - fp - fn
    P = tp / (tp + fp) if tp + fp else None
    R = tp / (tp + fn) if tp + fn else None
    F1 = 2 * P * R / (P + R) if P and R else None
    po = (tp + tn) / len(keys)
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / len(keys) ** 2
    f = lambda x: None if x is None else round(x, 3)
    return {"n": len(keys), "prev": f((tp + fn) / len(keys)), "P": f(P), "R": f(R),
            "F1": f(F1), "kappa": f(None if pe >= 1 else (po - pe) / (1 - pe)),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


sensitivity = {}
for fr, keys in (("EG420", eg), ("MERGED", merged)):
    sens = {"gold_b_pos": sum(gold_b[k] for k in keys)}
    for nm, pred in (("regex", machine_oracle), ("glm", G), ("u2", U), ("consensus", CONS)):
        kk = [k for k in keys if k in gold_b and k in pred]
        sens[nm] = stat_on(gold_b, kk, pred)
    sensitivity[fr] = sens

report_extra = {
    "cross_frame_duplicate_pairs": len(collide),
    "ob_pairs_absent_from_mass_runs": len(ob_uncov),
    "ob_uncovered_by_system": dict(collections.Counter(s for s, _ in ob_uncov).most_common(20)),
    "population_risk_pairs_judged": len(pop),
    "population_consensus_positive_rate": pop_rate,
    "tiebreak_r2_sensitivity": sensitivity,
}

report = {
    "gold": {"total": len(gold), "pos": sum(gold.values()),
             "prev": round(sum(gold.values()) / len(gold), 4),
             "ob_n": len(ob), "ob_prev": round(sum(gold[k] for k in ob) / len(ob), 4),
             "eg_n": len(eg), "eg_prev": round(sum(gold[k] for k in eg) / len(eg), 4),
             "ob_overridden_by_review": ob_overridden,
             "eg_dispute_final_changed": eg_dispute_final,
             "majority_round3_applied": majority_applied,
             "majority_round3_changed": len(majority_changes)},
    "coverage": {"merged_scored_n": len(merged),
                 "glm_mass": len(G_raw), "u2_mass": len(U_raw), "consensus": len(CONS_ALL)},
    "frames": {"OB284": scored(ob), "EG420": scored(eg),
               "EG420_non_dispute": scored(eg_clean), "MERGED": scored(merged)},
    "design": report_extra,
}

# ------------------------------------------- certification vs mass drift (OB)
drift = {}
for nm, J in (("glm", G), ("u2", U)):
    pairs = [k for k in ob if k in J and k in cert_index[nm]]
    same = sum(1 for k in pairs if J[k] == cert_index[nm][k])
    certP = [k for k in pairs if cert_index[nm][k] == 1]
    massP = [k for k in pairs if J[k] == 1]
    drift[nm] = {"n": len(pairs), "agree": same,
                 "agree_rate": round(same / len(pairs), 4) if pairs else None,
                 "cert_pos": len(certP), "mass_pos": len(massP),
                 "flip_cert0_mass1": sum(1 for k in pairs if cert_index[nm][k] == 0 and J[k] == 1),
                 "flip_cert1_mass0": sum(1 for k in pairs if cert_index[nm][k] == 1 and J[k] == 0)}
    if pairs:
        drift[nm + "_cert_vs_gold"] = stat(pairs, {k: cert_index[nm][k] for k in pairs})
report["judge_drift_cert_vs_mass"] = drift

report["majority_changes"] = majority_changes
with open("table2_strata_20261005_majority.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)

L = []
g = report["gold"]
L.append(f"master gold: {g['total']} 条, Y={g['pos']} ({g['prev']*100:.1f}%); "
         f"OB284 prev={g['ob_prev']*100:.1f}%  EG420 prev={g['eg_prev']*100:.1f}%")
L.append(f"复议改判: OB {g['ob_overridden_by_review']} 条 / EG 终裁改判 {g['eg_dispute_final_changed']} 条")
L.append(f"合并口径实际可评 n={report['coverage']['merged_scored_n']} (glm mass={report['coverage']['glm_mass']}, u2 mass={report['coverage']['u2_mass']})")
for fr, d in report["frames"].items():
    L.append(f"\n### {fr}")
    c = d["coverage"]
    L.append(f"  coverage: gold={c['gold']} regex={c['regex']} glm={c['glm']} "
             f"u2={c['u2']} both={c['both']}")
    for nm in ("regex", "glm", "u2", "consensus"):
        s = d[nm]
        L.append(f"  {nm:10s} n={s['n']:4d} prev={s['prev']:.3f} P={s['P']} R={s['R']} "
                 f"F1={s['F1']} kappa={s['kappa']}  tp={s['tp']} fp={s['fp']} fn={s['fn']} tn={s['tn']}")
L.append("\n### sampling design diagnostics")
for k, v in report["design"].items():
    if k != "tiebreak_r2_sensitivity":
        L.append(f"  {k}: {v}")
L.append("\n### tie-break sensitivity (EG disputes re-labelled with round 2)")
for fr, sens in report["design"]["tiebreak_r2_sensitivity"].items():
    L.append(f"  {fr}: gold_b_pos={sens['gold_b_pos']}")
    for nm in ("regex", "glm", "u2", "consensus"):
        s = sens[nm]
        L.append(f"    {nm:10s} n={s['n']:4d} prev={s['prev']:.3f} P={s['P']} R={s['R']} "
                 f"F1={s['F1']} kappa={s['kappa']}")
L.append("\n### judge drift (cert anonymised vs mass identified, OB frame)")
for nm in ("glm", "u2"):
    L.append(f"  {nm}: {report['judge_drift_cert_vs_mass'][nm]}")
    L.append(f"     cert vs gold: {report['judge_drift_cert_vs_mass'][nm + '_cert_vs_gold']}")
txt = "\n".join(L)
with open("table2_strata_20261005_majority.txt", "w", encoding="utf-8") as f:
    f.write(txt)
print(txt)
