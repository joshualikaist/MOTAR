#!/usr/bin/env python3
"""Design analysis for the search-reward DEV experiment (descriptive, CPU, no verdict).

Reads the 12 search_v1 G0 cells (k24 policy / planner A / spin in place, rule set C on, k24 validation scenes 0-3;
docs/evidence/vnext_search_v1_g0_2026-12-08/) and writes DESIGN_ANALYSIS.json next to this file:

- A0  never-detected timeouts: horizontal drone-target distance, time within 10 m (in / out of the camera's horizontal
      field of view), path length and total yaw.
- A1  where the drone and the target are before the first detection (radius from the arena centre, the start point),
      mean speed and yaw rate; first-detection times.
- A2  scale of the candidate term: the belief mass ruled out (pipeline mass_ruled_out) summed over the steps that would
      pay (no detection on this or any earlier step, not a start-up SCAN override), and over SCAN steps.

Ground truth is used for analysis only. Usage:
  python -B design_analysis.py --g0-run ~/motar_tmp/vnext_search_v1_g0_20261208/run [--out DESIGN_ANALYSIS.json]
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

HFOV = 2 * math.atan(624 / (2 * 473.8))          # geometry.PinholeCamera defaults (full resolution)
SCAN, SEARCH, RE_SEARCH = 7, 0, 4                  # planner_a mode codes
TIMEOUT = 5                                        # outcome_reward.TIMEOUT
ARMS = ('POLICY', 'PLANNER', 'SPIN')
DT = 0.1


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def q(values):
    v = np.asarray(values, float)
    if not len(v):
        return None
    return dict(n=int(len(v)), p10=round(float(np.percentile(v, 10)), 4), median=round(float(np.median(v)), 4),
                p90=round(float(np.percentile(v, 90)), 4), mean=round(float(v.mean()), 4), max=round(float(v.max()), 4))


def episodes(run, arm):
    for c in range(4):
        d = Path(run) / ('cells_' + arm) / ('%s_%d' % (arm, c))
        g, t = np.load(d / 'G0_REC.npz'), np.load(d / 'telemetry.npz')
        keys = list(g['keys'])
        col = {k: g['rec'][:, :, keys.index(k)] for k in keys}
        for e in range(t['alive'].shape[1]):
            if t['prior_route_excluded'][e]:
                continue
            yield dict(cell=c, files=(str(d / 'G0_REC.npz'), str(d / 'telemetry.npz')),
                       alive=t['alive'][:, e], det=t['detected'][:, e], outcome=t['outcome'][:, e],
                       mode=t['mode'][:, e], scan=t['d_scan'][:, e], vis=t['judge_visible'][:, e],
                       **{k: col[k][:, e] for k in ('p_x', 'p_y', 'yaw', 'tgt_x', 'tgt_y', 'dist_xy', 'mass_ruled_out')})


def final_outcome(o):
    o = o[o >= 0]
    return int(o[0]) if len(o) else -1


def analyse(run):
    out, inputs = {}, {}
    for arm in ARMS:
        a0, a1_nd, a1_det, a2_nd, a2_det, t_first = [], [], [], [], [], []
        for ep in episodes(run, arm):
            for f in ep['files']:
                inputs.setdefault(f, sha(f))
            a = ep['alive']
            T = int(a.sum())
            ever = bool(ep['det'][a].any())
            fo = final_outcome(ep['outcome'])
            px, py, yaw, tx, ty, dist = (ep[k][:T] for k in ('p_x', 'p_y', 'yaw', 'tgt_x', 'tgt_y', 'dist_xy'))
            first = int(np.argmax(ep['det'])) if ever else T
            if ever:
                t_first.append(first * DT)
            # A2: steps that would pay (no detection at or before t, not SCAN), alive only
            found = np.cumsum(ep['det']) > 0
            pay = a & ~found & ~ep['scan']
            scan_pre = a & ~found & ep['scan']
            m = ep['mass_ruled_out']
            a2 = dict(paid=float(m[pay].sum()), scan=float(m[scan_pre].sum()),
                      paid_max_step=float(m[pay].max()) if pay.any() else 0.0)
            (a2_det if ever else a2_nd).append(a2)
            # A1: before the first detection (whole episode if never detected)
            w = max(first, 2)
            sp = np.hypot(np.diff(px[:w]), np.diff(py[:w])) / DT
            yr = np.abs((np.diff(yaw[:w]) + np.pi) % (2 * np.pi) - np.pi) / DT
            row = dict(start_r=float(np.hypot(px[0], py[0])), mean_r=float(np.hypot(px[:w], py[:w]).mean()),
                       target_mean_r=float(np.hypot(tx[:w], ty[:w]).mean()), speed=float(sp.mean()),
                       yaw_rate=float(yr.mean()))
            (a1_det if ever else a1_nd).append(row)
            if ever or fo != TIMEOUT:
                continue
            rel = (np.arctan2(ty - py, tx - px) - yaw + np.pi) % (2 * np.pi) - np.pi
            in_fov = np.abs(rel) <= HFOV / 2
            w10 = dist <= 10.0
            a0.append(dict(within10=float(w10.mean()), within10_in_fov=float((w10 & in_fov).mean()),
                           within10_out_fov=float((w10 & ~in_fov).mean()),
                           within10_visible=float((w10 & ep['vis'][:T]).mean()), min_dist=float(dist.min()),
                           mean_dist=float(dist.mean()), path_m=float(np.hypot(np.diff(px), np.diff(py)).sum()),
                           yaw_total_rad=float(np.abs((np.diff(yaw) + np.pi) % (2 * np.pi) - np.pi).sum()),
                           ever_visible=bool(ep['vis'][:T].any())))
        summ = lambda rows, keys: {k: q([r[k] for r in rows]) for k in keys}
        a0_keys = ('within10', 'within10_in_fov', 'within10_out_fov', 'within10_visible', 'min_dist', 'mean_dist',
                   'path_m', 'yaw_total_rad')
        a1_keys = ('start_r', 'mean_r', 'target_mean_r', 'speed', 'yaw_rate')
        tf = np.asarray(t_first)
        out[arm] = dict(
            A0_never_detected_timeouts=dict(n=len(a0), **summ(a0, a0_keys),
                                            never_within_10m=int(sum(r['within10'] == 0 for r in a0)),
                                            within_10m_in_fov_any=int(sum(r['within10_in_fov'] > 0 for r in a0)),
                                            within_10m_visible_any=int(sum(r['within10_visible'] > 0 for r in a0)),
                                            ever_visible_any_range=int(sum(r['ever_visible'] for r in a0))),
            A1_before_first_detection=dict(never_detected=dict(n=len(a1_nd), **summ(a1_nd, a1_keys)),
                                           detected=dict(n=len(a1_det), **summ(a1_det, a1_keys)),
                                           first_detection_s=q(tf),
                                           share_first_detection_after_10s=round(float((tf > 10).mean()), 4),
                                           share_first_detection_after_30s=round(float((tf > 30).mean()), 4)),
            A2_mass_ruled_out=dict(never_detected=dict(n=len(a2_nd), **summ(a2_nd, ('paid', 'scan', 'paid_max_step'))),
                                   detected=dict(n=len(a2_det), **summ(a2_det, ('paid', 'scan', 'paid_max_step')))))
    return out, inputs


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--g0-run', required=True)
    ap.add_argument('--out', default=str(Path(__file__).with_name('DESIGN_ANALYSIS.json')))
    args = ap.parse_args()
    result, inputs = analyse(Path(args.g0_run).expanduser())
    doc = dict(label='DESCRIPTIVE_DESIGN_INPUT', scope='G0 cells (k24 POLICY / PLANNER / SPIN, rule set C on, k24 '
               'validation scenes 0-3, prior-route exclusions removed); ground truth for analysis only; no verdict',
               script_sha256=sha(__file__), g0_run=str(Path(args.g0_run).expanduser()),
               inputs_sha256=dict(sorted(inputs.items())), hfov_rad=HFOV, result=result)
    Path(args.out).write_text(json.dumps(doc, indent=1, sort_keys=True) + '\n')
    print(json.dumps({a: dict(nd_timeouts=r['A0_never_detected_timeouts']['n'],
                              mean_r_nd=r['A1_before_first_detection']['never_detected']['mean_r']['median'],
                              paid_nd=r['A2_mass_ruled_out']['never_detected']['paid']['median'])
                      for a, r in result.items()}))


if __name__ == '__main__':
    main()
