"""tools/vnext_lab.py: specs, arm and selection checks, parity comparison, arm commands, and the run() control flow
(patch restore, requester order, must-match stop, statuses) on CPU stubs of the library functions."""

import contextlib
import dataclasses
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import torch

from tools import vnext_lab as LAB
from tools import vnext_reward_contrast as RC
from tools import vnext_scene_preparation as PREP
from tools import vnext_student_imitation as SI
from tools import vnext_success_replay as SRD
from tools import vnext_watch_train as WT
from motar_vnext.imitation import actions as AC


def per_env(n=4, bad=None):
    d = dict(outcome=["SUCCESS"] * n, t_end=[1.0 * i for i in range(n)])
    if bad is not None:
        d["outcome"][bad] = "CRASH"
    return d


# ---------------------------------------------------------------------------------------------- CPU stubs

@dataclasses.dataclass(frozen=True)
class FilterCfg:
    target_escape_priority: bool = False


@dataclasses.dataclass(frozen=True)
class BenchCfg:
    filter_cfg: FilterCfg = FilterCfg()


@dataclasses.dataclass(frozen=True)
class PlannerCfg:
    final_clip_grace_frames: int = 0


PLAN = dict(resources=dict(preparation_timeout_s=1, tape_workers=0, tape_chunk_size=None, preparation_cpu_cores=[0],
                           prepare_progress=False, preparation_vm_gib=1, geometry_cache_entries=0,
                           native_segment_certificate=False),
            schedule=dict(steps=10), population=dict(validation=[dict(n=4, seed=1, bars=1), dict(n=4, seed=2, bars=1)]))


class FailingUninstall(LAB.Recorder):
    name = "failing_uninstall"

    def uninstall(self):
        raise RuntimeError("uninstall failed")


class Recording(LAB.Recorder):
    name = "test_recorder"

    def __init__(self, log, fail_install=False):
        self.log, self.fail_install = log, fail_install

    def install(self):
        if self.fail_install:
            raise RuntimeError("install failed")
        self.log.append("install")

    def uninstall(self):
        self.log.append("uninstall")

    def on_request(self, step, out, pipe, sim):
        self.log.append("recorder")

    def end_cell(self, cell_dir):
        return dict(recorded=True)


class Harness:
    """Replaces every library call run() makes with a CPU stub; restores all of them (and torch threads) on exit."""

    def __init__(self, kernel=(0, 0), raise_on=(), per_env_by_tag=None, sources=None):
        self.kernel, self.raise_on, self.per_env_by_tag = list(kernel), set(raise_on), per_env_by_tag or {}
        self.sources = list(sources or [dict(sha="abc", clean=True, repo=str(ROOT))])
        self.log, self.calls = [], []

    def orig_bench_cfg(self, *a, **kw):
        return BenchCfg()

    def __enter__(self):
        harness = self

        class FakeRequester:
            def __init__(self, updater, stochastic=True, **kw):
                self.updater = updater

            def __call__(self, step, out, pipe, sim):
                harness.log.append("actor")
                return torch.ones(2, 3), torch.ones(2)

        class Pipe:
            def motion_a(self, out, search_yaw_hold):
                harness.log.append("motion_a")
                return "planned"

        def cell(updater, spec, device, cdir, tag, **kw):
            result = SRD.PPORequester(updater, stochastic=False)(0, "out", Pipe(), {})
            harness.calls.append(dict(tag=tag, result=result, filter=SI.bench_cfg(1, 1, 4).filter_cfg,
                                      planner=kw["planner_cfg"], steps=kw["steps"], n=spec["n"]))
            if tag in harness.raise_on:
                raise RuntimeError("cell failed")
            (cdir / tag).mkdir(parents=True)
            (cdir / tag / "RESULT.json").write_text(json.dumps(dict(
                per_env=harness.per_env_by_tag.get(tag, per_env()), scene_digest="s%d" % spec["seed"],
                observation_digest="o")))
            return dict(scene_digest="s%d" % spec["seed"], table={}), None, None, None

        def kernel_log(path):
            value = harness.kernel.pop(0)
            if isinstance(value, Exception):
                raise value
            return value

        def source_state():
            return harness.sources.pop(0) if len(harness.sources) > 1 else harness.sources[0]

        self.fakes = [
            (SI, "source_state", source_state),
            (SI, "guard_schema", lambda: None), (SI, "imports_inside_repo", lambda: {}),
            (SI, "determinism", lambda: None), (SI, "pipeline_filter", lambda level: FilterCfg()),
            (SI, "bench_cfg", self.orig_bench_cfg),
            (SRD, "PPORequester", FakeRequester), (SRD, "cell", cell),
            (SRD, "configure_cuda_allocator", lambda res, device: {}),
            (SRD, "ACTIVE_PREFETCH_STORE", None), (SRD, "ACTIVE_PREPARATION", None),
            (WT, "check_plan", lambda plan, flag: plan), (WT, "plan_for_mode", lambda plan, flag: plan),
            (WT, "canonical_plan", lambda: PLAN), (WT, "planner_config", lambda plan: PlannerCfg()),
            (WT, "reward_config", lambda plan: None), (WT, "outcome_config", lambda plan: None),
            (WT, "new_updater", lambda plan, device: SimpleNamespace(actor=SimpleNamespace(state_dict=dict))),
            (WT, "NativeBackend", lambda plan, out, device, steps: SimpleNamespace(
                steps=steps, scene=lambda spec: (None, 0.0, None))),
            (RC, "configure_resources", lambda res: None), (RC, "load_full", lambda updater, ref: {}),
            (RC, "tensor_digest", lambda state: "dig"), (RC, "compact_kernel_log", kernel_log),
            (PREP, "PreparedSceneStore", lambda *a, **kw: None),
            (LAB, "spec_problem", lambda path: None),
        ]
        self.saved = [(m, k, getattr(m, k)) for m, k, _ in self.fakes]
        self.threads = torch.get_num_threads()
        for m, k, v in self.fakes:
            setattr(m, k, v)
        self.FakeRequester = FakeRequester
        return self

    def __exit__(self, *exc):
        for m, k, v in self.saved:
            setattr(m, k, v)
        torch.set_num_threads(self.threads)
        return False


ACTOR = LAB.Actor("ckpt", "sha", "dig")


def experiment(ref_dir, recorders=(), p_cells=(0, 1), s_cells=(0,)):
    ref = LAB.Reference(str(ref_dir), "R_{i}", "test reference")
    return LAB.Experiment("t", "q", ACTOR, (
        LAB.Arm("P", p_cells, reference=ref, must_match=True),
        LAB.Arm("S", s_cells, planner=dict(final_clip_grace_frames=5), filter=dict(target_escape_priority=True),
                command="spin"),
    ), recorders=recorders)


def write_refs(ref_dir, bad_cell=None):
    for i in (0, 1):
        (ref_dir / ("R_%d" % i)).mkdir(parents=True)
        (ref_dir / ("R_%d" % i) / "RESULT.json").write_text(json.dumps(dict(
            per_env=per_env(bad=0 if i == bad_cell else None), scene_digest="s%d" % (i + 1), observation_digest="o")))


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ref = self.tmp / "ref"
        self.out = self.tmp / "out"
        self.spec = self.tmp / "spec.py"
        self.spec.write_text("# stand-in spec file (hashed into the summary)\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_quiet(self, *a, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return LAB.run(*a, **kw)

    def summary(self):
        return json.loads((self.out / "LAB_SUMMARY.json").read_text())

    def assert_restored(self, h):
        self.assertIs(SRD.PPORequester, h.FakeRequester)
        self.assertEqual(SI.bench_cfg, h.orig_bench_cfg)

    def test_complete_run_order_overrides_and_restore(self):
        write_refs(self.ref)
        with Harness() as h:
            rec_log = []
            exp = experiment(self.ref, recorders=(Recording(rec_log),))
            self.assertEqual(self.run_quiet(exp, self.spec, self.out, "abc", smoke=False), 0)
            self.assert_restored(h)
        s = self.summary()
        self.assertEqual(s["status"], "COMPLETE")
        self.assertEqual([c["tag"] for c in s["cells"]], ["P_0", "P_1", "S_0"])
        self.assertTrue(all(c["parity"]["match"] for c in s["cells"][:2]))
        self.assertEqual(s["cells"][0]["parity"]["checked"], ["per_env", "scene_digest", "observation_digest"])
        self.assertTrue(all(c["recorded"] for c in s["cells"]))
        self.assertEqual(rec_log, ["install"] + ["recorder"] * 3 + ["uninstall"])
        p0, p1, s0 = h.calls
        self.assertEqual((p0["filter"], p0["planner"]), (FilterCfg(False), PlannerCfg(0)))
        self.assertEqual((p1["filter"], p1["planner"]), (FilterCfg(False), PlannerCfg(0)))
        self.assertEqual((s0["filter"], s0["planner"]), (FilterCfg(True), PlannerCfg(5)))
        self.assertTrue(torch.equal(p0["result"][0], torch.ones(2, 3)))
        self.assertTrue(torch.equal(s0["result"][0], torch.zeros(2, 3)))
        self.assertTrue(torch.equal(s0["result"][1], torch.full((2,), float(AC.YAW_RATE_MAX))))
        self.assertEqual((s["kernel_before"], s["kernel_after"]), (0, 0))
        self.assertEqual(len(s["cells"][0]["parity"]["reference_sha256"]), 64)

    def test_requester_order_actor_recorder_command(self):
        write_refs(self.ref)
        exp = LAB.Experiment("t", "q", ACTOR, (
            LAB.Arm("P", (0,), reference=LAB.Reference(str(self.ref), "R_{i}"), must_match=True),
            LAB.Arm("M", (0,), command="planner")))
        with Harness() as h:
            exp = dataclasses.replace(exp, recorders=(Recording(h.log),))
            self.run_quiet(exp, self.spec, self.out, "abc", smoke=False)
        self.assertEqual(h.calls[1]["result"], "planned")
        self.assertEqual(h.log, ["install", "actor", "recorder", "actor", "recorder", "motion_a", "uninstall"])

    def test_must_match_mismatch_stops(self):
        write_refs(self.ref, bad_cell=1)
        with Harness() as h:
            self.assertEqual(self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False), 3)
            self.assert_restored(h)
        s = self.summary()
        self.assertEqual(s["status"], "PARITY_FAILED")
        self.assertEqual([c["tag"] for c in s["cells"]], ["P_0", "P_1"])        # S never ran
        self.assertEqual(s["cells"][1]["parity"]["n_diff"], {"outcome": 1})

    def test_report_only_mismatch_is_listed(self):
        write_refs(self.ref, bad_cell=1)
        ref = LAB.Reference(str(self.ref), "R_{i}")
        exp = LAB.Experiment("t", "q", ACTOR, (LAB.Arm("P", (0, 1), reference=ref),
                                               LAB.Arm("Q", (0,), reference=ref, must_match=True)))
        with Harness():
            self.assertEqual(self.run_quiet(exp, self.spec, self.out, "abc", smoke=False), 0)
        s = self.summary()
        self.assertEqual((s["status"], s["report_only_mismatches"]), ("COMPLETE", ["P_1"]))

    def test_host_fault_takes_precedence(self):
        write_refs(self.ref, bad_cell=1)
        with Harness(kernel=(0, 1)):
            self.assertEqual(self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False), 3)
        self.assertEqual(self.summary()["status"], "HOST_FAULT")

    def test_cell_error_restores_everything(self):
        write_refs(self.ref)
        with Harness(raise_on={"P_1"}) as h:
            rec_log = []
            with self.assertRaisesRegex(RuntimeError, "cell failed"):
                self.run_quiet(experiment(self.ref, recorders=(Recording(rec_log),)), self.spec, self.out,
                               "abc", smoke=False)
            self.assert_restored(h)
        self.assertEqual(rec_log[-1], "uninstall")
        s = self.summary()
        self.assertEqual(s["status"], "ERROR")
        self.assertIn("cell failed", s["error"])

    def test_recorder_install_error_restores_core_patches(self):
        write_refs(self.ref)
        with Harness() as h:
            ok_log = []
            recs = (Recording(ok_log), Recording([], fail_install=True))
            with self.assertRaisesRegex(RuntimeError, "install failed"):
                self.run_quiet(experiment(self.ref, recorders=recs), self.spec, self.out, "abc", smoke=False)
            self.assert_restored(h)
        self.assertEqual(ok_log, ["install", "uninstall"])
        self.assertEqual(self.summary()["status"], "ERROR")

    def test_refusals_write_nothing(self):
        write_refs(self.ref)
        with Harness():
            for kw in (dict(only_arms={"X"}),                          # unknown arm
                       dict(only_cells=[7]),                           # unknown cell
                       dict(only_arms={"S"})):                         # leaves the must-match arm out
                with self.assertRaises(ValueError):
                    self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False, **kw)
                self.assertFalse(self.out.exists(), kw)
            with self.assertRaises(ValueError):                       # must-match arm left with no cell
                self.run_quiet(experiment(self.ref, p_cells=(0,), s_cells=(1,)), self.spec, self.out, "abc",
                               smoke=False, only_cells=[1])
            with self.assertRaises(ValueError):                       # smoke output must be named smoke*
                self.run_quiet(experiment(self.ref), self.spec, self.out, None, smoke=True)
            bad = LAB.Experiment("t", "q", ACTOR, (LAB.Arm("P", (0,), planner=dict(no_such_field=1)),))
            with self.assertRaises(TypeError):                        # override names checked before any output
                self.run_quiet(bad, self.spec, self.out, "abc", smoke=False)
            self.assertFalse(self.out.exists())
            LAB.spec_problem = lambda path: "spec is not tracked by Git"
            with self.assertRaisesRegex(RuntimeError, "not tracked"):
                self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False)
            self.assertFalse(self.out.exists())
            # positive control: a smoke run may leave the must-match arm out; first cell only, 32 envs, no parity
            smoke = self.tmp / "smoke_run"
            self.assertEqual(self.run_quiet(experiment(self.ref), self.spec, smoke, None, smoke=True,
                                            only_arms={"S"}), 0)
        s = json.loads((smoke / "LAB_SUMMARY.json").read_text())
        self.assertEqual((s["status"], [c["tag"] for c in s["cells"]]), ("SMOKE_DONE", ["S_0"]))
        self.assertTrue(s["cells"][0]["smoke"])
        self.assertEqual(s["cells"][0]["spec"]["n"], LAB.SMOKE_ENVS)
        self.assertNotIn("parity", s["cells"][0])

    def test_uninstall_error_is_an_error_and_other_patches_are_restored(self):
        write_refs(self.ref, bad_cell=1)
        rec_log = []
        with Harness() as h:
            recs = (Recording(rec_log), FailingUninstall())
            self.assertEqual(self.run_quiet(experiment(self.ref, recorders=recs), self.spec, self.out, "abc",
                                            smoke=False), 3)
            self.assert_restored(h)
        s = self.summary()
        self.assertEqual(s["status"], "ERROR")
        self.assertIn("uninstall failed", s["restore_errors"][0])
        self.assertIn("PARITY_FAILED P_1", s["parity_stop"])             # the parity stop is kept
        self.assertEqual(rec_log[-1], "uninstall")

    def test_source_changed_during_run(self):
        write_refs(self.ref)
        sources = [dict(sha="abc", clean=True, repo="r"), dict(sha="abc", clean=False, repo="r")]
        with Harness(sources=sources):
            self.assertEqual(self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False), 3)
        self.assertEqual(self.summary()["status"], "SOURCE_CHANGED")

    def test_unreadable_kernel_count_is_not_a_success(self):
        write_refs(self.ref)
        with Harness(kernel=(0, RuntimeError("journal unavailable"))):
            self.assertEqual(self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False), 3)
        s = self.summary()
        self.assertEqual((s["status"], s["error"]), ("ERROR", "kernel fault count unavailable"))
        shutil.rmtree(self.out)
        with Harness(kernel=(RuntimeError("journal unavailable"), 0)) as h:
            with self.assertRaisesRegex(RuntimeError, "journal unavailable"):
                self.run_quiet(experiment(self.ref), self.spec, self.out, "abc", smoke=False)
            self.assert_restored(h)
        self.assertEqual(self.summary()["status"], "ERROR")
        self.assertEqual(h.calls, [])

    def test_real_recorders_restore_their_patches(self):
        from motar_vnext import gpu_port as GP
        native = LAB.NativeCapture()
        orig = SRD.BBB.run_batch_batched
        try:
            native.install()
            self.assertIsNot(SRD.BBB.run_batch_batched, orig)
        finally:
            native.uninstall()
        self.assertIs(SRD.BBB.run_batch_batched, orig)
        g0, _ = LAB.load_spec("search_v1_g0")
        belief = g0.recorders[0]
        orig = GP.DeterministicPresenceBelief.update
        try:
            belief.install()
            self.assertIsNot(GP.DeterministicPresenceBelief.update, orig)
        finally:
            belief.uninstall()
        self.assertIs(GP.DeterministicPresenceBelief.update, orig)

    def test_dirty_or_wrong_head_is_refused_before_any_output(self):
        write_refs(self.ref)
        with Harness():
            for state, head in ((dict(sha="abc", clean=False, repo="r"), "abc"),
                                (dict(sha="abc", clean=True, repo="r"), "def")):
                SI.source_state = lambda state=state: state
                with self.assertRaisesRegex(RuntimeError, "clean expected source"):
                    self.run_quiet(experiment(self.ref), self.spec, self.out, head, smoke=False)
                self.assertFalse(self.out.exists())

    def test_output_inside_a_worktree_is_refused(self):
        write_refs(self.ref)
        target = ROOT / "lab_out_refusal_test"
        try:
            with Harness():
                with self.assertRaises(ValueError):
                    self.run_quiet(experiment(self.ref), self.spec, target, "abc", smoke=False)
            self.assertFalse(target.exists())
        finally:
            shutil.rmtree(target, ignore_errors=True)


# ---------------------------------------------------------------------------------------------- pieces

class SpecsTest(unittest.TestCase):
    def test_every_spec_loads_and_lists(self):
        names = sorted(p.stem for p in LAB.SPECS.glob("*.py") if not p.stem.startswith("_"))
        self.assertEqual(names, ["k24_contact_replay", "k24_port_check", "k24_rule_ab", "search_v1_g0"])
        for name in names:
            exp, path = LAB.load_spec(name)
            self.assertIsInstance(exp, LAB.Experiment, name)
            self.assertEqual(exp.name, name)
            self.assertIsNone(LAB.spec_problem(path), name)
            self.assertTrue(any(a.must_match for a in exp.arms), "%s has no must-match parity arm" % name)
            with contextlib.redirect_stdout(io.StringIO()) as listed:
                self.assertEqual(LAB.main([name, "--list"]), 0)
            self.assertEqual(json.loads(listed.getvalue())["name"], name)
        self.assertIn("not in", LAB.spec_problem(ROOT / "tools" / "vnext_watch_train.py"))
        self.assertIn("not tracked", LAB.spec_problem(LAB.SPECS / "no_such_spec.py"))

    def test_spec_contents(self):
        g0, _ = LAB.load_spec("search_v1_g0")
        self.assertEqual([(a.name, a.command) for a in g0.arms],
                         [("POLICY", "policy"), ("PLANNER", "planner"), ("SPIN", "spin")])
        self.assertEqual(g0.arms[0].reference.tag, "ON_{i}")
        self.assertEqual(g0.parameters["local_r_m"], 1.5)
        port, _ = LAB.load_spec("k24_port_check")
        off, on = port.arms
        self.assertEqual((off.planner, off.filter, off.cells), ({}, {}, (0,)))
        self.assertEqual(on.planner, dict(final_clip_grace_frames=5, final_exit_keepout_ramp_s=3.0))
        self.assertEqual(on.filter, dict(target_escape_priority=True, target_escape_known_first=True))

    def test_script_mode(self):
        env = dict(os.environ, PYTHONNOUSERSITE="1", CUDA_VISIBLE_DEVICES="", PYTHONPATH=str(ROOT))
        done = subprocess.run([sys.executable, "-B", str(ROOT / "tools" / "vnext_lab.py"), "k24_port_check", "--list"],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertEqual(json.loads(done.stdout)["name"], "k24_port_check")

    def test_run_needs_out_and_head(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            LAB.main(["k24_port_check"])


class ArmTest(unittest.TestCase):
    def test_valid_arm(self):
        self.assertEqual(LAB.Arm("X", (0, 1), command="spin").command, "spin")

    def test_rejects(self):
        with self.assertRaises(ValueError):
            LAB.Arm("X", (0,), command="hover")
        with self.assertRaises(ValueError):
            LAB.Arm("X", (0,), must_match=True)
        with self.assertRaises(ValueError):
            LAB.Arm("X", ())
        with self.assertRaises(ValueError):
            LAB.Experiment("e", "q", ACTOR, (LAB.Arm("X", (0,)), LAB.Arm("X", (1,))))
        LAB.Experiment("e", "q", ACTOR, (LAB.Arm("X", (0,)), LAB.Arm("Y", (1,))))   # positive control
        with self.assertRaises(ValueError):
            LAB.Reference("/some/folder", "C_0")
        LAB.Reference("/some/folder", "C_{i}")                                     # positive controls
        LAB.Reference("/some/record.json")


class CompareTest(unittest.TestCase):
    def ref(self, pe, scene="s", obs="o"):
        return dict(per_env=pe, scene_digest=scene, observation_digest=obs, source="ref")

    def test_equal_matches(self):
        c = LAB.compare(dict(per_env=per_env(), scene_digest="s", observation_digest="o"), self.ref(per_env()))
        self.assertTrue(c["match"])
        self.assertEqual(c["n_diff"], {})

    def test_differences_are_counted(self):
        c = LAB.compare(dict(per_env=per_env(bad=2), scene_digest="s", observation_digest="o"), self.ref(per_env()))
        self.assertFalse(c["match"])
        self.assertEqual(c["n_diff"], {"outcome": 1})
        c = LAB.compare(dict(per_env=per_env(), scene_digest="s", observation_digest="x"), self.ref(per_env()))
        self.assertFalse(c["match"])
        c = LAB.compare(dict(per_env=per_env(), scene_digest="t", observation_digest="o"), self.ref(per_env()))
        self.assertFalse(c["match"])
        short = per_env()
        short["t_end"] = short["t_end"][:3]
        self.assertEqual(LAB.ndiff(short, per_env()), {"outcome": 0, "t_end": 1})

    def test_missing_reference_digest_is_reported_not_compared(self):
        c = LAB.compare(dict(per_env=per_env(), scene_digest="s", observation_digest="o"),
                        self.ref(per_env(), obs=None))
        self.assertTrue(c["match"])
        self.assertIsNone(c["observation_digest_equal"])
        self.assertEqual(c["checked"], ["per_env", "scene_digest"])

    def test_reference_record_and_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "rec.json").write_text(json.dumps(dict(cells=[dict(per_env=per_env(), scene_digest="s0"),
                                                                 dict(per_env=per_env(bad=0), scene_digest="s1")])))
            r = LAB.Reference(str(tmp / "rec.json")).load(1)
            self.assertEqual((r["scene_digest"], r["per_env"]["outcome"][0]), ("s1", "CRASH"))
            (tmp / "cells" / "C_3").mkdir(parents=True)
            (tmp / "cells" / "C_3" / "RESULT.json").write_text(
                json.dumps(dict(per_env=per_env(), scene_digest="s3", observation_digest="o3")))
            r = LAB.Reference(str(tmp / "cells"), "C_{i}").load(3)
            self.assertEqual((r["scene_digest"], r["observation_digest"]), ("s3", "o3"))

    def test_write_json_nulls_non_finite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            LAB.write_json(path, dict(a=float("nan"), b=[1.0, float("inf")]))
            self.assertEqual(json.loads(path.read_text()), dict(a=None, b=[1.0, None]))


class CommandTest(unittest.TestCase):
    def test_commands(self):
        v, w = torch.ones(3, 3), torch.ones(3)
        request = (v, w)
        self.assertIs(LAB.command("policy", request, None, None), request)
        sv, sw = LAB.command("spin", request, None, None)
        self.assertTrue(torch.equal(sv, torch.zeros(3, 3)))
        self.assertTrue(torch.equal(sw, torch.full((3,), float(AC.YAW_RATE_MAX))))
        self.assertGreater(float(AC.YAW_RATE_MAX), 0.0)
        with self.assertRaises(ValueError):
            LAB.command("hover", request, None, None)


if __name__ == "__main__":
    unittest.main()
