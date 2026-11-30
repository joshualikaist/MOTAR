"""Filter v2 (R6) and RECOVER bench comparison for MOTAR vNext (development, not a gate; 2026-11-30).

One run = one arm x one layout seed (N envs, planner A, 60 s). Arms (planner A identical in every arm: its reach grid
keeps the 0.60 m free sphere; only F and D change):

  R4_base            R4, RECOVER off, OBSERVE clearance limit off  (the stage-1 pipeline; reproduces the deadlock)
  R4_D2              R4 + RECOVER + OBSERVE clearance limit         (D changes only)
  R6fs060_D2         R6, free sphere 0.60 + D changes
  R6fs020_D2         R6, free sphere 0.20 + D changes
  R6fs060_noD        R6, free sphere 0.60, D unchanged              (filter change only)
  R6fs060_nohold_D2  R6, free sphere 0.60, occupied hold off + D    (diagnostic: close-range voxel erosion)
  R6orc_D2           R6_ORACLE (same rule on GT distances, true position and delay) + D
  R6fs060_REC        R6, free sphere 0.60 + RECOVER only           (attribution of the D changes)
  R6fs060_CL         R6, free sphere 0.60 + OBSERVE clearance limit only
  R6orc_noD          R6_ORACLE, D unchanged

CPU only. Refuses to overwrite its output.

    CUDA_VISIBLE_DEVICES="" python -B tools/vnext_filter_v2_bench.py --arm R6fs020_D2 --seed 1 --envs 8 \
        --out ~/motar_tmp/vnext_20261130/filter_v2/R6fs020_D2_s1.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
from dataclasses import replace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch                                   # noqa: E402

from motar_vnext import bench as Bn            # noqa: E402
from motar_vnext import outcome_reward as OR   # noqa: E402

SOURCES = ("motar_vnext/safety_filter.py", "motar_vnext/planner_a.py", "motar_vnext/pipeline.py",
           "motar_vnext/bench.py", "motar_vnext/local_map.py", "tools/vnext_filter_v2_bench.py")

# arm -> (filter level, free sphere, occupied hold s, D changes on) or, with 5 entries, (..., RECOVER on, clearance
# limit on) for the attribution arms
ARMS = {
    "R4_base": ("R4", 0.60, 10.0, False),
    "R4_D2": ("R4", 0.60, 10.0, True),
    "R6fs060_D2": ("R6", 0.60, 10.0, True),
    "R6fs020_D2": ("R6", 0.20, 10.0, True),
    "R6fs060_noD": ("R6", 0.60, 10.0, False),
    "R6fs060_nohold_D2": ("R6", 0.60, 0.0, True),
    "R6orc_D2": ("R6_ORACLE", 0.60, 10.0, True),
    "R6fs060_REC": ("R6", 0.60, 10.0, True, False),
    "R6fs060_CL": ("R6", 0.60, 10.0, False, True),
    "R6orc_noD": ("R6_ORACLE", 0.60, 10.0, False),
}


def arm_config(arm: str, seed: int, envs: int, episode_s: float) -> tuple[Bn.BenchConfig, str]:
    level, fs, hold, rec = ARMS[arm][:4]
    clr = ARMS[arm][4] if len(ARMS[arm]) > 4 else rec
    # pre-2026-12-01 conventions pinned so the development records reproduce: O-frame commands, straight rollouts,
    # no start-up scan (BenchConfig / FilterConfig defaults changed for X2-F: command_frame "H", arc_rollouts True)
    cfg = Bn.BenchConfig(num_envs=envs, seed=seed, behaviour="planner", episode_s=episode_s,
                         reach_free_sphere_r_m=0.60, command_frame="O", reward_filter_f_only=False)
    cfg = replace(cfg, filter_cfg=replace(cfg.filter_cfg, level=level, free_sphere_r_m=fs, occ_hold_s=hold,
                                          arc_rollouts=False),
                  planner_cfg=replace(cfg.planner_cfg, recover_enable=rec, observe_clear_limit=clr))
    return cfg, level


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance() -> dict:
    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:                                         # noqa: BLE001
            return "UNAVAILABLE"
    return {"head": git("rev-parse", "HEAD"), "dirty_sources": git("status", "--porcelain", "--", *SOURCES),
            "sha256": {s: _sha(ROOT / s) for s in SOURCES}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=sorted(ARMS), required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--envs", type=int, default=8)
    ap.add_argument("--episode-s", type=float, default=60.0)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = pathlib.Path(os.path.expanduser(a.out))
    if out.exists():
        raise SystemExit("refusing to overwrite %s" % out)
    prov = provenance()                       # hashed at start: the code this process imported
    torch.set_num_threads(a.threads)
    cfg, level = arm_config(a.arm, a.seed, a.envs, a.episode_s)
    t0 = time.time()
    res = Bn.run_batch(cfg, filter_level=level)
    wall = time.time() - t0
    sm = Bn.summarise(res)
    rec = {
        "unit": "vnext filter v2 bench comparison (development, not a gate)", "arm": a.arm, "args": vars(a),
        "arm_def": dict(zip(("level", "free_sphere_r_m", "occ_hold_s", "recover", "observe_clear_limit"),
                            tuple(ARMS[a.arm][:4]) + (ARMS[a.arm][4] if len(ARMS[a.arm]) > 4 else ARMS[a.arm][3],))),
        "planner_reach_free_sphere_r_m": 0.60, "provenance": prov, "wall_s": wall,
        "host": {"omp_threads": os.environ.get("OMP_NUM_THREADS"), "note": "shared cores possible; timing limited"},
        "ms_per_step": 1000.0 * res["wall_s"] / max(1, res["steps"]), "summary": sm,
        "per_env": {
            "outcome": [OR.OUTCOME_NAMES[int(x)] if int(x) >= 0 else "running" for x in res["outcome"]],
            "t_end": [round(float(x), 2) for x in res["t_end"]],
            "t_first_det": [None if x != x else round(float(x), 2) for x in res["t_first_det"].tolist()],
            "t_first_final": [None if x != x else round(float(x), 2) for x in res["t_first_final"].tolist()],
            "min_clear": [round(float(x), 4) for x in res["min_clear"]],
            "min_tdist": [round(float(x), 3) for x in res["min_tdist"]],
            "no_feasible_steps": [int(x) for x in res["no_feasible_steps"]],
            "recover_steps": [int(x) for x in res["recover_steps"]],
            "hold_steps": [int(x) for x in res["hold_steps"]],
            "recover_entries": [int(x) for x in res["recover_entries"]],
            "recover_exits": [int(x) for x in res["recover_exits"]],
            "recover_timeouts": [int(x) for x in res["recover_timeouts"]],
            "interv_steps": [int(x) for x in res["interv_steps"]],
            "alive_steps": [int(x) for x in res["alive_steps"]],
            "pre_final_steps": [int(x) for x in res["pre_final_steps"]],
            "pre_final_interv_steps": [int(x) for x in res["pre_final_interv_steps"]],
            "intervention_mean_mps": [round(float(x), 4) for x in res["intervention_mean"]],
            "reason_counts": res["reason_counts"].tolist(),
            "inside_soft_steps": [int(x) for x in res["inside_soft_steps"]],
            "inside_hard_steps": [int(x) for x in res["inside_hard_steps"]],
            "return": [round(float(x), 3) for x in res["return"]],
            "delay_steps": [int(x) for x in res["delay_steps"]],
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1))
    print(json.dumps({"arm": a.arm, "seed": a.seed, "counts": sm["counts"], "detected": sm["detected_share"],
                      "nf_steps_mean": sm["no_feasible_steps_mean"], "recover_s": sm["recover_time_s_mean"],
                      "interv_share": sm["intervention_share_mean"], "ms_per_step": rec["ms_per_step"]}))


if __name__ == "__main__":
    main()
