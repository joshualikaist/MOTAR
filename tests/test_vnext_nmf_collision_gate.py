"""Synthetic controls for the NMF collision gate (amendment A3). No simulator, model or real evaluation output."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "tools/vnext_nmf_collision_gate.py"
SPEC = importlib.util.spec_from_file_location("vnext_nmf_collision_gate_tested", str(PATH))
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)

FROZEN_ANALYZER = Path("/home/fair/motar_tmp/vnext_20261202_claude/hybrid_nmf/tools/vnext_nmf_analyse.py")
ARMS = ("hyb", "A", "C", "hyb_mod")
PARTS = {k: True for k in M.CLAIM_PARTS}


def records(lost_every=3, hyb_better=True):
    """300 test_ho scenes; every `lost_every`-th scene is NO_LOSS (no M2). Zero collisions everywhere."""
    out = []
    for i, seed in enumerate(M.SEEDS):
        lost = i % lost_every != 0
        r = dict(seed=seed, split="test_ho", m2_status="LOST" if lost else "NO_LOSS", errors={},
                 meta=dict(family=("wall", "eth", "mixture")[i % 3], structure="S", density=0.05 + 0.001 * (i % 100),
                           kind_seen=bool(i % 2), start_rule="IBC"[i % 3]),
                 m1={}, m2={}, ol_m1={}, ol_m2={})
        for j, a in enumerate(ARMS):
            bonus = (2.0 if a.startswith("hyb") else 0.0) if hyb_better else 0.0
            r["m1"][a] = dict(t=20.0 + (i % 7) - bonus + j * 0.1, detected=True, collisions=0)
            ol = dict(logp=[-3.0 + bonus / 2 - 0.01 * (i % 5)] * 4, mass=[0.5] * 4, lost=[0.0] * 4, u=[0.5] * 4)
            r["ol_m1"][a] = ol
            if lost:
                r["m2"][a] = dict(t=12.0 + (i % 5) - bonus + j * 0.1, detected=True, collisions=0)
                r["ol_m2"][a] = copy.deepcopy(ol)
        out.append(r)
    return out


def summary_for(recs, verdict="SUPPORTED", parts=None):
    """A summary consistent with `recs` (the fields the gate reads, in the analyzer's layout)."""
    means = {}
    for a in sorted({a for r in recs for a in r["m1"]}):
        t = M.tally(recs, a)
        means[a] = {}
        for ph, key in (("m1", "M1_coll"), ("m2", "M2_coll")):
            n = t[ph + "_episodes"]
            means[a][key] = [t[ph + "_collisions"] / n if n else None, n]
        for key, (mean, n) in M.endpoint_means(recs, a).items():
            means[a][key] = [mean, n]
    parts = dict(PARTS if parts is None else parts)
    contrasts = {}
    for part in M.CLAIM_PARTS:
        pair, key = part.split("|")
        d = [M.scene_endpoint(r, "hyb", key) - M.scene_endpoint(r, pair.split("-")[1], key) for r in recs
             if M.scene_endpoint(r, "hyb", key) is not None and M.scene_endpoint(r, pair.split("-")[1], key) is not None]
        m = sum(d) / len(d) if len(d) >= 2 else float("nan")
        contrasts[part] = [m, m - 0.1, (-0.01 if parts[part] else 0.01), len(d)]
    return dict(n_scenes=len(recs), errors={}, means=means, contrasts=contrasts,
                claim=dict(parts=parts, verdict=verdict))


def set_coll(recs, seed, ph, arm, value):
    for r in recs:
        if r["seed"] == seed:
            r[ph][arm]["collisions"] = value
            return
    raise KeyError(seed)


def first_lost(recs):
    return next(r["seed"] for r in recs if r["m2_status"] == "LOST")


class GateLogic(unittest.TestCase):
    def test_zero_collisions_pass_and_supported(self):
        recs = records()
        res = M.evaluate(recs, summary_for(recs))
        self.assertEqual(res["collision_gate"], "PASS")
        self.assertEqual(res["hyb_total_collisions"], 0)
        self.assertEqual(res["final_verdict"], "SUPPORTED")
        # Non-vacuous: the gate actually counted episodes in both phases.
        self.assertEqual(res["per_arm"]["hyb"]["m1_episodes"], 300)
        self.assertEqual(res["per_arm"]["hyb"]["m2_episodes"], 200)

    def test_one_hyb_m1_collision_is_not_supported(self):
        recs = records()
        set_coll(recs, M.SEEDS[0], "m1", "hyb", 1)
        res = M.evaluate(recs, summary_for(recs))
        self.assertEqual(res["collision_gate"], "FAIL")
        self.assertEqual(res["hyb_total_collisions"], 1)
        self.assertEqual(res["analyzer_claim_verdict"], "SUPPORTED")
        self.assertEqual(res["final_verdict"], "NOT_SUPPORTED")
        self.assertEqual(res["per_arm"]["hyb"]["colliding"], [dict(seed=M.SEEDS[0], phase="M1", collisions=1)])

    def test_one_hyb_m2_collision_is_not_supported(self):
        recs = records()
        set_coll(recs, first_lost(recs), "m2", "hyb", 1)
        res = M.evaluate(recs, summary_for(recs))
        self.assertEqual((res["collision_gate"], res["final_verdict"]), ("FAIL", "NOT_SUPPORTED"))

    def test_other_arm_collisions_are_reported_not_gated(self):
        recs = records()
        set_coll(recs, M.SEEDS[1], "m1", "A", 2)
        set_coll(recs, first_lost(recs), "m2", "C", 1)
        set_coll(recs, M.SEEDS[2], "m1", "hyb_mod", 3)
        res = M.evaluate(recs, summary_for(recs))
        self.assertEqual((res["collision_gate"], res["final_verdict"]), ("PASS", "SUPPORTED"))
        self.assertEqual(res["per_arm"]["A"]["total_collisions"], 2)
        self.assertEqual(res["per_arm"]["C"]["total_collisions"], 1)
        self.assertEqual(res["per_arm"]["hyb_mod"]["total_collisions"], 3)

    def test_analyzer_not_supported_stays_not_supported(self):
        recs = records()
        parts = dict(PARTS, **{"hyb-C|M2_rmst": False})
        res = M.evaluate(recs, summary_for(recs, "NOT_SUPPORTED", parts))
        self.assertEqual((res["collision_gate"], res["final_verdict"]), ("PASS", "NOT_SUPPORTED"))

    def test_non_lost_scenes_contribute_no_m2(self):
        recs = records(lost_every=1)          # every scene NO_LOSS
        res = M.evaluate(recs, summary_for(recs))
        self.assertEqual(res["per_arm"]["hyb"]["m2_episodes"], 0)
        self.assertEqual(res["collision_gate"], "PASS")


class Refusals(unittest.TestCase):
    def assertRefused(self, recs, summary=None, msg=None):
        with self.assertRaises(M.Refusal) as cm:
            M.evaluate(recs, summary if summary is not None else summary_for(records()))
        if msg:
            self.assertIn(msg, str(cm.exception))

    def test_positive_control_is_accepted(self):
        recs = records()
        self.assertEqual(M.evaluate(recs, summary_for(recs))["collision_gate"], "PASS")

    def test_missing_collisions_field(self):
        recs = records()
        del recs[5]["m1"]["hyb"]["collisions"]
        self.assertRefused(recs, msg="no collisions field")

    def test_missing_hyb_m1_entry(self):
        recs = records()
        del recs[5]["m1"]["hyb"]
        self.assertRefused(recs, msg="no m1 entry")

    def test_lost_scene_without_hyb_m2(self):
        recs = records()
        r = next(r for r in recs if r["m2_status"] == "LOST")
        del r["m2"]["hyb"]
        self.assertRefused(recs, msg="no m2 entry")

    def test_m2_entry_on_no_loss_scene(self):
        recs = records()
        r = next(r for r in recs if r["m2_status"] == "NO_LOSS")
        r["m2"]["hyb"] = dict(t=1.0, collisions=0)
        self.assertRefused(recs, msg="NO_LOSS")

    def test_non_integer_bool_negative_counts(self):
        for bad in (None, 0.0, "0", True, -1):
            recs = records()
            recs[7]["m1"]["hyb"]["collisions"] = bad
            self.assertRefused(recs)

    def test_missing_verdict_arm(self):
        recs = records()
        for r in recs:
            r["m1"].pop("C"), r["m2"].pop("C", None)
        self.assertRefused(recs, msg="arm C absent")

    def test_incomplete_reported_arm_is_not_recorded_not_refused(self):
        recs = records()
        s = summary_for(recs)
        s["means"].pop("hyb_mod")
        del recs[3]["m1"]["hyb_mod"]
        res = M.evaluate(recs, s)
        self.assertTrue(res["per_arm"]["hyb_mod"].startswith("NOT_RECORDED"))
        self.assertEqual(res["collision_gate"], "PASS")

    def test_scope_wrong_split_missing_extra_duplicate(self):
        recs = records()
        recs[0]["split"] = "test_id"
        self.assertRefused(recs, msg="outside split")
        self.assertRefused(records()[:-1], msg="1 missing")
        recs = records()
        recs.append(dict(copy.deepcopy(recs[0]), seed=300000))
        self.assertRefused(recs, msg="extra")
        recs = records()
        recs.append(copy.deepcopy(recs[0]))
        self.assertRefused(recs, msg="duplicate")

    def test_record_errors(self):
        recs = records()
        recs[4]["errors"] = {"A": "RuntimeError: x"}
        self.assertRefused(recs, msg="errors")

    def test_summary_missing_or_inconsistent(self):
        recs = records()
        for mutate, msg in (
                (lambda s: s.pop("claim"), "claim"),
                (lambda s: s["claim"].pop("verdict"), "claim"),
                (lambda s: s["claim"].update(verdict="MAYBE"), "verdict"),
                (lambda s: s["claim"]["parts"].pop("hyb-A|M2_rmst"), "four"),
                (lambda s: s["claim"]["parts"].update({"hyb-A|M2_rmst": False}), "disagrees"),
                (lambda s: s.update(n_scenes=299), "n_scenes"),
                (lambda s: s["means"]["hyb"].pop("M2_coll"), "M2_coll"),
                (lambda s: s["means"].pop("hyb"), "arm hyb"),
                (lambda s: s["means"]["hyb"].update(M1_coll=[0.0, 299]), "n=299"),
                (lambda s: s["means"]["hyb"].update(M1_coll=[0.01, 300]), "records total"),
                (lambda s: s.update(errors={"400001": {"hyb": "x"}}), "errors")):
            s = summary_for(recs)
            mutate(s)
            self.assertRefused(recs, s, msg)

    def test_summary_from_another_run_is_refused(self):
        """Review r1 P1-1: same seeds, same (zero) collisions, different endpoints -> not this run's summary."""
        other = records()
        for r in other:
            r["m1"]["hyb"]["t"] += 0.5
        self.assertRefused(records(), summary_for(other), msg="not from these records")
        other = records()
        other[10]["ol_m2"]["A"]["logp"][0] -= 1.0
        self.assertRefused(records(), summary_for(other), msg="OL_m2_nll")
        recs = records()                                    # positive control: its own summary is accepted
        self.assertEqual(M.evaluate(recs, summary_for(recs))["collision_gate"], "PASS")

    def test_forged_claim_refused(self):
        """Review r2 P3-A: claim rewritten to SUPPORTED while the contrasts say otherwise."""
        recs = records()
        s = summary_for(recs, "NOT_SUPPORTED", dict(PARTS, **{"hyb-A|OL_m2_nll": False}))
        s["claim"] = dict(parts=dict(PARTS), verdict="SUPPORTED")
        self.assertRefused(recs, s, msg="disagrees with its contrast")
        s = summary_for(recs)
        s["contrasts"]["hyb-C|M2_rmst"][0] += 0.5
        self.assertRefused(recs, s, msg="contrast hyb-C|M2_rmst mean")
        s = summary_for(recs)
        s["contrasts"]["hyb-A|M2_rmst"][3] -= 1
        self.assertRefused(recs, s, msg="contrast hyb-A|M2_rmst n=")
        s = summary_for(recs)
        s.pop("contrasts")
        self.assertRefused(recs, s, msg="no contrasts")

    def test_malformed_types_refused(self):
        recs = records()
        recs[0] = [1, 2]
        self.assertRefused(recs, msg="not a JSON object")
        recs = records()
        recs[0]["seed"] = 400000.0
        self.assertRefused(recs, msg="not an integer")
        recs = records()
        with self.assertRaises(M.Refusal):
            M.evaluate(recs, [summary_for(recs)])

    def test_summary_cannot_hide_a_hyb_collision(self):
        """Negative control: records carry a hyb collision, the summary claims zero."""
        clean = records()
        recs = records()
        set_coll(recs, M.SEEDS[10], "m1", "hyb", 1)
        self.assertRefused(recs, summary_for(clean), msg="records total")


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(PATH)] + list(args), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=120)

    def write(self, d, recs, summary):
        rp, sp = os.path.join(d, "eval_test_ho.jsonl"), os.path.join(d, "NMF_SUMMARY.json")
        with open(rp, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in recs)
        with open(sp, "w") as f:
            json.dump(summary, f)
        return rp, sp

    def fake_analyzer(self, d, body):
        p = os.path.join(d, "vnext_nmf_analyse.py")
        with open(p, "w") as f:
            f.write(body)
        return p

    def test_cli_refuses_wrong_analyzer_and_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            recs = records()
            rp, sp = self.write(d, recs, summary_for(recs))
            fake = self.fake_analyzer(d, "# not the frozen analyzer\n")
            out = os.path.join(d, "gate.json")
            p = self.run_cli("gate", "--records", rp, "--summary", sp, "--analyzer", fake, "--out", out)
            self.assertEqual(p.returncode, M.EXIT_REFUSED, p.stdout + p.stderr)
            with open(out) as f:
                self.assertEqual(json.load(f)["state"], "REFUSED")
            p = self.run_cli("gate", "--records", rp, "--summary", sp, "--analyzer", fake, "--out", out)
            self.assertEqual(p.returncode, M.EXIT_EXISTS)

    def test_cli_missing_summary_file_refused(self):
        with tempfile.TemporaryDirectory() as d:
            recs = records()
            rp, _ = self.write(d, recs, summary_for(recs))
            fake = self.fake_analyzer(d, "x\n")
            out = os.path.join(d, "gate.json")
            p = self.run_cli("gate", "--records", rp, "--summary", os.path.join(d, "nope.json"),
                             "--analyzer", fake, "--out", out)
            self.assertEqual(p.returncode, M.EXIT_REFUSED)

    def test_cli_malformed_inputs_refused_not_crashed(self):
        with tempfile.TemporaryDirectory() as d:
            recs = records()
            rp, sp = self.write(d, recs, summary_for(recs))
            with open(rp, "a") as f:
                f.write("[1, 2]\n")
            fake = self.fake_analyzer(d, "x\n")
            p = self.run_cli("gate", "--records", rp, "--summary", sp, "--analyzer", fake,
                             "--out", os.path.join(d, "no_such_dir", "gate.json"))
            self.assertEqual(p.returncode, M.EXIT_REFUSED, p.stdout + p.stderr)
            self.assertEqual(p.stderr, "")
            out = os.path.join(d, "gate.json")
            p = self.run_cli("gate", "--records", rp, "--summary", sp, "--analyzer", fake, "--out", out)
            self.assertEqual(p.returncode, M.EXIT_REFUSED, p.stdout + p.stderr)
            with open(out) as f:
                self.assertEqual(json.load(f)["state"], "REFUSED")

    def test_baserate_counts(self):
        with tempfile.TemporaryDirectory() as d:
            recs = records()
            set_coll(recs, M.SEEDS[0], "m1", "A", 1)
            set_coll(recs, first_lost(recs), "m2", "hyb", 2)
            rp, _ = self.write(d, recs, {})
            out = os.path.join(d, "base.json")
            p = self.run_cli("baserate", "--out", out, rp)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            with open(out) as f:
                res = json.load(f)
            self.assertEqual((res["scenes"], res["total_collisions"]), (300, 3))
            arms = res["files"][os.path.abspath(rp)]["arms"]
            self.assertEqual(arms["hyb"]["m2_collisions"], 2)
            self.assertEqual(arms["hyb"]["m1_episodes"], 300)


def _has_numpy():
    return subprocess.run([sys.executable, "-c", "import numpy"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


@unittest.skipUnless(FROZEN_ANALYZER.is_file() and M.sha256(str(FROZEN_ANALYZER)) == M.ANALYZER_SHA256
                     and _has_numpy(), "frozen analyzer or numpy not present on this host")
class FrozenAnalyzerIntegration(unittest.TestCase):
    """End to end with the real frozen analyzer on synthetic records: schema compatibility, both gate outcomes."""

    def analyse_and_gate(self, d, recs, tag):
        rp = os.path.join(d, tag + ".jsonl")
        with open(rp, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in recs)
        sp, mp, out = (os.path.join(d, tag + x) for x in ("_summary.json", "_tables.md", "_gate.json"))
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="", PYTHONNOUSERSITE="1")
        p = subprocess.run([sys.executable, "-B", str(FROZEN_ANALYZER), rp, "--summary", sp, "--markdown", mp],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=600,
                           env=env)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        p = subprocess.run([sys.executable, "-B", str(PATH), "gate", "--records", rp, "--summary", sp,
                            "--analyzer", str(FROZEN_ANALYZER), "--out", out],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(out) as f:
            return json.load(f)

    def test_real_summary_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as d:
            clean = self.analyse_and_gate(d, records(), "clean")
            self.assertEqual(clean["analyzer_claim_verdict"], "SUPPORTED")
            self.assertEqual((clean["collision_gate"], clean["final_verdict"]), ("PASS", "SUPPORTED"))
            recs = records()
            set_coll(recs, first_lost(recs), "m2", "hyb", 1)
            hit = self.analyse_and_gate(d, recs, "hit")
            self.assertEqual(hit["analyzer_claim_verdict"], "SUPPORTED")   # the analyzer alone would pass it
            self.assertEqual((hit["collision_gate"], hit["final_verdict"]), ("FAIL", "NOT_SUPPORTED"))

    def test_real_summary_of_another_run_refused(self):
        """Review r1 P1-1 reproduction: records of a NOT_SUPPORTED run with the summary of a SUPPORTED run."""
        with tempfile.TemporaryDirectory() as d:
            worse = self.analyse_and_gate(d, records(hyb_better=False), "worse")
            self.assertEqual(worse["final_verdict"], "NOT_SUPPORTED")
            self.analyse_and_gate(d, records(), "clean")
            out = os.path.join(d, "mixed_gate.json")
            p = subprocess.run([sys.executable, "-B", str(PATH), "gate", "--records", os.path.join(d, "worse.jsonl"),
                                "--summary", os.path.join(d, "clean_summary.json"), "--analyzer",
                                str(FROZEN_ANALYZER), "--out", out],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
            self.assertEqual(p.returncode, M.EXIT_REFUSED, p.stdout + p.stderr)
            with open(out) as f:
                self.assertIn("not from these records", json.load(f)["reason"])
            # Review r2 P3-A: the real NOT_SUPPORTED summary with its claim rewritten to SUPPORTED.
            with open(os.path.join(d, "worse_summary.json")) as f:
                forged = json.load(f)
            forged["claim"] = dict(parts={k: True for k in M.CLAIM_PARTS}, verdict="SUPPORTED")
            with self.assertRaises(M.Refusal):
                M.evaluate(M.load_jsonl([os.path.join(d, "worse.jsonl")]), forged)


if __name__ == "__main__":
    unittest.main()
