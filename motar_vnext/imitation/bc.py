"""Behaviour cloning of the privileged teacher into the vNext PPO actor (C1', D-2026-12-02-2).

Loss: weighted MSE between the deterministic action tanh(mu) (what PPO's player executes) and the teacher label, per
axis weights (x, y, z, yaw) = (1, 1, 0.1, 1) by default (z is unused: label 0), sample weight from the buffer (0 for
samples whose executed command is D's: SCAN, STOP-HOLD latch, RECOVER / HOLD), plus the PPO latent margin penalty
(NAVRL_LATENT_MARGIN 2.0, coef 0.01 in the launcher) so BC does not leave the latent mean where PPO would penalise it.
Only the actor parameters are trained (a2c_network.* except the unused actor value head); input statistics are fitted
once on the training split (student.fit_obs_norm) and then frozen (model.eval() in every forward pass).

Reported per evaluation: held-out-episode MSE (weighted), per-mode MSE, and two baselines on the same held-out set:
the constant mean-label predictor and the untrained network (negative controls: a working BC must beat both).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import torch

from motar_vnext import planner_a as PA
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import student as ST


@dataclass(frozen=True)
class BCConfig:
    lr: float = 3e-4
    batch_size: int = 256
    steps: int = 500
    weight_decay: float = 0.0
    grad_clip: float = 1.0
    axis_weights: tuple = (1.0, 1.0, 0.1, 1.0)
    latent_margin: float = 2.0
    latent_margin_coef: float = 0.01
    eval_every: int = 50
    seed: int = 0


def _trainable(model):
    return [p for n, p in model.a2c_network.named_parameters() if not n.startswith("value.") and n != "sigma"]


def weighted_mse(pred, target, w, axis_w):
    aw = torch.as_tensor(axis_w, dtype=pred.dtype)
    per = ((pred - target) ** 2 * aw).sum(-1) / aw.sum()
    return (per * w).sum() / w.sum().clamp(min=1e-9)


@torch.no_grad()
def evaluate(model, buf: DS.RingBuffer, idx: torch.Tensor, axis_w=BCConfig.axis_weights, chunk: int = 1024,
             const_action: torch.Tensor | None = None) -> dict:
    model.eval()
    preds, tg, ws, md = [], [], [], []
    for s in range(0, idx.numel(), chunk):
        d = buf.get(idx[s:s + chunk])
        preds.append(ST.deterministic_action(model, d["obs"]))
        tg.append(d["action"]); ws.append(d["weight"]); md.append(d["mode"].long())
    if not preds:
        return {"n": 0}
    p, t, w, m = torch.cat(preds), torch.cat(tg), torch.cat(ws), torch.cat(md)
    out = {"n": int((w > 0).sum()), "mse": float(weighted_mse(p, t, w, axis_w)),
           "mse_axis": (((p - t) ** 2 * w[:, None]).sum(0) / w.sum().clamp(min=1e-9)).tolist(), "per_mode": {}}
    for k in range(PA.NUM_MODES):
        sel = (m == k) & (w > 0)
        if bool(sel.any()):
            out["per_mode"][PA.MODE_NAMES[k]] = {"n": int(sel.sum()),
                                                 "mse": float(weighted_mse(p[sel], t[sel], w[sel], axis_w))}
    if const_action is not None:
        out["mse_const_baseline"] = float(weighted_mse(const_action.expand_as(t), t, w, axis_w))
    return out


def label_mean(buf, idx):
    d = buf.get(idx)
    w = d["weight"]
    return (d["action"] * w[:, None]).sum(0) / w.sum().clamp(min=1e-9)


class BCTrainer:
    def __init__(self, model, buf: DS.RingBuffer, cfg: BCConfig = BCConfig()):
        self.model, self.buf, self.cfg = model, buf, cfg
        self.opt = torch.optim.Adam(_trainable(model), lr=cfg.lr, weight_decay=cfg.weight_decay)
        self.g = torch.Generator()
        self.g.manual_seed(int(cfg.seed) + 31_000_003)
        self.history = []
        self.norm_fitted = False
        self.total_steps = 0

    def fit_norm(self, train_idx, chunk: int = 2048):
        rec = ST.fit_obs_norm(self.model, (self.buf.obs(train_idx[s:s + chunk])
                                           for s in range(0, train_idx.numel(), chunk)))
        self.norm_fitted = True
        return rec

    def train(self, train_idx: torch.Tensor, val_idx: torch.Tensor | None = None, steps: int | None = None) -> list:
        cfg = self.cfg
        if not self.norm_fitted:
            self.fit_norm(train_idx)
        w_all = self.buf.data["weight"][train_idx]
        usable = train_idx[w_all > 0]
        if usable.numel() == 0:
            raise ValueError("no training sample with weight > 0")
        steps = cfg.steps if steps is None else int(steps)
        const = label_mean(self.buf, usable)
        for it in range(steps):
            b = usable[torch.randint(usable.numel(), (min(cfg.batch_size, usable.numel()),), generator=self.g)]
            d = self.buf.get(b)
            self.model.eval()                                 # frozen input statistics (rl_games updates them in train)
            mu = ST.latent_mu(self.model, d["obs"])
            loss = weighted_mse(torch.tanh(mu), d["action"], d["weight"], cfg.axis_weights)
            margin = (mu.abs() - cfg.latent_margin).clamp(min=0.0).pow(2).sum(-1).mean()
            total = loss + cfg.latent_margin_coef * margin
            self.opt.zero_grad(set_to_none=True)
            total.backward()
            torch.nn.utils.clip_grad_norm_(_trainable(self.model), cfg.grad_clip)
            self.opt.step()
            self.total_steps += 1
            rec = {"step": self.total_steps, "loss": float(loss), "margin": float(margin)}
            if val_idx is not None and val_idx.numel() and (it % cfg.eval_every == 0 or it == steps - 1):
                ev = evaluate(self.model, self.buf, val_idx, cfg.axis_weights, const_action=const)
                rec.update({"val_mse": ev["mse"], "val_const_mse": ev.get("mse_const_baseline")})
            self.history.append(rec)
        return self.history

    def config(self):
        return asdict(self.cfg)
