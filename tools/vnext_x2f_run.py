"""X2-F safety-filter ladder runner (preregistration motar_vnext.x2f.PREREG_PATH). CPU only.

One cell = one (block, arm, requester, D variant, seed) bench batch. Each cell is written to OUT/cells/<cell_id>.json
(never overwritten; an existing cell is skipped, so a stopped run resumes with the same command). Several processes may
share one OUT (`--shard i/k`, disjoint cores); a per-cell O_EXCL lock prevents double work. When every selected cell is
present the analysis is written (OUT/summary.json for the sealed set, OUT/summary_validation.json for the validation
set; otherwise a numbered partial summary).

    CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=4 PYTHONNOUSERSITE=1 timeout -k 60 12h taskset -c 14-17 nice -n 10 \\
        /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/vnext_x2f_run.py --set sealed --out <dir> [--shard 1/3]

Seed sets: `--set sealed` (62001-62008, 32 envs, 60 s), `--set validation` (62105-62108, 8 envs; r3 after option A — the r2 seeds 62101-62104 are refused), `--set dev` (any other
seeds via --seed-base; development only). The sealed seeds are accepted only:
- with the preregistered settings (32 envs, 60 s, all sealed cells, no --cell, no --allow-cuda);
- from committed, unmodified sources and preregistration whose SHA-256 equal the preregistration's pinned table;
- once: the first sealed launch creates SEALED_MARKER exclusively (O_EXCL) and records --out; a later sealed launch must
  name the same --out (resume, or another shard) or is refused.
Host faults: the kernel's Machine check / segfault / general protection count is read before and after each cell; an
increase is recorded in the cell and stops the process (rc 3); the analysis then reads VOID_HOST_FAULT.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import datetime as dt
import fnmatch
import hashlib
import json
import os
import pathlib
import platform
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCE_FILES = ("motar_vnext/__init__.py", "motar_vnext/bench.py", "motar_vnext/belief.py",
                "motar_vnext/detector_emulator.py", "motar_vnext/geometry.py", "motar_vnext/local_map.py",
                "motar_vnext/obs_builder.py", "motar_vnext/outcome_reward.py", "motar_vnext/pipeline.py",
                "motar_vnext/planner_a.py", "motar_vnext/safety_filter.py", "motar_vnext/scene.py",
                "motar_vnext/x2f.py", "aerial_gym/task/navrl_task/speed_governor.py", "tools/vnext_x2f_run.py",
                "tools/vnext_x2f_analyse.py")
SEALED_MARKER = pathlib.Path.home() / "motar_tmp" / "vnext_20261130" / "filter_v2" / "x2f" / "SEALED_62001-62008.opened"
FAULT_RE = re.compile(r"Machine check|segfault|general protection")
PIN_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|")


def sha256(path: pathlib.Path) -> str | None:
    try:
        return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _git(*args) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=30,
                              check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def git_state(prereg: str) -> dict:
    head = _git("rev-parse", "HEAD")
    st = _git("status", "--porcelain", "--", *SOURCE_FILES, prereg)
    tracked = {f: _git("ls-files", "--error-unmatch", f) is not None for f in (*SOURCE_FILES, prereg)}
    return {"head": head.strip() if head else None,
            "dirty_or_untracked": [ln[3:] for ln in (st or "").splitlines() if ln.strip()], "tracked": tracked}


def pinned_hashes(prereg_path: pathlib.Path) -> dict:
    """The `| `path` | `sha256` |` rows of the preregistration's pin table."""
    try:
        text = pathlib.Path(prereg_path).read_text()
    except OSError:
        return {}
    pins = {}
    for ln in text.splitlines():
        mt = PIN_RE.match(ln.strip())
        if mt:
            pins[mt.group(1)] = mt.group(2)
    return pins


def pin_mismatches(pins: dict, root: pathlib.Path, required=SOURCE_FILES) -> list:
    """Required files without a pin, or pinned files whose SHA-256 differs (empty list = all match)."""
    bad = [f for f in required if f not in pins]
    bad += [f for f, h in sorted(pins.items()) if sha256(root / f) != h]
    return bad


def sealed_open(marker: pathlib.Path, out: pathlib.Path, info: dict) -> tuple:
    """Open the sealed seeds once (O_EXCL marker recording `out`); the same `out` later = resume / another shard."""
    out_s = str(pathlib.Path(out).resolve())
    marker = pathlib.Path(marker)
    marker.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(marker), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        try:
            rec = json.loads(marker.read_text())
        except (OSError, ValueError):
            return False, "sealed marker %s unreadable: refusing" % marker
        if rec.get("out") == out_s:
            return True, "resume of the sealed run in %s" % out_s
        return False, "sealed seeds already opened into %s (marker %s)" % (rec.get("out"), marker)
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps({**info, "out": out_s, "opened": dt.datetime.now().isoformat(timespec="seconds")}))
    return True, "sealed seeds opened into %s" % out_s


def kernel_fault_count() -> int | None:
    try:
        out = subprocess.run(["journalctl", "-k", "-b", "0", "--no-pager"], capture_output=True, text=True,
                             timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return sum(1 for ln in out.splitlines() if FAULT_RE.search(ln))


def write_json_exclusive(path: pathlib.Path, obj) -> None:
    """Write obj to path; FileExistsError if path exists (never overwrites, also not in a race)."""
    path = pathlib.Path(path)
    if path.exists():
        raise FileExistsError(str(path))
    tmp = path.with_name(".%s.tmp.%d" % (path.name, os.getpid()))
    tmp.write_text(json.dumps(obj, indent=1))
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink()


def take_lock(lock: pathlib.Path) -> bool:
    """Per-cell O_EXCL lock holding this pid; a lock of a dead process is taken over."""
    for _ in range(2):
        try:
            fd = os.open(str(lock), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(fd, "w") as fh:
                fh.write(str(os.getpid()))
            return True
        except FileExistsError:
            try:
                pid = int(lock.read_text().strip() or "0")
            except (OSError, ValueError):
                pid = 0
            alive = False
            if pid > 0:
                try:
                    os.kill(pid, 0)
                    alive = True
                except OSError:
                    alive = False
            if alive:
                return False
            try:
                lock.unlink()
            except OSError:
                return False
    return False


def _cuda_hidden() -> bool:
    return os.environ.get("CUDA_VISIBLE_DEVICES", None) in ("", "-1")


def parse_shard(s: str | None) -> tuple:
    if not s:
        return 1, 1
    i, k = (int(x) for x in s.split("/"))
    if not (1 <= i <= k):
        raise ValueError("--shard i/k with 1 <= i <= k")
    return i, k


def select_cells(X, which: str, patterns, seed_base: int | None, n_seeds: int | None) -> list:
    if which == "dev":
        base = X.preregistered_cells("validation")
        seeds = list(range(seed_base, seed_base + (n_seeds or 1)))
        seen, cells = set(), []
        for c in base:
            for s in seeds:
                cc = X.Cell(c.block, c.arm, c.requester, s, c.dvar)
                if cc.cell_id not in seen:
                    seen.add(cc.cell_id)
                    cells.append(cc)
    else:
        cells = X.preregistered_cells(which)
    if patterns:
        cells = [c for c in cells if any(fnmatch.fnmatchcase(c.cell_id, p) for p in patterns)]
    return cells


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=("sealed", "validation", "dev"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cell", action="append", default=None, help="cell id glob (repeatable; not with --set sealed)")
    ap.add_argument("--envs", type=int, default=None, help="default: 32 sealed, 8 validation / dev")
    ap.add_argument("--episode-s", type=float, default=None, help="development only (preregistered: 60)")
    ap.add_argument("--seed-base", type=int, default=1, help="--set dev only")
    ap.add_argument("--n-seeds", type=int, default=1, help="--set dev only")
    ap.add_argument("--shard", default=None, help="i/k: this process runs every k-th cell starting at i")
    ap.add_argument("--threads", type=int, default=int(os.environ.get("OMP_NUM_THREADS", "4") or 4))
    ap.add_argument("--allow-cuda", action="store_true", help="development only")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-summary", action="store_true", help="do not write the analysis at the end")
    a = ap.parse_args(argv)

    if not a.allow_cuda and not _cuda_hidden():
        print("REFUSED: CPU only; set CUDA_VISIBLE_DEVICES=\"\"", file=sys.stderr)
        return 2
    import torch
    from motar_vnext import x2f as X
    mod_path = pathlib.Path(X.__file__).resolve()
    if ROOT not in mod_path.parents:              # worktree import hazard: fail closed
        print("REFUSED: motar_vnext resolves to %s, outside %s" % (mod_path, ROOT), file=sys.stderr)
        return 2
    if not a.allow_cuda and torch.cuda.is_available():
        print("REFUSED: CUDA is visible", file=sys.stderr)
        return 2
    shard = parse_shard(a.shard)
    envs = a.envs if a.envs is not None else (X.SEALED_ENVS if a.set == "sealed" else X.VALIDATION_ENVS)
    episode_s = a.episode_s if a.episode_s is not None else X.EPISODE_S
    cells = select_cells(X, a.set, a.cell, a.seed_base, a.n_seeds)
    if a.list:
        for c in cells:
            print(c.cell_id)
        return 0
    if not cells:
        print("REFUSED: no cell selected", file=sys.stderr)
        return 2
    sealed_seeds = set(X.SEALED_SEEDS)
    touches_sealed = any(c.seed in sealed_seeds for c in cells)
    if touches_sealed and a.set != "sealed":
        print("REFUSED: sealed seeds %d-%d only with --set sealed" % (min(sealed_seeds), max(sealed_seeds)),
              file=sys.stderr)
        return 2
    if any(c.seed in set(X.RETIRED_VALIDATION_SEEDS) for c in cells):
        print("REFUSED: seeds %d-%d were the r2 validation seeds (looked at); not reused"
              % (min(X.RETIRED_VALIDATION_SEEDS), max(X.RETIRED_VALIDATION_SEEDS)), file=sys.stderr)
        return 2
    if a.set == "dev" and any(c.seed in set(X.VALIDATION_SEEDS) for c in cells):
        print("REFUSED: validation seeds only with --set validation", file=sys.stderr)
        return 2
    gs = git_state(X.PREREG_PATH)
    out = pathlib.Path(os.path.expanduser(a.out))
    if a.set == "sealed":
        problems = []
        if envs != X.SEALED_ENVS or episode_s != X.EPISODE_S:
            problems.append("sealed seeds need --envs %d --episode-s %g" % (X.SEALED_ENVS, X.EPISODE_S))
        if a.cell:
            problems.append("sealed seeds need every preregistered cell (no --cell)")
        if a.allow_cuda:
            problems.append("--allow-cuda is not allowed with sealed seeds")
        if gs["head"] is None or gs["dirty_or_untracked"] or not all(gs["tracked"].values()):
            problems.append("sources and preregistration must be committed and unmodified: %s" % json.dumps(gs))
        bad = pin_mismatches(pinned_hashes(ROOT / X.PREREG_PATH), ROOT)
        if bad:
            problems.append("SHA-256 differs from the preregistration's pinned table: %s" % ", ".join(bad))
        if problems:
            for msg in problems:
                print("REFUSED: %s" % msg, file=sys.stderr)
            return 2
        ok, msg = sealed_open(SEALED_MARKER, out, {"head": gs["head"], "seeds": [min(sealed_seeds),
                                                                                 max(sealed_seeds)],
                                                   "prereg_sha256": sha256(ROOT / X.PREREG_PATH)})
        print(("" if ok else "REFUSED: ") + msg, file=sys.stdout if ok else sys.stderr)
        if not ok:
            return 2

    cell_dir = out / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    summary_name = {"sealed": "summary.json", "validation": "summary_validation.json", "dev": "summary_dev.json"}[a.set]
    if (out / summary_name).exists():
        print("REFUSED: %s exists (run complete); use a new --out" % (out / summary_name), file=sys.stderr)
        return 2
    torch.set_num_threads(max(1, a.threads))
    hashes = {f: sha256(ROOT / f) for f in (*SOURCE_FILES, X.PREREG_PATH)}
    run_config = {"set": a.set, "envs": envs, "episode_s": episode_s, "seed_base": a.seed_base if a.set == "dev" else None,
                  "n_seeds": a.n_seeds if a.set == "dev" else None, "cells": [c.cell_id for c in cells],
                  "module": str(mod_path), "sha256": hashes, "d_layer": X.D_LAYER, "bench_common": X.BENCH_COMMON,
                  "torch": torch.__version__, "threads": a.threads}      # every shard: same threads (bitwise results)
    rc_path = out / "run_config.json"
    if rc_path.exists():
        old = json.loads(rc_path.read_text())
        if json.loads(json.dumps(run_config)) != old:
            print("REFUSED: %s differs from this invocation (cells, settings or source hashes); use a new --out"
                  % rc_path, file=sys.stderr)
            return 2
    else:
        try:
            write_json_exclusive(rc_path, run_config)
        except FileExistsError:                   # another shard wrote it first: compare
            if json.loads(json.dumps(run_config)) != json.loads(rc_path.read_text()):
                print("REFUSED: run_config differs from another shard's", file=sys.stderr)
                return 2
    i, k = shard
    mine = [c for n, c in enumerate(cells) if n % k == i - 1]
    try:
        affinity = sorted(os.sched_getaffinity(0))
    except AttributeError:
        affinity = None
    for c in mine:
        path = cell_dir / ("%s.json" % c.cell_id)
        if path.exists():
            continue
        lock = cell_dir / (".%s.lock" % c.cell_id)
        if not take_lock(lock):
            print("skip (locked by another process): %s" % c.cell_id, flush=True)
            continue
        try:
            if path.exists():
                continue
            kb = kernel_fault_count()
            started = dt.datetime.now().isoformat(timespec="seconds")
            ep, facts, cfg = X.run_cell(c, envs, episode_s)
            ka = kernel_fault_count()
            run = {**facts, "envs": envs, "episode_s": episode_s, "started": started,
                   "finished": dt.datetime.now().isoformat(timespec="seconds"), "threads": a.threads,
                   "affinity": affinity, "shard": "%d/%d" % shard, "pid": os.getpid(), "git": gs, "sha256": hashes,
                   "module": str(mod_path), "torch": torch.__version__, "python": platform.python_version(),
                   "kernel_faults_before": kb, "kernel_faults_after": ka,
                   "host_fault": (kb is not None and ka is not None and ka > kb),
                   "kernel_log_unrecorded": (kb is None or ka is None), "set": a.set}
            doc = {"schema": "x2f_cell_v1", "cell": {**asdict(c), "cell_id": c.cell_id}, "config": X.config_dict(cfg),
                   "run": run, "episodes": ep}
            write_json_exclusive(path, doc)
            n = ep["n"]
            print("%s: crash %d deadlock %d final %d timeout %d of %d; %.0f ms/step, %d steps" % (
                c.cell_id, sum(ep["crash"]), sum(ep["deadlock"]), sum(ep["final_reached"]), sum(ep["timeout"]), n,
                facts["ms_per_step"], facts["steps"]), flush=True)
            if run["host_fault"]:
                print("HOST FAULT (kernel count before %s, after %s): stopping" % (kb, ka), file=sys.stderr)
                return 3
        finally:
            try:
                lock.unlink()
            except OSError:
                pass
    if a.no_summary:
        return 0
    return load_analysis().write_summary(out, a.set, quiet=False)


def load_analysis():
    """tools/vnext_x2f_analyse.py of this worktree, loaded by path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_vnext_x2f_analyse", ROOT / "tools" / "vnext_x2f_analyse.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


if __name__ == "__main__":
    sys.exit(main())
