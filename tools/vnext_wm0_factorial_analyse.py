#!/usr/bin/env python3
"""Paired M1 start-rule x motion-rule analysis; missing/error scenes stay visible.

Input JSONL has seed, family, lineage, meta and m1[opt_A0..3,A_A0..3].
Each arm records t, detected, pre_detect_mass, pre_detect_logp, pre_detect_n.
The last three describe a common pre-detection sensor/viewpoint replay, not
each closed-loop arm's own observations. Missing measurements are null, n=0.
The prospective JSON plan specifies seeds, families and lineage. No gate GO is
issued: TM-v2 replication and held-out generalization are separate requirements.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


BASELINES = ("opt", "A")
METRICS = ("rmst90_s", "detect60", "detect90", "pre_detect_mass", "pre_detect_logp")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def arm_values(arm):
    t, hit = float(arm["t"]), arm["detected"]
    if not np.isfinite(t) or not 0 <= t <= 90 or not isinstance(hit, bool):
        raise ValueError("M1 requires a finite capped time in [0,90] and boolean detection")
    if not hit and t != 90:
        raise ValueError("undetected M1 must retain the 90-second censoring cap")
    n = arm["pre_detect_n"]
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("invalid pre-detection frame count")
    out = [t, float(hit and t <= 60), float(hit)]
    for name in METRICS[3:]:
        value = arm[name]
        if not n:
            if value is not None:
                raise ValueError("no pre-detection samples must be recorded as null")
            out.append(np.nan)
        else:
            value = float(value)
            if not np.isfinite(value):
                raise ValueError("non-finite pre-detection metric")
            if name == "pre_detect_mass" and not 0 <= value <= 1:
                raise ValueError("pre-detection mass outside [0,1]")
            if name == "pre_detect_logp" and value > 1e-12:
                raise ValueError("log probability exceeds zero")
            out.append(value)
    return np.asarray(out, dtype=float)


def paired_effects(matrix, key, resamples):
    """One row per scene, columns A0,A1,A2,A3. Resample entire paired rows."""
    x = np.asarray(matrix, dtype=float).reshape(-1, 4)
    keep = np.isfinite(x).all(axis=1)
    x = x[keep]
    result = {"n": int(len(x)), "excluded": int((~keep).sum()), "arms": None, "effects": {}}
    if not len(x):
        return result
    result["arms"] = dict(zip(("A0", "A1", "A2", "A3"), map(float, x.mean(axis=0))))
    values = np.column_stack(((x[:, 1]-x[:, 0]+x[:, 3]-x[:, 2])/2,
                              (x[:, 2]-x[:, 0]+x[:, 3]-x[:, 1])/2,
                              x[:, 3]-x[:, 1]-x[:, 2]+x[:, 0]))
    seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "little")
    rng = np.random.default_rng(seed)
    # Bound temporary memory even if an external record contains many scenes.
    boot, baseline_boot = [], []
    for start in range(0, resamples, 128):
        idx = rng.integers(0, len(x), size=(min(128, resamples-start), len(x)))
        boot.append(values[idx].mean(axis=1))
        baseline_boot.append(x[idx, 0].mean(axis=1))
    samples = np.concatenate(boot)
    denominators = np.concatenate(baseline_boot)
    ci = np.percentile(samples, [2.5, 97.5], axis=0)
    for i, name in enumerate(("start", "motion", "interaction")):
        delta = float(values[:, i].mean())
        relative = None
        denominator = float(x[:, 0].mean())
        if denominator != 0:
            relative = {"value": delta/denominator, "ci95": None}
            if len(x) >= 3 and (denominators != 0).all():
                relative["ci95"] = list(map(float, np.percentile(samples[:, i]/denominators, [2.5, 97.5])))
        result["effects"][name] = {"delta": delta,
                                    "ci95": [float(ci[0, i]), float(ci[1, i])] if len(x) >= 3 else None,
                                    "relative_delta_vs_A0": relative}
    return result


def stratum_keys(meta):
    d = float(meta["density"])
    if not np.isfinite(d):
        raise ValueError("invalid density")
    tercile = "sparse" if d < 0.02+0.16/3 else ("medium" if d < 0.02+0.32/3 else "dense")
    return ("all", "density:"+tercile, "kind:"+str(meta["kind"]),
            "cell:"+str(meta["structure"])+"-"+str(meta["corr"]))


def analyse(records, plan):
    seeds, families = plan["seeds"], plan["families"]
    if not seeds or not families or len(set(seeds)) != len(seeds) or len(set(families)) != len(families):
        raise ValueError("plan requires nonempty unique seeds and families")
    if any(isinstance(s, bool) or not isinstance(s, int) for s in seeds):
        raise ValueError("plan seeds must be integers")
    expected = {(f, s) for f in families for s in seeds}
    seen, valid, errors = set(), {}, []
    for row in records:
        key = (row["family"], row["seed"])
        if key not in expected or key in seen:
            raise ValueError("unexpected or duplicate family/seed: %r" % (key,))
        seen.add(key)
        if row["lineage"] != plan["lineage"]:
            raise ValueError("mixed motion lineage")
        if "error" in row:
            errors.append({"family": key[0], "seed": key[1], "error": row["error"]})
            continue
        values = {base: np.stack([arm_values(row["m1"][base+"_A"+str(a)]) for a in range(4)])
                  for base in BASELINES}
        valid[key] = (stratum_keys(row["meta"]), values)
    missing = [{"family": f, "seed": s} for f, s in sorted(expected-seen)]
    result = {"status": "COMPLETE_DESCRIPTIVE" if not missing and not errors else "INCOMPLETE",
              "lineage": plan["lineage"], "expected": len(expected), "complete_scenes": len(valid),
              "missing": missing, "errors": errors, "families": {},
              "interpretation": "Paired complete-scene DEV descriptions only; no development-value GO. "
              "TM-v2 replication and held-out retention are NOT_TESTED. A3 is the fixed-map rule oracle, "
              "not the historical generator oracle that also changed map and LOS."}
    resamples = int(plan.get("bootstrap_resamples", 2000))
    if resamples < 200:
        raise ValueError("at least 200 bootstrap resamples required")
    for family in families:
        groups = {}
        for (fam, seed), (keys, values) in sorted(valid.items()):
            if fam == family:
                for key in keys:
                    groups.setdefault(key, []).append(values)
        fs = {"expected": len(seeds), "complete_scenes": sum(f == family for f, _ in valid), "strata": {}}
        for key, rows in sorted(groups.items()):
            table = {}
            for base in BASELINES:
                matrix = np.stack([r[base] for r in rows])
                table[base] = {metric: paired_effects(matrix[:, :, j], family+"/"+key+"/"+base+"/"+metric,
                                                       resamples) for j, metric in enumerate(METRICS)}
                for effect in table[base]["rmst90_s"]["effects"].values():
                    relative = effect["relative_delta_vs_A0"]
                    effect["benefit_fraction_vs_A0"] = None if relative is None else {
                        "value": -relative["value"],
                        "ci95": None if relative["ci95"] is None else [-relative["ci95"][1], -relative["ci95"][0]]}
            fs["strata"][key] = table
        result["families"][family] = fs
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    raw_bytes, plan_bytes = a.input.read_bytes(), a.plan.read_bytes()
    inputs = {"raw": str(a.input.resolve()), "raw_sha256": hashlib.sha256(raw_bytes).hexdigest(),
              "plan": str(a.plan.resolve()), "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
              "analysis_sha256": digest(__file__)}
    records = [json.loads(line) for line in raw_bytes.splitlines() if line.strip()]
    result = analyse(records, json.loads(plan_bytes))
    # The hashes bind the captured bytes actually parsed. Fail closed on active
    # writers rather than attaching the analysis to a different final pathname.
    if digest(a.input) != inputs["raw_sha256"] or digest(a.plan) != inputs["plan_sha256"]:
        raise ValueError("input changed during analysis; freeze inputs before retrying")
    result["inputs"] = inputs
    # Refuse to overwrite any existing analysis, including a negative/partial one.
    with a.output.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
