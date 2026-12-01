# -*- coding: utf-8 -*-
"""Compare public-edition outputs against the frozen aggregates (and, when
CAAE_RAW_ROOT is available, against raw-edition stats_ci/pooled outputs).
Usage: python code/verify_public.py DIR_WITH_PUBLIC_OUTPUTS
"""
from _root import raw, RAW_ROOT
import json
import os
import sys

TOL = 5e-4
fails = []


def cmp(a, b, path):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if k not in b:
                fails.append(path + '.' + k + ' missing in reference')
            else:
                cmp(a[k], b[k], path + '.' + k)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            fails.append(path + ' len %d != %d' % (len(a), len(b)))
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                cmp(x, y, path + '[%d]' % i)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if abs(a - b) > TOL:
            fails.append('%s %s != %s' % (path, a, b))
    elif a != b:
        fails.append('%s %r != %r' % (path, a, b))


def load(p):
    return json.load(open(p, encoding='utf-8'))


V = sys.argv[1] if len(sys.argv) > 1 else '.'
V = V.rstrip('/') + '/'
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 'data', 'aggregate') + os.sep
PILOT = os.path.join(os.environ.get('CAAE_RAW_ROOT', ''), 'pilot') + os.sep

t2pub = load(V + 'table2_strata_20261005_majority.json')
t2ref = load(A + 'table2_strata_20261005_majority.json')
for k in ('coverage', 'frames', 'judge_drift_cert_vs_mass'):
    cmp(t2pub[k], t2ref[k], 'table2.' + k)
cmp({k: t2pub['gold'][k] for k in ('total', 'pos', 'prev', 'ob_n', 'ob_prev', 'eg_n', 'eg_prev')},
    {k: t2ref['gold'][k] for k in ('total', 'pos', 'prev', 'ob_n', 'ob_prev', 'eg_n', 'eg_prev')},
    'table2.gold')
for k in ('cross_frame_duplicate_pairs', 'ob_pairs_absent_from_mass_runs',
          'ob_uncovered_by_system', 'population_risk_pairs_judged',
          'population_consensus_positive_rate', 'tiebreak_r2_sensitivity'):
    cmp(t2pub['design'][k], t2ref['design'][k], 'table2.design.' + k)

cmp(load(V + 'criterion_ci_20261009.json'), load(A + 'criterion_ci_20261009.json'), 'criterion_ci')
cmp(load(V + 'recompute_20261111.json'), load(A + 'recompute_20261111.json'), 'recompute')
if os.path.exists(PILOT + 'stats_ci.json'):
    cmp(load(V + 'stats_ci.json'), load(PILOT + 'stats_ci.json'), 'stats_ci')
    cmp(load(V + 'pooled_mcnemar.json'), load(PILOT + 'pooled_mcnemar.json'), 'pooled')
else:
    print('note: raw-reference check for stats_ci/pooled skipped (CAAE_RAW_ROOT not set)')

print('FAILS:', len(fails))
for f in fails[:40]:
    print(' ', f)