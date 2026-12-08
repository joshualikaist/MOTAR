#!/usr/bin/env python3
"""One runner for vNext evaluation experiments on a trained actor.

An experiment is a short spec (`Experiment` in a file under tools/vnext_lab_specs/), not a driver script. The spec
says only what is particular to the experiment:

- the actor (checkpoint path, file SHA-256, loaded-state digest; kind 'full' = a full PPO state of
  vnext_reward_contrast.save_full, 'weights' = an actor file of student.save_checkpoint), per experiment or per arm;
- the plan whose validation population, rules and resources it uses (`watch_v1` or `search_reward_v1`);
- the arms: which validation cells, planner and safety-filter overrides, episode length, an evaluation-only search
  speed floor, and who commands the vehicle (`policy`, `planner` = planner A motion, `spin` = hover and yaw at the
  maximum rate);
- optional read-only recorders (per-step observers that write their own files);
- what each arm must reproduce (a reference record or cell folder), and whether a mismatch stops the run.

The runner owns everything else, the part every k24-era driver copied: clean-source check, schema/import/determinism
guards, resources, prepared-scene store, actor digest, the cell loop (`vnext_success_replay.cell`), parity against
the references, kernel fault counts and one summary (LAB_SUMMARY.json) rewritten after every cell.

    PYTHONPATH=$PWD python -B tools/vnext_lab.py k24_port_check --list             # show the spec, run nothing
    PYTHONPATH=$PWD python -B tools/vnext_lab.py k24_port_check --out DIR --head SHA
    PYTHONPATH=$PWD python -B tools/vnext_lab.py search_v1_g0 --out DIR/smoke_x --smoke  # 32 envs, 60 steps

A spec may define build(params) instead of EXPERIMENT; its launch parameters come from --param KEY=VALUE and a run
refuses any left unset. --resume continues an unfinished run in the same folder after its last completed cell (same
spec bytes, description and source).

A run (not --smoke) needs a clean tree at --head, a spec committed under tools/vnext_lab_specs/, an output folder
outside every Git worktree, and every must-match arm with at least one cell. A smoke run writes only to a folder whose
name starts with "smoke" and is never evidence. Run caps (timeout -k, prlimit, taskset, nice) stay with the launcher,
as in docs/OPERATIONS.md.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Optional

REPO = Path(__file__).resolve().parents[1]
SPECS = REPO / "tools" / "vnext_lab_specs"
COMMANDS = ("policy", "planner", "spin")
SMOKE_ENVS, SMOKE_STEPS = 32, 60
OK_STATUS = ("COMPLETE", "SMOKE_DONE")
ACTOR_KINDS = ("full", "weights")
PLANS = ("watch_v1", "search_reward_v1")
UNSET = "<unset:%s>"
BENCH_OVERRIDES = ("moving_obstacles", "moving_obstacle_draws")


# ---------------------------------------------------------------------------------------------- spec objects

@dataclasses.dataclass(frozen=True)
class Actor:
    path: str
    sha256: str        # of the checkpoint file
    digest: str        # vnext_reward_contrast.tensor_digest of the loaded actor state
    kind: str = "full"

    def __post_init__(self):
        if self.kind not in ACTOR_KINDS:
            raise ValueError("actor kind must be one of %s" % (ACTOR_KINDS,))


@dataclasses.dataclass(frozen=True)
class Reference:
    """Cells an arm is compared with. `path` is either a validation record (a JSON file whose `cells` list holds
    per_env, scene_digest and, if recorded, observation_digest) or a folder of cell folders; then `tag` names the
    cell folder, with {i} for the cell index (for example 'C_{i}')."""
    path: str
    tag: str = ""
    label: str = ""

    def __post_init__(self):
        if not self.path.endswith(".json") and "{i}" not in self.tag:
            raise ValueError("folder reference %s needs a tag with {i}" % self.path)

    def load(self, i: int) -> dict:
        path = Path(self.path)
        if path.suffix == ".json":
            cell, file = json.loads(path.read_text())["cells"][i], path
            source = "%s cells[%d]" % (path, i)
        else:
            file = source = path / self.tag.format(i=i) / "RESULT.json"
            cell = json.loads(source.read_text())
        return dict(per_env=cell["per_env"], scene_digest=cell.get("scene_digest"),
                    observation_digest=cell.get("observation_digest"), source=str(source),
                    sha256=sha256(file))


@dataclasses.dataclass(frozen=True)
class Arm:
    name: str
    cells: tuple                                         # indices into the plan's validation population
    planner: dict = dataclasses.field(default_factory=dict)   # planner_a.PlannerConfig overrides
    filter: dict = dataclasses.field(default_factory=dict)    # safety_filter.FilterConfig overrides (student bench)
    command: str = "policy"                              # policy | planner | spin
    reference: Optional[Reference] = None
    must_match: bool = False                             # stop the run if a cell differs from the reference
    actor: Optional[Actor] = None                        # None = the experiment's actor
    episode_s: Optional[float] = None                    # None = the plan's schedule steps
    search_speed_floor_mps: Optional[float] = None       # evaluation only (bench.search_speed_floor); None = off
    moving_obstacles: Optional[int] = None               # BenchConfig override; None = the plan's bench config
    moving_obstacle_draws: Optional[int] = None          # BenchConfig override (needs moving_obstacles 0)

    def __post_init__(self):
        if self.command not in COMMANDS:
            raise ValueError("arm %s: command must be one of %s" % (self.name, COMMANDS))
        if self.episode_s is not None and not (math.isfinite(self.episode_s) and self.episode_s > 0):
            raise ValueError("arm %s: episode_s must be positive" % self.name)
        if self.search_speed_floor_mps is not None and not (
                math.isfinite(self.search_speed_floor_mps) and self.search_speed_floor_mps > 0):
            raise ValueError("arm %s: search_speed_floor_mps must be None or positive" % self.name)
        for key in ("moving_obstacles", "moving_obstacle_draws"):
            value = getattr(self, key)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("arm %s: %s must be None or a nonnegative integer" % (self.name, key))
        if self.moving_obstacle_draws and self.moving_obstacles != 0:
            raise ValueError("arm %s: moving_obstacle_draws needs moving_obstacles 0" % self.name)
        if self.must_match and self.reference is None:
            raise ValueError("arm %s: must_match needs a reference" % self.name)
        if not self.cells:
            raise ValueError("arm %s: no cells" % self.name)


class Recorder:
    """Read-only per-step observer. Override what you need; never write back to any run state."""
    name = "recorder"

    def install(self):                           # patch library functions here; restore them in uninstall
        pass

    def uninstall(self):
        pass

    def begin_cell(self, arm: Arm, tag: str, spec: dict):
        pass

    def on_request(self, step, out, pipe, sim):  # after the actor ran, before the arm's command is applied
        pass

    def end_cell(self, cell_dir: Path) -> dict:  # write files into cell_dir; return fields for the cell record
        return {}


@dataclasses.dataclass(frozen=True)
class Experiment:
    name: str
    question: str
    actor: Optional[Actor]
    arms: tuple
    telemetry_keys: Optional[tuple] = None       # None saves every telemetry column (vnext_success_replay.cell)
    recorders: tuple = ()
    parameters: dict = dataclasses.field(default_factory=dict)   # experiment constants, copied into the summary
    plan: str = "watch_v1"
    episode_extras: bool = False                 # vnext_success_replay.cell per_env_extra and crash classes
    resources: dict = dataclasses.field(default_factory=dict)    # overrides of existing plan["resources"] keys

    def __post_init__(self):
        names = [a.name for a in self.arms]
        if len(set(names)) != len(names):
            raise ValueError("duplicate arm names %s" % names)
        if self.plan not in PLANS:
            raise ValueError("plan must be one of %s" % (PLANS,))
        if self.actor is None and any(a.actor is None for a in self.arms):
            raise ValueError("every arm needs an actor when the experiment has none")


# ---------------------------------------------------------------------------------------------- helpers

def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_nan(x):
    """Non-finite floats become null, as in the cell records."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: clean_nan(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean_nan(v) for v in x]
    return x


def write_json(path: Path, obj) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as f:
        f.write(json.dumps(clean_nan(obj), indent=1, default=str, allow_nan=False))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def ndiff(a: dict, b: dict) -> dict:
    """Per-key count of differing per-env entries (length differences count too)."""
    return {k: sum(x != y for x, y in zip(a.get(k) or [], b.get(k) or []))
            + abs(len(a.get(k) or []) - len(b.get(k) or [])) for k in sorted(set(a) | set(b))}


def compare(saved: dict, ref: dict) -> dict:
    nd = ndiff(saved["per_env"], ref["per_env"])
    obs = None if ref["observation_digest"] is None else saved.get("observation_digest") == ref["observation_digest"]
    scene = saved.get("scene_digest") == ref["scene_digest"]
    per_env = not any(nd.values())
    checked = ["per_env", "scene_digest"] + ([] if obs is None else ["observation_digest"])
    return dict(reference=ref["source"], reference_sha256=ref.get("sha256"), checked=checked, per_env_equal=per_env, scene_equal=scene,
                observation_digest_equal=obs, n_diff={k: v for k, v in nd.items() if v},
                match=per_env and scene and obs is not False)


def launch_parameter(params: dict, name: str) -> str:
    """A spec's launch parameter; a missing one becomes a placeholder that run() refuses."""
    return str(params[name]) if name in params else UNSET % name


def unset_parameters(exp: Experiment) -> list:
    text = json.dumps(describe(exp))
    return sorted(set(part.split(">")[0] for part in text.split("<unset:")[1:]))


def load_spec(name_or_path: str, params: Optional[dict] = None):
    path = Path(name_or_path)
    if not path.suffix:
        path = SPECS / (name_or_path + ".py")
    spec = importlib.util.spec_from_file_location("vnext_lab_spec_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    params = dict(params or {})
    if hasattr(module, "build"):
        unknown = sorted(set(params) - set(getattr(module, "PARAMETERS", ())))
        if unknown:
            raise ValueError("%s has no launch parameters %s" % (path, unknown))
        experiment = module.build(params)
    elif params:
        raise ValueError("%s takes no launch parameters" % path)
    else:
        experiment = getattr(module, "EXPERIMENT", None)
    if not isinstance(experiment, Experiment):
        raise ValueError("%s defines no EXPERIMENT" % path)
    return experiment, path.resolve()


def spec_problem(path: Path) -> Optional[str]:
    """Why a spec cannot carry a run (None if it can): it must sit in SPECS and be tracked by Git."""
    path = Path(path).resolve()
    if path.parent != SPECS.resolve():
        return "spec is not in %s" % SPECS
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", str(path)], cwd=REPO,
                             capture_output=True, text=True, timeout=60)
    return None if tracked.returncode == 0 else "spec is not tracked by Git"


def bench_overrides(arm: Arm) -> dict:
    """The BenchConfig fields an arm sets (SI.bench_cfg is patched with them for the arm's scenes and cells)."""
    d = {} if arm.episode_s is None else dict(episode_s=arm.episode_s)
    d.update({k: getattr(arm, k) for k in BENCH_OVERRIDES if getattr(arm, k) is not None})
    return d


def describe(exp: Experiment) -> dict:
    d = dict(name=exp.name, question=exp.question, actor=None if exp.actor is None else dataclasses.asdict(exp.actor),
             telemetry_keys=exp.telemetry_keys, recorders=[r.name for r in exp.recorders],
             parameters=exp.parameters,
             arms=[dict(name=a.name, cells=list(a.cells), command=a.command, planner=a.planner, filter=a.filter,
                        reference=None if a.reference is None else dataclasses.asdict(a.reference),
                        must_match=a.must_match) for a in exp.arms])
    if exp.plan != "watch_v1" or exp.episode_extras:
        d.update(plan=exp.plan, episode_extras=exp.episode_extras)
    if exp.resources:
        d["resources"] = exp.resources
    for a, row in zip(exp.arms, d["arms"]):
        for key in ("actor", "episode_s", "search_speed_floor_mps") + BENCH_OVERRIDES:
            value = getattr(a, key)
            if value is not None:
                row[key] = dataclasses.asdict(value) if key == "actor" else value
    return d


class _PlanAPI:
    """The plan-bound pieces run() needs, looked up at call time."""

    def __init__(self, name):
        self.name = name

    def _module(self):
        if self.name == "watch_v1":
            from tools import vnext_watch_train as module
        else:
            from tools import vnext_search_train as module
        return module

    def plan(self):
        m = self._module()
        return m.check_plan(m.plan_for_mode(m.canonical_plan(), False), False)

    def planner_config(self, plan):
        return self._module().planner_config(plan)

    def reward_config(self, plan):
        m = self._module()
        return m.reward_config(plan) if self.name == "watch_v1" else m.reward_config(plan, "CTRL")

    def outcome_config(self, plan):
        return self._module().outcome_config(plan)

    def new_updater(self, plan, device):
        return self._module().new_updater(plan, device)

    def backend(self, plan, out_dir, device, steps):
        m = self._module()
        if self.name == "watch_v1":
            return m.NativeBackend(plan, out_dir, device, steps)
        backend = m.Backend(plan, out_dir, device, steps)
        backend.set_arm("CTRL")                     # the final test's rule: one reward for every policy
        return backend


def plan_api(name: str) -> _PlanAPI:
    if name not in PLANS:
        raise ValueError(name)
    return _PlanAPI(name)


def load_actor(updater, actor: Actor) -> dict:
    """Loads the actor into the updater after the file SHA-256 check; the loaded actor digest must match."""
    import torch
    from tools import vnext_reward_contrast as RC
    from tools import vnext_student_imitation as SI
    if actor.kind == "full":
        meta = RC.load_full(updater, dict(path=actor.path, sha256=actor.sha256))
    else:
        if SI.sha_file(actor.path) != actor.sha256:
            raise RuntimeError("weights hash mismatch: " + actor.path)
        state = torch.load(actor.path, map_location="cpu")
        updater.actor.load_state_dict(state["model"], strict=True)
        meta = state.get("vnext_imitation", {})
    digest = RC.tensor_digest(updater.actor.state_dict())
    if digest != actor.digest:
        raise RuntimeError("actor digest mismatch %s" % digest)
    return dict(meta=meta, digest=digest)


def select(exp: Experiment, only_arms, only_cells, smoke: bool):
    """The (arm, cells) pairs to run. A run must keep every must-match arm with at least one cell; unknown names
    and indices are refused."""
    names = {a.name for a in exp.arms}
    unknown = sorted(set(only_arms or ()) - names)
    if unknown:
        raise ValueError("unknown arms %s (spec has %s)" % (unknown, sorted(names)))
    known_cells = {i for a in exp.arms for i in a.cells}
    if only_cells is not None and set(only_cells) - known_cells:
        raise ValueError("unknown cells %s" % sorted(set(only_cells) - known_cells))
    chosen = []
    for arm in exp.arms:
        cells = [i for i in arm.cells if only_cells is None or i in only_cells]
        if (only_arms and arm.name not in only_arms) or not cells:
            if arm.must_match and not smoke:
                raise ValueError("arm %s must match its reference; a run cannot leave it out" % arm.name)
            continue
        chosen.append((arm, cells[:1] if smoke else cells))
    if not chosen:
        raise ValueError("no arm selected")
    return chosen


def command(kind: str, request, out, pipe):
    """The command an arm applies; `request` is the actor's (v, yaw rate) request."""
    import torch
    from motar_vnext.imitation import actions as AC
    if kind == "policy":
        return request
    if kind == "planner":
        return pipe.motion_a(out, search_yaw_hold=False)
    if kind == "spin":
        v, w = request
        return torch.zeros_like(v), torch.full_like(w, float(AC.YAW_RATE_MAX))
    raise ValueError("unknown command %r" % kind)


# ---------------------------------------------------------------------------------------------- the run

def run(exp: Experiment, spec_path: Path, out_dir: Path, head: Optional[str], smoke: bool,
        only_arms=None, only_cells=None, device: str = "cuda:0", resume: bool = False,
        smoke_steps: int = SMOKE_STEPS) -> int:
    import torch
    from motar_vnext import bench as BB
    from motar_vnext.imitation import actions as AC
    from tools import vnext_reward_contrast as RC
    from tools import vnext_scene_preparation as PREP
    from tools import vnext_student_imitation as SI
    from tools import vnext_success_replay as SRD
    from tools import vnext_watch_train as WT

    # Refusals first: nothing is written before these pass.
    source = SI.source_state()
    if not smoke and (not source["clean"] or source["sha"] != head):
        raise RuntimeError("clean expected source required (--head %s): %r" % (head, source))
    if not smoke and spec_problem(spec_path):
        raise RuntimeError("%s: %s" % (spec_path, spec_problem(spec_path)))
    if smoke and not out_dir.name.startswith("smoke"):
        raise ValueError("a smoke run writes only to a folder named smoke*: %s" % out_dir)
    unset = unset_parameters(exp)
    if unset:
        raise ValueError("launch parameters not set: %s" % unset)
    chosen = select(exp, only_arms, only_cells, smoke)
    out_dir = SRD.outside_git_worktrees(out_dir)
    api = plan_api(exp.plan)
    plan_modules = (RC, PREP, SI, SRD, WT, BB, SRD.BBB, api._module(), sys.modules[__name__])
    modules = {m.__name__: str(Path(m.__file__).resolve()) for m in plan_modules}
    outside = {k: v for k, v in modules.items() if not v.startswith(str(REPO) + "/")}
    if outside:
        raise RuntimeError("modules resolved outside %s: %s" % (REPO, outside))

    plan = api.plan()
    unknown = sorted(set(exp.resources) - set(plan["resources"]))
    if unknown:
        raise ValueError("unknown resource overrides %s" % unknown)
    SI.guard_schema()
    imports = SI.imports_inside_repo()
    SI.determinism()
    base_filter, base_planner = SI.pipeline_filter("R6"), api.planner_config(plan)
    for arm, _ in chosen:                         # override names are checked before any cell runs
        dataclasses.replace(base_planner, **arm.planner)
        dataclasses.replace(base_filter, **arm.filter)

    fresh = dict(experiment=describe(exp), spec=str(spec_path), spec_sha256=sha256(spec_path),
                 spec_files={p.name: sha256(p) for p in sorted(SPECS.glob("*.py"))},
                 lab_sha256=sha256(__file__), modules=modules, source=source, smoke=smoke, imports=imports,
                 spin_yaw_rate=float(AC.YAW_RATE_MAX), selected=[[a.name, c] for a, c in chosen],
                 status="RUNNING", cells=[], report_only_mismatches=[])
    if resume:
        summary, done = resume_state(out_dir, fresh, smoke_steps if smoke else None)
    else:
        if out_dir.exists():
            raise FileExistsError(out_dir)
        out_dir.mkdir(parents=True)
        summary, done = fresh, set()
        if smoke and smoke_steps != SMOKE_STEPS:
            summary["smoke_steps"] = smoke_steps
    write_json(out_dir / "LAB_SUMMARY.json", summary)

    state = dict(command="policy", filter={}, bench={})
    orig_bench_cfg, orig_requester = SI.bench_cfg, SRD.PPORequester
    recorders, installed, stop = exp.recorders, [], None

    def bench_cfg(*a, **kw):
        cfg = orig_bench_cfg(*a, **kw)
        f = state["filter"]
        cfg = dataclasses.replace(cfg, filter_cfg=dataclasses.replace(cfg.filter_cfg, **f)) if f else cfg
        return dataclasses.replace(cfg, **state["bench"]) if state["bench"] else cfg

    class LabRequester(orig_requester):
        @torch.no_grad()
        def __call__(self, step, out, pipe, sim):
            request = super().__call__(step, out, pipe, sim)       # the actor runs in every arm (deterministic)
            for r in recorders:
                r.on_request(step, out, pipe, sim)
            return command(state["command"], request, out, pipe)

    try:
        if resume:
            summary.setdefault("resumes", []).append(dict(
                time=time.time(), kernel_before=RC.compact_kernel_log(
                    out_dir / ("KERNEL_BEFORE_RESUME_%d.json" % len(summary.get("resumes", [])))),
                completed_cells=sorted(done)))
        else:
            summary["kernel_before"] = RC.compact_kernel_log(out_dir / "KERNEL_BEFORE.json")
        write_json(out_dir / "LAB_SUMMARY.json", summary)
        torch.set_num_threads(1)
        res = dict(plan["resources"], **exp.resources)
        RC.configure_resources(res)
        store = PREP.PreparedSceneStore(
            REPO, out_dir, timeout_s=res["preparation_timeout_s"], tape_workers=res["tape_workers"],
            tape_chunk_size=res["tape_chunk_size"], cpu_cores=tuple(res["preparation_cpu_cores"]),
            progress=res["prepare_progress"], vm_limit_gib=res["preparation_vm_gib"],
            geometry_cache_entries=res["geometry_cache_entries"],
            native_segment_certificate=res["native_segment_certificate"])
        SRD.ACTIVE_PREFETCH_STORE = SRD.ACTIVE_PREPARATION = store
        summary["allocator"] = SRD.configure_cuda_allocator(res, device)
        updater = api.new_updater(plan, device)
        loaded = None
        if exp.actor is not None:
            first = load_actor(updater, exp.actor)
            summary["meta"], summary["actor_digest"], loaded = first["meta"], first["digest"], exp.actor
        specs = plan["population"]["validation"]
        backends = {}

        SI.bench_cfg, SRD.PPORequester = bench_cfg, LabRequester
        for r in recorders:
            r.install()
            installed.append(r)
        for arm, cells in chosen:
            if all("%s_%d" % (arm.name, i) in done for i in cells):
                continue
            actor = arm.actor or exp.actor
            if actor != loaded:
                summary.setdefault("arm_actors", {})[arm.name] = load_actor(updater, actor)["digest"]
                loaded = actor
            state.update(command=arm.command, filter=dict(arm.filter), bench=bench_overrides(arm))
            pcfg = dataclasses.replace(base_planner, **arm.planner) if arm.planner else api.planner_config(plan)
            arm_steps = (plan["schedule"]["steps"] if arm.episode_s is None
                         else int(round(arm.episode_s / BB.BenchConfig.dt)))
            bkey = (arm_steps, json.dumps(state["bench"], sort_keys=True))
            if bkey not in backends:
                backends[bkey] = api.backend(plan, out_dir, device, arm_steps)
            backend = backends[bkey]
            extra = {} if arm.search_speed_floor_mps is None else dict(
                search_speed_floor_mps=arm.search_speed_floor_mps)
            if exp.episode_extras:
                extra["episode_extras"] = True
            cdir = out_dir / ("cells_" + arm.name)
            cdir.mkdir(exist_ok=resume)
            for i in cells:
                tag = "%s_%d" % (arm.name, i)
                if tag in done:
                    continue
                spec, steps = dict(specs[i]), backend.steps
                if smoke:
                    spec["n"], steps = SMOKE_ENVS, smoke_steps
                started = time.monotonic()
                prepared, wait, info = (None, 0.0, None) if smoke else backend.scene(spec)
                for r in recorders:
                    r.begin_cell(arm, tag, spec)
                record, _, _, _ = SRD.cell(updater, spec, device, cdir, tag, stochastic=False, steps=steps,
                                           prepared=prepared, preparation_wait=wait, preparation_info=info,
                                           timeout_s=SRD.ACTIVE_COMPUTE_TIMEOUT_S,
                                           reward_cfg=api.reward_config(plan), outcome_cfg=api.outcome_config(plan),
                                           planner_cfg=pcfg, telemetry_keys=exp.telemetry_keys,
                                           kernel_log=RC.compact_kernel_log, **extra)
                result_path = cdir / tag / "RESULT.json"
                saved = json.loads(result_path.read_text())
                cell = dict(tag=tag, arm=arm.name, index=i, smoke=smoke, spec=spec, steps=steps,
                            command=arm.command, scene_digest=record["scene_digest"],
                            observation_digest=saved.get("observation_digest"), result_sha256=sha256(result_path),
                            wall_s=time.monotonic() - started, table=record["table"])
                if arm.search_speed_floor_mps is not None:
                    cell["search_speed_floor_mps"] = arm.search_speed_floor_mps
                for key in BENCH_OVERRIDES:
                    if getattr(arm, key) is not None:
                        cell[key] = getattr(arm, key)
                if arm.actor is not None:
                    cell["actor_digest"] = arm.actor.digest
                if (cdir / tag / "telemetry.npz").exists():
                    cell["telemetry_sha256"] = sha256(cdir / tag / "telemetry.npz")
                for r in recorders:
                    cell.update(r.end_cell(cdir / tag))
                if arm.reference is not None and not smoke:
                    cell["parity"] = compare(saved, arm.reference.load(i))
                    if not cell["parity"]["match"] and not arm.must_match:
                        summary["report_only_mismatches"].append(tag)
                summary["cells"].append(cell)
                write_json(out_dir / "LAB_SUMMARY.json", summary)
                print(json.dumps(dict(tag=tag, wall_s=round(cell["wall_s"], 1),
                                      parity=None if "parity" not in cell else
                                      {k: cell["parity"][k] for k in ("match", "n_diff")})), flush=True)
                if arm.must_match and "parity" in cell and not cell["parity"]["match"]:
                    stop = "PARITY_FAILED %s against %s" % (tag, arm.reference.label or arm.reference.path)
                    break
            if stop:
                break
    except BaseException as exc:
        summary["status"], summary["error"] = "ERROR", repr(exc)
        raise
    finally:
        restore_errors = _restore(SI, SRD, orig_bench_cfg, orig_requester, installed)
        if restore_errors:
            summary["restore_errors"] = restore_errors
        try:
            summary["kernel_after"] = RC.compact_kernel_log(out_dir / "KERNEL_AFTER.json")
        except Exception as exc:                                       # noqa: BLE001
            summary["kernel_after_error"] = repr(exc)
        try:
            source_end = SI.source_state()
        except Exception as exc:                                       # noqa: BLE001
            source_end, summary["source_end_error"] = None, repr(exc)
        if stop:
            summary["parity_stop"] = stop
        summary["status"], reason = final_status(summary, restore_errors, stop, smoke, source, source_end)
        if reason:
            summary["error"] = reason
        write_json(out_dir / "LAB_SUMMARY.json", summary)
    print(summary["status"], flush=True)
    return 0 if summary["status"] in OK_STATUS else 3


RESUMABLE = ("RUNNING", "ERROR")


def resume_state(out_dir: Path, fresh: dict, smoke_steps) -> tuple:
    """(summary, completed cell tags) of an unfinished run in out_dir. The description, spec bytes, source, mode and
    selection must equal this launch; completed cells must still hash as recorded. Partial cell folders and the
    last attempt's KERNEL_AFTER.json are renamed aside."""
    path = out_dir / "LAB_SUMMARY.json"
    if not path.exists():
        raise FileNotFoundError(path)
    old = json.loads(path.read_text())
    if old.get("status") not in RESUMABLE:
        raise RuntimeError("status %s cannot be resumed" % old.get("status"))
    for key in ("experiment", "spec_sha256", "smoke", "selected", "lab_sha256"):
        if json.dumps(old.get(key), sort_keys=True) != json.dumps(fresh[key], sort_keys=True):
            raise RuntimeError("resume requires the same %s" % key)
    if old["source"].get("sha") != fresh["source"].get("sha"):
        raise RuntimeError("resume requires the same source SHA")
    if old.get("smoke_steps", SMOKE_STEPS) != (SMOKE_STEPS if smoke_steps is None else smoke_steps):
        raise RuntimeError("resume requires the same smoke steps")
    if "kernel_before" not in old:
        raise RuntimeError("the first attempt has no kernel count")
    done = set()
    for cell in old["cells"]:
        result = out_dir / ("cells_" + cell["arm"]) / cell["tag"] / "RESULT.json"
        if sha256(result) != cell["result_sha256"]:
            raise RuntimeError("completed cell %s changed on disk" % cell["tag"])
        done.add(cell["tag"])
    stamp = time.time_ns()
    for cdir in sorted(out_dir.glob("cells_*")):
        for partial in sorted(cdir.iterdir()):
            if partial.is_dir() and partial.name not in done and ".aborted_" not in partial.name:
                partial.rename(partial.with_name("%s.aborted_%d" % (partial.name, stamp)))
    if (out_dir / "KERNEL_AFTER.json").exists():
        (out_dir / "KERNEL_AFTER.json").rename(out_dir / ("KERNEL_AFTER.aborted_%d.json" % stamp))
    old.update(status="RUNNING", source=fresh["source"], imports=fresh["imports"])
    for key in ("error", "kernel_after", "kernel_after_error", "restore_errors", "source_end_error"):
        old.pop(key, None)
    return old, done


def final_status(summary, restore_errors, stop, smoke, source, source_end):
    """(status, reason). A changed kernel fault count wins; a success needs both counts and an unchanged source."""
    kb, ka = summary.get("kernel_before"), summary.get("kernel_after")
    if kb is not None and ka is not None and ka != kb:
        return "HOST_FAULT", "kernel fault count %s -> %s" % (kb, ka)
    if summary["status"] == "ERROR":
        return "ERROR", summary.get("error")
    if kb is None or ka is None:
        return "ERROR", "kernel fault count unavailable"
    if restore_errors:
        return "ERROR", "restore failed: %s" % restore_errors
    if stop:
        return "PARITY_FAILED", stop
    if not smoke and source_end != source:
        return "SOURCE_CHANGED", "source state at the end: %r" % (source_end,)
    return ("SMOKE_DONE" if smoke else "COMPLETE"), None


def _restore(SI, SRD, orig_bench_cfg, orig_requester, installed) -> list:
    """Core patches first, then recorders in reverse order; every step runs even if one fails."""
    errors = []
    SI.bench_cfg, SRD.PPORequester = orig_bench_cfg, orig_requester
    for r in reversed(installed):
        try:
            r.uninstall()
        except Exception as exc:                                       # noqa: BLE001
            errors.append("%s: %r" % (r.name, exc))
    return errors


# ---------------------------------------------------------------------------------------------- recorders

class NativeCapture(Recorder):
    """Saves the native per-env arrays of every cell (native_per_env.npz), as the 2026-12-08 contact diagnosis did."""
    name = "native_capture"

    def install(self):
        from tools import vnext_success_replay as SRD
        self._module, self._orig, self._n, self._last = SRD.BBB, SRD.BBB.run_batch_batched, None, None

        def passthrough(*a, **kw):
            result = self._orig(*a, **kw)
            self._last = result
            return result
        self._module.run_batch_batched = passthrough

    def uninstall(self):
        self._module.run_batch_batched = self._orig

    def begin_cell(self, arm, tag, spec):
        self._n, self._last = spec["n"], None

    def end_cell(self, cell_dir):
        import numpy as np
        import torch
        native, self._last = self._last, None
        if native is None:
            raise RuntimeError("NativeCapture: no native result captured")
        extra = {k: v.numpy() for k, v in native.items()
                 if isinstance(v, torch.Tensor) and v.dim() >= 1 and v.shape[0] == self._n}
        path = cell_dir / "native_per_env.npz"
        np.savez_compressed(path, **extra)
        return dict(native_keys=sorted(extra), native_sha256=sha256(path))


# ---------------------------------------------------------------------------------------------- command line

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("spec", help="spec name in tools/vnext_lab_specs/ (or a spec file path, smoke only)")
    parser.add_argument("--list", action="store_true", help="print the experiment and exit")
    parser.add_argument("--out", type=Path, help="new output folder outside every Git worktree")
    parser.add_argument("--head", help="expected clean HEAD SHA (required unless --smoke)")
    parser.add_argument("--smoke", action="store_true", help="first cell of each arm, 32 envs, 60 steps; not evidence")
    parser.add_argument("--arms", help="comma-separated subset of arms (must-match arms cannot be left out)")
    parser.add_argument("--cells", help="comma-separated subset of cell indices")
    parser.add_argument("--param", action="append", default=[], metavar="KEY=VALUE",
                        help="launch parameter of a spec that defines build(params); repeatable")
    parser.add_argument("--resume", action="store_true", help="continue an unfinished run in --out")
    parser.add_argument("--smoke-steps", type=int, default=SMOKE_STEPS, help="episode steps of a smoke run")
    args = parser.parse_args(argv)
    params = {}
    for item in args.param:
        key, sep, value = item.partition("=")
        if not sep or not key or key in params:
            parser.error("--param needs distinct KEY=VALUE items: %r" % item)
        params[key] = value
    if args.smoke_steps != SMOKE_STEPS and not args.smoke:
        parser.error("--smoke-steps needs --smoke")
    exp, path = load_spec(args.spec, params)
    if args.list:
        print(json.dumps(describe(exp), indent=1))
        return 0
    if args.out is None or (args.head is None and not args.smoke):
        parser.error("--out and --head (or --smoke) are required to run")
    only_arms = set(args.arms.split(",")) if args.arms else None
    only_cells = [int(c) for c in args.cells.split(",")] if args.cells else None
    return run(exp, path, args.out.resolve(), args.head, args.smoke, only_arms, only_cells, resume=args.resume,
               smoke_steps=args.smoke_steps)


if __name__ == "__main__":
    # Run as tools.vnext_lab, the module the specs import, so their Experiment and Arm classes are this module's.
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from tools import vnext_lab
    sys.exit(vnext_lab.main())
