"""search_v1 G0 analysis (preregistration docs/plans/prereg_vnext_search_v1_g0_2026-12-08.md). CPU only.

usage: python g0_analyse.py <run_dir> <out_json>      (run_dir holds cells_POLICY, cells_PLANNER, cells_SPIN;
                                                        KERNEL_BEFORE.txt / KERNEL_AFTER.txt sit in run_dir's parent)
       python g0_analyse.py --selftest                 (synthetic checks of the statistics and the verdict; no data)
All thresholds, the eta grid, k_s, gamma, the bootstrap seed and B are fixed here and in the preregistration.
Settlement event (the only one that can carry a GO): the first alive step with judge_sighted and judge_distance <=
DET_RANGE_M. The any-range sighting is reported descriptively only (pre-run review r1, P1-2).
"""
import json, math, sys
from pathlib import Path
import numpy as np

ARMS = ('POLICY', 'PLANNER', 'SPIN')
CELLS = (0, 1, 2, 3)
NAMES = ("crash", "contact", "out_of_bounds", "success", "safe_miss", "timeout", "final_reached", "target_collision")
ETA_GRID = (0.25, 0.5, 1.0, 2.0, 4.0)
K_S, GAMMA = 2.0, 0.99
B, SEED = 2000, 20261208                           # every bootstrap uses this seed
AUC_MIN, AUC_LO_MIN = 0.70, 0.60                   # C2 (non-SCAN at-risk steps)
RHO_RULED_OUT, RULED_OUT_SHARE_MAX, T_BELIEF0 = 0.1, 0.5, 100        # C3 (t >= 10 s)
MIN_NEVER = 30                                      # C3 needs >= 30 never-detected POLICY episodes
PC_B_MIN_N = 30                                     # C3 positive control b: >= 30 cases, median rho < RHO_RULED_OUT
DET_RANGE_M = 10.0                                  # BeliefConfig.det_range_m
TIME_BIN = 100                                      # descriptive time-stratified AUC: 10 s bins
CONSIST_TOL, CELL_ERR_TOL = 1e-6, 0.5 + 1e-4


def auc(score, label):
    """Mann-Whitney AUC, ties counted 1/2 (average ranks)."""
    score, label = np.asarray(score, float), np.asarray(label, bool)
    n1, n0 = int(label.sum()), int((~label).sum())
    if n1 == 0 or n0 == 0:
        return float('nan')
    _, inv, cnt = np.unique(score, return_inverse=True, return_counts=True)
    avg = np.cumsum(cnt) - (cnt - 1) / 2.0                # average 1-based rank of each distinct value
    r = avg[inv]
    return float((r[label].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def survival_return(m, pay, settle_t, alive, k_s=K_S, gamma=GAMMA):
    """search_v1 on one episode. m [T] in [0,1]; pay [T] bool (False on SCAN steps: S updates, pays 0);
    settle_t = settlement step or None; alive [T]. The settlement pays k_s * S_{t-1} on any step, SCAN included.
    Returns dict: G, G_gamma, harvest (paid before settlement), settle_pay, forfeit (SCAN steps before settlement),
    S_end, trace [T] (S after each step, NaN after the end)."""
    S, harvest, settle_pay, forfeit, Gg = 1.0, 0.0, 0.0, 0.0, 0.0
    trace = np.full(len(m), np.nan)
    for t in range(len(m)):
        if not alive[t]:
            break
        if settle_t is not None and t == settle_t:
            settle_pay = k_s * S
            Gg += gamma ** t * settle_pay
            S = 0.0
            trace[t] = S
            break
        x = k_s * S * m[t]
        if pay[t]:
            harvest += x; Gg += gamma ** t * x
        else:
            forfeit += x
        S = S * (1.0 - m[t])
        trace[t] = S
    return dict(G=harvest + settle_pay, G_gamma=Gg, harvest=harvest, settle_pay=settle_pay, forfeit=forfeit,
                S_end=S, trace=trace)


def first(mask):
    idx = np.flatnonzero(mask)
    return int(idx[0]) if len(idx) else None


def load_arm(run, arm):
    eps = []
    for c in CELLS:
        d = run / ('cells_' + arm) / ('%s_%d' % (arm, c))
        res = json.loads((d / 'RESULT.json').read_text())
        pe = res['per_env']
        tel = np.load(d / 'telemetry.npz')
        z = np.load(d / 'G0_REC.npz')
        keys = [str(k) for k in z['keys']]
        rec = {k: z['rec'][:, :, i] for i, k in enumerate(keys)}
        T, N = tel['alive'].shape
        if rec['alive'].shape != (T, N):
            raise RuntimeError('VOID: recorder/telemetry step mismatch %s %s' % (arm, c))
        for e in range(N):
            if pe['prior_route_excluded'][e]:
                continue
            alive = tel['alive'][:, e].astype(bool)
            sighted = tel['judge_sighted'][:, e].astype(bool) & alive
            eps.append(dict(cell=c, env=e, outcome=NAMES[pe['outcome'][e]] if pe['outcome'][e] < len(NAMES) else 'other',
                            t_first_det=pe['t_first_det'][e], alive=alive,
                            rec_alive=rec['alive'][:, e] > 0.5,
                            det=(rec['det_valid'][:, e] > 0.5) & alive, sighted=sighted,
                            sighted_near=sighted & (tel['judge_distance'][:, e] <= DET_RANGE_M),
                            scan=tel['d_scan'][:, e].astype(bool), mro=rec['mass_ruled_out'][:, e].astype(float),
                            haz=rec['hazard_pre'][:, e].astype(float), seen_cells=rec['seen_cells'][:, e],
                            n_region=rec['n_region'][:, e], mass_local=rec['mass_local'][:, e].astype(float),
                            n_local=rec['n_local'][:, e], mass_above=rec['mass_above_gt'][:, e],
                            entropy=rec['entropy'][:, e], gt_in=rec['gt_in_grid'][:, e] > 0.5,
                            seen_gt=rec['seen_gt'][:, e] > 0.5, cell_err=rec['cell_err_m'][:, e],
                            speed=np.linalg.norm(tel['command_applied'][:, e, :2], axis=-1)))
    return eps


def integrity(arms):
    """VOID checks: alive equality, hazard_pre == mass_ruled_out on alive non-detection steps, GT cell index."""
    out = {}
    for arm, eps in arms.items():
        n_cmp, max_diff, alive_bad, cell_bad, n_in = 0, 0.0, 0, 0, 0
        for ep in eps:
            alive_bad += int((ep['alive'] != ep['rec_alive']).sum())
            m = ep['alive'] & ~ep['det']
            n_cmp += int(m.sum())
            if m.any():
                max_diff = max(max_diff, float(np.abs(ep['haz'][m] - ep['mro'][m]).max()))
            g = ep['alive'] & ep['gt_in']
            n_in += int(g.sum())
            cell_bad += int((ep['cell_err'][g] > CELL_ERR_TOL).sum())
        out[arm] = dict(alive_mismatch=alive_bad, hazard_vs_mro_compared=n_cmp, hazard_vs_mro_max_abs=max_diff,
                        gt_in_grid_steps=n_in, gt_cell_err_bad=cell_bad,
                        ok=alive_bad == 0 and n_cmp > 0 and max_diff <= CONSIST_TOL and n_in > 0 and cell_bad == 0)
    return out


def at_risk(ep, phase='all'):
    """(steps, event step or None): alive steps up to and including the first detection, restricted to SCAN steps
    (phase 'scan'), non-SCAN steps (phase 'paid') or none ('all'). The event counts only if its step is kept."""
    T = len(ep['alive'])
    td = first(ep['det'])
    end = (td + 1) if td is not None else int(ep['alive'].sum())
    steps = np.arange(min(end, T))
    steps = steps[ep['alive'][steps]]
    if phase == 'scan':
        steps = steps[ep['scan'][steps]]
    elif phase == 'paid':
        steps = steps[~ep['scan'][steps]]
    ev = td if (td is not None and td in set(steps.tolist())) else None
    return steps, ev


def calibration(eps, phase):
    O, E = 0, 0.0
    for ep in eps:
        steps, ev = at_risk(ep, phase)
        E += float(ep['haz'][steps].sum())
        O += int(ev is not None)
    eta = O / E if E > 0 else float('nan')
    sel = min(ETA_GRID, key=lambda g: abs(math.log2(g) - math.log2(eta))) if eta > 0 else None
    return dict(phase=phase, observed_events=O, expected_events=E, eta_star=eta, eta_selected=sel,
                in_range=bool(eta == eta and ETA_GRID[0] <= eta <= ETA_GRID[-1]))


def c1_calibration(eps):
    """eta for G1 comes from the paid (non-SCAN) at-risk steps: search_v1 pays nothing on SCAN steps."""
    c = calibration(eps, 'paid')
    c['all_steps'] = calibration(eps, 'all')
    c['scan_steps'] = calibration(eps, 'scan')
    return c


def pooled_steps(eps, idx, phase='paid'):
    sc, sc_u, lab, tt = [], [], [], []
    for k in idx:
        ep = eps[k]
        steps, ev = at_risk(ep, phase)
        sc.append(ep['haz'][steps]); sc_u.append(0.85 * ep['seen_cells'][steps] / ep['n_region'][steps])
        lab.append(steps == ev if ev is not None else np.zeros(len(steps), bool)); tt.append(steps)
    return np.concatenate(sc), np.concatenate(sc_u), np.concatenate(lab), np.concatenate(tt)


def stratified_auc(score, label, t):
    """Event-weighted mean of the AUC within 10 s time bins (bins with both classes)."""
    num, den = 0.0, 0
    for b in np.unique(t // TIME_BIN):
        m = (t // TIME_BIN) == b
        a = auc(score[m], label[m])
        if a == a:
            w = int(label[m].sum()); num += w * a; den += w
    return num / den if den else float('nan')


def c2_discrimination(eps):
    idx = np.arange(len(eps))
    s, su, lab, t = pooled_steps(eps, idx, 'paid')
    a = auc(s, lab)
    rng = np.random.default_rng(SEED)
    boots = []
    for _ in range(B):
        bs, _, bl, _ = pooled_steps(eps, rng.integers(0, len(eps), len(eps)), 'paid')
        boots.append(auc(bs, bl))
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    s_all, _, lab_all, _ = pooled_steps(eps, idx, 'all')
    return dict(auc=a, auc_ci95=[float(lo), float(hi)], events=int(lab.sum()), steps=int(len(lab)),
                auc_uniform_coverage=auc(su, lab), auc_time_only=auc(-t.astype(float), lab),
                auc_time_stratified=stratified_auc(s, lab, t),
                auc_time_stratified_uniform_coverage=stratified_auc(su, lab, t),
                auc_all_steps=auc(s_all, lab_all), events_all_steps=int(lab_all.sum()),
                pass_=bool(a >= AUC_MIN and lo >= AUC_LO_MIN))


def rho(ep):
    return ep['mass_local'] / np.maximum(ep['n_local'] / ep['n_region'], 1e-12)


def rho_after_two_misses(eps):
    """rho on the step after two consecutive at-risk steps whose GT cell was seen without a detection."""
    out = []
    for ep in eps:
        steps, _ = at_risk(ep)
        miss = np.zeros(len(ep['alive']), bool)
        miss[steps] = ep['seen_gt'][steps] & ~ep['det'][steps]
        nxt = np.flatnonzero(miss[1:] & miss[:-1]) + 2
        nxt = nxt[nxt < len(ep['alive'])]
        nxt = nxt[ep['alive'][nxt] & ep['gt_in'][nxt]]
        out.extend(rho(ep)[nxt].tolist())
    return out


def c3_belief(eps, pc_b_eps):
    never = [ep for ep in eps if ep['outcome'] == 'timeout' and ep['t_first_det'] is None]
    shares, rho_med = [], []
    for ep in never:
        m = ep['alive'].copy(); m[:T_BELIEF0] = False
        m &= ep['gt_in']
        if m.sum() == 0:
            continue
        r = rho(ep)[m]
        shares.append(float((r < RHO_RULED_OUT).mean())); rho_med.append(float(np.median(r)))
    r0 = np.array([rho(ep)[0] for ep in eps if ep['alive'][0] and ep['gt_in'][0]])
    pc_a = float(((r0 >= 0.8) & (r0 <= 1.25)).mean()) if len(r0) else float('nan')
    after = rho_after_two_misses(pc_b_eps)
    pc_b_med = float(np.median(after)) if after else float('nan')
    pc_b = len(after) >= PC_B_MIN_N and pc_b_med < RHO_RULED_OUT
    med_share = float(np.median(shares)) if shares else float('nan')
    tested = len(shares) >= MIN_NEVER and pc_a >= 0.95 and pc_b
    return dict(never_detected=len(never), with_belief_steps=len(shares), ruled_out_share_median=med_share,
                ruled_out_share_q=[float(x) for x in np.percentile(shares, [25, 75])] if shares else None,
                rho_median_of_medians=float(np.median(rho_med)) if rho_med else None,
                pc_a_step0_share_in_0p8_1p25=pc_a, pc_a_n=int(len(r0)), pc_a_pass=bool(pc_a >= 0.95),
                pc_b_n=len(after), pc_b_rho_median=pc_b_med, pc_b_pass=bool(pc_b),
                tested=bool(tested), pass_=bool(tested and med_share <= RULED_OUT_SHARE_MAX))


def returns(eps, eta, settle='det_range'):
    out = []
    for ep in eps:
        m = np.clip(eta * ep['mro'], 0.0, 1.0)
        ts = first(ep['sighted_near'] if settle == 'det_range' else ep['sighted'])
        r = survival_return(m, ~ep['scan'], ts, ep['alive'])
        cf = survival_return(m, ~ep['scan'], None, ep['alive'])          # no settlement: harvest only
        r.update(key=(ep['cell'], ep['env']), settled=ts is not None, t_settle=ts,
                 settle_on_scan=bool(ts is not None and ep['scan'][ts]), m=m, pay=~ep['scan'], alive=ep['alive'],
                 S_noSettle_end=cf['S_end'], trace_noSettle=cf['trace'], end=int(ep['alive'].sum()))
        out.append(r)
    return out


def paired_boot(d):
    d = np.asarray(d, float)
    rng = np.random.default_rng(SEED)
    bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(B)]
    return float(d.mean()), [float(x) for x in np.percentile(bs, [2.5, 97.5])]


def common_window_harvest(rp, rs):
    """Harvest of each arm over the steps where both are alive and neither has settled (its own S, paid steps)."""
    w = min(rp['end'], rs['end'], rp['t_settle'] if rp['settled'] else 10 ** 9, rs['t_settle'] if rs['settled'] else 10 ** 9)
    out = []
    for r in (rp, rs):
        S, h = 1.0, 0.0
        for t in range(w):
            if r['pay'][t]:
                h += K_S * S * r['m'][t]
            S *= 1.0 - r['m'][t]
        out.append(h)
    return out[0], out[1], w


def c4_known_bad(arms, eta):
    """Ground-truth precondition, then the reward's total and shaping-only rankings (PLANNER minus SPIN, paired)."""
    R = {arm: {r['key']: r for r in returns(arms[arm], eta)} for arm in ('PLANNER', 'SPIN')}
    keys = sorted(set(R['PLANNER']) & set(R['SPIN']))
    P, S = [R['PLANNER'][k] for k in keys], [R['SPIN'][k] for k in keys]
    def disc_settle(r):
        return GAMMA ** r['t_settle'] if r['settled'] else 0.0
    gt = [disc_settle(p) - disc_settle(s) for p, s in zip(P, S)]
    gt_d, gt_ci = paired_boot(gt)
    by60_d, by60_ci = paired_boot([int(p['settled']) - int(s['settled']) for p, s in zip(P, S)])
    informative = gt_ci[0] > 0 and by60_ci[0] > 0          # earlier AND at least as often (review r2)
    dG, ciG = paired_boot([p['G'] - s['G'] for p, s in zip(P, S)])
    dGg, ciGg = paired_boot([p['G_gamma'] - s['G_gamma'] for p, s in zip(P, S)])
    cw = [common_window_harvest(p, s) for p, s in zip(P, S)]
    dH, ciH = paired_boot([a - b for a, b, _ in cw])
    same_scan = sum(1 for p, s in zip(P, S) if p['settled'] and s['settled'] and p['t_settle'] == s['t_settle']
                    and p['settle_on_scan'])
    total_ok = ciG[0] > 0 and ciGg[0] > 0
    shaping_ok = ciH[0] > 0
    status = ('NOT_INFORMATIVE' if not informative else 'PASS' if (total_ok and shaping_ok) else 'FAIL')
    brk = {arm: dict(mean_G=float(np.mean([r['G'] for r in X])), mean_G_gamma=float(np.mean([r['G_gamma'] for r in X])),
                     mean_harvest=float(np.mean([r['harvest'] for r in X])),
                     mean_settle_pay=float(np.mean([r['settle_pay'] for r in X])),
                     mean_forfeit=float(np.mean([r['forfeit'] for r in X])),
                     settled=sum(r['settled'] for r in X), settled_on_scan=sum(r['settle_on_scan'] for r in X))
           for arm, X in (('PLANNER', P), ('SPIN', S))}
    return dict(pairs=len(keys), gt_discounted_settle_diff=gt_d, gt_discounted_settle_ci95=gt_ci,
                gt_settled_by_60s_diff=by60_d, gt_settled_by_60s_ci95=by60_ci, informative=bool(informative),
                diff_G=dG, diff_G_ci95=ciG, diff_G_gamma=dGg, diff_G_gamma_ci95=ciGg,
                diff_common_window_harvest=dH, diff_common_window_harvest_ci95=ciH,
                common_window_zero_length=sum(1 for _, _, w in cw if w == 0),
                pairs_settled_same_scan_step=same_scan, breakdown=brk,
                total_ok=bool(total_ok), shaping_ok=bool(shaping_ok), status=status, pass_=status == 'PASS')


def harvest(eps, eta, settle):
    rs = returns(eps, eta, settle)
    uns = [1.0 - r['S_end'] for r in rs if not r['settled']]
    cf = {}
    for sec in (10, 30, 60):
        t = sec * 10 - 1
        v = [1.0 - r['trace_noSettle'][t] for r in rs if t < len(r['trace_noSettle']) and not np.isnan(r['trace_noSettle'][t])]
        cf[str(sec)] = float(np.mean(v)) if v else None
    return dict(unsettled=len(uns), unsettled_mean_1_minus_S=float(np.mean(uns)) if uns else None,
                no_settle_mean_1_minus_S_at_s=cf)


def describe(eps, eta, settle):
    rs = returns(eps, eta, settle)
    oc = {}
    for ep in eps:
        oc[ep['outcome']] = oc.get(ep['outcome'], 0) + 1
    never = [i for i, ep in enumerate(eps) if ep['outcome'] == 'timeout' and ep['t_first_det'] is None]
    never_uns = [i for i in never if not rs[i]['settled']]
    S_end = [rs[i]['S_end'] for i in never_uns]
    S_at = {}
    for sec in (10, 30, 60):
        t = sec * 10 - 1
        S_at[str(sec)] = [float(rs[i]['trace'][t]) for i in never_uns if t < len(rs[i]['trace']) and not np.isnan(rs[i]['trace'][t])]
    first_det = [at_risk(ep)[1] for ep in eps]
    fd_no_full = sum(1 for ep, td in zip(eps, first_det) if td is not None and not ep['sighted'][td])
    pre = np.concatenate([ep['speed'][: (r['end'] if r['t_settle'] is None else r['t_settle'])] for ep, r in zip(eps, rs)])
    return dict(settle=settle, episodes=len(eps), outcomes=oc, detected=sum(td is not None for td in first_det),
                first_detection_on_scan=sum(1 for ep, td in zip(eps, first_det) if td is not None and ep['scan'][td]),
                sighted_any=sum(bool(ep['sighted'].any()) for ep in eps),
                sighted_near=sum(bool(ep['sighted_near'].any()) for ep in eps),
                settled=sum(r['settled'] for r in rs), settled_on_scan=sum(r['settle_on_scan'] for r in rs),
                never_detected_timeouts=len(never), never_detected_settled=len(never) - len(never_uns),
                never_detected_sighted_any=sum(bool(eps[i]['sighted'].any()) for i in never),
                never_keys=[[eps[i]['cell'], eps[i]['env']] for i in never],
                first_detection_without_full_frame_sighting=fd_no_full,
                median_first_det_s=float(np.median([td for td in first_det if td is not None])) / 10.0 if any(td is not None for td in first_det) else None,
                mean_G=float(np.mean([r['G'] for r in rs])), mean_G_gamma=float(np.mean([r['G_gamma'] for r in rs])),
                S_end_never_unsettled_median=float(np.median(S_end)) if S_end else None,
                S_end_never_unsettled_q=[float(x) for x in np.percentile(S_end, [25, 75])] if S_end else None,
                S_never_unsettled_median_at_s={k: (float(np.median(v)) if v else None) for k, v in S_at.items()},
                presettle_stationary_share=float((pre < 0.2).mean()) if len(pre) else None)


def verdict(integ, c1, c2, c3, c4, parity_ok, kernel_ok):
    """(verdict, reasons). Order: VOID, STOP_BELIEF, GO_CONDITIONAL, HOLD."""
    if not (parity_ok and kernel_ok and all(v['ok'] for v in integ.values())):
        return 'G0_VOID', ['validity']
    if c3['tested'] and not c3['pass_']:
        return 'G0_STOP_BELIEF', ['C3']
    reasons = []
    if not c1['in_range']:
        reasons.append('C1 eta* out of range')
    if not c2['pass_']:
        reasons.append('C2')
    if not c3['tested']:
        reasons.append('C3 not tested (count or positive control)')
    if c4['status'] == 'NOT_INFORMATIVE':
        reasons.append('C4 not informative: known-bad control not bad on ground truth')
    elif c4['status'] != 'PASS':
        reasons.append('C4 failed (total %s, shaping %s)' % (c4['total_ok'], c4['shaping_ok']))
    if not reasons:
        return 'G0_GO_CONDITIONAL', []                # GO only after the independent results review
    return 'G0_HOLD', reasons


def selftest():
    # AUC: perfect, inverted, ties
    assert auc([0, 1], [0, 1]) == 1.0 and auc([1, 0], [0, 1]) == 0.0 and auc([1, 1], [0, 1]) == 0.5
    m = np.array([0.2, 0.5, 0.1, 0.3]); alive = np.ones(4, bool); pay = np.ones(4, bool)
    r = survival_return(m, pay, 2, alive)                     # settled, no SCAN: exactly k_s
    assert abs(r['G'] - K_S) < 1e-12 and r['S_end'] == 0.0 and r['forfeit'] == 0.0
    r = survival_return(m, pay, None, alive)                  # unsettled: k_s (1 - S_T)
    assert abs(r['G'] - K_S * (1 - np.prod(1 - m))) < 1e-12 and abs(r['S_end'] - np.prod(1 - m)) < 1e-12
    r2 = survival_return(m, np.array([False, False, True, True]), 3, alive)   # two SCAN steps, then settle
    assert abs(r2['G'] + r2['forfeit'] - K_S) < 1e-12 and r2['forfeit'] > 0 and r2['G'] < K_S
    r3 = survival_return(m, np.array([True, False, False, True]), 2, alive)   # settlement on a SCAN step still pays
    assert r3['settle_pay'] > 0
    # rho: uniform -> 1; neighbourhood emptied -> ruled out
    ep = dict(mass_local=np.array([9 / 1600, 0.0]), n_local=np.array([9, 9]), n_region=np.array([1600, 1600]))
    rr = rho(ep)
    assert abs(rr[0] - 1.0) < 1e-12 and rr[1] < RHO_RULED_OUT
    # calibration by phase: paid steps only
    ep = dict(alive=np.ones(5, bool), det=np.array([0, 0, 1, 0, 0], bool), haz=np.array([0.2, 0.3, 0.5, 9, 9]),
              scan=np.array([1, 0, 0, 0, 0], bool))
    assert abs(calibration([ep], 'all')['eta_star'] - 1.0) < 1e-12
    assert abs(calibration([ep], 'paid')['eta_star'] - 1.0 / 0.8) < 1e-12
    assert calibration([ep], 'scan')['observed_events'] == 0
    # common-window harvest stops at the earlier settlement
    rp = dict(end=4, settled=True, t_settle=1, pay=pay, m=m)
    rs_ = dict(end=4, settled=False, t_settle=None, pay=pay, m=m)
    hp, hs, w = common_window_harvest(rp, rs_)
    assert w == 1 and abs(hp - K_S * 0.2) < 1e-12 and abs(hs - hp) < 1e-12
    # C4 precondition: PLANNER settles earlier but SPIN settles more often -> not informative
    def ep_(settle_t, end=50):
        a = np.zeros(end + 10, bool); a[:end] = True
        sn = np.zeros(end + 10, bool)
        if settle_t is not None:
            sn[settle_t] = True
        z = np.zeros(end + 10)
        return dict(cell=0, env=0, alive=a, sighted=sn, sighted_near=sn, scan=np.zeros(end + 10, bool), mro=z + 0.01)
    arms_x = {'PLANNER': [dict(ep_(0 if k % 5 else None), env=k) for k in range(100)],   # 80 % at step 0
              'SPIN': [dict(ep_(40), env=k) for k in range(100)]}                        # 100 % at step 40
    cx = c4_known_bad(arms_x, 1.0)
    assert cx['gt_discounted_settle_ci95'][0] > 0 and cx['gt_settled_by_60s_ci95'][1] < 0
    assert cx['status'] == 'NOT_INFORMATIVE'
    arms_y = {'PLANNER': [dict(ep_(5), env=k) for k in range(40)],
              'SPIN': [dict(ep_(None if k % 2 else 30), env=k) for k in range(40)]}
    assert c4_known_bad(arms_y, 1.0)['informative']
    # verdict order
    ok_integ = {'A': {'ok': True}}
    c1 = dict(in_range=True); c2 = dict(pass_=True); c3 = dict(tested=True, pass_=True)
    c4 = dict(status='PASS', total_ok=True, shaping_ok=True)
    assert verdict(ok_integ, c1, c2, c3, c4, True, True)[0] == 'G0_GO_CONDITIONAL'
    assert verdict({'A': {'ok': False}}, c1, c2, c3, c4, True, True)[0] == 'G0_VOID'
    assert verdict(ok_integ, c1, c2, c3, c4, False, True)[0] == 'G0_VOID'
    assert verdict(ok_integ, c1, c2, dict(tested=True, pass_=False), c4, True, True)[0] == 'G0_STOP_BELIEF'
    assert verdict(ok_integ, c1, c2, dict(tested=False, pass_=False), c4, True, True)[0] == 'G0_HOLD'
    assert verdict(ok_integ, c1, c2, c3, dict(c4, status='NOT_INFORMATIVE'), True, True)[0] == 'G0_HOLD'
    assert verdict(ok_integ, dict(in_range=False), c2, c3, c4, True, True)[0] == 'G0_HOLD'
    print('SELFTEST OK')


def main():
    if sys.argv[1] == '--selftest':
        selftest(); return 0
    run, out = Path(sys.argv[1]), Path(sys.argv[2])
    selftest()
    summ = json.loads((run / 'G0_RUN_SUMMARY.json').read_text())
    parity_ok = all(c.get('parity_per_env_equal') and c.get('parity_observation_digest_equal')
                    for c in summ['cells'] if c['arm'] == 'POLICY') and len(summ['cells']) == 12
    kb = (run.parent / 'KERNEL_BEFORE.txt').read_text().split()[0].split('=')[1]
    ka = (run.parent / 'KERNEL_AFTER.txt').read_text().split()[0].split('=')[1]
    kernel_ok = kb == ka
    if not (parity_ok and kernel_ok):
        report = dict(verdict='G0_VOID', reasons=['validity: parity %s, kernel %s %s, cells %d'
                                                  % (parity_ok, kb, ka, len(summ['cells']))])
        out.write_text(json.dumps(report, indent=1))
        print(json.dumps(report))
        return 0
    arms = {a: load_arm(run, a) for a in ARMS}
    integ = integrity(arms)
    c1 = c1_calibration(arms['POLICY'])
    eta = c1['eta_selected'] if c1['eta_selected'] is not None else 1.0       # analysis eta (1.0 if undefined)
    c2 = c2_discrimination(arms['POLICY'])
    c3 = c3_belief(arms['POLICY'], [ep for a in ARMS for ep in arms[a]])
    c4 = c4_known_bad(arms, eta)
    v, reasons = verdict(integ, c1, c2, c3, c4, parity_ok, kernel_ok)
    report = dict(verdict=v, reasons=reasons, settle='det_range', eta_used=eta,
                  eta_for_G1=eta if c1['in_range'] else None, parity_ok=parity_ok,
                  kernel_ok=kernel_ok, kernel_before=kb, kernel_after=ka, integrity=integ,
                  C1_calibration=c1, C2_discrimination=c2, C3_belief=c3, C4_known_bad=c4,
                  calibration_by_arm={a: c1_calibration(arms[a]) for a in ARMS},
                  harvest={a: {sv: harvest(arms[a], eta, sv) for sv in ('det_range', 'any_range')} for a in ARMS},
                  describe={a: {sv: describe(arms[a], eta, sv) for sv in ('det_range', 'any_range')} for a in ARMS},
                  constants=dict(eta_grid=ETA_GRID, k_s=K_S, gamma=GAMMA, B=B, seed=SEED, auc_min=AUC_MIN,
                                 auc_lo_min=AUC_LO_MIN, rho_ruled_out=RHO_RULED_OUT,
                                 ruled_out_share_max=RULED_OUT_SHARE_MAX, t_belief0=T_BELIEF0, min_never=MIN_NEVER,
                                 pc_b_min_n=PC_B_MIN_N, det_range_m=DET_RANGE_M, time_bin=TIME_BIN))
    out.write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(dict(verdict=v, reasons=reasons, eta=c1['eta_star'], eta_sel=eta, C2=c2['auc'],
                          C3=c3['ruled_out_share_median'], C4=c4['status']), default=str))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
