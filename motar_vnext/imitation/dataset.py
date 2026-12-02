"""Imitation dataset: RAM ring buffer and compact on-disk shards (C1', D-2026-12-02-2).

Each sample is the student observation EXACTLY as the actor sees it (obs_builder schema `vnext-obs-v2`, the packed
flat vector of pack_actor: map 2x32x32 | belief 32x32 | vector 40) plus the teacher label and provenance:

  obs_map_bits  uint8 [256]   the two binary map channels, bit-packed (exact: a non-binary map value is refused)
  obs_belief    float32 [1024] (exact; float16 optional for shards, then not bit-exact and flagged in the header)
  obs_vec       float32 [40]
  action        float32 [4]    teacher label in [-1, 1]^4 (pre-filter request, actions.request_to_actions)
  student_action float32 [4]   the student's deterministic action at collection time (NaN if no student yet)
  mode int8, episode int64, step int32, env int32, iteration int16, priv uint8 (privilege flags actually used),
  override uint8 (D's command executed), executed_teacher bool (beta-mixing draw), weight float32 (BC weight)

RAM: about 4.6 kB per sample with a float32 belief (100k samples ~ 0.46 GB). Shards (np.savez_compressed) are for small
runs only: `save_shard` refuses to write when the shard would exceed `max_bytes` or leave less than `min_free_bytes` on
the target filesystem (the host disk is nearly full; 2026-12-02 about 1.2-2.7 GB free).
The format header carries the observation schema and dimensions; `load_shard` refuses another schema.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil

import numpy as np
import torch

from motar_vnext import obs_builder as OB

FORMAT = "vnext-imitation-v1"
MAP_N = 2 * OB.MAP_CROP_N * OB.MAP_CROP_N              # 2048 binary values
MAP_BYTES = MAP_N // 8                                  # 256
BEL_N = OB.BELIEF_CROP_N * OB.BELIEF_CROP_N             # 1024
VEC_N = OB.ACTOR_VEC_DIM                                # 40
FLAT_N = OB.ACTOR_FLAT_DIM
ACT_N = 4
assert MAP_N + BEL_N + VEC_N == FLAT_N
_BITW = (2 ** torch.arange(8, dtype=torch.int32))       # little-endian bit weights

FIELDS = {   # name: (dtype, per-sample shape)
    "obs_map_bits": (torch.uint8, (MAP_BYTES,)),
    "obs_belief": (torch.float32, (BEL_N,)),
    "obs_vec": (torch.float32, (VEC_N,)),
    "action": (torch.float32, (ACT_N,)),
    "student_action": (torch.float32, (ACT_N,)),
    "mode": (torch.int8, ()),
    "episode": (torch.int64, ()),
    "step": (torch.int32, ()),
    "env": (torch.int32, ()),
    "iteration": (torch.int16, ()),
    "priv": (torch.uint8, ()),
    "override": (torch.uint8, ()),
    "executed_teacher": (torch.bool, ()),
    "weight": (torch.float32, ()),
}
FORBIDDEN_FIELD_WORDS = ("gt", "true", "target_p", "target_v", "scene", "critic", "privileged_obs")


def bytes_per_sample() -> int:
    return sum(torch.empty((), dtype=dt).element_size() * int(np.prod(sh) if sh else 1) for dt, sh in FIELDS.values())


def pack_map(map_flat: torch.Tensor) -> torch.Tensor:
    """[B, 2048] float {0, 1} -> [B, 256] uint8. Raises on any non-binary value (exactness)."""
    m = map_flat.detach().to("cpu")
    if not bool(((m == 0) | (m == 1)).all()):
        raise ValueError("actor_map must be binary to bit-pack exactly")
    b = m.to(torch.int32).reshape(-1, MAP_BYTES, 8)
    return (b * _BITW).sum(-1).to(torch.uint8)


def unpack_map(bits: torch.Tensor) -> torch.Tensor:
    """[B, 256] uint8 -> [B, 2048] float32."""
    x = bits.to(torch.int32)[..., None]
    return ((x >> torch.arange(8, dtype=torch.int32)) & 1).reshape(bits.shape[0], MAP_N).to(torch.float32)


def split_flat(obs_flat: torch.Tensor):
    if obs_flat.dim() != 2 or obs_flat.shape[1] != FLAT_N:
        raise ValueError("expected the packed actor observation [B, %d] (schema %s), got %s"
                         % (FLAT_N, OB.SCHEMA_VERSION, tuple(obs_flat.shape)))
    return obs_flat[:, :MAP_N], obs_flat[:, MAP_N:MAP_N + BEL_N], obs_flat[:, MAP_N + BEL_N:]


def obs_digest(obs_flat: torch.Tensor) -> list:
    """Per-row 16-hex SHA-256 of the float32 bytes (T-GT style comparisons)."""
    a = obs_flat.detach().to("cpu", torch.float32).contiguous().numpy()
    return [hashlib.sha256(r.tobytes()).hexdigest()[:16] for r in a]


class RingBuffer:
    """Fixed-capacity FIFO of imitation samples in RAM (torch CPU tensors). DAgger aggregation keeps the union of all
    iterations until the capacity is reached, then evicts the oldest samples."""

    def __init__(self, capacity: int):
        if capacity <= 0:
            raise ValueError("capacity must be > 0")
        self.capacity = int(capacity)
        self.data = {k: torch.zeros((self.capacity,) + sh, dtype=dt) for k, (dt, sh) in FIELDS.items()}
        self.size = 0
        self.head = 0                      # next write position
        self.total_added = 0

    def __len__(self):
        return self.size

    def ram_bytes(self) -> int:
        return sum(t.numel() * t.element_size() for t in self.data.values())

    def add(self, obs_flat: torch.Tensor, action: torch.Tensor, *, mode, episode, step, env, iteration=0, priv=0,
            override=0, executed_teacher=True, weight=1.0, student_action=None):
        """Append B samples. obs_flat [B, FLAT_N] must be obs_builder.pack_actor(out.actor) (nothing else)."""
        m, b, v = split_flat(obs_flat)
        B = obs_flat.shape[0]
        if action.shape != (B, ACT_N):
            raise ValueError("action must be [B, 4]")
        if not bool(torch.isfinite(obs_flat).all()) or not bool(torch.isfinite(action).all()):
            raise ValueError("non-finite observation or action")
        cols = {
            "obs_map_bits": pack_map(m), "obs_belief": b, "obs_vec": v, "action": action,
            "student_action": (torch.full((B, ACT_N), float("nan")) if student_action is None else student_action),
            "mode": mode, "episode": episode, "step": step, "env": env, "iteration": iteration, "priv": priv,
            "override": override, "executed_teacher": executed_teacher, "weight": weight,
        }
        idx = (self.head + torch.arange(B)) % self.capacity
        for k, val in cols.items():
            dt, sh = FIELDS[k]
            t = torch.as_tensor(val).detach().to("cpu")
            t = t.expand((B,) + sh) if t.dim() == 0 else t
            self.data[k][idx] = t.to(dt).reshape((B,) + sh)
        self.head = int((self.head + B) % self.capacity)
        self.size = min(self.capacity, self.size + B)
        self.total_added += B

    def indices(self) -> torch.Tensor:
        """Valid storage indices, oldest first."""
        if self.size < self.capacity:
            return torch.arange(self.size)
        return (self.head + torch.arange(self.capacity)) % self.capacity

    def obs(self, idx: torch.Tensor) -> torch.Tensor:
        """Exact packed actor observation [B, FLAT_N] (float32) of storage indices idx."""
        d = self.data
        return torch.cat([unpack_map(d["obs_map_bits"][idx]), d["obs_belief"][idx].float(), d["obs_vec"][idx]], -1)

    def get(self, idx: torch.Tensor) -> dict:
        out = {k: v[idx] for k, v in self.data.items() if not k.startswith("obs_")}
        out["obs"] = self.obs(idx)
        return out

    def split_by_episode(self, val_frac: float = 0.2, salt: str = "val"):
        """(train_idx, val_idx): whole episodes go to one side (hash of the episode id), so held-out states are from
        episodes the trainer never saw."""
        idx = self.indices()
        ep = self.data["episode"][idx].tolist()
        thr = int(round(val_frac * 1000))
        is_val = torch.tensor([int(hashlib.sha256(("%s:%d" % (salt, e)).encode()).hexdigest()[:8], 16) % 1000 < thr
                               for e in ep], dtype=torch.bool)
        return idx[~is_val], idx[is_val]

    # ---- shards ----------------------------------------------------------------------------------------------------
    def header(self, belief_dtype: str, extra: dict | None = None) -> dict:
        return {"format": FORMAT, "obs_schema": OB.SCHEMA_VERSION, "actor_flat_dim": FLAT_N, "actor_vec_dim": VEC_N,
                "map_bits": MAP_N, "belief_n": BEL_N, "belief_dtype": belief_dtype,
                "obs_exact": belief_dtype == "float32", "fields": sorted(FIELDS), "extra": extra or {}}

    def save_shard(self, path: str, *, max_bytes: int = 200 * 2 ** 20, min_free_bytes: int = 512 * 2 ** 20,
                   belief_dtype: str = "float32", extra: dict | None = None) -> dict:
        if belief_dtype not in ("float32", "float16"):
            raise ValueError("belief_dtype must be float32 or float16")
        idx = self.indices()
        arrs = {}
        for k in FIELDS:
            t = self.data[k][idx]
            if k == "obs_belief" and belief_dtype == "float16":
                t = t.to(torch.float16)
            arrs[k] = t.numpy()
        raw = sum(a.nbytes for a in arrs.values())
        if raw > max_bytes:            # the compressed size is smaller; the raw size is a safe upper bound
            raise RuntimeError("shard would hold %d raw bytes > max_bytes %d; lower the sample count" % (raw, max_bytes))
        d = os.path.dirname(os.path.abspath(path)) or "."
        free = shutil.disk_usage(d).free
        if free - raw < min_free_bytes:
            raise RuntimeError("disk budget: %d bytes free, shard up to %d, reserve %d" % (free, raw, min_free_bytes))
        hdr = self.header(belief_dtype, extra)
        real = path if path.endswith(".npz") else path + ".npz"
        # A repeated collection must never rewrite a recorded shard.
        with open(real, "xb") as stream:
            np.savez_compressed(stream, __header__=np.frombuffer(json.dumps(hdr).encode(), dtype=np.uint8), **arrs)
        hdr["bytes_on_disk"] = os.path.getsize(real)
        hdr["samples"] = int(idx.numel())
        return hdr


def load_shard(path: str, buf: RingBuffer | None = None) -> RingBuffer:
    z = np.load(path, allow_pickle=False)
    hdr = json.loads(bytes(z["__header__"]).decode())
    if hdr.get("format") != FORMAT or hdr.get("obs_schema") != OB.SCHEMA_VERSION or hdr.get("actor_flat_dim") != FLAT_N:
        raise ValueError("shard %s has format %r schema %r dim %r; this code expects %s / %s / %d"
                         % (path, hdr.get("format"), hdr.get("obs_schema"), hdr.get("actor_flat_dim"), FORMAT,
                            OB.SCHEMA_VERSION, FLAT_N))
    n = int(z["action"].shape[0])
    buf = RingBuffer(max(n, 1)) if buf is None else buf
    cols = {k: torch.from_numpy(np.ascontiguousarray(z[k])) for k in FIELDS}
    obs = torch.cat([unpack_map(cols["obs_map_bits"]), cols["obs_belief"].float(), cols["obs_vec"]], -1)
    buf.add(obs, cols["action"], mode=cols["mode"], episode=cols["episode"], step=cols["step"], env=cols["env"],
            iteration=cols["iteration"], priv=cols["priv"], override=cols["override"],
            executed_teacher=cols["executed_teacher"], weight=cols["weight"], student_action=cols["student_action"])
    return buf
