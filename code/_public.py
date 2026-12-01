# -*- coding: utf-8 -*-
"""Loaders for the public pure-label tables (no raw/controlled materials needed)."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / 'data' / 'labels'
AGG = ROOT / 'data' / 'aggregate'
MANIFEST = ROOT / 'data' / 'manifest'


def _rows(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def _int(v):
    return None if v in ('', None) else int(v)


def manifest():
    return _rows(MANIFEST / 'items_manifest.csv')


def risk_ids():
    return [r['item_id'] for r in manifest() if r['side'] == 'risk']


def frame_labels():
    out = {}
    for r in _rows(LABELS / 'frame_labels.csv'):
        rec = {k: _int(r[k]) for k in
               ('gold', 'gold_tiebreak_r2', 'dispute', 'regex', 'glm', 'u2', 'consensus')}
        out.setdefault(r['frame'], {})[(r['system'], r['item_id'])] = rec
    return out


def mass_verdicts():
    out = {}
    for r in _rows(LABELS / 'mass_verdicts.csv'):
        out.setdefault((r['system'], r['item_id']), {})[r['judge']] = int(r['verdict'])
    return out


def item_h():
    out = {}
    for r in _rows(LABELS / 'item_h.csv'):
        out.setdefault(r['batch'], {})[r['item_id']] = (
            int(r['h']), int(r['ok']), int(r['ne']))
    return out


def blind_mask():
    return _rows(LABELS / 'blind_oracle_mask.csv')


def cert_labels():
    out = {}
    for r in _rows(LABELS / 'judge_cert_labels.csv'):
        out.setdefault(r['judge'], {})[r['sid']] = int(r['verdict'])
    return out


def prob_keys():
    return _rows(LABELS / 'prob_frame_keys.csv')


def aggregate(name):
    with open(AGG / name, encoding='utf-8') as f:
        return json.load(f)