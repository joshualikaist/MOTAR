"""Frames, quaternions and the pinhole camera model for MOTAR vNext.

The camera is BODY-FIXED: its pose follows the full vehicle attitude (roll, pitch, yaw). This is the vNext fix for the
audit finding that the S3-W simulation renders a yaw-only (level) camera while the real OAK-D is fixed to the body
(evidence/03 Q1, navrl_detector.py:820-831). A yaw-only camera is still available (`level_camera=True`) so the two can
be compared (hypothesis H3).
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch

# Camera optical axes expressed in body FLU: x_C = right = -y_B, y_C = down = -z_B, z_C = forward = +x_B.
R_B_C = torch.tensor([[0.0, 0.0, 1.0],
                      [-1.0, 0.0, 0.0],
                      [0.0, -1.0, 0.0]])


def quat_normalize(q: torch.Tensor) -> torch.Tensor:
    return q / q.norm(dim=-1, keepdim=True).clamp(min=1e-12)


def quat_to_rotmat(q: torch.Tensor) -> torch.Tensor:
    """xyzw quaternion [..., 4] -> rotation matrix [..., 3, 3] (active rotation, R @ v)."""
    q = quat_normalize(q)
    x, y, z, w = q.unbind(-1)
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return torch.stack([
        torch.stack([1 - 2 * (yy + zz), 2 * (xy - wz), 2 * (xz + wy)], -1),
        torch.stack([2 * (xy + wz), 1 - 2 * (xx + zz), 2 * (yz - wx)], -1),
        torch.stack([2 * (xz - wy), 2 * (yz + wx), 1 - 2 * (xx + yy)], -1),
    ], -2)


def quat_from_euler(roll: torch.Tensor, pitch: torch.Tensor, yaw: torch.Tensor) -> torch.Tensor:
    """ZYX (yaw, then pitch, then roll) Euler angles -> xyzw quaternion."""
    cr, sr = torch.cos(roll * 0.5), torch.sin(roll * 0.5)
    cp, sp = torch.cos(pitch * 0.5), torch.sin(pitch * 0.5)
    cy, sy = torch.cos(yaw * 0.5), torch.sin(yaw * 0.5)
    return torch.stack([
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
        cr * cp * cy + sr * sp * sy,
    ], -1)


def yaw_of(q: torch.Tensor) -> torch.Tensor:
    x, y, z, w = quat_normalize(q).unbind(-1)
    return torch.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


def level_quat(q: torch.Tensor) -> torch.Tensor:
    """The heading-frame (yaw-only) quaternion of q."""
    yaw = yaw_of(q)
    zero = torch.zeros_like(yaw)
    return quat_from_euler(zero, zero, yaw)


def world_to_heading(v_O: torch.Tensor, yaw: torch.Tensor) -> torch.Tensor:
    """Rotate world vectors [..., 3] into the heading frame H of yaw [...]."""
    c, s = torch.cos(yaw), torch.sin(yaw)
    x, y, z = v_O.unbind(-1)
    return torch.stack([c * x + s * y, -s * x + c * y, z], -1)


def heading_to_world(v_H: torch.Tensor, yaw: torch.Tensor) -> torch.Tensor:
    c, s = torch.cos(yaw), torch.sin(yaw)
    x, y, z = v_H.unbind(-1)
    return torch.stack([c * x - s * y, s * x + c * y, z], -1)


@dataclass(frozen=True)
class PinholeCamera:
    """Pinhole model of the depth image the modules consume (already rectified, depth aligned to RGB).

    Defaults are the vehicle team's corrected intrinsics for setting D, 624x468 (DECLARED; the driver camera_info says
    fx 500.47, conflict open in spec 1.3-12), scaled by `downsample`. Mount = (0.075, 0, 0.025) m, level (DECLARED,
    photo estimate)."""

    width: int = 624
    height: int = 468
    fx: float = 473.8
    fy: float = 473.8
    cx: float = 309.5
    cy: float = 246.7
    mount_B: tuple = (0.075, 0.0, 0.025)
    mount_pitch_rad: float = 0.0          # positive = camera pitched down (open question: ~2.5 deg seen once)
    min_range_m: float = 0.315            # OAK-D MinZ (DECLARED); depth closer than this cannot be measured
    max_range_m: float = 10.0             # trusted range for mapping (resolution 0.42 m at 10 m, DECLARED)

    def scaled(self, downsample: int) -> "PinholeCamera":
        d = float(downsample)
        return PinholeCamera(width=int(self.width // downsample), height=int(self.height // downsample),
                             fx=self.fx / d, fy=self.fy / d, cx=(self.cx + 0.5) / d - 0.5, cy=(self.cy + 0.5) / d - 0.5,
                             mount_B=self.mount_B, mount_pitch_rad=self.mount_pitch_rad,
                             min_range_m=self.min_range_m, max_range_m=self.max_range_m)

    @property
    def hfov_rad(self) -> float:
        return 2.0 * math.atan(self.width / (2.0 * self.fx))

    @property
    def vfov_rad(self) -> float:
        return 2.0 * math.atan(self.height / (2.0 * self.fy))

    def pixel_rays_C(self, device=None) -> torch.Tensor:
        """Unit-z rays [H, W, 3] in the camera frame: (u - cx)/fx, (v - cy)/fy, 1. Depth d along z gives point d*ray."""
        v, u = torch.meshgrid(torch.arange(self.height, device=device, dtype=torch.float32),
                              torch.arange(self.width, device=device, dtype=torch.float32), indexing="ij")
        return torch.stack([(u - self.cx) / self.fx, (v - self.cy) / self.fy, torch.ones_like(u)], -1)

    def R_B_C(self, device=None) -> torch.Tensor:
        """Camera-to-body rotation including the mount pitch (rotation about body y; positive pitches the view down)."""
        p = self.mount_pitch_rad
        c, s = math.cos(p), math.sin(p)
        R_pitch = torch.tensor([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])
        return (R_pitch @ R_B_C).to(device)


def camera_pose_O(cam: PinholeCamera, p_O: torch.Tensor, q_O_B: torch.Tensor, level_camera: bool = False):
    """Camera origin [N,3] and rotation R_O_C [N,3,3] in O for vehicle poses (p_O [N,3], q_O_B [N,4]).

    level_camera=True reproduces the S3-W simulation (yaw-only camera) for the H3 comparison."""
    q = level_quat(q_O_B) if level_camera else q_O_B
    R_O_B = quat_to_rotmat(q)
    mount = torch.tensor(cam.mount_B, device=p_O.device, dtype=p_O.dtype)
    origin = p_O + (R_O_B @ mount)
    R_O_C = R_O_B @ cam.R_B_C(p_O.device).to(p_O.dtype)
    return origin, R_O_C


def depth_to_points_O(depth_z: torch.Tensor, cam: PinholeCamera, origin_O: torch.Tensor, R_O_C: torch.Tensor):
    """z-depth images [N, H, W] -> points [N, H, W, 3] in O (invalid pixels are the caller's business)."""
    rays = cam.pixel_rays_C(depth_z.device)                          # [H, W, 3]
    pts_C = rays.unsqueeze(0) * depth_z.unsqueeze(-1)               # [N, H, W, 3]
    return torch.einsum("nij,nhwj->nhwi", R_O_C, pts_C) + origin_O[:, None, None, :]
