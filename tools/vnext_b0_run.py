"""B0 driver: the vNext Isaac Gym feasibility smoke, run exactly as docs/plans/prereg_vnext_b0_v1_2026-12-01.md fixes it.

usage (PY = /home/fair/miniconda3/envs/aerialgym/bin/python with PYTHONNOUSERSITE=1; B0-M needs its torch / numpy):
  $PY -B tools/vnext_b0_run.py --out ~/motar_tmp/vnext_20261130/b0_run1            the B0 run (GPU; needs the user's
                                                                                     approval D-2026-12-01-3 and the
                                                                                     committed, unmodified preregistration)
  $PY -B tools/vnext_b0_run.py --out <new folder> --replacement                     the one rerun after VOID_HOST_FAULT
  $PY -B tools/vnext_b0_run.py --dry-run --out <new scratch folder>                 CPU smoke of every path that needs
                                                                                     no GPU (CUDA_VISIBLE_DEVICES="")
  $PY -B tools/vnext_b0_run.py --analyse-only --out <existing B0 folder>            re-derive the labels from the records

Order (real run; stop at the first blocking label): preflight -> B0-M (mask pooling rule, CPU) -> B0-E (Warp kernels on
cuda:0, tools/vnext_b0_warp_gpu.py) -> two 20-epoch smokes through tools/train_vnext_c.sh --kind b0 (torch path, Warp
path) -> path choice -> T-GT3 (2-epoch twins on the chosen path, seeds 69601 and 69602) -> tools/vnext_tgt3_compare.py ->
labels -> summary.json. Whole-GPU memory is polled every 0.25 s (nvidia-smi) for the whole run; every process is bounded
(the launcher's timeout -k and RSS watchdog; 10 min for B0-E); the host crash count is compared around every process;
the GPU time of the whole B0 is capped at 75 min.

Refusals (real run): the preregistration missing, untracked, modified or not in HEAD; any tracked or untracked change in
the worktree; a file of the preregistration's pin table with other bytes; the output folder existing; not exactly one
GPU; a CUDA compute process other than RustDesk; a display baseline above 450 MiB; a 1-min load average above 3.0; an
unreadable kernel log. Nothing is written inside the repository except the launcher's git-ignored rl_games run folders.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
PREREG_REL = "docs/plans/prereg_vnext_b0_v1_2026-12-01.md"
LAUNCHER = ROOT / "tools" / "train_vnext_c.sh"
E_TOOL = ROOT / "tools" / "vnext_b0_warp_gpu.py"
COMPARE = ROOT / "tools" / "vnext_tgt3_compare.py"
PYTHON = os.environ.get("VNEXT_B0_PYTHON", "/home/fair/miniconda3/envs/aerialgym/bin/python")
RUN_CORES = "0-3,8-11,14-23"
DRIVER_CORES = {6, 7, 12, 13}
SEEDS = (69601, 69602)
REPLACEMENT_SEEDS = (69621, 69622)
MAIN_EPOCHS, TGT3_EPOCHS, K_MAX = 20, 2, 33
MAIN_WALL_H, TGT3_WALL_H, E_TIMEOUT_S = "0.5", "0.25", 600
VRAM_LIMIT_MIB = 7444                 # 7,844 MiB (7.66 GiB, PyTorch-reported capacity, CAM-S3 smoke) - 400 MiB
DISPLAY_MAX_MIB = 450
LOAD_MAX = 3.0
POLL_S = 0.25
GPU_BUDGET_S = 75 * 60
ALT_HOLD_VMAX = "0.5"
STEP_SKIP = 5                         # epochs 6..20 enter the median step time
WALL_OVER_STEP = 1.108                # S3-W: 3.40 h wall / 3.07 h logged step time (MEASURED, 2026-11-27)
C1_EPOCHS, C1_PROJ_MAX_H = 3000, 4.5
PATH_TIE = 0.05
MASK_LIB = pathlib.Path.home() / "motar_tmp" / "cams3_20261127" / "mask_library_v1.npz"
MASK_SHA = "55c781136c3ce26635cab61d11c2e5fe4cbdcd28a7433cb6c315f858c603a351"
POOL_EXPECTED, POOL_TIE_PP = "centre", 0.1
MIN_PINS = 20
MODES = {"SEARCH": 0, "CONFIRM": 1, "OBSERVE": 2, "FINAL": 3, "RE_SEARCH": 4, "HOLD": 5, "RECOVER": 6, "SCAN": 7}
TRACK_FIELDS = ("track_active", "track_confirmed", "track_rel_H[0]", "track_rel_H[1]", "track_rel_H[2]", "track_std_H[0]",
                "track_std_H[1]", "track_std_H[2]", "track_corr_xy", "r_hat", "r_low", "time_since_det")
# label precedence (first match wins in evaluate())
LABELS = ("VOID_HOST_FAULT", "B0_ABORTED", "B0_FAIL_CONFIG", "B0_FAIL_GT", "B0_FAIL_OBS", "B0_FAIL_VRAM",
          "B0_FAIL_EQUIV", "B0_FAIL_RUN", "B0_LIMITED_NONDETERMINISTIC", "B0_LIMITED_GT_CONTROL", "B0_PASS_O_REVIEW",
          "B0_PASS")


# ==== small helpers ======================================================================================================
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_new(path, obj):
    path = pathlib.Path(path)
    with open(path, "x") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True, default=str)
        fh.write("\n")


def load_entry():
    spec = importlib.util.spec_from_file_location("vnext_b0_entry", str(ROOT / "tools" / "vnext_entry.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_compare():
    spec = importlib.util.spec_from_file_location("vnext_b0_compare", str(COMPARE))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PIN_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", re.M)


def parse_pin_table(text):
    """Rows `| `path` | `sha256` |` after the heading that contains 'Pinned SHA-256' (up to the next '## ')."""
    m = re.search(r"^## [^\n]*Pinned SHA-256[^\n]*$", text, re.M)
    if not m:
        return []
    body = text[m.end():]
    nxt = re.search(r"^## ", body, re.M)
    body = body[:nxt.start()] if nxt else body
    return PIN_ROW.findall(body)


def pin_problems(prereg_path, root=ROOT, min_pins=MIN_PINS):
    try:
        pins = parse_pin_table(pathlib.Path(prereg_path).read_text())
    except OSError as exc:
        return ["cannot read the preregistration: %s" % exc]
    if len(pins) < min_pins:
        return ["pin table has %d rows (< %d)" % (len(pins), min_pins)]
    probs = []
    for rel, want in pins:
        p = pathlib.Path(rel).expanduser()
        p = p if p.is_absolute() else root / p
        if not p.is_file():
            probs.append("pinned file missing: %s" % rel)
        elif sha256(p) != want:
            probs.append("pinned file changed: %s" % rel)
    return probs


def crash_count():
    try:
        out = subprocess.run("journalctl -k -b 0 --no-pager | grep -cE 'Machine check|segfault|general protection'",
                             shell=True, capture_output=True, text=True, timeout=120)
        return int(out.stdout.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def nvsmi(args, env=None, timeout=20):
    exe = shutil.which("nvidia-smi", path=(env or os.environ).get("PATH"))
    if exe is None:
        return None
    try:
        out = subprocess.run([exe] + list(args), capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def memory_used_mib(env=None):
    out = nvsmi(["--query-gpu=memory.used", "--format=csv,noheader,nounits"], env=env, timeout=10)
    try:
        return int(out.strip().splitlines()[0])
    except (AttributeError, ValueError, IndexError):
        return None


def foreign_compute_apps(env=None):
    out = nvsmi(["--query-compute-apps=pid,process_name", "--format=csv,noheader"], env=env)
    if out is None:
        return ["nvidia-smi --query-compute-apps failed"]
    return [ln.strip() for ln in out.splitlines() if ln.strip() and "rustdesk" not in ln.lower()]


class Poller(threading.Thread):
    """Whole-GPU memory.used every POLL_S seconds -> CSV (epoch seconds, MiB)."""

    def __init__(self, csv_path, env=None, period=POLL_S):
        super().__init__(daemon=True)
        self.csv_path, self.env, self.period = pathlib.Path(csv_path), env, period
        self.stop_evt = threading.Event()
        self.samples = []

    def run(self):
        with open(self.csv_path, "x") as fh:
            fh.write("t_s,memory_used_mib\n")
            while not self.stop_evt.is_set():
                t = time.time()
                m = memory_used_mib(self.env)
                if m is not None:
                    self.samples.append((t, m))
                    fh.write("%.3f,%d\n" % (t, m))
                    fh.flush()
                self.stop_evt.wait(max(0.0, self.period - (time.time() - t)))

    def stop(self):
        self.stop_evt.set()
        self.join(timeout=10)


def read_poll(csv_path):
    rows = []
    with open(csv_path) as fh:
        next(fh, None)
        for ln in fh:
            t, m = ln.strip().split(",")
            rows.append((float(t), int(m)))
    return rows


def window_peak(samples, t0, t1):
    vals = [m for t, m in samples if t0 <= t <= t1]
    return (max(vals), len(vals)) if vals else (None, 0)


# ==== B0-M ===============================================================================================================
def b0m(mask_lib=MASK_LIB, sha=MASK_SHA):
    """Mask pooling rule (prereg section 4.1): the rule whose 78 x 58 invalid share is closest to the library's native
    share over the same rows / columns; ties within 0.1 pp go to the higher share."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import numpy as np
    import torch
    rpath = ROOT / "aerial_gym" / "task" / "navrl_task" / "vnext_warp_render.py"
    spec = importlib.util.spec_from_file_location("vnext_b0_render", str(rpath))
    R = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = R
    spec.loader.exec_module(R)
    got = sha256(mask_lib)
    if got != sha:
        return {"verdict": "FAIL", "reason": "mask library SHA-256 %s != %s" % (got, sha)}
    with np.load(mask_lib) as z:
        masks = torch.from_numpy(np.asarray(z["masks"], dtype=bool))
    cam = R.RenderConfig().camera()
    H, W = cam.height, cam.width
    k = masks.shape[2] // W
    native = float(masks[:, :H * k, :W * k].float().mean())
    shares = {pool: float(R.pool_masks(masks, k, H, W, pool).float().mean()) for pool in ("all", "any", "centre")}
    diffs = {pool: abs(s - native) for pool, s in shares.items()}
    best = min(diffs.values())
    tied = [p for p, d in diffs.items() if d - best <= POOL_TIE_PP / 100.0]
    chosen = max(tied, key=lambda p: shares[p])
    return {"verdict": "PASS" if chosen == POOL_EXPECTED else "FAIL", "native_share": native, "shares_78x58": shares,
            "chosen": chosen, "expected": POOL_EXPECTED, "ratio": k, "rows_cols": [H * k, W * k], "library_sha256": got,
            "frames": int(masks.shape[0])}


# ==== run outputs ========================================================================================================
STEP_TIME = re.compile(r"epoch\s*:\s*(\d+)\s*/\s*\d+\s*\n\s*step time \(s\)\s*:\s*([\d.]+)")


def parse_vnext_line(line):
    rec = {"raw": line}
    m = re.search(r"steps=(\d+) t=([\d.]+)", line)
    if m:
        rec["steps"], rec["t"] = int(m.group(1)), float(m.group(2))
    rec["outcomes"] = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)\([\d.]+\)", line)}
    for key in ("interv", "scan", "latched"):
        m = re.search(r"\b%s=([\d.]+)" % key, line)
        rec[key] = float(m.group(1)) if m else None
    m = re.search(r"placement (.*?) \|", line)
    rec["placement"] = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", m.group(1))} if m else {}
    for key in ("vram_max_alloc_mb", "vram_max_reserved_mb"):
        m = re.search(r"%s=([\d.]+)" % key, line)
        rec[key] = float(m.group(1)) if m else None
    m = re.search(r"ms/obs (.*)$", line)
    rec["ms_per_obs"] = {k: float(v) for k, v in re.findall(r"(\w+)=([\d.]+)", m.group(1))} if m else {}
    return rec


def step_projection(times):
    use = times[STEP_SKIP:]
    if len(use) < 10:
        return None
    med = statistics.median(use)
    proj = med * C1_EPOCHS * WALL_OVER_STEP / 3600.0
    return {"median_step_s": round(med, 4), "epochs_used": len(use), "c1_projected_h": round(proj, 3),
            "c1_within_launch_rule": proj <= C1_PROJ_MAX_H}


def read_run(run_dir):
    """One launcher run folder -> parsed record."""
    d = pathlib.Path(run_dir)
    rec = {"dir": str(d), "exists": d.is_dir()}
    if not d.is_dir():
        return rec
    text = (d / "train.log").read_text(errors="replace") if (d / "train.log").is_file() else ""
    vlines = [ln for ln in text.splitlines() if ln.startswith("[vnext] steps=")]
    rec["vnext_last"] = parse_vnext_line(vlines[-1]) if vlines else None
    times = [(int(e), float(t)) for e, t in STEP_TIME.findall(text)]
    rec["epochs_seen"] = max((e for e, _ in times), default=0)
    rec["step_times"] = [t for _, t in sorted(times)]
    rec["nonfinite"] = "non-finite" in text
    rec["refused"] = "vnext: refused" in text
    rep = d / "report.json"
    rec["report"] = json.loads(rep.read_text()) if rep.is_file() else None
    st = d / "obs_digest.jsonl.stats.json"
    rec["stats"] = json.loads(st.read_text()) if st.is_file() else None
    dg = d / "obs_digest.jsonl"
    modes = set()
    sensed = 0
    if dg.is_file():
        with open(dg) as fh:
            for ln in fh:
                if ln.strip():
                    r = json.loads(ln)
                    modes.update(r.get("mode", []))
                    sensed += sum(r.get("sensed", []))
    rec["modes_seen"] = sorted(modes)
    rec["sensed_env_obs"] = sensed
    rec["checkpoints_written"] = checkpoints_written(d.name)
    return rec


def checkpoints_written(tag):
    """rl_games writes a last_* checkpoint at max_epochs (early_stop_a2c_agent.py); B0 records each (never used)."""
    out = []
    for run in sorted((ROOT / "aerial_gym" / "rl_training" / "rl_games" / "runs").glob("*%s*" % tag)):
        for f in sorted(run.glob("nn/*.pth")):
            out.append({"path": str(f), "bytes": f.stat().st_size, "sha256": sha256(f)})
    return out


def constant_field_findings(stats, modes_seen):
    """Unexplained constant actor-vector fields (prereg section 6, rule O)."""
    if not stats or "actor" not in stats:
        return None, ["no stats.json"]
    const = list(stats["actor"].get("constant_vector_fields", []))
    seen = set(modes_seen)
    allowed = {"mode_onehot[%d]" % MODES["HOLD"], "mode_onehot[%d]" % MODES["RECOVER"], "box_clipped"}
    if MODES["CONFIRM"] not in seen:
        allowed |= set(TRACK_FIELDS) | {"mode_onehot[%d]" % MODES[m] for m in ("CONFIRM", "OBSERVE", "FINAL", "RE_SEARCH")}
        allowed.add("stop_hold_latched")
    if MODES["OBSERVE"] not in seen:
        allowed |= {"mode_onehot[%d]" % MODES[m] for m in ("OBSERVE", "FINAL", "RE_SEARCH")} | {"stop_hold_latched"}
    if MODES["FINAL"] not in seen:
        allowed |= {"mode_onehot[%d]" % MODES["FINAL"], "stop_hold_latched"}
    if MODES["RE_SEARCH"] not in seen:
        allowed.add("mode_onehot[%d]" % MODES["RE_SEARCH"])
    unexplained = [f for f in const if f not in allowed]
    return unexplained, [f for f in const if f in allowed]


# ==== arms ===============================================================================================================
def main_arms(seed):
    return [("main-torch", seed, MAIN_EPOCHS, MAIN_WALL_H, {"VNEXT_WARP": "0"}),
            ("main-warp", seed, MAIN_EPOCHS, MAIN_WALL_H, {"VNEXT_WARP": "1"})]


def tgt3_arms(path, seeds):
    w = {"VNEXT_WARP": "1" if path == "warp" else "0"}
    test = dict(w, VNEXT_TEST="1")
    obs = {"VNEXT_START_OBSERVE_FRAC": "1.0"}
    arms = []
    for i, s in enumerate(seeds):
        arms += [("tgt3-A", s, w), ("tgt3-A2", s, w), ("tgt3-gt", s, dict(test, VNEXT_TEST_TGT3="gt")),
                 ("tgt3-move", s, dict(test, VNEXT_TEST_TGT3="move"))]
        if i == 0:
            arms += [("tgt3-movefar5", s, dict(test, VNEXT_TEST_TGT3="move", VNEXT_TEST_FAR_M="5")),
                     ("tgt3-Aobs", s, dict(w, **obs)), ("tgt3-Aobs2", s, dict(w, **obs)),
                     ("tgt3-det", s, dict(test, VNEXT_TEST_TGT3="det", **obs)),
                     ("tgt3-gtobs", s, dict(test, VNEXT_TEST_TGT3="gt", **obs))]
    return [(name, s, TGT3_EPOCHS, TGT3_WALL_H, env) for name, s, env in arms]


def comparisons(seeds):
    """(key, mode, seed, run A, run B)."""
    out = []
    for i, s in enumerate(seeds):
        out += [("twin/%d" % s, "twin", s, "tgt3-A", "tgt3-A2"), ("gt/%d" % s, "gt", s, "tgt3-A", "tgt3-gt"),
                ("move/%d" % s, "move", s, "tgt3-A", "tgt3-move")]
        if i == 0:
            out += [("differ/%d" % s, "differ", s, "tgt3-A", "tgt3-movefar5"),
                    ("twinobs/%d" % s, "twin", s, "tgt3-Aobs", "tgt3-Aobs2"),
                    ("det/%d" % s, "det", s, "tgt3-Aobs", "tgt3-det"),
                    ("gtobs/%d" % s, "gt", s, "tgt3-Aobs", "tgt3-gtobs")]
    return out


def tag_of(name, seed):
    return "b0-%s-s%d" % (name, seed)


def launcher_cmd(name, seed, epochs, wall_h):
    return [str(LAUNCHER), "--kind", "b0", "--prereg", str(ROOT / PREREG_REL), "--seed", str(seed),
            "--max-epochs", str(epochs), "--tag", tag_of(name, seed), "--wall-h", str(wall_h)]


def child_env(base, runs_root, overrides, path_prefix=None):
    env = {k: v for k, v in base.items() if not k.startswith(("VNEXT_", "NAVRL_"))}
    env["VNEXT_OUT_ROOT"] = str(runs_root)
    env["VNEXT_ALT_HOLD_VMAX"] = ALT_HOLD_VMAX
    env.update(overrides)
    if path_prefix:
        env["PATH"] = str(path_prefix) + os.pathsep + env.get("PATH", "")
    return env


# ==== evaluation =========================================================================================================
def path_record(run, vram_peak, e_pass, which):
    rep = run.get("report") or {}
    completed = rep.get("verdict") == "COMPLETED" and run.get("epochs_seen") == MAIN_EPOCHS
    proj = step_projection(run.get("step_times", []))
    v_ok = vram_peak is not None and vram_peak <= VRAM_LIMIT_MIB
    eligible = bool(completed and v_ok and not run.get("nonfinite") and (which == "torch" or e_pass))
    return {"completed": completed, "verdict": rep.get("verdict"), "vram_peak_mib": vram_peak, "vram_ok": v_ok,
            "nonfinite": bool(run.get("nonfinite")), "projection": proj, "eligible": eligible,
            "vnext_last": run.get("vnext_last")}


def choose_path(paths):
    el = {k: v for k, v in paths.items() if v["eligible"]}
    if not el:
        return None
    if len(el) == 1:
        return next(iter(el))
    st = {k: (v["projection"] or {}).get("median_step_s", float("inf")) for k, v in el.items()}
    if st["warp"] <= st["torch"] * (1 + PATH_TIE):
        return "warp"
    return "torch"


def evaluate(s):
    """s: the summary under construction -> (label, reasons). Precedence as LABELS."""
    reasons = []
    if s.get("host_fault"):
        return "VOID_HOST_FAULT", ["kernel crash count rose: %s" % s["host_fault"]]
    if s.get("aborted"):
        return "B0_ABORTED", [s["aborted"]]
    if (s.get("b0m") or {}).get("verdict") != "PASS":
        return "B0_FAIL_CONFIG", ["B0-M: %s" % (s.get("b0m") or {}).get("chosen", "missing")]
    g = s.get("tgt3", {})
    seeds = s.get("seeds", [])
    twin_ok = {"twin/%d" % seed: g.get("twin/%d" % seed, {}).get("verdict") == "PASS" for seed in seeds}
    if seeds:
        twin_ok["twinobs/%d" % seeds[0]] = g.get("twinobs/%d" % seeds[0], {}).get("verdict") == "PASS"
    control_of = {}
    for seed in seeds:
        control_of["gt/%d" % seed] = control_of["move/%d" % seed] = "twin/%d" % seed
    if seeds:
        control_of["gtobs/%d" % seeds[0]] = "twinobs/%d" % seeds[0]
    leaks = [k for k, v in g.items() if k in control_of and v.get("verdict") == "FAIL" and twin_ok.get(control_of[k])]
    if leaks:
        return "B0_FAIL_GT", ["GT isolation failed: %s" % leaks]
    paths = s.get("paths", {})
    if any(p.get("nonfinite") for p in paths.values()) or any(r.get("nonfinite") for r in s.get("tgt3_runs", {}).values()):
        return "B0_FAIL_OBS", ["non-finite fail-fast in a run"]
    chosen = s.get("chosen_path")
    if chosen is None:
        if paths and all(not p.get("vram_ok") for p in paths.values() if p.get("completed")) \
                and any(p.get("completed") for p in paths.values()):
            return "B0_FAIL_VRAM", ["whole-GPU peak above %d MiB on every completed path" % VRAM_LIMIT_MIB]
        if not (s.get("b0e") or {}).get("pass") and not (paths.get("torch") or {}).get("eligible"):
            return "B0_FAIL_EQUIV", ["Warp equivalence failed and the torch path is not eligible"]
        return "B0_FAIL_RUN", ["no eligible path: %s" % {k: v.get("verdict") for k, v in paths.items()}]
    if not twin_ok or not all(twin_ok.values()):
        return "B0_LIMITED_NONDETERMINISTIC", ["twin comparisons: %s" % twin_ok]
    need = ["gt/%d" % x for x in seeds] + ["move/%d" % x for x in seeds] + \
        ["differ/%d" % seeds[0], "det/%d" % seeds[0], "gtobs/%d" % seeds[0]]
    not_pass = [k for k in need if g.get(k, {}).get("verdict") != "PASS"]
    if not_pass:
        return "B0_LIMITED_GT_CONTROL", ["T-GT3 not passed (coverage / control): %s" % not_pass]
    o = s.get("obs", {})
    if o.get("unexplained") or o.get("map_all_constant"):
        reasons.append("constant fields to explain: %s; map_all_constant=%s" % (o.get("unexplained"),
                                                                                o.get("map_all_constant")))
        return "B0_PASS_O_REVIEW", reasons
    return "B0_PASS", ["all rules met on path %s" % chosen]


def analyse(out, seeds, e_rec=None, b0m_rec=None, process_log=None, poll=None, host_fault=None, aborted=None):
    """Read every record under `out` and build the summary (dict). Pure function of the files plus the arguments."""
    out = pathlib.Path(out)
    runs_root = out / "runs"
    if poll is None:
        poll = read_poll(out / "vram_poll.csv") if (out / "vram_poll.csv").is_file() else []
    if process_log is None:
        process_log = json.loads((out / "process_log.json").read_text()) if (out / "process_log.json").is_file() else []
    if e_rec is None and (out / "b0e_equiv.json").is_file():
        e_rec = json.loads((out / "b0e_equiv.json").read_text())
    if b0m_rec is None and (out / "b0m.json").is_file():
        b0m_rec = json.loads((out / "b0m.json").read_text())
    by_tag = {p["tag"]: p for p in process_log}
    s = {"seeds": list(seeds), "b0m": b0m_rec, "b0e": {"pass": bool(e_rec and e_rec.get("pass")),
                                                        "verdict": (e_rec or {}).get("verdict")},
         "vram_limit_mib": VRAM_LIMIT_MIB, "host_fault": host_fault, "aborted": aborted}
    paths = {}
    for name, seed, _, _, _ in main_arms(seeds[0]):
        tag = tag_of(name, seed)
        if tag not in by_tag:
            continue
        run = read_run(runs_root / tag)
        pk, n = window_peak(poll, by_tag[tag]["t0"], by_tag[tag]["t1"])
        paths[name.split("-")[1]] = dict(path_record(run, pk, s["b0e"]["pass"], name.split("-")[1]), poll_samples=n,
                                         stats=run.get("stats") and {k: {kk: run["stats"][k].get(kk) for kk in
                                                                         ("samples", "constant_dims",
                                                                          "constant_vector_fields",
                                                                          "map_constant_cells")}
                                                                     for k in run["stats"]},
                                         modes_seen=run.get("modes_seen"),
                                         checkpoints_written=run.get("checkpoints_written"))
    s["paths"] = paths
    s["chosen_path"] = choose_path(paths) if paths else None
    if s["chosen_path"]:
        c = paths[s["chosen_path"]]
        st = c.get("stats") or {}
        full = read_run(runs_root / tag_of("main-" + s["chosen_path"], seeds[0]))
        unexplained, allowed = constant_field_findings(full.get("stats"), full.get("modes_seen", []))
        mcc = (st.get("actor") or {}).get("map_constant_cells")
        s["obs"] = {"unexplained": unexplained, "allowed_constant": allowed, "map_constant_cells": mcc,
                    "map_all_constant": mcc is not None and mcc >= 3072}
    cmp_mod = load_compare()
    g, truns = {}, {}
    for key, mode, seed, a, b in comparisons(seeds):
        pa = runs_root / tag_of(a, seed) / "obs_digest.jsonl"
        pb = runs_root / tag_of(b, seed) / "obs_digest.jsonl"
        if pa.is_file() and pb.is_file():
            g[key] = cmp_mod.compare(cmp_mod.load(pa), cmp_mod.load(pb), mode, K_MAX)
        for t in (a, b):
            tg = tag_of(t, seed)
            if tg in by_tag and tg not in truns:
                r = read_run(runs_root / tg)
                truns[tg] = {"verdict": (r.get("report") or {}).get("verdict"), "nonfinite": r.get("nonfinite"),
                             "vram_peak_mib": window_peak(poll, by_tag[tg]["t0"], by_tag[tg]["t1"])[0],
                             "checkpoints_written": r.get("checkpoints_written")}
    s["tgt3"], s["tgt3_runs"] = g, truns
    s["gpu_seconds"] = round(sum(p["t1"] - p["t0"] for p in process_log), 1)
    s["label"], s["reasons"] = evaluate(s)
    s["status"] = "CONDITIONAL (independent results review pending)"
    return s


# ==== preflight ==========================================================================================================
def preflight(env, real):
    entry = load_entry()
    probs = []
    probs += entry.prereg_problems(str(ROOT / PREREG_REL))
    probs += entry.worktree_problems()
    probs += pin_problems(ROOT / PREREG_REL)
    gpus = nvsmi(["--query-gpu=name,memory.total", "--format=csv,noheader"], env=env)
    names = [ln.strip() for ln in (gpus or "").splitlines() if ln.strip()]
    if len(names) != 1:
        probs.append("exactly one GPU must be visible to nvidia-smi (got %s)" % names)
    foreign = foreign_compute_apps(env)
    if foreign:
        probs.append("CUDA compute processes other than RustDesk: %s" % foreign)
    samples = []
    for _ in range(20):
        m = memory_used_mib(env)
        if m is not None:
            samples.append(m)
        time.sleep(POLL_S)
    base = statistics.median(samples) if samples else None
    if base is None or base > DISPLAY_MAX_MIB:
        probs.append("display baseline %s MiB > %d MiB (close Chrome or turn off its hardware acceleration)"
                     % (base, DISPLAY_MAX_MIB))
    load1 = os.getloadavg()[0]
    if load1 > LOAD_MAX:
        probs.append("1-min load average %.2f > %.1f (B0 measures wall-clock time: idle host)" % (load1, LOAD_MAX))
    cc = crash_count()
    if cc is None:
        probs.append("kernel log unreadable (host crash count)")
    if real and env.get("CUDA_VISIBLE_DEVICES", "unset") == "":
        probs.append("CUDA_VISIBLE_DEVICES is empty")
    return {"problems": probs, "gpus": names, "display_baseline_mib": base, "display_samples": samples,
            "load1": round(load1, 2), "crash_count": cc, "foreign_apps": foreign}


# ==== real run ===========================================================================================================
def run_process(cmd, env, log_path, timeout_s=None):
    t0 = time.time()
    full = ["taskset", "-c", RUN_CORES] + (["timeout", "-k", "30", "%ds" % timeout_s] if timeout_s else []) + cmd
    with open(log_path, "x") as fh:
        rc = subprocess.run(full, env=env, stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT)).returncode
    return rc, t0, time.time()


def real_run(out, seeds):
    env0 = dict(os.environ)
    pre = preflight(env0, real=True)
    if pre["problems"]:
        raise SystemExit("vnext-b0: refused:\n  - " + "\n  - ".join(pre["problems"]))
    if out.exists():
        raise SystemExit("vnext-b0: %s exists; refusing to overwrite" % out)
    out.mkdir(parents=True)
    runs_root = out / "runs"
    runs_root.mkdir()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
    write_new(out / "run_config.json", {"prereg": PREREG_REL, "prereg_sha256": sha256(ROOT / PREREG_REL), "head": head,
                                        "seeds": list(seeds), "preflight": pre, "started": time.time(),
                                        "driver_sha256": sha256(__file__)})
    poller = Poller(out / "vram_poll.csv", env=env0)
    poller.start()
    plog, host_fault, aborted = [], None, None
    cc0 = pre["crash_count"]

    def finish(e_rec=None, b0m_rec=None):
        poller.stop()
        (out / "process_log.json").write_text(json.dumps(plog, indent=1))
        s = analyse(out, seeds, e_rec=e_rec, b0m_rec=b0m_rec, process_log=plog, host_fault=host_fault,
                    aborted=aborted)
        s["crash_count_before"], s["crash_count_after"] = cc0, crash_count()
        write_new(out / "summary.json", s)
        print("[vnext-b0] " + json.dumps({"label": s["label"], "reasons": s["reasons"], "chosen_path": s["chosen_path"],
                                          "gpu_seconds": s["gpu_seconds"]}), flush=True)
        return 0 if s["label"] in ("B0_PASS", "B0_PASS_O_REVIEW") else 1

    b0m_rec = b0m()
    write_new(out / "b0m.json", b0m_rec)
    if b0m_rec["verdict"] != "PASS":
        return finish(b0m_rec=b0m_rec)

    def guarded(tag, cmd, env, timeout_s=None):
        nonlocal host_fault, aborted
        used = sum(p["t1"] - p["t0"] for p in plog)
        if used > GPU_BUDGET_S:
            aborted = "GPU budget of %d s used before %s" % (GPU_BUDGET_S, tag)
            return False
        foreign = foreign_compute_apps(env0)
        if foreign:
            aborted = "foreign CUDA process before %s: %s" % (tag, foreign)
            return False
        before = crash_count()
        rc, t0, t1 = run_process(cmd, env, out / ("process_%s.log" % tag), timeout_s)
        after = crash_count()
        plog.append({"tag": tag, "rc": rc, "t0": t0, "t1": t1, "crash_before": before, "crash_after": after})
        (out / "process_log.json").write_text(json.dumps(plog, indent=1))
        if before is None or after is None or after > before:
            host_fault = "%s: %s -> %s" % (tag, before, after)
            return False
        return True

    e_env = {k: v for k, v in env0.items() if not k.startswith(("VNEXT_", "NAVRL_"))}
    e_env.update(PYTHONPATH=str(ROOT), PYTHONNOUSERSITE="1")
    ok = guarded("b0e", [PYTHON, "-B", str(E_TOOL), "--device", "cuda:0", "--out", str(out / "b0e_equiv.json")], e_env,
                 E_TIMEOUT_S)
    e_rec = json.loads((out / "b0e_equiv.json").read_text()) if (out / "b0e_equiv.json").is_file() else None
    if not ok:
        return finish(e_rec, b0m_rec)
    for name, seed, ep, wall, over in main_arms(seeds[0]):
        if not guarded(tag_of(name, seed), launcher_cmd(name, seed, ep, wall), child_env(env0, runs_root, over)):
            return finish(e_rec, b0m_rec)
    s = analyse(out, seeds, e_rec=e_rec, b0m_rec=b0m_rec, process_log=plog, poll=list(poller.samples))
    path = s["chosen_path"]
    if path is None:
        return finish(e_rec, b0m_rec)
    for name, seed, ep, wall, over in tgt3_arms(path, seeds):
        if not guarded(tag_of(name, seed), launcher_cmd(name, seed, ep, wall), child_env(env0, runs_root, over)):
            return finish(e_rec, b0m_rec)
    return finish(e_rec, b0m_rec)


# ==== dry run (CPU) ======================================================================================================
FAKE_NVSMI = """#!/usr/bin/env bash
# fake nvidia-smi for the B0 driver's CPU dry run (no GPU is touched)
case "$*" in
  *query-compute-apps*) exit 0 ;;
  *query-gpu=name,memory.total*) echo "FAKE GPU (dry run), 8192 MiB" ;;
  *query-gpu=memory.used*) echo "${FAKE_NVSMI_MIB:-400}" ;;
  *) echo "fake nvidia-smi: $*" >&2; exit 1 ;;
esac
"""


def _synthetic_digest(path, n, k_max, seed, flip=None, sensed_from=None, farbar_from=None):
    """k = 1..k_max records; flip = (env, k) makes that env's hash differ from k on."""
    with open(path, "w") as fh:
        for k in range(1, k_max + 1):
            env = [hashlib.sha256(("%d/%d/%d" % (seed, e, k)).encode()).hexdigest()[:16] for e in range(n)]
            if flip is not None:
                for e in (flip[0] if isinstance(flip[0], (list, tuple, range)) else [flip[0]]):
                    if k >= flip[1]:
                        env[e] = "f" * 16
            sensed = [int(sensed_from is not None and e < n // 2 and k >= sensed_from) for e in range(n)]
            farbar = [int(farbar_from is not None and e % 4 == 0 and k >= farbar_from) for e in range(n)]
            fh.write(json.dumps({"k": k, "t": round(0.1 * (k - 1), 3), "h": "0" * 64, "env": env, "sensed": sensed,
                                 "farbar": farbar, "mode": [7 if k < 30 else 0] * n, "start": [0] * n}) + "\n")


def _synthetic_run(runs_root, tag, epochs, seed, step_s=4.0, vram_alloc=900, digest=None, verdict="COMPLETED",
                   constant=None, modes=None):
    d = pathlib.Path(runs_root) / tag
    d.mkdir(parents=True)
    lines = []
    for e in range(1, epochs + 1):
        lines += ["  epoch          : %d / %d" % (e, epochs), "  step time (s)  : %.4f" % (step_s + 0.01 * (e % 3))]
        lines.append("[vnext] steps=%d t=%.1f outcomes crash=3(0.300) contact=0(0.000) out_of_bounds=1(0.100) "
                     "success=0(0.000) safe_miss=0(0.000) timeout=6(0.600) final_reached=0(0.000) | per-env-step "
                     "interv=0.0100 scan=0.0600 latched=0.0000 | placement occluded=90 outfov=2 other=1 observe_band=0 "
                     "test_final=0 fallback=0 | terms/env-step clear=-0.0010 info=0.0100 | vram_max_alloc_mb=%d "
                     "vram_max_reserved_mb=%d | ms/obs critic=1.00 depth_model=0.50 emulator=0.40 pipeline=20.00 "
                     "render=10.00" % (32 * e, 3.2 * e, vram_alloc, vram_alloc + 100))
    (d / "train.log").write_text("\n".join(lines) + "\n")
    (d / "report.json").write_text(json.dumps({"verdict": verdict, "exit_code": 0 if verdict == "COMPLETED" else 1}))
    if digest is not None:
        _synthetic_digest(d / "obs_digest.jsonl", *digest)
    else:
        _synthetic_digest(d / "obs_digest.jsonl", 128, K_MAX, seed)
    names = ["mode_onehot[5]", "mode_onehot[6]"] + list(constant or [])
    (d / "obs_digest.jsonl.stats.json").write_text(json.dumps(
        {"actor": {"samples": 128 * 32 * epochs, "constant_dims": len(names), "constant_vector_fields": names,
                   "map_constant_cells": 12},
         "critic": {"samples": 128 * 32 * epochs, "constant_dims": 2, "constant_vector_fields": names,
                    "map_constant_cells": None}}))
    if modes is not None:
        with open(d / "obs_digest.jsonl", "a") as fh:
            fh.write(json.dumps({"k": 999, "env": ["x"] * 128, "sensed": [0] * 128, "farbar": [0] * 128,
                                 "mode": list(modes), "start": [0] * 128}) + "\n")
    return d


def synthetic_b0(out, seeds, variant="pass"):
    """A complete synthetic B0 folder for the analysis (dry run and tests). variant: pass | gt_leak | twin_fail |
    vram_over | host_fault | det_silent."""
    out = pathlib.Path(out)
    runs = out / "runs"
    runs.mkdir(parents=True)
    plog, t = [], 1000.0
    poll = []
    vram = 8000 if variant == "vram_over" else 6900
    for name, seed, ep, _, _ in main_arms(seeds[0]):
        tag = tag_of(name, seed)
        _synthetic_run(runs, tag, ep, seed, step_s=4.0 if "warp" in name else 4.5, modes=list(range(8)) * 16)
        plog.append({"tag": tag, "rc": 0, "t0": t, "t1": t + 100, "crash_before": 0, "crash_after": 0})
        poll += [(t + 1 + i, vram if i == 50 else 6000) for i in range(98)]
        t += 110
    n = 128
    for name, seed, ep, _, _ in tgt3_arms("warp", seeds):
        tag = tag_of(name, seed)
        dg = (n, K_MAX, seed)
        if name == "tgt3-A2" and variant == "twin_fail" and seed == seeds[1]:
            dg = (n, K_MAX, seed, (3, 10))
        if name == "tgt3-gt" and variant == "gt_leak":
            dg = (n, K_MAX, seed, (7, 20))
        if name == "tgt3-move":
            dg = (n, K_MAX, seed, None, 25, 30)
        if name == "tgt3-movefar5":
            dg = (n, K_MAX, seed, (list(range(40)), 2))
        if name in ("tgt3-Aobs", "tgt3-Aobs2", "tgt3-gtobs"):
            dg = (n, K_MAX, seed + 1, None, 2)
        if name == "tgt3-det":
            dg = (n, K_MAX, seed + 1, None if variant == "det_silent" else (list(range(60)), 3), 2)
        _synthetic_run(runs, tag, ep, seed, digest=dg)
        plog.append({"tag": tag, "rc": 0, "t0": t, "t1": t + 60, "crash_before": 0,
                     "crash_after": 1 if (variant == "host_fault" and name == "tgt3-move") else 0})
        poll += [(t + 1 + i, 6200) for i in range(58)]
        t += 70
    (out / "process_log.json").write_text(json.dumps(plog))
    with open(out / "vram_poll.csv", "w") as fh:
        fh.write("t_s,memory_used_mib\n" + "".join("%.3f,%d\n" % r for r in poll))
    (out / "b0e_equiv.json").write_text(json.dumps({"pass": True, "verdict": "E_PASS"}))
    (out / "b0m.json").write_text(json.dumps({"verdict": "PASS", "chosen": "centre"}))
    hf = None
    if variant == "host_fault":
        hf = "synthetic"
    return analyse(out, seeds, host_fault=hf)


def dry_run(out, seeds):
    if out.exists():
        raise SystemExit("vnext-b0: %s exists; refusing to overwrite" % out)
    out.mkdir(parents=True)
    rec = {"mode": "dry_run", "note": "CPU smoke of every B0 path that needs no GPU; not B0 evidence", "checks": {}}
    fake = out / "fakebin"
    fake.mkdir()
    (fake / "nvidia-smi").write_text(FAKE_NVSMI)
    (fake / "nvidia-smi").chmod(0o755)
    env = dict(os.environ, PATH=str(fake) + os.pathsep + os.environ.get("PATH", ""), CUDA_VISIBLE_DEVICES="")
    # 1 preflight (problems are expected before the commit; recorded, not fatal here)
    pre = preflight(env, real=False)
    rec["checks"]["preflight"] = pre
    # 2 VRAM poller against the fake nvidia-smi
    p = Poller(out / "vram_poll_fake.csv", env=env)
    p.start()
    time.sleep(1.2)
    p.stop()
    rows = read_poll(out / "vram_poll_fake.csv")
    rec["checks"]["poller"] = {"samples": len(rows), "ok": len(rows) >= 3 and all(m == 400 for _, m in rows)}
    # 3 B0-M (real computation, CPU)
    rec["checks"]["b0m"] = b0m()
    # 4 B0-E code path on Warp's CPU device
    e_env = {k: v for k, v in env.items() if not k.startswith(("VNEXT_", "NAVRL_"))}
    e_env.update(PYTHONPATH=str(ROOT), PYTHONNOUSERSITE="1")
    rc, t0, t1 = run_process([PYTHON, "-B", str(E_TOOL), "--device", "cpu", "--dry-run", "--out",
                              str(out / "b0e_cpu_dry.json")], e_env, out / "process_b0e_cpu.log", E_TIMEOUT_S)
    erec = json.loads((out / "b0e_cpu_dry.json").read_text()) if (out / "b0e_cpu_dry.json").is_file() else {}
    rec["checks"]["b0e_cpu"] = {"rc": rc, "verdict": erec.get("verdict"), "seconds": round(t1 - t0, 1)}
    # 5 B0-E refuses CUDA mode without the committed preregistration (no CUDA is touched: refusal comes first)
    r = subprocess.run([PYTHON, "-B", str(E_TOOL), "--device", "cuda:0", "--out", str(out / "never.json")], env=e_env,
                       capture_output=True, text=True, cwd=str(ROOT))
    rec["checks"]["b0e_refusal"] = {"rc": r.returncode, "refused": "refused" in (r.stderr + r.stdout)}
    # 6 launcher wiring: one b0 arm, CUDA hidden; the entry must refuse before Isaac Gym (uncommitted prereg / tree)
    name, seed, ep, wall, over = main_arms(seeds[0])[0]
    runs = out / "launcher_runs"
    rc, t0, t1 = run_process(launcher_cmd(name, seed, ep, wall), child_env(env, runs, over), out / "process_launcher.log")
    lr = read_run(runs / tag_of(name, seed))
    rec["checks"]["launcher_refusal"] = {"rc": rc, "entry_refused": lr.get("refused"),
                                         "report_verdict": (lr.get("report") or {}).get("verdict"),
                                         "alt_hold_vmax_passed": ALT_HOLD_VMAX}
    # 7 analysis on synthetic B0 folders: the PASS set and each negative variant must give its label
    expect = {"pass": "B0_PASS", "gt_leak": "B0_FAIL_GT", "twin_fail": "B0_LIMITED_NONDETERMINISTIC",
              "vram_over": "B0_FAIL_VRAM", "host_fault": "VOID_HOST_FAULT", "det_silent": "B0_LIMITED_GT_CONTROL"}
    got = {}
    for variant, label in expect.items():
        s = synthetic_b0(out / ("synthetic_" + variant), seeds, variant)
        got[variant] = {"label": s["label"], "expected": label, "ok": s["label"] == label}
    rec["checks"]["analysis_synthetic"] = got
    ok = (rec["checks"]["poller"]["ok"] and rec["checks"]["b0m"].get("verdict") == "PASS"
          and rec["checks"]["b0e_cpu"]["verdict"] == "E_PASS" and rec["checks"]["b0e_refusal"]["refused"]
          and rec["checks"]["launcher_refusal"]["entry_refused"] and rc != 0
          and all(v["ok"] for v in got.values()))
    rec["dry_run_ok"] = bool(ok)
    write_new(out / "dry_summary.json", rec)
    print("[vnext-b0] dry run: " + json.dumps({"ok": ok, "preflight_problems": len(pre["problems"]),
                                               "poller": rec["checks"]["poller"], "b0m": rec["checks"]["b0m"].get("chosen"),
                                               "b0e_cpu": rec["checks"]["b0e_cpu"]["verdict"],
                                               "launcher_refused": rec["checks"]["launcher_refusal"]["entry_refused"],
                                               "synthetic": {k: v["label"] for k, v in got.items()}}), flush=True)
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--analyse-only", action="store_true")
    ap.add_argument("--replacement", action="store_true", help="the one rerun after VOID_HOST_FAULT (seeds 69621/69622)")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out).expanduser().resolve()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit("vnext-b0: the output folder must be outside the repository")
    seeds = REPLACEMENT_SEEDS if a.replacement else SEEDS
    try:
        os.sched_setaffinity(0, DRIVER_CORES & os.sched_getaffinity(0) or DRIVER_CORES)
    except OSError:
        pass
    if a.dry_run:
        return dry_run(out, seeds)
    if a.analyse_only:
        s = analyse(out, seeds)
        n = 1
        while (out / ("summary_reanalysis_%d.json" % n)).exists():
            n += 1
        write_new(out / ("summary_reanalysis_%d.json" % n), s)
        print("[vnext-b0] " + json.dumps({"label": s["label"], "reasons": s["reasons"]}))
        return 0
    return real_run(out, seeds)


if __name__ == "__main__":
    sys.exit(main())
