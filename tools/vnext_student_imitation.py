#!/usr/bin/env python
"""Driver of the camera-only student by imitation (BC -> DAgger) on the GPU (DEV; run plan
docs/evidence/vnext_2026-11-30/student_imitation/PLAN_STUDENT_IMITATION_2026-12-05.md, sections 7 and 12).

Subcommands (every one writes RUN/<step>.json with the source SHA, teacher_id, device, torch / CUDA / driver, N, seeds,
kernel fault counts and wall times; outputs are opened with mode 'x' and never overwritten):
  preflight       schema, SHA and clean tree, TF32 / determinism flags, GPU processes, kernel count, RAM, disk, import
                  root, teacher identity files (teacher_T.json, teacher_T0.json)
  calib           N small, CUDA repeat (identical) and negative control (another seed differs); throughput, VRAM
  eval            one DEV-eval arm (teacher | teacher0 | student) on --seeds, optional label probe (record stride 20)
  decide-teacher  rule D2 (plan 12.4) from RUN/eval_T and RUN/eval_T0 -> RUN/D2.json
  train           S1 data + S3 BC + G-BC, then optionally S4 (--then-eval), S5 DAgger (--then-dagger) and S6
                  (--then-final) in the same process (RAM buffer); --resume replays the recorded collections
  report          per-density tables, McNemar, paired bootstrap, the plan's gates -> RUN/REPORT.json

GT isolation (CLAUDE.md observation contract): this driver never calls the student. Every student call is inside
imitation/dagger_batched.BatchedImitationRequester, whose only student input is obs_builder.pack_actor(out.actor).
The simulation-side dict (sim), the teacher and its GT view stay inside the requester and the bench. BC / DAgger read
observations only from the RingBuffer (the recorded actor observation). tests/test_vnext_student_gt_ast.py scans this
file. TensorBoard event files (a view, not evidence) go to --tb-root/<run name>/<stage>.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import dataclasses
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

import numpy as np
import torch

REPO = Path(__file__).resolve().parents[1]
DEFAULT_TB = Path.home() / "motar_tmp" / "vnext_student_20261205" / "tb"
SCHEMA = "vnext-obs-v2"
FLAT = 3112
EVAL_SEEDS = "7001:20,7002:205"
PROBE_STRIDE = 20
GPU_TOTAL_MAX_MB = 7000
BYTES_PER_SAMPLE = 4570

from motar_vnext import bench as BB                      # noqa: E402
from motar_vnext import bench_batched as BBB              # noqa: E402
from motar_vnext import gpu_port as GP                    # noqa: E402
from motar_vnext import obs_builder as OB                 # noqa: E402
from motar_vnext import outcome_reward as OR              # noqa: E402
from motar_vnext import planner_a as PA                   # noqa: E402
from motar_vnext import safety_filter as SF               # noqa: E402
from motar_vnext.imitation import bc as BC                # noqa: E402
from motar_vnext.imitation import dagger as DG            # noqa: E402
from motar_vnext.imitation import dagger_batched as DB    # noqa: E402
from motar_vnext.imitation import dataset as DS           # noqa: E402
from motar_vnext.imitation import student as ST           # noqa: E402
from motar_vnext.imitation import teacher as TE           # noqa: E402

GATED_MODES = ("SEARCH", "OBSERVE", "FINAL")
OUTCOMES = OR.OUTCOME_NAMES


# ---- small utilities ----------------------------------------------------------------------------------------------------
def kernel_faults() -> int:
    try:
        text = subprocess.run(["journalctl", "-k", "-b", "0", "--no-pager"], capture_output=True, text=True,
                              timeout=60).stdout
    except Exception:                                         # noqa: BLE001
        return -1
    return sum(1 for line in text.splitlines() if re.search("Machine check|segfault|general protection", line))


def git(*a) -> str:
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=True).stdout.strip()


def source_state() -> dict:
    return {"sha": git("rev-parse", "HEAD"), "clean": git("status", "--porcelain") == "", "repo": str(REPO)}


def nvsmi(query: str, kind: str = "gpu") -> list:
    q = "--query-%s=%s" % (kind, query)
    try:
        out = subprocess.run(["nvidia-smi", q, "--format=csv,noheader,nounits"], capture_output=True, text=True,
                             timeout=20).stdout
    except Exception:                                         # noqa: BLE001
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def gpu_used_mb() -> float:
    r = nvsmi("memory.used")
    return float(r[0]) if r else float("nan")


def meminfo_kib(key: str) -> int:
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith(key + ":"):
                return int(line.split()[1])
    return -1


def rss_kib() -> int:
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    return -1


def env_info() -> dict:
    d = {"torch": torch.__version__, "cuda": torch.version.cuda, "python": sys.version.split()[0],
         "cuda_available": torch.cuda.is_available()}
    if torch.cuda.is_available():
        d["gpu"] = torch.cuda.get_device_name(0)
    drv = nvsmi("driver_version")
    d["driver"] = drv[0] if drv else None
    d["affinity"] = sorted(os.sched_getaffinity(0))
    return d


def jdump(obj) -> str:
    def default(o):
        if dataclasses.is_dataclass(o):
            return dataclasses.asdict(o)
        if isinstance(o, torch.Tensor):
            return o.tolist()
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, Path):
            return str(o)
        return repr(o)
    return json.dumps(clean_nan(obj), indent=1, sort_keys=True, default=default, allow_nan=False)


def clean_nan(x):
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): clean_nan(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean_nan(v) for v in x]
    return x


def write_x(path: Path, obj) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x") as f:
        f.write(jdump(obj) + "\n")
    return path


def sha_file(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wilson(k: int, n: int, z: float = 1.959964) -> list:
    if n == 0:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    s = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * s)


def parse_seeds(text: str) -> list:
    out = []
    for item in text.split(","):
        s, b = item.split(":")
        out.append((int(s), int(b)))
    return out


def parse_curriculum(text: str) -> dict:
    cur = {}
    for part in text.split(";"):
        it, bars = part.split(":")
        lo, hi = (it.split("-") + [it])[:2] if "-" in it else (it, it)
        for i in range(int(lo), int(hi) + 1):
            cur[i] = [int(x) for x in bars.split(",")]
    return cur


# ---- configuration and teacher identity ---------------------------------------------------------------------------------
def pipeline_filter(level: str = "R6") -> SF.FilterConfig:
    return dataclasses.replace(SF.FilterConfig(), level=level, r6_target_keepout=True)


def bench_cfg(seed: int, bars: int, n: int, level: str = "R6") -> BB.BenchConfig:
    return BB.BenchConfig(num_envs=n, num_bars=bars, seed=seed, filter_cfg=pipeline_filter(level), behaviour="planner")


def teacher_cfg(policy: str) -> TE.TeacherConfig:
    if policy in ("teacher", "T", "student"):
        return TE.TeacherConfig()
    if policy in ("teacher0", "T0"):
        return dataclasses.replace(TE.TeacherConfig(), gt_target_modes=())
    raise ValueError(policy)


def teacher_identity(sha: str, tcfg: TE.TeacherConfig) -> dict:
    fcfg = pipeline_filter("R6")
    tf = SF.teacher_filter_config(fcfg)
    body = {"source_sha": sha, "teacher_cfg": dataclasses.asdict(tcfg),
            "planner_cfg": dataclasses.asdict(BB.BenchConfig().planner_cfg), "belief_provider": None,
            "pipeline_filter": dataclasses.asdict(fcfg), "teacher_filter": dataclasses.asdict(tf),
            "outcome_cfg": dataclasses.asdict(OR.OutcomeConfig())}
    canon = json.dumps(body, sort_keys=True, default=repr)
    return {"teacher_id": hashlib.sha256(canon.encode()).hexdigest(), "body": json.loads(canon),
            "label": "teacher F fixes ON" if tf.brake_model == "first_order" and tf.target_escape_priority
            else "teacher F fixes OFF"}


def check_teacher_binding(tcfg: TE.TeacherConfig) -> dict:
    """Plan 0 item 5 / 12.2: the batched teacher path carries the current teacher F and the plan's teacher flags."""
    import inspect
    tf = SF.teacher_filter_config(pipeline_filter("R6"))
    src = inspect.getsource(GP.BatchedPipeline._command)
    checks = {
        "teacher_safety_fixes_default": SF.FilterConfig().teacher_safety_fixes is True,
        "teacher_brake_first_order": tf.brake_model == "first_order",
        "teacher_target_escape_priority": tf.target_escape_priority is True,
        "teacher_level_R6_keepout": tf.level == "R6" and tf.r6_target_keepout is True,
        "student_filter_old_defaults": pipeline_filter().brake_model == "const"
        and pipeline_filter().target_escape_priority is False,
        "batched_command_uses_teacher_filter_config": "SF.teacher_filter_config(fcfg)" in src,
        "batched_teacher_is_privileged_teacher": issubclass(GP.batched_teacher_class(), TE.PrivilegedTeacher),
        "trail_follow_off": tcfg.trail_follow is False,
        "search_yaw_scan_off": tcfg.search_yaw_scan is False,
        "trailing_approach_on": tcfg.trailing_approach is True,
    }
    bad = [k for k, v in checks.items() if not v]
    if bad:
        raise RuntimeError("teacher binding check failed: %s" % bad)
    return checks


def guard_schema():
    if OB.SCHEMA_VERSION != SCHEMA or OB.ACTOR_FLAT_DIM != FLAT or DS.FLAT_N != FLAT:
        raise RuntimeError("observation schema %r / width %d, expected %s / %d"
                           % (OB.SCHEMA_VERSION, OB.ACTOR_FLAT_DIM, SCHEMA, FLAT))


def determinism():
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    # torch.use_deterministic_algorithms is NOT set: on torch 2.4.1 its deterministic index_put path rejects the
    # broadcast assignment in belief.CVTrack.reset (S0 finding 2026-12-05); the S1 repeat gate decides reproducibility.
    GP.disable_tf32()
    GP.assert_tf32_off()


def imports_inside_repo() -> dict:
    import motar_vnext
    bad, n = [], 0
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        f = str(Path(f).resolve())
        if name.startswith(("motar_vnext", "aerial_gym", "_vnext")) or "/motar_vnext/" in f:
            n += 1
            if not f.startswith(str(REPO) + "/"):
                bad.append((name, f))
    if bad:
        raise RuntimeError("modules resolved outside the source root %s: %s" % (REPO, bad[:5]))
    return {"motar_vnext": motar_vnext.__file__, "resolved_inside": n}


# ---- TensorBoard and watchdog -------------------------------------------------------------------------------------------
class TB:
    def __init__(self, root: Path, run: str):
        self.root, self.run, self.w = Path(root), run, {}

    def __call__(self, stage: str):
        if stage not in self.w:
            from torch.utils.tensorboard import SummaryWriter
            self.w[stage] = SummaryWriter(log_dir=str(self.root / self.run / stage), flush_secs=15)
        return self.w[stage]

    def scalars(self, stage: str, step: int, values: dict):
        w = self(stage)
        for k, v in values.items():
            if v is not None and isinstance(v, (int, float)) and math.isfinite(float(v)):
                w.add_scalar(k, float(v), int(step))

    def flush(self):
        for w in self.w.values():
            w.flush()

    def close(self):
        for w in self.w.values():
            w.close()


class Watchdog(threading.Thread):
    """Every `period` s: whole-GPU memory, available RAM, RSS, free disk. A breach writes RUN/ABORT_*.json and exits."""

    def __init__(self, run: Path, tb: TB, tag: str, period: float = 5.0, gpu_max_mb: float = GPU_TOTAL_MAX_MB,
                 min_avail_gib: float = 3.0, max_rss_gib: float = 15.0, min_disk_gb: float = 2.0):
        super().__init__(daemon=True)
        self.run_dir, self.tb, self.tag, self.period = Path(run), tb, tag, period
        self.lim = dict(gpu_max_mb=gpu_max_mb, min_avail_gib=min_avail_gib, max_rss_gib=max_rss_gib,
                        min_disk_gb=min_disk_gb)
        self.t0 = time.time()
        self.peak = {"gpu_used_mb": 0.0, "rss_gib": 0.0, "min_avail_gib": float("inf"), "min_disk_gb": float("inf")}
        self.stage = "host_" + tag            # its own TensorBoard writer (created only by this thread)
        self._halt = threading.Event()               # NOT _stop / run: those are threading.Thread methods

    def sample(self) -> dict:
        g = gpu_used_mb()
        av = meminfo_kib("MemAvailable") / 2 ** 20
        rs = rss_kib() / 2 ** 20
        dk = shutil.disk_usage(str(self.run_dir)).free / 1e9
        d = {"gpu_used_mb": g, "avail_gib": av, "rss_gib": rs, "disk_free_gb": dk}
        if torch.cuda.is_available():
            d["torch_alloc_mb"] = torch.cuda.memory_allocated() / 2 ** 20
            d["torch_reserved_mb"] = torch.cuda.memory_reserved() / 2 ** 20
        return d

    def run_check(self):
        d = self.sample()
        if math.isfinite(d["gpu_used_mb"]):
            self.peak["gpu_used_mb"] = max(self.peak["gpu_used_mb"], d["gpu_used_mb"])
        self.peak["rss_gib"] = max(self.peak["rss_gib"], d["rss_gib"])
        self.peak["min_avail_gib"] = min(self.peak["min_avail_gib"], d["avail_gib"])
        self.peak["min_disk_gb"] = min(self.peak["min_disk_gb"], d["disk_free_gb"])
        try:
            self.tb.scalars(self.stage, int(time.time() - self.t0), {"host/" + k: v for k, v in d.items()})
        except Exception:                                     # noqa: BLE001
            pass
        why = []
        if d["gpu_used_mb"] > self.lim["gpu_max_mb"]:
            why.append("whole-GPU memory %.0f MB > %.0f" % (d["gpu_used_mb"], self.lim["gpu_max_mb"]))
        if d["avail_gib"] < self.lim["min_avail_gib"]:
            why.append("MemAvailable %.2f GiB < %.1f" % (d["avail_gib"], self.lim["min_avail_gib"]))
        if d["rss_gib"] > self.lim["max_rss_gib"]:
            why.append("RSS %.2f GiB > %.1f" % (d["rss_gib"], self.lim["max_rss_gib"]))
        if d["disk_free_gb"] < self.lim["min_disk_gb"]:
            why.append("free disk %.2f GB < %.1f" % (d["disk_free_gb"], self.lim["min_disk_gb"]))
        return d, why

    def run(self):
        while not self._halt.wait(self.period):
            d, why = self.run_check()
            if why:
                try:
                    write_x(self.run_dir / ("ABORT_%s_%d.json" % (self.tag, int(time.time()))),
                            {"verdict": "ABORTED", "reason": why, "sample": d, "peak": self.peak, "stage": self.stage})
                    self.tb.flush()
                finally:
                    print("WATCHDOG ABORT: %s" % why, flush=True)
                    os._exit(86)

    def stop(self):
        self._halt.set()


# ---- requester, scene prefetch, collection ------------------------------------------------------------------------------
def make_requester_cls(progress=None):
    class DriverRequester(DB.BatchedImitationRequester):
        """Adds the N3 runtime guards (width, finite) and a progress callback at every flush (the existing sync)."""

        def __call__(self, step, out, pipe, sim):
            req = super().__call__(step, out, pipe, sim)
            obs = self._pending[0]
            if obs.dim() != 2 or obs.shape[1] != FLAT:
                raise RuntimeError("actor observation width %s != %d" % (tuple(obs.shape), FLAT))
            return req

        def flush(self):
            st = self._stage
            if st:
                bad = torch.zeros((), dtype=torch.long, device=self.dev)
                for s in st:                                # per step: no [K, N, 3112] temporary on the device
                    bad += (((~torch.isfinite(s["obs"])).any(-1) | (~torch.isfinite(s["action"])).any(-1))
                            & s["keep"]).sum()
                if int(bad):
                    raise RuntimeError("non-finite observation or label in %d recorded samples" % int(bad))
            super().flush()
            if progress is not None:
                progress(self)
    return DriverRequester


class Prefetcher:
    """CPU scene / target-tape preparation in one spawned process, `depth` specs ahead, in the order the caller uses."""

    def __init__(self, n: int, steps: int, tape_workers: int = 4, depth: int = 2):
        self.n, self.steps, self.tw, self.depth = n, steps, tape_workers, depth
        self.ex = cf.ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn"))
        self.futs, self.cache = {}, {}
        self.order = []
        self.done = set()

    def plan(self, keys: list):
        """keys: (seed, bars, env_offset) in the order they will be taken."""
        self.order.extend(k for k in keys if k not in self.order)

    def _submit(self, key):
        if key in self.futs or key in self.cache:
            return
        seed, bars, off = key
        cfg = bench_cfg(seed, bars, self.n)
        self.futs[key] = self.ex.submit(DB._prepare, cfg, off, self.steps, self.tw)

    def take(self, key, keep: bool = False):
        if key not in self.order:
            self.order.append(key)
        i = self.order.index(key)
        self._submit(key)
        for k in [k for k in self.order[i + 1:] if k not in self.done][:self.depth]:
            self._submit(k)
        t0 = time.time()
        if key in self.cache:
            prep = self.cache[key]
        else:
            prep = self.futs.pop(key).result()
            if keep:
                self.cache[key] = prep
        self.done.add(key)
        return prep, time.time() - t0

    def close(self, abort: bool = False):
        for f in self.futs.values():
            f.cancel()
        if abort:                                         # do not wait minutes for a scene nobody will use
            for p in list(getattr(self.ex, "_processes", {}).values()):
                p.terminate()
            self.ex.shutdown(wait=False)
        else:
            self.ex.shutdown(wait=True)


def buffer_digest(buf: DS.RingBuffer, start_total: int, n: int) -> str:
    """SHA-256 over the samples added since total_added == start_total, in storage order (replay check)."""
    if n == 0:
        return hashlib.sha256(b"").hexdigest()
    start = start_total % buf.capacity
    idx = (start + torch.arange(min(n, buf.capacity))) % buf.capacity
    h = hashlib.sha256()
    for k in ("obs_map_bits", "obs_belief", "obs_vec", "action", "episode", "step", "env", "mode", "weight", "override",
              "priv", "executed_teacher", "iteration"):
        h.update(buf.data[k][idx].contiguous().numpy().tobytes())
    return h.hexdigest()


def outcome_table(res: dict) -> dict:
    oc = res["outcome"]
    rf = oc == BBB.ROUTE_FAIL
    valid = ~rf
    n = int(valid.sum())
    t = {"n": n, "route_fail_excluded": int(rf.sum()), "running": int((oc == -1).sum())}
    for i, name in enumerate(OUTCOMES):
        k = int((oc[valid] == i).sum())
        t[name] = k
        t[name + "_rate"] = k / n if n else None
        t[name + "_wilson95"] = wilson(k, n)
    sh = res["share_steps"][valid].sum().item()
    t["interv_steps_sum"], t["share_steps_sum"] = int(res["interv_steps"][valid].sum()), int(sh)
    t["intervention_share"] = res["interv_steps"][valid].sum().item() / sh if sh else None
    per = res["interv_steps"][valid].float() / res["share_steps"][valid].float().clamp(min=1)
    t["intervention_share_episode_mean"] = float(per.mean()) if n else None
    pf = res["pre_final_steps"][valid].sum().item()
    t["pre_final_intervention_share"] = res["pre_final_interv_steps"][valid].sum().item() / pf if pf else None
    t["intervention_mps_mean"] = float(res["intervention_mean"][valid].mean()) if n else None
    t["ever_final"] = int(torch.isfinite(res["t_first_final"][valid]).sum())
    t["ever_detected"] = int(torch.isfinite(res["t_first_det"][valid]).sum())
    t["end_mode"] = {PA.MODE_NAMES[m] if m >= 0 else "none": int((res["end_mode"][valid] == m).sum())
                     for m in range(-1, PA.NUM_MODES)}
    try:
        t["contacts"] = OR.summarise_contacts({k: v[valid] if isinstance(v, torch.Tensor) and v.shape[:1] == oc.shape
                                               else v for k, v in res.items()})
    except Exception as e:                                    # noqa: BLE001
        t["contacts"] = {"error": repr(e)}
    return t


def per_env(res: dict, gids: list) -> dict:
    keys = ("outcome", "t_end", "t_first_det", "t_first_final", "end_mode", "interv_steps", "share_steps",
            "scan_steps", "alive_steps", "min_clear", "min_tdist", "route_failed", "latched_steps")
    d = {k: res[k].tolist() for k in keys if k in res}
    d["gid"] = gids
    d["scene_digest"] = res.get("scene_digest")
    return d


class Collector:
    """One batch at a time on the device, through DB.BatchedImitationRequester (via DriverRequester)."""

    def __init__(self, n: int, steps: int, device, tb: TB, prefetch: Prefetcher, flush_every: int = 50):
        self.n, self.steps, self.dev, self.tb, self.pf = n, steps, torch.device(device), tb, prefetch
        self.flush_every = flush_every
        self.global_batches = 0

    def batch(self, stage: str, seed: int, bars: int, *, buf=None, student=None, beta=1.0, iteration=0,
              tcfg=TE.TeacherConfig(), stride=1, level="R6", env_offset=0, keep_prep=False, tb_step=0) -> tuple:
        guard_schema()
        GP.assert_tf32_off()
        if level in SF.GT_LEVELS or level == "R6_ORACLE_L":
            raise ValueError("imitation collection / evaluation requires measured execution, not an oracle filter")
        cfg = bench_cfg(seed, bars, self.n, level)
        prep, wait_s = self.pf.take((seed, bars, env_offset), keep=keep_prep)
        t0 = time.time()
        tb, n = self.tb, self.n
        start_total = buf.total_added if buf is not None else 0

        def progress(req):
            el = max(1e-6, time.time() - t0)
            tb.scalars(stage, tb_step + req.steps, {
                "collect/env_steps_per_s": n * req.steps / el, "collect/batch_step": req.steps,
                "collect/buffer_size": len(buf) if buf is not None else 0,
                "collect/torch_reserved_mb": torch.cuda.memory_reserved() / 2 ** 20 if self.dev.type == "cuda" else 0})
        gids = torch.arange(env_offset, env_offset + n, device=self.dev)
        req = make_requester_cls(progress)(buf, device=self.dev, env_gids=gids, student=student, beta=beta,
                                           iteration=iteration, seed=seed, teacher_cfg=tcfg,
                                           flush_every=self.flush_every, record_stride=stride)
        if self.dev.type == "cuda":
            torch.cuda.reset_peak_memory_stats()
        res = BBB.run_batch_batched(cfg, device=self.dev, rng="counter", env_offset=env_offset, max_steps=self.steps,
                                    requester_hook=req, sync_every=50, route_fail="exclude", prepared=prep)
        req.flush()
        if req.teacher is not None and bool(req.teacher.overflow.any()):
            raise RuntimeError("teacher GT occupancy overflow (kmax)")
        wall = time.time() - t0
        summ = req.summary()
        table = outcome_table(res)
        if table["route_fail_excluded"] > 0.02 * n:
            raise RuntimeError("ROUTE_FAIL excluded in %d of %d envs (> 2 %%)" % (table["route_fail_excluded"], n))
        added = (buf.total_added - start_total) if buf is not None else 0
        rec = {"stage": stage, "seed": seed, "bars": bars, "n": n, "env_offset": env_offset, "beta": beta,
               "iteration": iteration, "stride": stride, "filter_level": level,
               "gt_target_modes": list(tcfg.gt_target_modes), "prep_wait_s": round(wait_s, 1),
               "loop_s": round(res["wall_s"], 1), "wall_s": round(wall, 1), "bench_steps": res["steps"],
               "env_steps_per_s": n * res["steps"] / max(1e-6, res["wall_s"]),
               "samples_recorded": added, "alive_labelled_steps": summ["samples"],
               "teacher_exec_share": summ["teacher_exec_share"], "onpolicy_mse": summ["onpolicy_mse"],
               "onpolicy_sq_err_sum": req.sq_err_sum.tolist(), "onpolicy_n": int(req.sq_err_n),
               "onpolicy_mse_axis": summ["onpolicy_mse_axis"], "mode_counts": summ["mode_counts"],
               "priv_counts": summ["priv_counts"], "outcomes": table,
               "peak_alloc_mb": torch.cuda.max_memory_allocated() / 2 ** 20 if self.dev.type == "cuda" else None,
               "peak_reserved_mb": torch.cuda.max_memory_reserved() / 2 ** 20 if self.dev.type == "cuda" else None,
               "digest": buffer_digest(buf, start_total, added) if buf is not None else None,
               "outcome_digest": hashlib.sha256(res["outcome"].numpy().tobytes() + res["t_end"].numpy().tobytes())
               .hexdigest(), "evicted_total": max(0, buf.total_added - buf.capacity) if buf is not None else 0}
        self.global_batches += 1
        tb.scalars(stage, tb_step + res["steps"], {"collect/batch_env_steps_per_s": rec["env_steps_per_s"],
                                                   "collect/peak_reserved_mb": rec["peak_reserved_mb"],
                                                   "collect/prep_wait_s": wait_s})
        tb.flush()
        print(json.dumps({"stage": stage, "seed": seed, "bars": bars, "beta": beta, "loop_s": rec["loop_s"],
                          "samples": added, "success": table["success"], "crash": table["crash"],
                          "target_collision": table["target_collision"], "n": table["n"]}), flush=True)
        return rec, res


# ---- BC ---------------------------------------------------------------------------------------------------------------
class Densities:
    def __init__(self, seed_bars: dict):
        self.seed_bars = dict(seed_bars)

    def of(self, buf, idx) -> torch.Tensor:
        seeds = buf.data["episode"][idx] // DB.EPISODE_STRIDE
        out = torch.full_like(seeds, -1)
        for s, b in self.seed_bars.items():
            out[seeds == s] = b
        return out


def label_stats(buf, idx):
    a, w = buf.data["action"][idx], buf.data["weight"][idx]
    return a, w


def const_of(buf, idx) -> torch.Tensor:
    a, w = label_stats(buf, idx)
    return (a * w[:, None]).sum(0) / w.sum().clamp(min=1e-9)


def wmse(p, t, w, aw=BC.BCConfig.axis_weights) -> float:
    if p.shape[0] == 0 or float(w.sum()) <= 0:
        return float("nan")
    return float(BC.weighted_mse(p, t, w, aw))


@torch.no_grad()
def predict(model, buf, idx, device, chunk=4096) -> torch.Tensor:
    model.eval()
    out = []
    for s in range(0, idx.numel(), chunk):
        obs = buf.obs(idx[s:s + chunk]).to(device)
        out.append(ST.deterministic_action(model, obs).cpu())
    return torch.cat(out) if out else torch.zeros(0, 4)


def evaluate(model, buf, idx, device, dens: Densities, consts: dict) -> dict:
    """Weighted MSE on idx: total, per density, per mode, per axis; constant baselines (global, density-own,
    mode-own: the mean label of that subset on the TRAINING split, passed in consts)."""
    p = predict(model, buf, idx, device)
    t, w = buf.data["action"][idx], buf.data["weight"][idx]
    m = buf.data["mode"][idx].long()
    d = dens.of(buf, idx)
    g = consts["global"]
    out = {"n": int((w > 0).sum()), "mse": wmse(p, t, w), "const_mse": wmse(g.expand_as(t), t, w),
           "mse_axis": (((p - t) ** 2 * w[:, None]).sum(0) / w.sum().clamp(min=1e-9)).tolist(),
           "per_density": {}, "per_mode": {}}
    for b in sorted(set(dens.seed_bars.values())):
        s = d == b
        if bool((s & (w > 0)).any()):
            c = consts["density"].get(b, g)
            out["per_density"][str(b)] = {"n": int((s & (w > 0)).sum()), "mse": wmse(p[s], t[s], w[s]),
                                          "const_mse": wmse(c.expand_as(t[s]), t[s], w[s]),
                                          "global_const_mse": wmse(g.expand_as(t[s]), t[s], w[s])}
    for k, name in enumerate(PA.MODE_NAMES):
        s = (m == k)
        if bool((s & (w > 0)).any()):
            c = consts["mode"].get(name, g)
            out["per_mode"][name] = {"n": int((s & (w > 0)).sum()), "mse": wmse(p[s], t[s], w[s]),
                                     "const_mse": wmse(c.expand_as(t[s]), t[s], w[s]),
                                     "global_const_mse": wmse(g.expand_as(t[s]), t[s], w[s])}
    return out


def train_consts(buf, train_idx, dens: Densities) -> dict:
    w = buf.data["weight"][train_idx]
    tr = train_idx[w > 0]
    m = buf.data["mode"][tr].long()
    d = dens.of(buf, tr)
    c = {"global": const_of(buf, tr), "mode": {}, "density": {}}
    for k, name in enumerate(PA.MODE_NAMES):
        if bool((m == k).any()):
            c["mode"][name] = const_of(buf, tr[m == k])
    for b in sorted(set(dens.seed_bars.values())):
        if bool((d == b).any()):
            c["density"][b] = const_of(buf, tr[d == b])
    return c


class Fitter:
    """Weighted-MSE BC with the latent margin (imitation/bc.py loss), student and batches on the device, Adam over the
    actor parameters, CPU generator for the batch draw. label_src (optional) maps a storage index to the storage index
    whose label is used (shuffled-label control)."""

    def __init__(self, model, buf, cfg: BC.BCConfig, device, label_src=None):
        self.model, self.buf, self.cfg, self.dev = model, buf, cfg, torch.device(device)
        model.to(self.dev)
        self.params = BC._trainable(model)
        self.opt = torch.optim.Adam(self.params, lr=cfg.lr, weight_decay=cfg.weight_decay)
        self.g = torch.Generator()
        self.g.manual_seed(int(cfg.seed) + 31_000_003)
        self.label_src = label_src
        self.steps = 0

    def fit_norm(self, train_idx, chunk=2048):
        return ST.fit_obs_norm(self.model, (self.buf.obs(train_idx[s:s + chunk]).to(self.dev)
                                            for s in range(0, train_idx.numel(), chunk)))

    def step(self, usable):
        cfg = self.cfg
        b = usable[torch.randint(usable.numel(), (min(cfg.batch_size, usable.numel()),), generator=self.g)]
        obs = self.buf.obs(b).to(self.dev, non_blocking=True)
        lab_idx = b if self.label_src is None else self.label_src[b]
        act = self.buf.data["action"][lab_idx].to(self.dev)
        w = self.buf.data["weight"][b].to(self.dev)
        self.model.eval()                                 # frozen input statistics
        mu = ST.latent_mu(self.model, obs)
        loss = DB.weighted_mse(torch.tanh(mu), act, w, cfg.axis_weights)
        margin = (mu.abs() - cfg.latent_margin).clamp(min=0.0).pow(2).sum(-1).mean()
        total = loss + cfg.latent_margin_coef * margin
        self.opt.zero_grad(set_to_none=True)
        total.backward()
        torch.nn.utils.clip_grad_norm_(self.params, cfg.grad_clip)
        self.opt.step()
        self.steps += 1
        return loss.detach(), margin.detach()


def run_fit(tag, model, buf, train_idx, val_idx, device, dens, consts, cfg: BC.BCConfig, tb: TB, stage: str,
            steps: int, eval_every: int, label_src=None, keep_best=True, ref_lines: dict | None = None,
            fit_norm=True, tb_step0=0) -> dict:
    fit = Fitter(model, buf, cfg, device, label_src)
    norm = fit.fit_norm(train_idx) if fit_norm else None
    usable = train_idx[buf.data["weight"][train_idx] > 0]
    if usable.numel() == 0:
        raise ValueError("no training sample with weight > 0")
    hist, best, best_sd, t0 = [], None, None, time.time()
    pend = []
    for it in range(steps):
        l_, m_ = fit.step(usable)
        pend.append((l_, m_))
        last = it == steps - 1
        if it % 100 == 0 or last:
            ls = torch.stack([p[0] for p in pend]).mean().item()
            ms = torch.stack([p[1] for p in pend]).mean().item()
            pend = []
            tb.scalars(stage, tb_step0 + it, {"train/loss": ls, "train/latent_margin": ms, "train/lr": cfg.lr,
                                             "train/steps_per_s": (it + 1) / max(1e-6, time.time() - t0)})
        if it % eval_every == 0 or last:
            ev = evaluate(model, buf, val_idx, device, dens, consts)
            row = {"step": it + 1, "val_mse": ev["mse"], "val_const_mse": ev["const_mse"],
                   "per_density": {k: v["mse"] for k, v in ev["per_density"].items()},
                   "per_mode": {k: v["mse"] for k, v in ev["per_mode"].items()}, "wall_s": time.time() - t0}
            hist.append(row)
            sc = {"val/mse": ev["mse"], "ref/const_mse": ev["const_mse"]}
            for k, v in ev["per_density"].items():
                sc["val/mse_bars%s" % k] = v["mse"]
                sc["ref/const_mse_bars%s" % k] = v["const_mse"]
            for k in GATED_MODES:
                if k in ev["per_mode"]:
                    sc["val/mse_%s" % k] = ev["per_mode"][k]["mse"]
                    sc["ref/const_mse_%s" % k] = ev["per_mode"][k]["const_mse"]
            for k, v in (ref_lines or {}).items():
                sc["ref/" + k] = v
            tb.scalars(stage, tb_step0 + it, sc)
            tb.flush()
            if keep_best and (best is None or ev["mse"] < best["val_mse"]):
                best = dict(row)
                best_sd = {k: v.detach().clone() for k, v in model.state_dict().items()}
            print(json.dumps({"fit": tag, "step": it + 1, "val_mse": round(ev["mse"], 5),
                              "const": round(ev["const_mse"], 5)}), flush=True)
    if keep_best and best_sd is not None:
        model.load_state_dict(best_sd)
    return {"tag": tag, "steps": steps, "norm": norm, "history": hist, "best": best,
            "train_samples": int(usable.numel()), "wall_s": time.time() - t0,
            "steps_per_s": steps / max(1e-6, time.time() - t0)}


def new_model(seed: int = 0):
    m = ST.build_actor_model(seed=seed)
    determinism()                                         # TF32 off AFTER the rl_games import
    return m


def save_ckpt(model, path: Path, meta: dict) -> dict:
    m = ST.save_checkpoint(model, str(path), meta)
    return {"path": str(path), "sha256": sha_file(path), "model_sha256": m["model_sha256"]}


def load_ckpt(path: Path, device) -> torch.nn.Module:
    ck = torch.load(str(path), map_location="cpu")
    model = new_model(0)
    model.load_state_dict(ck["model"], strict=True)
    return model.to(device)


# ---- receipts -----------------------------------------------------------------------------------------------------------
class Receipt:
    def __init__(self, run: Path, step: str, args):
        self.run, self.step = Path(run), step
        self.path = self.run / (step + ".json")
        if self.path.exists():
            raise FileExistsError(self.path)
        self.t0 = time.time()
        self.k0 = kernel_faults()
        self.rec = {"step": step, "argv": sys.argv, "args": vars(args), "source": source_state(), "env": env_info(),
                    "kernel_faults_before": self.k0, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "usage": "USAGE_UNKNOWN", "scope": "DEV"}

    def finish(self, **kw):
        self.rec.update(kw)
        self.rec["kernel_faults_after"] = kernel_faults()
        self.rec["host_valid"] = self.rec["kernel_faults_after"] == self.k0 and self.k0 >= 0
        self.rec["wall_s"] = round(time.time() - self.t0, 1)
        self.rec["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        write_x(self.path, self.rec)
        return self.rec


def require_source(args):
    st = source_state()
    if not st["clean"] and not args.allow_dirty:
        raise RuntimeError("source tree %s is not clean (commit / pin before a run)" % REPO)
    return st


# ---- subcommands ------------------------------------------------------------------------------------------------------
def cmd_preflight(args):
    run = Path(args.out)
    run.mkdir(parents=True, exist_ok=True)
    rc = Receipt(run, "preflight", args)
    st = require_source(args)
    guard_schema()
    m = new_model(0)
    nparam = sum(p.numel() for p in m.parameters())
    procs = nvsmi("pid,used_memory", "compute-apps")
    avail = meminfo_kib("MemAvailable") / 2 ** 20
    disk = shutil.disk_usage(str(run)).free / 1e9
    imp = imports_inside_repo()
    ids = {}
    for pol in ("T", "T0"):
        tc = teacher_cfg(pol)
        chk = check_teacher_binding(tc)
        ident = teacher_identity(st["sha"], tc)
        write_x(run / ("teacher_%s.json" % pol), dict(ident, binding_checks=chk, policy=pol))
        ids[pol] = ident["teacher_id"]
    checks = {"schema": OB.SCHEMA_VERSION == SCHEMA and OB.ACTOR_FLAT_DIM == FLAT,
              "tf32_off": not torch.backends.cuda.matmul.allow_tf32 and not torch.backends.cudnn.allow_tf32,
              "cuda": torch.cuda.is_available(), "gpu_procs_le_3": len(procs) <= 3,
              "gpu_used_le_5200": gpu_used_mb() <= 5200, "ram_avail_ge_min": avail >= args.min_free_ram_gib,
              "disk_ge_min": disk >= args.min_free_disk_gb, "kernel_count_read": rc.k0 >= 0,
              "student_params_445657": nparam == 445657}
    ok = all(checks.values())
    rc.finish(verdict="PASS" if ok else "FAIL", checks=checks, gpu_procs=procs, avail_gib=avail, disk_free_gb=disk,
              imports=imp, teacher_ids=ids, student_params=nparam)
    print(json.dumps({"preflight": "PASS" if ok else "FAIL", "checks": checks}), flush=True)
    return 0 if ok else 2


def _setup(args, step):
    run = Path(args.out if step != "eval" else Path(args.out).parent)
    run.mkdir(parents=True, exist_ok=True)
    st = require_source(args)
    guard_schema()
    determinism()
    torch.set_num_threads(max(1, int(args.threads)))
    tb = TB(Path(args.tb_root), run.name)
    return run, st, tb


def cmd_calib(args):
    run, st, tb = _setup(args, "calib")
    rc = Receipt(run, args.tag, args)
    wd = Watchdog(run, tb, args.tag)
    wd.start()
    dev = torch.device(args.device)
    tc = teacher_cfg("T")
    pol = None
    if args.beta < 1.0:                                   # mixed student / teacher repeat (untrained student, seed 3)
        pol = ST.StudentPolicy(new_model(3).to(dev))
    pf = Prefetcher(args.n, args.steps, args.tape_workers)
    col = Collector(args.n, args.steps, dev, tb, pf)
    seeds = [args.seed] * args.repeat + ([args.neg_seed] if args.neg_seed else [])
    pf.plan([(s, args.bars, 0) for s in seeds])
    runs = []
    try:
        for r, s in enumerate(seeds):
            buf = DS.RingBuffer(args.n * args.steps + 16)
            rec, res = col.batch(args.tag, s, args.bars, buf=buf, tcfg=tc, keep_prep=False, tb_step=r * args.steps,
                                 student=pol, beta=args.beta, iteration=1 if pol is not None else 0)
            idx = buf.indices()
            rec["obs_digests"] = hashlib.sha256("".join(DS.obs_digest(buf.obs(idx))).encode()).hexdigest()
            rec["per_env_outcome"] = res["outcome"].tolist()
            rec["decisions_digest"] = hashlib.sha256(buf.data["action"][idx].numpy().tobytes()).hexdigest()
            runs.append(rec)
    except BaseException as e:
        rc.finish(verdict="ERROR", error=repr(e), watchdog_peak=wd.peak)
        pf.close(abort=True)
        wd.stop()
        raise
    pf.close()
    wd.stop()
    a, b = runs[0], runs[1]
    same = lambda x, y: all(x[k] == y[k] for k in ("digest", "obs_digests", "outcome_digest", "per_env_outcome"))  # noqa: E731
    repeat_identical = all(same(runs[0], r) for r in runs[1:args.repeat])
    neg_differs = (not same(a, runs[-1])) if args.neg_seed else None
    ok = repeat_identical and (neg_differs is not False)
    tb.scalars(args.tag, 0, {"calib/repeat_identical": float(repeat_identical),
                            "calib/neg_differs": float(bool(neg_differs))})
    tb.close()
    rc.finish(verdict="PASS" if ok else "FAIL_PAIRING_NOT_SUPPORTED", repeat_identical=repeat_identical,
              neg_control_differs=neg_differs, runs=runs, watchdog_peak=wd.peak,
              teacher_id=teacher_identity(st["sha"], tc)["teacher_id"])
    print(json.dumps({"calib": ok, "repeat_identical": repeat_identical, "neg_differs": neg_differs}), flush=True)
    return 0 if ok else 2


def run_eval_arm(col: Collector, tag: str, policy: str, seeds: list, *, model=None, level="R6", probe_buf=None,
                 tb_stage=None, keep_prep=True, label_teacher=None) -> dict:
    """label_teacher: the labelling teacher of a student arm ('T' or 'T0', the D2 choice); teacher arms use their own."""
    if policy == "student":
        if label_teacher not in ("T", "T0"):
            raise ValueError("a student arm needs label_teacher T or T0 (D2)")
        tc = teacher_cfg(label_teacher)
    else:
        tc = teacher_cfg(policy)
    student = None
    beta = 1.0
    if policy == "student":
        if model is None:
            raise ValueError("student arm needs a model")
        student = ST.StudentPolicy(model)
        beta = 0.0
    out = {"tag": tag, "policy": policy, "filter_level": level, "per_density": {}, "per_env": {}, "batches": [],
           "label_teacher": label_teacher if policy == "student" else policy}
    for i, (seed, bars) in enumerate(seeds):
        rec, res = col.batch(tb_stage or tag, seed, bars, buf=probe_buf, student=student, beta=beta, tcfg=tc,
                             stride=PROBE_STRIDE, level=level, keep_prep=keep_prep, tb_step=i * 1000)
        out["batches"].append(rec)
        out["per_density"][str(bars)] = dict(rec["outcomes"], seed=seed, onpolicy_mse=rec["onpolicy_mse"],
                                             onpolicy_mse_axis=rec["onpolicy_mse_axis"],
                                             mode_counts=rec["mode_counts"])
        out["per_env"][str(bars)] = per_env(res, list(range(col.n)))
        t = rec["outcomes"]
        col.tb.scalars(tb_stage or tag, i, {"eval/success_rate_bars%d" % bars: t["success_rate"],
                                            "eval/crash_rate_bars%d" % bars: t["crash_rate"],
                                            "eval/target_collision_rate_bars%d" % bars: t["target_collision_rate"],
                                            "eval/intervention_share_bars%d" % bars: t["intervention_share"],
                                            "eval/onpolicy_mse_bars%d" % bars: rec["onpolicy_mse"]})
        col.tb.flush()
    return out


def cmd_eval(args):
    run, st, tb = _setup(args, "eval")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=False)
    tag = out_dir.name
    rc = Receipt(out_dir, "eval", args)
    wd = Watchdog(run, tb, tag)
    wd.start()
    dev = torch.device(args.device)
    seeds = parse_seeds(args.seeds)
    pf = Prefetcher(args.n, args.steps, args.tape_workers)
    pf.plan([(s, b, 0) for s, b in seeds])
    col = Collector(args.n, args.steps, dev, tb, pf)
    label_t = None
    if args.policy == "student":
        label_t = args.teacher or json.loads((run / "D2.json").read_text())["chosen"]
    model = load_ckpt(Path(args.ckpt), dev) if args.policy == "student" else None
    probe = DS.RingBuffer(args.n * len(seeds) * (args.steps // PROBE_STRIDE + 1)) if args.record_probe else None
    try:
        ev = run_eval_arm(col, tag, args.policy, seeds, model=model, level=args.filter_level, probe_buf=probe,
                          label_teacher=label_t)
    except BaseException as e:
        rc.finish(verdict="ERROR", error=repr(e), watchdog_peak=wd.peak)
        pf.close(abort=True)
        wd.stop()
        raise
    pf.close()
    wd.stop()
    probe_rec = None
    if probe is not None:
        probe_rec = probe.save_shard(str(out_dir / "probe.npz"), max_bytes=200 * 2 ** 20,
                                     extra={"policy": args.policy, "seeds": args.seeds, "stride": PROBE_STRIDE})
        probe_rec["sha256"] = sha_file(out_dir / "probe.npz")
    tc = teacher_cfg(label_t or args.policy)
    tb.close()
    rc.finish(verdict="DONE", eval=ev, probe=probe_rec, watchdog_peak=wd.peak,
              teacher_id=teacher_identity(st["sha"], tc)["teacher_id"],
              ckpt=None if not args.ckpt else {"path": args.ckpt, "sha256": sha_file(args.ckpt)})
    return 0


def cmd_decide_teacher(args):
    run = Path(args.run)
    jt = json.loads((run / "eval_T" / "eval.json").read_text())
    jt0 = json.loads((run / "eval_T0" / "eval.json").read_text())
    for j in (jt, jt0):
        if j.get("verdict", "DONE") != "DONE" or j.get("host_valid") is False:
            raise RuntimeError("an eval arm is not DONE or not host-valid")
    if jt.get("source", {}).get("sha") != jt0.get("source", {}).get("sha"):
        raise RuntimeError("eval_T and eval_T0 ran on different source SHAs")
    T, T0 = jt["eval"], jt0["eval"]
    rows, choose_t0 = {}, True
    for bars in T["per_env"]:
        pt = pair(T["per_env"][bars], T0["per_env"][bars])
        d = pt["rate_b"] - pt["rate_a"]
        p = mcnemar_exact(pt["only_a"], pt["only_b"])
        ok = abs(d) <= 0.05 and p >= 0.05
        rows[bars] = {"success_T": pt["rate_a"], "success_T0": pt["rate_b"], "delta_T0_minus_T": d,
                      "only_T": pt["only_a"], "only_T0": pt["only_b"], "n_pairs": pt["n"], "mcnemar_p": p,
                      "within_rule": ok}
        choose_t0 &= ok
    rec = {"rule": "T0 iff |delta| <= 5 pp and exact McNemar p >= 0.05 at both densities (plan 12.4)",
           "per_density": rows, "chosen": "T0" if choose_t0 else "T"}
    write_x(run / "D2.json", rec)
    print(jdump(rec))
    return 0


def pair(a: dict, b: dict) -> dict:
    """Paired success by gid; both arms must exclude the same ROUTE_FAIL gids."""
    oa, ob = a["outcome"], b["outcome"]
    if a["gid"] != b["gid"]:
        raise RuntimeError("gid lists differ")
    if a.get("scene_digest") and b.get("scene_digest") and a["scene_digest"] != b["scene_digest"]:
        raise RuntimeError("scene digests differ between paired arms")
    rfa = [g for g, o in zip(a["gid"], oa) if o == BBB.ROUTE_FAIL]
    rfb = [g for g, o in zip(b["gid"], ob) if o == BBB.ROUTE_FAIL]
    if rfa != rfb:
        raise RuntimeError("ROUTE_FAIL gid sets differ between paired arms: %s vs %s" % (rfa, rfb))
    S = OUTCOMES.index("success")
    keep = [i for i, o in enumerate(oa) if o != BBB.ROUTE_FAIL]
    sa = np.array([oa[i] == S for i in keep])
    sb = np.array([ob[i] == S for i in keep])
    n = len(keep)
    return {"n": n, "rate_a": float(sa.mean()) if n else None, "rate_b": float(sb.mean()) if n else None,
            "only_a": int((sa & ~sb).sum()), "only_b": int((~sa & sb).sum()), "sa": sa, "sb": sb}


def retention(pt: dict, reps: int = 10000, seed: int = 20261205) -> dict:
    sa, sb = pt["sa"], pt["sb"]
    n = len(sa)
    if n == 0 or sa.sum() == 0:
        return {"ratio": None, "ci95": [None, None]}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(reps, n))
    ta, tb_ = sa[idx].sum(1), sb[idx].sum(1)
    r = np.where(ta > 0, tb_ / np.maximum(ta, 1), np.nan)
    return {"ratio": float(sb.sum() / sa.sum()), "ci95": [float(np.nanpercentile(r, 2.5)),
                                                         float(np.nanpercentile(r, 97.5))], "reps": reps,
            "bootstrap_seed": seed}


# ---- train: S1 data, S3 BC, G-BC, S4, S5, S6 -----------------------------------------------------------------------------
def gbc_gate(main_val: dict, shuffled_val: dict | None, untrained_val: dict) -> dict:
    c = {}
    for b, v in main_val["per_density"].items():
        c["val_mse_le_half_const_bars%s" % b] = v["mse"] <= 0.5 * v["const_mse"]
    for k in GATED_MODES:
        v = main_val["per_mode"].get(k)
        c["mode_%s_below_mode_const" % k] = bool(v) and v["mse"] < v["const_mse"]
    if shuffled_val is not None:
        c["shuffled_ge_0p9_const"] = shuffled_val["mse"] >= 0.9 * main_val["const_mse"]
    else:
        c["shuffled_ge_0p9_const"] = False
    c["untrained_above_bc"] = untrained_val["mse"] > main_val["mse"]
    return {"checks": c, "pass": all(c.values())}


def capacity_rule(args) -> dict:
    avail = meminfo_kib("MemAvailable") * 1024
    by_ram = int((avail - 12 * 2 ** 30) // BYTES_PER_SAMPLE)
    cap = min(int(args.capacity_max), 1_600_000, by_ram)
    if args.capacity:
        cap = min(cap, int(args.capacity))
    if cap < 10_000:
        raise RuntimeError("RAM budget gives only %d samples" % cap)
    return {"capacity": cap, "avail_bytes_at_start": avail, "by_ram": by_ram, "bytes": cap * BYTES_PER_SAMPLE}


def cmd_train(args):
    run, st, tb = _setup(args, "train")
    resume = bool(args.resume)
    rc = Receipt(run, "train" if not resume else "train_resume_%d" % int(time.time()), args)
    dev = torch.device(args.device)
    if args.teacher:
        d2 = {"chosen": args.teacher, "override": "--teacher (smoke only)"}
    elif (run / "D2.json").exists():
        d2 = json.loads((run / "D2.json").read_text())
    else:
        raise RuntimeError("RUN/D2.json missing: run decide-teacher first (plan 12.4)")
    if resume and not (run / "bc.json").exists():
        raise RuntimeError("--resume needs RUN/bc.json (a crash before it: start a new run directory)")
    teacher_pol = d2["chosen"]
    tc = teacher_cfg(teacher_pol)
    check_teacher_binding(tc)
    ident = teacher_identity(st["sha"], tc)
    tfile = run / ("teacher_%s.json" % teacher_pol)
    if tfile.exists() and json.loads(tfile.read_text())["teacher_id"] != ident["teacher_id"]:
        raise RuntimeError("teacher_id mismatch with %s (one run, one teacher)" % tfile)
    cap = capacity_rule(args)
    wd = Watchdog(run, tb, "train")
    wd.start()
    buf = DS.RingBuffer(cap["capacity"])
    bc_seeds = parse_seeds(args.seeds)
    eval_seeds = parse_seeds(EVAL_SEEDS)
    cur = parse_curriculum(args.curriculum)
    seed_bars = dict(bc_seeds)
    for i, bars in cur.items():
        for j, b in enumerate(bars):
            seed_bars[args.seed_base + 10 * i + j + 1] = b
    dens = Densities(seed_bars)
    pf = Prefetcher(args.n, args.steps, args.tape_workers)
    order = [(s, b, 0) for s, b in bc_seeds]
    if args.then_eval:
        order += [(s, b, 0) for s, b in eval_seeds]
    for i in range(1, args.iters + 1):
        order += [(args.seed_base + 10 * i + j + 1, b, 0) for j, b in enumerate(cur[i])]
    pf.plan(order)
    col = Collector(args.n, args.steps, dev, tb, pf)
    state = {"teacher": teacher_pol, "teacher_id": ident["teacher_id"], "capacity": cap, "stages": {}}
    prev = {}
    if resume:
        prev = {k: json.loads((run / (k + ".json")).read_text()) for k in ("bc", "dagger_progress")
                if (run / (k + ".json")).exists()}
    try:
        # ---- S1 data ----
        bc_batches = []
        for k, (s, b) in enumerate(bc_seeds):
            rec, _ = col.batch("bc", s, b, buf=buf, beta=1.0, iteration=0, tcfg=tc, stride=args.stride,
                               tb_step=k * args.steps)
            bc_batches.append(rec)
            if resume and "bc" in prev:
                want = prev["bc"]["batches"][k]["digest"]
                if rec["digest"] != want:
                    raise RuntimeError("replay digest mismatch at BC batch %d" % k)
        n_bc = len(buf)
        spe = n_bc / max(1, sum(r["outcomes"]["n"] for r in bc_batches))
        # ---- S3 BC + controls ----
        train_idx, val_idx = buf.split_by_episode(0.2)
        consts = train_consts(buf, train_idx, dens)
        bcc = BC.BCConfig(lr=3e-4, batch_size=args.batch, steps=args.bc_steps, eval_every=args.eval_every, seed=0)
        probe = None
        probe_path = run / ("eval_%s" % teacher_pol) / "probe.npz"
        if probe_path.exists():
            probe = DS.load_shard(str(probe_path))
        if resume:                                         # replayed buffer; the BC student is the saved one
            model = load_ckpt(run / "bc_best.pth", dev)
            gate = prev["bc"]["G_BC"]
            ck = prev["bc"]["ckpt"]
            bc_rec = None
        else:
            model = new_model(0).to(dev)
            untrained = new_model(0).to(dev)
            Fitter(untrained, buf, bcc, dev).fit_norm(train_idx)
            unt_val = evaluate(untrained, buf, val_idx, dev, dens, consts)
            del untrained
            ctrl, shuffled_val = {}, None
            ref = {"untrained_mse": unt_val["mse"]}
            for c in [x for x in args.controls.split(",") if x]:
                cm = new_model(0).to(dev)
                if c == "shuffled":
                    usable = train_idx[buf.data["weight"][train_idx] > 0]
                    g = torch.Generator().manual_seed(7)
                    src = torch.arange(buf.capacity)
                    src[usable] = usable[torch.randperm(usable.numel(), generator=g)]
                    r = run_fit("shuffled", cm, buf, train_idx, val_idx, dev, dens, consts, bcc, tb, "bc_ctrl_shuffled",
                                args.bc_steps, args.eval_every, label_src=src, keep_best=False)
                    shuffled_val = evaluate(cm, buf, val_idx, dev, dens, consts)
                    r["final_val"] = shuffled_val
                    ref["shuffled_mse"] = shuffled_val["mse"]
                elif c in ("quarter", "half"):
                    frac = 0.25 if c == "quarter" else 0.5
                    ep = buf.data["episode"][train_idx]
                    h = torch.tensor([int(hashlib.sha256(("sub:%d" % e).encode()).hexdigest()[:8], 16) % 1000
                                      for e in ep.tolist()])
                    sub = train_idx[h < int(frac * 1000)]
                    r = run_fit(c, cm, buf, sub, val_idx, dev, dens, consts, bcc, tb, "bc_ctrl_" + c, args.bc_steps,
                                args.eval_every, keep_best=True)
                    r["final_val"] = evaluate(cm, buf, val_idx, dev, dens, consts)
                else:
                    raise ValueError("unknown control %r" % c)
                ctrl[c] = r
                del cm
            main = run_fit("bc", model, buf, train_idx, val_idx, dev, dens, consts, bcc, tb, "bc", args.bc_steps,
                           args.eval_every, keep_best=True, ref_lines=ref)
            main_val = evaluate(model, buf, val_idx, dev, dens, consts)
            probe_val = None
            if probe is not None:
                pi = probe.indices()
                pdens = Densities({s: b for s, b in eval_seeds})
                probe_val = evaluate(model, probe, pi, dev, pdens, train_consts(probe, pi, pdens))
            gate = gbc_gate(main_val, shuffled_val, unt_val)
            size_check = None
            if "half" in ctrl:
                h_m = ctrl["half"]["final_val"]["mse"]
                size_check = {"half_mse": h_m, "all_mse": main_val["mse"],
                              "rel_drop_half_to_all": (h_m - main_val["mse"]) / h_m if h_m else None}
                size_check["recommend_more_demos"] = bool(size_check["rel_drop_half_to_all"] is not None
                                                          and size_check["rel_drop_half_to_all"] > 0.10)
            ck = save_ckpt(model, run / "bc_best.pth", {"stage": "bc", "teacher_id": ident["teacher_id"],
                                                         "source_sha": st["sha"], "best": main["best"]})
            bc_rec = {"teacher": teacher_pol, "teacher_id": ident["teacher_id"], "D2": d2, "capacity": cap,
                      "batches": bc_batches, "samples": n_bc, "samples_per_episode_recorded": spe,
                      "train_n": int(train_idx.numel()), "val_n": int(val_idx.numel()), "bc_cfg": dataclasses.asdict(bcc),
                      "consts": {"global": consts["global"].tolist(),
                                 "mode": {k: v.tolist() for k, v in consts["mode"].items()},
                                 "density": {str(k): v.tolist() for k, v in consts["density"].items()}},
                      "main": main, "main_val": main_val, "untrained_val": unt_val, "controls": ctrl,
                      "probe_val": probe_val, "probe": str(probe_path) if probe is not None else None,
                      "G_BC": gate, "size_check": size_check, "ckpt": ck}
        if bc_rec is not None:
            write_x(run / "bc.json", bc_rec)
        state["stages"]["bc"] = {"G_BC": gate["pass"], "ckpt": ck}
        tb.scalars("bc", args.bc_steps, {"gate/G_BC_pass": float(gate["pass"])})
        tb.flush()
        print(json.dumps({"G_BC": gate}), flush=True)
        if not gate["pass"] and args.smoke_ignore_gate:
            if not args.allow_dirty:
                raise RuntimeError("--smoke-ignore-gate is for smoke runs only (needs --allow-dirty)")
            state["smoke_gate_ignored"] = True
        elif not gate["pass"]:
            state["stop"] = "G_BC_FAIL"
            return finish_train(rc, state, wd, pf, tb, 3)
        # ---- S4 ----
        if args.then_eval and not (run / "eval_SBC").exists():
            ev = run_eval_arm(col, "eval_SBC", "student", eval_seeds, model=model, level="R6", label_teacher=teacher_pol)
            (run / "eval_SBC").mkdir(exist_ok=False)
            write_x(run / "eval_SBC" / "eval.json", {"eval": ev, "ckpt": ck, "teacher_id": ident["teacher_id"],
                                                    "source": st})
            state["stages"]["eval_SBC"] = "done"
        if not args.then_dagger:
            return finish_train(rc, state, wd, pf, tb, 0)
        # ---- S5 DAgger ----
        dg = run_dagger(args, run, st, tb, col, buf, model, tc, ident, dens, consts, dev, prev.get("dagger_progress"))
        state["stages"]["dagger"] = {k: dg[k] for k in ("stop_reason", "best_iteration", "best_ckpt")}
        if dg["stop_reason"] == "UNSAFE_STUDENT":
            state["stop"] = "DAGGER_UNSAFE_STUDENT"            # plan 8.3: stop and diagnose; no S6 look
            return finish_train(rc, state, wd, pf, tb, 0)
        if dg["best_ckpt"] is None:
            state["stop"] = "DAGGER_STOPPED_EARLY"
            return finish_train(rc, state, wd, pf, tb, 0)
        # ---- S6 ----
        if args.then_final:
            best = load_ckpt(Path(dg["best_ckpt"]["path"]), dev)
            for tag, level in (("eval_S", "R6"), ("eval_SOFF", "OFF")):
                if (run / tag / "eval.json").exists():
                    continue
                ev = run_eval_arm(col, tag, "student", eval_seeds, model=best, level=level, label_teacher=teacher_pol)
                (run / tag).mkdir(exist_ok=False)
                write_x(run / tag / "eval.json", {"eval": ev, "ckpt": dg["best_ckpt"], "teacher_id": ident["teacher_id"],
                                                 "source": st})
                state["stages"][tag] = "done"
        return finish_train(rc, state, wd, pf, tb, 0)
    except BaseException as e:
        import traceback
        state["error"] = repr(e)
        state["traceback"] = traceback.format_exc()
        finish_train(rc, state, wd, pf, tb, 1)
        raise


def finish_train(rc, state, wd, pf, tb, code):
    rc.finish(verdict=state.get("stop", "ERROR" if "error" in state else "DONE"), state=state, watchdog_peak=wd.peak)
    wd.stop()                                             # receipt first: a timeout's SIGKILL may follow
    try:
        tb.close()
    finally:
        pf.close(abort=code != 0 or "error" in state)
    return code


def run_dagger(args, run, st, tb, col, buf, model, tc, ident, dens, consts, dev, prev_progress):
    sched = DG.BetaSchedule(1.0, args.beta_decay, args.beta_min)
    stop = DG.StopRule(max_iters=args.iters, rel_tol=0.05, patience=2)
    cur = parse_curriculum(args.curriculum)
    iters, best = [], None
    done_prev = prev_progress["iters"] if prev_progress else []
    reason = ""
    for i in range(1, args.iters + 1):
        beta = sched(i)
        ck_path = run / ("student_iter%d.pth" % i)
        if ck_path.exists():                              # resume: replay / continue with the recorded student
            model = load_ckpt(ck_path, dev)
        else:
            save_ckpt(model, ck_path, {"stage": "dagger", "iteration": i, "role": "collecting student",
                                       "teacher_id": ident["teacher_id"], "source_sha": st["sha"]})
        ck = {"path": str(ck_path), "sha256": sha_file(ck_path)}
        pol = ST.StudentPolicy(model)
        ev0 = max(0, buf.total_added - buf.capacity)
        recs, sq, nn_ = [], torch.zeros(4, dtype=torch.float64), 0
        for j, bars in enumerate(cur[i]):
            seed = args.seed_base + 10 * i + j + 1
            rec, _ = col.batch("dagger", seed, bars, buf=buf, student=pol, beta=beta, iteration=i, tcfg=tc,
                               stride=args.stride, tb_step=(i * 2 + j) * args.steps)
            if i <= len(done_prev) and rec["digest"] != done_prev[i - 1]["batches"][j]["digest"]:
                raise RuntimeError("replay digest mismatch at DAgger iteration %d batch %d" % (i, j))
            recs.append(rec)
            sq += torch.tensor(rec["onpolicy_sq_err_sum"], dtype=torch.float64)
            nn_ += rec["onpolicy_n"]
        mse = float(sq.sum() / (4 * nn_)) if nn_ else float("nan")
        per_d = {}
        for rec in recs:
            t = rec["outcomes"]
            d = per_d.setdefault(str(rec["bars"]), {"n": 0, "success": 0, "crash": 0, "target_collision": 0,
                                                    "interv": 0.0, "share_n": 0})
            d["n"] += t["n"]
            for k in ("success", "crash", "target_collision"):
                d[k] += t[k]
        for b, d in per_d.items():
            for k in ("success", "crash", "target_collision"):
                d[k + "_rate"] = d[k] / d["n"] if d["n"] else None
        for rec in recs:
            d = per_d[str(rec["bars"])]
            d["interv_steps_sum"] = d.get("interv_steps_sum", 0) + rec["outcomes"]["interv_steps_sum"]
            d["share_steps_sum"] = d.get("share_steps_sum", 0) + rec["outcomes"]["share_steps_sum"]
        for d in per_d.values():
            d["intervention_share"] = d["interv_steps_sum"] / d["share_steps_sum"] if d["share_steps_sum"] else None
        row = {"iteration": i, "beta": beta, "bars": cur[i], "onpolicy_mse": mse, "per_density": per_d,
               "batches": recs, "student_ckpt": ck, "buffer_size": len(buf), "buffer_total_added": buf.total_added,
               "evicted_total": max(0, buf.total_added - buf.capacity),
               "evicted_this_iteration": max(0, buf.total_added - buf.capacity) - ev0,
               "teacher_exec_share": float(np.mean([r["teacher_exec_share"] for r in recs]))}
        # continuation checks (plan 8.3 / 12.6)
        checks = {}
        if beta == 0.0 or i == 1:
            unsafe = [b for b, d in per_d.items() if (d["crash_rate"] or 0) > 0.10 or (d["target_collision_rate"] or 0) > 0.05]
            checks["unsafe"] = unsafe
        prev_m = [r["onpolicy_mse"] for r in iters]
        if len(prev_m) >= 2 and math.isfinite(mse):
            checks["mse_rise_2x"] = mse > 1.5 * prev_m[-1] and prev_m[-1] > 1.5 * prev_m[-2]
        if beta == 0.0:
            drops = []
            for b, d in per_d.items():
                earlier = [r["per_density"][b]["success_rate"] for r in iters
                           if r["beta"] == 0.0 and b in r["per_density"]]
                if earlier and d["success_rate"] is not None and d["success_rate"] < max(earlier) - 0.10:
                    drops.append(b)
            checks["success_drop"] = drops
            row["beta0_success_mean"] = float(np.mean([d["success_rate"] for d in per_d.values()]))
        row["checks"] = checks
        sc = {"dagger/beta": beta, "dagger/onpolicy_mse": mse, "dagger/buffer_size": len(buf),
              "dagger/teacher_exec_share": row["teacher_exec_share"], "dagger/evicted_total": row["evicted_total"]}
        for b, d in per_d.items():
            sc["dagger/success_rate_bars%s" % b] = d["success_rate"]
            sc["dagger/crash_rate_bars%s" % b] = d["crash_rate"]
            sc["dagger/target_collision_rate_bars%s" % b] = d["target_collision_rate"]
            sc["dagger/intervention_share_bars%s" % b] = d["intervention_share"]
        tb.scalars("dagger", i, sc)
        tb.flush()
        halt = None
        if checks.get("unsafe"):
            halt = "UNSAFE_STUDENT"
        elif checks.get("mse_rise_2x") or checks.get("success_drop"):
            halt = "DIVERGENCE"
        if beta == 0.0 and halt is None and len(per_d) == 2 \
                and (best is None or row["beta0_success_mean"] > best["beta0_success_mean"]):
            best = {"iteration": i, "beta0_success_mean": row["beta0_success_mean"], "ckpt": ck}
        s_stop, s_reason = stop.update(beta, mse)
        row["stop_rule"] = [s_stop, s_reason]
        iters.append(row)
        if halt or s_stop:
            reason = halt or s_reason
            write_progress(run, iters, reason)
            break
        if (run / ("student_iter%d.pth" % (i + 1))).exists():   # resume: the refit result is already saved
            continue
        # refit on the aggregate (fresh Adam, previous weights, frozen normalisation)
        tr, va = buf.split_by_episode(0.2)
        rc = BC.BCConfig(lr=3e-4, batch_size=args.batch, steps=args.refit_steps, eval_every=args.refit_eval_every,
                         seed=i)
        fit = run_fit("refit%d" % i, model, buf, tr, va, dev, dens, consts, rc, tb, "dagger_refit", args.refit_steps,
                      args.refit_eval_every, keep_best=False, fit_norm=False, tb_step0=(i - 1) * args.refit_steps)
        row["refit"] = {k: fit[k] for k in ("history", "train_samples", "wall_s", "steps_per_s")}
        write_progress(run, iters, "")
    else:
        reason = reason or "max_iters"
    out = {"iters": iters, "stop_reason": reason, "best_iteration": best["iteration"] if best else None,
           "best_ckpt": best["ckpt"] if best else None, "best": best}
    if best:
        dst = run / "dagger_best.pth"
        if not dst.exists():
            shutil.copyfile(best["ckpt"]["path"], dst)
        elif sha_file(dst) != best["ckpt"]["sha256"]:
            raise RuntimeError("existing dagger_best.pth differs from the selected checkpoint")
        out["best_ckpt"] = {"path": str(dst), "sha256": sha_file(dst), "source": best["ckpt"]}
    write_x(run / ("dagger_%d.json" % int(time.time())), out)
    return out


def write_progress(run, iters, reason):
    p = run / "dagger_progress.json"
    tmp = run / "dagger_progress.json.tmp"
    tmp.write_text(jdump({"iters": iters, "stop_reason": reason}))
    os.replace(tmp, p)                                    # progress file (replaced each iteration); final is dagger_<t>.json


# ---- report -----------------------------------------------------------------------------------------------------------
def cmd_report(args):
    run = Path(args.run)
    def ev(tag):
        p = run / tag / "eval.json"
        if not p.exists():
            return None
        j = json.loads(p.read_text())
        if "eval" not in j or j.get("verdict", "DONE") != "DONE" or j.get("host_valid") is False:
            rep.setdefault("skipped_arms", {})[tag] = {"verdict": j.get("verdict"), "host_valid": j.get("host_valid")}
            return None
        return j["eval"]
    rep = {"run": str(run), "arms": {}, "paired": {}, "verdict": {}}
    arms = {t: ev(t) for t in ("eval_T", "eval_T0", "eval_SBC", "eval_S", "eval_SOFF")}
    for t, a in arms.items():
        if a:
            rep["arms"][t] = {b: {k: v for k, v in d.items() if k not in ("end_mode",)} for b, d in a["per_density"].items()}
    T = arms["eval_T"]
    if arms.get("eval_S") and arms.get("eval_SOFF"):
        rep["paired"]["eval_SOFF_vs_eval_S"] = {}
        for b in arms["eval_S"]["per_env"]:
            pt = pair(arms["eval_S"]["per_env"][b], arms["eval_SOFF"]["per_env"][b])
            rep["paired"]["eval_SOFF_vs_eval_S"][b] = {"n": pt["n"], "success_S": pt["rate_a"], "success_SOFF": pt["rate_b"],
                                                      "only_S": pt["only_a"], "only_SOFF": pt["only_b"],
                                                      "mcnemar_p": mcnemar_exact(pt["only_a"], pt["only_b"])}
    for t in ("eval_T0", "eval_SBC", "eval_S", "eval_SOFF"):
        a = arms.get(t)
        if not (a and T):
            continue
        rep["paired"][t] = {}
        for b in T["per_env"]:
            pt = pair(T["per_env"][b], a["per_env"][b])
            rep["paired"][t][b] = {"n": pt["n"], "success_T": pt["rate_a"], "success_arm": pt["rate_b"],
                                   "only_T": pt["only_a"], "only_arm": pt["only_b"],
                                   "mcnemar_p": mcnemar_exact(pt["only_a"], pt["only_b"]), "retention": retention(pt)}
    S = arms.get("eval_S")
    if S and T:
        for b, d in S["per_density"].items():
            r = rep["paired"]["eval_S"][b]["retention"]["ratio"]
            tcr, cr, ish = d["target_collision_rate"], d["crash_rate"], d["intervention_share"]
            safe = (tcr is not None and cr is not None and ish is not None and tcr <= 0.02 and cr <= 0.05
                    and ish <= 0.10)
            label = ("STUDENT_DEV_GO" if safe and r is not None and r >= 0.75 else
                     "STUDENT_DEV_PARTIAL" if safe else "STUDENT_DEV_FAIL")
            rep["verdict"][b] = {"label": label, "retention": r, "target_collision_rate": d["target_collision_rate"],
                                 "crash_rate": d["crash_rate"], "intervention_share": d["intervention_share"],
                                 "status": "CONDITIONAL (until the independent results review)"}
    for k in ("bc.json", "D2.json"):
        if (run / k).exists():
            j = json.loads((run / k).read_text())
            rep[k[:-5]] = j.get("G_BC", j) if k == "bc.json" else j
    write_x(run / ("REPORT_%d.json" % int(time.time())) if (run / "REPORT.json").exists() else run / "REPORT.json", rep)
    print(jdump({"verdict": rep["verdict"], "paired": rep["paired"]}))
    return 0


# ---- CLI -------------------------------------------------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, out=True):
        if out:
            p.add_argument("--out", required=True)
        p.add_argument("--device", default="cuda")
        p.add_argument("--tb-root", default=str(DEFAULT_TB))
        p.add_argument("--allow-dirty", action="store_true", help="smoke only: allow an unclean source tree")
        p.add_argument("--threads", type=int, default=1)
        p.add_argument("--tape-workers", type=int, default=4)
        p.add_argument("--steps", type=int, default=600, help="episode steps (600 = 60 s)")
    p = sub.add_parser("preflight"); common(p)
    p.add_argument("--min-free-ram-gib", type=float, default=14.0)
    p.add_argument("--min-free-disk-gb", type=float, default=2.0)
    p = sub.add_parser("calib"); common(p)
    p.add_argument("--seed", type=int, default=7001); p.add_argument("--bars", type=int, default=20)
    p.add_argument("--n", type=int, default=64); p.add_argument("--repeat", type=int, default=2)
    p.add_argument("--neg-seed", type=int, default=7003)
    p.add_argument("--beta", type=float, default=1.0, help="< 1: mixed repeat with an untrained student (seed 3)")
    p.add_argument("--tag", default="calib")
    p = sub.add_parser("eval"); common(p)
    p.add_argument("--policy", choices=("teacher", "teacher0", "student"), required=True)
    p.add_argument("--ckpt"); p.add_argument("--seeds", default=EVAL_SEEDS); p.add_argument("--n", type=int, default=512)
    p.add_argument("--filter-level", default="R6", choices=("R6", "OFF")); p.add_argument("--record-probe", action="store_true")
    p.add_argument("--teacher", choices=("T", "T0"), help="labelling teacher of a student arm (default RUN/D2.json)")
    p = sub.add_parser("decide-teacher"); p.add_argument("--run", required=True)
    p = sub.add_parser("train"); common(p)
    p.add_argument("--seeds", default="2101:20,2102:205,2103:20,2104:205"); p.add_argument("--n", type=int, default=512)
    p.add_argument("--stride", type=int, default=2); p.add_argument("--capacity", type=int, default=0)
    p.add_argument("--capacity-max", type=int, default=2_200_000)
    p.add_argument("--bc-steps", type=int, default=20000); p.add_argument("--batch", type=int, default=1024)
    p.add_argument("--eval-every", type=int, default=500); p.add_argument("--controls", default="shuffled,quarter,half")
    p.add_argument("--teacher", choices=("T", "T0"), help="override RUN/D2.json (smoke only)")
    p.add_argument("--then-eval", action="store_true"); p.add_argument("--then-dagger", action="store_true")
    p.add_argument("--then-final", action="store_true"); p.add_argument("--resume", action="store_true")
    p.add_argument("--smoke-ignore-gate", action="store_true", help="smoke only (with --allow-dirty): continue past G-BC")
    p.add_argument("--iters", type=int, default=8); p.add_argument("--beta-decay", type=float, default=0.5)
    p.add_argument("--beta-min", type=float, default=0.05); p.add_argument("--refit-steps", type=int, default=8000)
    p.add_argument("--refit-eval-every", type=int, default=2000)
    p.add_argument("--curriculum", default="1:20,20;2:20,205;3:20,205;4:205,205;5-8:20,205")
    p.add_argument("--seed-base", type=int, default=2200)
    p = sub.add_parser("report"); p.add_argument("--run", required=True)
    args = ap.parse_args(argv)
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(SystemExit("SIGTERM (timeout)")))
    fn = {"preflight": cmd_preflight, "calib": cmd_calib, "eval": cmd_eval, "decide-teacher": cmd_decide_teacher,
          "train": cmd_train, "report": cmd_report}[args.cmd]
    return fn(args)


if __name__ == "__main__":
    sys.exit(main())
