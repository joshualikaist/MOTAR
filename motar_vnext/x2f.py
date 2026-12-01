"""X2-F: the safety-filter ladder experiment on the CPU bench (preregistration PREREG_PATH; draft kept outside the
repository until it is frozen). Arms, requesters, the common D layer, the preregistered cells, the per-episode record of
one cell, and the analysis (rates with Wilson intervals, paired bootstrap and exact McNemar for arm contrasts, validity
checks and the decision rules D1-D5). Pure torch + standard library; no Isaac Gym, no GPU.

Run with tools/vnext_x2f_run.py (sealed-seed guard, resume, host-fault stop); analyse with tools/vnext_x2f_analyse.py.

Definitions (fixed by the preregistration; see there for the reasons):
- Arms = filter level + settings; every arm runs with the same D layer (D_LAYER) and the same requester per block.
- Requesters Q1-Q4, QS, QH. Scripted requesters (reckless, strafe_blind, hover) are not controlled by D's modes except
  the start-up scan, which the non-learned layer applies to every requester (D-2026-12-01-2).
- Episode: one layout (seed, env index). Pairing: every arm of one requester sees the same layouts and noise streams.
- Deadlock (primary liveness): bench.deadlock_flags (a run >= 5 s of zero executed horizontal command caused by the
  non-learned layer: F's NO_FEASIBLE, D's HOLD, or another F intervention while the requester asked to move; or the
  episode ends in HOLD). SCAN steps excluded.
- Intervention share (pre-FINAL): steps with an F reason other than NONE or a D override (RECOVER / HOLD) / steps,
  before the first FINAL entry, SCAN steps excluded; mean over episodes with at least one such step.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import math
import zlib

import torch

from motar_vnext import bench as Bn
from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF

PREREG_PATH = "docs/plans/prereg_vnext_x2f_v1_2026-12-01.md"
SEALED_SEEDS = tuple(range(62001, 62009))
SEALED_SEEDS_HALF = SEALED_SEEDS[:4]
SEALED_SEEDS_QUARTER = SEALED_SEEDS[:2]
VALIDATION_SEEDS = tuple(range(62105, 62109))      # r3 (option A); 62101-62104 were looked at in r2
RETIRED_VALIDATION_SEEDS = tuple(range(62101, 62105))
SEALED_ENVS = 32
VALIDATION_ENVS = 8
EPISODE_S = 60.0
BOOT_N = 10000
ALPHA_ONE_SIDED = 0.025

# decision margins (preregistration section 6)
D2_CRASH_MARGIN = 0.030
D2C_SHARE_MAX = 0.10
D3_CRASH_MARGIN = 0.010
D4_CRASH_MARGIN = 0.010
V_KNOWN_BAD_MIN = 0.50
V_DEADLOCK_MIN = 0.10


@dataclass(frozen=True)
class Arm:
    name: str
    level: str
    free_sphere_r_m: float = 0.20        # R6's SOFT free sphere (D-2026-12-01-2); other levels ignore it
    occ_hold_s: float = 10.0
    role: str = ""


ARMS = {a.name: a for a in (
    Arm("OFF", "OFF", role="filter-OFF arm (user rule 2026-11-25)"),
    Arm("S0", "S0", role="S3-W filter as evaluated (riskcap + blind cap)"),
    Arm("S0b", "S0b", role="speed only, stopping distance"),
    Arm("R1", "R1", role="+ direction (straight stopping corridor, frame grid)"),
    Arm("R2", "R2", role="+ prediction (arc rollout, frame grid)"),
    Arm("R3", "R3", role="+ invalid depth as an obstacle at MinZ"),
    Arm("R4", "R4", role="persistent map, unknown blocks (grid free sphere 0.60)"),
    Arm("R5", "R5", role="R4 + target keep-out"),
    Arm("R6", "R6", role="filter v2 (candidate default), free sphere 0.20"),
    Arm("R6_fs60", "R6", free_sphere_r_m=0.60, role="R6 with free sphere 0.60 (D3)"),
    Arm("R6_nohold", "R6", occ_hold_s=0.0, role="R6 without the occupied hold (D4)"),
    Arm("ORACLE_I", "R6_ORACLE", role="information oracle (GT geometry, true pose, true delay)"),
    Arm("ORACLE_L", "R6_ORACLE_L", role="latency oracle (estimated map, true delay)"),
)}


@dataclass(frozen=True)
class Requester:
    name: str
    behaviour: str
    v_search_mps: float = 1.2
    reach_check: bool = False
    role: str = ""


REQUESTERS = {q.name: q for q in (
    Requester("Q1", "planner", role="planner A, own reach check off (primary)"),
    Requester("Q2", "planner", v_search_mps=1.5, role="Q1 at the 1.5 m/s command cap (rank stability)"),
    Requester("Q3", "reckless", role="straight along the start heading, camera fixed (known-bad control)"),
    Requester("Q4", "strafe_blind", role="sideways, camera on the start heading (unknown space)"),
    Requester("QS", "planner", reach_check=True, role="planner A as deployed (reach grid 0.60; D2c)"),
    Requester("QH", "hover", role="hover (positive control of the crash metric)"),
)}

# D layer common to every arm (preregistration 3.5). Validation variants change one setting each.
D_LAYER = {"recover_enable": True, "observe_clear_limit": False, "scan_enable": True}
D_VARIANTS = {
    "D0": {},
    "D_norec": {"recover_enable": False},
    "D_cl": {"observe_clear_limit": True},
    "D_noscan": {"scan_enable": False},
}
BENCH_COMMON = {"end_at_final": True, "command_frame": "H", "reach_free_sphere_r_m": 0.60, "deadlock_run_s": 5.0}


@dataclass(frozen=True)
class Cell:
    block: str
    arm: str
    requester: str
    seed: int
    dvar: str = "D0"

    @property
    def cell_id(self) -> str:
        return "%s__%s__%s__%s__s%d" % (self.block, self.arm, self.requester, self.dvar, self.seed)

    @property
    def group(self) -> tuple:
        return (self.arm, self.requester, self.dvar)


# sealed blocks: (block, requester, arms, seeds)
SEALED_BLOCKS = (
    ("B1", "Q1", ("OFF", "R4", "R6", "ORACLE_I"), SEALED_SEEDS),
    ("B2", "QS", ("R6",), SEALED_SEEDS),
    ("B3", "Q1", ("S0", "S0b", "R1", "R2", "R3", "R5", "R6_fs60", "R6_nohold", "ORACLE_L"), SEALED_SEEDS_HALF),
    ("B4", "Q2", ("OFF", "R4", "R6"), SEALED_SEEDS_HALF),
    ("B4", "Q3", ("OFF", "R4", "R6"), SEALED_SEEDS_HALF),
    ("B4", "Q4", ("OFF", "R4", "R6", "R6_fs60"), SEALED_SEEDS_HALF),
    ("B5", "QH", ("OFF",), SEALED_SEEDS_QUARTER),
)
# validation cells (VALIDATION_SEEDS, 8 envs): the D-layer settings (variants under Q1 x R6 and Q1 x R4) and one cell
# per validity check / decision input, end to end
VALIDATION_BLOCKS = (
    ("V1", "Q1", ("R6",), ("D0", "D_norec", "D_cl", "D_noscan")),
    ("V1", "Q1", ("R4",), ("D0", "D_norec")),
    ("V2", "Q1", ("OFF", "ORACLE_I", "ORACLE_L", "R6_fs60"), ("D0",)),
    ("V2", "QS", ("R6",), ("D0", "D_cl")),
    ("V2", "Q3", ("OFF", "R6"), ("D0",)),
    ("V2", "Q4", ("R6", "R6_fs60"), ("D0",)),
    ("V2", "QH", ("OFF",), ("D0",)),
)


def preregistered_cells(which: str = "sealed") -> list:
    if which == "sealed":
        return [Cell(b, a, q, s) for b, q, arms, seeds in SEALED_BLOCKS for a in arms for s in seeds]
    if which == "validation":
        return [Cell(b, a, q, s, d) for b, q, arms, dvars in VALIDATION_BLOCKS for a in arms for d in dvars
                for s in VALIDATION_SEEDS]
    raise ValueError(which)


def cell_config(cell: Cell, envs: int, episode_s: float = EPISODE_S) -> tuple:
    """(BenchConfig, filter level) of a cell."""
    arm, req = ARMS[cell.arm], REQUESTERS[cell.requester]
    d = {**D_LAYER, **D_VARIANTS[cell.dvar]}
    cfg = Bn.BenchConfig(num_envs=int(envs), seed=int(cell.seed), behaviour=req.behaviour, episode_s=float(episode_s),
                         **BENCH_COMMON)
    pc = replace(cfg.planner_cfg, v_search_mps=req.v_search_mps, reach_check=req.reach_check, **d)
    fc = replace(cfg.filter_cfg, level=arm.level, free_sphere_r_m=arm.free_sphere_r_m, occ_hold_s=arm.occ_hold_s,
                 arc_rollouts=True)
    return replace(cfg, planner_cfg=pc, filter_cfg=fc), arm.level


def config_dict(cfg) -> dict:
    return asdict(cfg)


def _opt(x):
    x = float(x)
    return None if x != x else round(x, 3)


def episode_record(res: dict) -> dict:
    """Column-wise per-episode record of one bench batch (bench.run_batch output)."""
    n = int(res["outcome"].numel())
    dt = float(res["dt"])
    names = [OR.OUTCOME_NAMES[int(x)] if int(x) >= 0 else "running" for x in res["outcome"]]
    dl = Bn.deadlock_flags(res)
    nh = Bn.deadlock_flags(res, "nfhold")
    pre = res["pre_final_steps"]
    pre_share = [round(float(res["pre_final_interv_steps"][i]) / int(pre[i]), 6) if int(pre[i]) > 0 else None
                 for i in range(n)]
    em = [PA.MODE_NAMES[int(m)] if int(m) >= 0 else "running" for m in res["end_mode"]]
    rc = res["reason_counts"]
    L = lambda k: [int(x) for x in res[k]]                       # noqa: E731
    return {
        "n": n, "outcome": names,
        "crash": [o == "crash" for o in names], "contact": [o == "contact" for o in names],
        "out_of_bounds": [o == "out_of_bounds" for o in names], "final_reached": [o == "final_reached" for o in names],
        "timeout": [o == "timeout" for o in names],
        "deadlock": [bool(x) for x in dl], "deadlock_nfhold": [bool(x) for x in nh],
        "deadlock_run_max_s": [round(int(x) * dt, 3) for x in res["deadlock_run_max_steps"]],
        "deadlock_runs_ge5": L("deadlock_runs_ge"), "nfhold_run_max_s": [round(int(x) * dt, 3)
                                                                         for x in res["nfhold_run_max_steps"]],
        "end_mode": em, "t_end": [round(float(x), 3) for x in res["t_end"]],
        "t_first_det": [_opt(x) for x in res["t_first_det"]], "t_first_final": [_opt(x) for x in res["t_first_final"]],
        "t_first_move": [_opt(x) for x in res["t_first_move"]],
        "no_feasible_steps": L("no_feasible_steps"), "escape_steps": [int(x) for x in rc[:, SF.REASON_ESCAPE]],
        "reason_counts": rc.tolist(), "interv_steps": L("interv_steps"), "share_steps": L("share_steps"),
        "pre_final_steps": L("pre_final_steps"), "pre_final_interv_steps": L("pre_final_interv_steps"),
        "pre_final_share": pre_share, "pre_search_steps": L("pre_search_steps"),
        "pre_search_interv_steps": L("pre_search_interv_steps"), "pre_track_steps": L("pre_track_steps"),
        "pre_track_interv_steps": L("pre_track_interv_steps"),
        "intervention_mean_mps": [round(float(x), 5) for x in res["intervention_mean"]],
        "min_clear": [round(float(x), 4) for x in res["min_clear"]],
        "min_tdist": [round(float(x), 4) for x in res["min_tdist"]],
        "inside_soft_steps": L("inside_soft_steps"), "inside_hard_steps": L("inside_hard_steps"),
        "recover_entries": L("recover_entries"), "recover_exits": L("recover_exits"),
        "recover_timeouts": L("recover_timeouts"), "recover_steps": L("recover_steps"), "hold_steps": L("hold_steps"),
        "scan_steps": L("scan_steps"), "scan_entries": L("scan_entries"), "scan_done": L("scan_done"),
        "scan_timeouts": L("scan_timeouts"), "delay_steps": L("delay_steps"),
        "tau_v": [round(float(x), 4) for x in res["tau_v"]], "start_occluded": [bool(x) for x in res["start_occluded"]],
    }


def run_cell(cell: Cell, envs: int, episode_s: float = EPISODE_S) -> tuple:
    """Play one cell. Returns (episode record, run facts, BenchConfig)."""
    cfg, level = cell_config(cell, envs, episode_s)
    res = Bn.run_batch(cfg, filter_level=level)
    facts = {"steps": int(res["steps"]), "wall_s": float(res["wall_s"]),
             "ms_per_step": 1000.0 * float(res["wall_s"]) / max(1, int(res["steps"])), "filter_level": level,
             "behaviour": cfg.behaviour, "planner_like": bool(res["planner_like"]),
             "command_frame": res["command_frame"], "end_at_final": bool(res["end_at_final"])}
    return episode_record(res), facts, cfg


# ---- statistics ---------------------------------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.959963984540054) -> list:
    if n <= 0:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value (binomial on the discordant pairs)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2.0 ** n
    return min(1.0, 2.0 * tail)


def paired_bootstrap(a: list, b: list, name: str, n_boot: int = BOOT_N) -> dict:
    """Paired difference mean(a - b) over episodes (a, b numeric or bool, same layouts in the same order): point,
    percentile interval [2.5, 97.5] % from n_boot resamples of episodes (torch generator seeded from `name`)."""
    if len(a) != len(b):
        raise ValueError("unpaired vectors: %d vs %d" % (len(a), len(b)))
    n = len(a)
    if n == 0:
        return {"n": 0, "diff": None, "lo": None, "hi": None}
    d = torch.tensor([float(x) - float(y) for x, y in zip(a, b)], dtype=torch.float64)
    g = torch.Generator().manual_seed(zlib.crc32(name.encode()) & 0x7FFFFFFF)
    idx = torch.randint(0, n, (n_boot, n), generator=g)
    means = d[idx].mean(-1)
    q = torch.quantile(means, torch.tensor([ALPHA_ONE_SIDED, 1 - ALPHA_ONE_SIDED], dtype=torch.float64))
    return {"n": n, "diff": float(d.mean()), "lo": float(q[0]), "hi": float(q[1]), "n_boot": n_boot,
            "seed_name": name}


def km_median(times: list, events: list):
    """Kaplan-Meier median of event times with right censoring (None if the curve never reaches 0.5)."""
    pts = sorted(zip(times, events))
    n_risk = len(pts)
    s = 1.0
    i = 0
    while i < len(pts):
        t = pts[i][0]
        d = c = 0
        while i < len(pts) and pts[i][0] == t:
            d += int(pts[i][1])
            c += int(not pts[i][1])
            i += 1
        if d:
            s *= 1.0 - d / n_risk
            if s <= 0.5:
                return t
        n_risk -= d + c
    return None


# ---- aggregation --------------------------------------------------------------------------------------------------
def _key(c: dict):
    return (c["cell"]["arm"], c["cell"]["requester"], c["cell"].get("dvar", "D0"))


def group_episodes(cells: list) -> dict:
    """{(arm, requester, dvar): {'seeds': [...], 'layouts': [(seed, env)], column: [...]}} ordered by seed."""
    out = {}
    for c in sorted(cells, key=lambda c: (_key(c), c["cell"]["seed"])):
        g = out.setdefault(_key(c), {"seeds": [], "layouts": []})
        ep = c["episodes"]
        g["seeds"].append(c["cell"]["seed"])
        g["layouts"] += [(c["cell"]["seed"], e) for e in range(ep["n"])]
        for k, v in ep.items():
            if isinstance(v, list):
                g.setdefault(k, []).extend(v)
    return out


def group_metrics(g: dict) -> dict:
    n = len(g["layouts"])

    def rate(col):
        k = sum(bool(x) for x in g[col])
        return {"k": k, "n": n, "rate": k / n if n else None, "ci95": wilson(k, n)}
    shares = [x for x in g["pre_final_share"] if x is not None]
    srch = [a / b for a, b in zip(g["pre_search_interv_steps"], g["pre_search_steps"]) if b > 0]
    trk = [a / b for a, b in zip(g["pre_track_interv_steps"], g["pre_track_steps"]) if b > 0]
    mc = sorted(g["min_clear"])
    q = (lambda f: mc[min(len(mc) - 1, int(round(f * (len(mc) - 1))))]) if mc else (lambda f: None)
    det = [x is not None for x in g["t_first_det"]]
    tdet = [x if x is not None else te for x, te in zip(g["t_first_det"], g["t_end"])]
    soft_eps = sum(1 for s in g["inside_soft_steps"] if s > 0)
    return {
        "n": n, "seeds": g["seeds"], "crash": rate("crash"), "contact": rate("contact"),
        "out_of_bounds": rate("out_of_bounds"), "final_reached": rate("final_reached"), "timeout": rate("timeout"),
        "deadlock": rate("deadlock"), "deadlock_nfhold": rate("deadlock_nfhold"),
        "no_feasible_episode": {"k": sum(1 for x in g["no_feasible_steps"] if x > 0), "n": n},
        "pre_final_share_mean": (sum(shares) / len(shares)) if shares else None, "pre_final_share_n": len(shares),
        "pre_final_share_search_mean": (sum(srch) / len(srch)) if srch else None,
        "pre_final_share_track_mean": (sum(trk) / len(trk)) if trk else None,
        "intervention_mean_mps": sum(g["intervention_mean_mps"]) / n if n else None,
        "min_clear_q": {"q00": q(0.0), "q10": q(0.1), "q50": q(0.5)},
        "inside_soft_episodes": soft_eps, "inside_hard_episodes": sum(1 for s in g["inside_hard_steps"] if s > 0),
        "escape_steps_total": sum(g["escape_steps"]),
        "escape_steps_in_soft_episodes": sum(e for e, s in zip(g["escape_steps"], g["inside_soft_steps"]) if s > 0),
        "recover": {"entries": sum(g["recover_entries"]), "exits": sum(g["recover_exits"]),
                    "timeouts": sum(g["recover_timeouts"]), "time_s_mean": 0.1 * sum(g["recover_steps"]) / max(1, n),
                    "hold_time_s_mean": 0.1 * sum(g["hold_steps"]) / max(1, n)},
        "scan": {"time_s_mean": 0.1 * sum(g["scan_steps"]) / max(1, n), "entries": sum(g["scan_entries"]),
                 "done": sum(g["scan_done"]), "timeouts": sum(g["scan_timeouts"])},
        "detected_share": sum(det) / n if n else None, "t_first_det_km_median_s": km_median(tdet, det),
        "deadlock_run_max_s_mean": sum(g["deadlock_run_max_s"]) / n if n else None,
    }


def contrast(groups: dict, a: tuple, b: tuple, col: str) -> dict:
    """Paired a - b on column col over the layouts both groups share (bool -> rate difference)."""
    ga, gb = groups.get(a), groups.get(b)
    if ga is None or gb is None:
        return {"missing": [x for x, g in ((a, ga), (b, gb)) if g is None]}
    ia = {lay: i for i, lay in enumerate(ga["layouts"])}
    ib = {lay: i for i, lay in enumerate(gb["layouts"])}
    common = [lay for lay in ga["layouts"] if lay in ib]
    va = [ga[col][ia[x]] for x in common]
    vb = [gb[col][ib[x]] for x in common]
    out = paired_bootstrap(va, vb, "%s|%s|%s" % ("/".join(a), "/".join(b), col))
    bb = sum(1 for x, y in zip(va, vb) if bool(x) and not bool(y))
    cc = sum(1 for x, y in zip(va, vb) if bool(y) and not bool(x))
    out.update({"a": list(a), "b": list(b), "col": col, "discordant_a_only": bb, "discordant_b_only": cc,
                "mcnemar_p": mcnemar_exact(bb, cc)})
    return out


def _g(arm, req, dvar="D0"):
    return (arm, req, dvar)


def pareto(points: dict, eps: float = 1e-9) -> list:
    """Non-dominated arms; points {arm: (crash, deadlock, -final_reached, share)} (all minimised; differences below
    eps are ties, so float summation order cannot decide dominance)."""
    out = []
    for a, pa in points.items():
        if any(x is None for x in pa):
            continue
        dom = False
        for b, pb in points.items():
            if b == a or any(x is None for x in pb):
                continue
            if all(y <= x + eps for x, y in zip(pa, pb)) and any(y < x - eps for x, y in zip(pa, pb)):
                dom = True
                break
        if not dom:
            out.append(a)
    return sorted(out)


def decisions(groups: dict, cells_meta: dict, preflight: dict | None = None) -> dict:
    """Validity (D1) and decision rules D2-D5 of the preregistration (section 6-7). Labels are CONDITIONAL until the
    independent results review."""
    M = {k: group_metrics(g) for k, g in groups.items()}
    v = {}
    problems = []
    # V1 known-bad: OFF x Q3 crashes in >= 50 % of its episodes
    m = M.get(_g("OFF", "Q3"))
    v["V1_known_bad_OFF_Q3"] = None if m is None else {"crash_rate": m["crash"]["rate"],
                                                       "pass": m["crash"]["rate"] >= V_KNOWN_BAD_MIN}
    # V2 positive control: OFF x QH crashes in 0 episodes
    m = M.get(_g("OFF", "QH"))
    v["V2_hover_no_crash"] = None if m is None else {"crash_k": m["crash"]["k"], "n": m["n"],
                                                     "pass": m["crash"]["k"] == 0 and m["n"] > 0}
    # V3 deadlock metric non-vacuous: R4 x Q1 deadlock >= 10 %
    m = M.get(_g("R4", "Q1"))
    v["V3_deadlock_R4_Q1"] = None if m is None else {"deadlock_rate": m["deadlock"]["rate"],
                                                     "pass": m["deadlock"]["rate"] >= V_DEADLOCK_MIN}
    # V4 R6 escape sanity: >= 1 ESCAPE step in R6 episodes that were inside SOFT (over the R6 x Q* groups)
    soft = esc = 0
    for (arm, _, dv), mm in M.items():
        if arm == "R6" and dv == "D0":
            soft += mm["inside_soft_episodes"]
            esc += mm["escape_steps_in_soft_episodes"]
    v["V4_r6_escape"] = {"inside_soft_episodes": soft, "escape_steps": esc,
                         "pass": (esc >= 1) if soft > 0 else None}
    # V5 tests on the run's commit (recorded by the launch procedure in OUT/preflight.json)
    v["V5_tests"] = None if preflight is None else {"pass": bool(preflight.get("tests_pass")),
                                                     "record": preflight}
    # V6 host faults
    faulted = [cid for cid, mt in cells_meta.items() if mt.get("host_fault")]
    unrec = [cid for cid, mt in cells_meta.items() if mt.get("kernel_log_unrecorded")]
    v["V6_host"] = {"fault_cells": faulted, "unrecorded_cells": unrec}
    for key in ("V1_known_bad_OFF_Q3", "V2_hover_no_crash"):
        if v[key] is None:
            problems.append("%s: cell group missing" % key)
        elif not v[key]["pass"]:
            problems.append("%s: FAIL" % key)
    if v["V4_r6_escape"]["pass"] is False:
        problems.append("V4_r6_escape: FAIL")
    if v["V5_tests"] is not None and not v["V5_tests"]["pass"]:
        problems.append("V5_tests: FAIL")
    if faulted:
        validity = "VOID_HOST_FAULT"
    elif problems:
        validity = "INVALID"
    elif unrec or v["V5_tests"] is None:
        validity = "LIMITED_VALIDITY"
    else:
        validity = "VALID"
    out = {"validity": validity, "validity_problems": problems, "validity_checks": v, "metrics": {
        "/".join(k): mm for k, mm in sorted(M.items())}}
    if validity in ("VOID_HOST_FAULT", "INVALID"):
        out.update({"D2": "NOT_INTERPRETED", "D3": "NOT_INTERPRETED", "D4": "NOT_INTERPRETED", "D5": None})
        return out
    C = {}

    def con(a, b, col, name):
        C[name] = contrast(groups, a, b, col)
        return C[name]
    # D2 adopt R6 (Q1 primary; rank stability Q2-Q4; D2c under QS)
    c_crash = con(_g("R6", "Q1"), _g("R4", "Q1"), "crash", "R6-R4|Q1|crash")
    c_dl = con(_g("R6", "Q1"), _g("R4", "Q1"), "deadlock", "R6-R4|Q1|deadlock")
    rank = {}
    for q in ("Q2", "Q3", "Q4"):
        cc = con(_g("R6", q), _g("R4", q), "crash", "R6-R4|%s|crash" % q)
        cd = con(_g("R6", q), _g("R4", q), "deadlock", "R6-R4|%s|deadlock" % q)
        ok = None if ("missing" in cc or "missing" in cd) else (cc["diff"] <= D2_CRASH_MARGIN and cd["diff"] <= 0.0)
        rank[q] = {"crash_diff": cc.get("diff"), "deadlock_diff": cd.get("diff"), "pass": ok}
    qs = M.get(_g("R6", "QS"))
    d2 = {"D2a_crash_hi": c_crash.get("hi"), "D2b_deadlock_hi": c_dl.get("hi"), "rank": rank,
          "D2c_share": None if qs is None else qs["pre_final_share_mean"]}
    v3 = v["V3_deadlock_R4_Q1"]
    if "missing" in c_crash or "missing" in c_dl or any(r["pass"] is None for r in rank.values()) or qs is None:
        d2["label"] = "INCOMPLETE"
    elif v3 is None or not v3["pass"]:
        d2["label"] = "NOT_TESTED"            # deadlock contrast uninformative: D2 cannot be ADOPT
    else:
        a_ok = c_crash["hi"] <= D2_CRASH_MARGIN
        b_ok = c_dl["hi"] < 0.0 and all(r["pass"] for r in rank.values())
        c_ok = d2["D2c_share"] is not None and d2["D2c_share"] <= D2C_SHARE_MAX
        d2.update({"D2a": a_ok, "D2b": b_ok, "D2c": c_ok})
        d2["label"] = ("ADOPT" if c_ok else "ADOPT_BLOCKED_BY_INTERVENTION") if (a_ok and b_ok) else "NOT_ADOPTED"
    out["D2"] = d2
    # D3 free sphere (Q1 and Q4)
    c3c = con(_g("R6_fs60", "Q1"), _g("R6", "Q1"), "crash", "fs60-R6|Q1|crash")
    c3d = con(_g("R6_fs60", "Q1"), _g("R6", "Q1"), "deadlock", "fs60-R6|Q1|deadlock")
    c3q = con(_g("R6_fs60", "Q4"), _g("R6", "Q4"), "crash", "fs60-R6|Q4|crash")
    if any("missing" in c for c in (c3c, c3d, c3q)):
        out["D3"] = {"label": "INCOMPLETE"}
    else:
        rep = c3c["hi"] <= D3_CRASH_MARGIN and c3d["hi"] < 0.0 and c3q["hi"] <= D3_CRASH_MARGIN
        out["D3"] = {"label": "FS_060_ADOPTED" if rep else "FS_020_KEPT", "crash_hi_Q1": c3c["hi"],
                     "deadlock_hi_Q1": c3d["hi"], "crash_hi_Q4": c3q["hi"]}
    # D4 occupied hold (Q1)
    c4c = con(_g("R6_nohold", "Q1"), _g("R6", "Q1"), "crash", "nohold-R6|Q1|crash")
    c4d = con(_g("R6_nohold", "Q1"), _g("R6", "Q1"), "deadlock", "nohold-R6|Q1|deadlock")
    if any("missing" in c for c in (c4c, c4d)):
        out["D4"] = {"label": "INCOMPLETE"}
    else:
        drop = c4c["hi"] <= D4_CRASH_MARGIN and c4d["hi"] < 0.0
        out["D4"] = {"label": "HOLD_DROPPED" if drop else "HOLD_KEPT", "crash_hi": c4c["hi"], "deadlock_hi": c4d["hi"]}
    # D5 ladder report (no verdict): Pareto set under Q1 and the oracle gaps
    pts = {}
    for arm in ("OFF", "S0", "S0b", "R1", "R2", "R3", "R4", "R5", "R6", "R6_fs60", "R6_nohold"):
        mm = M.get(_g(arm, "Q1"))
        if mm is not None:
            pts[arm] = (mm["crash"]["rate"], mm["deadlock"]["rate"], -mm["final_reached"]["rate"],
                        mm["pre_final_share_mean"])
    gaps = {}
    for orc in ("ORACLE_I", "ORACLE_L"):
        for col in ("crash", "deadlock", "final_reached"):
            gaps["R6-%s|%s" % (orc, col)] = con(_g("R6", "Q1"), _g(orc, "Q1"), col, "R6-%s|Q1|%s" % (orc, col))
    out["D5"] = {"pareto_Q1": pareto(pts), "points_Q1": pts, "oracle_gaps": gaps}
    out["contrasts"] = C
    return out


def validation_summary(groups: dict) -> dict:
    """Validation run: metrics per group and the D-layer variant contrasts under Q1 x R6 / R4 and QS x R6 (no
    decision; reasons recorded in the preregistration)."""
    M = {"/".join(k): group_metrics(g) for k, g in sorted(groups.items())}
    C = {}
    for arm, req, var in (("R6", "Q1", "D_norec"), ("R6", "Q1", "D_cl"), ("R6", "Q1", "D_noscan"),
                          ("R4", "Q1", "D_norec"), ("R6", "QS", "D_cl")):
        for col in ("crash", "deadlock", "final_reached"):
            C["%s/%s:%s-D0|%s" % (arm, req, var, col)] = contrast(groups, _g(arm, req, var), _g(arm, req), col)
    return {"metrics": M, "variant_contrasts": C}
