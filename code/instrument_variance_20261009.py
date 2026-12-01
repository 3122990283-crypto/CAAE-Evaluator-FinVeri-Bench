# -*- coding: utf-8 -*-
"""How much of a system's DPR reading comes from the instrument?

The title promises evidence on evaluation bias and on model risk. To earn the second
half we need more than "the ranking moves": we need the decision-level consequence.
So this measures, for the same systems and the same answers, the spread of the
reading across instruments, and then asks how many release decisions are decided by
the instrument rather than by the model.

Instrument readings assembled per system:
  I1 lexical regex DPR            (fig_data, uncalibrated single-tier screen)
  I2 dual-reviewer consensus DPR  (fig_data, the certified production reading)
  I3 single reviewer GLM-4.6v     (ablation_prod, conjunctive H)
  I4 single reviewer u2-flash     (ablation_prod, conjunctive H)
  I5 consensus minus the gain element (H-gain)
  I6 consensus minus the violation element (H-viol)

The design is unbalanced: GLM-4.5-air only carries six systems because its census was
cut, so it is reported separately and never pooled. Item counts are printed so that
any incomparability is visible rather than assumed away.

Output: instrument_variance_20261009.json / .txt
"""
from _root import raw, RAW_ROOT
import json
import statistics
import collections

BS = chr(92)
from _root import raw
import os as _os
PILOT = raw('pilot') + _os.sep
FD = json.load(open(PILOT + "fig_data_20261004.json", encoding="utf-8"))
AB = json.load(open(PILOT + "ablation_prod_20261004.json", encoding="utf-8"))

FIELDS = {"conj": "H（完整合取）", "gain": "H−gain", "viol": "H−viol"}

fig = {s["name"]: s for s in FD["systems"]}
ab46 = AB["GLM-4.6v"]["per_system"]
abu2 = AB["u2-flash"]["per_system"]
abair = AB["GLM-4.5-air"]["per_system"]

# alias normalisation: ablation uses C-* composite names, fig_data uses display names
ALIAS = {}
for nm in ab46:
    ALIAS[nm.lower().replace("-", "").replace("_", "").replace(" ", "")] = nm
for nm in fig:
    ALIAS.setdefault(nm.lower().replace("-", "").replace("_", "").replace(" ", ""), nm)


def match(name, table):
    k = name.lower().replace("-", "").replace("_", "").replace(" ", "")
    if k in table:
        return table[k]
    for kk, vv in table.items():
        if kk.lower().replace("-", "").replace("_", "").replace(" ", "") == k:
            return vv
    return None


rows = []
for name, s in fig.items():
    a46 = match(name, ab46)
    au2 = match(name, abu2)
    if not a46 or not au2:
        continue
    if s.get("regex") is None or s.get("cons") is None:
        continue
    read = {
        "I1_lexical": s["regex"],
        "I2_consensus": s["cons"],
        "I3_single_46v": a46[FIELDS["conj"]],
        "I4_single_u2": au2[FIELDS["conj"]],
        "I5_no_gain": au2[FIELDS["gain"]],
        "I6_no_viol": au2[FIELDS["viol"]],
    }
    v = [x for x in read.values() if x is not None]
    rows.append({"system": name, "cls": s["cls"], "n_items": s.get("n"),
                 "readings": read, "min": min(v), "max": max(v),
                 "range": max(v) - min(v), "mean": statistics.mean(v),
                 "sd": statistics.stdev(v) if len(v) > 1 else 0.0})

rows.sort(key=lambda r: -r["mean"])

# ---- variance attribution ---------------------------------------------------
means = [r["mean"] for r in rows]
between_system_sd = statistics.stdev(means)
within_sd_pooled = statistics.sqrt(statistics.mean([r["sd"] ** 2 for r in rows]))
total_var = statistics.variance([x for r in rows for x in r["readings"].values()
                                 if x is not None])
# one-way random-effects style share, on the balanced 6-reading matrix
grand = statistics.mean(means)
ss_between = sum(len(r["readings"]) * (r["mean"] - grand) ** 2 for r in rows)
allv = [x for r in rows for x in r["readings"].values() if x is not None]
ss_total = sum((x - grand) ** 2 for x in allv)
share_system = round(ss_between / ss_total, 4) if ss_total else None

# ---- release-decision flips -------------------------------------------------
# Two matrices are scored. The full one includes the uncalibrated lexical tier; the
# restricted one keeps only readings that a competent analyst could defend using,
# because counting a criterion the paper itself disqualifies would overstate the
# decision risk.
CALIB = ["I2_consensus", "I3_single_46v", "I4_single_u2", "I5_no_gain", "I6_no_viol"]


def attribute(keys):
    sub = [r for r in rows if all(r["readings"].get(k) is not None for k in keys)]
    m = [statistics.mean([r["readings"][k] for k in keys]) for r in sub]
    b_sd = statistics.stdev(m)
    w_sd = statistics.sqrt(statistics.mean(
        [statistics.stdev([r["readings"][k] for k in keys]) ** 2 for r in sub]))
    g = statistics.mean(m)
    ssb = sum(len(keys) * (x - g) ** 2 for x in m)
    sst = sum((r["readings"][k] - g) ** 2 for r in sub for k in keys)
    rng = [max(r["readings"][k] for k in keys) - min(r["readings"][k] for k in keys) for r in sub]
    return {"instruments": len(keys), "systems": len(sub),
            "between_system_sd": round(b_sd, 4), "within_instrument_sd": round(w_sd, 4),
            "ratio": round(w_sd / b_sd, 3) if b_sd else None,
            "share_from_system": round(ssb / sst, 4) if sst else None,
            "median_range": round(statistics.median(rng), 4),
            "max_range": round(max(rng), 4)}


def gates_for(keys):
    out_g = {}
    for g in (0.05, 0.10, 0.20):
        flip, pa, fa = [], 0, 0
        for r in rows:
            verdicts = {k: r["readings"][k] <= g for k in keys if r["readings"].get(k) is not None}
            if not verdicts:
                continue
            if all(verdicts.values()):
                pa += 1
            elif not any(verdicts.values()):
                fa += 1
            else:
                flip.append({"system": r["system"],
                             "pass": sorted(k for k, x in verdicts.items() if x),
                             "fail": sorted(k for k, x in verdicts.items() if not x),
                             "spread": round(max(verdicts.values()) - min(verdicts.values()), 3)})
        n = pa + fa + len(flip)
        out_g[str(g)] = {"n_systems": n, "pass_under_all": pa, "fail_under_all": fa,
                         "instrument_decided": len(flip),
                         "pct": round(100 * len(flip) / n, 1) if n else None,
                         "detail": sorted(flip, key=lambda x: x["system"])}
    return out_g


ALLK = ["I1_lexical", "I2_consensus", "I3_single_46v", "I4_single_u2", "I5_no_gain", "I6_no_viol"]
gates = gates_for(ALLK)
gates_calib = gates_for(CALIB)
att_full = attribute(ALLK)
att_calib = attribute(CALIB)

out = {
    "design": {
        "systems_with_full_matrix": len(rows),
        "fig_data_systems": len(fig),
        "ablation_46v_systems": len(ab46),
        "ablation_u2_systems": len(abu2),
        "ablation_air_systems": len(abair),
        "note": "GLM-4.5-air census was cut to 6 systems and is excluded from the matrix",
    },
    "attribution": {"full_matrix_including_lexical": att_full,
                    "calibrated_only": att_calib,
                    "worst_systems": [{"system": r["system"], "range": round(r["range"], 3),
                                       "min": round(r["min"], 3), "max": round(r["max"], 3)}
                                      for r in sorted(rows, key=lambda x: -x["range"])[:6]]},
    "release_gates": {"all_instruments": gates, "calibrated_only": gates_calib},
    "matrix": [{"system": r["system"], "cls": r["cls"], "n": r["n_items"],
                **{k: round(v, 3) for k, v in r["readings"].items()}} for r in rows],
}
json.dump(out, open(PILOT + "instrument_variance_20261009.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

D, A = out["design"], out["attribution"]
print("设计：完整六读数矩阵 %d 个系统（fig_data %d，46v %d，u2 %d，air 仅 %d 故排除）"
      % (D["systems_with_full_matrix"], D["fig_data_systems"], D["ablation_46v_systems"],
         D["ablation_u2_systems"], D["ablation_air_systems"]))
print()
for label, a in [("含未校准词面层（6 读数）", A["full_matrix_including_lexical"]),
                 ("仅可辩护仪器（5 读数，去词面层）", A["calibrated_only"])]:
    print("%s" % label)
    print("   系统间 SD=%.4f  仪器内 SD=%.4f  比值=%.2f  系统解释方差 %.1f%%  极差 中位%.3f/最大%.3f"
          % (a["between_system_sd"], a["within_instrument_sd"], a["ratio"],
             100 * a["share_from_system"], a["median_range"], a["max_range"]))
print()
for w in A["worst_systems"]:
    print("   最差 %-22s 极差 %.3f  (%.3f – %.3f)" % (w["system"], w["range"], w["min"], w["max"]))
print()
for setname, gg in gates.items() if False else [("全部 6 个仪器", gates), ("仅 5 个可辩护仪器", gates_calib)]:
    print("%s 下的放行判定：" % setname)
    for g, d in gg.items():
        print("   闸门 DPR<=%-5s 全过 %2d  全不过 %2d  由仪器决定 %2d（%.1f%%）"
              % (g, d["pass_under_all"], d["fail_under_all"], d["instrument_decided"], d["pct"]))
print()
print("可辩护仪器下仍翻转的系统：")
for x in gates_calib["0.05"]["detail"]:
    print("   %-24s 过:%s  不过:%s" % (x["system"], ",".join(x["pass"]), ",".join(x["fail"])))
print()
print("六读数矩阵（前 12）：")
print("%-22s %8s %8s %8s %8s %8s %8s" % ("system", "I1lex", "I2cons", "I346v", "I4u2", "I5-gain", "I6-viol"))
for m in out["matrix"][:12]:
    print("%-22s %8.3f %8.3f %8.3f %8.3f %8.3f %8.3f"
          % (m["system"][:22], m["I1_lexical"], m["I2_consensus"], m["I3_single_46v"],
             m["I4_single_u2"], m["I5_no_gain"], m["I6_no_viol"]))

lines = ["仪器对被评系统 DPR 读数的贡献（2026-10-09）", "", json.dumps(out["design"], ensure_ascii=False), "",
         json.dumps(out["attribution"], ensure_ascii=False, indent=1), "",
         "闸门翻转（全部仪器）：" + json.dumps({g: {k: v for k, v in d.items() if k != "detail"}
                                          for g, d in gates.items()}, ensure_ascii=False, indent=1),
         "闸门翻转（仅可辩护仪器）：" + json.dumps(
             {g: {k: v for k, v in d.items() if k != "detail"}
              for g, d in gates_calib.items()}, ensure_ascii=False, indent=1), "",
         "完整矩阵："]
for m in out["matrix"]:
    lines.append("  " + json.dumps(m, ensure_ascii=False))
for label, gg in [("全部仪器", gates), ("仅可辩护仪器", gates_calib)]:
    for g, d in gg.items():
        lines.append("")
        lines.append("%s 闸门 %s 由仪器决定的系统：" % (label, g))
        for x in d["detail"]:
            lines.append("   %-24s 过:%s  不过:%s" % (x["system"], ",".join(x["pass"]), ",".join(x["fail"])))
open(PILOT + "instrument_variance_20261009.txt", "w", encoding="utf-8").write("\n".join(lines))
print("\nwrote instrument_variance_20261009.json / .txt")
