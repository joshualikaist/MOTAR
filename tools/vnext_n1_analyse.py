#!/usr/bin/env python3
"""N1 analysis (DEV, descriptive): reads a tools/vnext_lab.py run of tools/vnext_lab_specs/n1_episode_length.py and
writes N1_ANALYSIS.json and N1_ANALYSIS.md.

    python -B tools/vnext_n1_analyse.py RUN_DIR [--out DIR]

Arms are named POLICY_LENGTH[_Mk][_Fxx] (e.g. CTRL_120_F12; _Mk = k moving obstacles, none without it). Per arm:
success by T (an episode counts as a success only if its success time is <= T), Kaplan-Meier time to first sighting,
path length, collision by T (CRASH or TARGET_COLLISION, also without moving-obstacle crashes) per density against the
10 % bar (D-2026-12-09-1) with Clopper-Pearson 95 % intervals and the crash classes. Paired comparisons on the same
episodes (floor vs none, SEARCH vs CTRL, moving obstacles off vs on) give discordant counts, exact McNemar p (two- and
one-sided) and the Newcombe (1998, method 10) hybrid score 95 % interval of the difference, and check per episode
that both arms ran the same target route (tape digests). Also: the prefix check of every POLICY_60 arm against
POLICY_120, the route pairing of all arms, and the reading rules of the N1 plan. An episode is excluded at T when a
T-long cell would have excluded it (its route failed within the first T seconds).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re

import numpy as np
from scipy import stats

DT = 0.1
HORIZONS_S = (60, 75, 90, 120)
KM_TIMES_S = (10, 20, 30, 45, 60, 75, 90, 120)
COLLISION_BAR = 0.10
EPS = 1e-3                                  # times are float32 multiples of DT
CRASH, SUCCESS, TIMEOUT, TARGET_COLLISION, ROUTE_FAIL = 0, 3, 5, 7, -2       # outcome_reward / bench_batched codes
SEARCHING_MODES = (0, 4)                                                       # planner_a SEARCH, RE_SEARCH
ARM_NAME = re.compile(r"^([A-Z0-9]+)_(\d+)(?:_M(\d+))?(?:_F(\d+))?$")
READING = dict(length_min_gain=0.03, length_share=0.75, alpha=0.05)
RETRAIN = dict(T_s=60, alpha_one_sided=0.05, success_margin=0.05, collision_margin=0.03, collision_bar=COLLISION_BAR)
Z95 = float(stats.norm.ppf(0.975))
CI_METHOD = "Newcombe hybrid score interval for a paired difference (Newcombe 1998, method 10), 95 %"
PREFIX_KEYS = ("alive", "mode", "detected", "command_requested", "command_applied", "obs_sha256")


# ---------------------------------------------------------------------------------------------- statistics

def exact_ci(k: int, n: int, level: float = 0.95) -> list:
    """Clopper-Pearson interval."""
    if n == 0:
        return [None, None]
    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - a, k + 1, n - k))
    return [lo, hi]


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def mcnemar_one_sided(k: int, m: int) -> float:
    """P(X >= k), X ~ Bin(m, 1/2): exact one-sided McNemar p for k of m discordant pairs in the tested direction."""
    if m == 0:
        return 1.0
    return min(1.0, sum(math.comb(m, i) for i in range(k, m + 1)) / 2 ** m)


def wilson(k: int, n: int, z: float = Z95) -> tuple:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def newcombe_paired_ci(both: int, only_a: int, only_b: int, neither: int, z: float = Z95) -> list:
    """Newcombe (1998) method 10 for theta = p_a - p_b on paired data: Wilson intervals of p_a and p_b combined
    with the phi correlation of the 2 x 2 table."""
    n = both + only_a + only_b + neither
    if n == 0:
        return [None, None]
    pa, pb = (both + only_a) / n, (both + only_b) / n
    la, ua = wilson(both + only_a, n, z)
    lb, ub = wilson(both + only_b, n, z)
    denom = (both + only_a) * (only_b + neither) * (both + only_b) * (only_a + neither)
    phi = 0.0 if denom == 0 else (both * neither - only_a * only_b) / math.sqrt(denom)
    delta = math.sqrt(max(0.0, (pa - la) ** 2 - 2 * phi * (pa - la) * (ub - pb) + (ub - pb) ** 2))
    eps = math.sqrt(max(0.0, (ua - pa) ** 2 - 2 * phi * (ua - pa) * (pb - lb) + (pb - lb) ** 2))
    theta = pa - pb
    return [max(-1.0, theta - delta), min(1.0, theta + eps)]


def rate(k: int, n: int) -> dict:
    return dict(n=n, k=k, rate=k / n if n else None, ci95=exact_ci(k, n))


def kaplan_meier(times, events, horizon_s=None) -> dict:
    """Product-limit estimate of P(first sighting <= t); events False are censored at their time. sighted_by is
    None beyond horizon_s (not extrapolated)."""
    t, e = np.asarray(times, float), np.asarray(events, bool)
    order = np.lexsort((~e, t))
    t, e = t[order], e[order]
    surv, at_risk, steps = 1.0, len(t), []
    i = 0
    while i < len(t):
        j = i
        while j < len(t) and t[j] == t[i]:
            j += 1
        d = int(e[i:j].sum())
        if d:
            surv *= 1 - d / at_risk
            steps.append((float(t[i]), surv))
        at_risk -= j - i
        i = j

    def found(x):
        s = 1.0
        for time, value in steps:
            if time <= x + EPS:
                s = value
        return 1 - s
    median = next((time for time, value in steps if value <= 0.5), None)
    return dict(n=len(t), events=int(e.sum()),
                sighted_by={str(x): None if horizon_s is not None and x > horizon_s + EPS else found(x)
                            for x in KM_TIMES_S},
                median_s=median, curve=[[time, 1 - value] for time, value in steps])


# ---------------------------------------------------------------------------------------------- episodes

def load_run(run_dir: Path) -> dict:
    """{arm: [episode]} from LAB_SUMMARY.json and the cells' RESULT.json files."""
    summary = json.loads((run_dir / "LAB_SUMMARY.json").read_text())
    arms = {}
    for cell in summary["cells"]:
        path = run_dir / ("cells_" + cell["arm"]) / cell["tag"] / "RESULT.json"
        arms.setdefault(cell["arm"], []).extend(episodes(json.loads(path.read_text()), cell))
    return arms


def episodes(record: dict, cell: dict) -> list:
    per, extra = record["per_env"], record["per_env_extra"]
    names = record["crash_class_names"]
    out = []
    for e, gid in enumerate(per["gid"]):
        t = per["t_first_det"][e]
        cc = extra["crash_class"][e]
        ep = dict(key=[record["seed"], gid], cell=cell["index"], bars=record["bars"], steps=record["steps"],
                  horizon_s=record["steps"] * DT, outcome=per["native_outcome"][e], t_end=per["t_end"][e],
                  t_first_det=None if t is None or not math.isfinite(t) else float(t),
                  path_m=extra["path_m"][e], crash_class=names[cc] if cc >= 0 else None,
                  route_fail_step=extra["route_fail_step"][e],
                  tape_sha256=(extra.get("tape_sha256") or [None] * len(per["gid"]))[e],
                  tape_prefix_sha256=(extra.get("tape_prefix_sha256") or [None] * len(per["gid"]))[e])
        if "outcome" in per and (per["outcome"][e] == ROUTE_FAIL) != route_excluded(ep, ep["steps"]):
            raise ValueError("route exclusion of %s differs from the cell's" % (ep["key"],))
        out.append(ep)
    return out


def route_excluded(ep: dict, steps: int) -> bool:
    """The cell's rule (fail step <= steps) on the tape a steps-long cell would have: a fail step at or beyond
    steps does not exist in that tape (vnext_success_replay.tape_digests reads it the same way)."""
    fail = ep["route_fail_step"]
    return (fail if fail < steps else steps + 1) <= steps


def outcome_by(ep: dict, T: float):
    """None = excluded at T (route failure before T); 'running' = not ended by T; else the outcome code."""
    if T > ep["horizon_s"] + EPS:
        raise ValueError("T %.1f beyond the episode horizon %.1f" % (T, ep["horizon_s"]))
    if route_excluded(ep, int(round(T / DT))):
        return None
    if ep["outcome"] == ROUTE_FAIL or ep["t_end"] > T + EPS:
        return "running"
    return ep["outcome"]


def horizons(eps: list) -> list:
    h = min(ep["horizon_s"] for ep in eps)
    return [T for T in HORIZONS_S if T <= h + EPS]


def by_density(eps: list) -> dict:
    out = {}
    for ep in eps:
        out.setdefault(str(ep["bars"]), []).append(ep)
    return dict(sorted(out.items()), pooled=eps)


def success_curve(eps: list) -> dict:
    out = {}
    for T in horizons(eps):
        out[str(T)] = {}
        for d, group in by_density(eps).items():
            o = [outcome_by(ep, T) for ep in group]
            valid = [x for x in o if x is not None]
            out[str(T)][d] = rate(sum(x == SUCCESS for x in valid), len(valid))
    return out


def collisions(eps: list, T: float) -> dict:
    out = {}
    for d, group in by_density(eps).items():
        valid = [(ep, outcome_by(ep, T)) for ep in group]
        valid = [(ep, o) for ep, o in valid if o is not None]
        n = len(valid)
        crash = [ep for ep, o in valid if o == CRASH]
        tc = sum(o == TARGET_COLLISION for _, o in valid)
        combined = rate(len(crash) + tc, n)
        static = rate(sum(ep["crash_class"] != "moving_obstacle" for ep in crash) + tc, n)
        classes = {}
        for ep in crash:
            classes[str(ep["crash_class"])] = classes.get(str(ep["crash_class"]), 0) + 1
        out[d] = dict(combined=combined, combined_without_moving_obstacle=static, crash=rate(len(crash), n),
                      target_collision=rate(tc, n),
                      crash_classes=dict(sorted(classes.items())), bar=COLLISION_BAR,
                      above_bar=combined["rate"] is not None and combined["rate"] > COLLISION_BAR,
                      ci_above_bar=combined["ci95"][0] is not None and combined["ci95"][0] > COLLISION_BAR)
    return out


def first_sighting(eps: list) -> dict:
    out = {}
    for d, group in by_density(eps).items():
        times = [ep["t_first_det"] if ep["t_first_det"] is not None else ep["t_end"] for ep in group]
        out[d] = kaplan_meier(times, [ep["t_first_det"] is not None for ep in group],
                              min(ep["horizon_s"] for ep in group))
    return out


def path_lengths(eps: list) -> dict:
    out = {}
    for d, group in by_density(eps).items():
        group = [ep for ep in group if outcome_by(ep, ep["horizon_s"]) is not None]
        p = np.asarray([ep["path_m"] for ep in group], float)
        v = np.asarray([ep["path_m"] / max(ep["t_end"], DT) for ep in group], float)
        out[d] = dict(n=len(p), mean_m=float(p.mean()) if len(p) else None,
                      quantiles_m={q: float(np.quantile(p, float(q))) for q in ("0.1", "0.5", "0.9")} if len(p) else None,
                      mean_speed_mps=float(v.mean()) if len(v) else None)
    return out


MEASURES = (
    ("success", lambda ep, o: o == SUCCESS),
    ("collision", lambda ep, o: o in (CRASH, TARGET_COLLISION)),
    ("collision_without_moving_obstacle",
     lambda ep, o: o == TARGET_COLLISION or (o == CRASH and ep["crash_class"] != "moving_obstacle")),
)


def paired(a_eps: list, b_eps: list, T: float) -> dict:
    """a vs b on the episodes valid in both at T, per measure: counts, a - b with the Newcombe interval, exact
    McNemar p (two-sided, and one-sided for a above b and for a below b)."""
    b_index = {tuple(ep["key"]): ep for ep in b_eps}
    if set(b_index) != {tuple(ep["key"]) for ep in a_eps}:
        raise ValueError("paired arms need the same episodes")
    out = {}
    for d, group in by_density(a_eps).items():
        rows = [(ep, outcome_by(ep, T), b_index[tuple(ep["key"])]) for ep in group]
        rows = [(ea, x, eb, outcome_by(eb, T)) for ea, x, eb in rows]
        rows = [r for r in rows if r[1] is not None and r[3] is not None]
        res = {}
        for name, event in MEASURES:
            a = np.asarray([event(ea, x) for ea, x, _, _ in rows], bool)
            b = np.asarray([event(eb, y) for _, _, eb, y in rows], bool)
            both, only_a, only_b = int((a & b).sum()), int((a & ~b).sum()), int((~a & b).sum())
            res[name] = dict(n=len(rows), a=int(a.sum()), b=int(b.sum()), only_a=only_a, only_b=only_b,
                             diff=(int(a.sum()) - int(b.sum())) / len(rows) if rows else None,
                             diff_ci95=newcombe_paired_ci(both, only_a, only_b, len(rows) - both - only_a - only_b),
                             mcnemar_exact_p=mcnemar_exact(only_a, only_b),
                             p_a_above_b=mcnemar_one_sided(only_a, only_a + only_b),
                             p_a_below_b=mcnemar_one_sided(only_b, only_a + only_b))
        out[d] = res
    return out


def routes_equal(a_eps: list, b_eps: list, prefix: bool = False) -> dict:
    """Per-episode target tape digests of two arms: the full tape when both have the same length (and not prefix),
    else the 60 s prefix. Missing digests count as unequal."""
    b_index = {tuple(ep["key"]): ep for ep in b_eps}
    differ, checked = [], 0
    for ea in a_eps:
        eb = b_index.get(tuple(ea["key"]))
        full = not prefix and eb is not None and ea["steps"] == eb["steps"]
        key = "tape_sha256" if full else "tape_prefix_sha256"
        if eb is None or ea[key] is None or ea[key] != eb[key]:
            differ.append(ea["key"])
        else:
            checked += 1
    return dict(equal=not differ and checked == len(b_eps), checked=checked, differ=len(differ),
                differing=differ[:20])


def parse_arm(name: str):
    """(policy, length s, floor tag, moving obstacles tag) or None; a missing tag is None."""
    m = ARM_NAME.match(name)
    if m is None:
        return None
    tag = lambda g: None if m.group(g) is None else int(m.group(g))
    return m.group(1), int(m.group(2)), tag(4), tag(3)


def comparisons(arms: dict) -> dict:
    parsed = {name: parse_arm(name) for name in arms}
    parsed = {name: p for name, p in parsed.items() if p is not None}
    out = {}
    for name, (policy, length, floor, moving) in parsed.items():
        if floor is not None and moving is None:
            base = "%s_%d" % (policy, length)
            if base in arms:
                out["%s_vs_%s" % (name, base)] = dict(kind="floor_vs_none", a=name, b=base)
        if moving is not None and floor is None:
            base = "%s_%d" % (policy, length)
            if base in arms:
                out["%s_vs_%s" % (base, name)] = dict(kind="moving_off_vs_on", a=base, b=name)
    for name, (policy, length, floor, moving) in parsed.items():
        if policy == "SEARCH":
            other = name.replace("SEARCH_", "CTRL_", 1)
            if other in arms:
                out["%s_vs_%s" % (name, other)] = dict(kind="search_vs_ctrl", a=name, b=other)
    for c in out.values():
        c["routes"] = routes_equal(arms[c["a"]], arms[c["b"]])
        c["ci_method"] = CI_METHOD
        c["by_T"] = {str(T): paired(arms[c["a"]], arms[c["b"]], T) for T in horizons(arms[c["a"]] + arms[c["b"]])}
    return out


def route_pairing(arms: dict) -> dict:
    """Every arm against the first arm: same target route per episode (60 s prefix digests)."""
    names = sorted(arms)
    if not names:
        return dict(equal=True, arms={})
    ref = names[0]
    rows = {name: routes_equal(arms[name], arms[ref], prefix=True) for name in names[1:]}
    return dict(reference=ref, equal=all(r["equal"] for r in rows.values()), arms=rows)


def telemetry(run_dir: Path, arm: str, index: int):
    path = run_dir / ("cells_" + arm) / ("%s_%d" % (arm, index)) / "telemetry.npz"
    return None if not path.exists() else dict(np.load(path))


def prefix_checks(run_dir: Path, arms: dict) -> dict:
    """POLICY_60 against POLICY_120: outcome by 60 s per episode, and the first 600 telemetry rows."""
    out = {}
    for name in arms:
        p = parse_arm(name)
        if p is None or p[1] != 60 or p[2] is not None or p[3] is not None or ("%s_120" % p[0]) not in arms:
            continue
        long_name = "%s_120" % p[0]
        long = {tuple(ep["key"]): ep for ep in arms[long_name]}
        differ = [ep["key"] for ep in arms[name] if outcome_by(ep, 60) != outcome_by(long[tuple(ep["key"])], 60)
                  and not (outcome_by(ep, 60) == TIMEOUT and outcome_by(long[tuple(ep["key"])], 60) == "running")]
        rows = {}
        for index in sorted({ep["cell"] for ep in arms[name]}):
            a, b = telemetry(run_dir, name, index), telemetry(run_dir, long_name, index)
            if a is None or b is None:
                continue
            steps = int(round(60 / DT))
            equal = {k: bool(np.array_equal(a[k][:steps], b[k][:steps])) for k in PREFIX_KEYS if k in a and k in b}
            last = np.where(a["outcome"][steps - 1] == TIMEOUT, -1, a["outcome"][steps - 1])
            equal["outcome"] = bool(np.array_equal(a["outcome"][:steps - 1], b["outcome"][:steps - 1])
                                    and np.array_equal(last, b["outcome"][steps - 1]))
            rows[str(index)] = equal
        routes = routes_equal(arms[name], arms[long_name])
        out["%s_vs_%s" % (name, long_name)] = dict(
            episodes=len(arms[name]), routes=routes, valid=routes["equal"], outcome_by_60_differ=len(differ),
            differing=differ[:20], telemetry=rows,
            equal=routes["equal"] and not differ and all(all(v.values()) for v in rows.values()))
    return out


def search_speeds(run_dir: Path, arms: dict) -> dict:
    """Mean horizontal requested / applied speed over alive SEARCH and RE_SEARCH steps (telemetry, when saved)."""
    out = {}
    for name, eps in arms.items():
        req, app = [], []
        for index in sorted({ep["cell"] for ep in eps}):
            t = telemetry(run_dir, name, index)
            if t is None or "command_requested" not in t or "mode" not in t:
                continue
            m = t["alive"].astype(bool) & np.isin(t["mode"], SEARCHING_MODES)
            req.append(np.linalg.norm(t["command_requested"][..., :2], axis=-1)[m])
            if "command_applied" in t:
                app.append(np.linalg.norm(t["command_applied"][..., :2], axis=-1)[m])
        if req:
            r = np.concatenate(req)
            out[name] = dict(steps=int(r.size), requested_mean_mps=float(r.mean()) if r.size else None,
                             applied_mean_mps=float(np.concatenate(app).mean()) if app and r.size else None)
    return out


# ---------------------------------------------------------------------------------------------- reading rules

def reading(result: dict) -> dict:
    """The N1 plan's descriptive DEV reading rules, per policy (pooled success, no floor; collisions per density)."""
    out = {}
    arms = result["arms"]
    for name, arm in arms.items():
        p = parse_arm(name)
        if p is None or p[1] != 120 or p[2] is not None or p[3] is not None:
            continue
        curve = {int(T): v["pooled"]["rate"] for T, v in arm["success_by_T"].items()}
        if 120 not in curve:
            out[p[0]] = dict(gain_60_to_120=None, length="NOT_EVALUATED_SHORT_EPISODES", speed=None)
            continue
        gain = curve[120] - curve[60]
        if gain < READING["length_min_gain"]:
            length = "LENGTH_NO_GAIN_KEEP_60S"
        else:
            T = next(T for T in (75, 90, 120) if curve[T] >= curve[120] - (1 - READING["length_share"]) * gain)
            length = "TRAIN_EPISODE_%dS" % T
            if any(v["above_bar"] for d, v in arm["collision_by_T"][str(T)].items() if d != "pooled"):
                length += "_COLLISION_ABOVE_BAR"
        speed = None
        key = "%s_120_F12_vs_%s" % (p[0], name)
        if key in result["comparisons"]:
            s = result["comparisons"][key]["by_T"]["120"]["pooled"]["success"]
            floor_arm = arms["%s_120_F12" % p[0]]
            unsafe = any(v["above_bar"] for d, v in floor_arm["collision_by_T"]["120"].items() if d != "pooled")
            if not result["comparisons"][key]["routes"]["equal"]:
                speed = "INVALID_PAIRING"
            elif s["only_a"] > s["only_b"] and s["mcnemar_exact_p"] < READING["alpha"]:
                speed = "SPEED_FLOOR_UNSAFE" if unsafe else "SPEED_INCENTIVE_SUPPORTED"
            elif s["only_b"] > s["only_a"] and s["mcnemar_exact_p"] < READING["alpha"]:
                speed = "SPEED_FLOOR_HARMS"
            else:
                speed = "SPEED_NO_DETECTED_EFFECT"
        out[p[0]] = dict(gain_60_to_120=gain, length=length, speed=speed)
    moving = {key: retrain(c, arms[c["a"]]) for key, c in result["comparisons"].items()
              if c["kind"] == "moving_off_vs_on"}
    return dict(rules=READING, retrain_rule=RETRAIN, per_policy=out, moving_obstacles=moving,
                scope="DEV, descriptive; one run, 512 validation episodes; a label suggests the next training "
                      "setting, it decides nothing")


def retrain(c: dict, off_arm: dict) -> dict:
    """Moving obstacles off (a) vs on (b) at RETRAIN["T_s"], per density, one-sided on degradation of a."""
    T = str(RETRAIN["T_s"])
    if not c["routes"]["equal"]:
        return dict(T_s=RETRAIN["T_s"], label="INVALID_PAIRING", reasons=["target routes differ or are unchecked"])
    indicated, unresolved = [], []
    for d, v in c["by_T"][T].items():
        if d == "pooled":
            continue
        s = v["success"]
        if s["p_a_below_b"] < RETRAIN["alpha_one_sided"]:
            indicated.append("%s success lower without moving obstacles (one-sided p %.3g)" % (d, s["p_a_below_b"]))
        if s["diff_ci95"][0] is None or s["diff_ci95"][0] < -RETRAIN["success_margin"]:
            unresolved.append("%s success lower bound %s" % (d, s["diff_ci95"][0]))
        for measure in ("collision", "collision_without_moving_obstacle"):
            k = v[measure]
            if k["p_a_above_b"] < RETRAIN["alpha_one_sided"]:
                indicated.append("%s %s higher without moving obstacles (one-sided p %.3g)"
                                 % (d, measure, k["p_a_above_b"]))
            if k["diff_ci95"][1] is None or k["diff_ci95"][1] > RETRAIN["collision_margin"]:
                unresolved.append("%s %s upper bound %s" % (d, measure, k["diff_ci95"][1]))
        bar = off_arm["collision_by_T"][T][d]
        if bar["above_bar"]:
            indicated.append("%s combined collision %.3f above the %.0f %% bar without moving obstacles"
                             % (d, bar["combined"]["rate"], 100 * RETRAIN["collision_bar"]))
    if indicated:
        return dict(T_s=RETRAIN["T_s"], label="RETRAIN_INDICATED", reasons=indicated)
    if unresolved:
        return dict(T_s=RETRAIN["T_s"], label="INCONCLUSIVE", reasons=unresolved)
    return dict(T_s=RETRAIN["T_s"], label="NO_DEGRADATION_DETECTED", reasons=[])


# ---------------------------------------------------------------------------------------------- report

def analyse(run_dir: Path) -> dict:
    arms = load_run(run_dir)
    result = dict(run_dir=str(run_dir), dt=DT, horizons_s=list(HORIZONS_S), collision_bar=COLLISION_BAR, arms={})
    for name, eps in arms.items():
        result["arms"][name] = dict(
            episodes=len(eps), horizon_s=eps[0]["horizon_s"], success_by_T=success_curve(eps),
            collision_by_T={str(T): collisions(eps, T) for T in horizons(eps)},
            first_sighting_km=first_sighting(eps), path=path_lengths(eps))
    result["comparisons"] = comparisons(arms)
    result["route_pairing"] = route_pairing(arms)
    result["prefix"] = prefix_checks(run_dir, arms)
    result["search_speed"] = search_speeds(run_dir, arms)
    result["reading"] = reading(result)
    return result


def pct(x):
    return "-" if x is None else "%.1f" % (100 * x)


def markdown(result: dict) -> str:
    lines = ["# N1 analysis (DEV, descriptive)", "", "Run: `%s`" % result["run_dir"], "",
             "## Success by T (pooled, % [exact 95 % CI], n)", "",
             "| Arm | " + " | ".join("%d s" % T for T in result["horizons_s"]) + " |",
             "|---|" + "---|" * len(result["horizons_s"])]
    for name, arm in result["arms"].items():
        cells = []
        for T in result["horizons_s"]:
            v = arm["success_by_T"].get(str(T), {}).get("pooled")
            cells.append("-" if v is None else "%s [%s, %s] n=%d" % (pct(v["rate"]), pct(v["ci95"][0]),
                                                                    pct(v["ci95"][1]), v["n"]))
        lines.append("| %s | %s |" % (name, " | ".join(cells)))
    lines += ["", "## Collision (CRASH + TARGET_COLLISION) at each arm's horizon, bar %d %%" % (100 * COLLISION_BAR),
              "", "| Arm | Density | Combined % [95 % CI] | Crash | TC | Crash classes | Above bar |",
              "|---|---|---|---|---|---|---|"]
    for name, arm in result["arms"].items():
        T = str(max(int(x) for x in arm["collision_by_T"]))
        for d, v in arm["collision_by_T"][T].items():
            c = v["combined"]
            lines.append("| %s | %s | %s [%s, %s] | %d | %d | %s | %s |" % (
                name, d, pct(c["rate"]), pct(c["ci95"][0]), pct(c["ci95"][1]), v["crash"]["k"],
                v["target_collision"]["k"], json.dumps(v["crash_classes"]), "yes" if v["above_bar"] else "no"))
    lines += ["", "## First sighting (Kaplan-Meier, pooled) and path", "",
              "| Arm | Median s | Sighted by 60 s % | Sighted by 120 s % | Path mean m | Mean speed m/s |",
              "|---|---|---|---|---|---|"]
    for name, arm in result["arms"].items():
        km, path = arm["first_sighting_km"]["pooled"], arm["path"]["pooled"]
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            name, "-" if km["median_s"] is None else "%.1f" % km["median_s"], pct(km["sighted_by"]["60"]),
            pct(km["sighted_by"]["120"]) if arm["horizon_s"] >= 120 - EPS else "-",
            "-" if path["mean_m"] is None else "%.1f" % path["mean_m"],
            "-" if path["mean_speed_mps"] is None else "%.2f" % path["mean_speed_mps"]))
    lines += ["", "## Paired comparisons (pooled, exact McNemar)", "",
              "| Comparison | T s | Success a/b (only a, only b) p | Collision a/b (only a, only b) p |",
              "|---|---|---|---|"]
    for name, c in result["comparisons"].items():
        for T, v in c["by_T"].items():
            s, k = v["pooled"]["success"], v["pooled"]["collision"]
            lines.append("| %s | %s | %d/%d (%d, %d) %.3g | %d/%d (%d, %d) %.3g |" % (
                name, T, s["a"], s["b"], s["only_a"], s["only_b"], s["mcnemar_exact_p"],
                k["a"], k["b"], k["only_a"], k["only_b"], k["mcnemar_exact_p"]))
    moving = [(name, c) for name, c in result["comparisons"].items() if c["kind"] == "moving_off_vs_on"]
    if moving:
        lines += ["", "## Moving obstacles off (a) vs on (b), per density", "",
                  "Difference a - b in pp with the %s; exact McNemar p two-sided / one-sided for a worse." % CI_METHOD,
                  "", "| Comparison | Routes | T s | Density | n | Measure | a | b | Diff [CI] | only a, only b "
                  "| p | p worse |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for name, c in moving:
            for T, v in c["by_T"].items():
                for d, row in v.items():
                    for measure, _ in MEASURES:
                        m = row[measure]
                        worse = m["p_a_below_b"] if measure == "success" else m["p_a_above_b"]
                        lines.append("| %s | %s | %s | %s | %d | %s | %d | %d | %s [%s, %s] | %d, %d | %.3g | %.3g |" % (
                            name, "equal" if c["routes"]["equal"] else "INVALID", T, d, m["n"], measure, m["a"],
                            m["b"], pct(m["diff"]), pct(m["diff_ci95"][0]), pct(m["diff_ci95"][1]), m["only_a"],
                            m["only_b"], m["mcnemar_exact_p"], worse))
    pairing = result.get("route_pairing")
    if pairing:
        lines += ["", "## Target route pairing (60 s prefix digests against %s)" % pairing.get("reference"), "",
                  "- %s" % ("all arms EQUAL" if pairing["equal"] else "MISMATCH: %s" % json.dumps(
                      {k: v["differ"] for k, v in pairing["arms"].items() if not v["equal"]}))]
    lines += ["", "## Prefix check (60 s arm vs the first 60 s of the 120 s arm)", ""]
    for name, v in result["prefix"].items():
        lines.append("- %s: %s (outcome-by-60 differences %d of %d; telemetry cells %s)" % (
            name, "INVALID (target routes differ)" if not v["valid"] else "EQUAL" if v["equal"] else "DIFFERS",
            v["outcome_by_60_differ"], v["episodes"],
            json.dumps(v["telemetry"])))
    if result["search_speed"]:
        lines += ["", "## Search speed (alive SEARCH / RE_SEARCH steps)", ""]
        for name, v in result["search_speed"].items():
            lines.append("- %s: requested %.2f m/s, applied %s m/s (%d steps)" % (
                name, v["requested_mean_mps"] or 0.0,
                "-" if v["applied_mean_mps"] is None else "%.2f" % v["applied_mean_mps"], v["steps"]))
    lines += ["", "## Reading (plan rules, descriptive)", ""]
    for policy, v in result["reading"]["per_policy"].items():
        lines.append("- %s: gain 60->120 s %s pp; %s; %s" % (policy, pct(v["gain_60_to_120"]), v["length"],
                                                           v["speed"]))
    for key, v in result["reading"]["moving_obstacles"].items():
        lines.append("- %s at %d s: %s%s" % (key, v["T_s"], v["label"],
                                             "" if not v["reasons"] else " (%s)" % "; ".join(v["reasons"])))
    lines += ["", result["reading"]["scope"], ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--out", type=Path, help="output folder (default: the run folder)")
    args = parser.parse_args(argv)
    out = args.out or args.run_dir
    out.mkdir(parents=True, exist_ok=True)
    result = analyse(args.run_dir)
    (out / "N1_ANALYSIS.json").write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    (out / "N1_ANALYSIS.md").write_text(markdown(result))
    print(json.dumps(result["reading"]["per_policy"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
