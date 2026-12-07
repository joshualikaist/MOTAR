"""tools/vnext_watch_eval.py (DEV watch_v1 evaluation driver): plan binding, fresh seeds, pairing analysis, R0 check and
the GT scan of the driver. CPU only, no simulation (the CUDA path is exercised by the plan's smoke)."""
import ast
import copy
import dataclasses
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest

from motar_vnext import outcome_reward as OR
from motar_vnext import planner_a as PA

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "docs/evidence/vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_EVAL_2026-12-07.json"


def load_driver():
    from tools import vnext_watch_eval as WE
    return WE


def plan():
    return json.loads(PLAN_PATH.read_text())


class PlanTest(unittest.TestCase):
    def test_plan_binds_the_conditions(self):
        WE = load_driver()
        p = WE.check_plan(plan())
        conds = {c["id"]: WE.condition_configs(c) for c in p["conditions"]}
        oc, pc, rc = conds["S_follow_latch"]
        self.assertEqual((oc, pc, rc), (OR.OutcomeConfig(), PA.PlannerConfig(), OR.RewardConfig()))
        oc, pc, rc = conds["S_watch_latch"]
        self.assertEqual((oc.success_rule, pc.stop_hold_latch, rc.reward_version), ("watch_v1", True, "simple_v1"))
        oc, pc, rc = conds["S_watch_nolatch"]
        self.assertEqual((oc.success_rule, pc.stop_hold_latch, rc.reward_version), ("watch_v1", False, "simple_v1"))
        self.assertEqual(dataclasses.replace(pc, stop_hold_latch=True), PA.PlannerConfig())   # only the latch differs
        self.assertEqual([c["policy"] for c in p["conditions"]].count("teacher"), 2)
        self.assertEqual(sum(c["n"] for c in p["cells"] if c["bars"] == 170), 512)
        self.assertEqual(sum(c["n"] for c in p["cells"] if c["bars"] == 205), 512)
        self.assertEqual(p["checkpoint"]["sha256"][:8], "921e7fef")
        WE.check_plan(WE.plan_for_mode(plan(), smoke=True))
        bad = plan()
        bad["outcome_watch_v1"]["watch_margin_px"] = 0.0                      # negative control: unbound parameter
        with self.assertRaises(ValueError):
            WE.check_plan(bad)
        bad = plan()
        bad["reproduction"] = None                                            # R0 may be skipped in the smoke only
        with self.assertRaises(ValueError):
            WE.check_plan(bad)
        bad = plan()
        bad["conditions"][0]["latch"] = False                                 # a follow condition must be native
        with self.assertRaises(ValueError):
            WE.check_plan(bad)

    def test_eval_seeds_are_fresh(self):
        """No PLAN_/RESULT_/CPU_ JSON under docs/evidence (other than this plan) uses the evaluation seeds."""
        found = {}

        def walk(o, path, name):
            if isinstance(o, dict):
                for k, v in o.items():
                    walk(v, path + "/" + str(k), name)
            elif isinstance(o, list):
                for v in o:
                    walk(v, path, name)
            elif "seed" in path.lower():
                vals = [o] if isinstance(o, int) else [int(x) for x in re.findall(r"\d{3,6}", str(o))]
                for v in vals:
                    found.setdefault(v, set()).add(name)
        for f in (ROOT / "docs/evidence").rglob("*.json"):
            if f.name.split("_")[0] in ("PLAN", "RESULT", "CPU") and f.resolve() != PLAN_PATH.resolve():
                walk(json.loads(f.read_text()), "", f.name)
        p = plan()
        seeds = {c["seed"] for c in p["cells"]} | {c["seed"] for c in p["smoke"]["overrides"]["cells"]}
        self.assertEqual(seeds, {131001, 131002, 131901, 131902})
        self.assertEqual(seeds & set(found), set())
        self.assertIn(122001, found)                                          # positive control: the scan sees seeds


def _record(n, outcomes, digest, watch=True, success_steps=None):
    per = dict(outcome=list(outcomes), native_outcome=list(outcomes), contact_steps=[0] * n,
               interv_steps=[1] * n, share_steps=[10] * n, alive_steps=[12] * n, scan_steps=[2] * n,
               latched_steps=[0] * n, t_end=[3.0] * n, min_tdist=[0.7] * n, t_first_final=[None] * n,
               prior_route_excluded=[o == -2 for o in outcomes])
    if watch:
        for k in load_driver().WATCH_KEYS:
            per[k] = [10 if o == OR.SUCCESS else 2 for o in outcomes] if k == "watch_steps" else [1] * n
    return dict(per_env=per, scene_digest=list(digest), native_episode_return=[1.0] * n,
                native_reward_terms={"terminal": [0.0] * n}, table=dict(success=list(outcomes).count(OR.SUCCESS)))


class AnalysisTest(unittest.TestCase):
    def write(self, root, p, outcomes_by_cond, digest_override=None):
        for cond in p["conditions"]:
            for spec in p["cells"]:
                WE = load_driver()
                d = root / cond["id"] / WE.cell_tag(spec)
                d.mkdir(parents=True)
                oc = outcomes_by_cond[cond["id"]][spec["bars"]]
                dig = ["a%d" % i for i in range(len(oc))]
                if digest_override and digest_override == (cond["id"], spec["bars"]):
                    dig[0] = "zz"
                (d / "RESULT.json").write_text(json.dumps(_record(len(oc), oc, dig,
                                                                  watch=cond["success_rule"] == "watch_v1")))

    def small_plan(self):
        p = plan()
        p["cells"] = [dict(seed=1, bars=170, n=4, offset=0), dict(seed=2, bars=205, n=4, offset=0)]
        return p

    def test_tables_pairs_and_patterns(self):
        WE = load_driver()
        p = self.small_plan()
        S, T, C = OR.SUCCESS, OR.TIMEOUT, OR.CRASH
        oc = {"S_follow_latch": {170: [S, T, T, -2], 205: [T, T, C, T]},
              "S_watch_latch": {170: [S, S, T, -2], 205: [S, T, C, T]},
              "S_watch_nolatch": {170: [T, S, S, -2], 205: [S, T, C, S]},
              "T_follow": {170: [S, S, T, -2], 205: [S, S, T, T]},
              "T_watch": {170: [S, S, S, -2], 205: [S, S, S, T]}}
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), p, oc)
            a = WE.analyse(Path(tmp), p)
        t = a["tables"]["S_watch_latch"]
        self.assertEqual((t["170"]["n"], t["170"]["success"], t["170"]["route_fail_excluded"]), (3, 2, 1))
        self.assertEqual((t["205"]["success"], t["205"]["crash"]), (1, 1))
        self.assertEqual(t["pooled"]["success"], 3)
        self.assertEqual(t["170"]["watch"]["watch_steps_hist"]["10"], 2)
        self.assertNotIn("watch", a["tables"]["S_follow_latch"]["170"])           # NOT_RECORDED under follow
        pr = a["paired"]["S_follow_latch_vs_S_watch_latch"]["pooled"]
        self.assertEqual((pr["both"], pr["a_only"], pr["b_only"], pr["neither"]), (1, 0, 2, 4))
        pat = a["student_triple"]["patterns"]["pooled"]
        self.assertEqual(sum(pat.values()), 7)
        self.assertEqual(pat["SS-"], 1)                                           # 170 env 0
        self.assertEqual(pat["-SS"], 2)                                           # 170 env 1, 205 env 0

    def test_broken_pairing_is_refused(self):
        WE = load_driver()
        p = self.small_plan()
        T = OR.TIMEOUT
        oc = {c["id"]: {170: [T] * 4, 205: [T] * 4} for c in p["conditions"]}
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), p, oc)
            WE.analyse(Path(tmp), p)                                              # positive control
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), p, oc, digest_override=("T_watch", 205))
            with self.assertRaises(RuntimeError):
                WE.analyse(Path(tmp), p)

    def test_reproduction_check(self):
        WE = load_driver()
        rec = _record(3, [OR.SUCCESS, OR.TIMEOUT, OR.CRASH], ["a", "b", "c"], watch=False)
        rec["observation_digest"] = "d" * 64
        rec["table"].update(crash=1, target_collision=0)
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "RESULT.json"
            ref.write_text(json.dumps(rec))
            p = {"reproduction": {"reference": {"path": str(ref),
                                                "sha256": hashlib.sha256(ref.read_bytes()).hexdigest()}}}
            self.assertEqual(WE.check_reproduction(copy.deepcopy(rec), p)["verdict"], "REPRODUCED")
            other = copy.deepcopy(rec)
            other["per_env"]["native_outcome"][1] = OR.SUCCESS
            self.assertEqual(WE.check_reproduction(other, p)["verdict"], "NOT_REPRODUCED")
            other = copy.deepcopy(rec)
            other["observation_digest"] = "e" * 64
            self.assertEqual(WE.check_reproduction(other, p)["verdict"], "NOT_REPRODUCED")


class DriverGtScanTest(unittest.TestCase):
    """The driver makes no student call; the cell path's student call sees only the packed actor observation."""

    def test_scan(self):
        spec = importlib.util.spec_from_file_location("gt_ast_for_watch", str(ROOT / "tests/test_vnext_student_gt_ast.py"))
        A = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(A)
        sites, bad = A.scan((ROOT / "tools/vnext_watch_eval.py").read_text(), "tools/vnext_watch_eval.py")
        self.assertEqual((sites, bad), ([], []))
        src = (ROOT / "tools/vnext_success_replay.py").read_text()
        sites, bad = A.scan(src, "tools/vnext_success_replay.py")
        self.assertEqual(bad, [])
        # the PPORequester's student input is the packed actor observation of the deployable pipeline output
        tree = ast.parse(src)
        call = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == "PPORequester"][0]
        text = ast.get_source_segment(src, call)
        self.assertIn("obs = OB.pack_actor(out.actor).detach().clone()", text)
        self.assertIn("ST.deterministic_action(self.updater.actor, obs)", text)
        self.assertTrue(A.scan("def f(m, sim):\n    return ST.deterministic_action(m, sim['p_true'])\n", "x")[1])


if __name__ == "__main__":
    unittest.main()
