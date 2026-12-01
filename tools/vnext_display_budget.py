"""CPU-only C1 launch projection; a planning check, never B0 qualification.

VNEXT_VRAM_PLAN names a JSON record with planned_increment_mib, basis, scope,
and evidence {path, sha256}. The bound must include the first PPO update, not
just steady allocation. Evidence is preserved and hash-bound, not reinterpreted.
Scope must describe the moving-target / schema-v2 run. The evidence JSON has
the same scope, measured_display_baseline_mib, measured_whole_gpu_peak_mib and
first_ppo_update_included: true. A new B0 measurement is required: static B0
(docs/evidence/vnext_2026-11-30/b0_run1/{run_config,summary}.json) measured
baseline 324 and peak 7244 MiB (increment 6920),
not a qualification of this run. No static-B0 fallback is supplied here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


def _number(value, name, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("%s must be a finite number" % name)
    if value < 0 or (positive and value == 0):
        raise ValueError("%s must be %s" % (name, "positive" if positive else "nonnegative"))
    return value


def project(plan_path, baseline_mib, limit_mib=7444, minibatch_size=2048, vnext_warp=0):
    """Validate declared provenance/scope and project whole-GPU use, failing closed."""
    baseline = _number(baseline_mib, "measured baseline")
    limit = _number(limit_mib, "whole-GPU limit", positive=True)
    if limit > 7444:
        raise ValueError("whole-GPU limit exceeds 7444 MiB")
    if not plan_path:
        raise ValueError("VNEXT_VRAM_PLAN is required; moving/schema-v2 B0 allocation is not yet qualified")
    path = Path(plan_path).resolve()
    raw = path.read_bytes()
    plan = json.loads(raw)
    if not isinstance(plan, dict):
        raise ValueError("VRAM plan must be a JSON object")
    required_scope = {"target_motion": "route", "observation_schema": "vnext-obs-v2", "actor_vec_dim": 40,
                      "num_envs": 128, "use_warp": True, "minibatch_size": minibatch_size,
                      "vnext_warp": vnext_warp}
    if plan.get("scope") != required_scope:
        raise ValueError("VRAM plan scope does not match moving/schema-v2 C1: %s" % required_scope)
    increment = _number(plan.get("planned_increment_mib"), "planned_increment_mib", positive=True)
    if not isinstance(plan.get("basis"), str) or not plan["basis"].strip():
        raise ValueError("VRAM plan needs the incremental bound's basis (including first PPO update)")
    evidence = plan.get("evidence", {})
    if not isinstance(evidence, dict):
        raise ValueError("VRAM plan evidence must be an object")
    source = Path(evidence["path"])
    if not source.is_absolute():
        source = path.parent / source
    source_raw = source.read_bytes()
    digest = hashlib.sha256(source_raw).hexdigest()
    if digest != evidence.get("sha256"):
        raise ValueError("VRAM plan evidence SHA-256 mismatch")
    measured = json.loads(source_raw)
    if not isinstance(measured, dict) or measured.get("scope") != required_scope:
        raise ValueError("VRAM measurement scope does not match moving/schema-v2 C1")
    if measured.get("first_ppo_update_included") is not True:
        raise ValueError("VRAM measurement must include the first PPO update")
    measured_base = _number(measured.get("measured_display_baseline_mib"), "measurement baseline")
    measured_peak = _number(measured.get("measured_whole_gpu_peak_mib"), "measurement peak", positive=True)
    measured_increment = measured_peak - measured_base
    if measured_increment <= 0 or increment < measured_increment:
        raise ValueError("planned increment must cover the positive measured peak minus baseline")
    projected = baseline + increment
    if projected > limit:
        raise ValueError("GPU baseline %.0f + planned increment %.0f = %.0f MiB exceeds %.0f MiB" %
                         (baseline, increment, projected, limit))
    return {"display_baseline_mib": baseline, "planned_increment_mib": increment,
            "projected_whole_gpu_mib": projected, "limit_mib": limit,
            "plan_path": str(path), "plan_sha256": hashlib.sha256(raw).hexdigest(),
            "basis": plan["basis"], "scope": required_scope,
            "measured_increment_mib": measured_increment,
            "evidence_path": str(source.resolve()), "evidence_sha256": digest,
            "qualification": "PLANNING_CHECK_ONLY; B0 scope/source review and run approval remain required"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--baseline-mib", type=float, required=True)
    parser.add_argument("--limit-mib", type=int, default=7444)
    parser.add_argument("--minibatch-size", type=int, choices=(1024, 2048), default=2048)
    parser.add_argument("--vnext-warp", type=int, choices=(0, 1), default=0,
                        help="vNext renderer/integrator, separate from runner --use_warp True")
    args = parser.parse_args()
    try:
        record = project(args.plan, args.baseline_mib, args.limit_mib, args.minibatch_size, args.vnext_warp)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(3, "[vnext-train] display budget refused: %s\n" % exc)
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    main()
