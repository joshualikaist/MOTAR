"""CPU tests of the C1 prerequisites fixed on 2026-12-01 (B0 preregistration section 14 open items, B0 pre-run review r1
P2/P3, B0 results review r1). No Isaac Gym, no CUDA: the fake task of tests/test_vnext_isaac_wrapper.py drives the wrapper
aerial_gym/task/navrl_task/navrl_vnext.py; tools are loaded by path.

Each negative check has a positive control (AGENTS.md "Checks must be non-vacuous"):
 1. filter penalty = F's own change (u_f_in vs u_f_out): D's start-up scan override is not penalised although the request
    and the executed command differ; an R6 intervention is penalised by exactly -k |u_f_in - u_f_out|;
 2. ego-estimate error E1 (X1's model, imported from motar_vnext/x1_memory.py): drift rho * path along a horizontal unit
    vector, yaw walk sigma 1 deg / sqrt(min), zero at reset; the pipeline sees the transformed pose (VNEXT_DRIFT=e1) and
    the true pose with VNEXT_DRIFT=off; T-GT2 still holds with E1;
 3. launcher vertical speed cap default 0.5 m/s (and the knob is live);
 4. RSS guard counts every process of the run's tree once (the bash watchdog counted the python process twice);
 5. kind-to-preregistration binding in the entry and the launcher;
 6. inherited behaviour switches (AERIAL_RL_PLAIN_STATS, ...) stripped by the launcher, refused by the entry; the receipt's
    full-environment record redacts credential-like names;
 7. VRAM guard: > limit for > hold_s after epoch 1, CUDA OOM, settled-memory alarm, RSS cap; minibatch-1,024 fallback YAML
    only when the preregistration names it;
 8. VNEXT_TEST_NOSCAN: a T-GT3 window over SEARCH / CONFIRM / OBSERVE / FINAL with the per-mode coverage floor of
    tools/vnext_tgt3_compare.py (scan ON fails the floor);
 9. ray-aligned track measurement covariance (B0 results review): track_corr_xy non-zero for a diagonal ray, exactly 0
    for an axis-aligned ray and for the isotropic model; isotropic equivalence of the KF update;
10. OUT_OF_BOUNDS recorded per bound (x/y arena edge, z low, z high).
"""
import collections
import importlib.util
import inspect
import io
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
HERE = str(pathlib.Path(__file__).resolve().parent)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_vnext_isaac_wrapper as W               # noqa: E402  (fake task; raises SkipTest without warp)

from motar_vnext import belief as B                # noqa: E402
from motar_vnext import geometry as G              # noqa: E402
from motar_vnext import obs_builder as OB          # noqa: E402
from motar_vnext import outcome_reward as OR       # noqa: E402
from motar_vnext import pipeline as PL             # noqa: E402
from motar_vnext import planner_a as PA            # noqa: E402
from motar_vnext import safety_filter as SF        # noqa: E402
from motar_vnext import x1_memory as X1            # noqa: E402

VN, E, R = W.VN, W.E, W.R
LAUNCHER = ROOT / "tools" / "train_vnext_c.sh"
B0_PREREG = ROOT / "docs" / "plans" / "prereg_vnext_b0_v1_2026-12-01.md"
B0_AMEND = ROOT / "docs" / "plans" / "prereg_vnext_b0_v1_amendment1_2026-12-01.md"
TLOAD = ROOT / "docs" / "plans" / "prereg_tload_v1.md"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GD = _load("vnext_run_guard_under_test", ROOT / "tools" / "vnext_run_guard.py")
C = _load("vnext_tgt3_compare_under_test", ROOT / "tools" / "vnext_tgt3_compare.py")


def _vec_index(name):
    i = 0
    for field, n in OB.ACTOR_VEC_FIELDS:
        if field == name:
            return i
        i += n
    raise KeyError(name)


CORR = OB.ACTOR_FLAT_DIM - OB.ACTOR_VEC_DIM + _vec_index("track_corr_xy")


def _wrap(a):
    return torch.atan2(torch.sin(a), torch.cos(a))


# ==== 1. filter penalty: F only =======================================================================================
class FilterPenaltyFOnly(unittest.TestCase):
    def test_scan_override_is_not_penalised(self):
        task = W.make_task(1, s=W.settings(VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1))        # scan ON (default)
        rt = task._vnext_rt
        self.assertEqual(int(rt.pipe.modes.mode[0]), PA.SCAN)
        task.transform_action_to_command(torch.tensor([[1.0, 0.0, 0.0, 0.0]]))
        self.assertTrue(bool(rt.finfo["scan"][0]))
        self.assertFalse(bool(rt.finfo["f_intervened"][0]))
        # the request and the executed command differ by D's override (the former wiring penalised this)
        self.assertGreater(float((rt.u_policy - rt.u_filt).norm()), 1.0)
        task.compute_state_reward_and_terminations()
        self.assertEqual(float(task._vnext_terms["filter"][0]), 0.0)
        self.assertEqual(float((rt.uf_in - rt.uf_out).abs().max()), 0.0)
        # the smoothness term still reads the executed command
        exp = -OR.RewardConfig().k_smooth * float((rt.u_filt ** 2).sum())
        self.assertAlmostEqual(float(task._vnext_terms["smooth"][0]), exp, places=6)

    def test_f_intervention_is_penalised(self):
        bars = [(21.0, 20.0 + 0.3 * j, 0.15, 0.15) for j in range(-4, 5)]
        task = W.make_task(2, s=W.settings(VNEXT_SCAN=0, VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1), bars=bars)
        for _ in range(4):
            W.physics_step(task, torch.zeros(2, 4))
        task.obs_dict["robot_linvel"] = torch.tensor([[1.5, 0.0, 0.0]]).expand(2, 3).clone()
        task.process_obs_for_task()
        rt = task._vnext_rt
        task.transform_action_to_command(torch.tensor([[1.0, 0.0, 0.0, 0.0]]).expand(2, 4).clone())
        self.assertTrue(bool(rt.finfo["f_intervened"].all()))
        task.compute_state_reward_and_terminations()
        f_in, f_out = rt.finfo["u_f_in"], rt.finfo["u_f_out"]
        diff = (f_in - f_out)[:, [0, 1, 3]].norm(dim=-1)
        exp = -OR.RewardConfig().k_filter * diff
        got = task._vnext_terms["filter"]
        self.assertTrue(bool((got < -1e-4).all()), got)
        self.assertLess(float((got - exp).abs().max()), 1e-6)
        self.assertEqual(float(rt.uf_in[:, 2].abs().max()) + float(rt.uf_out[:, 2].abs().max()), 0.0)   # vz zeroed

    def test_f_off_never_penalised(self):
        s = W.settings(VNEXT_FILTER_LEVEL="OFF", VNEXT_SCAN=0, VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1)
        task = W.make_task(3, s=s)
        g = torch.Generator().manual_seed(2)
        for _ in range(5):
            W.physics_step(task, (torch.rand(3, 4, generator=g) * 2 - 1) * 0.6)
            self.assertEqual(float(task._vnext_terms["filter"].abs().max()), 0.0)
        self.assertGreater(float(task._vnext_terms["smooth"].abs().max()), 0.0)      # the run is not idle


# ==== 2. ego-estimate error E1 ========================================================================================
class EgoDriftE1(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(VN.settings_from_env({})["VNEXT_DRIFT"], "off")
        self.assertEqual(VN.settings_from_env({"VNEXT_DRIFT": "e1"})["VNEXT_DRIFT"], "e1")
        for bad in ({"VNEXT_DRIFT": "e2"}, {"VNEXT_DRIFT": "e1", "VNEXT_DRIFT_MPS": "0.05"}):
            with self.assertRaises(ValueError):
                VN.settings_from_env(bad)
        self.assertEqual(VN.settings_from_env({"VNEXT_DRIFT_MPS": "0.05"})["VNEXT_DRIFT"], "off")

    def test_model_matches_x1_e1(self):
        N = 256
        g = torch.Generator().manual_seed(5)
        ego = VN.EgoDriftE1(N, 0.1, torch.device("cpu"), g)
        xc = X1.X1Config()
        p0 = torch.zeros(N, 3)
        p0[:, 0] = torch.arange(N, dtype=torch.float32) * 0.1 - 10.0
        p0[:, 2] = 1.5
        ego.reset(torch.arange(N), p0)
        ego.step(p0)                                                  # the reset observation: no error yet
        self.assertEqual(float(ego.psi.abs().max()) + float(ego.path.abs().max()), 0.0)
        self.assertTrue(torch.equal(ego.to_est(p0), p0))
        lo, hi = xc.rho_range
        self.assertTrue(bool(((ego.rho >= lo) & (ego.rho <= hi)).all()))
        self.assertLess(float((ego.dir.norm(dim=-1) - 1).abs().max()), 1e-6)
        self.assertEqual(float(ego.dir[:, 2].abs().max()), 0.0)
        v = torch.tensor([0.09, 0.12, 0.0])                           # 0.15 m per 0.1 s step
        psis = [ego.psi.clone()]
        for k in range(1, 601):
            P = p0 + k * v
            ego.step(P)
            psis.append(ego.psi.clone())
        self.assertLess(float((ego.path - 90.0).abs().max()), 2e-3)
        inc = torch.stack(psis[1:]) - torch.stack(psis[:-1])
        sigma = math.radians(xc.yaw_rw_deg_sqrt_min) * math.sqrt(0.1 / 60.0)
        self.assertLess(abs(float(inc.std()) / sigma - 1.0), 0.02)
        self.assertLess(abs(float(inc.mean())), 4 * sigma / math.sqrt(inc.numel()))
        self.assertLess(abs(float(ego.psi.std()) / math.radians(1.0) - 1.0), 0.15)    # 1 deg after one minute
        # the estimate = X1's transform about the episode start, recomputed here in float64
        P64 = P.double()
        dl = ego.rho.double()[:, None] * ego.path.double()[:, None] * ego.dir.double()
        c, s = torch.cos(ego.psi.double()), torch.sin(ego.psi.double())
        rel = P64 - p0.double()
        rot = torch.stack([c * rel[:, 0] - s * rel[:, 1], s * rel[:, 0] + c * rel[:, 1], rel[:, 2]], -1)
        exp = p0.double() + rot + dl
        est = ego.to_est(P)
        self.assertLess(float((est.double() - exp).abs().max()), 1e-4)
        self.assertGreater(float(ego.delta().norm(dim=-1).min()), 0.17)                # rho >= 0.2 % of 90 m
        self.assertLess(abs(float((ego.delta().norm(dim=-1) - ego.rho * 90.0).abs().max())), 2e-4)
        self.assertGreater(float((est - P)[:, :2].norm(dim=-1).mean()), 0.5)           # drift + yaw about p0
        self.assertEqual(float((est - P)[:, 2].abs().max()), 0.0)                       # horizontal only
        # attitude: R(q_est) = Rz(psi) R(q)
        q = G.quat_from_euler(torch.rand(N) * 0.4 - 0.2, torch.rand(N) * 0.4 - 0.2, torch.rand(N) * 6 - 3)
        Rq, Re = G.quat_to_rotmat(q), G.quat_to_rotmat(ego.quat(q))
        self.assertLess(float((Re - X1.rotz_mat(ego.psi) @ Rq).abs().max()), 1e-5)
        self.assertLess(float(_wrap(G.yaw_of(ego.quat(q)) - G.yaw_of(q) - ego.psi).abs().max()), 1e-5)
        # reset of a subset: zero error there, fresh draws, others untouched
        rho_before, path_before = ego.rho.clone(), ego.path.clone()
        ids = torch.arange(0, N, 2)
        ego.reset(ids, P[ids])
        ego.step(P)
        self.assertEqual(float(ego.psi[ids].abs().max()), 0.0)
        self.assertTrue(torch.equal(ego.to_est(P)[ids], P[ids]))
        self.assertGreater(float((ego.rho[ids] - rho_before[ids]).abs().max()), 0.0)
        self.assertTrue(torch.equal(ego.rho[1::2], rho_before[1::2]))                  # others keep their episode
        self.assertTrue(torch.equal(ego.path[1::2], path_before[1::2]))                # (P did not move: +0 m)
        self.assertGreater(float(ego.psi[1::2].abs().min()), 0.0)

    def _drive(self, drift, steps=40):
        s = W.settings(VNEXT_DRIFT=drift, VNEXT_SCAN=0, VNEXT_FILTER_LEVEL="OFF", VNEXT_STOP_HOLD_LATCH=0,
                       VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1)
        task = W.make_task(4, s=s, bars=[(38.0, 2.0, 0.15, 0.15)])
        rt = task._vnext_rt
        cap = {}

        def hook(tk, sim):
            cap.update(p=sim.p.clone(), q=sim.q.clone(), v=sim.v.clone(), p_est=sim.p_est.clone(),
                       q_est=sim.q_est.clone(), v_est=sim.v_est.clone())
        rt.post_emulator_hook = hook
        a = torch.tensor([[0.8, 0.0, 0.0, 0.05]]).expand(4, 4).clone()
        for _ in range(steps):
            W.physics_step(task, a)
        return task, rt, cap

    def test_pipeline_sees_the_e1_estimate(self):
        task, rt, cap = self._drive("e1")
        keep = task.sim_env.sim_steps == 40                                         # envs without a reset
        self.assertGreater(int(keep.sum()), 0)
        p_O = cap["p"] - rt.centre
        err = (cap["p_est"] - p_O)[keep, :2].norm(dim=-1)
        self.assertTrue(bool((err > 0.005).all()), err)                              # >= 0.2 % of ~4.8 m
        self.assertLess(float((cap["p_est"] - rt.ego.to_est(p_O)).abs().max()), 1e-6)
        self.assertTrue(torch.equal(rt.out.p_est, cap["p_est"]))                     # what the pipeline used
        dyaw = _wrap(G.yaw_of(cap["q_est"]) - G.yaw_of(cap["q"]) - rt.ego.psi)
        self.assertLess(float(dyaw.abs().max()), 1e-5)
        self.assertGreater(float(rt.ego.psi[keep].abs().max()), 0.0)
        self.assertLess(float((rt.out.yaw - G.yaw_of(cap["q_est"])).abs().max()), 1e-6)
        self.assertLess(float((cap["v_est"] - X1.rotate_z(cap["v"], rt.ego.psi)).abs().max()), 1e-6)
        rt.stream = io.StringIO()
        rt.report()
        self.assertIn("ego_e1 mean_err_m=", rt.stream.getvalue())
        info = VN._ego_record(rt.s)
        self.assertEqual((info["model"], info["jumps"]), ("e1", False))

    def test_drift_off_is_the_true_pose(self):
        task, rt, cap = self._drive("off")
        self.assertIsNone(rt.ego)
        self.assertTrue(torch.equal(cap["p_est"], cap["p"] - rt.centre))
        self.assertTrue(torch.equal(cap["q_est"], cap["q"]) and torch.equal(cap["v_est"], cap["v"]))
        rt.stream = io.StringIO()
        rt.report()
        self.assertNotIn("ego_e1", rt.stream.getvalue())

    def test_tgt2_holds_with_e1(self):
        """GT changed after the emulator leaves the actor bytes unchanged with E1 on; DetectorOutput changes them."""
        def run(kind):
            s = W.settings(VNEXT_DRIFT="e1", VNEXT_START_OBSERVE_FRAC=1.0, VNEXT_SCAN=0)
            task = W.make_task(3, s=s, bars=[(26.0, 20.0, 0.15, 0.15), (23.0, 24.0, 0.12, 0.12)])
            rt = task._vnext_rt

            def hook(tk, sim):
                if kind == "gt":
                    sim.tgt = sim.tgt + 5.0
                    sim.lo, sim.hi = sim.lo + 2.0, sim.hi + 2.0
                    sim.render.kind[:] = R.KIND_TARGET
                elif kind == "det":
                    sim.det.u = sim.det.u + torch.where(sim.det.detected, torch.full_like(sim.det.u, 9.0),
                                                        torch.zeros_like(sim.det.u))
            rt.post_emulator_hook = hook
            g = torch.Generator().manual_seed(11)
            acts, sts, dets = [], [], 0
            for _ in range(10):
                W.physics_step(task, (torch.rand(3, 4, generator=g) * 2 - 1) * 0.3)
                acts.append(rt.actor.clone())
                sts.append(rt.states.clone())
                dets += int(rt.sim.det.detected.sum())
            return acts, sts, dets
        a0, s0, d0 = run(None)
        a1, s1, _ = run("gt")
        a2, _, _ = run("det")
        self.assertGreater(d0, 3)
        for k, (x, y) in enumerate(zip(a0, a1)):
            self.assertEqual(x.numpy().tobytes(), y.numpy().tobytes(), "actor bytes differ at step %d" % k)
        self.assertGreater(sum(int(not torch.equal(x, y)) for x, y in zip(s0, s1)), 0)
        self.assertGreater(sum(int(not torch.equal(x, y)) for x, y in zip(a0, a2)), 0)


# ==== launcher helpers ================================================================================================
def _clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAVRL_", "VNEXT_", "AERIAL_", "PYTORCH_", "OMP_"))}
    env["VNEXT_PYTHON"] = sys.executable
    env.update({k: str(v) for k, v in extra.items()})
    return env


def _launch(args, env, root=ROOT):
    return subprocess.run(["bash", str(pathlib.Path(root) / "tools" / "train_vnext_c.sh")] + list(args) +
                          ["--preflight-only"], cwd=str(root), env=env, capture_output=True, text=True, timeout=120)


def _env_lines(out):
    return dict(ln[len("[vnext-train] env "):].split("=", 1) for ln in out.splitlines()
                if ln.startswith("[vnext-train] env "))


class _TempRoot:
    """A minimal copy of the repository layout for launcher runs with a C1 preregistration (the real repository has
    none yet): the launcher copied, the entry linked (it resolves its own path to the real repository), an empty
    aerial_gym package for the PYTHONPATH guard, and docs/plans/<files>."""

    def __init__(self, plans):
        self.tmp = tempfile.TemporaryDirectory()
        r = pathlib.Path(self.tmp.name).resolve()
        (r / "tools").mkdir()
        shutil.copy2(LAUNCHER, r / "tools" / "train_vnext_c.sh")
        (r / "tools" / "vnext_entry.py").symlink_to(ROOT / "tools" / "vnext_entry.py")
        (r / "aerial_gym").mkdir()
        (r / "aerial_gym" / "__init__.py").write_text("")
        (r / "docs" / "plans").mkdir(parents=True)
        for name, text in plans.items():
            (r / "docs" / "plans" / name).write_text(text)
        self.root = r

    def __enter__(self):
        return self.root

    def __exit__(self, *exc):
        self.tmp.cleanup()


C1_NAME = "prereg_vnext_c1_v1_2026-12-05.md"
C1_TEXT = "# C1 — vNext pilot (test fixture)\n\nbody\n"


# ==== 3. vertical speed cap; 5. kind binding; 6. environment (launcher) ===============================================
class Launcher(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.TemporaryDirectory()
        self.addCleanup(self.out.cleanup)

    def env(self, **extra):
        return _clean_env(VNEXT_OUT_ROOT=self.out.name, **extra)

    def test_b0_defaults_vz_cap_and_guard(self):
        r = _launch(["--kind", "b0", "--prereg", str(B0_PREREG)], self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        env = _env_lines(r.stdout)
        self.assertEqual(env["NAVRL_ALT_HOLD_VMAX"], "0.5")
        self.assertNotIn("VNEXT_DRIFT", env)
        self.assertIn("--vram-limit-mib 0", r.stdout)
        self.assertIn("yaml=ppo_vnext_c.yaml", r.stdout)
        self.assertFalse(any(pathlib.Path(self.out.name).iterdir()))                    # nothing written
        r = _launch(["--kind", "b0", "--prereg", str(B0_PREREG)], self.env(VNEXT_ALT_HOLD_VMAX="0.7"))
        self.assertEqual(_env_lines(r.stdout)["NAVRL_ALT_HOLD_VMAX"], "0.7")           # the knob is live

    def test_kind_binding(self):
        for args in (["--kind", "c1", "--prereg", str(B0_PREREG)], ["--kind", "b0", "--prereg", str(TLOAD)],
                     ["--kind", "b0", "--prereg", str(B0_AMEND)]):
            r = _launch(args, self.env())
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("preregistration", r.stderr)
        plans = {C1_NAME: C1_TEXT, "prereg_vnext_c1_v1_2026-12-06.md": "# B0 — wrong kind in the title\n"}
        with _TempRoot(plans) as root:
            r = _launch(["--kind", "c1", "--prereg", str(root / "docs/plans" / C1_NAME)], self.env(), root)
            self.assertEqual(r.returncode, 0, r.stderr)
            env = _env_lines(r.stdout)
            self.assertEqual((env["VNEXT_DRIFT"], env["VNEXT_START_OBSERVE_FRAC"], env["NAVRL_ALT_HOLD_VMAX"]),
                             ("e1", "0.25", "0.5"))
            for flag in ("--vram-limit-mib 7444", "--train-log", "--active-after-epoch 1", "--alarm-ref-mib 6672",
                         "--alarm-margin-mib 400", "--vram-hold-s 5"):
                self.assertIn(flag, r.stdout)
            r = _launch(["--kind", "c1", "--prereg", str(root / "docs/plans/prereg_vnext_c1_v1_2026-12-06.md")],
                        self.env(), root)
            self.assertEqual(r.returncode, 2)
            self.assertIn("title", r.stderr)
            r = _launch(["--kind", "b0", "--prereg", str(root / "docs/plans" / C1_NAME)], self.env(), root)
            self.assertEqual(r.returncode, 2)
            r = _launch(["--kind", "c1", "--prereg", str(root / "docs/plans" / C1_NAME)],
                        self.env(VNEXT_TEST="1", VNEXT_TEST_NOSCAN="1"), root)
            self.assertEqual(r.returncode, 2)                                          # test switch refused in c1
        r = _launch(["--kind", "b0", "--prereg", str(B0_PREREG)], self.env(VNEXT_TEST="1", VNEXT_TEST_NOSCAN="1"))
        self.assertEqual(r.returncode, 0, r.stderr)                                    # allowed in b0

    def test_import_origin_rejects_a_foreign_current_directory(self):
        with _TempRoot({C1_NAME: C1_TEXT}) as root:
            args = ["--kind", "c1", "--prereg", str(root / "docs/plans" / C1_NAME)]
            valid = _launch(args, self.env(), root)
            self.assertEqual(valid.returncode, 0, valid.stderr)
            foreign = subprocess.run(
                ["bash", str(root / "tools/train_vnext_c.sh")] + args + ["--preflight-only"],
                cwd=str(ROOT), env=self.env(), capture_output=True, text=True, timeout=120)
            self.assertEqual(foreign.returncode, 2, foreign.stderr)
            self.assertIn("aerial_gym resolves outside this tree", foreign.stderr)
            self.assertIn(str(ROOT / "aerial_gym/__init__.py"), foreign.stderr)

    def test_minibatch_fallback_needs_the_prereg_to_name_it(self):
        named = C1_TEXT + "fallback: ppo_vnext_c_mb1024.yaml through --minibatch-fallback\n"
        with _TempRoot({C1_NAME: C1_TEXT, "prereg_vnext_c1_v2_2026-12-07.md": named}) as root:
            r = _launch(["--kind", "c1", "--prereg", str(root / "docs/plans" / C1_NAME), "--minibatch-fallback"],
                        self.env(), root)
            self.assertEqual(r.returncode, 2)
            self.assertIn("ppo_vnext_c_mb1024.yaml", r.stderr)
            r = _launch(["--kind", "c1", "--prereg", str(root / "docs/plans/prereg_vnext_c1_v2_2026-12-07.md"),
                         "--minibatch-fallback"], self.env(), root)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("yaml=ppo_vnext_c_mb1024.yaml", r.stdout)

    def test_inherited_behaviour_switches_are_stripped(self):
        r = _launch(["--kind", "b0", "--prereg", str(B0_PREREG)],
                    self.env(AERIAL_RL_PLAIN_STATS="1", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
                             OMP_NUM_THREADS="3", NAVRL_FOO="1", VNEXT_WARP="1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        stripped = [ln for ln in r.stdout.splitlines() if ln.startswith("[vnext-train] stripped:")][0].split()[2:]
        for name in ("AERIAL_RL_PLAIN_STATS", "PYTORCH_CUDA_ALLOC_CONF", "OMP_NUM_THREADS", "NAVRL_FOO"):
            self.assertIn(name, stripped)
        env = _env_lines(r.stdout)
        self.assertNotIn("AERIAL_RL_PLAIN_STATS", env)
        self.assertNotIn("NAVRL_FOO", env)
        self.assertEqual((env["VNEXT_WARP"], env["AERIAL_GYM_SIM_NAME"]), ("1", "base_sim"))   # kept / set


# ==== 5. / 6. entry ===================================================================================================
class EntryBindingAndEnvironment(unittest.TestCase):
    def test_prereg_kind_problems(self):
        self.assertEqual(E.prereg_kind_problems("b0", str(B0_PREREG)), [])
        for kind, path in (("c1", B0_PREREG), ("b0", B0_AMEND), ("c1", TLOAD), ("b0", TLOAD)):
            self.assertTrue(E.prereg_kind_problems(kind, str(path)), (kind, path))
        with tempfile.TemporaryDirectory() as d:
            repo = pathlib.Path(d).resolve()
            plans = repo / "docs" / "plans"
            plans.mkdir(parents=True)
            (plans / C1_NAME).write_text(C1_TEXT)
            (plans / "prereg_vnext_c1_v1_2026-12-06.md").write_text("# B0 — wrong\n")
            (plans / "prereg_vnext_c1_v1_2026-12-08.md").write_text("# C10 — other\n")
            (plans / "prereg_vnext_c1_v1_amendment1_2026-12-05.md").write_text("# C1 amendment\n")
            (repo / "docs" / C1_NAME).write_text(C1_TEXT)
            self.assertEqual(E.prereg_kind_problems("c1", str(plans / C1_NAME), repo=repo), [])
            self.assertTrue(E.prereg_kind_problems("b0", str(plans / C1_NAME), repo=repo))
            for name in ("prereg_vnext_c1_v1_2026-12-06.md", "prereg_vnext_c1_v1_2026-12-08.md",
                         "prereg_vnext_c1_v1_amendment1_2026-12-05.md"):
                self.assertTrue(E.prereg_kind_problems("c1", str(plans / name), repo=repo), name)
            self.assertTrue(E.prereg_kind_problems("c1", str(repo / "docs" / C1_NAME), repo=repo))

    def test_env_strip_refusal_and_redaction(self):
        env = {"AERIAL_RL_PLAIN_STATS": "1", "AERIAL_RUN_TAG": "t", "AERIAL_GYM_SIM_NAME": "base_sim",
               "PYTHONPATH": "/x", "PYTHONNOUSERSITE": "1", "PYTHONOPTIMIZE": "1", "PYTORCH_CUDA_ALLOC_CONF": "a",
               "NVIDIA_TF32_OVERRIDE": "0", "LD_PRELOAD": "/l.so", "OMP_NUM_THREADS": "2", "TORCHINDUCTOR_X": "1",
               "NUM_ENVS": "64", "VNEXT_WARP": "1", "NAVRL_SEED": "1", "HOME": "/h", "CUDA_VISIBLE_DEVICES": "0",
               "LD_LIBRARY_PATH": "/lib"}
        self.assertEqual(E.env_strip_names(env), sorted(["AERIAL_RL_PLAIN_STATS", "PYTHONOPTIMIZE",
                                                         "PYTORCH_CUDA_ALLOC_CONF", "NVIDIA_TF32_OVERRIDE",
                                                         "LD_PRELOAD", "OMP_NUM_THREADS", "TORCHINDUCTOR_X",
                                                         "NUM_ENVS"]))
        self.assertTrue(E.env_problems(env))
        clean = {k: v for k, v in env.items() if k not in E.env_strip_names(env)}
        self.assertEqual(E.env_problems(clean), [])
        rec = E.env_record({"GITHUB_TOKEN": "s1", "MY_API_KEY": "s2", "AWS_SECRET_ACCESS_KEY": "s3",
                            "SSH_AUTH_SOCK": "/s", "HOME": "/h", "KEYBOARD_LAYOUT": "us", "NAVRL_SEED": "3"})
        self.assertEqual([k for k, v in rec.items() if v == "<redacted>"],
                         ["AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN", "MY_API_KEY", "SSH_AUTH_SOCK"])
        self.assertEqual((rec["HOME"], rec["KEYBOARD_LAYOUT"], rec["NAVRL_SEED"]), ("/h", "us", "3"))
        self.assertIn('"env_full": env_record(os.environ)', inspect.getsource(E.main))
        # the entry refuses an inherited switch end to end (positive control: the same call without it)
        argv = ["--kind", "b0", "--prereg", str(B0_PREREG), str(E.RUNNER), "--file", str(E.YAML), "--task",
                "navrl_task", "--num_envs", "128", "--train", "--max_epochs", "20"]
        base = dict(W.GOOD_TASK_ENV, **W.GOOD_PPO_ENV, PYTHONPATH=str(ROOT))
        clean_git = lambda *a: ""                                                      # noqa: E731
        origin = str(ROOT / "aerial_gym" / "__init__.py")
        with tempfile.TemporaryDirectory() as d:
            base["VNEXT_RECEIPT"] = os.path.join(d, "r.json")
            self.assertEqual(E.settings(environ=base, argv=argv, git_fn=clean_git, origin=origin)["kind"], "b0")
            with self.assertRaises(SystemExit) as cm:
                E.settings(environ=dict(base, AERIAL_RL_PLAIN_STATS="1"), argv=argv, git_fn=clean_git, origin=origin)
            self.assertIn("AERIAL_RL_PLAIN_STATS", str(cm.exception))
        out = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "tools" / "vnext_entry.py"), "--env-strip-names"],
                             env=dict(_clean_env(), AERIAL_RL_PLAIN_STATS="1"), capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("AERIAL_RL_PLAIN_STATS", out.stdout.split())
        self.assertNotIn("VNEXT_PYTHON", out.stdout.split())

    def test_fallback_yaml_and_hashes(self):
        import yaml
        main = yaml.safe_load(E.YAML.read_text())
        fb = yaml.safe_load(E.YAML_MB1024.read_text())
        self.assertEqual((fb["params"]["config"]["minibatch_size"],
                          fb["params"]["config"]["central_value_config"]["minibatch_size"]), (1024, 1024))
        fb["params"]["config"]["minibatch_size"] = 2048
        fb["params"]["config"]["central_value_config"]["minibatch_size"] = 2048
        self.assertEqual(fb, main)                                                      # nothing else differs
        rest = ["--file", str(E.YAML_MB1024), "--task", "navrl_task", "--num_envs", "128", "--train"]
        self.assertEqual(E.runner_args_problems(rest), [])
        self.assertTrue(E.fallback_yaml_problems(rest, str(B0_PREREG)))
        self.assertEqual(E.fallback_yaml_problems(["--file", str(E.YAML)], str(B0_PREREG)), [])
        with tempfile.NamedTemporaryFile("w", suffix=".md") as fh:
            fh.write("# C1\nppo_vnext_c_mb1024.yaml via --minibatch-fallback\n")
            fh.flush()
            self.assertEqual(E.fallback_yaml_problems(rest, fh.name), [])
        self.assertTrue(E.runner_args_problems(["--file", str(ROOT / "x.yaml"), "--task", "navrl_task",
                                                "--num_envs", "128"]))
        self.assertEqual(E.ppo_env_problems(W.GOOD_PPO_ENV, VN.settings_from_env({}), E.YAML_MB1024), [])
        h = E.source_hashes()
        for key in ("vnext_run_guard", "ppo_vnext_c_mb1024_yaml"):
            self.assertEqual(len(h[key]), 64, key)


# ==== 4. / 7. run guard ===============================================================================================
def _sleeper(seconds=30):
    return subprocess.Popen(["sleep", str(seconds)])


class RunGuard(unittest.TestCase):
    def test_tree_counts_each_process_once(self):
        # launcher process layout: timeout (RUN_PID) -> python (entry, runner). The former watchdog summed
        # `pgrep -P RUN_PID` and `pgrep -f vnext_entry.py` (both match the python process).
        parents = {500: 1, 501: 500, 777: 1}
        old_sum_pids = [p for p, pp in parents.items() if pp == 500] + [500, 501]
        self.assertEqual(collections.Counter(old_sum_pids)[501], 2)                     # the double count
        self.assertEqual(GD.process_tree(500, parents), [500, 501])
        self.assertEqual(GD.process_tree(777, parents), [777])
        code = "import subprocess, time; p = subprocess.Popen(['sleep', '30']); time.sleep(30)"
        root = subprocess.Popen([sys.executable, "-c", code])
        try:
            t_end = time.time() + 10
            pids = []
            while time.time() < t_end:
                pids = GD.process_tree(root.pid, GD.ppid_map())
                if len(pids) == 2:
                    break
                time.sleep(0.05)
            self.assertEqual(len(pids), 2)
            total, pids2 = GD.tree_rss_kb(root.pid)
            self.assertEqual(sorted(pids2), sorted(pids))
            parts = [GD.rss_kb(p) for p in pids]
            self.assertGreater(min(parts), 0)
            self.assertLessEqual(abs(total - sum(parts)), max(parts) // 10 + 64)       # summed once, not twice
            self.assertNotIn(os.getpid(), pids)
            GD.stop_tree(root.pid, wait_s=5)
            root.wait(timeout=10)
            self.assertFalse(any(GD.alive(p) for p in pids))
        finally:
            if root.poll() is None:
                root.kill()
                root.wait()

    def test_vram_hold_rule(self):
        def fire_time(samples, **kw):
            h = GD.VramHold(100, 5.0, **kw)
            for t, m, *act in samples:
                if h.update(float(t), m, act[0] if act else True):
                    return t
            return None
        self.assertIsNone(fire_time([(t, 101) for t in range(6)]))                     # exactly 5 s: not > 5 s
        self.assertEqual(fire_time([(t, 101) for t in range(8)]), 6)
        self.assertEqual(fire_time([(t, 50 if t == 3 else 101) for t in range(12)]), 10)   # a dip restarts the run
        self.assertEqual(fire_time([(t, None if t == 2 else 101) for t in range(8)]), 6)   # a failed poll does not
        self.assertEqual(fire_time([(t, 200, t >= 10) for t in range(20)]), 16)        # inactive samples ignored
        self.assertIsNone(fire_time([(t, 100) for t in range(20)]))                    # at the limit: fine
        h = GD.VramHold(7444, 5.0, alarm_ref_mib=6672, alarm_margin_mib=400, settle_s=3.0)
        for t in range(5):
            self.assertFalse(h.update(float(t), 7100))
        self.assertEqual(h.alarm, (3.0, 7100))                                          # alarm, no stop
        h = GD.VramHold(7444, 5.0, alarm_ref_mib=6672, alarm_margin_mib=400, settle_s=3.0)
        for t in range(5):
            h.update(float(t), 7000)
        self.assertIsNone(h.alarm)

    def test_log_follower(self):
        with tempfile.TemporaryDirectory() as d:
            log = pathlib.Path(d) / "train.log"
            f = GD.LogFollower(log)
            f.poll()
            self.assertEqual((f.epoch, f.oom), (0, None))
            log.write_text("start\n  epoch          : 1 / 30")
            f.poll()
            self.assertEqual(f.epoch, 0)                                               # incomplete line waits
            with open(log, "a") as fh:
                fh.write("00\n  mean reward : 1.0\nno out-of-memory here\n")
            f.poll()
            self.assertEqual((f.epoch, f.oom), (1, None))
            with open(log, "a") as fh:
                fh.write("  epoch          : 2 / 3000\nWarp CUDA error 2: out of memory (in function x)\n")
            f.poll()
            self.assertEqual(f.epoch, 2)
            self.assertIn("out of memory", f.oom)

    def _run(self, query, log_text=None, **kw):
        d = tempfile.mkdtemp(dir=self.tmp.name)
        log = pathlib.Path(d) / "train.log"
        log.write_text(log_text or "")
        proc = _sleeper(kw.pop("sleep_s", 30))
        try:
            rec = GD.run(proc.pid, d, kw.pop("rss_cap_kb", 64 * 1024 * 1024), vram_limit_mib=kw.pop("limit", 100),
                         vram_hold_s=0.3, vram_every_s=0.05, rss_every_s=0.05, term_wait_s=2.0, train_log=log,
                         settle_s=0.2, query=lambda: query(log), **kw)
            proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        return rec, proc, pathlib.Path(d)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_run_stops_after_epoch_one_only(self):
        calls = {"n": 0}

        def query(log):
            calls["n"] += 1
            if calls["n"] == 12:
                with open(log, "a") as fh:
                    fh.write("  epoch          : 1 / 3000\n")
            return 500
        rec, proc, d = self._run(query)
        self.assertEqual(rec["label"], GD.VRAM_ABORT)
        self.assertIn("after epoch 1", rec["reason"])
        self.assertIsNotNone(proc.returncode)
        self.assertNotEqual(proc.returncode, 0)                                        # stopped by the guard
        self.assertLess(rec["vram_samples_active"], rec["vram_samples"])               # epoch-1 samples exempt
        self.assertGreaterEqual(rec["vram_samples"] - rec["vram_samples_active"], 10)
        self.assertEqual(json.loads((d / "guard.json").read_text())["label"], GD.VRAM_ABORT)
        self.assertIn("stopping", (d / "vram_guard.log").read_text())
        self.assertGreater(len((d / "vram_poll.csv").read_text().splitlines()), 12)

    def test_run_oom_and_negative_controls(self):
        calls = {"n": 0}

        def oom(log):
            calls["n"] += 1
            if calls["n"] == 5:
                with open(log, "a") as fh:
                    fh.write("torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 20.00 MiB\n")
            return 50
        rec, proc, _ = self._run(oom)
        self.assertEqual(rec["label"], GD.VRAM_ABORT)
        self.assertIn("out of memory", rec["reason"])
        # under the limit, process ends by itself: no label, no stop (and an alarm-free settled memory)
        rec, proc, d = self._run(lambda log: 50, log_text="  epoch          : 1 / 3000\n", sleep_s=0.6)
        self.assertIsNone(rec["label"])
        self.assertEqual(proc.returncode, 0)
        self.assertIsNone(rec["alarm"])
        self.assertFalse((d / "vram_guard.log").exists())
        # settled memory above ref + margin: alarm only, the process ends by itself
        rec, proc, d = self._run(lambda log: 90, log_text="  epoch          : 1 / 3000\n", sleep_s=0.8,
                                 alarm_ref_mib=50, alarm_margin_mib=20)
        self.assertIsNone(rec["label"])
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(rec["alarm"]["settled_mib"], 90)
        self.assertIn("ALARM", (d / "vram_guard.log").read_text())
        # RSS above the cap: RSS_CAP and watchdog.log (VRAM guard off)
        rec, proc, d = self._run(lambda log: 50, rss_cap_kb=1, limit=0)
        self.assertEqual(rec["label"], GD.RSS_CAP)
        self.assertTrue((d / "watchdog.log").read_text())

    def test_cli_with_fake_nvidia_smi(self):
        fake = pathlib.Path(self.tmp.name) / "bin"
        fake.mkdir()
        (fake / "nvidia-smi").write_text("#!/usr/bin/env bash\necho ${FAKE_MIB:-500}\n")
        (fake / "nvidia-smi").chmod(0o755)
        for mib, label in (("500", GD.VRAM_ABORT), ("50", None)):
            proc = _sleeper(30 if label else 1)
            out = pathlib.Path(self.tmp.name) / ("cli_" + mib)
            env = dict(os.environ, PATH=str(fake) + os.pathsep + os.environ.get("PATH", ""), FAKE_MIB=mib)
            try:
                r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "tools" / "vnext_run_guard.py"), "--pid",
                                    str(proc.pid), "--out", str(out), "--vram-limit-mib", "100", "--vram-hold-s",
                                    "0.2", "--vram-every-s", "0.05", "--term-wait-s", "2"], env=env,
                                   capture_output=True, text=True, timeout=60)
                proc.wait(timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            self.assertEqual(r.returncode, 0, r.stderr)
            rec = json.loads((out / "guard.json").read_text())
            self.assertEqual(rec["label"], label, mib)
            self.assertEqual(rec["vram_peak_mib"], int(mib))


# ==== 8. T-GT3 over non-scan modes ====================================================================================
class TGT3NoScan(unittest.TestCase):
    N, K = 6, 33
    BARS = [(20.0 + 3 * i, 20.0 + 3 * j, 0.15, 0.15) for i in range(-4, 5) for j in range(-4, 5) if (i, j) != (0, 0)]

    def _digest(self, d, name, **over):
        path = os.path.join(d, name + ".jsonl")
        s = W.settings(VNEXT_START_OBSERVE_FRAC=1.0, VNEXT_OBS_DIGEST=path, **over)
        task = W.make_task(self.N, s=s, bars=self.BARS)
        g = torch.Generator().manual_seed(3)
        for _ in range(self.K):
            W.physics_step(task, (torch.rand(self.N, 4, generator=g) * 2 - 1) * 0.2)
        return C.load(path)

    def test_switch_and_window(self):
        with self.assertRaises(ValueError):
            VN.settings_from_env({"VNEXT_TEST_NOSCAN": "1"})                           # needs VNEXT_TEST=1
        s = VN.settings_from_env({"VNEXT_TEST": "1", "VNEXT_TEST_NOSCAN": "1"})
        self.assertIn("VNEXT_TEST_NOSCAN", VN.test_switches_on(s))
        self.assertTrue(E.kind_problems("c1", s, ["--train"]))                         # refused in training
        self.assertEqual(C.MODE_NAMES, PA.MODE_NAMES)
        need = {"SEARCH": 1, "CONFIRM": 6, "OBSERVE": 60, "FINAL": 1}
        with tempfile.TemporaryDirectory() as d:
            # FINAL coverage in a 3.3 s window needs the hovering target (pre-2026-12-02; test-only switch); the moving
            # target (default) is compared below over SEARCH / CONFIRM / OBSERVE
            noscan = dict(VNEXT_TEST=1, VNEXT_TEST_NOSCAN=1, VNEXT_TEST_STATIC_TARGET=1)
            A = self._digest(d, "A", **noscan)
            Bg = self._digest(d, "gt", VNEXT_TEST_TGT3="gt", **noscan)
            Bd = self._digest(d, "det", VNEXT_TEST_TGT3="det", **noscan)
            S = self._digest(d, "scan", VNEXT_TEST=1)                                  # negative control: scan ON
            mv = dict(VNEXT_TEST=1, VNEXT_TEST_NOSCAN=1)
            Am = self._digest(d, "Am", **mv)
            Bgm = self._digest(d, "gtm", VNEXT_TEST_TGT3="gt", **mv)
            Bdm = self._digest(d, "detm", VNEXT_TEST_TGT3="det", **mv)
        need_mv = {"SEARCH": 1, "CONFIRM": 6, "OBSERVE": 60}
        gtm = C.compare(Am, Bgm, "gt", require_modes=need_mv)                         # moving target: GT isolation
        self.assertEqual(gtm["verdict"], "PASS", gtm)
        self.assertGreater(C.compare(Am, Bdm, "det")["envs_differing"], 0)             # positive control
        gt = C.compare(A, Bg, "gt", require_modes=need)
        self.assertEqual(gt["verdict"], "PASS", gt)
        mc = gt["modes_compared"]
        self.assertEqual(mc["SCAN"], 0)
        for m, n in need.items():
            self.assertGreaterEqual(mc[m], n, mc)
        self.assertEqual(sum(mc.values()), self.N * self.K)
        det = C.compare(A, Bd, "det")
        self.assertGreater(det["envs_differing"], 0)                                   # the hook point is live
        scan = C.compare(S, S, "twin", require_modes=need)
        self.assertEqual(scan["verdict"], "LOW_COVERAGE", scan)
        self.assertGreater(scan["modes_compared"]["SCAN"], 0)
        self.assertEqual(C.compare(S, S, "twin")["verdict"], "PASS")                   # floor off: B0 behaviour
        with self.assertRaises(ValueError):
            C.parse_require("SCANNING:3")
        self.assertEqual(C.parse_require("search:2,FINAL:1"), {"SEARCH": 2, "FINAL": 1})


# ==== 9. ray-aligned track measurement covariance (track_corr_xy) =====================================================
class TrackMeasurementCovariance(unittest.TestCase):
    def _corr(self, track, yaw):
        N = track.N
        z3 = torch.zeros(N, 3)
        vec = OB.actor_vector(t=1.0, p_est=torch.tensor([[0.0, 0.0, 1.5]]).expand(N, 3), q_est=torch.tensor(
            [[0.0, 0.0, 0.0, 1.0]]).expand(N, 4), v_est=z3, yaw_rate_est=torch.zeros(N), yaw=yaw, track_x=track.x,
            track_P=track.P, track_active=track.active, track_confirmed=track.active, r_hat=torch.ones(N),
            t_last_det=torch.zeros(N), clipped=torch.zeros(N, dtype=torch.bool), prev_cmd_H=torch.zeros(N, 4),
            mode=torch.zeros(N, dtype=torch.long), subgoal_xy=torch.zeros(N, 2), subgoal_heading=torch.zeros(N),
            latched=torch.zeros(N, dtype=torch.bool))
        return vec[:, _vec_index("track_corr_xy")]

    def test_isotropic_equivalence(self):
        g = torch.Generator().manual_seed(7)
        a, b = B.CVTrack(5, 0.1), B.CVTrack(5, 0.1)
        for k in range(30):
            z = torch.randn(5, 3, generator=g) * 3
            sig = 0.05 + torch.rand(5, generator=g)
            det = torch.rand(5, generator=g) < 0.7
            ray = torch.randn(5, 3, generator=g)
            for tr in (a, b):
                tr.predict()
            a.correct(0.1 * k, z, sig, det)
            b.correct(0.1 * k, z, sig, det, ray=ray, range_sigma=sig.clone())
            self.assertTrue(torch.equal(a.x, b.x) and torch.equal(a.P, b.P), k)

    def test_ray_elongation_and_corr(self):
        origin = torch.tensor([[0.0, 0.0, 1.5]]).expand(3, 3)
        z = torch.tensor([[3.0, 3.0, 1.5], [4.2426, 0.0, 1.5], [3.0, 3.0, 1.5]])
        sb, sr = torch.full((3,), 0.05), torch.full((3,), 1.0)
        det = torch.ones(3, dtype=torch.bool)
        ray_tr, iso_tr = B.CVTrack(3, 0.1), B.CVTrack(3, 0.1)
        for k in range(4):
            for tr in (ray_tr, iso_tr):
                tr.predict()
            ray_tr.correct(0.1 * k, z, sb, det, ray=z - origin, range_sigma=sr)
            iso_tr.correct(0.1 * k, z, sr, det)
        Pp = ray_tr.P[:, :3, :3]
        w, V = torch.linalg.eigh(Pp[0].double())
        u = torch.tensor([1.0, 1.0, 0.0], dtype=torch.float64) / math.sqrt(2)
        self.assertGreater(float(w[-1] / w[-2]), 50.0)                                 # elongated
        self.assertGreater(abs(float(V[:, -1] @ u)), 0.999)                            # along the ray
        self.assertEqual(float(Pp[1, 0, 1]), 0.0)                                      # axis-aligned ray: no x-y term
        self.assertEqual(float(iso_tr.P[:, 0, 1].abs().max()), 0.0)                    # isotropic: never
        yaw0 = torch.zeros(3)
        c_ray, c_iso = self._corr(ray_tr, yaw0), self._corr(iso_tr, yaw0)
        self.assertGreater(float(c_ray[0]), 0.9)                                       # positive control
        self.assertEqual(float(c_ray[1]), 0.0)
        self.assertEqual(float(c_iso.abs().max()), 0.0)                                # the B0 finding
        self.assertEqual(float(self._corr(iso_tr, torch.tensor([0.3, 1.1, -2.0])).abs().max()), 0.0)  # any yaw

    def test_pipeline_option_and_wrapper_end_to_end(self):
        with self.assertRaises(ValueError):
            PL.VNextPipeline(1, PL.PipelineConfig(track_meas_model="Ray"))
        self.assertEqual(PL.PipelineConfig().track_meas_model, "iso")                  # bench / X2-F unchanged
        self.assertEqual(VN.settings_from_env({})["VNEXT_TRACK_MEAS"], "ray")
        out = {}
        for model in ("iso", "ray"):
            s = W.settings(VNEXT_TRACK_MEAS=model, VNEXT_START_OBSERVE_FRAC=1.0, VNEXT_SCAN=0)
            task = W.make_task(6, s=s, bars=TGT3NoScan.BARS)
            self.assertEqual(task._vnext_rt.pcfg.track_meas_model, model)
            g = torch.Generator().manual_seed(9)
            vals, active = [], 0
            for _ in range(12):
                W.physics_step(task, (torch.rand(6, 4, generator=g) * 2 - 1) * 0.2)
                vals.append(task.task_obs["observations"][:, CORR].clone())
                active += int(task._vnext_rt.pipe.track.active.sum())
            out[model] = (torch.stack(vals), active)
        self.assertGreater(out["iso"][1], 10)
        self.assertEqual(float(out["iso"][0].abs().max()), 0.0)                        # constant 0 (B0)
        self.assertGreater(out["ray"][1], 10)
        self.assertGreater(float(out["ray"][0].abs().max()), 0.05)                     # informative now


# ==== 10. OUT_OF_BOUNDS per bound =====================================================================================
class OutOfBoundsPerBound(unittest.TestCase):
    def _judge(self, dx=0.0, dy=0.0, z=None):
        task = W.make_task(1, s=W.settings(VNEXT_SCAN=0, VNEXT_DELAY_MIN=1, VNEXT_DELAY_MAX=1),
                           bars=[(35.0, 35.0, 0.15, 0.15)])
        p = task.obs_dict["robot_position"].clone()
        p[0, 0] += dx
        p[0, 1] += dy
        if z is not None:
            p[0, 2] = z
        task.obs_dict["robot_position"] = p
        task.target_position[0] = p[0] + torch.tensor([3.0, 3.0, 0.0])
        task.transform_action_to_command(torch.zeros(1, 4))
        task.compute_state_reward_and_terminations()
        rt = task._vnext_rt
        rt.stream = io.StringIO()
        rt.report()
        return int(task._vnext_outcome[0]), int(task._vnext_oob_bound[0]), rt.stream.getvalue()

    def test_bounds(self):
        oc, bound, line = self._judge(dy=-20.5)
        self.assertEqual((oc, bound), (OR.OUT_OF_BOUNDS, 1))
        self.assertIn("oob_bound xy=1 z_low=0 z_high=0", line)
        oc, bound, line = self._judge(z=0.19)                                          # above the crash radius
        self.assertEqual((oc, bound), (OR.OUT_OF_BOUNDS, 2))
        self.assertIn("oob_bound xy=0 z_low=1 z_high=0", line)
        oc, bound, _ = self._judge(z=2.95)
        self.assertEqual((oc, bound), (OR.OUT_OF_BOUNDS, 4))
        oc, bound, _ = self._judge(dx=-20.5, z=2.95)
        self.assertEqual((oc, bound), (OR.OUT_OF_BOUNDS, 5))
        oc, bound, line = self._judge()                                                # negative control
        self.assertEqual((oc, bound), (OR.NONE, 0))
        self.assertIn("oob_bound xy=0 z_low=0 z_high=0", line)
        self.assertIn("contact_flag episodes=0 first_own=0 first_target=0", line)      # D-2026-12-04-2 report field
        oc, bound, _ = self._judge(z=0.1)                                              # floor: CRASH, not OOB
        self.assertEqual((oc, bound), (OR.CRASH, 0))


if __name__ == "__main__":
    unittest.main()
