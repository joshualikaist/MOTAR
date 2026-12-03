"""DAgger on the CPU bench (C1', D-2026-12-02-2): student acts with beta mixing, the privileged teacher labels every
visited state, samples are aggregated in the ring buffer, BC is refit, and a stopping rule ends the loop.

Mixing (Ross et al. 2011): at iteration i the executed request is the teacher's with probability beta_i (an independent
draw per env and step), otherwise the student's. beta_0 = 1 (pure demonstrations, i.e. BC), then
beta_i = beta0 * decay^i, set to 0 below beta_min. The teacher executes its own pre-filter request unchanged (so
beta = 1 reproduces planner A with the teacher's privilege); the student executes actions_to_request(its action). Both
then pass the unchanged non-learned D/F layer (STOP-HOLD latch, SCAN, caps, filter F, ALT_HOLD) inside bench.run_batch.
Every alive state is labelled by the teacher whoever acted.

Stopping rule (`StopRule`): stop after max_iters, or once beta has reached 0 and the student's on-policy action MSE
(alive, non-override states of the newest iteration, labelled by the teacher) has not improved by more than rel_tol
for `patience` iterations, or when it is <= target_mse. On-policy MSE is the DAgger quantity (error on the student's
own state distribution); held-out-episode MSE on the aggregate is reported alongside.

GT isolation: the student is called with obs_builder.pack_actor(out.actor) only; ImitationRequester never passes `sim`,
`pipe` or the teacher's output to it. tests/test_vnext_imitation.py checks the recorded observation equals the bench's
own traced actor observation byte for byte, and a twin run with a perturbed teacher-side GT target leaves the student's
observations unchanged (beta = 0) while the OBSERVE / FINAL labels change and the SEARCH labels do not.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
import time

import torch

from motar_vnext import bench as BB
from motar_vnext import obs_builder as OB
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF
from motar_vnext.imitation import actions as AC
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import privilege as PV
from motar_vnext.imitation import teacher as TE


@dataclass(frozen=True)
class BetaSchedule:
    beta0: float = 1.0
    decay: float = 0.5
    beta_min: float = 0.05

    def __call__(self, i: int) -> float:
        if i <= 0:
            return 1.0
        b = self.beta0 * self.decay ** i
        return 0.0 if b < self.beta_min else float(b)


@dataclass
class StopRule:
    max_iters: int = 6
    rel_tol: float = 0.05
    patience: int = 2
    target_mse: float = 0.0
    history: list = field(default_factory=list)

    def update(self, beta: float, onpolicy_mse: float) -> tuple:
        """Record one iteration; return (stop, reason)."""
        self.history.append((float(beta), float(onpolicy_mse)))
        it = len(self.history)
        if math.isfinite(onpolicy_mse) and onpolicy_mse <= self.target_mse:
            return True, "target_mse"
        if it >= self.max_iters:
            return True, "max_iters"
        zero = [m for b, m in self.history if b == 0.0 and math.isfinite(m)]
        if len(zero) > self.patience:
            best_before = min(zero[:-self.patience])
            recent = min(zero[-self.patience:])
            if recent > best_before * (1.0 - self.rel_tol):
                return True, "plateau"
        return False, ""


class ImitationRequester:
    """bench.run_batch requester_hook: teacher labels, beta-mixed execution, recording into a RingBuffer."""

    def __init__(self, buffer: DS.RingBuffer | None, *, student=None, beta: float = 1.0, iteration: int = 0,
                 episode_base: int = 0, teacher_cfg: TE.TeacherConfig = TE.TeacherConfig(), seed: int = 0,
                 override_weight: float = 0.0, teacher_view_hook=None):
        if student is None and beta < 1.0:
            raise ValueError("beta < 1 needs a student")
        self.buf, self.student, self.beta, self.iteration = buffer, student, float(beta), int(iteration)
        self.episode_base = int(episode_base)
        self.tcfg = teacher_cfg
        self.g = torch.Generator()
        self.g.manual_seed(int(seed) + 12_000_017)
        self.override_weight = float(override_weight)
        self.teacher_view_hook = teacher_view_hook     # tests: fn(sim) -> sim seen by the teacher only
        self.teacher = None
        self.stats = {"steps": 0, "samples": 0, "teacher_exec": 0, "sq_err_sum": torch.zeros(4), "sq_err_n": 0,
                      "mode_counts": torch.zeros(PA.NUM_MODES, dtype=torch.long), "priv_counts": {},
                      "k_short": 0, "wall_teacher_s": 0.0, "wall_student_s": 0.0}
        self.trace = []                                 # optional per-step records (tests)
        self.keep_trace = False

    def __call__(self, step, out, pipe, sim):
        N = pipe.N
        if self.teacher is None:
            self.teacher = TE.PrivilegedTeacher(N, pipe, self.tcfg)
        alive = sim["alive"]
        obs = OB.pack_actor(out.actor)                    # the student's ONLY input
        t0 = time.time()
        gt = PV.GTView(self.teacher_view_hook(sim) if self.teacher_view_hook else sim, N, device=pipe.device,
                       gt_target_modes=self.tcfg.gt_target_modes)
        tout = self.teacher.act(out, pipe, gt, alive=alive)
        self.stats["wall_teacher_s"] += time.time() - t0
        a_s = None
        if self.student is not None:
            t0 = time.time()
            a_s = self.student(obs.detach().clone())
            self.stats["wall_student_s"] += time.time() - t0
        if a_s is None or self.beta >= 1.0:
            exec_t = torch.ones(N, dtype=torch.bool, device=pipe.device)
        elif self.beta <= 0.0:
            exec_t = torch.zeros(N, dtype=torch.bool, device=pipe.device)
        else:
            exec_t = (torch.rand(N, generator=self.g) < self.beta).to(pipe.device)
        if a_s is not None:
            v_s, yr_s = AC.actions_to_request(a_s, out.yaw, self.tcfg.vmax, self.tcfg.yaw_rate_max)
            v_exec = torch.where(exec_t[:, None], tout.v_des, v_s)
            yr_exec = torch.where(exec_t, tout.yaw_rate, yr_s)
        else:
            v_exec, yr_exec = tout.v_des, tout.yaw_rate
        self._pending = (obs, tout, a_s, exec_t)
        return BB.BenchRequest(v_exec, yr_exec, exec_t, tout.latched, tout.known)

    def after_command(self, step, out, pipe, sim, finfo, request):
        """Record after D, including the first frame where its measured latch engages."""
        obs, tout, a_s, exec_t = self._pending
        alive = sim["alive"]
        N = pipe.N
        mode = pipe.modes.mode
        keep = alive.clone()
        # D mode alone does not imply execution override (RECOVER enforcement is optional).
        ovr = tout.override & (255 ^ (PV.OVR_LATCH | PV.OVR_SCAN | PV.OVR_RECOVER))
        empty = torch.zeros(N, dtype=torch.bool, device=pipe.device)
        for key, bit in (("d_latch", PV.OVR_LATCH), ("d_scan", PV.OVR_SCAN),
                         ("d_enforced", PV.OVR_RECOVER)):
            ovr |= finfo.get(key, empty).to(torch.uint8)*bit
        w = torch.where(ovr != 0, torch.full((N,), self.override_weight, device=pipe.device), torch.ones(N, device=pipe.device))
        if self.buf is not None and bool(keep.any()):
            ids = keep.nonzero()[:, 0]
            self.buf.add(obs[ids], tout.actions[ids], mode=mode[ids], episode=self.episode_base + ids, step=step,
                         env=ids, iteration=self.iteration, priv=tout.priv[ids], override=ovr[ids],
                         executed_teacher=exec_t[ids], weight=w[ids],
                         student_action=None if a_s is None else a_s[ids])
        n_keep = int(keep.sum())
        self.stats["steps"] += 1
        self.stats["samples"] += n_keep
        self.stats["teacher_exec"] += int((exec_t & keep).sum())
        self.stats["mode_counts"] += torch.bincount(mode[keep], minlength=PA.NUM_MODES).cpu()
        self.stats["k_short"] += int((tout.window_k_short & keep).sum())
        for b in tout.priv[keep].tolist():
            self.stats["priv_counts"][int(b)] = self.stats["priv_counts"].get(int(b), 0) + 1
        if a_s is not None:
            m = keep & (ovr == 0)
            if bool(m.any()):
                self.stats["sq_err_sum"] += ((a_s[m] - tout.actions[m]) ** 2).sum(0).detach().cpu()
                self.stats["sq_err_n"] += int(m.sum())
        if self.keep_trace:
            self.trace.append({"obs": obs.clone(), "label": tout.actions.clone(), "mode": mode.clone(),
                               "priv": tout.priv.clone(), "alive": alive.clone(), "exec_t": exec_t.clone()})
        self._pending = None

    def onpolicy_mse(self) -> float:
        n = self.stats["sq_err_n"]
        return float(self.stats["sq_err_sum"].sum() / (4 * n)) if n else float("nan")

    def summary(self) -> dict:
        s = self.stats
        return {"steps": s["steps"], "samples": s["samples"], "teacher_exec_share": s["teacher_exec"] / max(1, s["samples"]),
                "onpolicy_mse": self.onpolicy_mse(),
                "onpolicy_mse_axis": (s["sq_err_sum"] / max(1, s["sq_err_n"])).tolist(),
                "mode_counts": dict(zip(PA.MODE_NAMES, s["mode_counts"].tolist())),
                "priv_counts": {"+".join(PV.flag_names(k)) or "none": v for k, v in sorted(s["priv_counts"].items())},
                "k_near_short_samples": s["k_short"], "wall_teacher_s": round(s["wall_teacher_s"], 2),
                "wall_student_s": round(s["wall_student_s"], 2), "beta": self.beta, "iteration": self.iteration}


def collect(cfg: BB.BenchConfig, buffer, *, student=None, beta=1.0, iteration=0, teacher_cfg=TE.TeacherConfig(),
            max_steps=None, teacher_view_hook=None, keep_trace=False, trace=None):
    """One bench batch with an ImitationRequester. Episode ids = seed * 1000 + env (seed unique per batch)."""
    if cfg.num_envs >= 1000:
        raise ValueError("episode ids assume num_envs < 1000")
    if cfg.filter_cfg.level in SF.GT_LEVELS or cfg.filter_cfg.level == "R6_ORACLE_L":
        raise ValueError("Imitation collection requires measured execution, not an oracle filter")
    req = ImitationRequester(buffer, student=student, beta=beta, iteration=iteration, episode_base=int(cfg.seed) * 1000,
                             teacher_cfg=teacher_cfg, seed=cfg.seed, teacher_view_hook=teacher_view_hook)
    req.keep_trace = keep_trace
    res = BB.run_batch(replace(cfg, behaviour="planner"), max_steps=max_steps, requester_hook=req, trace=trace)
    terminal = res["outcome"] >= 0
    oc = torch.bincount(res["outcome"][terminal], minlength=len(BB.OUTCOME_NAMES)).tolist()
    summ = req.summary()
    summ.update({"seed": cfg.seed, "num_envs": cfg.num_envs, "bench_steps": res["steps"], "wall_s": round(res["wall_s"], 1),
                 "outcomes": dict(zip(BB.OUTCOME_NAMES, oc)), "running": int((~terminal).sum()),
                 # D-2026-12-04-2: contact is reported, not an outcome (None for a result without the record)
                 "contacts": BB.OR.summarise_contacts(res) if "contact_first_by" in res else None})
    return summ, req, res
