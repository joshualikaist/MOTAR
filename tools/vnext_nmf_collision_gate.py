#!/usr/bin/env python3
"""Collision gate for the hybrid NMF claim (amendment A3, 2026-12-03). Standard library only.

The frozen analyzer `vnext_nmf_analyse.py` (sha256 3107dc08...) builds `claim.verdict` from the four endpoint
conditions only. Amendment A3 (`docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/
NMF_COLLISION_CRITERION_A3_2026-12-03.md`) adds a collision gate, fixed before any phase-2 output exists:

    the `hyb` arm's total closed-loop collisions over all test_ho scenes (seeds 400000..400299), M1 plus M2 on LOST
    scenes, must equal 0. Final verdict = SUPPORTED only if the analyzer's claim.verdict is SUPPORTED AND the gate
    is PASS; otherwise NOT_SUPPORTED. Collisions of every other arm are reported, never gated.

This tool does not change or re-run the analyzer. It reads the evaluation records (exact integer counts) and the
analyzer's summary, cross-checks them, and refuses (exit 2) on any missing, malformed or out-of-scope input.

    python -B tools/vnext_nmf_collision_gate.py gate --records eval_test_ho.jsonl --summary NMF_SUMMARY.json \
        --analyzer vnext_nmf_analyse.py --out COLLISION_GATE.json
    python -B tools/vnext_nmf_collision_gate.py baserate --out BASERATE.json wm0/out/*.jsonl

Exit codes: 0 gate evaluated (the verdict is in the output), 2 refused, 3 output already exists.
"""
import argparse
import hashlib
import json
import math
import os
import sys

CRITERION_ID = "NMF_COLLISION_CRITERION_A3_2026-12-03"
ANALYZER_SHA256 = "3107dc0802ade9ad26a175a8da71c2cb9a1aa0d3fe282d0e678429ca832838b8"
SPLIT = "test_ho"
SEEDS = tuple(range(400000, 400300))
GATE_ARM = "hyb"
VERDICT_ARMS = ("hyb", "A", "C")           # arms the analyzer's claim.verdict depends on; must be complete
CLAIM_PARTS = ("hyb-A|OL_m2_nll", "hyb-A|M2_rmst", "hyb-C|OL_m2_nll", "hyb-C|M2_rmst")
ENDPOINT_KEYS = ("M1_rmst", "M2_rmst", "OL_m1_nll", "OL_m2_nll")   # recomputed to tie the summary to the records
RUN_LABEL = "DEV (amendment A1); this gate does not make the run judgment evidence"
EXIT_OK, EXIT_REFUSED, EXIT_EXISTS = 0, 2, 3


class Refusal(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(paths):
    recs = []
    for p in paths:
        with open(p) as f:
            for i, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    recs.append(json.loads(line))
                except ValueError as e:
                    raise Refusal("%s line %d is not JSON: %s" % (p, i, e))
    return recs


def _count(value, where):
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refusal("%s: collisions is %r, not an integer" % (where, value))
    if value < 0:
        raise Refusal("%s: collisions is negative (%d)" % (where, value))
    return value


def tally(records, arm):
    """Exact closed-loop collision counts of one arm. Raises Refusal on any missing or malformed entry.

    M1: every scene. M2: exactly the scenes with m2_status == "LOST" (the analyzer's rule); an M2 entry on a non-LOST
    scene, or a LOST scene without one, is refused."""
    out = dict(m1_episodes=0, m1_collisions=0, m2_episodes=0, m2_collisions=0, colliding=[])
    for r in records:
        seed = r.get("seed")
        for key in ("m1", "m2", "m2_status"):
            if key not in r:
                raise Refusal("seed %s: record has no %r" % (seed, key))
        if not isinstance(r["m1"], dict) or not isinstance(r["m2"], dict):
            raise Refusal("seed %s: m1/m2 are not objects" % seed)
        if r["m2_status"] not in ("LOST", "NO_LOSS"):
            raise Refusal("seed %s: m2_status %r" % (seed, r["m2_status"]))
        phases = [("m1", True), ("m2", r["m2_status"] == "LOST")]
        for ph, required in phases:
            ep = r[ph].get(arm)
            if not required:
                if ep is not None:
                    raise Refusal("seed %s: %s entry for %s on a %s scene" % (seed, ph, arm, r["m2_status"]))
                continue
            if not isinstance(ep, dict):
                raise Refusal("seed %s: no %s entry for arm %s" % (seed, ph, arm))
            if "collisions" not in ep:
                raise Refusal("seed %s: %s/%s has no collisions field" % (seed, ph, arm))
            c = _count(ep["collisions"], "seed %s %s/%s" % (seed, ph, arm))
            out[ph + "_episodes"] += 1
            out[ph + "_collisions"] += c
            if c:
                out["colliding"].append(dict(seed=seed, phase=ph.upper(), collisions=c))
    out["total_collisions"] = out["m1_collisions"] + out["m2_collisions"]
    return out


def check_scope(records):
    if not records:
        raise Refusal("no records")
    for r in records:
        if not isinstance(r, dict):
            raise Refusal("a record is not a JSON object")
        if isinstance(r.get("seed"), bool) or not isinstance(r.get("seed"), int):
            raise Refusal("seed %r is not an integer" % (r.get("seed"),))
    seeds = [r.get("seed") for r in records]
    if len(set(seeds)) != len(seeds):
        raise Refusal("duplicate seeds")
    bad = sorted({str(r.get("split")) for r in records} - {SPLIT})
    if bad:
        raise Refusal("records outside split %s: %s" % (SPLIT, bad))
    if set(seeds) != set(SEEDS):
        missing = sorted(set(SEEDS) - set(seeds))
        extra = sorted(set(seeds) - set(SEEDS), key=str)
        raise Refusal("seed set is not test_ho 400000..400299: %d missing (first %s), %d extra (first %s)" % (
            len(missing), missing[:3], len(extra), extra[:3]))
    errs = [r["seed"] for r in records if r.get("errors")]
    if errs:
        raise Refusal("%d records carry evaluation errors (first seeds %s)" % (len(errs), errs[:3]))


def _close(a, b):
    return abs(a - b) <= 1e-6 * max(1.0, abs(b))


def endpoint_means(records, arm):
    """Per-arm means of the analyzer's endpoints, recomputed exactly as vnext_nmf_analyse.scene_endpoints does."""
    vals = {k: [] for k in ENDPOINT_KEYS}
    for r in records:
        if arm in r["m1"]:
            vals["M1_rmst"].append(r["m1"][arm]["t"])
        if r.get("m2_status") == "LOST" and arm in r["m2"]:
            vals["M2_rmst"].append(r["m2"][arm]["t"])
        for ph in ("m1", "m2"):
            c = (r.get("ol_" + ph) or {}).get(arm)
            if c and c.get("logp"):
                vals["OL_%s_nll" % ph].append(-sum(c["logp"]) / len(c["logp"]))
    return {k: ((sum(v) / len(v)) if v else None, len(v)) for k, v in vals.items()}


def scene_endpoint(r, arm, key):
    if key == "M2_rmst":
        return r["m2"][arm]["t"] if (r.get("m2_status") == "LOST" and arm in r["m2"]) else None
    c = (r.get("ol_m2") or {}).get(arm)                                  # OL_m2_nll
    return -sum(c["logp"]) / len(c["logp"]) if (c and c.get("logp")) else None


def check_claim_contrasts(summary, records):
    """Review r2 P3-A: each claim part must equal (CI upper < 0) of its summary contrast, and that contrast's paired
    mean and n must match the records. The bootstrap CI bounds themselves are not recomputed."""
    contrasts = summary.get("contrasts")
    if not isinstance(contrasts, dict):
        raise Refusal("summary has no contrasts")
    for part in CLAIM_PARTS:
        pair, key = part.split("|")
        ref = pair.split("-")[1]
        c = contrasts.get(part)
        if not (isinstance(c, list) and len(c) == 4):
            raise Refusal("summary contrast %s missing or malformed" % part)
        mean, lo, hi, n = c
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (mean, lo, hi)):
            raise Refusal("summary contrast %s has non-numeric values" % part)
        if summary["claim"]["parts"][part] != bool(hi < 0):
            raise Refusal("claim part %s disagrees with its contrast (upper %r)" % (part, hi))
        d = []
        for r in records:
            a, b = scene_endpoint(r, GATE_ARM, key), scene_endpoint(r, ref, key)
            if a is not None and b is not None:
                d.append(a - b)
        if n != len(d):
            raise Refusal("summary contrast %s n=%r, records give %d" % (part, n, len(d)))
        if len(d) >= 2:
            exp = sum(d) / len(d)
            if math.isnan(mean) or abs(mean - exp) > 1e-9 * max(1.0, abs(exp)):
                raise Refusal("summary contrast %s mean %r != %r recomputed from the records: summary is not from "
                              "these records" % (part, mean, exp))


def check_summary(summary, records, tallies):
    if not isinstance(summary, dict):
        raise Refusal("summary is not a JSON object")
    claim = summary.get("claim")
    if not isinstance(claim, dict) or "verdict" not in claim or "parts" not in claim:
        raise Refusal("summary has no claim.verdict / claim.parts")
    if claim["verdict"] not in ("SUPPORTED", "NOT_SUPPORTED"):
        raise Refusal("claim.verdict %r" % claim["verdict"])
    parts = claim["parts"]
    if not isinstance(parts, dict) or sorted(parts) != sorted(CLAIM_PARTS) or \
            not all(isinstance(v, bool) for v in parts.values()):
        raise Refusal("claim.parts is not exactly the four boolean pre-registered conditions")
    if (claim["verdict"] == "SUPPORTED") != all(parts.values()):
        raise Refusal("claim.verdict disagrees with claim.parts")
    check_claim_contrasts(summary, records)
    if summary.get("n_scenes") != len(records):
        raise Refusal("summary n_scenes %r != %d records" % (summary.get("n_scenes"), len(records)))
    if summary.get("errors"):
        raise Refusal("summary reports evaluation errors")
    means = summary.get("means")
    if not isinstance(means, dict):
        raise Refusal("summary has no means")
    for arm, t in tallies.items():
        if not isinstance(t, dict):
            continue
        m = means.get(arm)
        if not isinstance(m, dict):
            raise Refusal("summary has no means for arm %s" % arm)
        for ph, key in (("m1", "M1_coll"), ("m2", "M2_coll")):
            v = m.get(key)
            if not (isinstance(v, list) and len(v) == 2):
                raise Refusal("summary means[%s][%s] missing or malformed" % (arm, key))
            mean, n = v
            if n != t[ph + "_episodes"]:
                raise Refusal("summary means[%s][%s] n=%r, records give %d" % (arm, key, n, t[ph + "_episodes"]))
            if n == 0:
                if mean is not None:
                    raise Refusal("summary means[%s][%s] has a mean with n=0" % (arm, key))
            elif mean is None or not isinstance(mean, (int, float)) or math.isnan(mean) or \
                    not _close(mean * n, t[ph + "_collisions"]):
                raise Refusal("summary means[%s][%s] mean %r x n %d != records total %d" % (
                    arm, key, mean, n, t[ph + "_collisions"]))
    # Tie the summary to these records: the endpoints behind claim.verdict must match (review r1 P1-1).
    for arm in VERDICT_ARMS:
        try:
            exp = endpoint_means(records, arm)
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            raise Refusal("arm %s endpoints cannot be recomputed from the records: %r" % (arm, e))
        for key, (mean, n) in exp.items():
            v = means[arm].get(key)
            if not (isinstance(v, list) and len(v) == 2):
                raise Refusal("summary means[%s][%s] missing or malformed" % (arm, key))
            if v[1] != n:
                raise Refusal("summary means[%s][%s] n=%r, records give %d" % (arm, key, v[1], n))
            if mean is None:
                if v[0] is not None:
                    raise Refusal("summary means[%s][%s] has a mean with n=0" % (arm, key))
            elif not isinstance(v[0], (int, float)) or isinstance(v[0], bool) or math.isnan(v[0]) or \
                    abs(v[0] - mean) > 1e-9 * max(1.0, abs(mean)):
                raise Refusal("summary means[%s][%s] %r != %r recomputed from the records: summary is not from "
                              "these records" % (arm, key, v[0], mean))


def evaluate(records, summary):
    """Return the gate result dict, or raise Refusal."""
    check_scope(records)
    arms = sorted({a for r in records for ph in ("m1", "m2") for a in (r.get(ph) or {})})
    for a in VERDICT_ARMS:
        if a not in arms:
            raise Refusal("arm %s absent from the records" % a)
    tallies = {}
    for a in arms:
        try:
            tallies[a] = tally(records, a)
        except Refusal as e:
            if a in VERDICT_ARMS:
                raise
            tallies[a] = "NOT_RECORDED: %s" % e
    check_summary(summary, records, tallies)
    hyb = tallies[GATE_ARM]
    gate = "PASS" if hyb["total_collisions"] == 0 else "FAIL"
    analyzer = summary["claim"]["verdict"]
    final = "SUPPORTED" if (analyzer == "SUPPORTED" and gate == "PASS") else "NOT_SUPPORTED"
    return dict(criterion=CRITERION_ID, run_label=RUN_LABEL, split=SPLIT, n_scenes=len(records), gate_arm=GATE_ARM,
                gate_rule="hyb total collisions (M1 all scenes + M2 LOST scenes) == 0",
                hyb_total_collisions=hyb["total_collisions"], collision_gate=gate,
                analyzer_claim_verdict=analyzer, analyzer_claim_parts=summary["claim"]["parts"],
                final_verdict=final, per_arm=tallies,
                note="other arms are reported only; the gate reads the hyb arm alone")


def baserate(paths):
    """Descriptive collision counts of earlier record files (WM-0 / WM-0A). M2 counted on LOST scenes only, as in the
    NMF analyzer; M2 entries on non-LOST scenes are counted separately."""
    files = {}
    for p in paths:
        recs = load_jsonl([p])
        arms = {}
        for r in recs:
            lost = r.get("m2_status") == "LOST"
            for ph in ("m1", "m2"):
                for a, ep in (r.get(ph) or {}).items():
                    s = arms.setdefault(a, dict(m1_episodes=0, m1_collisions=0, m2_episodes=0, m2_collisions=0,
                                                m2_non_lost_entries=0, not_recorded=0, colliding=[]))
                    if not isinstance(ep, dict) or "collisions" not in ep:
                        s["not_recorded"] += 1
                        continue
                    c = _count(ep["collisions"], "%s seed %s %s/%s" % (p, r.get("seed"), ph, a))
                    if ph == "m2" and not lost:
                        s["m2_non_lost_entries"] += 1
                        if c:
                            s["colliding"].append(dict(seed=r.get("seed"), phase="M2_NON_LOST", collisions=c))
                        continue
                    s[ph + "_episodes"] += 1
                    s[ph + "_collisions"] += c
                    if c:
                        s["colliding"].append(dict(seed=r.get("seed"), phase=ph.upper(), collisions=c))
        files[os.path.abspath(p)] = dict(sha256=sha256(p), scenes=len(recs),
                                         total_collisions=sum(s["m1_collisions"] + s["m2_collisions"]
                                                              for s in arms.values()),
                                         arms=arms)
    return dict(kind="descriptive_base_rate", files=files,
                scenes=sum(f["scenes"] for f in files.values()),
                total_collisions=sum(f["total_collisions"] for f in files.values()))


def _write_new(path, obj):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gate")
    g.add_argument("--records", nargs="+", required=True)
    g.add_argument("--summary", required=True)
    g.add_argument("--analyzer", required=True, help="path of vnext_nmf_analyse.py; must match the pinned sha256")
    g.add_argument("--out", required=True)
    b = sub.add_parser("baserate")
    b.add_argument("--out", required=True)
    b.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    if not os.path.isdir(os.path.dirname(os.path.abspath(a.out))):
        print(json.dumps(dict(state="REFUSED", reason="output directory does not exist: %s" % a.out)))
        return EXIT_REFUSED
    if os.path.lexists(a.out):
        print(json.dumps(dict(state="REFUSED", reason="output exists: %s" % a.out)))
        return EXIT_EXISTS
    if a.cmd == "baserate":
        try:
            res = baserate(a.files)
        except (Refusal, OSError, ValueError, AttributeError, TypeError) as e:
            print(json.dumps(dict(state="REFUSED", reason=str(e))))
            return EXIT_REFUSED
        _write_new(a.out, res)
        print(json.dumps(dict(scenes=res["scenes"], total_collisions=res["total_collisions"])))
        return EXIT_OK
    inputs = dict(analyzer=dict(path=os.path.abspath(a.analyzer)), summary=dict(path=os.path.abspath(a.summary)),
                  records=[dict(path=os.path.abspath(p)) for p in a.records])
    try:
        for item in [inputs["analyzer"], inputs["summary"]] + inputs["records"]:
            item["sha256"] = sha256(item["path"])
        if inputs["analyzer"]["sha256"] != ANALYZER_SHA256:
            raise Refusal("analyzer sha256 %s is not the frozen %s" % (inputs["analyzer"]["sha256"], ANALYZER_SHA256))
        with open(a.summary) as f:
            summary = json.load(f)
        res = evaluate(load_jsonl(a.records), summary)
    except (Refusal, OSError, ValueError, AttributeError, TypeError, KeyError) as e:
        res = dict(state="REFUSED", criterion=CRITERION_ID, run_label=RUN_LABEL, reason="%s: %s" % (type(e).__name__, e), inputs=inputs,
                   final_verdict=None)
        _write_new(a.out, res)
        print(json.dumps(dict(state="REFUSED", reason=res["reason"])))
        return EXIT_REFUSED
    res.update(state="EVALUATED", inputs=inputs)
    _write_new(a.out, res)
    print(json.dumps(dict(collision_gate=res["collision_gate"], hyb_total_collisions=res["hyb_total_collisions"],
                          analyzer_claim_verdict=res["analyzer_claim_verdict"], final_verdict=res["final_verdict"])))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
