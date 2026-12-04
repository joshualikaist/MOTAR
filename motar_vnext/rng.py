"""Counter-based per-environment random numbers for the batched (GPU) bench path (D-2026-12-04-6, GPU port).

Why: torch.Generator streams depend on the batch size (a draw of shape [N, k] shifts every later draw of the stream by
N * k) and the CPU (mt19937) and CUDA (Philox) generators produce different numbers. Here every value is a pure
function of (seed, stream, global env id, step, slot), computed with 32-bit integer arithmetic held in int64 tensors
(no product exceeds 2^49, so no signed overflow), so it is

- bit-identical on the CPU and on CUDA (integer ops only; the uniform is an exact 24-bit float32),
- independent of N and of the other environments (env e at step k always gets the same numbers),
- addressable (replay of one env or one step without replaying the others).

Normals use Box-Muller (log, sqrt, cos): these are float32 transcendental functions, so CPU and CUDA may differ by a
few ulp in a normal deviate (recorded by the equivalence check; uniforms and integers are exact).

Hash: Chris Wellons' `lowbias32` integer finaliser (bias 0.17 / 1e6 in his tests), chained over the key words. This is a
simulation noise source, not a cryptographic generator.
"""
from __future__ import annotations

import math

import torch

M32 = 0xFFFFFFFF

# stream ids (fixed; never renumber: changing one changes every scene of that stream)
STREAMS = {
    "scene_xy": 1, "scene_r": 2, "real_phase": 3, "real_width": 4, "yaw0": 5, "place_ang": 6, "place_dist": 7,
    "dynobs_u": 8, "dynobs_phase": 9, "dynobs_retry": 10, "target_speed": 11, "tau_v": 12, "delay": 13,
    "range_scale": 14, "sky_u": 21, "sky_r": 22, "blob": 23, "det_n_det": 24, "det_n_box": 25, "det_n_conf": 26,
    "det_n_fp": 27, "det_n_fpbox": 28, "ego_drift": 29, "ego_jump": 30, "ego_jd": 31, "route": 40, "beta": 50,
    "student": 51,
}


def _mul32(x: torch.Tensor, c: int) -> torch.Tensor:
    """(x * c) mod 2^32 for 0 <= x < 2^32 held in int64, without signed overflow (16-bit split of c)."""
    lo, hi = c & 0xFFFF, (c >> 16) & 0xFFFF
    return (x * lo + (((x * hi) & 0xFFFF) << 16)) & M32


def mix32(x: torch.Tensor) -> torch.Tensor:
    """lowbias32 finaliser on int64 tensors holding 32-bit values."""
    x = x & M32
    x = x ^ (x >> 16)
    x = _mul32(x, 0x7FEB352D)
    x = x ^ (x >> 15)
    x = _mul32(x, 0x846CA68B)
    x = x ^ (x >> 16)
    return x


def hash_words(*words) -> torch.Tensor:
    """Chain-hash broadcastable int64 tensors / ints (each reduced to 32 bits)."""
    h = None
    for w in words:
        if isinstance(w, torch.Tensor):
            w = w.to(torch.int64) & M32
            wm = mix32(w + 0x632BE5AB)
        else:                                        # Python int: the same arithmetic on the host (no device copy)
            w = int(w) & M32
            wm = _mix32_int((w + 0x632BE5AB) & M32)
        if h is None:
            h = mix32(w ^ 0x9E3779B9) if isinstance(w, torch.Tensor) else _mix32_int(w ^ 0x9E3779B9)
        else:
            h = mix32(h ^ wm)
    return h


def _mix32_int(x: int) -> int:
    x &= M32
    x ^= x >> 16
    x = (x * 0x7FEB352D) & M32
    x ^= x >> 15
    x = (x * 0x846CA68B) & M32
    x ^= x >> 16
    return x


class CounterRNG:
    """Per-env counter RNG. env_ids [N] are GLOBAL env indices (batch offset + local index), so a scene does not depend
    on how environments are batched."""

    def __init__(self, seed: int, env_ids: torch.Tensor):
        self.seed = int(seed)
        self.env_ids = env_ids.to(torch.int64)
        self.device = env_ids.device
        self._key = hash_words(self.seed & M32, (self.seed >> 32) & M32)       # Python int seed key

    def bits(self, stream: str | int, step: int, tail: tuple) -> torch.Tensor:
        """[N, *tail] uniformly distributed 32-bit integers (int64 tensor)."""
        sid = STREAMS[stream] if isinstance(stream, str) else int(stream)
        n_slot = int(math.prod(tail)) if tail else 1
        slot = torch.arange(n_slot, device=self.device, dtype=torch.int64)
        h = hash_words(self._key, sid, self.env_ids[:, None], int(step), slot[None, :])
        return h.reshape((self.env_ids.shape[0],) + tuple(tail))

    def uniform(self, stream, step: int, tail: tuple = ()) -> torch.Tensor:
        """[N, *tail] float32 in [0, 1): the top 24 bits / 2^24 (exact in float32, identical on every device)."""
        b = self.bits(stream, step, tail)
        return (b >> 8).to(torch.float32) * (1.0 / 16777216.0)

    def normal(self, stream, step: int, tail: tuple = ()) -> torch.Tensor:
        """[N, *tail] standard normals (Box-Muller from two independent uniform words; ulp-level device differences)."""
        sid = STREAMS[stream] if isinstance(stream, str) else int(stream)
        u1 = self.uniform(sid, step, tuple(tail) + (2,))
        a = (u1[..., 0] + (0.5 / 16777216.0)).clamp(max=1.0)          # (0, 1]: no log(0)
        b = u1[..., 1]
        return torch.sqrt(-2.0 * torch.log(a)) * torch.cos(2.0 * math.pi * b)

    def randint(self, stream, step: int, low: int, high_inclusive: int, tail: tuple = ()) -> torch.Tensor:
        """[N, *tail] int64 uniform on {low, ..., high_inclusive} (exact integer arithmetic; modulo bias < 2^-28 for
        small ranges)."""
        b = self.bits(stream, step, tail)
        return low + (b % (int(high_inclusive) - int(low) + 1))
