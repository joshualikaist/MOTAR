"""Bounded episodic DEV PPO helpers; review and CPU validation required before use.

Finite60s episodes treat TIMEOUT as terminal. Frozen actor normalization and
fixed noise are inherited from the initialization checkpoint. This is not the
Isaac/rl_games horizon32 training backend or a generic PPO-resume checkpoint.
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from motar_vnext.imitation import student as ST


def finite_horizon_gae(rewards, values, done, alive, gamma=0.99, lam=0.95):
    """Complete-episode GAE [T,N], with no dead padding or route exclusions."""
    if rewards.ndim != 2 or any(x.shape != rewards.shape for x in (values, done, alive)):
        raise ValueError("GAE requires matching [T,N] inputs")
    if not rewards.shape[0] or done.dtype != torch.bool or alive.dtype != torch.bool:
        raise ValueError("nonempty sequence and boolean masks required")
    if not 0 <= gamma <= 1 or not 0 <= lam <= 1:
        raise ValueError("invalid gamma or lambda")
    if not bool(torch.isfinite(rewards[alive]).all()) or not bool(torch.isfinite(values[alive]).all()):
        raise ValueError("nonfinite live reward/value")
    if bool((alive[1:] & ~alive[:-1]).any()):
        raise ValueError("in-column resets are not supported")
    next_alive = torch.cat((alive[1:], torch.zeros_like(alive[:1])), 0)
    if not torch.equal(done, alive & ~next_alive):
        raise ValueError("done must mark each final live row; TIMEOUT is terminal")
    advantages = torch.zeros_like(values)
    next_value = torch.zeros_like(values[0])
    carry = torch.zeros_like(next_value)
    for t in reversed(range(len(rewards))):
        continuing = alive[t] & ~done[t]
        delta = torch.where(alive[t], rewards[t] - values[t], torch.zeros_like(carry))
        delta += gamma * torch.where(continuing, next_value, torch.zeros_like(next_value))
        carry = delta + gamma * lam * torch.where(continuing, carry, torch.zeros_like(carry))
        advantages[t] = carry
        next_value = torch.where(alive[t], values[t], torch.zeros_like(values[t]))
    return advantages, torch.where(alive, advantages + values, torch.zeros_like(values))


def normalized_live_advantages(advantage, alive):
    if advantage.shape != alive.shape or alive.dtype != torch.bool or not bool(alive.any()):
        raise ValueError("nonempty matched alive mask required")
    result = torch.zeros_like(advantage)
    live = advantage[alive]
    if not bool(torch.isfinite(live).all()):
        raise ValueError("nonfinite advantages")
    result[alive] = (live - live.mean()) / live.std(unbiased=False).clamp(min=1e-8)
    return result


@torch.no_grad()
def sample_action(actor, obs, *, validate=True):
    """Exact repository tanh likelihood; caller owns rollout RNG.

    validate=False is allowed only with the driver's bounded flush/batch finite
    check over every recorded action/distribution field; it avoids four CUDA
    synchronizations per step. Default True keeps fail-fast CPU/test behavior.
    """
    actor.eval()
    result = actor({"obs": obs.clone(), "is_train": False})
    keep = ("actions", "neglogpacs", "mus", "sigmas")
    if validate and any(not bool(torch.isfinite(result[k]).all()) for k in keep):
        raise ValueError("nonfinite sampled policy distribution")
    return {k: result[k].detach().clone() for k in keep}


def normal_kl_old_new(old_mu, old_sigma, new_mu, new_sigma):
    """KL(old||new); tanh uses the same bijection in both policies."""
    return (torch.log(new_sigma / old_sigma)
            + (old_sigma.square() + (old_mu - new_mu).square()) / (2 * new_sigma.square()) - 0.5).sum(-1)


def finite_tree(value):
    if isinstance(value, torch.Tensor):
        return bool(torch.isfinite(value).all())
    if isinstance(value, dict):
        return all(finite_tree(v) for v in value.values())
    if isinstance(value, (tuple, list)):
        return all(finite_tree(v) for v in value)
    if isinstance(value, (float, np.floating)):
        return bool(np.isfinite(value))
    return True


def _cpu_compaction_inputs(rollout, keys, chunk_rows, consume_rollout):
    """Validate destructive ownership before modifying any consumed column.

    The caller relinquishes external aliases when consume_rollout=True. Known
    views, shared rollout storage, gradients and noncontiguous/device inputs
    fail closed; arbitrary aliases held outside the rollout cannot be detected.
    """
    if type(chunk_rows) is not int or chunk_rows < 0:
        raise ValueError('cpu_compaction_chunk_rows must be a nonnegative integer')
    if not chunk_rows:
        return None
    if consume_rollout is not True:
        raise ValueError('CPU in-place compaction requires consume_rollout=True ownership')
    alive = rollout['alive']
    if alive.device.type != 'cpu' or alive.dtype != torch.bool or alive.ndim != 2:
        raise ValueError('CPU compaction requires a CPU boolean [T,N] alive mask')
    if not bool(alive.any()):
        raise ValueError('empty PPO batch')
    storage_owners = {}
    for name, value in rollout.items():
        if torch.is_tensor(value) and value.device.type == 'cpu' and value.numel():
            storage_owners.setdefault(value.untyped_storage().data_ptr(), []).append(name)
    for key in keys:
        source = rollout[key]
        if (source.device.type != 'cpu' or source.layout != torch.strided or not source.is_contiguous()
                or source.requires_grad or source._base is not None or source.shape[:2] != alive.shape
                or len(storage_owners.get(source.untyped_storage().data_ptr(), [])) != 1):
            raise ValueError('CPU compaction requires an owned contiguous CPU column: ' + key)
    return torch.nonzero(alive.reshape(-1), as_tuple=False).flatten()


@torch.no_grad()
def _compact_cpu_rows_(source, indices, chunk_rows):
    """Stable forward compaction, using at most chunk_rows copied source rows."""
    flat = source.view(-1, *source.shape[2:])
    for start in range(0, len(indices), chunk_rows):
        stop = start + chunk_rows
        # Advanced indexing makes the bounded copy before any overlapping write.
        # Sorted alive indices satisfy destination row <= original source row.
        selected = flat[indices[start:stop]]
        flat[start:start + len(selected)].copy_(selected)
        del selected
    return flat[:len(indices)]


def _finite_cpu_rows(tensor, chunk_rows):
    if tensor.ndim == 0:
        return bool(torch.isfinite(tensor))
    return all(bool(torch.isfinite(tensor[start:start + chunk_rows]).all())
               for start in range(0, len(tensor), chunk_rows))


class Critic(nn.Module):
    def __init__(self, dim=1071):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(dim, 256), nn.ELU(), nn.Linear(256, 128), nn.ELU(), nn.Linear(128, 1))

    def forward(self, states):
        return self.net(states).squeeze(-1)


class SuccessReplay:
    """64-most-recent episode pool; <=64 balanced rows/episode, uniform draws.

    Only zero-contact training SUCCESS can enter. Rows require unchanged F and
    no D latch/SCAN/enforced override. Four balancing groups are search/SCAN,
    OBSERVE/CONFIRM, FINAL without latch, FINAL latched. The last group is empty
    under no-D eligibility and is reported honestly. No GT is retained.
    """
    def __init__(self, capacity_episodes=64, rows_per_episode=64, seed=0, allowed_bar_counts=(20, 205)):
        if capacity_episodes < 1 or rows_per_episode < 1:
            raise ValueError("positive replay limits required")
        counts = tuple(allowed_bar_counts)
        if not counts or any(type(x) is not int or x < 0 for x in counts):
            raise ValueError("allowed_bar_counts requires nonempty nonnegative integers")
        self.allowed_bar_counts = tuple(sorted(set(counts)))
        self.capacity = int(capacity_episodes)
        self.rows_per_episode = int(rows_per_episode)
        self.selection_seed = int(seed)
        self.select_rng = np.random.RandomState(int(seed))
        self.draw_rng = np.random.RandomState(int(seed) + 1)
        self.episodes = []
        self.seen_ids = set()
        self.eligible_episodes_seen = 0
        self.successes_rejected = 0
        self.draws = 0

    def __len__(self):
        return sum(len(e["action"]) for e in self.episodes)

    def add_episode(self, obs, actions, mode, *, outcome_code, contact_steps, episode_id,
                    bars, checkpoint_sha, f_delta, d_latch, d_scan, d_enforced, alive,
                    route_excluded=False, source="training"):
        if source != "training":
            raise ValueError("validation/test experience cannot enter replay")
        if episode_id in self.seen_ids:
            raise ValueError("duplicate episode")
        self.seen_ids.add(episode_id)
        if outcome_code != 3 or contact_steps != 0 or route_excluded:
            self.successes_rejected += 1
            return {"admitted": False, "reason": "not_zero_contact_valid_success", "rows": 0,
                    "exclusion_counts_overlap": {"episode_not_success": int(outcome_code != 3),
                        "episode_contact": int(contact_steps != 0), "episode_route_excluded": int(route_excluded),
                        "rows_excluded_by_episode": len(obs)}}
        obs = np.asarray(obs, dtype=np.float32)
        actions = np.asarray(actions, dtype=np.float32)
        mode = np.asarray(mode)
        n = len(obs)
        if obs.shape != (n, 3112) or actions.shape != (n, 4) or n > 600:
            raise ValueError("invalid episode observation/action dimensions")
        flags = [np.asarray(x) for x in (f_delta, d_latch, d_scan, d_enforced, alive)]
        if mode.shape != (n,) or any(x.shape != (n,) for x in flags):
            raise ValueError("episode provenance shape mismatch")
        fd, dl, ds, de, live = flags
        if any(x.dtype != np.bool_ for x in (dl, ds, de, live)):
            raise ValueError("D/alive flags must be boolean")
        if not np.isfinite(obs).all() or not np.isfinite(actions).all() or not np.isfinite(fd).all():
            raise ValueError("nonfinite episode")
        if np.any(np.abs(actions) >= 1) or bars not in self.allowed_bar_counts or len(checkpoint_sha) != 64:
            raise ValueError("action/density/checkpoint contract mismatch")
        map_values = obs[:, :2048]
        if not np.all((map_values == 0) | (map_values == 1)):
            raise ValueError("nonbinary actor map cannot be exactly packed")
        eligible = live & (fd <= 1e-5) & ~dl & ~ds & ~de
        # These groups use existing eight-slot mode IDs, no mode changes.
        category = np.full(n, -1, dtype=np.int8)
        category[np.isin(mode, (0, 7))] = 0
        category[np.isin(mode, (1, 2, 4))] = 1
        category[(mode == 3) & ~dl] = 2
        category[(mode == 3) & dl] = 3
        groups = [np.flatnonzero(eligible & (category == k)) for k in range(4)]
        category_counts = [len(g) for g in groups]
        exclusion_counts = dict(total_rows=n, dead_rows=int((~live).sum()),
                                f_changed_rows=int((fd > 1e-5).sum()), d_latch_rows=int(dl.sum()),
                                d_scan_rows=int(ds.sum()), d_enforced_rows=int(de.sum()),
                                unsupported_mode_rows=int((category < 0).sum()),
                                eligible_rows=int((eligible & (category >= 0)).sum()))
        if not any(category_counts):
            self.successes_rejected += 1
            return {"admitted": False, "reason": "no_eligible_rows", "rows": 0,
                    "category_counts": category_counts, "exclusion_counts_overlap": exclusion_counts}
        # Balanced round-robin picks without replacement, up to fixed64 rows.
        groups = [sorted(g.tolist(), key=lambda step: hashlib.sha256(
            ("%d:%s:%d" % (self.selection_seed, episode_id, step)).encode()).digest(), reverse=True)
                  for g in groups]
        chosen = []
        while len(chosen) < self.rows_per_episode and any(groups):
            for g in groups:
                if g and len(chosen) < self.rows_per_episode:
                    chosen.append(g.pop())
        idx = np.asarray(sorted(chosen), dtype=np.int64)
        record = {"meta": {"episode_id": episode_id, "bars": int(bars), "checkpoint_sha": checkpoint_sha,
                           "outcome": "success", "contact_steps": 0, "category_counts": category_counts,
                           "exclusion_counts_overlap": exclusion_counts,
                           "eligibility": "alive,routevalid,Fdelta<=1e-5,noD_latch_scan_enforced"},
                  "map_bits": np.packbits(map_values[idx].astype(np.uint8), axis=1, bitorder="little"),
                  "belief_vec": obs[idx, 2048:].copy(), "action": actions[idx].copy(),
                  "mode": mode[idx].astype(np.int8), "step": idx.astype(np.int32),
                  "f_delta": fd[idx].astype(np.float32), "category": category[idx].copy()}
        self.eligible_episodes_seen += 1
        self.episodes.append(record)
        if len(self.episodes) > self.capacity:
            self.episodes.pop(0)
        return {"admitted": True, "reason": "recent_fifo",
                "rows": len(idx), "category_counts": category_counts,
                "exclusion_counts_overlap": exclusion_counts}

    def sample(self, n=256, device="cpu"):
        if not self.episodes or n < 1:
            raise ValueError("nonempty replay and positive batch size required")
        obs, actions, ids = [], [], []
        for _ in range(int(n)):
            ep = self.episodes[int(self.draw_rng.randint(len(self.episodes)))]
            row = int(self.draw_rng.randint(len(ep["action"])))
            m = np.unpackbits(ep["map_bits"][row], bitorder="little").astype(np.float32)
            obs.append(np.concatenate((m, ep["belief_vec"][row])))
            actions.append(ep["action"][row])
            ids.append((ep["meta"]["episode_id"], int(ep["step"][row])))
        self.draws += int(n)
        return {"obs": torch.as_tensor(np.stack(obs), device=device),
                "actions": torch.as_tensor(np.stack(actions), device=device), "rows": ids}

    def state_dict(self):
        return copy.deepcopy({"format": "vnext-success-replay-v1", "capacity": self.capacity,
                              "rows_per_episode": self.rows_per_episode, "allowed_bar_counts": self.allowed_bar_counts,
                              "episodes": self.episodes,
                              "selection_seed": self.selection_seed,
                              "seen_ids": sorted(self.seen_ids), "eligible_episodes_seen": self.eligible_episodes_seen,
                              "successes_rejected": self.successes_rejected, "draws": self.draws,
                              "select_rng": self.select_rng.get_state(), "draw_rng": self.draw_rng.get_state()})

    def load_state_dict(self, state):
        if state["format"] != "vnext-success-replay-v1" or state["capacity"] != self.capacity \
                or state["rows_per_episode"] != self.rows_per_episode or len(state["episodes"]) > self.capacity:
            raise ValueError("incompatible/beyond-bound replay state")
        if tuple(state.get("allowed_bar_counts", (20, 205))) != self.allowed_bar_counts:
            raise ValueError("replay density contract differs from configured bank")
        if any(ep["meta"]["bars"] not in self.allowed_bar_counts for ep in state["episodes"]):
            raise ValueError("stored episode violates replay density contract")
        self.episodes = copy.deepcopy(state["episodes"])
        self.selection_seed = int(state["selection_seed"])
        self.seen_ids = set(state["seen_ids"])
        self.eligible_episodes_seen = int(state["eligible_episodes_seen"])
        self.successes_rejected = int(state["successes_rejected"])
        self.draws = int(state["draws"])
        self.select_rng.set_state(state["select_rng"])
        self.draw_rng.set_state(state["draw_rng"])

    def save_archive(self, path):
        arrays, meta = {}, []
        for k, ep in enumerate(self.episodes):
            meta.append(ep["meta"])
            for field in ("map_bits", "belief_vec", "action", "mode", "step", "f_delta", "category"):
                arrays[f"e{k}_{field}"] = ep[field]
        header = {"format": "vnext-success-replay-v1", "obs_schema": "vnext-obs-v2",
                  "obs_exact": True, "episodes": meta, "rows": len(self), "capacity": self.capacity,
                  "rows_per_episode": self.rows_per_episode, "allowed_bar_counts": self.allowed_bar_counts}
        arrays["header"] = np.frombuffer(json.dumps(header, sort_keys=True).encode(), dtype=np.uint8)
        with Path(path).open("xb") as stream:
            np.savez_compressed(stream, **arrays)


class PPOUpdate:
    """Per128-episode PPO update; whole-batch transaction includes replay.

    Transient rollout tensors stay CPU; minibatches transferred to device.
    Input rollout fields obs,states,actions,old_neglogp,old_mu,old_sigma,
    old_values,rewards,done,alive all have leading[T,N].
    Caller masks every route-excluded env column entirely before update.
    """
    def __init__(self, actor, device="cpu", seed=0, critic=None, minibatch=512, actor_mask_overridden=False):
        if isinstance(minibatch, bool) or not isinstance(minibatch, int) or minibatch <= 0:
            raise ValueError("minibatch must be a positive integer")
        if type(actor_mask_overridden) is not bool:
            raise ValueError("actor_mask_overridden must be boolean")
        self.minibatch = minibatch
        # Opt-in (default False keeps the original update byte-identical). When True, rows whose executed command
        # was replaced by the native D override (d_latch | d_scan | d_enforced) are excluded from the actor PPO loss,
        # the actor advantage normalisation and the KL rollback statistic. They stay in GAE and the critic loss.
        self.actor_mask_overridden = actor_mask_overridden
        self.actor, self.device = actor, torch.device(device)
        self.actor.to(self.device).eval()
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(int(seed))
            self.critic = (critic if critic is not None else Critic()).to(self.device)
            self.update_cpu_rng = torch.get_rng_state().clone()
        self.actor_params = [p for n, p in actor.a2c_network.named_parameters()
                             if not n.startswith("value.") and n != "sigma"]
        self.actor_optimizer = torch.optim.Adam(self.actor_params, lr=3e-5, eps=1e-8)
        self.critic_optimizer = torch.optim.Adam(self.critic.parameters(), lr=1e-4, eps=1e-8)
        self.shuffle_rng = torch.Generator(device="cpu").manual_seed(int(seed) + 100)
        self.update_cuda_rng = None
        if self.device.type == "cuda":
            self.cuda_index = self.device.index if self.device.index is not None else torch.cuda.current_device()
            with torch.random.fork_rng(devices=[self.cuda_index]):
                torch.cuda.manual_seed(int(seed) + 200)
                self.update_cuda_rng = torch.cuda.get_rng_state(self.cuda_index).clone()
        self.updates_attempted = 0
        self.updates_accepted = 0

    @contextmanager
    def _isolated_update_rng(self):
        devices = [self.cuda_index] if self.device.type == "cuda" else []
        with torch.random.fork_rng(devices=devices):
            torch.set_rng_state(self.update_cpu_rng)
            if devices:
                torch.cuda.set_rng_state(self.update_cuda_rng, self.cuda_index)
            try:
                yield
            finally:
                self.update_cpu_rng = torch.get_rng_state().clone()
                if devices:
                    self.update_cuda_rng = torch.cuda.get_rng_state(self.cuda_index).clone()

    @torch.no_grad()
    def predict_value(self, states):
        return self.critic(states.to(self.device)).detach()

    def state_dict(self):
        return copy.deepcopy({"format": "vnext-episodic-dev-ppo-v1", "actor": self.actor.state_dict(),
                              "minibatch": self.minibatch,
                              "critic": self.critic.state_dict(), "actor_optimizer": self.actor_optimizer.state_dict(),
                              "critic_optimizer": self.critic_optimizer.state_dict(),
                              "shuffle_rng": self.shuffle_rng.get_state(), "update_cpu_rng": self.update_cpu_rng,
                              "update_cuda_rng": self.update_cuda_rng, "updates_attempted": self.updates_attempted,
                              "updates_accepted": self.updates_accepted})

    def load_state_dict(self, state):
        if state["format"] != "vnext-episodic-dev-ppo-v1":
            raise ValueError("not an episodic DEV PPO checkpoint")
        if state.get("minibatch", 512) != self.minibatch:
            raise ValueError("checkpoint minibatch differs from configured trainer")
        self.actor.load_state_dict(state["actor"], strict=True)
        self.critic.load_state_dict(state["critic"], strict=True)
        self.actor_optimizer.load_state_dict(state["actor_optimizer"])
        self.critic_optimizer.load_state_dict(state["critic_optimizer"])
        self.shuffle_rng.set_state(state["shuffle_rng"])
        self.update_cpu_rng = state["update_cpu_rng"].clone()
        self.update_cuda_rng = state["update_cuda_rng"]
        self.updates_attempted = int(state["updates_attempted"])
        self.updates_accepted = int(state["updates_accepted"])
        self.actor.eval()

    @torch.no_grad()
    def _full_kl(self, obs, old_mu, old_sigma, chunk=None, mask=None):
        chunk = self.minibatch if chunk is None else chunk
        total, maximum, n = 0.0, 0.0, 0
        for offset in range(0, len(obs), chunk):
            batch = obs[offset:offset + chunk].to(self.device)
            mu = ST.latent_mu(self.actor, batch)
            sigma = self.actor._std_like(mu)
            kl = normal_kl_old_new(old_mu[offset:offset + chunk].to(self.device),
                                   old_sigma[offset:offset + chunk].to(self.device), mu, sigma)
            if not bool(torch.isfinite(kl).all()):
                return float("nan"), float("nan")
            if mask is not None:
                kl = kl[mask[offset:offset + chunk].to(self.device)]
                if not len(kl):
                    continue
            total += float(kl.double().sum())
            maximum = max(maximum, float(kl.max()))
            n += len(kl)
        return total / max(1, n), maximum

    def update(self, rollout, replay=None, replay_steps=0, *, consume_rollout=False,
               cpu_compaction_chunk_rows=0):
        if replay_steps not in (0, 16):
            raise ValueError("fixed DEV replay schedule is0 or16 steps")
        columns = ('obs', 'states', 'actions', 'old_neglogp', 'old_mu', 'old_sigma', 'old_values')
        indices = _cpu_compaction_inputs(rollout, columns, cpu_compaction_chunk_rows, consume_rollout)
        self.actor.eval()
        alive = rollout["alive"].bool().cpu()
        advantages, returns = finite_horizon_gae(rollout["rewards"].cpu(), rollout["old_values"].cpu(),
                                                 rollout["done"].bool().cpu(), alive)
        actor_mask = None
        if self.actor_mask_overridden:
            for key in ("d_latch", "d_scan", "d_enforced"):
                if key not in rollout or rollout[key].shape != alive.shape or rollout[key].dtype != torch.bool:
                    raise ValueError("actor_mask_overridden requires boolean [T,N] " + key)
            overridden = (rollout["d_latch"] | rollout["d_scan"] | rollout["d_enforced"]).cpu()
            actor_rows = alive & ~overridden
            if not bool(actor_rows.any()):
                raise ValueError("actor_mask_overridden left no actor rows")
            # GAE above used every alive row; only the actor statistics use the non-overridden rows.
            advantages = normalized_live_advantages(advantages, actor_rows)[alive]
            actor_mask = actor_rows[alive]
        else:
            advantages = normalized_live_advantages(advantages, alive)[alive]
        data = {}
        for key in columns:
            source = rollout.pop(key) if consume_rollout else rollout[key]
            data[key] = (_compact_cpu_rows_(source, indices, cpu_compaction_chunk_rows)
                         if indices is not None else source.detach().cpu()[alive])
            del source
        data["returns"], data["advantages"] = returns[alive], advantages
        if actor_mask is not None:
            data["actor_mask"] = actor_mask
        n = len(advantages)
        if not n or any(not (_finite_cpu_rows(t, cpu_compaction_chunk_rows) if indices is not None
                             else bool(torch.isfinite(t).all())) for t in data.values()):
            raise ValueError("empty or nonfinite PPO batch")
        transaction = {"actor": copy.deepcopy(self.actor.state_dict()), "critic": copy.deepcopy(self.critic.state_dict()),
                       "actor_optimizer": copy.deepcopy(self.actor_optimizer.state_dict()),
                       "critic_optimizer": copy.deepcopy(self.critic_optimizer.state_dict())}
        rms = {k: v.clone() for k, v in self.actor.state_dict().items()
               if k.startswith("running_mean_std.") or k.startswith("value_mean_std.")}
        receipt = {"samples": n, "minibatch": self.minibatch, "ppo_epochs": [], "replay_steps_requested": replay_steps,
                   "replay_steps_done": 0, "replay_losses": [], "replay_rows": [], "rollback": False,
                   "replay_availability": ('DISABLED_ARM_A' if not replay_steps else
                                           'AVAILABLE' if replay is not None and len(replay) else
                                           'NO_SUCCESS_REPLAY_AVAILABLE'),
                   "cutoff": None, "preupdate_kl": self._full_kl(data["obs"], data["old_mu"], data["old_sigma"])[0]}
        kl_mask = data.get("actor_mask")
        if kl_mask is not None:
            receipt["actor_mask_overridden"] = dict(actor_rows=int(kl_mask.sum()), masked_rows=int((~kl_mask).sum()),
                                                    minibatches_without_actor_rows=0,
                                                    scope="preupdate_kl uses all rows; epoch/final KL actor rows only")
        receipt['optimizer_steps'] = {name: dict(attempted=0, executed=0, accepted=0, rejected=0)
                                      for name in ('ppo_actor', 'ppo_critic', 'replay_actor')}
        self.updates_attempted += 1
        try:
            if not np.isfinite(receipt["preupdate_kl"]) or abs(receipt["preupdate_kl"]) > 1e-6:
                raise ValueError("behavior and current actor differ before PPO update")
            with self._isolated_update_rng():
                for epoch in range(4):
                    permutation = torch.randperm(n, generator=self.shuffle_rng)
                    aloss, vloss, nb = 0.0, 0.0, 0
                    for start in range(0, n, self.minibatch):
                        idx = permutation[start:start + self.minibatch]
                        b = {k: v[idx].to(self.device) for k, v in data.items()}
                        out = self.actor({"obs": b["obs"].clone(), "is_train": True,
                                          "prev_actions": b["actions"]})
                        log_ratio = b["old_neglogp"] - out["prev_neglogp"]
                        ratio = log_ratio.clamp(-10.0, 10.0).exp()
                        actor_step = True
                        if kl_mask is None:
                            loss_a = -torch.minimum(ratio * b["advantages"],
                                                    ratio.clamp(.8, 1.2) * b["advantages"]).mean()
                        else:
                            surrogate = -torch.minimum(ratio * b["advantages"],
                                                       ratio.clamp(.8, 1.2) * b["advantages"])
                            rows = b["actor_mask"]
                            actor_step = bool(rows.any())
                            # Boolean indexing: masked rows receive exactly zero gradient; with every row kept this
                            # is the same mean over the same elements as the unmasked path.
                            loss_a = surrogate[rows].mean() if actor_step else surrogate.sum() * 0.0
                        predicted = self.critic(b["states"])
                        loss_v = (predicted - b["returns"]).square().mean()
                        if not bool(torch.isfinite(loss_a)) or not bool(torch.isfinite(loss_v)):
                            raise FloatingPointError("nonfinite PPO loss")
                        self.actor_optimizer.zero_grad(set_to_none=True)
                        self.critic_optimizer.zero_grad(set_to_none=True)
                        if actor_step:
                            loss_a.backward()
                        loss_v.backward()
                        if actor_step:
                            torch.nn.utils.clip_grad_norm_(self.actor_params, 1.0, error_if_nonfinite=True)
                        torch.nn.utils.clip_grad_norm_(self.critic.parameters(), 1.0, error_if_nonfinite=True)
                        if actor_step:
                            self._optimizer_step(self.actor_optimizer, receipt, 'ppo_actor')
                        else:
                            # No Adam step at all: a zero-gradient Adam step would still move parameters by momentum.
                            receipt["actor_mask_overridden"]["minibatches_without_actor_rows"] += 1
                        self._optimizer_step(self.critic_optimizer, receipt, 'ppo_critic')
                        aloss += float(loss_a.detach())
                        vloss += float(loss_v.detach())
                        nb += 1
                    mean_kl, max_kl = self._full_kl(data["obs"], data["old_mu"], data["old_sigma"], mask=kl_mask)
                    receipt["ppo_epochs"].append({"epoch": epoch, "actor_loss": aloss / nb,
                                                  "critic_loss": vloss / nb, "mean_kl": mean_kl,
                                                  "max_row_kl": max_kl})
                    if not np.isfinite(mean_kl) or mean_kl > .04:
                        receipt["cutoff"] = "ppo_whole_rollout_kl"
                        break
                if receipt["cutoff"] is None and replay_steps and replay is not None and len(replay):
                    for _ in range(replay_steps):
                        batch = replay.sample(256, self.device)
                        mu = ST.latent_mu(self.actor, batch["obs"])
                        target = self.actor._atanh(batch["actions"]).detach()
                        loss = .05 * (mu - target).square().mean()
                        if not bool(torch.isfinite(loss)):
                            raise FloatingPointError("nonfinite success replay loss")
                        self.actor_optimizer.zero_grad(set_to_none=True)
                        loss.backward()
                        torch.nn.utils.clip_grad_norm_(self.actor_params, 1.0, error_if_nonfinite=True)
                        self._optimizer_step(self.actor_optimizer, receipt, 'replay_actor')
                        receipt["replay_losses"].append(float(loss.detach()))
                        receipt["replay_rows"].extend(batch["rows"])
                        receipt["replay_steps_done"] += 1
                mean_kl, max_kl = self._full_kl(data["obs"], data["old_mu"], data["old_sigma"], mask=kl_mask)
                receipt["final_mean_kl"], receipt["final_max_row_kl"] = mean_kl, max_kl
                if kl_mask is not None:
                    # Monitoring only (drift on overridden rows); the rollback rule uses the actor-row KL above.
                    receipt["final_mean_kl_all_rows"], receipt["final_max_row_kl_all_rows"] = self._full_kl(
                        data["obs"], data["old_mu"], data["old_sigma"])
                if not np.isfinite(mean_kl) or mean_kl > .04:
                    receipt["cutoff"] = receipt["cutoff"] or "combined_ppo_replay_whole_rollout_kl"
                all_finite = finite_tree((self.actor.state_dict(), self.critic.state_dict(),
                                          self.actor_optimizer.state_dict(), self.critic_optimizer.state_dict()))
                if not all_finite:
                    receipt["cutoff"] = "nonfinite_parameters_or_buffers"
                if any(not torch.equal(v, self.actor.state_dict()[k]) for k, v in rms.items()):
                    receipt["cutoff"] = "actor_normalization_changed"
            if receipt["cutoff"]:
                self._restore_transaction(transaction)
                receipt["rollback"] = True
            else:
                self.updates_accepted += 1
        except Exception as exc:
            self._restore_transaction(transaction)
            receipt['rollback'] = True
            receipt['cutoff'] = 'update_exception'
            receipt['error'] = repr(exc)
            receipt['requires_abort'] = True
        for counts in receipt['optimizer_steps'].values():
            counts['rejected' if receipt['rollback'] else 'accepted'] = counts['executed']
        return receipt

    @staticmethod
    def _optimizer_step(optimizer, receipt, name):
        receipt['optimizer_steps'][name]['attempted'] += 1
        optimizer.step()
        receipt['optimizer_steps'][name]['executed'] += 1

    def _restore_transaction(self, transaction):
        self.actor.load_state_dict(transaction["actor"], strict=True)
        self.critic.load_state_dict(transaction["critic"], strict=True)
        self.actor_optimizer.load_state_dict(transaction["actor_optimizer"])
        self.critic_optimizer.load_state_dict(transaction["critic_optimizer"])
        self.actor_optimizer.zero_grad(set_to_none=True)
        self.critic_optimizer.zero_grad(set_to_none=True)
        self.actor.eval()
