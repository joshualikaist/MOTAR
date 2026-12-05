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


if __name__ == "__main__":
    unittest.main()
