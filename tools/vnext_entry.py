"""Entry point of the vNext C-plan Isaac Gym runs (Isaac port stage 3; pattern of tools/realveh_entry.py).

usage: python tools/vnext_entry.py --kind b0|c1 --prereg PATH SCRIPT [ARGS...]   (SCRIPT = runner.py; tools/train_vnext_c.sh)
       python -I tools/vnext_entry.py --env-strip-names   (the inherited names the launcher must unset, one per line)

Run kinds: b0 = the B0 smoke (--train with at most B0_MAX_EPOCHS epochs; evaluation-only switches and the test-only
switches of T-GT3 allowed), c1 = a training run (refuses VNEXT_TEST=1, any test-only switch and the evaluation-only
VNEXT_PROFILE / VNEXT_OBS_DIGEST).

Before anything imports Isaac Gym, torch or aerial_gym it validates (SystemExit on any refusal):
  - the preregistration named by --prereg: inside this repository, tracked, and identical to its committed HEAD bytes
    (no staged or unstaged change), so a GPU run is never launched against an uncommitted plan (AGENTS.md);
  - the kind-to-preregistration binding (prereg_kind_problems, 2026-12-01, B0 review r1 P3-9): --kind K runs only with
    docs/plans/prereg_vnext_<K>_v<N>_<YYYY-MM-DD>.md whose title line starts with "# <K upper>" (a B0 file cannot launch
    C1, nor the reverse; amendments and other preregistrations are refused as --prereg);
  - the inherited environment (env_problems, B0 review r1 P3-4): no variable that changes parsing or behaviour outside
    the NAVRL_* / VNEXT_* contracts (ENV_STRIP_*: e.g. AERIAL_RL_PLAIN_STATS, PYTORCH_CUDA_ALLOC_CONF, NVIDIA_TF32_OVERRIDE,
    OMP_NUM_THREADS, PYTHONOPTIMIZE, LD_PRELOAD) except the names the launcher itself sets (ENV_KEEP); the launcher
    unsets them (--env-strip-names) before it starts this entry;
  - the worktree: no tracked or untracked change anywhere (git status --porcelain; ignored files such as runs/ are
    allowed), so the receipt's SHA-256 list and HEAD describe the code that runs;
  - PYTHONPATH: its first entry is this repository and `aerial_gym` resolves inside it (worktree import hazard; checked
    again after the import);
  - the VNEXT_* settings (aerial_gym/task/navrl_task/navrl_vnext.py settings_from_env, loaded privately, stdlib only)
    and the NavRLTask environment contract (task_env_problems); VNEXT_RECEIPT set and not existing;
  - the runner arguments: --file is this repository's ppo_vnext_c.yaml, --task navrl_task, --num_envs 128; the
    minibatch-1,024 fallback ppo_vnext_c_mb1024.yaml only when the preregistration names that file and the launcher
    flag --minibatch-fallback (fallback_yaml_problems);
  - for --train: the PPO environment contract (squashed Gaussian, x/y std <= 0.35, KL stop 0.04 with epoch rollback,
    the YAML learning rate, save every 250 epochs); kind c1: no test-only or evaluation-only VNEXT_* switch; kind b0:
    --max_epochs given and <= B0_MAX_EPOCHS.
  - --checkpoint only for C1 imitation initialization: full checkpoint, exact action contract, finite initialization
    state, model SHA named in the preregistration; KL 0.02, fresh actor optimizer, optional critic-only warm-up.
Then: Isaac Gym, the aerial_gym origin check, exactly one CUDA device (its name goes into the receipt), the vNext install
(navrl_vnext.install: wrappers + schema dimensions on task_config), registration of the "vnext_c" network, the receipt
(refuses to overwrite; SHA-256 of every vNext source, the YAML, the preregistration; git HEAD; all VNEXT_* / NAVRL_*
environment under "env" and the complete process environment under "env_full", values of credential-like names replaced
by "<redacted>"; install records), and runner.py as __main__.
"""
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import re
import runpy
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RL = ROOT / "aerial_gym" / "rl_training" / "rl_games"
VNEXT_MODULE = ROOT / "aerial_gym" / "task" / "navrl_task" / "navrl_vnext.py"
YAML = RL / "ppo_vnext_c.yaml"
YAML_MB1024 = RL / "ppo_vnext_c_mb1024.yaml"       # minibatch fallback; only with --minibatch-fallback named in the prereg
FALLBACK_FLAG = "--minibatch-fallback"
RUNNER = RL / "runner.py"
NUM_ENVS = 128
TASK = "navrl_task"
# Hashed into the receipt (all of them, every run).
HASHED = {
    "vnext_entry": pathlib.Path(__file__).resolve(),
    "train_vnext_c": ROOT / "tools" / "train_vnext_c.sh",
    "navrl_vnext": VNEXT_MODULE,
    "vnext_warp_render": ROOT / "aerial_gym" / "task" / "navrl_task" / "vnext_warp_render.py",
    "vnext_network": RL / "vnext_network.py",
    "ppo_vnext_c_yaml": YAML,
    "ppo_vnext_c_mb1024_yaml": YAML_MB1024,
    "runner": RUNNER,
    "early_stop_a2c_agent": RL / "early_stop_a2c_agent.py",
    "navrl_action_models": RL / "navrl_action_models.py",
    "ppo_update_safety": RL / "ppo_update_safety.py",
    "navrl_task": ROOT / "aerial_gym" / "task" / "navrl_task" / "navrl_task.py",
    "navrl_task_config": ROOT / "aerial_gym" / "config" / "task_config" / "navrl_task_config.py",
    "navrl_bars_env": ROOT / "aerial_gym" / "config" / "env_config" / "navrl_bars_env.py",
    "env_object_config": ROOT / "aerial_gym" / "config" / "asset_config" / "env_object_config.py",
    "lee_controller_config_navrl": ROOT / "aerial_gym" / "config" / "controller_config" / "lee_controller_config_navrl.py",
    "vehicle_randomization": ROOT / "aerial_gym/task/navrl_task/navrl_vehicle_rand.py",
    "robot_config": ROOT / "aerial_gym" / "config" / "robot_config" / "navrl_quad_config.py",
    "vnext_run_guard": ROOT / "tools" / "vnext_run_guard.py",
    "vnext_bc_check_ckpt": ROOT / "tools" / "vnext_bc_check_ckpt.py",
    "vnext_bc_bench_validate": ROOT / "tools" / "vnext_bc_bench_validate.py",
}
MOTAR_VNEXT = ROOT / "motar_vnext"
# Kind-to-preregistration binding: docs/plans/prereg_vnext_<kind>_v<N>_<YYYY-MM-DD>.md, title "# <KIND>..."
PREREG_DIR = "docs/plans"
PREREG_NAME = r"prereg_vnext_%s_v[0-9]+_[0-9]{4}-[0-9]{2}-[0-9]{2}\.md"
# Inherited environment that changes parsing or behaviour outside the NAVRL_* / VNEXT_* contracts (B0 review r1 P3-4):
# the launcher unsets these names, the entry refuses them. AERIAL_*: dashboard format (AERIAL_RL_PLAIN_STATS, which
# B0's STEP_TIME parser depends on), run summary, quiet start-up, task-config module; PYTORCH_* / TORCH*: allocator
# (VRAM), TF32 / determinism / compile switches; NVIDIA_TF32_OVERRIDE, CUBLAS_* / CUDNN_*: GPU numerics;
# CUDA_LAUNCH_BLOCKING / CUDA_MODULE_LOADING: timing and memory; OMP_* / MKL_* / OPENBLAS_*: CPU thread counts;
# PYTHON*: interpreter behaviour (PYTHONOPTIMIZE strips asserts, PYTHONHASHSEED, PYTHONWARNINGS, PYTHONSTARTUP);
# LD_PRELOAD: injected libraries; NUM_ENVS: the agent's env-count fallback.
ENV_STRIP_PREFIXES = ("AERIAL_", "PYTORCH_", "TORCH", "CUBLAS_", "CUDNN_", "OMP_", "MKL_", "OPENBLAS_", "PYTHON")
ENV_STRIP_EXACT = ("NVIDIA_TF32_OVERRIDE", "CUDA_LAUNCH_BLOCKING", "CUDA_MODULE_LOADING", "LD_PRELOAD", "NUM_ENVS")
ENV_KEEP = ("PYTHONPATH", "PYTHONNOUSERSITE", "AERIAL_GYM_SIM_NAME", "AERIAL_RUN_TAG")    # set by the launcher
# Values never written to the receipt (credentials of other tools in the operator's shell).
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSW|API_?KEY|ACCESS_?KEY|PRIVATE|CREDENTIAL|AUTH|COOKIE|(^|_)KEY($|_)",
                         re.IGNORECASE)
PPO_ENV_EXACT = {
    "NAVRL_ACTION_POLICY": ("squashed_gaussian",),
    "NAVRL_PPO_KL_STOP": ("0.04",),
    "NAVRL_PPO_EPOCH_ROLLBACK": ("1",),
    "NAVRL_PPO_ROLLBACK_LR_FACTOR": ("0.5",),
    "NAVRL_PPO_ROLLBACK_MIN_LR": ("1e-6",),
    "NAVRL_PPO_ROLLBACK_PATIENCE": ("5",),
    "NAVRL_PPO_LOG_RATIO_CLAMP": ("10.0",),
    "NAVRL_RESET_ACTOR_OPTIMIZER": ("0",),
    "NAVRL_SAVE_FREQUENCY": ("250",),
    "NAVRL_ENTROPY_COEF": ("0.0", "0"),
}
MAX_XY_STD = 0.35
KINDS = ("b0", "c1")
B0_MAX_EPOCHS = 50


def _load_private(name, path):
    """A stdlib-only module by file path, under a private name and not registered in sys.modules."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vnext = _load_private("vnext_entry_navrl_vnext", VNEXT_MODULE)


def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def git(*args, cwd=None):
    """git output (stripped); raises CalledProcessError on failure."""
    return subprocess.run(["git", *args], cwd=str(cwd or ROOT), check=True, capture_output=True, text=True,
                          timeout=60).stdout.strip()


def prereg_problems(path, repo=None, git_fn=None):
    """The preregistration must exist inside the repository, be tracked, and equal its HEAD bytes."""
    repo = pathlib.Path(repo or ROOT).resolve()
    g = git_fn or (lambda *a: git(*a, cwd=repo))
    if not path:
        return ["--prereg is required (a committed preregistration; AGENTS.md: no GPU run without one)"]
    p = pathlib.Path(path)
    p = (p if p.is_absolute() else pathlib.Path.cwd() / p).resolve()
    if not p.is_file():
        return ["preregistration %s not found" % p]
    try:
        rel = p.relative_to(repo).as_posix()
    except ValueError:
        return ["preregistration %s is outside the repository %s" % (p, repo)]
    try:
        g("ls-files", "--error-unmatch", "--", rel)
    except subprocess.CalledProcessError:
        return ["preregistration %s is not tracked (not committed)" % rel]
    status = g("status", "--porcelain=v1", "--", rel)
    if status:
        return ["preregistration %s differs from its committed HEAD bytes (%s)" % (rel, status.splitlines()[0])]
    try:
        g("cat-file", "-e", "HEAD:%s" % rel)
    except subprocess.CalledProcessError:
        return ["preregistration %s is not in HEAD (staged but not committed)" % rel]
    return []


def prereg_kind_problems(kind, path, repo=None):
    """--kind K needs a K preregistration (B0 review r1 P3-9): the file is docs/plans/prereg_vnext_<K>_v<N>_<date>.md of
    this repository and its first line (the title) starts with "# <K upper>" followed by a space, an em dash or the end
    of the line. Refused: another kind's file, an amendment or any other plan as --prereg, a matching name whose title
    names another kind. The commit state is prereg_problems' job."""
    repo = pathlib.Path(repo or ROOT).resolve()
    if kind not in KINDS or not path:
        return []                                     # kind_problems / prereg_problems report these
    p = pathlib.Path(path)
    p = (p if p.is_absolute() else pathlib.Path.cwd() / p).resolve()
    try:
        rel = p.relative_to(repo).as_posix()
    except ValueError:
        return []                                     # prereg_problems: outside the repository
    want = re.compile(r"%s/%s\Z" % (re.escape(PREREG_DIR), PREREG_NAME % re.escape(kind)))
    if not want.match(rel):
        return ["--kind %s needs a %s preregistration %s/%s (got %s)"
                % (kind, kind.upper(), PREREG_DIR, (PREREG_NAME % kind).replace("\\", ""), rel)]
    try:
        with open(p, encoding="utf-8") as fh:
            title = fh.readline().rstrip("\n")
    except OSError as exc:
        return ["preregistration %s unreadable: %s" % (rel, exc)]
    if not re.match(r"# %s(\s|—|$)" % re.escape(kind.upper()), title):
        return ["--kind %s: the title of %s does not start with '# %s' (%r)" % (kind, rel, kind.upper(), title[:80])]
    return []


def env_strip_names(environ):
    """Inherited names that change parsing or behaviour outside the NAVRL_* / VNEXT_* contracts (the launcher unsets
    them; ENV_KEEP are the launcher's own)."""
    return sorted(k for k in environ if k not in ENV_KEEP
                  and (k in ENV_STRIP_EXACT or any(k.startswith(p) for p in ENV_STRIP_PREFIXES)))


def env_problems(environ):
    names = env_strip_names(environ)
    if names:
        return ["inherited variable(s) that change parsing or behaviour: %s (tools/train_vnext_c.sh unsets them)"
                % ", ".join(names)]
    return []


def env_record(environ):
    """The complete environment for the receipt; values of credential-like names are replaced by '<redacted>'."""
    return {k: ("<redacted>" if SECRET_NAME.search(k) else v) for k, v in sorted(environ.items())}


def worktree_problems(repo=None, git_fn=None):
    repo = pathlib.Path(repo or ROOT).resolve()
    g = git_fn or (lambda *a: git(*a, cwd=repo))
    status = g("status", "--porcelain=v1", "--untracked-files=all")
    if status:
        lines = status.splitlines()
        return ["worktree not clean (%d paths, first: %s); commit or remove them before a GPU run"
                % (len(lines), lines[0])]
    return []


def pythonpath_problems(environ, origin=None):
    """PYTHONPATH's first entry is ROOT and aerial_gym resolves inside ROOT (find_spec does not execute the package)."""
    problems = []
    first = environ.get("PYTHONPATH", "").split(os.pathsep)[0]
    if not first or pathlib.Path(first).resolve() != ROOT:
        problems.append("PYTHONPATH must start with %s (got %r)" % (ROOT, environ.get("PYTHONPATH", "")))
    if origin is None:
        spec = importlib.util.find_spec("aerial_gym")
        origin = spec.origin if spec is not None else None
    if origin is None or ROOT not in pathlib.Path(origin).resolve().parents:
        problems.append("aerial_gym resolves to %s, outside %s (worktree import hazard)" % (origin, ROOT))
    return problems


def _arg_value(rest, flag):
    if flag in rest:
        i = rest.index(flag)
        return rest[i + 1] if i + 1 < len(rest) else None
    for a in rest:
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return None


def yaml_of(rest):
    """The YAML the runner arguments select: YAML, YAML_MB1024, or None (anything else)."""
    f = _arg_value(rest, "--file")
    if f is None:
        return None
    for y in (YAML, YAML_MB1024):
        if pathlib.Path(f).resolve() == y.resolve():
            return y
    return None


def runner_args_problems(rest):
    """runner.py arguments: --file must be this repository's ppo_vnext_c.yaml (or its minibatch fallback
    ppo_vnext_c_mb1024.yaml, see fallback_yaml_problems), --task navrl_task, --num_envs 128."""
    def value(flag):
        return _arg_value(rest, flag)
    problems = []
    f = value("--file")
    if yaml_of(rest) is None:
        problems.append("--file must be %s or %s (got %r)" % (YAML, YAML_MB1024, f))
    if value("--task") != TASK:
        problems.append("--task must be %s (got %r)" % (TASK, value("--task")))
    n = value("--num_envs")
    if n != str(NUM_ENVS):
        problems.append("--num_envs must be %d (got %r)" % (NUM_ENVS, n))
    return problems


def fallback_yaml_problems(rest, prereg):
    """The minibatch-1,024 fallback YAML only when the preregistration names it: its file name and the launcher flag
    --minibatch-fallback must both appear in the preregistration text (B0 results review, 2026-12-01)."""
    if yaml_of(rest) != YAML_MB1024:
        return []
    try:
        text = pathlib.Path(prereg).read_text(encoding="utf-8") if prereg else ""
    except OSError:
        text = ""
    if YAML_MB1024.name not in text or FALLBACK_FLAG not in text:
        return ["%s is the minibatch fallback: the preregistration must name %s and %s"
                % (YAML_MB1024.name, YAML_MB1024.name, FALLBACK_FLAG)]
    return []


def yaml_learning_rate(path=YAML):
    """The YAML's params.config.learning_rate, read without PyYAML (the entry stays stdlib only before Isaac Gym)."""
    in_config = False
    for line in pathlib.Path(path).read_text().splitlines():
        s = line.split("#", 1)[0].rstrip()
        if s.strip() == "config:" and line.startswith("  ") and not line.startswith("    "):
            in_config = True
            continue
        if in_config and s.startswith("    learning_rate:") and not s.startswith("     "):
            return float(s.split(":", 1)[1])
    raise ValueError("learning_rate not found in %s" % path)


def actor_freeze_problems(environ, warmstart=False):
    raw = environ.get("NAVRL_ACTOR_FREEZE_EPOCHS", "0").strip()
    if not re.fullmatch(r"[0-9]+", raw) or not 0 <= int(raw) <= 1000:
        return ["NAVRL_ACTOR_FREEZE_EPOCHS must be an integer in 0..1000"]
    if int(raw) and not warmstart:
        return ["NAVRL_ACTOR_FREEZE_EPOCHS requires a validated C1 imitation checkpoint"]
    return []


def checkpoint_info(kind, rest, prereg, *, checker=None):
    """Validate initialization in an isolated CPU process, preserving Isaac's import-before-torch rule."""
    args = [a for a in rest if a == "--checkpoint" or a.startswith("--checkpoint=")]
    if not args:
        return None, []
    if len(args) != 1:
        return None, ["exactly one --checkpoint is allowed"]
    path = _arg_value(rest, "--checkpoint")
    if not path or path.startswith("--"):
        return None, ["--checkpoint needs a path"]
    if kind != "c1" or "--train" not in rest:
        return None, ["--checkpoint is allowed only for C1 imitation initialization"]
    try:
        if checker is None:
            result = subprocess.run([sys.executable, "-B", str(ROOT / "tools/vnext_bc_check_ckpt.py"),
                                     path, "--json"], check=True, capture_output=True, text=True, timeout=120,
                                    env=dict(os.environ, CUDA_VISIBLE_DEVICES="", PYTHONNOUSERSITE="1",
                                             PYTHONPATH=str(ROOT)))
            info = json.loads(result.stdout)
        else:
            info = checker(path)
        if info.get("kind") != "full" or not re.fullmatch(r"[0-9a-f]{64}", info.get("model_sha256", "")):
            raise ValueError("checker did not return a validated full checkpoint")
        if info["model_sha256"] not in pathlib.Path(prereg).read_text(encoding="utf-8"):
            raise ValueError("preregistration must name the warm-start model SHA-256")
        return info, []
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        detail = exc.stderr[-2000:] if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        return None, ["C1 imitation checkpoint refused: %s" % detail]


def ppo_env_problems(environ, s, yaml_path=YAML, warmstart=False):
    problems = []
    expected = dict(PPO_ENV_EXACT)
    if warmstart:
        expected.update(NAVRL_PPO_KL_STOP=("0.02",), NAVRL_RESET_ACTOR_OPTIMIZER=("1",))
    for name, allowed in expected.items():
        val = environ.get(name, "").strip()
        if val not in allowed:
            problems.append("%s=%r (training requires %s)" % (name, val, " or ".join(allowed)))
    std = environ.get("NAVRL_ACTION_STD", "").strip()
    try:
        vals = [float(x) for x in std.split(",")]
        if len(vals) != 4 or not all(math.isfinite(x) for x in vals) or max(vals[0], vals[1]) > MAX_XY_STD or min(vals) <= 0:
            raise ValueError
    except ValueError:
        problems.append("NAVRL_ACTION_STD=%r must be 4 positive values with x, y <= %.2f" % (std, MAX_XY_STD))
    if warmstart and std != "0.225,0.225,0.05,0.15":
        problems.append("C1 imitation initialization requires NAVRL_ACTION_STD=0.225,0.225,0.05,0.15")
    if warmstart and environ.get("NAVRL_ACTION_MU_SCALE", "") != "1.0,1.0,1.0,1.0":
        problems.append("C1 imitation initialization requires unit action mu scale")
    problems += actor_freeze_problems(environ, warmstart)
    lr = environ.get("NAVRL_LEARNING_RATE", "").strip()
    try:
        ok = abs(float(lr) - yaml_learning_rate(yaml_path)) < 1e-15
    except ValueError:
        ok = False
    if not ok:
        problems.append("NAVRL_LEARNING_RATE=%r must equal the YAML learning rate %g (fixed LR)"
                        % (lr, yaml_learning_rate(yaml_path)))
    return problems


def kind_problems(kind, s, rest):
    """c1 (training) refuses the test flag, every test-only switch and the evaluation-only switches; b0 must be short."""
    problems = []
    if kind not in KINDS:
        return ["--kind must be one of %s (got %r)" % ("/".join(KINDS), kind)]
    if kind == "c1":
        on = [k for k in vnext.EVAL_ONLY if s.get(k) not in (False, "", None)]
        on += (["VNEXT_TEST"] if s.get("VNEXT_TEST") else []) + vnext.test_switches_on(s)
        if on:
            problems.append("test-only / evaluation-only switch(es) on in a training run (kind c1): %s" % ", ".join(on))
        if "--train" not in rest:
            problems.append("kind c1 is a training run and needs --train")
    else:
        try:
            i = rest.index("--max_epochs")
            ok = 0 < int(rest[i + 1]) <= B0_MAX_EPOCHS
        except (ValueError, IndexError):
            ok = False
        if not ok:
            problems.append("kind b0 needs --max_epochs N with 0 < N <= %d" % B0_MAX_EPOCHS)
    return problems


def cuda_problems(count, names):
    if count != 1:
        return ["exactly one CUDA device must be visible (got %d: %s); set CUDA_VISIBLE_DEVICES" % (count, names)]
    return []


def parse_argv(argv):
    """[--kind K] [--prereg PATH] SCRIPT ARGS... (the two options in any order, before SCRIPT) ->
    (kind, prereg, script, rest)."""
    args = list(argv)
    opts = {"--kind": None, "--prereg": None}
    while args and args[0].split("=", 1)[0] in opts:
        name = args[0].split("=", 1)[0]
        if "=" in args[0]:
            opts[name], args = args[0].split("=", 1)[1], args[1:]
        else:
            if len(args) < 2:
                raise SystemExit("vnext: %s needs a value" % name)
            opts[name], args = args[1], args[2:]
    if not args:
        raise SystemExit("usage: vnext_entry.py --kind b0|c1 --prereg PATH runner.py ARGS...")
    return opts["--kind"], opts["--prereg"], args[0], args[1:]


def settings(environ=None, argv=None, git_fn=None, origin=None, check_tree=True):
    """Every check that needs no Isaac Gym, torch or aerial_gym import. SystemExit with all problems on refusal."""
    env = dict(os.environ if environ is None else environ)
    kind, prereg, script, rest = parse_argv(sys.argv[1:] if argv is None else argv)
    problems = []
    if os.path.basename(script) != "runner.py" or pathlib.Path(script).resolve() != RUNNER.resolve():
        problems.append("only %s may be run through this entry, got %s" % (RUNNER, script))
    problems += prereg_problems(prereg, git_fn=git_fn)
    problems += prereg_kind_problems(kind, prereg)
    if check_tree:
        problems += worktree_problems(git_fn=git_fn)
    problems += pythonpath_problems(env, origin=origin)
    problems += env_problems(env)
    receipt = env.get("VNEXT_RECEIPT", "").strip()
    if not receipt:
        problems.append("VNEXT_RECEIPT is required")
    elif os.path.exists(receipt):
        problems.append("receipt %s exists; refusing to overwrite" % receipt)
    try:
        s = vnext.settings_from_env(env)
    except ValueError as exc:
        s = None
        problems.append(str(exc))
    if s is not None:
        problems += vnext.task_env_problems(env, settings=s)
    problems += runner_args_problems(rest)
    problems += fallback_yaml_problems(rest, prereg)
    train = "--train" in rest
    warmstart, checkpoint_problems = checkpoint_info(kind, rest, prereg)
    problems += checkpoint_problems
    if train and s is not None:
        problems += ppo_env_problems(env, s, yaml_of(rest) or YAML, warmstart=warmstart is not None)
    elif not train:
        problems += actor_freeze_problems(env, False)
    if s is not None:
        problems += kind_problems(kind, s, rest)
    if problems:
        raise SystemExit("vnext: refused:\n  - " + "\n  - ".join(problems))
    return {"settings": s, "kind": kind, "prereg": prereg, "script": str(pathlib.Path(script).resolve()),
            "rest": rest, "receipt": receipt, "train": train, "warmstart": warmstart}


def source_hashes():
    out = {k: sha256(v) for k, v in HASHED.items()}
    for p in sorted(MOTAR_VNEXT.rglob("*.py")):
        out[p.relative_to(ROOT).as_posix()] = sha256(p)
    return out


def write_receipt(path, info):
    try:
        with open(path, "x") as fh:
            json.dump(info, fh, indent=1, sort_keys=True, default=str)
            fh.write("\n")
    except FileExistsError:
        raise SystemExit("vnext: receipt %s exists; refusing to overwrite" % path) from None


def main():
    cfg = settings()
    from aerial_gym.rl_training.rl_games.navrl_import_origin import assert_runtime_origin
    from aerial_gym.rl_training.rl_games.quiet_rl_io import devnull_stdio, quiet_startup_enabled

    origin = assert_runtime_origin()
    if quiet_startup_enabled():
        with devnull_stdio():
            import isaacgym  # noqa: F401  (Isaac Gym must be imported before torch)
    else:
        import isaacgym  # noqa: F401
    import aerial_gym

    package = pathlib.Path(aerial_gym.__file__).resolve()
    if ROOT not in package.parents:
        raise SystemExit("vnext: aerial_gym imported from %s, outside %s (set PYTHONPATH)" % (package, ROOT))
    import torch

    count = torch.cuda.device_count()
    names = [torch.cuda.get_device_name(i) for i in range(count)]
    problems = cuda_problems(count, names)
    if problems:
        raise SystemExit("vnext: refused: " + "; ".join(problems))
    from aerial_gym.config.task_config.navrl_task_config import task_config
    from aerial_gym.task.navrl_task import navrl_vnext as vn

    if pathlib.Path(vn.__file__).resolve() != VNEXT_MODULE.resolve():
        raise SystemExit("vnext: navrl_vnext imported from %s" % vn.__file__)
    s = cfg["settings"]
    prereg_rel = pathlib.Path(cfg["prereg"]).resolve().relative_to(ROOT).as_posix()
    info = {"unit": "vNext C plan (Isaac port stage 3)", "settings": s, "aerial_gym": str(package),
            "import_origin": origin, "git_head": git("rev-parse", "HEAD"), "git_branch": git("rev-parse", "--abbrev-ref",
                                                                                            "HEAD"),
            "prereg": {"path": prereg_rel, "sha256": sha256(ROOT / prereg_rel),
                       "last_commit": git("log", "-1", "--format=%H", "--", prereg_rel)},
            "cuda_devices": names, "torch": torch.__version__,
            "sha256": source_hashes(),
            "env": {k: v for k, v in sorted(os.environ.items()) if k.startswith(("NAVRL_", "VNEXT_", "AERIAL_"))},
            "env_full": env_record(os.environ),
            "script": cfg["script"], "argv": cfg["rest"], "train": cfg["train"], "kind": cfg["kind"],
            "yaml": str(yaml_of(cfg["rest"])), "minibatch_fallback": yaml_of(cfg["rest"]) == YAML_MB1024,
            "entry": str(pathlib.Path(__file__).resolve())}
    info["warmstart"] = cfg["warmstart"]
    info["actor_freeze_epochs"] = int(os.environ.get("NAVRL_ACTOR_FREEZE_EPOCHS", "0"))
    if cfg["warmstart"] and sha256(cfg["warmstart"]["path"]) != cfg["warmstart"]["file_sha256"]:
        raise SystemExit("vnext: warm-start checkpoint changed since validation")
    rand = vn.randomization_settings(os.environ)
    info["randomization"] = rand
    info["vehicle_reference"]={"measured_mass_kg":1.1,"inferred_tw":3.5,
        "model":"navrl_quad normalized translational surrogate; frame inertia/geometry NOT_MATCHED",
        "prior":s["VNEXT_VEHICLE_PRIOR"]}
    if rand["vehicle"] is not None:
        from aerial_gym.task.navrl_task import navrl_vehicle_rand
        info["vehicle_randomization_install"] = navrl_vehicle_rand.install(
            rand["vehicle"], record_path=cfg["receipt"] + ".vehicle.json")
    info["install"] = vn.install(s, task_config)
    from rl_games.algos_torch import model_builder
    from aerial_gym.rl_training.rl_games.vnext_network import VNextCBuilder, parameter_count  # noqa: F401

    model_builder.register_network("vnext_c", VNextCBuilder)
    info["network"] = {"name": "vnext_c", "module": str(RL / "vnext_network.py")}
    print("[vnext] " + json.dumps({k: info[k] for k in ("git_head", "prereg", "cuda_devices", "install")},
                                  sort_keys=True, default=str), flush=True)
    write_receipt(cfg["receipt"], info)
    sys.argv = [cfg["script"]] + cfg["rest"]
    sys.path[0] = os.path.dirname(cfg["script"])      # as `python runner.py` would set it
    runpy.run_path(cfg["script"], run_name="__main__")


if __name__ == "__main__":
    if sys.argv[1:] == ["--env-strip-names"]:
        print("\n".join(env_strip_names(os.environ)))
    else:
        main()
