"""X2-F analysis: reads OUT/cells/*.json written by tools/vnext_x2f_run.py and writes the preregistered summary.

    PYTHONNOUSERSITE=1 /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/vnext_x2f_analyse.py --out <dir> \\
        [--set sealed|validation|dev] [--print]

Sealed set: metrics per (arm, requester), validity checks V1-V6 and the decision rules D2-D5 (motar_vnext.x2f.decisions);
complete -> OUT/summary.json, else OUT/summary_partial_NNN.json. Validation / dev sets: metrics and the D-layer variant
contrasts (no decision) -> summary_validation.json / summary_dev.json (or numbered partials). Files are never
overwritten. Cells whose name is not a selected cell are listed and ignored. OUT/preflight.json (written by the launch
procedure: {"tests_pass": bool, ...}) feeds validity check V5; without it the run is at most LIMITED_VALIDITY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _write_exclusive(path: pathlib.Path, obj) -> None:
    if path.exists():
        raise FileExistsError(str(path))
    tmp = path.with_name(".%s.tmp.%d" % (path.name, os.getpid()))
    tmp.write_text(json.dumps(obj, indent=1))
    try:
        os.link(tmp, path)
    finally:
        tmp.unlink()


def load(out: pathlib.Path, which: str):
    from motar_vnext import x2f as X
    rc_path = out / "run_config.json"
    rc = json.loads(rc_path.read_text()) if rc_path.exists() else {}
    wanted = list(rc.get("cells") or [c.cell_id for c in X.preregistered_cells(which if which != "dev"
                                                                                else "validation")])
    cells, stray, meta = [], [], {}
    for p in sorted((out / "cells").glob("*.json")):
        if p.stem not in wanted:
            stray.append(p.name)
            continue
        d = json.loads(p.read_text())
        cells.append(d)
        meta[p.stem] = d["run"]
    missing = [c for c in wanted if c not in meta]
    return cells, meta, stray, missing, rc


def build(out: pathlib.Path, which: str) -> tuple:
    from motar_vnext import x2f as X
    cells, meta, stray, missing, rc = load(out, which)
    groups = X.group_episodes(cells)
    pre_path = out / "preflight.json"
    preflight = json.loads(pre_path.read_text()) if pre_path.exists() else None
    dev = (which != "sealed") or bool(rc and rc.get("set") != "sealed")
    body = {"schema": "x2f_summary_v1", "created": dt.datetime.now().isoformat(timespec="seconds"), "set": which,
            "run_config": rc, "cells_present": len(cells), "cells_missing": missing, "stray_files_ignored": stray,
            "host_fault_cells": [k for k, m in meta.items() if m.get("host_fault")],
            "kernel_log_unrecorded_cells": [k for k, m in meta.items() if m.get("kernel_log_unrecorded")],
            "ms_per_step": {k: m.get("ms_per_step") for k, m in meta.items()},
            "wall_s_total": sum(m.get("wall_s", 0.0) for m in meta.values())}
    if which == "sealed":
        res = X.decisions(groups, meta, preflight)
        body["status"] = ("CONDITIONAL: labels computed by the preregistered rules; an independent results review has "
                          "not been done" if not missing else "PARTIAL: cells missing; no label is interpreted")
        if dev:
            body["status"] = "DEV_RUN: not the sealed set. " + body["status"]
        body.update(res)
    else:
        body["status"] = ("VALIDATION: seeds %d-%d; never reported as results" % (min(X.VALIDATION_SEEDS), max(X.VALIDATION_SEEDS)) if which == "validation"
                          else "DEV_RUN: development seeds; not a result")
        body.update(X.validation_summary(groups))
    return body, not missing


def write_summary(out, which: str, quiet: bool = True) -> int:
    out = pathlib.Path(os.path.expanduser(str(out)))
    body, complete = build(out, which)
    name = {"sealed": "summary", "validation": "summary_validation", "dev": "summary_dev"}[which]
    path = out / ("%s.json" % name)
    stem = name + ("_dup" if complete else "_partial")       # dup: another shard wrote the complete summary first
    if not complete or path.exists():
        n = 1
        while (out / ("%s_%03d.json" % (stem, n))).exists():
            n += 1
        path = out / ("%s_%03d.json" % (stem, n))
    try:
        _write_exclusive(path, body)
    except FileExistsError:                                   # lost a race with another shard: never overwrite
        n = 1
        while (out / ("%s_race_%03d.json" % (name, n))).exists():
            n += 1
        path = out / ("%s_race_%03d.json" % (name, n))
        _write_exclusive(path, body)
    if not quiet:
        short = {"summary": str(path), "complete": complete, "missing": len(body["cells_missing"]),
                 "host_fault_cells": body["host_fault_cells"]}
        for k in ("validity", "validity_problems"):
            if k in body:
                short[k] = body[k]
        for k in ("D2", "D3", "D4"):
            if k in body and isinstance(body[k], dict):
                short[k] = body[k].get("label")
        print(json.dumps(short, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--set", choices=("sealed", "validation", "dev"), default=None)
    ap.add_argument("--print", action="store_true", help="print the summary instead of writing it")
    a = ap.parse_args(argv)
    out = pathlib.Path(os.path.expanduser(a.out))
    which = a.set
    if which is None:
        rc_path = out / "run_config.json"
        which = json.loads(rc_path.read_text()).get("set", "sealed") if rc_path.exists() else "sealed"
    if a.print:
        body, _ = build(out, which)
        print(json.dumps(body, indent=1))
        return 0
    return write_summary(out, which, quiet=False)


if __name__ == "__main__":
    sys.exit(main())
