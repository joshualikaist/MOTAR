"""Privilege flags and the audited ground-truth view of the C1' teacher (D-2026-12-02-2, spec 23.2).

Contract:
- The teacher may read simulator ground truth through `GTView` only. Each accessor takes the env mask for which the
  value is USED and ORs the matching flag into the per-env record, so the per-sample flags say which privileges the
  label actually used (not which ones were available).
- GT target position / velocity are released only for envs whose mode is in the allowed set (default OBSERVE, FINAL);
  for every other env the accessor returns the caller's deployable fallback, so a SEARCH label is bit-independent of
  the GT target (twin test in tests/test_vnext_imitation.py).
- Nothing here is ever handed to the student: the student's input is obs_builder.pack_actor(out.actor).

Flags (uint8 bit field, stored per sample):
  PRIV_GT_MAP           GT obstacle occupancy built the teacher's reach grid
  PRIV_STUDENT_BELIEF   the student's own presence belief chose the search viewpoint (SEARCH / RE_SEARCH)
  PRIV_GT_TARGET        GT target position / velocity (relative state) replaced the deployable track
  PRIV_MEASURED_TRACK   the deployable track drove the label (CONFIRM, or tracking modes without GT target)
  PRIV_NMF_BELIEF       opt-in: the teacher's NMF search belief (deployable inputs only) chose the viewpoint
Override bits (uint8, separate field): the executed command is D's own, not the label's:
  OVR_SCAN (D's start-up scan), OVR_LATCH (STOP-HOLD latch), OVR_RECOVER (RECOVER / HOLD), OVR_DEAD (env not alive).
"""
from __future__ import annotations

import torch

from motar_vnext import planner_a as PA

PRIV_GT_MAP = 1
PRIV_STUDENT_BELIEF = 2
PRIV_GT_TARGET = 4
PRIV_MEASURED_TRACK = 8
PRIV_NMF_BELIEF = 16      # opt-in: the NMF search belief (deployable inputs only) chose the viewpoint (2026-12-03)
PRIV_NAMES = {PRIV_GT_MAP: "gt_map", PRIV_STUDENT_BELIEF: "student_belief", PRIV_GT_TARGET: "gt_target",
              PRIV_MEASURED_TRACK: "measured_track", PRIV_NMF_BELIEF: "nmf_belief"}

OVR_SCAN = 1
OVR_LATCH = 2
OVR_RECOVER = 4
OVR_DEAD = 8
OVR_NAMES = {OVR_SCAN: "scan", OVR_LATCH: "latch", OVR_RECOVER: "recover_hold", OVR_DEAD: "dead"}

GT_TARGET_MODES_DEFAULT = (PA.OBSERVE, PA.FINAL)
FORBIDDEN_GT_TARGET_MODES = tuple(m for m in range(PA.NUM_MODES) if m not in GT_TARGET_MODES_DEFAULT)


def flag_names(bits: int, table=PRIV_NAMES) -> list:
    return [n for b, n in sorted(table.items()) if int(bits) & b]


class GTView:
    """Ground truth for the teacher, with an access record. sim: the bench requester-hook dict (or the Isaac adapter's
    equivalent) with 'p_est', 'p_true', 'target_p', 'target_v' and an obstacle description ('scene' with bar_xy /
    bar_r / bar_h, or 'boxes' = (lo [N, K, 3], hi [N, K, 3]))."""

    def __init__(self, sim: dict, num_envs: int, device=None, gt_target_modes=GT_TARGET_MODES_DEFAULT):
        bad = set(int(m) for m in gt_target_modes) & set(int(m) for m in FORBIDDEN_GT_TARGET_MODES)
        if bad:
            raise ValueError("GT target is forbidden in modes %s (D-2026-12-02-2)" % sorted(PA.MODE_NAMES[m] for m in bad))
        self._sim = sim
        self.N = int(num_envs)
        self.flags = torch.zeros(self.N, dtype=torch.uint8, device=device)
        self.gt_target_modes = tuple(int(m) for m in gt_target_modes)

    def _mark(self, mask: torch.Tensor, bit: int):
        self.flags |= (mask.to(torch.uint8) * bit)

    def est_shift_xy(self) -> torch.Tensor:
        """Translation true O -> estimated O (p_est - p_true) in xy; the teacher works in the estimated frame."""
        return (self._sim["p_est"] - self._sim["p_true"])[:, :2]

    def _points_est(self, points):
        transform = self._sim.get("to_est")
        if transform is not None:
            return transform(points)
        shift = self._sim["p_est"] - self._sim["p_true"]
        return points + shift.reshape((self.N,) + (1,) * (points.ndim - 2) + (3,))

    def _vectors_est(self, vectors):
        transform = self._sim.get("vec_to_est")
        return vectors if transform is None else transform(vectors)

    def target_state_est(self, mode: torch.Tensor, fallback_p: torch.Tensor, fallback_v: torch.Tensor,
                         confirmed=None):
        """(track_p [N, 3], track_v [N, 3], used [N] bool): GT target position in the estimated frame and GT velocity
        for envs in an allowed mode, the deployable fallback elsewhere (bit-exact copy)."""
        use = PA.mode_in(mode, self.gt_target_modes)
        if confirmed is not None:
            use = use & confirmed
        gt_p = self._points_est(self._sim["target_p"])
        gt_v = self._vectors_est(self._sim["target_v"])
        self._mark(use, PRIV_GT_TARGET)
        return (torch.where(use[:, None], gt_p, fallback_p), torch.where(use[:, None], gt_v, fallback_v), use)

    def target_acc_est(self, use):
        acc = self._sim.get("target_acc", torch.zeros_like(self._sim["target_v"]))
        self._mark(use, PRIV_GT_TARGET)
        return torch.where(use[:, None], self._vectors_est(acc), torch.zeros_like(acc))

    def obstacles(self, mask: torch.Tensor) -> dict:
        """Obstacle primitives in the estimated frame: {'kind': 'cylinder', 'xy', 'r', 'z_lo', 'z_hi'} or
        {'kind': 'box', 'lo', 'hi'}. Optional to_est/vec_to_est adapters support the yaw/translation E1 frame;
        without adapters the CPU bench's translation-only estimate is used."""
        self._mark(mask, PRIV_GT_MAP)
        if "scene" in self._sim and self._sim["scene"] is not None:
            sc = self._sim["scene"]
            bottom = torch.cat([sc.bar_xy, torch.zeros_like(sc.bar_h)[..., None]], -1)
            top = torch.cat([sc.bar_xy, sc.bar_h[..., None]], -1)
            b, t = self._points_est(bottom), self._points_est(top)
            return {"kind": "cylinder", "xy": b[..., :2], "r": sc.bar_r,
                    "z_lo": b[..., 2], "z_hi": t[..., 2]}
        lo, hi = self._sim["boxes"]
        # A yaw-frame change must rotate all corners, not just translate lo/hi.
        bits = torch.tensor([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)],
                            device=lo.device, dtype=torch.bool)
        corners = torch.where(bits[None, None], hi[..., None, :], lo[..., None, :])
        corners = self._points_est(corners)
        return {"kind": "box", "lo": corners.min(-2).values, "hi": corners.max(-2).values}

    def mark(self, mask: torch.Tensor, bit: int):
        """Record a non-GT input class (student belief, measured track) for the envs in mask."""
        if bit not in (PRIV_STUDENT_BELIEF, PRIV_MEASURED_TRACK, PRIV_NMF_BELIEF):
            raise ValueError("mark() is for non-GT inputs only")
        self._mark(mask, bit)
