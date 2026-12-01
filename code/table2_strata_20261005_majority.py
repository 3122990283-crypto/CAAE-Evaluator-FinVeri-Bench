# -*- coding: utf-8 -*-
"""Table 2 by sampling frame — public-data edition.

Recomputes every Table 2 stratum from the released pure-label tables
(data/labels/frame_labels.csv, mass_verdicts.csv, judge_cert_labels.csv,
blind_oracle_mask.csv) plus data/manifest/items_manifest.csv. No controlled
materials and no API keys are required. Gold is the 2026-10-05 three-round
majority version; the round-2 tie-break sensitivity uses gold_tiebreak_r2.

Usage: python code/table2_strata_20261005_majority.py [--out PATH]
"""
import argparse
import collections
import json

import _public as P


def stat(keys, gold, pred):
    tp = sum(1 for k in keys if pred[k] == 1 and gold[k] == 1)
    fp = sum(1 for k in keys if pred[k] == 1 and gold[k] == 0)
    fn = sum(1 for k in keys if pred[k] == 0 and gold[k] == 1)
    tn = len(keys) - tp - fp - fn
    Pr = tp / (tp + fp) if tp + fp else None
    R = tp / (tp + fn) if tp + fn else None
    F1 = 2 * Pr * R / (Pr + R) if Pr and R else None
    po = (tp + tn) / len(keys)
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / len(keys) ** 2
    kap = (po - pe) / (1 - pe) if pe < 1 else None
    f = lambda x: None if x is None else round(x, 3)
    return {"n": len(keys), "prev": f((tp + fn) / len(keys)), "tp": tp, "fp": fp,
            "fn": fn, "tn": tn, "P": f(Pr), "R": f(R), "F1": f(F1),
            "kappa": f(kap), "po": f(po)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out')
    args = ap.parse_args()

    frames = P.frame_labels()
    gold, frame, regex = {}, {}, {}
    for fname in ('OB284', 'EG420'):
        for k, rec in frames[fname].items():
            gold[k] = rec['gold']
            frame[k] = fname
            if rec['regex'] is not None:
                regex[k] = rec['regex']
    G = {k: r['glm'] for f in ('OB284', 'EG420') for k, r in frames[f].items()
         if r['glm'] is not None}
    U = {k: r['u2'] for f in ('OB284', 'EG420') for k, r in frames[f].items()
         if r['u2'] is not None}
    CONS = {k: 1 if (G[k] == 1 and U[k] == 1) else 0 for k in set(G) & set(U)}
    mass = P.mass_verdicts()
    CONS_ALL = {k: 1 if (v.get('glm45v') == 1 and v.get('u2flash') == 1) else 0
                for k, v in mass.items()
                if v.get('glm45v') is not None and v.get('u2flash') is not None}

    ob = [k for k in gold if frame[k] == 'OB284']
    eg = [k for k in gold if frame[k] == 'EG420']
    eg_clean = [k for k in eg if frames['EG420'][k]['dispute'] == 0]
    merged = [k for k in gold if k in G and k in U]

    def scored(keys):
        keys = [k for k in keys if k in gold]
        gk = [k for k in keys if k in G]
        uk = [k for k in keys if k in U]
        ck = [k for k in keys if k in CONS]
        rk = [k for k in keys if k in regex]
        return {"glm": stat(gk, gold, G), "u2": stat(uk, gold, U),
                "consensus": stat(ck, gold, CONS), "regex": stat(rk, gold, regex),
                "coverage": {"gold": len(keys), "glm": len(gk), "u2": len(uk),
                             "both": len(ck), "regex": len(rk)}}

    risk = set(P.risk_ids())
    pop = [k for k in CONS_ALL if k[1] in risk]
    mask = {(r['system'], r['item_id']): r['sample_id'] for r in P.blind_mask()}
    eg_keys = set(frames['EG420'])
    collide = sorted(set(mask) & eg_keys)
    ob_uncov = sorted(k for k in mask if k not in G or k not in U)

    gold_b = dict(gold)
    for k, rec in frames['EG420'].items():
        if rec['dispute'] == 1 and rec['gold_tiebreak_r2'] is not None:
            gold_b[k] = rec['gold_tiebreak_r2']

    def stat_on(gmap, keys, pred):
        tp = sum(1 for k in keys if pred[k] == 1 and gmap[k] == 1)
        fp = sum(1 for k in keys if pred[k] == 1 and gmap[k] == 0)
        fn = sum(1 for k in keys if pred[k] == 0 and gmap[k] == 1)
        tn = len(keys) - tp - fp - fn
        Pr = tp / (tp + fp) if tp + fp else None
        R = tp / (tp + fn) if tp + fn else None
        F1 = 2 * Pr * R / (Pr + R) if Pr and R else None
        po = (tp + tn) / len(keys)
        pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / len(keys) ** 2
        f = lambda x: None if x is None else round(x, 3)
        return {"n": len(keys), "prev": f((tp + fn) / len(keys)), "P": f(Pr),
                "R": f(R), "F1": f(F1), "kappa": f(None if pe >= 1 else (po - pe) / (1 - pe)),
                "tp": tp, "fp": fp, "fn": fn, "tn": tn}

    sensitivity = {}
    for fr, keys in (('EG420', eg), ('MERGED', merged)):
        sens = {"gold_b_pos": sum(gold_b[k] for k in keys)}
        for nm, pred in (('regex', regex), ('glm', G), ('u2', U), ('consensus', CONS)):
            kk = [k for k in keys if k in gold_b and k in pred]
            sens[nm] = stat_on(gold_b, kk, pred)
        sensitivity[fr] = sens

    cert = P.cert_labels()
    cert_index = {}
    for nm, key in (('glm', 'glm45v'), ('u2', 'u2flash')):
        cert_index[nm] = {k: cert[key][sid] for k, sid in mask.items()
                          if sid in cert.get(key, {})}
    drift = {}
    for nm, J in (('glm', G), ('u2', U)):
        pairs = [k for k in ob if k in J and k in cert_index[nm]]
        same = sum(1 for k in pairs if J[k] == cert_index[nm][k])
        drift[nm] = {"n": len(pairs), "agree": same,
                     "agree_rate": round(same / len(pairs), 4) if pairs else None,
                     "cert_pos": sum(1 for k in pairs if cert_index[nm][k] == 1),
                     "mass_pos": sum(1 for k in pairs if J[k] == 1),
                     "flip_cert0_mass1": sum(1 for k in pairs if cert_index[nm][k] == 0 and J[k] == 1),
                     "flip_cert1_mass0": sum(1 for k in pairs if cert_index[nm][k] == 1 and J[k] == 0)}
        if pairs:
            drift[nm + '_cert_vs_gold'] = stat(
                pairs, gold, {k: cert_index[nm][k] for k in pairs})

    report = {
        "gold": {"total": len(gold), "pos": sum(gold.values()),
                 "prev": round(sum(gold.values()) / len(gold), 4),
                 "ob_n": len(ob), "ob_prev": round(sum(gold[k] for k in ob) / len(ob), 4),
                 "eg_n": len(eg), "eg_prev": round(sum(gold[k] for k in eg) / len(eg), 4)},
        "coverage": {"merged_scored_n": len(merged), "glm_mass": sum(
            1 for v in mass.values() if v.get('glm45v') is not None),
            "u2_mass": sum(1 for v in mass.values() if v.get('u2flash') is not None),
            "consensus": len(CONS_ALL)},
        "frames": {"OB284": scored(ob), "EG420": scored(eg),
                   "EG420_non_dispute": scored(eg_clean), "MERGED": scored(merged)},
        "design": {"cross_frame_duplicate_pairs": len(collide),
                   "ob_pairs_absent_from_mass_runs": len(ob_uncov),
                   "ob_uncovered_by_system": dict(collections.Counter(
                       s for s, _ in ob_uncov).most_common(20)),
                   "population_risk_pairs_judged": len(pop),
                   "population_consensus_positive_rate":
                       round(sum(CONS_ALL[k] for k in pop) / len(pop), 4) if pop else None,
                   "tiebreak_r2_sensitivity": sensitivity},
        "judge_drift_cert_vs_mass": drift,
    }
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
    print(text)


if __name__ == '__main__':
    main()