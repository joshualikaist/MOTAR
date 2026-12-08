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
    episode_s: float = 60.0
    moving_obstacles: int = 2
    moving_obstacle_draws: int = 0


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
        self.log, self.calls, self.resources = [], [], []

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
                                      planner=kw["planner_cfg"], steps=kw["steps"], n=spec["n"],
                                      episode_s=SI.bench_cfg(1, 1, 4).episode_s,
                                      moving=(SI.bench_cfg(1, 1, 4).moving_obstacles,
                                              SI.bench_cfg(1, 1, 4).moving_obstacle_draws),
                                      extra={k: kw[k] for k in ("search_speed_floor_mps", "episode_extras")
                                             if k in kw}))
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
            (RC, "configure_resources", lambda res: harness.resources.append(dict(res))), (RC, "load_full", lambda updater, ref: {}),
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
        self.assertEqual(names, ["k24_contact_replay", "k24_port_check", "k24_rule_ab", "n1_episode_length",
                                 "search_v1_g0"])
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


# ---------------------------------------------------------------------------------------------- N1 additions

N1_PARAMS = dict(run_dir="/runs/sr", ctrl_weights="/runs/sr/c.pth", ctrl_sha256="c" * 64, ctrl_digest="cd",
                 search_weights="/runs/sr/s.pth", search_sha256="s" * 64, search_digest="sd")


class LaunchParameterTest(unittest.TestCase):
    def test_unset_and_set(self):
        exp, _ = LAB.load_spec("n1_episode_length")
        self.assertEqual(LAB.unset_parameters(exp), sorted(N1_PARAMS))
        exp, _ = LAB.load_spec("n1_episode_length", N1_PARAMS)
        self.assertEqual(LAB.unset_parameters(exp), [])
        with self.assertRaises(ValueError):
            LAB.load_spec("n1_episode_length", dict(N1_PARAMS, other="1"))
        with self.assertRaises(ValueError):
            LAB.load_spec("k24_port_check", dict(x="1"))
        port, _ = LAB.load_spec("k24_port_check")
        self.assertEqual(LAB.unset_parameters(port), [])

    def test_n1_spec_contents(self):
        exp, _ = LAB.load_spec("n1_episode_length", N1_PARAMS)
        self.assertEqual((exp.plan, exp.episode_extras, exp.actor), ("search_reward_v1", True, None))
        self.assertEqual([a.name for a in exp.arms], ["CTRL_60_M2", "SEARCH_60_M2", "CTRL_60", "CTRL_120",
                                                      "SEARCH_120", "CTRL_120_F12", "SEARCH_120_F12", "K24_120"])
        arms = {a.name: a for a in exp.arms}
        self.assertTrue(all(a.cells == (0, 1, 2, 3) and a.command == "policy" and not a.planner and not a.filter
                            for a in exp.arms))
        c60 = arms["CTRL_60_M2"]
        self.assertTrue(c60.must_match)
        self.assertEqual((c60.reference.path, c60.reference.tag), ("/runs/sr/CTRL", "validation_k36_CTRL_{i}"))
        self.assertEqual((c60.episode_s, c60.search_speed_floor_mps), (None, None))
        self.assertEqual(c60.actor, LAB.Actor("/runs/sr/c.pth", "c" * 64, "cd", kind="weights"))
        self.assertEqual(arms["SEARCH_60_M2"].reference.tag, "validation_k36_SEARCH_{i}")
        for name, arm in arms.items():
            want = (2, None) if name.endswith("_M2") else (0, 2)
            self.assertEqual((arm.moving_obstacles, arm.moving_obstacle_draws), want, name)
        self.assertEqual((arms["CTRL_60"].actor, arms["CTRL_60"].episode_s, arms["CTRL_60"].must_match),
                         (c60.actor, None, False))
        self.assertEqual(arms["SEARCH_120"].actor, LAB.Actor("/runs/sr/s.pth", "s" * 64, "sd", kind="weights"))
        for name in ("CTRL_120", "SEARCH_120", "K24_120"):
            self.assertEqual((arms[name].episode_s, arms[name].search_speed_floor_mps), (120.0, None))
        for name in ("CTRL_120_F12", "SEARCH_120_F12"):
            self.assertEqual((arms[name].episode_s, arms[name].search_speed_floor_mps), (120.0, 1.2))
        self.assertEqual(arms["K24_120"].actor.kind, "full")
        self.assertIn("obs_sha256", exp.telemetry_keys)
        described = LAB.describe(exp)
        self.assertEqual(described["arms"][5]["search_speed_floor_mps"], 1.2)
        self.assertEqual((described["arms"][2]["moving_obstacles"], described["arms"][2]["moving_obstacle_draws"]),
                         (0, 2))
        self.assertEqual(described["plan"], "search_reward_v1")
        self.assertEqual(described["resources"], dict(preparation_timeout_s=2400))

    def test_run_refuses_unset_parameters(self):
        exp, path = LAB.load_spec("n1_episode_length")
        with tempfile.TemporaryDirectory() as tmp, Harness():
            out = Path(tmp) / "out"
            with self.assertRaisesRegex(ValueError, "launch parameters not set"):
                LAB.run(exp, path, out, "abc", smoke=False)
            self.assertFalse(out.exists())

    def test_cli_parameters(self):
        for argv in (["n1_episode_length", "--param", "run_dir"], ["n1_episode_length", "--smoke-steps", "5"],
                     ["n1_episode_length", "--param", "run_dir=a", "--param", "run_dir=b", "--list"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                LAB.main(argv)
        argv = ["n1_episode_length", "--list"] + sum((["--param", "%s=%s" % kv] for kv in N1_PARAMS.items()), [])
        with contextlib.redirect_stdout(io.StringIO()) as listed:
            self.assertEqual(LAB.main(argv), 0)
        self.assertEqual(json.loads(listed.getvalue())["arms"][0]["actor"]["path"], "/runs/sr/c.pth")


ACTOR_A, ACTOR_B = LAB.Actor("a", "sha", "dig"), LAB.Actor("b", "sha", "dig")


class ArmOptionsTest(unittest.TestCase):
    def test_validation(self):
        for kw in (dict(episode_s=0.0), dict(episode_s=float("nan")), dict(search_speed_floor_mps=0.0),
                   dict(search_speed_floor_mps=-1.0), dict(moving_obstacles=-1), dict(moving_obstacles=1.0),
                   dict(moving_obstacle_draws=2), dict(moving_obstacles=2, moving_obstacle_draws=2)):
            with self.assertRaises(ValueError):
                LAB.Arm("X", (0,), **kw)
        with self.assertRaises(ValueError):
            LAB.Actor("p", "s", "d", kind="other")
        with self.assertRaises(ValueError):
            LAB.Experiment("e", "q", None, (LAB.Arm("X", (0,), actor=ACTOR_A), LAB.Arm("Y", (0,))))
        with self.assertRaises(ValueError):
            LAB.Experiment("e", "q", ACTOR, (LAB.Arm("X", (0,)),), plan="other")
        LAB.Experiment("e", "q", None, (LAB.Arm("X", (0,), actor=ACTOR_A),))            # positive control

    def test_run_per_arm_actor_length_and_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            write_refs(tmp / "ref")
            ref = LAB.Reference(str(tmp / "ref"), "R_{i}")
            exp = LAB.Experiment("t", "q", None, (
                LAB.Arm("P", (0,), actor=ACTOR_A, reference=ref, must_match=True),
                LAB.Arm("L", (0, 1), actor=ACTOR_B, episode_s=120.0, search_speed_floor_mps=1.2),
                LAB.Arm("M", (0,), actor=ACTOR_A, episode_s=90.0, moving_obstacles=0, moving_obstacle_draws=2)),
                episode_extras=True)
            spec = tmp / "spec.py"
            spec.write_text("# spec\n")
            loaded = []
            with Harness() as h:
                RC.load_full = lambda updater, ref: loaded.append(ref["path"]) or {}
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(LAB.run(exp, spec, tmp / "out", "abc", smoke=False), 0)
                self.assertEqual(SI.bench_cfg, h.orig_bench_cfg)
            summary = json.loads((tmp / "out" / "LAB_SUMMARY.json").read_text())
        self.assertEqual(loaded, ["a", "b", "a"])
        self.assertEqual([(c["tag"], c["steps"], c["episode_s"]) for c in h.calls],
                         [("P_0", 10, 60.0), ("L_0", 1200, 120.0), ("L_1", 1200, 120.0), ("M_0", 900, 90.0)])
        self.assertEqual(h.calls[0]["extra"], dict(episode_extras=True))
        self.assertEqual(h.calls[1]["extra"], dict(search_speed_floor_mps=1.2, episode_extras=True))
        self.assertEqual([c["moving"] for c in h.calls], [(2, 0), (2, 0), (2, 0), (0, 2)])
        self.assertEqual((summary["cells"][3]["moving_obstacles"], summary["cells"][3]["moving_obstacle_draws"]), (0, 2))
        self.assertNotIn("moving_obstacles", summary["cells"][0])
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual(summary["cells"][1]["search_speed_floor_mps"], 1.2)
        self.assertEqual(sorted(summary["arm_actors"]), ["L", "M", "P"])
        self.assertNotIn("meta", summary)

    def test_resource_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            spec = tmp / "spec.py"
            spec.write_text("# spec\n")
            bad = LAB.Experiment("t", "q", ACTOR, (LAB.Arm("L", (0,)),), resources=dict(no_such_key=1))
            with Harness(), self.assertRaisesRegex(ValueError, "unknown resource overrides"):
                LAB.run(bad, spec, tmp / "smoke_bad", None, smoke=True)
            self.assertFalse((tmp / "smoke_bad").exists())
            exp = LAB.Experiment("t", "q", ACTOR, (LAB.Arm("L", (0,)),), resources=dict(preparation_timeout_s=2400))
            with Harness() as h, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(LAB.run(exp, spec, tmp / "smoke_a", None, smoke=True), 0)
        self.assertEqual(h.resources[0]["preparation_timeout_s"], 2400)
        self.assertEqual(h.resources[0]["tape_workers"], 0)
        self.assertEqual(PLAN["resources"]["preparation_timeout_s"], 1)
        self.assertNotIn("resources", LAB.describe(LAB.Experiment("t", "q", ACTOR, (LAB.Arm("L", (0,)),))))

    def test_smoke_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            spec = tmp / "spec.py"
            spec.write_text("# spec\n")
            exp = LAB.Experiment("t", "q", ACTOR, (LAB.Arm("L", (0, 1), episode_s=120.0),))
            with Harness() as h, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(LAB.run(exp, spec, tmp / "smoke_a", None, smoke=True, smoke_steps=1200), 0)
            summary = json.loads((tmp / "smoke_a" / "LAB_SUMMARY.json").read_text())
        self.assertEqual([(c["tag"], c["steps"], c["n"]) for c in h.calls], [("L_0", 1200, LAB.SMOKE_ENVS)])
        self.assertEqual((summary["status"], summary["smoke_steps"]), ("SMOKE_DONE", 1200))


class ResumeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "out"
        self.spec = self.tmp / "spec.py"
        self.spec.write_text("# spec\n")
        write_refs(self.tmp / "ref")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_quiet(self, exp, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return LAB.run(exp, self.spec, self.out, "abc", smoke=False, **kw)

    def summary(self):
        return json.loads((self.out / "LAB_SUMMARY.json").read_text())

    def interrupted(self):
        exp = experiment(self.tmp / "ref")
        with Harness(raise_on={"P_1"}):
            with self.assertRaisesRegex(RuntimeError, "cell failed"):
                self.run_quiet(exp)
        (self.out / "cells_P" / "P_1").mkdir()                       # a partial cell folder of the killed attempt
        return exp

    def test_resume_continues_after_the_last_completed_cell(self):
        exp = self.interrupted()
        self.assertEqual(self.summary()["status"], "ERROR")
        with self.assertRaises(FileExistsError), Harness():
            self.run_quiet(exp)
        with Harness(kernel=(0, 0)) as h:
            self.assertEqual(self.run_quiet(exp, resume=True), 0)
        s = self.summary()
        self.assertEqual(s["status"], "COMPLETE")
        self.assertEqual([c["tag"] for c in s["cells"]], ["P_0", "P_1", "S_0"])
        self.assertEqual([c["tag"] for c in h.calls], ["P_1", "S_0"])
        self.assertEqual(s["resumes"][0]["completed_cells"], ["P_0"])
        self.assertEqual(s["kernel_before"], 0)
        self.assertEqual(len(list((self.out / "cells_P").glob("P_1.aborted_*"))), 1)
        self.assertNotIn("error", s)
        with Harness(), self.assertRaisesRegex(RuntimeError, "cannot be resumed"):
            self.run_quiet(exp, resume=True)

    def test_resume_refusals(self):
        exp = self.interrupted()
        other = dataclasses.replace(exp, arms=exp.arms[:1])
        with Harness(), self.assertRaisesRegex(RuntimeError, "same experiment"):
            self.run_quiet(other, resume=True)
        with Harness(sources=[dict(sha="def", clean=True, repo="r")]):
            with self.assertRaisesRegex(RuntimeError, "clean expected source"):
                self.run_quiet(exp, resume=True)
        result = self.out / "cells_P" / "P_0" / "RESULT.json"
        result.write_text(result.read_text() + " ")
        with Harness(), self.assertRaisesRegex(RuntimeError, "changed on disk"):
            self.run_quiet(exp, resume=True)
        shutil.rmtree(self.out)
        with Harness(), self.assertRaises(FileNotFoundError):
            self.run_quiet(exp, resume=True)


class LoadActorTest(unittest.TestCase):
    def test_weights_kind(self):
        from motar_vnext.imitation import student as ST
        source, target = ST.build_actor_model(seed=1), ST.build_actor_model(seed=2)
        digest = RC.tensor_digest(source.state_dict())
        self.assertNotEqual(digest, RC.tensor_digest(target.state_dict()))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "w.pth"
            ST.save_checkpoint(source, str(path), dict(arm="CTRL", k=36))
            sha = SI.sha_file(path)
            updater = SimpleNamespace(actor=target)
            with self.assertRaisesRegex(RuntimeError, "hash mismatch"):
                LAB.load_actor(updater, LAB.Actor(str(path), "0" * 64, digest, kind="weights"))
            with self.assertRaisesRegex(RuntimeError, "digest mismatch"):
                LAB.load_actor(updater, LAB.Actor(str(path), sha, "x", kind="weights"))
            loaded = LAB.load_actor(updater, LAB.Actor(str(path), sha, digest, kind="weights"))
        self.assertEqual(loaded["digest"], digest)
        self.assertEqual(loaded["meta"]["arm"], "CTRL")
        self.assertEqual(RC.tensor_digest(target.state_dict()), digest)


class PlanApiTest(unittest.TestCase):
    def test_search_reward_plan(self):
        api = LAB.plan_api("search_reward_v1")
        plan = api.plan()
        self.assertEqual([(c["seed"], c["bars"], c["n"], c["offset"]) for c in plan["population"]["validation"]],
                         [(142001, 170, 128, 0), (142001, 170, 128, 128), (142002, 205, 128, 0),
                          (142002, 205, 128, 128)])
        self.assertEqual(api.reward_config(plan).reward_version, "simple_v1")
        self.assertEqual(api.outcome_config(plan).success_rule, "watch_v1")
        self.assertFalse(api.planner_config(plan).stop_hold_latch)
        with tempfile.TemporaryDirectory() as tmp:
            backend = api.backend(plan, Path(tmp), "cpu", 1200)
        self.assertEqual((backend.arm, backend.steps), ("CTRL", 1200))
        self.assertEqual(backend.base_cfg(plan["population"]["validation"][0]).reward_cfg.reward_version, "simple_v1")
        self.assertEqual(LAB.plan_api("watch_v1").name, "watch_v1")
        with self.assertRaises(ValueError):
            LAB.plan_api("other")


if __name__ == "__main__":
    unittest.main()
