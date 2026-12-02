"""Teacher request <-> policy action for the vNext C-plan actor (convention C-H, navrl_vnext.actions_to_request).

Policy action a in [-1, 1]^4: (a0, a1) * vmax is the heading-frame horizontal velocity (norm capped at vmax by the
environment), a2 is unused (altitude held by the controller; label 0), a3 * yaw_rate_max is the yaw rate.

`request_to_actions` here differs from navrl_vnext.request_to_actions (a test driver helper) in one point: an O-frame
request whose horizontal norm exceeds vmax is first scaled to vmax along its direction, then expressed as an action.
navrl_vnext clamps each component to [-1, 1], which changes the direction of an over-cap diagonal request; after the
environment's own norm cap both give the same executed command whenever |v_H| <= vmax (equivalence test), and ours
keeps the direction otherwise. `label_clip` (< 1) keeps labels inside the squashed Gaussian's open support: a label at
+-1 would drive the latent mean to infinity (atanh), which with the PPO latent margin (NAVRL_LATENT_MARGIN 2.0) and a
fixed latent std would leave no exploration on that axis; atanh(0.95) = 1.83 < 2.0.

vmax 2.0 m/s (NAVRL_MAX_VELOCITY, D-2026-12-01-5), yaw_rate_max 1.5708 rad/s (D-2026-11-30-6).
"""
from __future__ import annotations

import torch

VMAX_MPS = 2.0
YAW_RATE_MAX = 1.5708
ACTION_DIM = 4
LABEL_CLIP = 0.95


def request_to_actions(v_O: torch.Tensor, yaw_rate: torch.Tensor, yaw_est: torch.Tensor, vmax: float = VMAX_MPS,
                       yaw_rate_max: float = YAW_RATE_MAX, label_clip: float | None = None) -> torch.Tensor:
    """O-frame velocity request [N, >=2] and yaw rate [N] at the estimated yaw [N] -> action [N, 4] (direction-
    preserving norm cap at vmax; a2 = 0). label_clip: optional symmetric clip (< 1) of the result."""
    c, s = torch.cos(yaw_est), torch.sin(yaw_est)
    vx = c * v_O[:, 0] + s * v_O[:, 1]
    vy = -s * v_O[:, 0] + c * v_O[:, 1]
    n = torch.sqrt(vx * vx + vy * vy)
    k = torch.clamp(float(vmax) / n.clamp(min=1e-9), max=1.0)
    a = torch.zeros(v_O.shape[0], ACTION_DIM, device=v_O.device, dtype=torch.float32)
    a[:, 0] = vx * k / float(vmax)
    a[:, 1] = vy * k / float(vmax)
    a[:, 3] = yaw_rate / float(yaw_rate_max)
    a = a.clamp(-1.0, 1.0)
    if label_clip is not None:
        if not (0.0 < float(label_clip) <= 1.0):
            raise ValueError("label_clip must be in (0, 1]")
        a = a.clamp(-float(label_clip), float(label_clip))
    return a


def actions_to_request(actions: torch.Tensor, yaw_est: torch.Tensor, vmax: float = VMAX_MPS,
                       yaw_rate_max: float = YAW_RATE_MAX):
    """Same arithmetic as navrl_vnext.actions_to_request (copied so this module needs no Isaac-side import; the test
    compares both when navrl_vnext is importable): action [N, 4] -> (v_des O-frame [N, 3] (vz 0), yaw rate [N])."""
    a = actions.clamp(-1.0, 1.0)
    v_H = a[:, 0:2] * float(vmax)
    n = v_H.norm(dim=-1, keepdim=True)
    v_H = v_H * torch.clamp(float(vmax) / n.clamp(min=1e-9), max=1.0)
    c, s = torch.cos(yaw_est), torch.sin(yaw_est)
    v_des = torch.stack([c * v_H[:, 0] - s * v_H[:, 1], s * v_H[:, 0] + c * v_H[:, 1], torch.zeros_like(c)], -1)
    return v_des, a[:, 3] * float(yaw_rate_max)
