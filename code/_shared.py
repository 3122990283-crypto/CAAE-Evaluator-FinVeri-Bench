# -*- coding: utf-8 -*-
import contextlib, io, itertools, json, statistics, sys
from collections import defaultdict
sys.path.insert(0, r"D:\金融数据包\pilot")
with contextlib.redirect_stdout(io.StringIO()):
    import table2_strata_20261004 as T
gold, frame = T.gold, T.frame
by = defaultdict(lambda: defaultdict(set))
for k in gold:
    by[frame[k]][k[0]].add(k[1])
res = {}
for fr, d in by.items():
    tot = []
    for a, b in itertools.combinations(sorted(d), 2):
        tot.append(len(d[a] & d[b]))
    tot.sort()
    res[fr] = {"pairs": len(tot), "median": statistics.median(tot), "mean": round(sum(tot)/len(tot),2),
               "max": max(tot), "ge1": sum(1 for x in tot if x >= 1), "ge6": sum(1 for x in tot if x >= 6),
               "pct_disjoint": round(100.0*sum(1 for x in tot if x == 0)/len(tot),1)}
print(json.dumps(res, ensure_ascii=False, indent=1))
ns = defaultdict(list)
for fr, d in by.items():
    for s, items in d.items():
        ns[fr].append(len(items))
print({k: (min(v), int(statistics.median(v)), max(v)) for k, v in ns.items()})
