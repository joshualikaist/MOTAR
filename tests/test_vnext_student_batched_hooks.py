"""BatchedImitationRequester options added for the student run plan (2026-12-05): record_stride and teacher_view_hook.

CPU only (the counter-RNG batched bench on the CPU, N = 4, 20 bars, 40 steps).
- record_stride = 3 records exactly the stride-1 samples with step % 3 == 0, byte for byte, while the statistics
  (labelled alive steps, on-policy MSE, mode counts) are those of every step; non-vacuous (0 < stride-3 count <
  stride-1 count). record_stride = 0 is refused.
- teacher_view_hook: called once per step with the simulation-side dict, and only the teacher sees its result: with
  beta = 0 (student executes) a shifted teacher-side target leaves every recorded observation byte unchanged.
  Positive control: an identity hook reproduces the run without a hook byte for byte (labels included).
"""
import unittest

import torch

from motar_vnext import bench as BB
from motar_vnext.imitation import dagger_batched as DB
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import student as ST


def cfg():
    return BB.BenchConfig(num_envs=4, num_bars=20, seed=4242)


def run(buf, **kw):
    return DB.collect_batched(cfg(), buf, device="cpu", max_steps=40, **kw)


def rows(buf):
    i = buf.indices()
    keys = list(zip(buf.data["env"][i].tolist(), buf.data["step"][i].tolist()))
    return keys, buf.obs(i), buf.data["action"][i], buf.data["mode"][i]


class RecordStrideTest(unittest.TestCase):
    def test_stride_subsamples_exactly(self):
        b1, b3 = DS.RingBuffer(400), DS.RingBuffer(400)
        s1, _, _ = run(b1)
        s3, _, _ = run(b3, record_stride=3)
        k1, o1, a1, _ = rows(b1)
        k3, o3, a3, _ = rows(b3)
        self.assertGreater(len(k3), 0)
        self.assertLess(len(k3), len(k1))
        want = [j for j, (e, s) in enumerate(k1) if s % 3 == 0]
        self.assertEqual([k1[j] for j in want], k3)
        self.assertTrue(torch.equal(o1[want], o3))
        self.assertTrue(torch.equal(a1[want], a3))
        for key in ("samples", "mode_counts", "teacher_exec_share"):
            self.assertEqual(s1[key], s3[key], key)

    def test_stride_zero_refused(self):
        with self.assertRaises(ValueError):
            DB.BatchedImitationRequester(None, device="cpu", env_gids=torch.arange(2), record_stride=0)


class TeacherViewHookTest(unittest.TestCase):
    def test_hook_reaches_teacher_only(self):
        pol = ST.StudentPolicy(ST.build_actor_model(seed=3))
        calls = []

        def shift(sim):
            calls.append(sim["t"])
            return dict(sim, target_p=sim["target_p"] + torch.tensor([0.0, 2.0, 0.0]))

        seen = []
        real = DB.PV.GTView

        def spy(sim, *a, **k):
            seen.append(sim["target_p"].clone())
            return real(sim, *a, **k)
        ba, bb = DS.RingBuffer(400), DS.RingBuffer(400)
        DB.PV.GTView = spy
        try:
            run(ba, student=pol, beta=0.0)
            run(bb, student=pol, beta=0.0, teacher_view_hook=shift)
        finally:
            DB.PV.GTView = real
        self.assertEqual(len(calls), 40)
        self.assertEqual(len(seen), 80)                     # GTView of both runs
        # the hooked run's GTView received the shifted target, the other run's the unshifted one
        self.assertTrue(all(abs(float((b - a)[..., 1].max()) - 2.0) < 1e-5 for a, b in zip(seen[:40], seen[40:])))
        ka, oa, _, _ = rows(ba)
        kb, ob, _, _ = rows(bb)
        self.assertGreater(len(ka), 0)
        self.assertEqual(ka, kb)
        self.assertEqual(DS.obs_digest(oa), DS.obs_digest(ob))

    def test_identity_hook_is_a_no_op(self):
        ba, bb = DS.RingBuffer(400), DS.RingBuffer(400)
        run(ba)
        run(bb, teacher_view_hook=lambda sim: sim)
        ka, oa, aa, _ = rows(ba)
        kb, ob, ab, _ = rows(bb)
        self.assertGreater(len(ka), 0)
        self.assertEqual(ka, kb)
        self.assertTrue(torch.equal(oa, ob))
        self.assertTrue(torch.equal(aa, ab))



class DriverWatchdogTest(unittest.TestCase):
    """The driver's watchdog thread really runs: an impossible limit writes ABORT_*.json and calls os._exit (patched);
    normal limits give no abort and a non-zero peak."""

    def test_watchdog(self):
        import importlib.util
        import tempfile
        import time
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("_vnext_student_driver_wd", root / "tools" / "vnext_student_imitation.py")
        D = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(D)
        exits = []
        orig = D.os._exit
        D.os._exit = lambda code: exits.append(code)
        try:
            with tempfile.TemporaryDirectory() as d:
                tb = D.TB(Path(d) / "tb", "t")
                ok = D.Watchdog(Path(d), tb, "ok", period=0.05, gpu_max_mb=float("inf"), min_avail_gib=0.0,
                                max_rss_gib=float("inf"), min_disk_gb=0.0)
                ok.start()
                bad = D.Watchdog(Path(d), tb, "bad", period=0.05, min_avail_gib=1e9)
                bad.start()
                t0 = time.time()
                while not exits and time.time() - t0 < 20:
                    time.sleep(0.05)
                ok.stop(); bad.stop()
                ok.join(5); bad.join(5)
                tb.close()
                self.assertEqual(exits[:1], [86])
                self.assertTrue(list(Path(d).glob("ABORT_bad_*.json")))
                self.assertFalse(list(Path(d).glob("ABORT_ok_*.json")))
                self.assertGreater(ok.peak["rss_gib"], 0.0)
        finally:
            D.os._exit = orig



class SuccessReplayTransitionHookTests(unittest.TestCase):
    """Real bench positive recording and mutation-isolation controls for optional PPO transition recorder."""

    def test_native_off_on_and_poisoned_transition_hook(self):
        import dataclasses
        from motar_vnext import bench_batched as BBB
        from motar_vnext import obs_builder as OB
        from motar_vnext.imitation import actions as AC
        from tools.vnext_hold_diagnosis import result_digest
        from tools import vnext_student_imitation as SI
        c = dataclasses.replace(SI.bench_cfg(99001, 20, 2), compute_critic=True)
        prep = BBB.prepare_counter_scene(c, 0, 20)
        actor = ST.build_actor_model(seed=73).eval()
        class Requester:
            def __init__(self):
                self.observations = []
            @torch.no_grad()
            def __call__(self, step, out, pipe, sim):
                obs = OB.pack_actor(out.actor)
                self.observations.append(obs.detach().clone())
                return AC.actions_to_request(ST.deterministic_action(actor, obs), out.yaw)
        r0 = Requester()
        native = BBB.run_batch_batched(c, device="cpu", max_steps=20, prepared=prep,
                                       route_fail="exclude", requester_hook=r0, record=True)
        events = []
        def poison(step, event):
            events.append({k: v.clone() if isinstance(v, torch.Tensor) else v for k, v in event.items()})
            for value in event.values():
                if isinstance(value, torch.Tensor):
                    value.zero_()
        r1 = Requester()
        recorded = BBB.run_batch_batched(c, device="cpu", max_steps=20, prepared=prep,
                                         route_fail="exclude", requester_hook=r1, record=True,
                                         transition_hook=poison)
        self.assertEqual(len(events), 20)
        self.assertEqual(result_digest(native), result_digest(recorded))
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(r0.observations, r1.observations)))
        self.assertGreater(sum(int(e["alive_pre"].sum()) for e in events), 0)
        self.assertTrue(all(e["critic"].shape == (2, OB.CRITIC_DIM) for e in events))
        self.assertTrue(all(torch.isfinite(e["critic"]).all() for e in events))
        returned = torch.zeros(2)
        for e in events:
            returned += e["reward"] * e["alive_pre"]
        self.assertTrue(torch.equal(returned, native["return"]))
        for name, expected in native['terms'].items():
            actual = sum(e['reward_term_' + name] * e['alive_pre'] for e in events)
            self.assertTrue(torch.equal(actual, expected), name)
        for e in events:
            self.assertTrue(torch.allclose(sum(v for k, v in e.items() if k.startswith('reward_term_')),
                                           e['reward'], rtol=1e-5, atol=2e-6))
            for name in ('judge_distance', 'judge_relative_speed', 'judge_visible',
                         'judge_clipped', 'judge_final', 'judge_safe'):
                self.assertEqual(tuple(e[name].shape), (2,))
        self.assertTrue(bool(torch.stack([e["outcome"].ne(-1) for e in events]).any(0).all()))
        self.assertTrue(torch.equal(events[0]["alive_pre"], torch.ones(2, dtype=torch.bool)))
        for e in events:
            self.assertEqual(tuple(e["command_requested"].shape), (2, 4))
            self.assertEqual(tuple(e["command_filtered"].shape), (2, 4))
            self.assertEqual(tuple(e["command_applied"].shape), (2, 4))


import copy
import unittest

import numpy as np
import torch

from motar_vnext.imitation import success_replay as C
from motar_vnext.imitation import student as ST


class CoreControls(unittest.TestCase):
    def test_gae_terminal_and_padding(self):
        rewards = torch.tensor([[1., 2.], [3., 0.], [4., 0.]])
        values = torch.zeros_like(rewards)
        alive = torch.tensor([[1, 1], [1, 0], [1, 0]], dtype=torch.bool)
        done = torch.tensor([[0, 1], [0, 0], [1, 0]], dtype=torch.bool)
        adv, ret = C.finite_horizon_gae(rewards, values, done, alive, gamma=1., lam=1.)
        self.assertTrue(torch.equal(adv, torch.tensor([[8., 2.], [7., 0.], [4., 0.]])))
        self.assertTrue(torch.equal(adv, ret))
        # Negative and positive control: actually accept complete episodes.
        with self.assertRaises(ValueError):
            C.finite_horizon_gae(rewards, values, torch.zeros_like(done), alive)
        with self.assertRaises(ValueError):
            C.finite_horizon_gae(rewards, values, done, ~alive)
        normalized = C.normalized_live_advantages(adv, alive)
        self.assertLess(abs(float(normalized[alive].mean())), 1e-6)
        self.assertTrue(torch.equal(normalized[~alive], torch.zeros_like(normalized[~alive])))

    def test_success_bank_admission_and_exact_observation(self):
        bank = C.SuccessReplay(seed=13)
        rng = np.random.RandomState(41)
        obs = rng.normal(size=(12, 3112)).astype(np.float32)
        obs[:, :2048] = rng.randint(0, 2, (12, 2048))
        actions = np.tanh(rng.normal(size=(12, 4))).astype(np.float32)
        mode = np.asarray([0, 1, 2, 3] * 3)
        meta = dict(contact_steps=0, bars=20, checkpoint_sha="a" * 64,
                    f_delta=np.zeros(12, np.float32), d_latch=np.zeros(12, bool),
                    d_scan=np.zeros(12, bool), d_enforced=np.zeros(12, bool), alive=np.ones(12, bool))
        rejected = bank.add_episode(obs, actions, mode, outcome_code=5, episode_id=1, **meta)
        self.assertFalse(rejected["admitted"])
        positive = bank.add_episode(obs, actions, mode, outcome_code=3, episode_id=2, **meta)
        self.assertTrue(positive["admitted"])
        self.assertEqual(positive["rows"], 12)
        draw = bank.sample(32)
        self.assertGreater(len(draw["rows"]), 0)
        for row, (ep, step) in enumerate(draw["rows"]):
            self.assertEqual(ep, 2)
            np.testing.assert_array_equal(draw["obs"][row].numpy(), obs[step])
            np.testing.assert_array_equal(draw["actions"][row].numpy(), actions[step])
        before = bank.state_dict()
        expected = bank.sample(8)
        restored = C.SuccessReplay(seed=999)
        restored.load_state_dict(before)
        actual = restored.sample(8)
        self.assertEqual(expected["rows"], actual["rows"])
        self.assertTrue(torch.equal(expected["obs"], actual["obs"]))
        blocked = dict(meta)
        blocked["d_latch"] = np.ones(12, bool)
        self.assertFalse(bank.add_episode(obs, actions, mode, outcome_code=3, episode_id=3, **blocked)["admitted"])
        contacts = dict(meta)
        contacts["contact_steps"] = 1
        self.assertFalse(bank.add_episode(obs, actions, mode, outcome_code=3, episode_id=4, **contacts)["admitted"])

    def make_rollout(self, updater, n=8):
        obs = torch.zeros(2, n, 3112)
        states = torch.zeros(2, n, 1071)
        with torch.no_grad():
            sampled = C.sample_action(updater.actor, obs.reshape(-1, 3112))
            values = updater.predict_value(states.reshape(-1, 1071)).reshape(2, n)
        actions = sampled["actions"].reshape(2, n, 4)
        return {"obs": obs, "states": states, "actions": actions,
                "old_neglogp": sampled["neglogpacs"].reshape(2, n),
                "old_mu": sampled["mus"].reshape(2, n, 4), "old_sigma": sampled["sigmas"].reshape(2, n, 4),
                "old_values": values, "rewards": actions[..., 0].clone(),
                "done": torch.tensor([[False] * n, [True] * n]), "alive": torch.ones(2, n, dtype=torch.bool)}

    def test_actual_model_ppo_and_frozen_normalization_rng(self):
        torch.set_num_threads(1)
        actor = ST.build_actor_model(seed=123).eval()
        updater = C.PPOUpdate(actor, seed=321)
        batch = self.make_rollout(updater)
        with torch.no_grad():
            evaluated = actor({"obs": batch["obs"].reshape(-1, 3112).clone(), "is_train": True,
                               "prev_actions": batch["actions"].reshape(-1, 4)})
        self.assertTrue(torch.allclose(evaluated["prev_neglogp"], batch["old_neglogp"].flatten(), atol=1e-6, rtol=1e-6))
        before_actor = copy.deepcopy(actor.state_dict())
        before_rng = torch.get_rng_state().clone()
        receipt = updater.update(batch)
        self.assertFalse(receipt["rollback"], receipt)
        self.assertEqual(len(receipt["ppo_epochs"]), 4)
        self.assertEqual(receipt["replay_steps_done"], 0)
        self.assertTrue(torch.equal(before_rng, torch.get_rng_state()))
        changed = [k for k in before_actor if not torch.equal(before_actor[k], actor.state_dict()[k])]
        self.assertTrue(changed)
        for k, v in before_actor.items():
            if k.startswith("running_mean_std.") or k.startswith("value_mean_std."):
                self.assertTrue(torch.equal(v, actor.state_dict()[k]), k)
        self.assertLessEqual(receipt["final_mean_kl"], .04)

    def test_whole_batch_rollback_restores_actor_critic_and_adam(self):
        torch.set_num_threads(1)
        updater = C.PPOUpdate(ST.build_actor_model(seed=124).eval(), seed=322)
        batch = self.make_rollout(updater)
        before = updater.state_dict()
        # Trigger only after real successful gradient steps, not before them.
        calls = [0]
        def forced_kl(*args, **kwargs):
            calls[0] += 1
            return (0.0, 0.0) if calls[0] == 1 else (0.1, 0.1)
        updater._full_kl = forced_kl
        receipt = updater.update(batch)
        self.assertTrue(receipt["rollback"])
        self.assertEqual(len(receipt["ppo_epochs"]), 1)
        self.assertEqual(receipt["cutoff"], "ppo_whole_rollout_kl")
        after = updater.state_dict()
        for name in ("actor", "critic"):
            for k, value in before[name].items():
                self.assertTrue(torch.equal(value, after[name][k]), (name, k))
        self.assertFalse(after["actor_optimizer"]["state"])
        self.assertFalse(after["critic_optimizer"]["state"])
        self.assertEqual(updater.updates_accepted, 0)
        self.assertEqual(updater.updates_attempted, 1)



if __name__ == "__main__":
    unittest.main()
