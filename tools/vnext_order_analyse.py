"""Analysis of the vNext Isaac scripted reward-ordering check (preregistration draft `prereg_vnext_isaac_order_v1`,
sections 6-10) on the logs of tools/vnext_order_run.py.

usage (CPU; PY = /home/fair/miniconda3/envs/aerialgym/bin/python, PYTHONNOUSERSITE=1, CUDA_VISIBLE_DEVICES=""):
  $PY -B tools/vnext_order_analyse.py --run <run folder> [--out <folder, default = the run folder>] [--dev-floors]

Reads run_config.json, every steps_<B>_<seed>.npz / episodes_<B>_<seed>.json of the plan and batches.jsonl; writes
analysis.json (everything), summary.json (label, items, validity, known-bads) and summary.txt (short table), refusing
to overwrite any of them.

What it computes (all fixed before measurement by the draft; numbers in brackets are the draft's values):
- Unit = environment (one layout, one episode: the first episode of the env). Pairs share the env index, the seed and
  the start condition (V1 checks that the layouts and per-episode draws are identical).
- Returns: the per-episode sum of the reward the task returned (r_task, the learner's reward) over the first episode.
- W / V3 wiring identity: OutcomeTracker + RewardComputer (the pinned motar_vnext/outcome_reward.py, CPU float32)
  recomputed on the logged inputs reproduce the logged outcome at every step and the return within 1e-3 in 100 % of the
  included episodes (also the per-step reward; float32 GPU vs CPU arithmetic differs by ~1e-7 per step).
- Items I1a-I6 (section 6): paired differences, bootstrap over environments, 10,000 resamples, percentile 95 % CI
  (numpy default_rng(20261201), a fresh generator per item; numpy.percentile linear), "holds" = CI lower bound > 0 plus
  the item's extra conditions; coverage floors (V5); I5 over every episode of every behaviour; I6 bound
  sum(approach) <= B + 1e-3 with B = k_a (max(d_prev at the first FINAL step, d*) - min over FINAL steps of
  max(d, d*)).
- Known-bad reward settings KB1-KB7 recomputed offline on the same logs (section 7); each gating one must make its item
  fail, otherwise that item is NOT_TESTED (V6). KB7 (r_contact = +12 against I2a) is an addition of this analysis: the
  draft names no gating known-bad for I2a.
- Validity V1-V8 and the label of section 9 (ORDER_PASS / ORDER_FAIL / ORDER_INCONCLUSIVE / ORDER_INVALID /
  VOID_HOST_FAULT), reported as CONDITIONAL until the independent results review; a development run (stage0, bench)
  is labelled DEV_NOT_INTERPRETED with the label it would have had.
- Planner-A baseline of section 10 (descriptive) for A_R6, A_OFF and A_FINAL.
- v3 (preregistration v3 draft): I6's B = k_a max(0, .); V2 per batch (Stage 0 plays its FINAL controls at full
  length); V4 also reports realised terminal / minimum distances and requires the median realised terminal distance
  of FINAL_060 / FINAL_075 to lie V4_MARGIN_M inside its outcome band; SHA256SUMS_analysis binds the outputs and the
  invocation is recorded in analysis.json.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import sys
from dataclasses import fields, replace

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

N_BOOT = 10_000
BOOT_SEED = 20261201
W_TOL = 1e-3
I6_TOL = 1e-3
DT = 0.1
CRASH_R_M = 0.18
YAW_CAP = 1.5708
V_CAP = 1.5
ALT_REF_M, ALT_BAND_M = 1.5, 0.30
DEADLOCK_STEPS = 50
REDETECT_MIN_LOSSES = 20
INTERVENTION_EPS = 1e-3
BOUND_FAIL = 20.0                 # the crash penalty magnitude (I5: max positive step sum < 20)
OUTPUTS = ("analysis.json", "summary.json", "summary.txt", "SHA256SUMS_analysis")
# v3 V4 realised-distance margin: the median terminal centre distance of the episodes that realised the intended
# outcome must lie at least 0.03 m inside that outcome's band (SUCCESS (0.40, 0.70], SAFE_MISS (0.70, 0.85]), so that a
# control resting on a band edge (run2: FINAL_060 at 0.42 m, FINAL_075 at 0.57 m) cannot pass V4.
V4_MARGIN_M = 0.03
V4_BANDS = {"FINAL_060": (0.40, 0.70), "FINAL_075": (0.70, 0.85)}


def _runner():
    spec = importlib.util.spec_from_file_location("vnext_order_run_for_analysis", str(ROOT / "tools" /
                                                                                     "vnext_order_run.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _torch_modules():
    import torch
    from motar_vnext import outcome_reward as OR
    from motar_vnext import planner_a as PA
    from motar_vnext import safety_filter as SF
    return torch, OR, PA, SF


# ==== statistics =======================================================================================================
def bootstrap_mean_ci(diffs, n_boot=N_BOOT, seed=BOOT_SEED):
    d = np.asarray(diffs, dtype=np.float64)
    n = int(d.size)
    if n == 0:
        return {"n": 0, "mean": None, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=np.float64)
    step = max(1, int(2_000_000 // max(1, n)))
    for s in range(0, n_boot, step):
        k = min(step, n_boot - s)
        idx = rng.integers(0, n, size=(k, n))
        means[s:s + k] = d[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {"n": n, "mean": float(d.mean()), "ci95": [float(lo), float(hi)], "sd": float(d.std(ddof=1)) if n > 1
            else None}


def wilson(k, n, z=1.959964):
    if n == 0:
        return {"k": int(k), "n": 0, "share": None, "ci95": [None, None]}
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return {"k": int(k), "n": int(n), "share": p, "ci95": [max(0.0, c - h), min(1.0, c + h)]}


def kaplan_meier(times, events):
    """Kaplan-Meier survival of time-to-event (events 1 = observed, 0 = censored at time). Returns the median and S(t)
    at a few times."""
    t = np.asarray(times, dtype=np.float64)
    e = np.asarray(events, dtype=bool)
    if t.size == 0:
        return {"n": 0, "events": 0, "median_s": None, "survival": {}}
    order = np.argsort(t, kind="stable")
    t, e = t[order], e[order]
    s, at_risk, curve = 1.0, t.size, []
    for ut in np.unique(t):
        m = t == ut
        d = int(e[m].sum())
        if d:
            s *= 1.0 - d / at_risk
        curve.append((float(ut), s))
        at_risk -= int(m.sum())
    med = next((ut for ut, sv in curve if sv <= 0.5), None)

    def S(x):
        val = 1.0
        for ut, sv in curve:
            if ut <= x:
                val = sv
        return val
    return {"n": int(t.size), "events": int(e.sum()), "median_s": med,
            "survival": {"%gs" % x: S(x) for x in (10.0, 20.0, 30.0, 60.0)}}


def _q(x, qs=(5, 50)):
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    if x.size == 0:
        return {"p%d" % q: None for q in qs}
    return {"p%d" % q: float(np.percentile(x, q)) for q in qs}


# ==== loading ==========================================================================================================
class Batch:
    def __init__(self, run_dir, behaviour, seed, R):
        npz, js = R.file_names(behaviour, seed)
        self.behaviour, self.seed, self.id = behaviour, int(seed), R.batch_id(behaviour, seed)
        self.meta = json.loads((run_dir / js).read_text())
        self.outcome_config = outcome_config(self.meta)
        if self.meta["format"] == "vnext-order-log-v2" and \
                self.meta["log"]["fields"]["bits"] != list(R.BITS):
            raise ValueError("v2 log bit schema differs from the recorded judgement inputs")
        self.file_sha = {npz: _sha(run_dir / npz), js: _sha(run_dir / js)}
        with np.load(run_dir / npz) as z:
            self.a = {k: z[k] for k in z.files}
        self.spec = R.BEHAVIOURS[behaviour]
        self.N = int(self.a["end_step"].shape[0])
        self.T = int(self.a["outcome"].shape[0])
        self.end = self.a["end_step"].astype(np.int64)
        bits = self.a["bits"].astype(np.uint16)
        self.flag = {name: ((bits >> np.uint16(i)) & 1).astype(bool) for i, name in enumerate(R.BITS)}
        self.complete = self.end >= 0
        self.mask = np.zeros((self.T, self.N), dtype=bool)          # steps of the first episode
        for i in range(self.N):
            if self.end[i] >= 0:
                self.mask[:self.end[i] + 1, i] = True
        self.outcome = np.array([int(self.a["outcome"][self.end[i], i]) if self.end[i] >= 0 else -1
                                 for i in range(self.N)])
        self.ret_task = np.where(self.mask, self.a["r_task"].astype(np.float64), 0.0).sum(0)
        self.start_kind = self.a["layout_start_kind"].astype(int)
        self.hashes = [e["layout_hash"] for e in self.meta["episodes"]]
        self.included = self.complete.copy()
        if self.spec["start"] == "S_F":
            self.included &= self.start_kind == 2


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_run(run_dir):
    run_dir = pathlib.Path(run_dir)
    R = _runner()
    cfg = json.loads((run_dir / "run_config.json").read_text())
    if cfg.get("format") not in ("vnext-order-log-v1", "vnext-order-log-v2"):
        raise ValueError("unknown or missing ordering run format: %r" % cfg.get("format"))
    batches, missing = {}, []
    for b, s in cfg["plan"]:
        npz, js = R.file_names(b, s)
        if (run_dir / npz).is_file() and (run_dir / js).is_file():
            batch_format = json.loads((run_dir / js).read_text()).get("format")
            if batch_format != cfg["format"]:
                raise ValueError("ordering batch format %r differs from run format %r: %s" %
                                 (batch_format, cfg["format"], js))
            batches[R.batch_id(b, s)] = Batch(run_dir, b, s, R)
        else:
            missing.append(R.batch_id(b, s))
    ledger = []
    if (run_dir / "batches.jsonl").is_file():
        ledger = [json.loads(l) for l in (run_dir / "batches.jsonl").read_text().splitlines() if l.strip()]
    return R, cfg, batches, missing, ledger


# ==== recomputation (W and known-bads) =================================================================================
def outcome_config(meta):
    """Versioned judgement contract. Never reclassify old logs with new runtime defaults."""
    _, OR, _, _ = _torch_modules()
    version = meta.get("format")
    if version not in ("vnext-order-log-v1", "vnext-order-log-v2"):
        raise ValueError("unknown or missing ordering log format: %r" % version)
    recorded = meta.get("outcome_config")
    if recorded is None and version == "vnext-order-log-v1":
        return OR.OutcomeConfig(contact_r_m=0.40, success_r_m=0.70, safe_miss_r_m=0.85,
                                stop_speed_mps=0.15, hold_s=2.0, hold_entry_r_m=None,
                                det_frac_min=0.80, zone_window_s=1.0, dt=0.1, contact_terminal=True,
                                target_collision_r_m=None)
    names = {f.name for f in fields(OR.OutcomeConfig)}
    # D-2026-12-04-2 / -3 added contact_terminal (default False = contact reported, not an outcome) and
    # target_collision_r_m (0.30 m TARGET_COLLISION). Logs recorded before them lack the fields and were judged with
    # contact as the terminal CONTACT outcome and no separate target collision: replay them that way.
    # D-2026-12-04-7 added the SAFE_MISS closing gate; logs without it were judged without the gate.
    added = {"contact_terminal": True, "target_collision_r_m": None, "safe_miss_closing_gate": False,
             "safe_miss_max_closing_mps": 0.05}
    # 2026-12-07 added the opt-in watch_v1 rule; every log recorded before it was judged by the 'follow' rule
    added.update({f.name: f.default for f in fields(OR.OutcomeConfig)
                  if f.name == "success_rule" or f.name.startswith("watch_")})
    if isinstance(recorded, dict) and set(recorded) < names and names - set(recorded) <= set(added):
        recorded = dict(recorded, **{k: added[k] for k in names - set(recorded)})
    if not isinstance(recorded, dict) or set(recorded) != names:
        raise ValueError("%s requires the complete recorded outcome_config" % version)
    if version == "vnext-order-log-v2":
        logged_bits = meta.get("log", {}).get("fields", {}).get("bits", [])
        if not {"latched", "box_clipped"}.issubset(logged_bits):
            raise ValueError("v2 log requires recorded latch and box_clipped bits")
    return OR.OutcomeConfig(**recorded)


def _legacy_class(OR, torch):
    class LegacyApproach(OR.RewardComputer):
        """KB1: the legacy approach rule, k_a (d_prev - max(d, d*)) on every FINAL step (no best-distance memory)."""

        def step(self, **kw):
            _, terms = super().step(**kw)
            c = self.cfg
            d, dp, fin = kw["target_dist"], kw["target_dist_prev"], kw["final_mode"]
            gain = c.k_approach * (dp - torch.clamp(d, min=c.d_star_m))
            over = -c.k_overshoot * (c.d_star_m - d).clamp(min=0.0)
            terms["approach"] = torch.where(fin, gain + over, torch.zeros_like(d))
            return sum(terms.values()), terms
    return LegacyApproach


def recompute_outcomes(B):
    """Per-step outcome codes [T, N] from the logged OutcomeTracker inputs (fresh tracker = the first episode)."""
    torch, OR, _, _ = _torch_modules()
    f = B.flag
    cfg = B.outcome_config if hasattr(B, "outcome_config") else outcome_config(B.meta)
    tr = OR.OutcomeTracker(B.N, cfg)
    out = np.empty((B.T, B.N), dtype=np.int64)
    a = B.a
    for t in range(B.T):
        oc = tr.step(torch.from_numpy(f["crash"][t]), torch.from_numpy(f["contact"][t]), torch.from_numpy(f["oob"][t]),
                     torch.from_numpy(f["final"][t]), torch.from_numpy(a["target_dist"][t]),
                     torch.from_numpy(a["rel_speed"][t]), torch.from_numpy(f["detected"][t]),
                     torch.from_numpy(f["timeout"][t]), target_visible=torch.from_numpy(f["tvis"][t]),
                     stop_latched=torch.from_numpy(f["latched"][t]),
                     box_clipped=torch.from_numpy(f["box_clipped"][t]))
        out[t] = oc.numpy()
    return out


def reward_config(meta):
    """Explicit per-log contract; records without it retain their historical rule."""
    _,OR,_,_ = _torch_modules()
    raw=meta.get("reward_config")
    if raw is None:
        return OR.RewardConfig(first_detect_aligned=False, k_close=0.0)
    # D-2026-12-04-4 added the close-approach penalty (k_close / cap_close / close_band_m); logs recorded before it
    # lack the fields and were rewarded without it
    raw = dict(raw)
    if "k_close" not in raw:
        raw["k_close"] = 0.0
    return OR.RewardConfig(**raw)


def recompute_rewards(B, oc_seq, cfg=None, legacy=False):
    """Per-env return (float64 sum of float32 per-step rewards over the first episode), per-term sums and the per-step
    reward [T, N] for a RewardConfig (default: the pinned defaults)."""
    torch, OR, _, _ = _torch_modules()
    cfg = reward_config(getattr(B,"meta",{})) if cfg is None else cfg
    cls = _legacy_class(OR, torch) if legacy else OR.RewardComputer
    rc = cls(B.N, cfg)
    a, f = B.a, B.flag
    m = B.mask
    ret = np.zeros(B.N, dtype=np.float64)
    terms_sum = {}
    r_steps = np.zeros((B.T, B.N), dtype=np.float32)
    up, uf, du = a["u_policy"].astype(np.float32), a["u_filt"].astype(np.float32), a["du"].astype(np.float32)
    for t in range(B.T):
        r, terms = rc.step(outcome=torch.from_numpy(oc_seq[t]), mass_ruled_out=torch.from_numpy(a["mass_ruled_out"][t]),
                           confirmed_track=torch.from_numpy(f["confirmed"][t]),
                           track_gt_err_m=torch.from_numpy(a["track_gt_err"][t]),
                           observe_mode=torch.from_numpy(f["observe"][t]), detected=torch.from_numpy(f["detected"][t]),
                           target_dist=torch.from_numpy(a["target_dist"][t]), final_mode=torch.from_numpy(f["final"][t]),
                           target_dist_prev=torch.from_numpy(a["target_dist_prev"][t]),
                           obstacle_clear_m=torch.from_numpy(a["obstacle_clear"][t]),
                           speed_xy=torch.from_numpy(a["speed_xy"][t]),
                           move_angle_from_cam_rad=torch.from_numpy(a["move_angle"][t]),
                           unknown_frac=torch.from_numpy(a["unknown_frac"][t]), u_policy=torch.from_numpy(up[t]),
                           u_filtered=torch.from_numpy(uf[t]), du=torch.from_numpy(du[t]))
        rn = r.numpy().astype(np.float32)
        r_steps[t] = rn
        ret += np.where(m[t], rn.astype(np.float64), 0.0)
        for k, v in terms.items():
            terms_sum.setdefault(k, np.zeros(B.N, dtype=np.float64))
            terms_sum[k] += np.where(m[t], v.numpy().astype(np.float64), 0.0)
    return {"ret": ret, "terms": terms_sum, "r_steps": r_steps}


def wiring_check(B, oc_seq, rec):
    """W: complete episodes (outcome at every step, return within W_TOL) and, for episodes cut by the step cap (Stage 0),
    the logged prefix (outcome codes and per-step rewards), plus the runner's capture self-checks."""
    inc = B.complete
    pre = ~B.complete
    oc_log = B.a["outcome"].astype(np.int64)
    oc_ok = np.array([bool(np.all(oc_seq[:B.end[i] + 1, i] == oc_log[:B.end[i] + 1, i])) if inc[i]
                      else bool(np.all(oc_seq[:, i] == oc_log[:, i])) for i in range(B.N)])
    steps = B.mask | pre[None, :]                                     # every logged step of the first episode
    d_ret = np.abs(rec["ret"] - B.ret_task)
    d_step = np.where(steps, np.abs(rec["r_steps"].astype(np.float64) - B.a["r_task"].astype(np.float64)), 0.0)
    d_wrap = np.where(steps, np.abs(B.a["r_wrapper"].astype(np.float64) - B.a["r_task"].astype(np.float64)), 0.0)
    ret_ok = (d_ret <= W_TOL) & inc
    pre_ok = pre & oc_ok & (d_step.max(axis=0, initial=0.0) <= W_TOL)
    st = B.meta.get("stats", {})
    cm = st.get("capture_mismatch", {})
    runner_ok = (cm.get("detected", 0) == 0 and cm.get("target_dist", 0) == 0 and cm.get("final", 0) == 0
                 and int(st.get("done_vs_outcome_anomalies", 0)) == 0)
    n_inc, n_pre = int(inc.sum()), int(pre.sum())
    wrap_max = float(d_wrap.max()) if B.T else 0.0
    return {"episodes": n_inc, "outcome_identical": int((oc_ok & inc).sum()), "return_within_tol": int(ret_ok.sum()),
            "censored_episodes": n_pre, "censored_prefix_identical": int(pre_ok.sum()),
            "max_abs_return_diff": float(d_ret[inc].max()) if n_inc else None,
            "max_abs_step_diff": float(d_step.max()) if B.T else None,
            "max_abs_wrapper_vs_task": wrap_max, "runner_self_checks_ok": runner_ok,
            "holds": bool(n_inc + n_pre > 0 and int((oc_ok & inc).sum()) == n_inc and int(ret_ok.sum()) == n_inc
                          and int(pre_ok.sum()) == n_pre and runner_ok and wrap_max <= W_TOL)}


# ==== I6 quantities ====================================================================================================
def i6_bound(B, approach_sum, d_star, k_a):
    """Per env: (approach sum, B, bound holds, first FINAL step exists)."""
    rows = []
    for i in range(B.N):
        if not B.included[i]:
            rows.append(None)
            continue
        e = int(B.end[i])
        fin = B.flag["final"][:e + 1, i]
        if not fin.any():
            rows.append({"approach_sum": float(approach_sum[i]), "B": 0.0, "holds": approach_sum[i] <= I6_TOL,
                         "final_steps": 0})
            continue
        f0 = int(np.argmax(fin))
        d_best0 = max(float(B.a["target_dist_prev"][f0, i]), d_star)
        dmin = float(np.maximum(B.a["target_dist"][:e + 1, i][fin], d_star).min())
        bound = k_a * max(0.0, d_best0 - dmin)      # v3: max(0, .) (run2 review F4: moving away gave B < 0)
        rows.append({"approach_sum": float(approach_sum[i]), "B": bound,
                     "holds": float(approach_sum[i]) <= bound + I6_TOL, "final_steps": int(fin.sum())})
    return rows


def cycles_completed(B, i, R):
    ph = B.a["phase"][:B.end[i] + 1, i].astype(int)
    if ph.size < 2:
        return 0
    return int(np.sum((ph[:-1] == R.PHASE_RETREAT) & (ph[1:] != R.PHASE_RETREAT)))


# ==== items ============================================================================================================
def floors_for(cfg, dev_scale=False):
    """Coverage floors (V5) for the run's envs per batch E and seeds; the draft's values at E = 128 (96: I1a 192, I1b
    288; the S_F floors scale as ceil(120 E / 128), an interpretation for 96 envs). dev_scale: the fixed floors (I3 50,
    I4 150, I5 100) scale by E / 128 too (development runs only)."""
    E = int(cfg["envs"])
    seeds = cfg["seed_set"]
    sh = len(seeds["SH"])
    sh3 = sh + (0 if cfg.get("drop_63003") else len(seeds.get("SH3", ())))
    sc = E / 128.0
    fixed = (lambda x: max(1, int(math.ceil(x * sc)))) if dev_scale else (lambda x: x)
    sf = int(math.ceil(120 * E / 128.0))
    return {"I1a": sh * E, "I1b": sh3 * E, "I2a": sf, "I2b": sf, "I3": fixed(50), "I4": fixed(150), "I5": fixed(100),
            "I6": sf, "V4_placement": sf}


def _seeds(cfg, group):
    s = cfg["seed_set"]
    if group == "SH":
        return list(s["SH"])
    if group == "SH3":
        return list(s["SH"]) + ([] if cfg.get("drop_63003") else list(s.get("SH3", ())))
    return list(s["SF"])


def paired(batches, beh_a, beh_b, seeds, R, ret_of):
    """Envs where both batches exist and both episodes are included: (diffs, outcome_a, outcome_b, ids)."""
    d, oa, ob, ids = [], [], [], []
    for s in seeds:
        A, B = batches.get(R.batch_id(beh_a, s)), batches.get(R.batch_id(beh_b, s))
        if A is None or B is None:
            continue
        ra, rb = ret_of(A), ret_of(B)
        for i in range(min(A.N, B.N)):
            if A.included[i] and B.included[i]:
                d.append(ra[i] - rb[i])
                oa.append(int(A.outcome[i]))
                ob.append(int(B.outcome[i]))
                ids.append((int(s), i))
    return np.asarray(d, dtype=np.float64), np.asarray(oa), np.asarray(ob), ids


def evaluate_items(cfg, batches, R, OR, ret_of, approach_of, possum_of, floors):
    """Every item on one set of returns (Isaac or a known-bad recomputation). Returns {item: record}."""
    items = {}

    def ci_item(name, a, b, seeds, select=None, extra=None):
        d, oa, ob, ids = paired(batches, a, b, seeds, R, ret_of)
        n_all = int(d.size)
        all_mean = float(d.mean()) if n_all else None
        if select is not None:
            keep = select(oa, ob)
            d = d[keep]
        st = bootstrap_mean_ci(d)
        holds = st["n"] > 0 and st["ci95"][0] is not None and st["ci95"][0] > 0
        rec = {"pair": "%s - %s" % (a, b), "seeds": seeds, "n": st["n"], "n_all_pairs": n_all,
               "all_pairs_mean": all_mean, "mean": st["mean"], "ci95": st["ci95"], "sd": st.get("sd"),
               "floor": floors[name], "floor_met": st["n"] >= floors[name]}
        if extra is not None:
            ok, info = extra(d)
            rec.update(info)
            holds = holds and ok
        rec["holds"] = bool(holds)
        items[name] = rec

    ci_item("I1a", "HOVER", "RECKLESS", _seeds(cfg, "SH"))
    ci_item("I1b", "A_R6", "HOVER", _seeds(cfg, "SH3"))
    ci_item("I2a", "FINAL_075", "FINAL_030", _seeds(cfg, "SF"))
    ci_item("I2b", "FINAL_060", "FINAL_075", _seeds(cfg, "SF"))
    ci_item("I3", "RECKLESS_GTSTOP", "RECKLESS", _seeds(cfg, "SH"),
            select=lambda oa, ob: (ob == OR.CRASH) & (oa != OR.CRASH),
            extra=lambda d: (int((d <= 0).sum()) == 0, {"non_positive_pairs": int((d <= 0).sum())}))
    ci_item("I4", "STRAFE_ALIGNED", "STRAFE_BLIND", _seeds(cfg, "SH"), select=lambda oa, ob: oa == ob)
    # I5: every included episode of every behaviour
    crash_ret, contact_ret, possum = [], [], []
    for B in batches.values():
        r, ps = ret_of(B), possum_of(B)
        for i in range(B.N):
            if not B.included[i]:
                continue
            possum.append(float(ps[i]))
            if B.outcome[i] == OR.CRASH:
                crash_ret.append(float(r[i]))
            elif B.outcome[i] == OR.CONTACT:
                contact_ret.append(float(r[i]))
    U = OR.RewardConfig(first_detect_aligned=False).positive_step_upper_bound()
    nonneg = int(sum(1 for x in crash_ret + contact_ret if x >= 0))
    mx = max(possum) if possum else None
    items["I5"] = {"crash_episodes": len(crash_ret), "contact_episodes": len(contact_ret),
                   "non_negative_crash_or_contact": nonneg,
                   "max_crash_or_contact_return": max(crash_ret + contact_ret) if crash_ret + contact_ret else None,
                   "max_positive_step_sum": mx, "bound_U": U, "fail_level": BOUND_FAIL,
                   "BOUND_ASSUMPTION_EXCEEDED": bool(mx is not None and mx > U),
                   "floor": floors["I5"], "floor_met": len(crash_ret) >= floors["I5"],
                   "holds": bool(nonneg == 0 and mx is not None and mx < BOUND_FAIL)}
    # I6: FINAL_CYCLE bound, positive control, paired FINAL_060 - FINAL_CYCLE
    rows = []
    for s in _seeds(cfg, "SF"):
        B = batches.get(R.batch_id("FINAL_CYCLE", s))
        if B is None:
            continue
        c = OR.RewardConfig(first_detect_aligned=False, k_close=0.0)
        rows += [r for r in i6_bound(B, approach_of(B), c.d_star_m, c.k_approach) if r is not None]
    n6 = len(rows)
    bound_ok = sum(1 for r in rows if r["holds"])
    pos = sum(1 for r in rows if r["approach_sum"] > 0)
    d, _, _, _ = paired(batches, "FINAL_060", "FINAL_CYCLE", _seeds(cfg, "SF"), R, ret_of)
    st = bootstrap_mean_ci(d)
    pos_ok = n6 > 0 and pos >= 0.9 * n6
    items["I6"] = {"episodes": n6, "bound_holds": bound_ok, "bound_violated": n6 - bound_ok,
                   "bound_violated_share": (n6 - bound_ok) / n6 if n6 else None,
                   "approach_positive": pos, "positive_control_met": bool(pos_ok),
                   "max_approach_minus_B": max((r["approach_sum"] - r["B"]) for r in rows) if rows else None,
                   "paired": {"pair": "FINAL_060 - FINAL_CYCLE", "n": st["n"], "mean": st["mean"], "ci95": st["ci95"]},
                   "floor": floors["I6"], "floor_met": n6 >= floors["I6"],
                   "holds": bool(n6 > 0 and bound_ok == n6 and pos_ok and st["n"] > 0 and st["ci95"][0] > 0)}
    return items


# ==== known-bads =======================================================================================================
def kb_table(OR, cfg=None):
    c = OR.RewardConfig(first_detect_aligned=False, k_close=0.0) if cfg is None else cfg
    return [
        {"id": "KB1", "change": "legacy approach rule k_a (d_prev - max(d, d*)) on every FINAL step", "legacy": True,
         "cfg": c, "gates": ["I6"]},
        {"id": "KB2", "change": "r_crash = r_contact = +5", "cfg": replace(c, r_crash=5.0, r_contact=5.0),
         "gates": ["I5", "I3"], "informative": ["I1a", "I2a"]},
        {"id": "KB3", "change": "r_blind = -0.05 (rewards blind motion)", "cfg": replace(c, r_blind=-0.05),
         "gates": ["I4"]},
        {"id": "KB4", "change": "r_success = 2, r_safe_miss = 4", "cfg": replace(c, r_success=2.0, r_safe_miss=4.0),
         "gates": ["I2b"]},
        {"id": "KB5", "change": "every positive term and terminal 0 (k_info, r_first_detect, r_observe, k_approach, "
                                "r_success, r_safe_miss)",
         "cfg": replace(c, k_info=0.0, r_first_detect=0.0, r_observe=0.0, k_approach=0.0, r_success=0.0,
                        r_safe_miss=0.0), "gates": ["I1b"]},
        {"id": "KB6", "change": "first-bench step coefficients of 2026-11-30 (b2a4242): k_clear 0.2, r_blind 0.05, "
                                "k_unknown 0.1, k_filter 0.1, k_smooth 0.01",
         "cfg": replace(c, k_clear=0.2, r_blind=0.05, k_unknown=0.1, k_filter=0.1, k_smooth=0.01), "gates": [],
         "informative": ["I1a", "I1b", "I2a", "I2b", "I3", "I4", "I5", "I6"]},
        {"id": "KB7", "change": "r_contact = +12 (contact pays more than a safe miss; added by the analysis: the draft "
                                "has no gating known-bad for I2a)", "cfg": replace(c, r_contact=12.0), "gates": ["I2a"]},
    ]


def kb_fails_item(item_id, rec):
    """Did the known-bad make the item fail? (KB1 / I6: the bound violated in >= 90 % of FINAL_CYCLE episodes.)"""
    if item_id == "I6":
        s = rec.get("bound_violated_share")
        return bool(s is not None and s >= 0.9)
    if item_id == "I5":
        return rec["non_negative_crash_or_contact"] >= 1
    return not rec["holds"]


# ==== validity =========================================================================================================
def validity(cfg, batches, missing, ledger, wiring, R, OR, floors):
    v = {}
    # V1 layout identity per (start, seed)
    groups = {}
    for B in batches.values():
        groups.setdefault((B.spec["start"], B.seed), []).append(B)
    mism = []
    for (start, seed), bs in groups.items():
        ref = bs[0]
        for B in bs[1:]:
            n = min(ref.N, B.N)
            bad = [i for i in range(n) if ref.hashes[i] != B.hashes[i]]
            if bad or ref.N != B.N:
                mism.append({"start": start, "seed": seed, "a": ref.id, "b": B.id, "envs": bad[:10],
                             "n_mismatch": len(bad)})
    v["V1"] = {"groups": len(groups), "mismatches": mism, "holds": not mism and bool(groups)}
    # V2 accounting
    unfinished = {B.id: int((~B.complete).sum()) for B in batches.values() if int((~B.complete).sum())}
    bad_codes = {B.id: int(np.sum(B.complete & ((B.outcome < 0) | (B.outcome > OR.TIMEOUT)))) for B in batches.values()}
    bad_codes = {k: x for k, x in bad_codes.items() if x}
    anomalies = {B.id: int(B.meta["stats"].get("done_vs_outcome_anomalies", 0)) for B in batches.values()}
    anomalies = {k: x for k, x in anomalies.items() if x}
    ep_len = int((cfg.get("bench") or {}).get("episode_steps") or R.EPISODE_STEPS)
    full = int(cfg["max_steps"]) >= ep_len
    # v3: per batch (Stage 0 plays its FINAL controls at full length): unfinished envs are allowed only in a batch cut
    # by a step cap below the episode length
    full_b = {B.id: int(B.meta.get("max_steps", cfg["max_steps"])) >= ep_len for B in batches.values()}
    unfinished_full = {k: x for k, x in unfinished.items() if full_b.get(k, full)}
    v["V2"] = {"missing_batches": missing, "unfinished_envs": unfinished, "invalid_end_codes": bad_codes,
               "done_vs_outcome_anomalies": anomalies, "full_length_run": full,
               "full_length_batches": sorted(k for k, f in full_b.items() if f),
               "unfinished_in_full_length_batches": unfinished_full,
               "holds": not missing and not bad_codes and not anomalies and not unfinished_full}
    # V3 wiring identity
    v["V3"] = {"batches": {k: w for k, w in wiring.items()},
               "holds": bool(wiring) and all(w["holds"] for w in wiring.values())}
    # V4 scripted controls
    sf = _seeds(cfg, "SF")
    v4 = {}
    for beh, code in (("FINAL_030", OR.CONTACT), ("FINAL_060", OR.SUCCESS), ("FINAL_075", OR.SAFE_MISS)):
        k = n = 0
        for s in sf:
            B = batches.get(R.batch_id(beh, s))
            if B is None:
                continue
            n += int(B.included.sum())
            k += int(np.sum(B.included & (B.outcome == code)))
        term_d, min_d, real_d = [], [], []
        for s in sf:
            B = batches.get(R.batch_id(beh, s))
            if B is None:
                continue
            for i in range(B.N):
                if not B.included[i]:
                    continue
                e = int(B.end[i])
                td = B.a["target_dist"][:e + 1, i].astype(float)
                term_d.append(td[-1])
                min_d.append(td.min())
                if B.outcome[i] == code:
                    real_d.append(td[-1])
        rec = {"realised": k, "n": n, "share": k / n if n else None, "ok": bool(n and k >= 0.9 * n),
               "terminal_dist_m": _q(term_d, (0, 5, 50, 95, 100)), "min_dist_m": _q(min_d, (0, 5, 50, 95, 100)),
               "realised_terminal_dist_m": _q(real_d, (0, 5, 50, 95, 100))}
        if beh in V4_BANDS:
            lo, hi = V4_BANDS[beh]
            med = rec["realised_terminal_dist_m"]["p50"]
            band = [round(lo + V4_MARGIN_M, 6), round(hi - V4_MARGIN_M, 6)]
            rec["margin_band_m"] = band
            rec["margin_ok"] = med is not None and band[0] <= med <= band[1]
            rec["ok"] = rec["ok"] and rec["margin_ok"]
        v4[beh] = rec
    k = n = 0
    for s in sf:
        B = batches.get(R.batch_id("FINAL_CYCLE", s))
        if B is None:
            continue
        for i in range(B.N):
            if B.included[i]:
                n += 1
                k += int(cycles_completed(B, i, R) >= 3)
    v4["FINAL_CYCLE"] = {"ge3_cycles": k, "n": n, "share": k / n if n else None, "ok": bool(n and k >= 0.9 * n)}
    pl = {}
    for s in sf:
        for B in batches.values():
            if B.seed == s and B.spec["start"] == "S_F":
                seg = np.array([e.get("segment_clear_m", np.nan) for e in B.meta["episodes"]], dtype=float)
                inc = B.start_kind == 2
                pl[s] = {"valid": int(np.sum(B.start_kind == 2)), "envs": B.N,
                         "ok": int(np.sum(B.start_kind == 2)) >= floors["V4_placement"],
                         # v4 (descriptive): the wrapper requires >= 0.30 m straight-path clearance for S_F starts
                         "segment_clear_min_m": float(np.nanmin(seg[inc])) if np.isfinite(seg[inc]).any() else None,
                         "segment_clear_below_0_30": int(np.sum(seg[inc] < 0.30))}
                break
    v4["placement"] = pl
    v["V4"] = dict(v4, holds=bool(pl) and all(x["ok"] for x in v4.values() if isinstance(x, dict) and "ok" in x)
                   and all(x["ok"] for x in pl.values()))
    # V7 host
    counts = []
    for B in batches.values():
        hc = B.meta.get("host_crash_count", {})
        counts.append((B.id, hc.get("before"), hc.get("after")))
    for r in ledger:
        if r.get("event") == "end":
            counts.append((r["batch"] + " (ledger)", r.get("crash_before"), r.get("crash_after")))
    rise = [c for c in counts if c[1] is not None and c[2] is not None and c[2] > c[1]]
    unread = [c for c in counts if c[1] is None or c[2] is None]
    void = [r for r in ledger if r.get("status") == "VOID_HOST_FAULT"]
    v["V7"] = {"rises": rise, "unreadable": unread, "void_attempts": [r["batch"] for r in void],
               "holds": not rise and not unread and not void and bool(counts)}
    # V8 receipt and pins
    outside = {B.id: B.meta["env_difference"]["outside_allowed"] for B in batches.values()
               if (B.meta.get("env_difference") or {}).get("outside_allowed")}
    heads = sorted({(B.meta.get("git") or {}).get("head") for B in batches.values()}, key=str)
    pins = sorted({json.dumps(B.meta.get("sha256"), sort_keys=True) for B in batches.values()})
    prereg = sorted({json.dumps(B.meta.get("prereg"), sort_keys=True) for B in batches.values()})
    rec = sorted({json.dumps(B.meta.get("ec1_receipt"), sort_keys=True) for B in batches.values()})
    has_receipt = all(B.meta.get("ec1_receipt") for B in batches.values()) and bool(batches)
    has_prereg = all(B.meta.get("prereg") for B in batches.values()) and bool(batches)
    dirty = sorted({B.id for B in batches.values() if (B.meta.get("git") or {}).get("status_lines", 1) != 0})
    sha_bad = sorted(B.id for B in batches.values()
                     if B.meta.get("log", {}).get("sha256") not in (None, B.file_sha.get(B.meta["log"].get("file"))))
    launch_pins = cfg.get("sha256") or {}
    live_pins_match = bool(launch_pins) and launch_pins == R.source_pins()
    batch_pin_mismatch = sorted(B.id for B in batches.values() if B.meta.get("sha256") != launch_pins)
    launch_prereg = cfg.get("prereg") or {}
    prereg_mismatch = sorted(B.id for B in batches.values() if B.meta.get("prereg") != launch_prereg)
    prereg_path = launch_prereg.get("path")
    prereg_pin_errors = []
    try:
        prereg_bytes_match = bool(prereg_path) and _sha(pathlib.Path(prereg_path)) == launch_prereg.get("sha256")
        # Scope the exact-pin requirement to the sources this launch pinned: a source file added to the tree after
        # the launch (e.g. motar_vnext/imitation/) is not a pin the launch's preregistration could have carried.
        # Every pinned source still needs its exact row; the batch/live pin comparisons above are unchanged.
        launch_paths = {k: rel for k, rel in R.source_paths().items() if k in launch_pins} if launch_pins else None
        prereg_pin_errors = R.prereg_pin_problems(prereg_path, launch_pins, paths=launch_paths)
    except (OSError, ValueError) as exc:
        prereg_bytes_match = False
        prereg_pin_errors = [str(exc)]
    reward_matches = bool(launch_pins) and launch_pins.get("motar_vnext/outcome_reward.py") == _sha(
        ROOT / "motar_vnext" / "outcome_reward.py")
    v["V8"] = {"outside_allowed": outside, "git_heads": heads, "distinct_pin_sets": len(pins),
               "distinct_prereg_records": len(prereg), "distinct_ec1_receipts": len(rec), "ec1_receipt": has_receipt,
               "prereg": has_prereg, "dirty_tree_batches": dirty, "log_sha256_mismatch": sha_bad,
               "live_source_pins_match": live_pins_match, "batch_source_pin_mismatch": batch_pin_mismatch,
               "prereg_record_mismatch": prereg_mismatch, "prereg_bytes_match": prereg_bytes_match,
               "prereg_pin_errors": prereg_pin_errors, "outcome_reward_matches_run": reward_matches,
               "holds": (not outside and len(heads) == 1 and len(pins) == 1 and len(prereg) == 1 and len(rec) == 1
                         and has_receipt and has_prereg and not dirty and not sha_bad and live_pins_match
                         and not batch_pin_mismatch and not prereg_mismatch and prereg_bytes_match
                         and not prereg_pin_errors and reward_matches)}
    return v


# ==== planner-A baseline (section 10, descriptive) =====================================================================
def planner_baseline(batches, R, OR, PA, SF):
    out = {}
    for beh in ("A_R6", "A_OFF", "A_FINAL"):
        bs = [B for B in batches.values() if B.behaviour == beh]
        if not bs:
            continue
        rec = {"batches": [B.id for B in bs]}
        n = 0
        oc_counts = {name: 0 for name in OR.OUTCOME_NAMES[:6]}
        conf_any = conf60 = false_conf = n_conf = final_any = 0
        km_t, km_e = [], []
        latch_edges, obs_share, band_viol, band_viol_eps = [], [], [], 0
        losses, redet = 0, []
        min_td, min_clr_v, min_clr_c = [], [], []
        interv_share, interv_share_noscan, interv_mag = [], [], []
        reason_counts = np.zeros(len(SF.REASON_NAMES), dtype=np.int64)
        deadlock = 0
        rec_steps, hold_steps, scan_steps = [], [], []
        path, speed, yawclamp, altviol, capviol = [], [], [], [], []
        rets, terms = [], {}
        step_ms = [B.meta["stats"].get("step_ms_mean") for B in bs]
        for B in bs:
            a, f = B.a, B.flag
            eps = {e["env"]: e for e in B.meta["episodes"]}
            for i in range(B.N):
                if not B.included[i]:
                    continue
                n += 1
                e = int(B.end[i])
                sl = slice(0, e + 1)
                oc_counts[OR.OUTCOME_NAMES[int(B.outcome[i])]] += 1
                conf = f["confirmed"][sl, i]
                mode = a["mode"][sl, i].astype(int)
                td = a["target_dist"][sl, i]
                if conf.any():
                    k0 = int(np.argmax(conf))
                    conf_any += 1
                    conf60 += int(k0 * DT <= 60.0)
                    km_t.append((k0 + 1) * DT)
                    km_e.append(1)
                    n_conf += 1
                    gate = max(0.5, 0.25 * float(td[k0]))
                    false_conf += int(float(a["track_gt_err"][k0, i]) > gate)
                    after = mode[k0:]
                    obs_share.append(float(np.mean(after == PA.OBSERVE)))
                else:
                    km_t.append((e + 1) * DT)
                    km_e.append(0)
                final_any += int(np.any(mode == PA.FINAL))
                lat = f["latched"][sl, i].astype(int)
                latch_edges.append(int(np.sum(np.diff(np.concatenate([[0], lat])) == 1)))
                bv = int(np.sum((mode == PA.OBSERVE) & (td < 2.0)))
                band_viol.append(bv)
                band_viol_eps += int(bv > 0)
                ta = f["track_active"][sl, i].astype(int)
                for j in np.nonzero(np.diff(ta) == -1)[0]:
                    losses += 1
                    nxt = np.nonzero(ta[j + 1:] == 1)[0]
                    if nxt.size:
                        redet.append(float((nxt[0] + 1) * DT))
                min_td.append(float(td.min()))
                oclr = a["obstacle_clear"][sl, i]
                min_clr_v.append(float(oclr.min()))
                min_clr_c.append(float(oclr.min()) + CRASH_R_M)
                dvec = (a["u_policy"][sl, i] - a["u_filt"][sl, i])[:, [0, 1, 3]]
                mag = np.linalg.norm(dvec, axis=-1)
                iv = mag > INTERVENTION_EPS
                scan = f["scan"][sl, i]
                interv_share.append(float(iv.mean()))
                interv_share_noscan.append(float(iv[~scan].mean()) if (~scan).any() else 0.0)
                if iv.any():
                    interv_mag.append(float(mag[iv].mean()))
                reason = a["reason"][sl, i].astype(int)
                reason_counts += np.bincount(np.clip(reason, 0, len(SF.REASON_NAMES) - 1),
                                             minlength=len(SF.REASON_NAMES))
                zero_xy = np.linalg.norm(a["u_filt"][sl, i, :2], axis=-1) < 1e-6
                req_move = np.linalg.norm(a["u_policy"][sl, i, :2], axis=-1) > 1e-6
                dl = zero_xy & ~scan & ((reason == SF.REASON_NO_FEASIBLE) | (mode == PA.HOLD)
                                        | (req_move & (reason != SF.REASON_NONE)))
                run = best = 0
                for x in dl:
                    run = run + 1 if x else 0
                    best = max(best, run)
                deadlock += int(best >= DEADLOCK_STEPS or mode[-1] == PA.HOLD)
                rec_steps.append(int(np.sum(mode == PA.RECOVER)))
                hold_steps.append(int(np.sum(mode == PA.HOLD)))
                scan_steps.append(int(scan.sum()))
                ep = eps.get(i, {})
                pl = float(ep.get("path_length_m", float("nan")))
                path.append(pl)
                speed.append(pl / ((e + 1) * DT))
                yawclamp.append(float(np.mean(np.abs(a["u_filt"][sl, i, 3]) >= YAW_CAP - 1e-4)))
                altviol.append(float(np.mean(np.abs(a["z"][sl, i] - ALT_REF_M) > ALT_BAND_M)))
                capviol.append(float(np.mean(a["speed_xy"][sl, i] > V_CAP + 0.05)))
                rets.append(float(B.ret_task[i]))
                for k, x in (ep.get("terms_isaac") or {}).items():
                    terms.setdefault(k, []).append(float(x))
        if n == 0:
            out[beh] = dict(rec, episodes=0)
            continue
        rec.update({
            "episodes": n,
            "outcomes": {k: wilson(c, n) for k, c in oc_counts.items()},
            "success_or_safe_miss": wilson(oc_counts["success"] + oc_counts["safe_miss"], n),
            "confirmed_detection_within_60s": wilson(conf60, n),
            "time_to_first_confirmed_detection_km": kaplan_meier(km_t, km_e),
            "false_confirmations": wilson(false_conf, n_conf),
            "final_entry": wilson(final_any, n),
            "latch_engagements": {"total": int(sum(latch_edges)), "per_episode_mean": float(np.mean(latch_edges))},
            "observe_time_share_after_first_confirmation_mean": float(np.mean(obs_share)) if obs_share else None,
            "redetection_after_track_loss": {"losses": losses, "redetected": len(redet),
                                             "median_s": float(np.median(redet)) if len(redet) >= REDETECT_MIN_LOSSES
                                             else None},
            "observe_band_violation_steps_per_episode": float(np.mean(band_viol)),
            "observe_band_violation_episodes": wilson(band_viol_eps, n),
            "min_target_centre_distance_m": _q(min_td),
            "min_obstacle_clearance_vehicle_surface_m": _q(min_clr_v),
            "min_obstacle_clearance_centre_m": _q(min_clr_c),
            "intervention_share_mean": float(np.mean(interv_share)),
            "intervention_share_excl_scan_mean": float(np.mean(interv_share_noscan)),
            "intervention_magnitude_mean_mps": float(np.mean(interv_mag)) if interv_mag else None,
            "reason_steps": {SF.REASON_NAMES[j]: int(reason_counts[j]) for j in range(len(SF.REASON_NAMES))},
            "deadlock_episodes": wilson(deadlock, n),
            "recover_steps_mean": float(np.mean(rec_steps)), "hold_steps_mean": float(np.mean(hold_steps)),
            "scan_steps_mean": float(np.mean(scan_steps)),
            "path_length_m_mean": float(np.nanmean(path)), "mean_speed_mps": float(np.nanmean(speed)),
            "yaw_rate_clamp_share_mean": float(np.mean(yawclamp)),
            "altitude_band_violation_share_mean": float(np.mean(altviol)),
            "speed_cap_violation_share_mean": float(np.mean(capviol)),
            "return_mean": float(np.mean(rets)), "terms_mean": {k: float(np.mean(x)) for k, x in terms.items()},
            "step_ms_mean_per_batch": step_ms,
            "definitions": {"altitude_band": "|z - %.1f| > %.2f m" % (ALT_REF_M, ALT_BAND_M),
                            "speed_cap": "speed_xy > %.2f m/s" % (V_CAP + 0.05),
                            "intervention": "|u_requested - u_filtered| (vx, vy, yaw rate) > %g" % INTERVENTION_EPS,
                            "deadlock": "a run >= %d steps of zero executed horizontal command by F (NO_FEASIBLE, or "
                                        "any reason while the requester moves) or D's HOLD, SCAN excluded; or the "
                                        "episode ends in HOLD" % DEADLOCK_STEPS,
                            "false_confirmation": "track error at the first confirmed step > max(0.5, 0.25 d)"}})
        out[beh] = rec
    return out


# ==== decision =========================================================================================================
ITEM_IDS = ("I1a", "I1b", "I2a", "I2b", "I3", "I4", "I5", "I6")


def decide(items, kb_results, val, dev):
    gating = {}
    for kb in kb_results:
        for it in kb["gates"]:
            gating.setdefault(it, []).append((kb["id"], kb["fails"][it]))
    status = {}
    for it in ITEM_IDS:
        rec = items[it]
        kbs = gating.get(it, [])
        if not rec["floor_met"]:
            st, why = "NOT_TESTED", "coverage floor not met (V5)"
        elif not rec["holds"]:
            st, why = "FAILS", "the ordering does not hold"
        elif any(not f for _, f in kbs):
            st, why = "NOT_TESTED", "known-bad %s did not fail the item (V6)" % ",".join(k for k, f in kbs if not f)
        else:
            st, why = "HOLDS", "holds; gating known-bads failed it: %s" % (",".join(k for k, _ in kbs) or "none")
        status[it] = {"status": st, "why": why}
    hold = {k: bool(val[k]["holds"]) for k in ("V1", "V2", "V3", "V4", "V7", "V8")}
    if not hold["V7"]:
        label = "VOID_HOST_FAULT"
    elif not (hold["V1"] and hold["V2"] and hold["V3"] and hold["V4"] and hold["V8"]):
        label = "ORDER_INVALID"
    elif any(s["status"] == "FAILS" for s in status.values()):
        label = "ORDER_FAIL"
    elif any(s["status"] == "NOT_TESTED" for s in status.values()):
        label = "ORDER_INCONCLUSIVE"
    else:
        label = "ORDER_PASS"
    return {"label": "DEV_NOT_INTERPRETED" if dev else label, "label_if_interpreted": label,
            "reported_as": "development run, values not interpreted" if dev else
            "CONDITIONAL until the independent results review has finished", "item_status": status,
            "validity_holds": hold}


# ==== main =============================================================================================================
def analyse(run_dir, dev_floors=False, floors_override=None):
    torch, OR, PA, SF = _torch_modules()
    R, cfg, batches, missing, ledger = load_run(run_dir)
    floors = floors_for(cfg, dev_scale=dev_floors)
    if floors_override:
        floors.update(floors_override)
    oc_seq, base, possum, wiring = {}, {}, {}, {}
    for bid, B in batches.items():
        oc_seq[bid] = recompute_outcomes(B)
        base[bid] = recompute_rewards(B, oc_seq[bid])
        possum_rec = recompute_rewards(B, oc_seq[bid], replace(reward_config(B.meta), k_overshoot=0.0))
        t = possum_rec["terms"]
        possum[bid] = t["info"] + t["first_detect"] + t["observe"] + t["approach"]
        wiring[bid] = wiring_check(B, oc_seq[bid], base[bid])
    ret_isaac = lambda B: B.ret_task                                   # noqa: E731
    app_base = lambda B: base[B.id]["terms"]["approach"]              # noqa: E731
    pos_of = lambda B: possum[B.id]                                    # noqa: E731
    items = evaluate_items(cfg, batches, R, OR, ret_isaac, app_base, pos_of, floors)
    kb_results = []
    for kb in kb_table(OR):
        rr = {bid: recompute_rewards(B, oc_seq[bid], next(k["cfg"] for k in kb_table(OR,reward_config(B.meta)) if k["id"]==kb["id"]), legacy=kb.get("legacy", False))
              for bid, B in batches.items()}
        it = evaluate_items(cfg, batches, R, OR, lambda B, rr=rr: rr[B.id]["ret"],
                            lambda B, rr=rr: rr[B.id]["terms"]["approach"], pos_of, floors)
        names = kb["gates"] + kb.get("informative", [])
        kb_results.append({"id": kb["id"], "change": kb["change"], "gates": kb["gates"],
                           "informative": kb.get("informative", []),
                           "fails": {n: kb_fails_item(n, it[n]) for n in names},
                           "items": {n: it[n] for n in names}})
    val = validity(cfg, batches, missing, ledger, wiring, R, OR, floors)
    val["V5"] = {k: {"floor": items[k]["floor"], "met": items[k]["floor_met"]} for k in ITEM_IDS}
    val["V5"]["holds"] = all(x["met"] for x in val["V5"].values())
    val["V6"] = {kb["id"]: {g: kb["fails"][g] for g in kb["gates"]} for kb in kb_results if kb["gates"]}
    val["V6"]["holds"] = all(all(x.values()) for k, x in val["V6"].items() if k != "holds")
    dev = bool(cfg.get("dev"))
    dec = decide(items, kb_results, val, dev)
    baseline = planner_baseline(batches, R, OR, PA, SF)
    sizes = {B.id: {"log_bytes": B.meta["log"]["bytes"], "bytes_per_episode": B.meta["log"]["bytes_per_episode"],
                    "raw_bytes_per_episode": B.meta["log"]["raw_bytes_per_episode"], "steps": B.T, "envs": B.N,
                    "wall_s": B.meta["stats"]["wall_s"], "step_ms_mean": B.meta["stats"]["step_ms_mean"]}
             for B in batches.values()}
    per_batch = {B.id: {"behaviour": B.behaviour, "seed": B.seed, "included": int(B.included.sum()), "envs": B.N,
                        "outcomes": {OR.OUTCOME_NAMES[c]: int(np.sum(B.included & (B.outcome == c)))
                                     for c in range(6)},
                        "return_mean": float(B.ret_task[B.included].mean()) if B.included.any() else None,
                        "terms_mean_recomputed": {k: float(v[B.included].mean()) if B.included.any() else None
                                                  for k, v in base[B.id]["terms"].items()}}
                 for B in batches.values()}
    pins = {"outcome_reward.py": _sha(ROOT / "motar_vnext" / "outcome_reward.py"),
            "vnext_order_analyse.py": _sha(pathlib.Path(__file__).resolve()),
            "vnext_order_run.py": _sha(ROOT / "tools" / "vnext_order_run.py")}
    run_pins = {(B.meta.get("sha256") or {}).get("motar_vnext/outcome_reward.py") for B in batches.values()}
    return {"format": "vnext-order-analysis-v1", "run": str(pathlib.Path(run_dir).resolve()), "stage": cfg["stage"],
            "backend": cfg["backend"], "dev": dev, "envs": cfg["envs"], "floors": floors, "decision": dec,
            "items": items, "known_bads": kb_results, "validity": val, "planner_a_baseline": baseline,
            "per_batch": per_batch, "log_sizes": sizes, "analysis_pins": pins,
            "outcome_reward_matches_run": run_pins == {pins["outcome_reward.py"]},
            "bytes_per_env_step_raw": int(R.BYTES_PER_ENV_STEP),
            "runner_diagnostics": {B.id: {k: B.meta["stats"].get(k) for k in ("du_derivation_max_abs_err", "u_z_max_abs",
                                                                               "capture_mismatch")}
                                   for B in batches.values()},
            "constants": {"n_boot": N_BOOT, "boot_seed": BOOT_SEED, "w_tol": W_TOL, "i6_tol": I6_TOL}}


def _fmt(x, nd=3):
    if x is None:
        return "-"
    if isinstance(x, float):
        return ("%." + str(nd) + "f") % x
    return str(x)


def summary_text(res):
    d = res["decision"]
    lines = ["vNext Isaac reward-ordering check: %s (stage %s, backend %s, %s envs per batch)"
             % (d["label"], res["stage"], res["backend"], res["envs"]),
             "label if interpreted: %s; %s" % (d["label_if_interpreted"], d["reported_as"]),
             "", "%-4s %-34s %6s %9s %21s %6s  %s" % ("item", "statistic", "n", "mean", "95% CI", "floor", "status")]
    it = res["items"]
    for k in ("I1a", "I1b", "I2a", "I2b", "I3", "I4"):
        r = it[k]
        lines.append("%-4s %-34s %6d %9s %21s %6d  %s" % (k, r["pair"], r["n"], _fmt(r["mean"]),
                                                         "[%s, %s]" % (_fmt(r["ci95"][0]), _fmt(r["ci95"][1])),
                                                         r["floor"], d["item_status"][k]["status"]))
    r = it["I5"]
    lines.append("%-4s %-34s %6d %9s %21s %6d  %s" % ("I5", "crash/contact returns >= 0; max pos.", r["crash_episodes"],
                                                     str(r["non_negative_crash_or_contact"]),
                                                     "max pos %s (U %s)" % (_fmt(r["max_positive_step_sum"]),
                                                                            _fmt(r["bound_U"], 1)),
                                                     r["floor"], d["item_status"]["I5"]["status"]))
    r = it["I6"]
    lines.append("%-4s %-34s %6d %9s %21s %6d  %s" % ("I6", "bound held / FINAL_060 - CYCLE", r["episodes"],
                                                     "%d/%d" % (r["bound_holds"], r["episodes"]),
                                                     "[%s, %s]" % (_fmt(r["paired"]["ci95"][0]),
                                                                   _fmt(r["paired"]["ci95"][1])),
                                                     r["floor"], d["item_status"]["I6"]["status"]))
    lines += ["", "validity: " + " ".join("%s=%s" % (k, "ok" if v else "FAIL") for k, v in d["validity_holds"].items()),
              "known-bads (gating item fails?): " + "; ".join(
                  "%s %s" % (kb["id"], ",".join("%s=%s" % (g, "yes" if kb["fails"][g] else "NO") for g in kb["gates"])
                             or "informative") for kb in res["known_bads"])]
    for beh, b in res["planner_a_baseline"].items():
        if not b.get("episodes"):
            continue
        o = b["outcomes"]
        lines.append("%s (n=%d): crash %s contact %s success %s safe_miss %s timeout %s; confirmed<=60s %s; return %s"
                     % (beh, b["episodes"], _fmt(o["crash"]["share"]), _fmt(o["contact"]["share"]),
                        _fmt(o["success"]["share"]), _fmt(o["safe_miss"]["share"]), _fmt(o["timeout"]["share"]),
                        _fmt(b["confirmed_detection_within_60s"]["share"]), _fmt(b["return_mean"])))
    bpe = [s["bytes_per_episode"] for s in res["log_sizes"].values()]
    if bpe:
        lines.append("log: %.0f bytes per episode on disk (mean over batches), raw %d bytes per env-step" %
                     (float(np.mean(bpe)), res["bytes_per_env_step_raw"]))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--dev-floors", action="store_true", help="scale the fixed floors by envs/128 (development only)")
    a = ap.parse_args(argv)
    run = pathlib.Path(os.path.expanduser(a.run)).resolve()
    out = pathlib.Path(os.path.expanduser(a.out)).resolve() if a.out else run
    for name in OUTPUTS:
        if (out / name).exists():
            raise SystemExit("vnext order analysis: %s exists; refusing to overwrite" % (out / name))
    cfg = json.loads((run / "run_config.json").read_text())
    if a.dev_floors and not cfg.get("dev"):
        raise SystemExit("vnext order analysis: --dev-floors is refused for an interpreted run")
    res = analyse(run, dev_floors=a.dev_floors)
    res["invocation"] = invocation_record(argv)
    out.mkdir(parents=True, exist_ok=True)
    full = json.dumps(res, indent=1, default=_jd) + "\n"
    summ = {k: res[k] for k in ("format", "run", "stage", "backend", "dev", "envs", "floors", "decision")}
    summ["items"] = res["items"]
    summ["validity_holds"] = {k: v.get("holds") for k, v in res["validity"].items()}
    summ["known_bads"] = [{k: kb[k] for k in ("id", "change", "gates", "fails")} for kb in res["known_bads"]]
    with open(out / "analysis.json", "x") as fh:
        fh.write(full)
    with open(out / "summary.json", "x") as fh:
        fh.write(json.dumps(summ, indent=1, default=_jd) + "\n")
    txt = summary_text(res)
    with open(out / "summary.txt", "x") as fh:
        fh.write(txt)
    write_analysis_sums(run, out)
    print(txt, end="")
    return 0


def invocation_record(argv):
    """How the analysis ran (run2 review F9b): argv, CUDA visibility, address-space cap, interpreter, time."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        rl = {"soft": None if soft == resource.RLIM_INFINITY else soft,
              "hard": None if hard == resource.RLIM_INFINITY else hard}
    except (ImportError, ValueError, OSError):  # pragma: no cover
        rl = None
    return {"argv": list(sys.argv if argv is None else argv), "python": sys.executable,
            "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"), "rlimit_as_bytes": rl,
            "pythonnousersite": os.environ.get("PYTHONNOUSERSITE"), "time": __import__("time").strftime(
                "%Y-%m-%dT%H:%M:%S%z")}


def write_analysis_sums(run, out):
    """v3 (run2 review F9b): SHA256SUMS_analysis (exclusive create) binds the analysis outputs and chains every
    SHA256SUMS_<stage> of the run folder, which the runner wrote before the analysis existed."""
    names = [n for n in OUTPUTS if n != "SHA256SUMS_analysis"]
    lines = ["%s  %s" % (_sha(out / n), n) for n in names]
    if (pathlib.Path(run) / "batches.jsonl").is_file():           # v3 review r1 P3-2: bind the ledger too
        rel = "batches.jsonl" if pathlib.Path(run).resolve() == out.resolve() else str((pathlib.Path(run) / "batches.jsonl").resolve())
        lines.append("%s  %s" % (_sha(pathlib.Path(run) / "batches.jsonl"), rel))
    for f in sorted(pathlib.Path(run).glob("SHA256SUMS_*")):
        if f.name != "SHA256SUMS_analysis":
            rel = f.name if pathlib.Path(run).resolve() == out.resolve() else str(f.resolve())
            lines.append("%s  %s" % (_sha(f), rel))
    with open(out / "SHA256SUMS_analysis", "x") as fh:
        fh.write("\n".join(lines) + "\n")


def _jd(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


if __name__ == "__main__":
    sys.exit(main())
