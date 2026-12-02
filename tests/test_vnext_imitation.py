"""CPU tests of the C1' imitation pipeline (motar_vnext/imitation; D-2026-12-02-2, -4).

Every negative check has a positive control (AGENTS.md "Checks must be non-vacuous"). Needs bench.py's requester_hook
(patch 0001). No CUDA, no Isaac Gym (rl_games network/model files are loaded privately, as in
tests/test_vnext_isaac_wrapper.py). Bench tests use small batches (<= 8 envs, <= 120 steps).
"""
import importlib.util
import math
import os
import pathlib
import sys
import tempfile
import unittest
from dataclasses import replace

import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motar_vnext import bench as BB                    # noqa: E402
from motar_vnext import local_map as LM               # noqa: E402
from motar_vnext import obs_builder as OB             # noqa: E402
from motar_vnext import planner_a as PA               # noqa: E402
from motar_vnext.imitation import actions as AC       # noqa: E402
from motar_vnext.imitation import bc as BC            # noqa: E402
from motar_vnext.imitation import dagger as DG        # noqa: E402
from motar_vnext.imitation import dataset as DS       # noqa: E402
from motar_vnext.imitation import privilege as PV     # noqa: E402
from motar_vnext.imitation import student as ST       # noqa: E402
from motar_vnext.imitation import teacher as TE       # noqa: E402

_BENCH = {}


def setUpModule():
    global _OLD_THREADS
    _OLD_THREADS = torch.get_num_threads()
    torch.set_num_threads(2)


def tearDownModule():
    torch.set_num_threads(_OLD_THREADS)


def bench_cfg(**kw):
    # Small DEV fixture: dense-route correctness is owned by the separate motion unit.
    base = dict(num_envs=8, num_bars=20, seed=11, episode_s=30.0)
    base.update(kw)
    return BB.BenchConfig(**base)


def teacher_run(key, max_steps=120, **kw):
    """Cached teacher-only collection with a bench trace (shared by several tests)."""
    if key not in _BENCH:
        buf = DS.RingBuffer(4000)
        trace = {}
        s, req, res = DG.collect(bench_cfg(**kw), buf, max_steps=max_steps, keep_trace=True, trace=trace)
        _BENCH[key] = (buf, s, req, res, trace)
    return _BENCH[key]


class TestActions(unittest.TestCase):
    def test_round_trip_inside_cap(self):
        g = torch.Generator().manual_seed(0)
        yaw = (torch.rand(200, generator=g) * 2 - 1) * math.pi
        ang = torch.rand(200, generator=g) * 2 * math.pi
        sp = torch.rand(200, generator=g) * 1.99
        v = torch.stack([sp * torch.cos(ang), sp * torch.sin(ang), torch.zeros(200)], -1)
        yr = (torch.rand(200, generator=g) * 2 - 1) * 1.5
        a = AC.request_to_actions(v, yr, yaw)
        v2, yr2 = AC.actions_to_request(a, yaw)
        self.assertLess(float((v2 - v).abs().max()), 1e-5)
        self.assertLess(float((yr2 - yr).abs().max()), 1e-5)
        self.assertTrue(bool((a[:, 2] == 0).all()))

    def test_over_cap_keeps_direction_and_clip(self):
        yaw = torch.zeros(1)
        v = torch.tensor([[3.0, 3.0, 0.0]])                  # 4.24 m/s at 45 deg
        a = AC.request_to_actions(v, torch.tensor([9.0]), yaw)
        self.assertAlmostEqual(float(a[0, 0]), float(a[0, 1]), places=6)     # direction kept
        self.assertAlmostEqual(float(a[0, :2].norm()), 1.0, places=5)
        self.assertEqual(float(a[0, 3]), 1.0)
        ac = AC.request_to_actions(v, torch.tensor([9.0]), yaw, label_clip=0.95)
        self.assertLessEqual(float(ac.abs().max()), 0.95 + 1e-7)
        with self.assertRaises(ValueError):
            AC.request_to_actions(v, torch.tensor([0.0]), yaw, label_clip=1.5)

    def test_matches_navrl_vnext_inside_cap(self):
        path = ROOT / "aerial_gym/task/navrl_task/navrl_vnext.py"
        if not path.is_file():
            for p in sys.path:                     # development layout: the snapshot on PYTHONPATH
                if (pathlib.Path(p) / "aerial_gym/task/navrl_task/navrl_vnext.py").is_file():
                    path = pathlib.Path(p) / "aerial_gym/task/navrl_task/navrl_vnext.py"
                    break
        spec = importlib.util.spec_from_file_location("_imit_test_navrl_vnext", str(path))
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
            ref_a2r = mod.actions_to_request
            g = torch.Generator().manual_seed(1)
            a = (torch.rand(50, 4, generator=g) * 2 - 1) * 0.7
            yaw = (torch.rand(50, generator=g) * 2 - 1) * math.pi
            r1 = ref_a2r(a, yaw, 2.0, 1.5708)
        except Exception as e:                     # its lazy imports need the render module (warp may be absent)
            self.skipTest("navrl_vnext not importable here: %r" % (e,))
        v, yr = AC.actions_to_request(a, yaw)
        self.assertTrue(torch.equal(v, r1[0]) and torch.equal(yr, r1[1]))
        sp = torch.full((50,), 1.2)                # inside the cap: same action as navrl_vnext.request_to_actions
        v = torch.stack([sp * torch.cos(yaw), sp * torch.sin(-yaw), torch.zeros(50)], -1)
        self.assertLess(float((mod.request_to_actions(v, yr, yaw, 2.0, 1.5708) - AC.request_to_actions(v, yr, yaw))
                              .abs().max()), 1e-6)


class TestPrivilege(unittest.TestCase):
    def sim(self, N=4):
        return {"p_est": torch.zeros(N, 3) + torch.tensor([0.5, -0.25, 0.0]), "p_true": torch.zeros(N, 3),
                "target_p": torch.full((N, 3), 3.0), "target_v": torch.full((N, 3), 1.0), "scene": None,
                "boxes": (torch.zeros(N, 1, 3), torch.ones(N, 1, 3))}

    def test_search_modes_are_forbidden(self):
        for m in (PA.SEARCH, PA.RE_SEARCH, PA.SCAN):
            with self.assertRaises(ValueError):
                PV.GTView(self.sim(), 4, gt_target_modes=(PA.OBSERVE, m))
        PV.GTView(self.sim(), 4)                   # positive control: the default constructs

    def test_target_state_only_in_allowed_modes(self):
        gt = PV.GTView(self.sim(), 4)
        mode = torch.tensor([PA.SEARCH, PA.CONFIRM, PA.OBSERVE, PA.FINAL])
        fp, fv = torch.randn(4, 3), torch.randn(4, 3)
        p, v, used = gt.target_state_est(mode, fp, fv)
        self.assertEqual(used.tolist(), [False, False, True, True])
        self.assertTrue(torch.equal(p[:2], fp[:2]) and torch.equal(v[:2], fv[:2]))        # bit-exact fallback
        self.assertTrue(torch.allclose(p[2], torch.tensor([3.5, 2.75, 3.0])))              # GT in the estimated frame
        self.assertEqual((gt.flags & PV.PRIV_GT_TARGET).tolist(), [0, 0, 4, 4])
        with self.assertRaises(ValueError):
            gt.mark(torch.ones(4, dtype=torch.bool), PV.PRIV_GT_TARGET)


class TestGTWindow(unittest.TestCase):
    def lmap(self, centre=(0.0, 0.0, 1.5)):
        m = LM.LocalMap(1, LM.MapConfig())
        m.reset(torch.tensor([0]), torch.tensor([centre]))
        return m

    def test_cylinder_marks_cells_it_overlaps(self):
        m = self.lmap()
        prims = {"kind": "cylinder", "xy": torch.tensor([[[1.0, 0.5], [50.0, 50.0]]]), "r": torch.tensor([[0.1, 0.1]]),
                 "z_lo": torch.zeros(1, 2), "z_hi": torch.tensor([[2.0, 2.0]])}
        occ, short = TE.gt_window_occupancy(m, prims, k_near=1)
        pts = torch.tensor([[[1.0, 0.5, 1.5], [1.08, 0.5, 1.5], [1.0, 0.5, 2.3], [-1.0, -1.0, 1.5]]])
        val = m.window_lookup(occ, pts)[0].tolist()
        self.assertEqual(val, [True, True, False, False])          # inside, edge cell, above the bar, free
        self.assertFalse(bool(short[0]))
        empty = dict(prims, r=torch.zeros(1, 2))
        self.assertFalse(bool(TE.gt_window_occupancy(m, empty)[0].any()))     # negative: no bars, nothing occupied

    def test_box_and_k_short(self):
        m = self.lmap()
        lo = torch.tensor([[[0.5, 0.5, 0.0], [-1.0, -1.0, 0.0]]])
        hi = torch.tensor([[[0.7, 0.9, 3.0], [-0.8, -0.8, 3.0]]])
        occ, short = TE.gt_window_occupancy(m, {"kind": "box", "lo": lo, "hi": hi}, k_near=1)
        self.assertFalse(bool(short[0]))                           # chunk size never omits the second box
        occ2, short2 = TE.gt_window_occupancy(m, {"kind": "box", "lo": lo, "hi": hi}, k_near=2)
        self.assertFalse(bool(short2[0]))
        self.assertTrue(torch.equal(occ, occ2))
        pts = torch.tensor([[[0.6, 0.7, 1.0], [-0.9, -0.9, 1.0]]])
        self.assertEqual(m.window_lookup(occ2, pts)[0].tolist(), [True, True])


class TestDataset(unittest.TestCase):
    def fake(self, B, seed=0):
        g = torch.Generator().manual_seed(seed)
        m = (torch.rand(B, DS.MAP_N, generator=g) < 0.3).float()
        b = torch.rand(B, DS.BEL_N, generator=g)
        v = torch.randn(B, DS.VEC_N, generator=g)
        return torch.cat([m, b, v], -1), torch.rand(B, 4, generator=g) * 2 - 1

    def test_exact_round_trip_and_ring(self):
        buf = DS.RingBuffer(10)
        o, a = self.fake(7)
        buf.add(o, a, mode=0, episode=torch.arange(7), step=0, env=torch.arange(7))
        self.assertTrue(torch.equal(buf.obs(buf.indices()), o))
        o2, a2 = self.fake(6, 1)
        buf.add(o2, a2, mode=1, episode=torch.arange(6) + 100, step=1, env=torch.arange(6))
        self.assertEqual(len(buf), 10)
        idx = buf.indices()
        want = torch.cat([o[3:], o2])                               # FIFO: the 3 oldest evicted
        self.assertTrue(torch.equal(buf.obs(idx), want))
        self.assertTrue(torch.equal(buf.get(idx)["action"], torch.cat([a[3:], a2])))

    def test_non_binary_map_refused(self):
        o, a = self.fake(2)
        o[0, 5] = 0.5
        with self.assertRaises(ValueError):
            DS.RingBuffer(4).add(o, a, mode=0, episode=0, step=0, env=0)
        with self.assertRaises(ValueError):                          # wrong width (e.g. an appended GT field)
            DS.RingBuffer(4).add(torch.cat([self.fake(2)[0], torch.zeros(2, 3)], -1), a, mode=0, episode=0,
                                 step=0, env=0)

    def test_split_by_episode_is_disjoint(self):
        buf = DS.RingBuffer(400)
        o, a = self.fake(400)
        buf.add(o, a, mode=0, episode=torch.arange(400) // 10, step=0, env=0)
        tr, va = buf.split_by_episode(0.25)
        ep_tr = set(buf.data["episode"][tr].tolist())
        ep_va = set(buf.data["episode"][va].tolist())
        self.assertFalse(ep_tr & ep_va)
        self.assertTrue(ep_va and ep_tr)

    def test_shard_round_trip_budget_and_schema(self):
        buf = DS.RingBuffer(50)
        o, a = self.fake(50)
        buf.add(o, a, mode=3, episode=torch.arange(50), step=2, env=1, priv=PV.PRIV_GT_TARGET)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.npz")
            hdr = buf.save_shard(p, min_free_bytes=0)
            self.assertTrue(hdr["obs_exact"])
            original = pathlib.Path(p).read_bytes()
            with self.assertRaises(FileExistsError):
                buf.save_shard(p, min_free_bytes=0)
            self.assertEqual(pathlib.Path(p).read_bytes(), original)
            b2 = DS.load_shard(p)
            self.assertTrue(torch.equal(b2.obs(b2.indices()), o))
            self.assertTrue(torch.equal(b2.data["priv"], buf.data["priv"]))
            with self.assertRaises(RuntimeError):
                buf.save_shard(os.path.join(d, "big.npz"), max_bytes=1000, min_free_bytes=0)
            with self.assertRaises(RuntimeError):
                buf.save_shard(os.path.join(d, "full.npz"), min_free_bytes=10 ** 15)
            orig = OB.SCHEMA_VERSION
            try:
                DS.OB.SCHEMA_VERSION = "vnext-obs-v1"
                with self.assertRaises(ValueError):
                    DS.load_shard(p)
            finally:
                DS.OB.SCHEMA_VERSION = orig

    def test_no_gt_or_density_field(self):
        """D-2026-12-02-4: no density / uniformity information, and no GT field, is stored with a sample."""
        for name in DS.FIELDS:
            for w in DS.FORBIDDEN_FIELD_WORDS + ("density", "uniform", "num_bars", "hetero"):
                self.assertNotIn(w, name)
        for name in TE.TeacherConfig.__dataclass_fields__:
            self.assertNotIn("density", name)


class TestStudent(unittest.TestCase):
    def test_keys_match_rl_games_build_and_negative(self):
        m = ST.build_actor_model(seed=0)
        sd = m.state_dict()
        self.assertTrue(any(k.startswith("a2c_network.map_cnn") for k in sd))
        self.assertIn("running_mean_std.running_mean", sd)
        self.assertTrue(ST.check_state_dict_compat(sd)["ok"])
        bad = dict(sd)
        bad["a2c_network.extra"] = torch.zeros(1)
        bad.pop("a2c_network.mu.bias")
        r = ST.check_state_dict_compat(bad)
        self.assertFalse(r["ok"])
        self.assertEqual(r["unexpected"], ["a2c_network.extra"])
        self.assertEqual(r["missing"], ["a2c_network.mu.bias"])

    def test_env_restored_and_std(self):
        from unittest.mock import patch
        with patch.dict(os.environ):
            os.environ.pop("NAVRL_ACTION_STD", None)
            m = ST.build_actor_model()
            self.assertNotIn("NAVRL_ACTION_STD", os.environ)
            self.assertEqual(tuple(m.action_std_values), (0.225, 0.225, 0.05, 0.15))

    def test_full_checkpoint_restores_strictly(self):
        m = ST.build_actor_model(seed=1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bc.pth")
            ST.save_checkpoint(m, p, {"test": True}, kind="full")
            ck = torch.load(p, map_location="cpu", weights_only=False)
            m2 = ST.build_actor_model(seed=2)
            m2.load_state_dict(ck["model"], strict=True)                  # rl_games set_weights
            cv = ST.build_central_value()
            cv.load_state_dict(ck["assymetric_vf_nets"], strict=True)    # set_full_state_weights
            cv.optimizer.load_state_dict(ck["assymetric_vf_optimizer"])
            opt = torch.optim.Adam(m2.parameters(), 3e-5, eps=1e-8)
            opt.load_state_dict(ck["optimizer"])
            x = torch.rand(3, OB.ACTOR_FLAT_DIM)
            self.assertTrue(torch.equal(ST.deterministic_action(m.eval(), x), ST.deterministic_action(m2.eval(), x)))
            self.assertEqual(ck["env_state"]["cfg_action_policy"], "squashed_gaussian")
            self.assertEqual(ck["vnext_imitation"]["obs_schema"], OB.SCHEMA_VERSION)

    def test_student_rejects_wider_input(self):
        pol = ST.StudentPolicy(ST.build_actor_model())
        with self.assertRaises(ValueError):
            pol(torch.zeros(2, OB.ACTOR_FLAT_DIM + 3))
        self.assertEqual(tuple(pol(torch.zeros(2, OB.ACTOR_FLAT_DIM)).shape), (2, 4))


class TestBC(unittest.TestCase):
    def synth(self, n=3000, shuffle=False):
        g = torch.Generator().manual_seed(5)
        buf = DS.RingBuffer(n)
        m = (torch.rand(n, DS.MAP_N, generator=g) < 0.2).float()
        b = torch.rand(n, DS.BEL_N, generator=g)
        v = torch.randn(n, DS.VEC_N, generator=g)
        a = torch.tanh(torch.stack([v[:, 0] - 0.5 * v[:, 1], v[:, 2], torch.zeros(n), 0.7 * v[:, 3]], -1)) * 0.9
        if shuffle:
            a = a[torch.randperm(n, generator=g)]
        buf.add(torch.cat([m, b, v], -1), a, mode=0, episode=torch.arange(n) // 20, step=0, env=0)
        return buf

    def test_loss_decreases_and_beats_baselines(self):
        buf = self.synth()
        tr, va = buf.split_by_episode(0.2)
        m = ST.build_actor_model(seed=0)
        const = BC.label_mean(buf, tr)
        before = BC.evaluate(m, buf, va, const_action=const)
        t = BC.BCTrainer(m, buf, BC.BCConfig(steps=300, eval_every=100))
        h = t.train(tr, va)
        after = BC.evaluate(m, buf, va, const_action=const)
        first = sum(r["loss"] for r in h[:20]) / 20
        last = sum(r["loss"] for r in h[-20:]) / 20
        self.assertLess(last, 0.5 * first)
        self.assertLess(after["mse"], 0.5 * after["mse_const_baseline"])
        self.assertLess(after["mse"], 0.5 * before["mse"])

    def test_shuffled_labels_do_not_generalise(self):
        """Negative control: labels unrelated to the observation give no held-out gain over the constant predictor."""
        buf = self.synth(shuffle=True)
        tr, va = buf.split_by_episode(0.2)
        m = ST.build_actor_model(seed=0)
        BC.BCTrainer(m, buf, BC.BCConfig(steps=300, eval_every=1000)).train(tr, va)
        ev = BC.evaluate(m, buf, va, const_action=BC.label_mean(buf, tr))
        self.assertGreater(ev["mse"], 0.9 * ev["mse_const_baseline"])

    def test_zero_weight_samples_excluded(self):
        buf = self.synth(200)
        buf.data["weight"][:] = 0.0
        with self.assertRaises(ValueError):
            BC.BCTrainer(ST.build_actor_model(), buf, BC.BCConfig(steps=1)).train(buf.indices())


class TestSchedules(unittest.TestCase):
    def test_beta(self):
        b = DG.BetaSchedule(1.0, 0.5, 0.1)
        self.assertEqual([b(i) for i in range(5)], [1.0, 0.5, 0.25, 0.125, 0.0])

    def test_stop_rule(self):
        r = DG.StopRule(max_iters=10, rel_tol=0.05, patience=2)
        seq = [(1.0, 0.5), (0.0, 0.2), (0.0, 0.1), (0.0, 0.099), (0.0, 0.098)]
        out = [r.update(b, m) for b, m in seq]
        self.assertEqual(out[-1], (True, "plateau"))
        self.assertFalse(any(s for s, _ in out[:-1]))
        r2 = DG.StopRule(max_iters=10, target_mse=0.05)
        self.assertEqual(r2.update(0.5, 0.01), (True, "target_mse"))
        r3 = DG.StopRule(max_iters=2)
        r3.update(1.0, 1.0)
        self.assertEqual(r3.update(0.5, 0.9), (True, "max_iters"))


class TestBenchIsolation(unittest.TestCase):
    """T-GT style checks of the student's inputs on the bench (patch 0001 requester_hook)."""

    def test_hook_reproduces_planner_and_needs_planner_behaviour(self):
        cfg = bench_cfg(num_envs=4, seed=21)
        tr0, tr1 = {}, {}
        r0 = BB.run_batch(cfg, max_steps=25, trace=tr0)
        r1 = BB.run_batch(cfg, max_steps=25, trace=tr1, requester_hook=lambda s, o, pipe, sim: pipe.motion_a(o))
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(tr0["actor"], tr1["actor"])))
        self.assertTrue(torch.equal(r0["outcome"], r1["outcome"]))
        tr2 = {}
        BB.run_batch(cfg, max_steps=25, trace=tr2,
                     requester_hook=lambda s, o, pipe, sim: (torch.zeros(4, 3), torch.full((4,), 0.5)))
        self.assertFalse(all(torch.equal(a, b) for a, b in zip(tr0["actor"], tr2["actor"])))   # positive control
        with self.assertRaises(ValueError):
            BB.run_batch(replace(cfg, behaviour="hover"), max_steps=2, requester_hook=lambda *a: None)

    def test_recorded_obs_is_the_actor_obs(self):
        buf, s, req, res, trace = teacher_run("t11")
        self.assertGreater(len(buf), 500)
        idx = buf.indices()
        steps = buf.data["step"][idx]
        envs = buf.data["env"][idx]
        obs = buf.obs(idx)
        for k in range(0, idx.numel(), 37):
            ref = trace["actor"][int(steps[k])][int(envs[k])]
            self.assertTrue(torch.equal(obs[k], ref), "sample %d differs from the bench actor obs" % k)

    def test_flags_follow_the_stage_rule(self):
        buf, s, req, res, trace = teacher_run("t11")
        idx = buf.indices()
        mode = buf.data["mode"][idx].long()
        priv = buf.data["priv"][idx].int()
        gt_t = (priv & PV.PRIV_GT_TARGET) != 0
        forbidden = PA.mode_in(mode, (PA.SEARCH, PA.RE_SEARCH, PA.SCAN, PA.CONFIRM))
        self.assertFalse(bool((gt_t & forbidden).any()))
        self.assertTrue(bool(gt_t.any()), "positive control: some OBSERVE / FINAL sample used the GT target")
        srch = PA.mode_in(mode, PA.SEARCHING_MODES)
        self.assertTrue(bool(((priv[srch] & PV.PRIV_GT_MAP) != 0).all()))
        self.assertTrue(bool(((priv[srch] & PV.PRIV_STUDENT_BELIEF) != 0).all()))

    def test_teacher_gt_target_never_reaches_student_or_search_labels(self):
        """Twin runs (beta = 1, teacher executes): the teacher's view of the GT target is shifted by +1.5 m in run B.
        Until the first step on which any env is in OBSERVE / FINAL (where the shift is allowed to act), the student
        observations are byte-identical and so are all labels; on that step the labels of the OBSERVE / FINAL envs
        differ (positive control), the observations of that step still do not (they precede the command)."""
        buf_a, s_a, req_a, res_a, tr_a = teacher_run("t11")
        shift = lambda sim: dict(sim, target_p=sim["target_p"] + torch.tensor([1.5, 0.0, 0.0]))   # noqa: E731
        buf_b = DS.RingBuffer(4000)
        s_b, req_b, res_b = DG.collect(bench_cfg(), buf_b, max_steps=120, teacher_view_hook=shift, keep_trace=True)
        ta, tb = req_a.trace, req_b.trace
        first = next(i for i, r in enumerate(ta) if bool((PA.mode_in(r["mode"], PV.GT_TARGET_MODES_DEFAULT)
                                                          & r["alive"]).any()))
        for i in range(first + 1):
            self.assertTrue(torch.equal(ta[i]["obs"], tb[i]["obs"]), "obs differ at step %d" % i)
        for i in range(first):
            self.assertTrue(torch.equal(ta[i]["label"], tb[i]["label"]), "label differs at step %d" % i)
        gm = PA.mode_in(ta[first]["mode"], PV.GT_TARGET_MODES_DEFAULT) & ta[first]["alive"]
        self.assertFalse(torch.equal(ta[first]["label"][gm], tb[first]["label"][gm]))
        self.assertTrue(torch.equal(ta[first]["label"][~gm], tb[first]["label"][~gm]))

    def test_student_rollout_digest_independent_of_teacher_view(self):
        """beta = 0 (student executes): a shifted teacher view changes labels but not one observation byte over the
        whole rollout. Positive control: bars placed about the start (simulation side) change the observations."""
        pol = ST.StudentPolicy(ST.build_actor_model(seed=3))
        cfg = bench_cfg(num_envs=4, seed=13)
        shift = lambda sim: dict(sim, target_p=sim["target_p"] + torch.tensor([0.0, 2.0, 0.0]))   # noqa: E731
        runs = []
        for hook in (None, shift):
            s, req, res = DG.collect(cfg, None, student=pol, beta=0.0, max_steps=40, teacher_view_hook=hook,
                                     keep_trace=True)
            runs.append(req.trace)
        dig = [[DS.obs_digest(r["obs"]) for r in tr] for tr in runs]
        self.assertEqual(dig[0], dig[1])

        def ring_hook(scene):          # 8 bars on a 1.6 m ring about the start: one is always in the camera view
            ang = torch.arange(8).float() * (math.pi / 4)
            scene.bar_xy[:, :8] = torch.stack([1.6 * torch.cos(ang), 1.6 * torch.sin(ang)], -1)
            scene.bar_r[:, :8] = 0.15
            scene.bar_h[:, :8] = 3.0
        req_c = DG.ImitationRequester(None, student=pol, beta=0.0, seed=cfg.seed)
        req_c.keep_trace = True
        BB.run_batch(replace(cfg, behaviour="planner"), max_steps=40, requester_hook=req_c, scene_hook=ring_hook)
        dig_c = [DS.obs_digest(r["obs"]) for r in req_c.trace]
        self.assertNotEqual(dig[0][:len(dig_c)], dig_c[:len(dig[0])])


if __name__ == "__main__":
    unittest.main()
