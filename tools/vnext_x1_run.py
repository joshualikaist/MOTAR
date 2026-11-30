"""X1 memory benchmark runner (preregistration docs/plans/prereg_vnext_x1_v1_2026-11-30.md, amendment 1
docs/plans/prereg_vnext_x1_v1_amendment1_2026-11-30.md). CPU only.

Writes one JSON per cell to OUT/cells/<cell_id>.json (never overwritten; an existing cell is skipped, so a crashed run
resumes by running the same command again) and, at the end, a summary with the preregistered verdicts:
OUT/summary.json when all 26 cells of amendment 1 are present, otherwise OUT/summary_partial_NNN.json.

    CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=4 PYTHONNOUSERSITE=1 timeout -k 60 3h taskset -c 8-11 nice -n 10 \
        /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/vnext_x1_run.py --stage all --out <dir>

Cells sharing the ego arm and depth resolution run in one pass over the same frames (same results as separate runs;
tests/test_vnext_x1.py). The sealed seed range 61001-61032 is accepted only (amendment 1, review r1 P2-5, P3-3):
- with the preregistered settings (32 envs, 30 s), `--stage all`, no `--cell`, no `--allow-cuda`;
- from committed, unmodified source, preregistration and amendment, whose SHA-256 equal the table pinned in the
  amendment;
- once: the first sealed launch creates SEALED_MARKER exclusively and records its --out; any later sealed launch must
  name the same --out (resume) or is refused.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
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
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCE_FILES = ("motar_vnext/x1_memory.py", "motar_vnext/local_map.py", "motar_vnext/scene.py",
                "motar_vnext/geometry.py", "tools/vnext_x1_run.py")
PREREG = "docs/plans/prereg_vnext_x1_v1_2026-11-30.md"
AMENDMENT = "docs/plans/prereg_vnext_x1_v1_amendment1_2026-11-30.md"
RECORDS = (PREREG, AMENDMENT)
SEALED_MARKER = pathlib.Path.home() / "motar_tmp" / "vnext_20261130" / "x1" / "SEALED_61001-61032.opened"
STAGE_SETS = {"A": ("A",), "B": ("B",), "control": ("control",), "e0": ("e0",), "info": ("info",),
              "all": ("A", "control", "e0", "B", "info")}
FAULT_RE = re.compile(r"Machine check|segfault|general protection")
PIN_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|")


def sha256(path: pathlib.Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _git(*args) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=30,
                              check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def git_state() -> dict:
    head = _git("rev-parse", "HEAD")
    st = _git("status", "--porcelain", "--", *SOURCE_FILES, *RECORDS)
    tracked = {}
    for f in (*SOURCE_FILES, *RECORDS):
        tracked[f] = _git("ls-files", "--error-unmatch", f) is not None
    return {"head": head.strip() if head else None,
            "dirty_or_untracked": [ln[3:] for ln in (st or "").splitlines() if ln.strip()],
            "tracked": tracked}


def pinned_hashes(amendment: pathlib.Path) -> dict:
    """The `| `path` | `sha256` |` rows of the amendment's pinned-hash table."""
    try:
        text = amendment.read_text()
    except OSError:
        return {}
    pins = {}
    for ln in text.splitlines():
        mt = PIN_RE.match(ln.strip())
        if mt:
            pins[mt.group(1)] = mt.group(2)
    return pins


def pin_mismatches(pins: dict, root: pathlib.Path, required=SOURCE_FILES + (PREREG,)) -> list:
    """Files whose SHA-256 differs from the pin, or required files without a pin (empty list = all match)."""
    bad = [f for f in required if f not in pins]
    bad += [f for f, h in sorted(pins.items()) if sha256(root / f) != h]
    return bad


def sealed_open(marker: pathlib.Path, out: pathlib.Path, info: dict) -> tuple:
    """Open the sealed seeds once. The first call creates `marker` exclusively and records `out`; a later call with
    the same `out` is a resume (allowed); any other `out` is refused. Returns (ok, message)."""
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
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=False))
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink()


def select_cells(X, stage: str, patterns: list | None) -> list:
    stages = STAGE_SETS[stage]
    cells = [c for c in X.preregistered_cells() if c.stage in stages]
    if patterns:
        cells = [c for c in cells if any(fnmatch.fnmatchcase(c.cell_id, p) for p in patterns)]
    return cells


def _cuda_hidden() -> bool:
    return os.environ.get("CUDA_VISIBLE_DEVICES", None) in ("", "-1")


def load_cells(cell_dir: pathlib.Path, known: set) -> tuple:
    """Cell documents by id; files whose name is not a preregistered cell are listed, not read (review r1 P3-8)."""
    out, stray = {}, []
    for p in sorted(cell_dir.glob("*.json")):
        if p.stem not in known:
            stray.append(p.name)
            continue
        out[p.stem] = json.loads(p.read_text())
    return out, stray


def build_summary(X, cell_dir: pathlib.Path, run_config: dict) -> tuple:
    specs = {c.cell_id: c for c in X.preregistered_cells()}
    cells, stray = load_cells(cell_dir, set(specs))
    summaries, checks = {}, {}
    faulted, unrecorded = [], []
    for cid, d in cells.items():
        summaries[cid] = X.summarise_cell(d)
        summaries[cid]["map_update_ms_per_step"] = d.get("map_update_ms_per_step")
        checks[cid] = d["episodes"]
        b, a = d["run"].get("kernel_faults_before"), d["run"].get("kernel_faults_after")
        if b is None or a is None:
            unrecorded.append(cid)
        elif a > b:
            faulted.append(cid)
    cfg = X.X1Config(**{k: tuple(v) if isinstance(v, list) else v for k, v in run_config["config"].items()})
    ver = X.verdicts(summaries, specs, checks, cfg)
    ver["kernel_fault_cells"] = faulted
    ver["kernel_log_unrecorded_cells"] = unrecorded
    ver["stray_files_ignored"] = stray
    if faulted:                                  # AGENTS.md: host faults void a run
        ver["x1_validity"] = "VOID_HOST_FAULT"
    elif unrecorded and ver["x1_validity"] == "VALID":
        ver["x1_validity"] = "LIMITED_VALIDITY_KERNEL_LOG_UNRECORDED"
    if ver["x1_validity"] != "VALID":            # review r1 P2-10: no positive label next to a non-VALID run
        ver["stage_a_label"] = ver["stage_b_label"] = "NOT_INTERPRETED"
        ver["stage_a_recommended"] = []
    complete = not ver["missing_cells"]
    return {"schema": "x1_summary_v2", "created": dt.datetime.now().isoformat(timespec="seconds"),
            "run_config": run_config, "dev_run": run_config["dev_run"], "complete": complete,
            "status": ("DEV_RUN: development seeds or settings; not a preregistered result. " if run_config["dev_run"]
                       else "") + ("CONDITIONAL: verdicts are computed by the preregistered rules; an independent "
                                   "results review has not been done" if complete else "PARTIAL"),
            "cells": summaries, "verdicts": ver}, complete


def _fmt(x, spec="%.4f"):
    return "None" if x is None else spec % x


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=tuple(STAGE_SETS), default="all")
    ap.add_argument("--cell", action="append", default=None, help="cell id or glob (repeatable; development only)")
    ap.add_argument("--envs", type=int, default=32)
    ap.add_argument("--seed-base", type=int, default=61001)
    ap.add_argument("--episode-s", type=float, default=30.0, help="development only (preregistered: 30)")
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--threads", type=int, default=int(os.environ.get("OMP_NUM_THREADS", "4") or 4))
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-cuda", action="store_true", help="development only")
    ap.add_argument("--list", action="store_true", help="print the selected cells and exit")
    a = ap.parse_args(argv)

    if not a.allow_cuda and not _cuda_hidden():
        print("REFUSED: CPU only; set CUDA_VISIBLE_DEVICES=\"\" (or pass --allow-cuda)", file=sys.stderr)
        return 2
    import torch
    from motar_vnext import x1_memory as X
    mod_path = pathlib.Path(X.__file__).resolve()
    if ROOT not in mod_path.parents:              # review r1 P3-4: fail closed outside this worktree
        print("REFUSED: motar_vnext resolves to %s, outside %s" % (mod_path, ROOT), file=sys.stderr)
        return 2
    if not a.allow_cuda and torch.cuda.is_available():
        print("REFUSED: CUDA is visible", file=sys.stderr)
        return 2
    cells = select_cells(X, a.stage, a.cell)
    if a.list:
        for c in cells:
            print(c.cell_id)
        return 0
    if not cells:
        print("REFUSED: no cell selected", file=sys.stderr)
        return 2

    seeds = list(range(a.seed_base, a.seed_base + a.envs))
    pre = set(range(X.PREREG_SEED_BASE, X.PREREG_SEED_BASE + X.PREREG_ENVS))
    gs = git_state()
    sealed = bool(pre & set(seeds))
    out = pathlib.Path(os.path.expanduser(a.out))
    if sealed:
        problems = []
        if a.seed_base != X.PREREG_SEED_BASE or a.envs != X.PREREG_ENVS or a.episode_s != X.PREREG_EPISODE_S:
            problems.append("sealed seeds %d-%d need --envs 32 --seed-base 61001 --episode-s 30" % (min(pre), max(pre)))
        if a.stage != "all" or a.cell:
            problems.append("sealed seeds need --stage all without --cell")
        if a.allow_cuda:
            problems.append("--allow-cuda is not allowed with sealed seeds")
        if gs["head"] is None or gs["dirty_or_untracked"] or not all(gs["tracked"].values()):
            problems.append("source, preregistration and amendment must be committed and unmodified: %s"
                            % json.dumps(gs))
        bad = pin_mismatches(pinned_hashes(ROOT / AMENDMENT), ROOT)
        if bad:
            problems.append("SHA-256 differs from the amendment's pinned table: %s" % ", ".join(bad))
        if problems:
            for msg in problems:
                print("REFUSED: %s" % msg, file=sys.stderr)
            return 2
        ok, msg = sealed_open(SEALED_MARKER, out, {"head": gs["head"], "seeds": [min(pre), max(pre)]})
        print(("" if ok else "REFUSED: ") + msg, file=sys.stdout if ok else sys.stderr)
        if not ok:
            return 2

    cell_dir = out / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    if (out / "summary.json").exists():
        print("REFUSED: %s exists (run complete); use a new --out" % (out / "summary.json"), file=sys.stderr)
        return 2
    torch.set_num_threads(max(1, a.threads))
    cfg = replace(X.X1Config(), episode_s=float(a.episode_s))
    hashes = {f: sha256(ROOT / f) for f in (*SOURCE_FILES, *RECORDS)}
    run_config = {"envs": a.envs, "seed_base": a.seed_base, "episode_s": a.episode_s, "dev_run": not sealed,
                  "threads": a.threads, "batch": a.batch, "module": str(mod_path),
                  "config": asdict(cfg), "sha256": hashes}
    rc_path = out / "run_config.json"
    if rc_path.exists():
        old = json.loads(rc_path.read_text())
        if json.loads(json.dumps(run_config)) != old:
            print("REFUSED: %s differs from this invocation (seeds, settings, threads, batch or source hashes); "
                  "use a new --out" % rc_path, file=sys.stderr)
            return 2
    else:
        write_json_exclusive(rc_path, run_config)

    todo = [c for c in cells if not (cell_dir / ("%s.json" % c.cell_id)).exists()]
    skipped = [c.cell_id for c in cells if c not in todo]
    if skipped:
        print("skipping existing cells: %s" % ", ".join(skipped))
    groups = {}
    for c in todo:
        groups.setdefault((c.ego, c.downsample), []).append(c)
    indices = list(range(a.envs))
    try:
        affinity = sorted(os.sched_getaffinity(0))
    except AttributeError:
        affinity = None
    for (ego, ds), gcells in groups.items():
        print("group ego=%s downsample=%d cells=%s" % (ego, ds, [c.cell_id for c in gcells]), flush=True)
        kb = kernel_fault_count()
        started = dt.datetime.now().isoformat(timespec="seconds")
        w0 = time.time()
        res = X.run_group(seeds, indices, ego, ds, gcells, cfg, batch=a.batch, log=lambda s: print(s, flush=True))
        wall = time.time() - w0
        ka = kernel_fault_count()
        run = {"envs": a.envs, "seed_base": a.seed_base, "seeds": seeds, "episode_s": a.episode_s,
               "dev_run": not sealed, "started": started, "finished": dt.datetime.now().isoformat(timespec="seconds"),
               "group_wall_s": wall, "group_cells": [c.cell_id for c in gcells], "threads": a.threads,
               "batch": a.batch, "affinity": affinity, "git": gs, "sha256": hashes, "module": str(mod_path),
               "torch": torch.__version__, "python": platform.python_version(), "kernel_faults_before": kb,
               "kernel_faults_after": ka, "host_fault": (kb is not None and ka is not None and ka > kb),
               "kernel_log_unrecorded": (kb is None or ka is None)}
        for c in gcells:
            arm_ms = [b["arms"]["%s/%s" % (c.map_key, c.handling)]["update_ms_per_step"]
                      for b in res["timing"]["batches"]]
            doc = {"schema": "x1_cell_v2", "cell": asdict(c), "config": asdict(cfg), "run": run,
                   "episodes": res["episodes"], "metrics": res["cells"][c.cell_id], "timing": res["timing"],
                   "map_update_ms_per_step": sum(arm_ms) / len(arm_ms)}
            write_json_exclusive(cell_dir / ("%s.json" % c.cell_id), doc)
            sm = X.summarise_cell(doc)
            p1 = sm["primary_1m"]
            line = "  %s: 1.0 m FFR mean %s, event episodes %d/%d, bound %s, points %d/%d; cons %s" % (
                c.cell_id, _fmt(p1["mean"]), p1["event_episodes"], p1["n_episodes"], _fmt(p1["upper_bound"]),
                sm["num_1m"], sm["den_1m"], _fmt(sm["conservatism_1m_mean"], "%.3f"))
            pj = sm.get("post_jump_1m")
            if pj:
                line += "; post-jump FFR mean %s, event episodes %d/%d" % (_fmt(pj["mean"]), pj["event_episodes"],
                                                                       pj["n_episodes"])
            print(line, flush=True)                # numbers only: verdict labels come after the validity check
        if run["host_fault"]:                    # AGENTS.md: a kernel fault during a run voids it
            print("HOST FAULT (kernel count before %s, after %s): stopping" % (kb, ka), file=sys.stderr)
            return 3
        if run["kernel_log_unrecorded"]:
            print("WARNING: kernel log unreadable; cells marked LIMITED_VALIDITY", file=sys.stderr)

    summary, complete = build_summary(X, cell_dir, run_config)
    if complete:
        path = out / "summary.json"
    else:
        n = 1
        while (out / ("summary_partial_%03d.json" % n)).exists():
            n += 1
        path = out / ("summary_partial_%03d.json" % n)
    write_json_exclusive(path, summary)
    v = summary["verdicts"]
    print(json.dumps({"summary": str(path), "x1_validity": v["x1_validity"], "invalid_reasons": v["invalid_reasons"],
                      "stage_a_label": v["stage_a_label"], "stage_a_recommended": v["stage_a_recommended"],
                      "stage_b_label": v["stage_b_label"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
