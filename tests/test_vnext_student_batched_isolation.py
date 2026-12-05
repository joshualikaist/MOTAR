"""N1 (student run plan 2026-12-05, section 1.3 / 12.3): batched perturbation twin on CUDA. GPU_REQUIRED.

collect_batched with N = 64, 600 steps, beta = 0 and a fixed untrained student, once with the teacher's view of
target_p shifted by +1.5 m (teacher_view_hook) and once without:
- every recorded observation (all envs, all steps) is byte-identical (per-sample SHA-256 digests);
- positive control 1: OBSERVE / FINAL labels differ on at least one sample (if the untrained student reaches no
  OBSERVE / FINAL state, a beta = 1 twin is used instead, where the labels must differ on the first OBSERVE / FINAL
  step while the observations up to that step are identical);
- positive control 2: a scene_hook that places a bar ring about the start changes the observation digests;
- the recorded observations equal the actor observation traced independently from out.actor (map | belief | vec), byte
  for byte, on the first 100 steps.
"""
import math
import unittest

import torch

from motar_vnext import bench as BB
from motar_vnext import planner_a as PA
from motar_vnext.imitation import dagger_batched as DB
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import privilege as PV
from motar_vnext.imitation import student as ST

N, STEPS = 64, 600
GT_MODES = tuple(int(m) for m in PV.GT_TARGET_MODES_DEFAULT)


def cfg(**kw):
    from dataclasses import replace
    from motar_vnext import safety_filter as SF
    base = BB.BenchConfig(num_envs=N, num_bars=20, seed=7101,
                          filter_cfg=replace(SF.FilterConfig(), level="R6", r6_target_keepout=True))
    return replace(base, **kw)


def shift(sim):
    return dict(sim, target_p=sim["target_p"] + torch.tensor([1.5, 0.0, 0.0], device=sim["target_p"].device))


class TracingRequester(DB.BatchedImitationRequester):
    trace_steps = 100

    def __call__(self, step, out, pipe, sim):
        if step < self.trace_steps:
            a = out.actor
            flat = torch.cat([a["actor_map"].reshape(self.N, -1), a["actor_belief"].reshape(self.N, -1),
                              a["actor_vec"]], -1)
            self.tr = getattr(self, "tr", {})
            alive = sim["alive"].cpu()
            for e in alive.nonzero().flatten().tolist():
                self.tr[(int(self.gids[e]), step)] = flat[e].detach().cpu().clone()
        return super().__call__(step, out, pipe, sim)


def keyed(buf):
    i = buf.indices()
    keys = list(zip(buf.data["env"][i].tolist(), buf.data["step"][i].tolist()))
    return keys, i


@unittest.skipUnless(torch.cuda.is_available(), "GPU_REQUIRED")
class BatchedIsolationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pol = ST.StudentPolicy(ST.build_actor_model(seed=3).to("cuda"))

    def collect(self, buf, **kw):
        return DB.collect_batched(cfg(), buf, device="cuda", max_steps=kw.pop("max_steps", STEPS), tape_workers=0,
                                  **kw)

    def test_twin(self):
        ba, bb = DS.RingBuffer(N * STEPS + 8), DS.RingBuffer(N * STEPS + 8)
        _, req_a, _ = self.collect(ba, student=self.pol, beta=0.0, requester_cls=TracingRequester)
        self.collect(bb, student=self.pol, beta=0.0, teacher_view_hook=shift)
        ka, ia = keyed(ba)
        kb, ib = keyed(bb)
        self.assertGreater(len(ka), N * 50)
        self.assertEqual(ka, kb)
        oa, ob = ba.obs(ia), bb.obs(ib)
        self.assertEqual(DS.obs_digest(oa), DS.obs_digest(ob))
        # recorded obs == independently traced actor obs (first 100 steps)
        pos = {k: j for j, k in enumerate(ka)}
        n_tr = 0
        for k, v in req_a.tr.items():
            self.assertTrue(torch.equal(oa[pos[k]], v), k)
            n_tr += 1
        self.assertGreater(n_tr, N * 50)
        # positive control 1: labels change in OBSERVE / FINAL
        mode = ba.data["mode"][ia].long()
        gm = torch.zeros_like(mode, dtype=torch.bool)
        for m in GT_MODES:
            gm |= mode == m
        diff = (ba.data["action"][ia] != bb.data["action"][ib]).any(-1)
        if int(gm.sum()) > 0:          # OBSERVE / FINAL reached at beta = 0: the labels there must change
            self.assertGreater(int((diff & gm).sum()), 0)
        else:                          # plan 12.3: fall back to the beta = 1 twin only when no such state is reached
            self._beta1_label_control()

    def _beta1_label_control(self):
        ba, bb = DS.RingBuffer(N * STEPS + 8), DS.RingBuffer(N * STEPS + 8)
        self.collect(ba)
        self.collect(bb, teacher_view_hook=shift)
        ka, ia = keyed(ba)
        kb, ib = keyed(bb)
        mode = ba.data["mode"][ia].long()
        steps = ba.data["step"][ia]
        gm = torch.zeros_like(mode, dtype=torch.bool)
        for m in GT_MODES:
            gm |= mode == m
        self.assertGreater(int(gm.sum()), 0, "no OBSERVE / FINAL state even at beta = 1")
        first = int(steps[gm].min())
        pa = {k: j for j, k in enumerate(ka)}
        pb = {k: j for j, k in enumerate(kb)}
        common = [k for k in ka if k[1] <= first and k in pb]
        oa = ba.obs(torch.stack([ia[pa[k]] for k in common]))
        ob = bb.obs(torch.stack([ib[pb[k]] for k in common]))
        self.assertTrue(torch.equal(oa, ob))
        at = [k for k in ka if k[1] == first and bool(gm[pa[k]])]
        la = ba.data["action"][torch.stack([ia[pa[k]] for k in at])]
        lb = bb.data["action"][torch.stack([ib[pb[k]] for k in at])]
        self.assertFalse(torch.equal(la, lb))

    def test_scene_change_changes_obs(self):
        def ring(scene):
            ang = torch.arange(8).float() * (math.pi / 4)
            scene.bar_xy[:, :8] = torch.stack([1.6 * torch.cos(ang), 1.6 * torch.sin(ang)], -1).to(scene.bar_xy)
            scene.bar_r[:, :8] = 0.15
            scene.bar_h[:, :8] = 3.0
        ba, bb = DS.RingBuffer(N * 100 + 8), DS.RingBuffer(N * 100 + 8)
        self.collect(ba, student=self.pol, beta=0.0, max_steps=100)
        self.collect(bb, student=self.pol, beta=0.0, max_steps=100, scene_hook=ring)
        ka, ia = keyed(ba)
        kb, ib = keyed(bb)
        self.assertGreater(len(ka), 0)
        self.assertNotEqual(DS.obs_digest(ba.obs(ia)), DS.obs_digest(bb.obs(ib)))


if __name__ == "__main__":
    unittest.main()
