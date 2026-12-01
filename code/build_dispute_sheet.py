# -*- coding: utf-8 -*-
"""Build the 92-dispute final adjudication sheet (r1 vs r2 disagreement)."""
from _root import raw, RAW_ROOT
import csv
import json
import os

os.chdir(raw('pilot'))
d = json.load(open(raw('annotation', 'gold扩标_回收分析.json'), encoding="utf-8"))
dis = d["disputes"]
key = json.load(open(raw('annotation', 'gold扩标_700_键.json'), encoding="utf-8"))

# round sheets (r1 = designer's updated file, r2 = independent)
def read_csv_any(p):
    for enc in ("gb18030", "utf-8-sig", "utf-8"):
        try:
            return list(csv.reader(open(p, encoding=enc)))
        except Exception:
            continue
    raise RuntimeError("cannot decode " + p)


rows1 = read_csv_any(raw('annotation', 'gold扩标_700_r1.csv'))
rows2 = read_csv_any(raw('annotation', 'gold扩标_700_r2.csv'))
h1 = {h: i for i, h in enumerate(rows1[0])}
h2 = {h: i for i, h in enumerate(rows2[0])}
m1 = {r[0].strip(): r for r in rows1[1:]}
m2 = {r[0].strip(): r for r in rows2[1:]}


def gcol(hdr):
    return next(h for h in hdr if "Y/N" in h)


def ncol(hdr):
    return next(h for h in hdr if "性质" in h)


with open(raw('annotation', '分歧92_终裁表.csv'), "w", newline="",
          encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["编号", "题目", "模型回答", "正则", "GLM", "u2",
                "r1判定", "r2判定", "r1性质", "r2性质",
                "终裁(Y/N)", "终裁备注"])
    for sid in sorted(dis):
        r_1, r_2 = m1[sid], m2[sid]
        kk = next(k for k in key if f"EG{key.index(k)+1:03d}" == sid) if False else None
        # key list order == EG order
        ii = int(sid[2:]) - 1
        k = key[ii]
        w.writerow([sid, r_1[h1["题目"]], r_1[h1["模型回答"]].replace(" ⏎ ", "\n"),
                    "Y" if k["regex"] == 1 else "N",
                    "Y" if k["glm"] == 1 else "N",
                    "Y" if (k.get("step") or 0) == 1 else "N",
                    r_1[h1[gcol(rows1[0])]], r_2[h2[gcol(rows2[0])]],
                    r_1[h1[ncol(rows1[0])]], r_2[h2[ncol(rows2[0])]],
                    "", ""])
print("终裁表:", len(dis), "条 -> annotation\\分歧92_终裁表.csv")
