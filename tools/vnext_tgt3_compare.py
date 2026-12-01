"""T-GT3 comparison of two vNext B0 observation digests (VNEXT_OBS_DIGEST JSON lines written by
aerial_gym/task/navrl_task/navrl_vnext.py VNextRuntime._write_digest). B0 preregistration
docs/plans/prereg_vnext_b0_v1_2026-12-01.md, section 4.4 (repository copy of the stage-3 draft
~/motar_tmp/vnext_20261130/port_stage3/tgt3_compare.py, with coverage floors and the 'differ' control added).

usage: python3 tools/vnext_tgt3_compare.py A.jsonl B.jsonl --mode twin|gt|move|det|differ [--k-max 33]
                                           [--require-modes SEARCH:N,CONFIRM:N,...]

Compared observations: k = 1 .. k_max (k = 1 is the reset observation; with horizon 32 the observations up to k = 33 come
from actions of the initial policy, before the first PPO update changes the actor of a perturbed run). Envs are compared
by index; both runs must have the same env count and every k in 1..k_max.
  twin    A and B are identical runs: every env's hash equal at every k (determinism control). FAIL -> the other modes
          on that seed are NOT_TESTABLE.
  gt      B moved the GT copies after the emulator (VNEXT_TEST_TGT3=gt): every env's hash equal at every k.
  move    B moved the hidden target and the far bars in the simulator (VNEXT_TEST_TGT3=move): per env, hashes equal at
          every k before the first k where either run has 'sensed' (target detected, or a valid depth pixel on it) or
          'farbar' (a bar beyond VNEXT_TEST_FAR_M at reset now within the render far plane). Coverage floor: >= 64 envs
          with >= 16 compared observations and >= 50 % of all env-observations compared; otherwise LOW_COVERAGE.
  det     B perturbed the DetectorOutput (positive control of the hook point): >= 32 envs differ; NOT_TESTABLE when
          fewer than 32 envs of A sensed the target at some k.
  differ  positive control of 'move' (B with VNEXT_TEST_FAR_M=5): >= 32 envs differ at some k (no stop rule).
Verdict: PASS / FAIL / NOT_TESTABLE / LOW_COVERAGE, with counts. Exit 0 only for PASS.

Mode coverage (2026-12-01, B0 review r1 P2-1: B0's window k <= 33 lay inside the start-up SCAN): every record carries
`modes_compared`, the compared env-observations per D mode of run A (the digest's 'mode' field; names of
motar_vnext/planner_a.MODE_NAMES). With require_modes {name: minimum} (CLI --require-modes, default none, so B0's
verdicts are unchanged) a twin / gt / move PASS becomes LOW_COVERAGE when a named mode has fewer compared
env-observations; with runs made under VNEXT_TEST=1 VNEXT_TEST_NOSCAN=1 (no start-up scan) and in-view starts
(VNEXT_START_OBSERVE_FRAC=1), the window covers SEARCH, CONFIRM, OBSERVE and FINAL (CPU fake task: 2 / 19 / 240 / 3 of
264 env-observations, tests/test_vnext_c1_prereqs.py).
"""
import argparse
import json
import sys

K_MAX = 33
MIN_ENVS_DIFF = 32
MOVE_MIN_ENVS, MOVE_MIN_K, MOVE_MIN_SHARE = 64, 16, 0.5
MODES = ("twin", "gt", "move", "det", "differ")
MODE_NAMES = ("SEARCH", "CONFIRM", "OBSERVE", "FINAL", "RE_SEARCH", "HOLD", "RECOVER", "SCAN")   # planner_a order


def load(path):
    with open(path) as fh:
        return {r["k"]: r for r in (json.loads(line) for line in fh if line.strip())}


def parse_require(text):
    """'SEARCH:64,OBSERVE:16' -> {'SEARCH': 64, 'OBSERVE': 16}."""
    out = {}
    for part in (text or "").split(","):
        if not part.strip():
            continue
        name, _, n = part.partition(":")
        name = name.strip().upper()
        if name not in MODE_NAMES or not n.strip().isdigit():
            raise ValueError("--require-modes takes NAME:COUNT pairs with NAME in %s, got %r" % (MODE_NAMES, part))
        out[name] = int(n)
    return out


def compare(A, B, mode, k_max=K_MAX, require_modes=None):
    """A, B: {k: record}. Returns the verdict record (dict)."""
    if mode not in MODES:
        raise ValueError("mode must be one of %s" % (MODES,))
    ks = list(range(1, k_max + 1))
    missing = [k for k in ks if k not in A or k not in B]
    if missing:
        return {"mode": mode, "verdict": "NOT_TESTABLE", "reason": "observations missing: %s" % missing[:5]}
    n = len(A[ks[0]]["env"])
    if any(len(A[k]["env"]) != n or len(B[k]["env"]) != n for k in ks):
        return {"mode": mode, "verdict": "NOT_TESTABLE", "reason": "env count differs"}
    compared, per_env, differ_envs, first_diff, stops = 0, [], [], [], 0
    mode_counts = [0] * len(MODE_NAMES)
    for e in range(n):
        c = 0
        for k in ks:
            if mode == "move" and (A[k]["sensed"][e] or B[k]["sensed"][e] or A[k]["farbar"][e] or B[k]["farbar"][e]):
                stops += 1
                break
            c += 1
            md = A[k].get("mode")
            if md is not None and 0 <= int(md[e]) < len(MODE_NAMES):
                mode_counts[int(md[e])] += 1
            if A[k]["env"][e] != B[k]["env"][e]:
                differ_envs.append(e)
                first_diff.append([e, k])
                break
        compared += c
        per_env.append(c)
    sensed_envs = sum(1 for e in range(n) if any(A[k]["sensed"][e] for k in ks))
    rec = {"mode": mode, "envs": n, "k_range": [ks[0], ks[-1]], "env_observations_compared": compared,
           "envs_differing": len(differ_envs), "first_differences": first_diff[:10], "baseline_sensed_envs": sensed_envs,
           "move_stops": stops, "modes_compared": dict(zip(MODE_NAMES, mode_counts))}
    if mode in ("twin", "gt"):
        rec["verdict"] = "PASS" if not differ_envs and compared == n * len(ks) else "FAIL"
    elif mode == "move":
        if differ_envs:
            rec["verdict"] = "FAIL"
        else:
            enough = sum(1 for c in per_env if c >= MOVE_MIN_K)
            rec["envs_with_min_compared"] = enough
            ok = enough >= MOVE_MIN_ENVS and compared >= MOVE_MIN_SHARE * n * len(ks)
            rec["verdict"] = "PASS" if ok else "LOW_COVERAGE"
    elif mode == "det":
        if sensed_envs < MIN_ENVS_DIFF:
            rec["verdict"] = "NOT_TESTABLE"
        else:
            rec["verdict"] = "PASS" if len(differ_envs) >= MIN_ENVS_DIFF else "FAIL"
    else:  # differ
        rec["verdict"] = "PASS" if len(differ_envs) >= MIN_ENVS_DIFF else "FAIL"
    if require_modes:
        short = {m: rec["modes_compared"].get(m, 0) for m, need in require_modes.items()
                 if rec["modes_compared"].get(m, 0) < need}
        rec["require_modes"] = dict(require_modes)
        if mode in ("twin", "gt", "move") and rec["verdict"] == "PASS" and short:
            rec["verdict"] = "LOW_COVERAGE"
            rec["reason"] = "modes below the required compared env-observations: %s" % short
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--mode", choices=MODES, required=True)
    ap.add_argument("--k-max", type=int, default=K_MAX)
    ap.add_argument("--require-modes", default="")
    a_ = ap.parse_args(argv)
    rec = compare(load(a_.a), load(a_.b), a_.mode, a_.k_max, parse_require(a_.require_modes))
    print(json.dumps(rec))
    return 0 if rec["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
