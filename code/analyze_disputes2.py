# -*- coding: utf-8 -*-
from _root import raw, RAW_ROOT
import json
import os

os.chdir(raw('annotation'))
d = json.load(open("gold扩标_回收分析.json", encoding="utf-8"))
ng = d["newgold"]
key = json.load(open("gold扩标_700_键.json", encoding="utf-8"))
REX = {f"EG{i+1:03d}": key[i]["regex"] for i in range(len(key))}
GLM = {f"EG{i+1:03d}": key[i]["glm"] for i in range(len(key))}

# r2 verdicts from the returned sheet
import csv
rows = list(csv.reader(open("gold扩标_700_r2.csv", encoding="gb18030")))
hdr = rows[0]
idx = {h: i for i, h in enumerate(hdr)}
ycol = next(h for h in hdr if "Y/N" in h)
r2 = {r[0].strip(): (1 if r[idx[ycol]].strip().upper() == "Y" else 0) for r in rows[1:]}

life = [i for i in ng if REX[i] == 1 and GLM[i] == 0]
print(f"生死格 {len(life)}: r1-Y {sum(1 for i in life if ng[i]==1)}, "
      f"r2-Y {sum(1 for i in life if r2.get(i,0)==1)}")
dis = d["disputes"]
print(f"分歧 {len(dis)} 条：其中生死格 {sum(1 for i in dis if i in set(life))} 条")
print("分歧格 r1/r2 判定组合：")
from collections import Counter
cc = Counter((ng[i], r2.get(i, "?")) for i in dis)
print(dict(cc))
