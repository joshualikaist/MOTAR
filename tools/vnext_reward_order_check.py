"""Reward ordering check for MOTAR vNext (spec 21.9): mean episode return of scripted behaviours on the same layouts.

Development diagnostic, not a gate: the gate version is fixed in a preregistration before training. CPU only.

    CUDA_VISIBLE_DEVICES="" python -B tools/vnext_reward_order_check.py --behaviour hover --filter R4 \
        --envs 16 --seed 7 --out ~/motar_tmp/vnext_20261130/bench_s21/order_hover.json
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from dataclasses import replace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from motar_vnext import bench as Bn   # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--behaviour", choices=Bn.BEHAVIOURS, required=True)
    ap.add_argument("--filter", default="R4")
    ap.add_argument("--envs", type=int, default=16)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--d-star", type=float, default=None, help="planner stop target override (FINAL ordering)")
    ap.add_argument("--hidden", default="occluded", choices=("occluded", "any"))
    ap.add_argument("--target-range", type=float, nargs=2, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    # pre-2026-12-01 conventions pinned (O-frame commands, straight rollouts) so the 2026-11-30 records reproduce
    cfg = Bn.BenchConfig(num_envs=a.envs, seed=a.seed, behaviour=a.behaviour, hidden=a.hidden, command_frame="O",
                         reward_filter_f_only=False)
    cfg = replace(cfg, filter_cfg=replace(cfg.filter_cfg, arc_rollouts=False))
    if a.d_star is not None:
        cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg, final_r_end_m=a.d_star))
    if a.target_range is not None:
        cfg = replace(cfg, target_dist_range=tuple(a.target_range))
    res = Bn.run_batch(cfg, filter_level=a.filter)
    sm = Bn.summarise(res)
    sm["args"] = vars(a)
    sm["returns"] = [round(float(x), 4) for x in res["return"]]
    sm["outcomes"] = [int(x) for x in res["outcome"]]
    sm["min_tdist"] = [round(float(x), 3) for x in res["min_tdist"]]
    out = pathlib.Path(os.path.expanduser(a.out))
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise SystemExit("refusing to overwrite %s" % out)
    out.write_text(json.dumps(sm, indent=1))
    print(json.dumps({k: sm[k] for k in ("behaviour", "filter", "counts", "return_mean", "detected_share")}))


if __name__ == "__main__":
    main()
