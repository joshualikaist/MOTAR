"""DAgger data generation and BC on the GPU (D-2026-12-04-6; GPU port 2026-12-04).

Same protocol as imitation/dagger.py and bc.py (teacher labels every alive state, beta mixing, the unchanged D/F layer,
weighted-MSE BC with the latent margin), with the batched bench and no per-step host synchronisation:
- the beta draw is rng.CounterRNG('beta', step) per global env id (independent of N and of the device);
- samples are staged on the device and flushed to the CPU RingBuffer every `flush_every` steps (the only syncs);
- statistics (mode / privilege counts, on-policy squared error) accumulate on the device;
- episode id = seed * 1_000_000 + global env id (the CPU path's seed * 1000 + env limited N to < 1000).
BC: the student and every batch on the device; the loss is read back only at evaluation points.
"""
from __future__ import annotations

from dataclasses import replace
import time

import torch

from motar_vnext import bench as BB
from motar_vnext import bench_batched as BBB
from motar_vnext import obs_builder as OB
from motar_vnext import planner_a as PA
from motar_vnext import rng as RNG
from motar_vnext import safety_filter as SF
from motar_vnext.imitation import actions as AC
from motar_vnext.imitation import bc as BC
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import privilege as PV
from motar_vnext.imitation import student as ST
from motar_vnext.imitation import teacher as TE

EPISODE_STRIDE = 1_000_000


class BatchedImitationRequester:
    def __init__(self, buffer, *, device, env_gids, student=None, beta: float = 1.0, iteration: int = 0,
                 seed: int = 0, teacher_cfg: TE.TeacherConfig = TE.TeacherConfig(), override_weight: float = 0.0,
                 flush_every: int = 50, teacher_view_hook=None, record_stride: int = 1):
        if student is None and beta < 1.0:
            raise ValueError("beta < 1 needs a student")
        if int(record_stride) < 1:
            raise ValueError("record_stride must be >= 1")
        self.teacher_view_hook = teacher_view_hook     # tests: fn(sim) -> sim seen by the teacher's GTView only
        self.record_stride = int(record_stride)        # a sample is recorded on steps with step % stride == 0 only
        self.buf, self.student, self.beta, self.iteration = buffer, student, float(beta), int(iteration)
        self.dev = torch.device(device)
        self.gids = env_gids.to(self.dev)
        self.N = int(self.gids.shape[0])
        self.C = RNG.CounterRNG(seed, self.gids)
        self.episode = int(seed) * EPISODE_STRIDE + self.gids
        self.tcfg = teacher_cfg
        self.override_weight = float(override_weight)
        self.flush_every = int(flush_every)
        self.teacher = None
        self._stage = []
        z = lambda *s, dt=torch.long: torch.zeros(*s, dtype=dt, device=self.dev)   # noqa: E731
        self.mode_counts = z(PA.NUM_MODES)
        self.priv_counts = z(256)
        self.samples = z(())
        self.teacher_exec = z(())
        self.sq_err_sum = z(4, dt=torch.float64)
        self.sq_err_n = z(())
        self.steps = 0

    def __call__(self, step, out, pipe, sim):
        N = self.N
        if self.teacher is None:
            self.teacher = TE.PrivilegedTeacher(N, pipe, self.tcfg)
            from motar_vnext import gpu_port as GP
            self.teacher.__class__ = GP.batched_teacher_class()
            self.teacher.overflow = torch.zeros(N, dtype=torch.bool, device=self.dev)
        obs = OB.pack_actor(out.actor)
        gt = PV.GTView(self.teacher_view_hook(sim) if self.teacher_view_hook else sim, N, device=self.dev,
                       gt_target_modes=self.tcfg.gt_target_modes)
        tout = self.teacher.act(out, pipe, gt, alive=sim["alive"])
        a_s = None
        if self.student is not None:
            a_s = self.student(obs.detach().clone())
        if a_s is None or self.beta >= 1.0:
            exec_t = torch.ones(N, dtype=torch.bool, device=self.dev)
            hint = "all"
        elif self.beta <= 0.0:
            exec_t = torch.zeros(N, dtype=torch.bool, device=self.dev)
            hint = "none"
        else:
            exec_t = self.C.uniform("beta", step) < self.beta
            hint = None
        if a_s is not None:
            v_s, yr_s = AC.actions_to_request(a_s, out.yaw, self.tcfg.vmax, self.tcfg.yaw_rate_max)
            v_exec = torch.where(exec_t[:, None], tout.v_des, v_s)
            yr_exec = torch.where(exec_t, tout.yaw_rate, yr_s)
        else:
            v_exec, yr_exec = tout.v_des, tout.yaw_rate
        self._pending = (obs, tout, a_s, exec_t)
        req = BB.BenchRequest(v_exec, yr_exec, exec_t, tout.latched, tout.known)
        req.mask_hint = hint
        return req

    def after_command(self, step, out, pipe, sim, finfo, request):
        obs, tout, a_s, exec_t = self._pending
        keep = sim["alive"].clone()
        mode = pipe.modes.mode
        N = self.N
        ovr = tout.override & (255 ^ (PV.OVR_LATCH | PV.OVR_SCAN | PV.OVR_RECOVER))
        empty = torch.zeros(N, dtype=torch.bool, device=self.dev)
        for key, bit in (("d_latch", PV.OVR_LATCH), ("d_scan", PV.OVR_SCAN), ("d_enforced", PV.OVR_RECOVER)):
            ovr |= finfo.get(key, empty).to(torch.uint8) * bit
        w = torch.where(ovr != 0, torch.full((N,), self.override_weight, device=self.dev), torch.ones(N, device=self.dev))
        rec_keep = keep if step % self.record_stride == 0 else torch.zeros_like(keep)   # statistics use every step
        self._stage.append(dict(obs=obs, action=tout.actions, mode=mode.clone(), step=step, keep=rec_keep,
                                priv=tout.priv, override=ovr, exec_t=exec_t, weight=w,
                                student_action=a_s))
        k = keep.long()
        self.samples += k.sum()
        self.teacher_exec += (exec_t & keep).long().sum()
        # scatter_add (fixed output size) instead of bincount, which synchronises on CUDA
        self.mode_counts.scatter_add_(0, mode.long().clamp(0, PA.NUM_MODES - 1), k)
        self.priv_counts.scatter_add_(0, tout.priv.long(), k)
        if a_s is not None:
            m = keep & (ovr == 0)
            err = torch.where(m[:, None], (a_s - tout.actions) ** 2, torch.zeros_like(a_s))   # no NaN leak from masked rows
            self.sq_err_sum += err.sum(0).double()
            self.sq_err_n += m.long().sum()
        self.steps += 1
        if len(self._stage) >= self.flush_every:
            self.flush()

    def flush(self):
        """Move the staged samples to the CPU RingBuffer (the only host synchronisation of the recorder)."""
        if not self._stage or self.buf is None:
            self._stage = []
            return
        st = self._stage
        self._stage = []
        keep = torch.stack([s["keep"] for s in st]).cpu()                 # [K, N]
        kk, ee = keep.nonzero(as_tuple=True)
        if kk.numel() == 0:
            return
        def col(name):
            return torch.stack([s[name] for s in st]).cpu()[kk, ee]
        steps = torch.tensor([s["step"] for s in st], dtype=torch.int32)[kk]
        sa = None if st[0]["student_action"] is None else col("student_action")
        self.buf.add(col("obs"), col("action"), mode=col("mode"), episode=self.episode.cpu()[ee], step=steps,
                     env=self.gids.cpu()[ee], iteration=self.iteration, priv=col("priv"), override=col("override"),
                     executed_teacher=col("exec_t"), weight=col("weight"), student_action=sa)

    def onpolicy_mse(self) -> float:
        n = int(self.sq_err_n)
        return float(self.sq_err_sum.sum() / (4 * n)) if n else float("nan")

    def summary(self) -> dict:
        pc = self.priv_counts.cpu()
        samples = int(self.samples)
        return {"steps": self.steps, "samples": samples,
                "teacher_exec_share": int(self.teacher_exec) / max(1, samples),
                "onpolicy_mse": self.onpolicy_mse(),
                "onpolicy_mse_axis": (self.sq_err_sum / max(1, int(self.sq_err_n))).tolist(),
                "mode_counts": dict(zip(PA.MODE_NAMES, self.mode_counts.tolist())),
                "priv_counts": {"+".join(PV.flag_names(b)) or "none": int(pc[b]) for b in range(256) if int(pc[b])},
                "beta": self.beta, "iteration": self.iteration}


def collect_batched(cfg: BB.BenchConfig, buffer, *, device="cuda", env_offset: int = 0, student=None, beta=1.0,
                    iteration=0, teacher_cfg=TE.TeacherConfig(), max_steps=None, flush_every: int = 50,
                    sync_every: int = 50, route_fail: str = "exclude", tape_workers: int = 0, teacher_view_hook=None,
                    record_stride: int = 1, scene_hook=None, requester_cls=None):
    """One batched bench batch with a BatchedImitationRequester (DAgger collection on the device)."""
    if cfg.filter_cfg.level in SF.GT_LEVELS or cfg.filter_cfg.level == "R6_ORACLE_L":
        raise ValueError("Imitation collection requires measured execution, not an oracle filter")
    dev = torch.device(device)
    gids = torch.arange(env_offset, env_offset + cfg.num_envs, device=dev)
    req = (requester_cls or BatchedImitationRequester)(
        buffer, device=dev, env_gids=gids, student=student, beta=beta, iteration=iteration, seed=cfg.seed,
        teacher_cfg=teacher_cfg, flush_every=flush_every, teacher_view_hook=teacher_view_hook,
        record_stride=record_stride)
    res = BBB.run_batch_batched(replace(cfg, behaviour="planner"), device=dev, rng="counter", env_offset=env_offset,
                                max_steps=max_steps, requester_hook=req, sync_every=sync_every, route_fail=route_fail,
                                tape_workers=tape_workers, scene_hook=scene_hook)
    req.flush()
    if req.teacher is not None and bool(req.teacher.overflow.any()):
        raise RuntimeError("teacher GT occupancy overflow (kmax)")
    terminal = res["outcome"] >= 0
    oc = torch.bincount(res["outcome"][terminal], minlength=len(BB.OUTCOME_NAMES)).tolist()
    summ = req.summary()
    summ.update({"seed": cfg.seed, "num_envs": cfg.num_envs, "env_offset": env_offset, "device": str(dev),
                 "bench_steps": res["steps"], "wall_s": round(res["wall_s"], 1),
                 "outcomes": dict(zip(BB.OUTCOME_NAMES, oc)), "running": int((res["outcome"] == -1).sum()),
                 "route_fail_excluded": int(res["route_failed"].sum()),
                 "contacts": BB.OR.summarise_contacts(res) if "contact_first_by" in res else None})
    return summ, req, res


# ---- BC on the device ---------------------------------------------------------------------------------------------------
def weighted_mse(pred, target, w, axis_w):
    aw = torch.as_tensor(axis_w, dtype=pred.dtype, device=pred.device)
    per = ((pred - target) ** 2 * aw).sum(-1) / aw.sum()
    return (per * w).sum() / w.sum().clamp(min=1e-9)


class DeviceBCTrainer(BC.BCTrainer):
    """BCTrainer with the student and every batch on `device`; host reads only at evaluation points."""

    def __init__(self, model, buf, cfg: BC.BCConfig = BC.BCConfig(), device="cuda"):
        self.device = torch.device(device)
        model.to(self.device)
        super().__init__(model, buf, cfg)

    def _batch(self, idx):
        d = self.buf.get(idx)
        return {k: v.to(self.device, non_blocking=True) for k, v in d.items()}

    def fit_norm(self, train_idx, chunk: int = 2048):
        rec = ST.fit_obs_norm(self.model, (self.buf.obs(train_idx[s:s + chunk]).to(self.device)
                                           for s in range(0, train_idx.numel(), chunk)))
        self.norm_fitted = True
        return rec

    @torch.no_grad()
    def evaluate(self, idx, const_action=None, chunk: int = 4096):
        self.model.eval()
        P, T, Wt, M = [], [], [], []
        for s in range(0, idx.numel(), chunk):
            d = self._batch(idx[s:s + chunk])
            P.append(ST.deterministic_action(self.model, d["obs"])); T.append(d["action"])
            Wt.append(d["weight"]); M.append(d["mode"].long())
        if not P:
            return {"n": 0}
        p, t, w, m = torch.cat(P), torch.cat(T), torch.cat(Wt), torch.cat(M)
        aw = self.cfg.axis_weights
        out = {"n": int((w > 0).sum()), "mse": float(weighted_mse(p, t, w, aw)),
               "mse_axis": (((p - t) ** 2 * w[:, None]).sum(0) / w.sum().clamp(min=1e-9)).tolist(), "per_mode": {}}
        for k in range(PA.NUM_MODES):
            sel = (m == k) & (w > 0)
            if bool(sel.any()):
                out["per_mode"][PA.MODE_NAMES[k]] = {"n": int(sel.sum()), "mse": float(weighted_mse(p[sel], t[sel], w[sel], aw))}
        if const_action is not None:
            out["mse_const_baseline"] = float(weighted_mse(const_action.to(self.device).expand_as(t), t, w, aw))
        return out

    def train(self, train_idx, val_idx=None, steps=None):
        cfg = self.cfg
        if not self.norm_fitted:
            self.fit_norm(train_idx)
        w_all = self.buf.data["weight"][train_idx]
        usable = train_idx[w_all > 0]
        if usable.numel() == 0:
            raise ValueError("no training sample with weight > 0")
        steps = cfg.steps if steps is None else int(steps)
        const = BC.label_mean(self.buf, usable)
        params = BC._trainable(self.model)
        pending = []
        for it in range(steps):
            b = usable[torch.randint(usable.numel(), (min(cfg.batch_size, usable.numel()),), generator=self.g)]
            d = self._batch(b)
            self.model.eval()
            mu = ST.latent_mu(self.model, d["obs"])
            loss = weighted_mse(torch.tanh(mu), d["action"], d["weight"], cfg.axis_weights)
            margin = (mu.abs() - cfg.latent_margin).clamp(min=0.0).pow(2).sum(-1).mean()
            total = loss + cfg.latent_margin_coef * margin
            self.opt.zero_grad(set_to_none=True)
            total.backward()
            torch.nn.utils.clip_grad_norm_(params, cfg.grad_clip)
            self.opt.step()
            self.total_steps += 1
            pending.append((self.total_steps, loss.detach(), margin.detach()))
            if val_idx is not None and val_idx.numel() and (it % cfg.eval_every == 0 or it == steps - 1):
                ev = self.evaluate(val_idx, const_action=const)
                for s_, l_, m_ in pending:
                    self.history.append({"step": s_, "loss": float(l_), "margin": float(m_)})
                self.history[-1].update({"val_mse": ev["mse"], "val_const_mse": ev.get("mse_const_baseline")})
                pending = []
        for s_, l_, m_ in pending:
            self.history.append({"step": s_, "loss": float(l_), "margin": float(m_)})
        return self.history


def _prepare(cfg, env_offset, steps, tape_workers):
    import torch as _t
    _t.set_num_threads(1)
    return BBB.prepare_counter_scene(cfg, env_offset, steps, tape_workers=tape_workers)


def collect_many(cfg: BB.BenchConfig, buffer, n_batches: int, *, device="cuda", env_offset0: int = 0, student=None,
                 beta=1.0, iteration=0, teacher_cfg=TE.TeacherConfig(), max_steps=None, prefetch: bool = True,
                 tape_workers: int = 0, flush_every: int = 50, sync_every: int = 50, record_stride: int = 1,
                 requester_cls=None, on_batch=None):
    """n_batches consecutive batches (global env ids env_offset0 + k * N ...). With prefetch the next batch's CPU scene
    (placement, target tape) is prepared in a spawned CPU process while the GPU runs the current batch; the prepared
    scene is identical to the inline one (prepare_counter_scene runs on the CPU in both cases)."""
    import concurrent.futures as cf
    import multiprocessing as mp
    N = cfg.num_envs
    steps = int(round(cfg.episode_s / cfg.dt)) if max_steps is None else int(max_steps)
    pcfg = replace(cfg, behaviour="planner")
    out = []
    ex = cf.ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn")) if prefetch else None
    nxt = None
    try:
        nxt = ex.submit(_prepare, pcfg, env_offset0, steps, tape_workers) if ex else None
        for k in range(n_batches):
            off = env_offset0 + k * N
            prep = nxt.result() if ex else BBB.prepare_counter_scene(pcfg, off, steps, tape_workers=tape_workers)
            if ex and k + 1 < n_batches:
                nxt = ex.submit(_prepare, pcfg, off + N, steps, tape_workers)
            dev = torch.device(device)
            gids = torch.arange(off, off + N, device=dev)
            req = (requester_cls or BatchedImitationRequester)(
                buffer, device=dev, env_gids=gids, student=student, beta=beta, iteration=iteration, seed=cfg.seed,
                teacher_cfg=teacher_cfg, flush_every=flush_every, record_stride=record_stride)
            res = BBB.run_batch_batched(pcfg, device=dev, rng="counter", env_offset=off, max_steps=steps,
                                        requester_hook=req, sync_every=sync_every, route_fail="exclude", prepared=prep)
            req.flush()
            if req.teacher is not None and bool(req.teacher.overflow.any()):
                raise RuntimeError("teacher GT occupancy overflow (kmax)")
            s = req.summary()
            s.update({"env_offset": off, "loop_s": res["wall_s"], "route_fail_excluded": int(res["route_failed"].sum())})
            out.append(s)
            if on_batch is not None:                       # caller's per-batch hook (result dict and requester)
                on_batch(k, s, res, req)
    finally:
        if ex:
            if nxt is not None:
                nxt.cancel()                       # Python 3.8: no shutdown(cancel_futures=...)
            ex.shutdown(wait=True)
    return out
