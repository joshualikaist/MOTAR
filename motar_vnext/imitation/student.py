"""The C1' student = the PPO actor, built exactly as rl_games builds it for ppo_vnext_c.yaml.

rl_games (a2c_continuous) builds `ModelBuilder().load(params)` -> model 'navrl_squashed_gaussian'
(navrl_action_models.NavRLSquashedGaussianModel) around network 'vnext_c' (vnext_network.VNextCBuilder) with
build_config {actions_num 4, input_shape (ACTOR_FLAT_DIM,), num_seqs, value_size 1, normalize_value, normalize_input}.
`build_actor_model` does the same from the repository YAML, so the BC state_dict has the PPO actor's keys and shapes
(a2c_network.*, running_mean_std.*, value_mean_std.*); `check_state_dict_compat` verifies a strict load.

Action: deterministic action = tanh(mu * NAVRL_ACTION_MU_SCALE) (the model's 'deterministic_actions'); the latent std is
fixed by NAVRL_ACTION_STD (D-2026-12-02-3: normalised 0.225 on x, y = 0.45 m/s at 2.0 m/s; z 0.05, yaw 0.15 unchanged
from the launcher). The model reads both variables from os.environ at construction; `action_env` sets them only
for the duration of the build and restores the previous values (shared-process pollution hazard).

Input normalisation: with normalize_input the model's RunningMeanStd normalises the flat observation and clamps to
+-5. BC fits these statistics on the demonstration set first (`fit_obs_norm`) and freezes them (model.eval() during BC
forward passes keeps rl_games from updating them); the checkpoint carries them, PPO continues updating them.

Checkpoints: `save_checkpoint(..., kind='weights')` writes {'model', 'epoch' 0, 'frame' 0, 'env_state', 'vnext_imitation'}
(explicitly convert with vnext_bc_check_ckpt.py --to-full before PPO); kind='full' adds a fresh actor Adam state, a fresh asymmetric critic
(rl_games CentralValueTrain built from the YAML's central_value_config on the critic dim) and its optimizer, i.e.
everything rl_games' stock `restore()` / set_full_state_weights reads, so `runner.py --checkpoint X --train` warm-starts
with no code change (the critic starts untrained either way).
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
import hashlib
import os
import pathlib

import torch

from motar_vnext import obs_builder as OB

ACTION_STD_C1P = "0.225,0.225,0.05,0.15"      # D-2026-12-02-3 (x, y normalised 0.225 = 0.45 m/s at 2.0 m/s)
MU_SCALE = "1.0,1.0,1.0,1.0"
ACTION_POLICY = "squashed_gaussian"
_YAML_REL = "aerial_gym/rl_training/rl_games/ppo_vnext_c.yaml"


def repo_root() -> pathlib.Path:
    import motar_vnext
    return pathlib.Path(motar_vnext.__file__).resolve().parents[1]


def load_yaml_params(path: str | None = None) -> dict:
    import yaml
    p = pathlib.Path(path) if path else repo_root() / _YAML_REL
    with open(p) as f:
        return yaml.safe_load(f)["params"]


@contextmanager
def action_env(std: str = ACTION_STD_C1P, mu_scale: str = MU_SCALE):
    keys = ("NAVRL_ACTION_STD", "NAVRL_ACTION_MU_SCALE")
    old = {k: os.environ.get(k) for k in keys}
    os.environ["NAVRL_ACTION_STD"], os.environ["NAVRL_ACTION_MU_SCALE"] = std, mu_scale
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


_PRIVATE = {}


def _load_private(name: str, rel: str):
    """Load a repository file under a private module name WITHOUT importing the aerial_gym package (its __init__
    imports isaacgym, which must precede torch). Same pattern as tests/test_vnext_isaac_wrapper.py."""
    if name not in _PRIVATE:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, str(repo_root() / rel))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PRIVATE[name] = mod
    return _PRIVATE[name]


def network_module():
    return _load_private("_vnext_imitation_vnext_network", "aerial_gym/rl_training/rl_games/vnext_network.py")


def action_models_module():
    return _load_private("_vnext_imitation_action_models", "aerial_gym/rl_training/rl_games/navrl_action_models.py")


def _builder():
    from rl_games.algos_torch import model_builder
    NavRLSquashedGaussianModel = action_models_module().NavRLSquashedGaussianModel
    VNextCBuilder = network_module().VNextCBuilder
    model_builder.register_network("vnext_c", VNextCBuilder)
    model_builder.register_model("navrl_squashed_gaussian", NavRLSquashedGaussianModel)
    return model_builder.ModelBuilder()


def build_actor_model(params: dict | None = None, std: str = ACTION_STD_C1P, seed: int | None = None):
    """rl_games actor model for ppo_vnext_c.yaml (CPU). Same build_config keys as a2c_continuous."""
    params = copy.deepcopy(params or load_yaml_params())
    if params["model"]["name"] != "navrl_squashed_gaussian" or params["network"]["name"] != "vnext_c":
        raise ValueError("this student targets model navrl_squashed_gaussian / network vnext_c")
    if seed is not None:
        torch.manual_seed(int(seed))
    cfg = params["config"]
    build_config = {"actions_num": 4, "input_shape": (OB.ACTOR_FLAT_DIM,), "num_seqs": int(cfg["num_actors"]),
                    "value_size": 1, "normalize_value": bool(cfg.get("normalize_value", False)),
                    "normalize_input": bool(cfg.get("normalize_input", False))}
    with action_env(std):
        net = _builder().load(params)
        model = net.build(build_config)
    model.vnext_build_config = build_config
    model.vnext_action_std = std
    return model


def build_central_value(params: dict | None = None):
    """rl_games CentralValueTrain from the YAML's central_value_config (critic dim obs_builder.CRITIC_DIM), CPU."""
    from rl_games.algos_torch.central_value import CentralValueTrain
    params = copy.deepcopy(params or load_yaml_params())
    cfg = params["config"]
    cv = copy.deepcopy(cfg["central_value_config"])
    cv.setdefault("model", {"name": "central_value"})
    net = _builder().load(cv)
    cv["network"] = net
    return CentralValueTrain(state_shape=(OB.CRITIC_DIM,), value_size=1, ppo_device="cpu", num_agents=1,
                             horizon_length=int(cfg["horizon_length"]), num_actors=int(cfg["num_actors"]),
                             num_actions=4, seq_length=4, normalize_value=bool(cfg.get("normalize_value", False)),
                             network=net, config=cv, writter=None, max_epochs=int(cfg.get("max_epochs", 1)),
                             multi_gpu=False, zero_rnn_on_done=True)


def latent_mu(model, obs: torch.Tensor) -> torch.Tensor:
    """Latent mean (after mu scale) for packed actor observations [B, FLAT]; input normalisation applied, statistics
    not updated (caller keeps model.eval() for the running statistics)."""
    x = model.norm_obs(obs)
    raw_mu, _, _, _ = model.a2c_network({"obs": x})
    return model._scaled_mu(raw_mu)


def deterministic_action(model, obs: torch.Tensor) -> torch.Tensor:
    return torch.tanh(latent_mu(model, obs))


class StudentPolicy:
    """Rollout wrapper: the ONLY input is the packed actor observation (obs_builder.pack_actor(out.actor))."""

    def __init__(self, model, deterministic: bool = True, generator: torch.Generator | None = None):
        self.model = model
        self.deterministic = deterministic
        self.g = generator

    @torch.no_grad()
    def __call__(self, obs_flat: torch.Tensor) -> torch.Tensor:
        if obs_flat.dim() != 2 or obs_flat.shape[1] != OB.ACTOR_FLAT_DIM:
            raise ValueError("student input must be the packed actor observation [N, %d]" % OB.ACTOR_FLAT_DIM)
        was = self.model.training
        self.model.eval()
        mu = latent_mu(self.model, obs_flat.float())
        self.model.train(was)
        if self.deterministic:
            return torch.tanh(mu)
        std = self.model._std_like(mu)
        z = mu + std * torch.randn(mu.shape, generator=self.g, dtype=mu.dtype)
        return torch.tanh(z).clamp(-1 + 1e-6, 1 - 1e-6)


def fit_obs_norm(model, obs_iter):
    """Set the model's input RunningMeanStd to the statistics of the demonstration observations (an iterable of
    [B, FLAT] tensors), with rl_games' own update rule. count starts at rl_games' initial 1."""
    rms = model.running_mean_std
    rms.train()
    with torch.no_grad():
        for o in obs_iter:
            rms(o.float())
    rms.eval()
    return {"count": float(rms.count), "mean_abs_max": float(rms.running_mean.abs().max()),
            "var_min": float(rms.running_var.min())}


def state_dict_sha256(sd: dict) -> str:
    h = hashlib.sha256()
    for k in sorted(sd):
        h.update(k.encode())
        h.update(hashlib.sha256(sd[k].detach().cpu().contiguous().numpy().tobytes()).digest())
    return h.hexdigest()


def check_state_dict_compat(sd: dict, params: dict | None = None) -> dict:
    """Strict-load sd into a freshly built PPO actor: same key set and shapes. Returns {'ok', 'missing',
    'unexpected', 'shape_mismatch'}."""
    ref = build_actor_model(params).state_dict()
    missing = sorted(set(ref) - set(sd))
    unexpected = sorted(set(sd) - set(ref))
    shape = sorted(k for k in set(ref) & set(sd)
                   if not isinstance(sd[k], torch.Tensor) or tuple(ref[k].shape) != tuple(sd[k].shape)
                   or ref[k].dtype != sd[k].dtype)
    ok = not (missing or unexpected or shape)
    if ok:
        m = build_actor_model(params)
        m.load_state_dict(sd, strict=True)
    return {"ok": ok, "missing": missing, "unexpected": unexpected, "shape_mismatch": shape}


def save_checkpoint(model, path: str, meta: dict, kind: str = "weights", params: dict | None = None,
                    lr: float | None = None) -> dict:
    """rl_games-compatible checkpoint (see module docstring). meta goes to 'vnext_imitation' (schema, dataset digest,
    BC/DAgger records). env_state carries the action contract runner._apply_action_policy_config reads."""
    params = params or load_yaml_params()
    sd = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    meta = dict(meta)
    meta.update({"obs_schema": OB.SCHEMA_VERSION, "actor_flat_dim": OB.ACTOR_FLAT_DIM,
                 "actor_vec_dim": OB.ACTOR_VEC_DIM, "model_sha256": state_dict_sha256(sd), "kind": kind})
    ck = {"model": sd, "epoch": 0, "frame": 0, "last_mean_rewards": -1e9,
          "env_state": {"cfg_action_policy": ACTION_POLICY, "cfg_action_std": model.vnext_action_std,
                        "cfg_action_mu_scale": MU_SCALE},
          "vnext_imitation": meta}
    if kind == "full":
        lr = float(params["config"]["learning_rate"] if lr is None else lr)
        ck["optimizer"] = torch.optim.Adam(model.parameters(), lr, eps=1e-08,
                                           weight_decay=float(params["config"].get("weight_decay", 0.0))).state_dict()
        cv = build_central_value(params)
        ck["assymetric_vf_nets"] = {k: v.detach().cpu().clone() for k, v in cv.state_dict().items()}
        ck["assymetric_vf_optimizer"] = cv.optimizer.state_dict()
    elif kind != "weights":
        raise ValueError("kind must be 'weights' or 'full'")
    # A checkpoint is an immutable artifact. Refuse an existing path rather than replacing its bytes.
    with open(path, "xb") as fh:
        torch.save(ck, fh)
    return meta
