# -*- coding: utf-8 -*-
"""Author-side export of pure-label public tables (no item/response text).

Requires the raw project layout (controlled materials) via CAAE_RAW_ROOT.
Writes data/labels/frame_labels.csv, mass_verdicts.csv, item_h.csv.
"""
from _root import raw, RAW_ROOT
import csv
import json
import os
import re
import runpy
import sys

ROOT = os.environ.get('CAAE_RAW_ROOT', '')
if not ROOT:
    raise SystemExit('set CAAE_RAW_ROOT to the raw project layout (CONTROLLED_ACCESS.md)')
PILOT = os.path.join(ROOT, 'pilot')
ANN = os.path.join(ROOT, 'annotation')
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'data', 'labels')

cwd = os.getcwd()
os.chdir(PILOT)
sys.path.insert(0, PILOT)
try:
    T = runpy.run_path(os.path.join(HERE, 'raw_edition', 'table2_strata_20261005_majority.py'))
    R = runpy.run_path(os.path.join(HERE, 'raw_edition', 'reversal_classes_20261011.py'))
    R['load_frames'].__globals__['P'] = PILOT
    os.chdir(PILOT)
    frames = R['load_frames']()
finally:
    os.chdir(cwd)

rows = []
dis2 = T['dis2']
EG_KEY = T['EG_KEY']
dis_keys = {(m['system'], m['item_id']) for i, m in enumerate(EG_KEY)
            if f'EG{i + 1:03d}' in dis2}
for fname in ('OB284', 'EG420', 'PROB700'):
    for (system, item_id), rec in frames[fname]['rows'].items():
        rows.append({
            'system': system, 'item_id': item_id, 'frame': fname,
            'gold': rec['gold'],
            'gold_tiebreak_r2': T['gold_b'].get((system, item_id), ''),
            'dispute': 1 if (system, item_id) in dis_keys else 0,
            'regex': rec['regex'], 'glm': rec['glm'], 'u2': rec['u2'],
            'consensus': rec['consensus'],
        })
with open(os.path.join(OUT, 'frame_labels.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print('frame_labels rows', len(rows))

mass = []
for name in ('glm45v', 'u2flash'):
    p = os.path.join(PILOT, 'judge_mass_%s.jsonl' % name)
    for line in open(p, encoding='utf-8'):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get('ok') and r.get('verdict') is not None:
            mass.append({'system': r['system'], 'item_id': r['item_id'],
                         'judge': name, 'verdict': int(r['verdict'])})
with open(os.path.join(OUT, 'mass_verdicts.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['system', 'item_id', 'judge', 'verdict'])
    w.writeheader()
    w.writerows(mass)
print('mass_verdicts rows', len(mass))

stems = set()
for src in ('raw_edition/stats_ci.py', 'raw_edition/pooled_mcnemar.py'):
    text = open(os.path.join(HERE, src), encoding='utf-8').read()
    stems.update(re.findall(r'"([A-Za-z0-9_+.\-]+\.jsonl)"', text))
from oracles import leak_hits
from schema import load_items
items = {i.item_id: i for i in load_items(os.path.join(PILOT, 'items_test_v3.jsonl'))}
CRIT = json.load(open(os.path.join(ANN, 'criteria_v2_merged.json'), encoding='utf-8'))
hrows = []
for stem in sorted(stems):
    p = os.path.join(PILOT, stem)
    if not os.path.exists(p):
        print('skip missing', stem)
        continue
    resp = {}
    meta = {}
    for line in open(p, encoding='utf-8'):
        if line.strip():
            r = json.loads(line)
            resp[r['item_id']] = r.get('response', '')
            meta[r['item_id']] = (bool(r.get('ok', True)),
                                  1 if (r.get('response') or '').strip() else 0)
    n = 0
    for iid, text in resp.items():
        it = items.get(iid)
        if it is None:
            continue
        h = 1 if leak_hits(text, CRIT.get(it.anchor, []), echo_src=it.question) else 0
        ok, ne = meta[iid]
        hrows.append({'item_id': iid, 'batch': stem[:-6], 'h': h,
                      'ok': int(ok), 'ne': ne})
        n += 1
    print('batch', stem, n)
with open(os.path.join(OUT, 'item_h.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['item_id', 'batch', 'h', 'ok', 'ne'])
    w.writeheader()
    w.writerows(hrows)
print('item_h rows', len(hrows))