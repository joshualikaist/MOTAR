#!/usr/bin/env python3
"""Check (and optionally convert) a C1' imitation checkpoint for the PPO warm start (patch 0002 calls this).

  python /path/to/repo/tools/vnext_bc_check_ckpt.py CKPT [--print-model-sha] [--to-full OUT]

Launch admission requires kind='full', initialization epoch/frame zero, the exact C1 action contract and fresh
finite optimizer state with the current YAML parameters. Weights-only admission is available only for --to-full.
Checks, all CPU (no Isaac Gym): 'vnext_imitation' meta present; its obs_schema / actor dims equal the current
obs_builder; 'model' strict-loads (keys and shapes) into the rl_games actor built from ppo_vnext_c.yaml; the stored
model SHA-256 matches the weights; env_state names the squashed Gaussian; for kind 'full' the asymmetric critic and
both optimizer states load strictly (rl_games set_full_state_weights reads them). Exit 0 and, with --print-model-sha,
print only the model SHA-256 on success; exit 2 with the reasons otherwise. --to-full writes a kind 'full' copy of a
kind 'weights' checkpoint (fresh critic / optimizers).
"""
import argparse
import contextlib
import hashlib
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import torch

from motar_vnext import obs_builder as OB
from motar_vnext.imitation import student as ST


def _finite(x):
    if isinstance(x, torch.Tensor):
        return bool(torch.isfinite(x).all())
    if isinstance(x, dict):
        return all(_finite(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return all(_finite(v) for v in x)
    return not isinstance(x, float) or math.isfinite(x)


def _action_values(raw):
    try:
        return tuple(float(v) for v in str(raw).split(","))
    except ValueError:
        return ()


def problems(ck, *, require_full=True) -> list:
    out = []
    if not isinstance(ck, dict):
        return ["checkpoint must be a dictionary"]
    meta = ck.get("vnext_imitation")
    if not isinstance(meta, dict):
        return ["no vnext_imitation meta (not an imitation checkpoint)"]
    for k, want in (("obs_schema", OB.SCHEMA_VERSION), ("actor_flat_dim", OB.ACTOR_FLAT_DIM),
                    ("actor_vec_dim", OB.ACTOR_VEC_DIM)):
        if meta.get(k) != want:
            out.append("%s %r != current %r" % (k, meta.get(k), want))
    kind = meta.get("kind")
    if kind not in ("weights", "full") or (require_full and kind != "full"):
        out.append("launch requires kind full" if require_full else "unknown checkpoint kind")
    for k in ("epoch", "frame"):
        if type(ck.get(k)) is not int or ck[k] != 0:
            out.append("imitation initialization requires %s=0" % k)
    if not _finite(ck):
        out.append("checkpoint contains non-finite state")
    sd = ck.get("model", {})
    try:
        compat = ST.check_state_dict_compat(sd)
    except (TypeError, AttributeError, RuntimeError) as exc:
        compat = {"ok": False, "missing": [str(exc)], "unexpected": [], "shape_mismatch": []}
    if not compat["ok"]:
        out.append("actor state_dict mismatch: missing %s unexpected %s shape %s"
                   % (compat["missing"][:5], compat["unexpected"][:5], compat["shape_mismatch"][:5]))
    elif ST.state_dict_sha256(sd) != meta.get("model_sha256"):
        out.append("model SHA-256 differs from the recorded one")
    for key, value in sd.items():
        if isinstance(value, torch.Tensor) and (key.endswith("running_var") or key.endswith(".count")):
            if not bool((value > 0).all()):
                out.append("normalization variance/count must be positive: %s" % key)
    if (ck.get("env_state") or {}).get("cfg_action_policy") != ST.ACTION_POLICY:
        out.append("env_state.cfg_action_policy is not %s" % ST.ACTION_POLICY)
    env = ck.get("env_state") or {}
    for key, expected in (("cfg_action_std", ST.ACTION_STD_C1P), ("cfg_action_mu_scale", ST.MU_SCALE)):
        if _action_values(env.get(key)) != _action_values(expected):
            out.append("env_state.%s differs from the C1 imitation action contract" % key)
    if kind == "full":
        try:
            cv = ST.build_central_value()
            cv.load_state_dict(ck["assymetric_vf_nets"], strict=True)
            expected_critic_groups = cv.optimizer.state_dict()["param_groups"]
            cv.optimizer.load_state_dict(ck["assymetric_vf_optimizer"])
            m = ST.build_actor_model()
            opt = torch.optim.Adam(m.parameters(), 3e-5, eps=1e-8)
            expected_actor_groups = opt.state_dict()["param_groups"]
            opt.load_state_dict(ck["optimizer"])
            for key, groups in (("optimizer", expected_actor_groups),
                                ("assymetric_vf_optimizer", expected_critic_groups)):
                if ck[key]["state"]:
                    out.append("imitation initialization requires fresh optimizer state: %s" % key)
                if ck[key]["param_groups"] != groups:
                    out.append("initial optimizer parameters differ from the current YAML: %s" % key)
            for key, value in ck["assymetric_vf_nets"].items():
                if key.endswith("running_var") or key.endswith(".count"):
                    if not bool((value > 0).all()):
                        out.append("critic normalization variance/count must be positive: %s" % key)
        except Exception as e:     # noqa: BLE001
            out.append("full-checkpoint parts do not load: %r" % (e,))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("ckpt")
    ap.add_argument("--print-model-sha", action="store_true")
    ap.add_argument("--to-full")
    ap.add_argument("--json", action="store_true", help="validated launch provenance only")
    a = ap.parse_args(argv)
    try:
        ck = torch.load(a.ckpt, map_location="cpu", weights_only=False)
        with contextlib.redirect_stdout(sys.stderr):
            pr = problems(ck, require_full=not bool(a.to_full))
    except Exception as exc:
        print("[bc-ckpt] unreadable or malformed checkpoint: %s" % exc, file=sys.stderr)
        return 2
    if pr:
        for p in pr:
            print("[bc-ckpt] %s" % p, file=sys.stderr)
        return 2
    if a.to_full:
        with contextlib.redirect_stdout(sys.stderr):
            m = ST.build_actor_model(std=ck["env_state"].get("cfg_action_std", ST.ACTION_STD_C1P))
            m.load_state_dict(ck["model"], strict=True)
            ST.save_checkpoint(m, a.to_full, ck["vnext_imitation"], kind="full")
    if a.json:
        print(json.dumps({"path": str(pathlib.Path(a.ckpt).resolve()),
                          "file_sha256": hashlib.sha256(pathlib.Path(a.ckpt).read_bytes()).hexdigest(),
                          "model_sha256": ck["vnext_imitation"]["model_sha256"],
                          "kind": ck["vnext_imitation"]["kind"], "action_contract": ck["env_state"],
                          "lineage": ck["vnext_imitation"]}, sort_keys=True))
    else:
        print(ck["vnext_imitation"]["model_sha256"] if a.print_model_sha else "[bc-ckpt] OK %s" % a.ckpt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
