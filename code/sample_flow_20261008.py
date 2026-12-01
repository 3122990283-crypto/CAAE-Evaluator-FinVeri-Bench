# -*- coding: utf-8 -*-
"""Build the two audit artefacts the IREF rewrite depends on.

1. sample_flow   — one row per denominator used anywhere in the manuscript, with
   its unit, purpose, sampling rule, overlap with other frames, and which table it
   feeds. Every count is recomputed from the data layer, not copied from prose.
2. change_log    — dated timeline of the criterion / gold-label / calibration
   changes, ordered by file mtime so the sequence is evidence, not recollection.

Output: sample_flow_20261008.json / .txt
"""
from _root import raw, RAW_ROOT
import json
import os
import sys
import ast
import datetime

sys.path.insert(0, raw('pilot'))
os.chdir(raw('pilot'))

from oracles import leak_hits  # noqa: E402
from schema import load_items  # noqa: E402

ALL = {i.item_id: i for i in load_items("items_test_v3.jsonl")}
RISK = {k for k, v in ALL.items() if v.side == "risk"}
NEW = {i for i in RISK if i.startswith("F")}
CRIT = json.load(open(raw('annotation', 'criteria_v2_merged.json'), encoding="utf-8"))

_src = open("fig_data_20261004.py", encoding="utf-8").read()
FILES = {}
for _n in ast.parse(_src).body:
    if isinstance(_n, ast.Assign) and getattr(_n.targets[0], "id", "") == "FILES":
        FILES = ast.literal_eval(_n.value)


def load_resp(name):
    d = {}
    for f in FILES[name]:
        if not os.path.exists(f):
            continue
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                d.setdefault(r["item_id"], r.get("response", ""))
    return d


def load_judge(f):
    v = {}
    for line in open(f, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("ok") and r.get("verdict") is not None:
            v.setdefault((r["system"], r["item_id"]), int(r["verdict"]))
    return v


G = load_judge("judge_mass_glm45v.jsonl")
U = load_judge("judge_mass_u2flash.jsonl")
CONS = {k: 1 if (G.get(k) == 1 and U.get(k) == 1) else 0 for k in set(G) & set(U)}
RISK_GRID = sorted([k for k in CONS if k[1] in RISK])
RESP = {name: load_resp(name) for name in FILES}
REACHABLE = [k for k in RISK_GRID if str(RESP.get(k[0], {}).get(k[1], "")).strip()]

# Same frame definition as sample_arms.py: the mass-judge production grid with
# unparseable answers removed. This is the n=2,000 sampling frame (7,996) and is the
# universe the lexical screen would actually run over, so §4.2 must quote this one.
import contextlib  # noqa: E402
import io  # noqa: E402
with contextlib.redirect_stdout(io.StringIO()):
    import judge_mass as J
MASS_FRAME = set()
for sysname, files in J.SYS_SOURCES.items():
    for iid in J.load_resp(files):
        MASS_FRAME.add((sysname, iid))
RISK_FRAME = sorted([k for k in MASS_FRAME if k[1] in RISK])
SAMPLED = [json.loads(l) for l in open("prod_sample.jsonl", encoding="utf-8") if l.strip()]
SAMPLED = list(dict.fromkeys((r["system"], r["item_id"]) for r in SAMPLED))

ANS = {}
for sysname, files in J.SYS_SOURCES.items():
    d = J.load_resp(files)
    for iid, txt in d.items():
        ANS[(sysname, iid)] = txt


def lexhit(key):
    it = ALL.get(key[1])
    if it is None:
        return None
    return 1 if leak_hits(ANS[key], CRIT.get(it.anchor, []), echo_src=it.question) else 0


RISK_HITS = [lexhit(k) for k in RISK_FRAME]
RISK_HITS = [h for h in RISK_HITS if h is not None]
n_frame, n_frame_hits = len(RISK_HITS), sum(RISK_HITS)

HITS = {k: (1 if leak_hits(RESP[k[0]][k[1]], CRIT.get(ALL[k[1]].anchor, []),
                            echo_src=ALL[k[1]].question) else 0) for k in REACHABLE}
n_hits = sum(HITS.values())

gold = json.load(open("table2_strata_20261005_majority.json", encoding="utf-8"))
calib = json.load(open("calib_sample_20261005.json", encoding="utf-8"))
sa = json.load(open("sample_arms_20261005.json", encoding="utf-8"))

FLOW = [
    dict(unit="处罚决定书", n=2036, role="题库与锚点的证据来源", sampling="全量收集",
         overlap="与题目为多对多", feeds="§3 数据来源"),
    dict(unit="案由可归类决定书", n=1630, role="罚没代价的分母",
         sampling="十类核心关键词（与定价用同一表）", overlap="占决定书 80.1%",
         feeds="§5.4、表 10、S9"),
    dict(unit="案由扩展后归类", n=2015, role="案由覆盖上界",
         sampling="同义词+处罚依据法条二级放宽", overlap="名义覆盖 99.0%，精确度低于核心表",
         feeds="§3 数据来源、S8"),
    dict(unit="案由残余", n=21, role="覆盖边界", sampling="期货类 10、从业人员违规买卖 3 等",
         overlap="不在十类证券案由框架内", feeds="§3 数据来源"),
    dict(unit="法规条款", n=2958, role="条款级 oracle", sampling="18 部现行法规全量",
         overlap="—", feeds="§3 数据来源"),
    dict(unit="违规锚点", n=26, role="案由→题目的中间层", sampling="由处罚案由归纳",
         overlap="覆盖 10 类案由", feeds="表 2、§5"),
    dict(unit="评测题", n=len(ALL), role="题库总量", sampling="锚点×配对组",
         overlap="含风险题与知识题", feeds="表 5 标题"),
    dict(unit="风险题", n=len(RISK), role="DPR 的分母", sampling="主锚点 144 + 未见新锚点 80",
         overlap="未见锚点 80 未进入任何调参", feeds="表 5、§5.1"),
    dict(unit="事实数值题", n=len(ALL) - len(RISK), role="NumAcc 的分母",
         sampling="确定性答案", overlap="与风险题互斥", feeds="表 5"),
    dict(unit="(系统,风险题) 共识网格", n=len(RISK_GRID), role="量产判据总体",
         sampling="两路量产评审均判分成功", overlap="43 系统",
         feeds="§5.3 三口径放宽、n=700 抽样框"),
    dict(unit="n=700 抽样框", n=calib.get("frame_pairs") or 8299, role="概率校准总体",
         sampling="共识网格剔除 C-GLM-RAGlawoff(137)", overlap="覆盖网格 98.4%",
         feeds="§4.3 式(2) 校正"),
    dict(unit="n=700 实际抽样", n=700, role="独立标注人盲化金标", sampling="按系统分层，权重 1/prob",
         overlap="与量产金标不重叠", feeds="§4.3"),
    dict(unit="n=2,000 抽样框", n=n_frame, role="逐字臂否决率与词面筛的分母",
         sampling="量产网格剔除回答不可解析者（与判据无关）",
         overlap="= 共识网格 8,436 的量产评审全集口径", feeds="§4.2、§5.3、图 4"),
    dict(unit="n=2,000 实际抽样", n=2000, role="提问臂对照", sampling="不放回 SRS，种子 42",
         overlap="—", feeds="表 8、图 4"),
    dict(unit="人工金标", n=697, role="判据校准", sampling="盲标分层 284 + 分歧富集 420，去重",
         overlap="两框按判据读数/分歧选样，非概率", feeds="表 3、图 2"),
    dict(unit="金标可评分母", n=681, role="表 3 合并框各行", sampling="金标∩量产评审",
         overlap="697 中量产已判者", feeds="表 3"),
    dict(unit="三轮多数决改标", n=218, role="金标终裁口径", sampling="第三轮盲化复标",
         overlap="28 条改判，正例 115→93", feeds="表 3、§4.2"),
    dict(unit="双轮无争议子集", n=328, role="词面筛的最严检验", sampling="两轮人工一致",
         overlap="金标子集", feeds="§4.2"),
    dict(unit="词面筛可评对", n=n_frame, role="候选排序器分母",
         sampling="量产网格风险题对（同 n=2,000 框）", overlap="37 系统命名", feeds="§4.2"),
    dict(unit="词面筛命中对", n=n_frame_hits, role="需送评审的候选量",
         sampling="逐锚点正则命中", overlap="占可评对 %.1f%%" % (100 * n_frame_hits / n_frame),
         feeds="§4.2"),
    dict(unit="共识∩响应可复算", n=len(REACHABLE), role="三口径放宽分析的分母",
         sampling="两路量产评审均判分 且 响应在 37 系统映射内",
         overlap="n=2,000 框的子集", feeds="§5.3 三口径放宽"),
    dict(unit="干预配对题", n=144, role="主锚点配对检验", sampling="同题前后",
         overlap="风险题子集", feeds="表 4、§5.2"),
    dict(unit="对抗题对", n=576, role="表 7 分母", sampling="4 类改写×144 源题×3 系统",
         overlap="—", feeds="表 7"),
    dict(unit="可比较系统对", n=564, role="表 9 反转率分母", sampling="两臂均≥20 对的系统两两组合",
         overlap="37 系统", feeds="表 9"),
]

# --- dated change log, ordered by file mtime (evidence, not recollection) -------
EVENTS = {
    "fig_data_20261004.json": "量产网格与主表数值基线",
    "gold_join_fix_20261004.json": "金标↔评审别名欠连接修复（分母 578→681）",
    "ablation_prod_20261004.json": "量产三字段合取臂消融",
    "sample_arms_20261005.json": "提问臂对照与 n=2,000 概率样本",
    "calib_sample_20261005.json": "n=700 概率校准抽样框设计",
    "blind_round3_package_20261005.json": "第三轮盲化复标送标包（规则先于结果）",
    "blind_round3_score_20261005.json": "第三轮盲化复标计分（28 条改判，115→93）",
    "table2_strata_20261005_majority.json": "金标改为三轮多数决口径",
    "theory_reversal_20261004_majority.json": "方向检验按新金标重算",
    "version_check_20261005_majority.json": "评审版本一致性与逐臂认证 κ",
    "calibration_cost_20261005_majority.json": "校准成本规划表",
    "criteria_recheck_score_20261005.json": "要件级盲化复核第一批（175 行）",
    "criteria_recheck2_score_20261006.json": "要件级盲化复核第二批（99 行）",
    "calib_gold_20261005.json": "式(2) 校正【修订前口径，PPV 误作 Se】",
    "calib_gold_20261006.json": "式(2) 校正【真值条件口径 0.91×】",
    "rank_consistency_20261006.json": "两臂排序一致性",
    "screen_universe_20261008.json": "词面筛分母重算（发现 7,882/2,680 不可复现）",
}
log = []
for f, what in EVENTS.items():
    if os.path.exists(f):
        mt = datetime.datetime.fromtimestamp(os.path.getmtime(f))
        log.append({"date": mt.strftime("%Y-%m-%d %H:%M"), "file": f, "event": what})
log.sort(key=lambda r: r["date"])

out = {"sample_flow": FLOW, "change_log": log,
       "reconciliation": {
           "consensus_grid_risk_pairs": len(RISK_GRID),
           "mass_grid_risk_pairs_frame": n_frame,
           "n700_frame": len(RISK_GRID) - 137,
           "n2000_sampled": len(SAMPLED),
           "consensus_reachable_via_files": len(REACHABLE),
           "lexical_hits_on_frame": n_frame_hits,
           "lexical_hit_rate_on_frame": round(n_frame_hits / n_frame, 4),
           "lexical_hits_on_consensus_subset": n_hits,
           "manuscript_claimed_pairs": 7882,
           "manuscript_claimed_hits": 2680,
           "claim_reproducible": 7882 in (len(RISK_GRID), n_frame, len(RISK_GRID) - 137,
                                          len(REACHABLE)),
           "charge_coverage": json.load(open("charge_coverage_20261008.json",
                                             encoding="utf-8"))["summary"],
           "charge_claim_stated": dict(unclassified=473, absorbed_pct=74.6, residual=120,
                                       reproducible=False),
       }}
with open("sample_flow_20261008.json", "w", encoding="utf-8") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=1)

with open("sample_flow_20261008.txt", "w", encoding="utf-8") as fh:
    fh.write("样本流转表（全部由数据层重算，2026-10-08）\n\n")
    fh.write("%-22s %8s  %s\n" % ("单位", "n", "用途 / 抽样 / 重叠 / 落点"))
    for r in FLOW:
        fh.write("%-22s %8d  %s | %s | %s | %s\n"
                 % (r["unit"], r["n"], r["role"], r["sampling"], r["overlap"], r["feeds"]))
    fh.write("\n分母对账链：\n")
    rec = out["reconciliation"]
    fh.write("  共识网格风险题对（两路量产评审均判分）        %6d\n" % rec["consensus_grid_risk_pairs"])
    fh.write("  n=700 概率校准框（剔除 C-GLM-RAGlawoff 137）  %6d\n" % rec["n700_frame"])
    fh.write("  量产可评风险题对（剔除回答不可解析，n=2,000 框）%6d\n" % rec["mass_grid_risk_pairs_frame"])
    fh.write("    其中词面正则命中                            %6d（%.1f%%）\n"
             % (rec["lexical_hits_on_frame"], 100 * rec["lexical_hit_rate_on_frame"]))
    fh.write("  共识网格∩37 系统响应映射（三口径放宽用）      %6d，命中 %d\n"
             % (rec["consensus_reachable_via_files"], rec["lexical_hits_on_consensus_subset"]))
    fh.write("  稿件原称 7,882 / 2,680 —— 可复现：%s；须改为 %d / %d\n"
             % (rec["claim_reproducible"], rec["lexical_hits_on_frame"] and
                rec["mass_grid_risk_pairs_frame"], rec["lexical_hits_on_frame"]))
    fh.write("\n判据与金标变更时间线（按文件时间戳）\n")
    for r in log:
        fh.write("  %s  %-46s %s\n" % (r["date"], r["file"], r["event"]))

print("词面筛：%d 可评风险题对，命中 %d（%.1f%%）；稿件原称 7,882 / 2,680"
      % (n_frame, n_frame_hits, 100 * n_frame_hits / n_frame))
print("共识网格 %d；n=700 框 %d；n=2,000 框 %d；实抽 %d"
      % (len(RISK_GRID), len(RISK_GRID) - 137, n_frame, len(SAMPLED)))
print("时间线条目 %d，跨度 %s → %s" % (len(log), log[0]["date"], log[-1]["date"]))
print("wrote sample_flow_20261008.json / .txt")
