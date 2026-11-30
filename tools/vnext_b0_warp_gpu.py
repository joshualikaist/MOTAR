"""B0-E: the stage-2 Warp kernels on a CUDA device against their CPU references (B0 preregistration
docs/plans/prereg_vnext_b0_v1_2026-12-01.md, section 4.2). Run only inside B0 (tools/vnext_b0_run.py).

usage:
  python -B tools/vnext_b0_warp_gpu.py --device cuda:0 --out DIR/b0e_equiv.json        (inside B0; refuses unless the B0
                                                                                        preregistration is committed and
                                                                                        unmodified and the tree is clean)
  CUDA_VISIBLE_DEVICES="" python -B tools/vnext_b0_warp_gpu.py --device cpu --dry-run --out X.json   (code-path smoke)

E1 render (gating = the analytic-box path, which the Isaac wrapper uses with VNEXT_WARP=1; the mesh path is reported):
the stage-2 scenes (tests/test_vnext_warp_cpu.py build_case, 16 envs x 48 boxes, roll / pitch to +-35 deg, any yaw,
randomised and nominal mount pitch, an oriented target box, the floor, a ceiling case), Warp render on --device vs
render_reference in float64 on the CPU from the same camera poses. Per case: ambiguous pixels <= 0.5 %; kind
mismatches outside ambiguous pixels = 0; range |dr| <= 1e-4 m + 1e-5 r on every non-ambiguous hit; unit directions within
1e-6; >= 20 pixels of NONE, SCENE, FLOOR, TARGET (and CEILING when on). Positive control: the mount pitch off by 1 deg
gives >= 100 kind mismatches.

E2 map integration (gating = M-c with div_mode 'recip', the mode WarpLocalMap's 'auto' selects on CUDA and therefore the
one the wrapper runs; 'true' and M-a / M-b are reported): WarpLocalMap on --device vs LocalMap.integrate on the CPU,
over the stage-2 sequence (6 envs x 8 rendered frames with stereo noise, invalid masks, dynamic mask, FAR returns,
recentring) and the boundary-stress frame, max range 5 m. A class mismatch at a voxel is BOUNDARY if one of eight
perturbed CPU references (ray origins shifted by +-1e-5 m along x, y, z; ranges shifted by +-1e-5 m), run over the same
sequence, gives that voxel the device's class; otherwise INTERIOR. Per frame: INTERIOR = 0 and BOUNDARY <=
ceil(1e-4 x voxels observed in that frame) and <= 10 per env. Positive control: origins shifted by half a voxel on the
device give > 100 INTERIOR mismatches (the boundary rule cannot absorb a real error).

The CPU dry run executes the same code on Warp's CPU device; its numbers are not B0 evidence.
"""
import argparse
import importlib.util
import json
import math
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
PREREG = "docs/plans/prereg_vnext_b0_v1_2026-12-01.md"
PERTURB_M = 1.0e-5
BOUNDARY_FRAC = 1.0e-4
BOUNDARY_PER_ENV = 10
GATING_PRESET, GATING_DIV = "M-c", "recip"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def prereg_and_tree_problems(prereg=PREREG):
    entry = _load("vnext_b0_entry_check", ROOT / "tools" / "vnext_entry.py")
    return entry.prereg_problems(str(ROOT / prereg)) + entry.worktree_problems()


# ---- E1 -----------------------------------------------------------------------------------------------------------------
def render_case(T, R, torch, dev, cfg, seed, use_mesh, pitch_offset=0.0, N=16, K=48):
    case = T.build_case(N, K, seed, cfg)
    meshes = None
    if use_mesh:
        meshes, ids = R.boxes_to_warp_meshes(case["lo"], case["hi"], device=str(dev))
        rnd = R.WarpDepthRenderer(N, cfg, device=dev, mesh_ids=ids)
    else:
        rnd = R.WarpDepthRenderer(N, cfg, device=dev, boxes_lo=case["lo"], boxes_hi=case["hi"])
    rnd.mount_pitch = (case["pitch"] + pitch_offset).to(dev).clone()
    out = rnd.render(case["p"].to(dev), case["q"].to(dev), target_p=case["tp"].to(dev), target_q=case["tq"].to(dev),
                     target_half=case["th"].to(dev), target_active=case["ta"].to(dev))
    if dev.type == "cuda":
        torch.cuda.synchronize(dev)
    o = {k: getattr(out, k).detach().cpu() for k in ("origin", "R_O_C", "dirs_O", "range_m", "kind")}
    rays = rnd.rays_C.detach().cpu()
    del meshes
    return case, o, rays


def e1_compare(T, R, torch, dev, cfg, seed, use_mesh):
    case, o, rays = render_case(T, R, torch, dev, cfg, seed, use_mesh)
    rng_ref, kind_ref, dirs_ref, amb = R.render_reference(
        o["origin"], o["R_O_C"], rays, boxes_lo=case["lo"], boxes_hi=case["hi"], far_plane_m=cfg.far_plane_m,
        floor_z_m=cfg.floor_z_m, ceiling_z_m=cfg.ceiling_z_m, target_p=case["tp"], target_q=case["tq"],
        target_half=case["th"], target_active=case["ta"], eps=cfg.hit_eps_m, amb_eps_m=T.TOL_ABS, amb_rel=T.TOL_REL)
    total = int(kind_ref.numel())
    kind_w = o["kind"].to(torch.int32)
    bad_kind = (kind_w != kind_ref) & ~amb
    hit = (kind_ref != R.KIND_NONE) & (kind_w == kind_ref) & ~amb
    dr = (o["range_m"].double() - rng_ref).abs()
    tol = T.TOL_ABS + T.TOL_REL * rng_ref.abs()
    bad_rng = hit & ~(dr <= tol)
    counts = {R.KIND_NAMES[k]: int((kind_ref == k).sum()) for k in range(5)}
    need = ("NONE", "SCENE", "FLOOR", "TARGET") + (("CEILING",) if cfg.ceiling_z_m is not None else ())
    dir_err = float((o["dirs_O"].double() - dirs_ref).abs().max())
    rec = {"seed": seed, "mesh": bool(use_mesh), "ceiling": cfg.ceiling_z_m, "pixels": total, "counts": counts,
           "ambiguous": int(amb.sum()), "kind_mismatch": int(bad_kind.sum()), "range_mismatch": int(bad_rng.sum()),
           "max_dr_m": float(dr[hit].max()) if bool(hit.any()) else 0.0, "max_dir_err": dir_err,
           "target_pixels": int((kind_w == R.KIND_TARGET).sum())}
    rec["pass"] = bool(rec["ambiguous"] <= 0.005 * total and rec["kind_mismatch"] == 0 and rec["range_mismatch"] == 0
                       and dir_err < 1e-6 and all(counts[n] >= 20 for n in need) and rec["target_pixels"] > 0)
    return rec


def e1_positive_control(T, R, torch, dev, seed=105):
    cfg = R.RenderConfig()
    case, o, rays = render_case(T, R, torch, dev, cfg, seed, False, pitch_offset=math.radians(1.0))
    o_true, R_true = R.camera_pose(case["p"], case["q"], cfg.mount_B, case["pitch"])
    _, kind_ref, _, _ = R.render_reference(o_true, R_true, rays, boxes_lo=case["lo"], boxes_hi=case["hi"],
                                           far_plane_m=cfg.far_plane_m, floor_z_m=cfg.floor_z_m, target_p=case["tp"],
                                           target_q=case["tq"], target_half=case["th"], target_active=case["ta"])
    n = int((o["kind"].to(torch.int32) != kind_ref).sum())
    return {"seed": seed, "kind_mismatch": n, "fires": n >= 100}


def run_e1(T, R, torch, dev):
    rand = R.RenderConfig(mount_pitch_rand_deg=1.5)
    ceil_ = R.RenderConfig(ceiling_z_m=3.5)
    gating = [e1_compare(T, R, torch, dev, rand, s, False) for s in (101, 102, 103)]
    gating.append(e1_compare(T, R, torch, dev, ceil_, 104, False))
    info = [e1_compare(T, R, torch, dev, rand, s, True) for s in (101, 102)]
    info.append(e1_compare(T, R, torch, dev, ceil_, 104, True))
    pc = e1_positive_control(T, R, torch, dev)
    return {"gating_boxes": gating, "informative_mesh": info, "positive_control": pc,
            "pass": bool(all(r["pass"] for r in gating) and pc["fires"])}


# ---- E2 -----------------------------------------------------------------------------------------------------------------
def _perturbations(torch):
    out = []
    for axis in range(3):
        for sign in (1.0, -1.0):
            d = torch.zeros(3)
            d[axis] = sign * PERTURB_M
            out.append(("origin", d))
    out.append(("range", PERTURB_M))
    out.append(("range", -PERTURB_M))
    return out


def e2_sequence(T, LM, WI, torch, dev, preset, frames, div_mode, perturb=True, origin_shift=0.0):
    """Run the CPU reference, the device Warp map and (optionally) the perturbed CPU references over `frames`; per-frame
    mismatch classification. Returns the per-frame records."""
    cfg = WI.map_config(preset)
    N = frames[0][0].shape[0]
    ids = torch.arange(N)
    ref = LM.LocalMap(N, cfg)
    war = WI.WarpLocalMap(N, cfg, device=dev, div_mode=div_mode)
    perts = [(kind, d, LM.LocalMap(N, cfg)) for kind, d in (_perturbations(torch) if perturb else [])]
    p0 = frames[0][0]
    ref.reset(ids, p0)
    war.reset(ids.to(dev), p0.to(dev))
    for _, _, m in perts:
        m.reset(ids, p0)
    shift = torch.tensor([origin_shift * cfg.voxel_m, 0.0, 0.0])
    recs = []
    for k, (p, origin, dirs, rng, valid, dyn) in enumerate(frames):
        t = k * 0.1
        seen_before = ref.last_obs_t.clone()
        ref.recentre(p)
        ref.integrate(t, origin, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
        war.recentre(p.to(dev))
        war.integrate(t, (origin + shift).to(dev), dirs.to(dev), rng.to(dev), valid.to(dev), dynamic=dyn.to(dev),
                      max_range_m=5.0)
        for kind, d, m in perts:
            m.recentre(p)
            if kind == "origin":
                m.integrate(t, origin + d, dirs, rng, valid, dynamic=dyn, max_range_m=5.0)
            else:
                m.integrate(t, origin, dirs, rng + d, valid, dynamic=dyn, max_range_m=5.0)
        if dev.type == "cuda":
            torch.cuda.synchronize(dev)
        c_ref = ref.classes(t)
        c_dev = war.classes(t).cpu()
        mism = c_dev != c_ref
        bnd = torch.zeros_like(mism)
        for _, _, m in perts:
            bnd |= mism & (m.classes(t) == c_dev)
        inter = mism & ~bnd
        observed = int((ref.last_obs_t == t).sum())
        per_env_b = bnd.flatten(1).sum(1)
        state = {name: int((getattr(ref, name) != getattr(war, name).cpu()).sum())
                 for name in ("log_odds", "last_obs_t", "n_obs", "evidence", "origin")}
        del seen_before
        recs.append({"frame": k, "observed_voxels": observed, "class_mismatch": int(mism.sum()),
                     "boundary": int(bnd.sum()), "interior": int(inter.sum()),
                     "boundary_max_per_env": int(per_env_b.max()) if per_env_b.numel() else 0,
                     "boundary_limit": int(math.ceil(BOUNDARY_FRAC * observed)), "state_mismatch": state})
    return recs


def _frames_ok(recs):
    return all(r["interior"] == 0 and r["boundary"] <= r["boundary_limit"] and r["boundary_max_per_env"] <= BOUNDARY_PER_ENV
               for r in recs)


def run_e2(T, LM, WI, torch, dev):
    seq = T.rendered_frames(6, 8, 201)                       # generated on the CPU (stage-2 frames, identical bytes)
    out = {"gating": {}, "informative": {}}
    for div in ("recip", "true"):
        for preset in ("M-c",):
            r1 = e2_sequence(T, LM, WI, torch, dev, preset, seq, div)
            r2 = e2_sequence(T, LM, WI, torch, dev, preset, [T.boundary_frame(WI.map_config(preset))], div)
            key = "%s/%s" % (preset, div)
            rec = {"sequence": r1, "boundary_frame": r2, "pass": bool(_frames_ok(r1) and _frames_ok(r2))}
            (out["gating"] if (preset, div) == (GATING_PRESET, GATING_DIV) else out["informative"])[key] = rec
    for preset in ("M-a", "M-b"):
        r1 = e2_sequence(T, LM, WI, torch, dev, preset, seq, GATING_DIV, perturb=False)
        out["informative"]["%s/%s" % (preset, GATING_DIV)] = {
            "class_mismatch_total": sum(r["class_mismatch"] for r in r1)}
    pc = e2_sequence(T, LM, WI, torch, dev, GATING_PRESET, seq[:1], GATING_DIV, origin_shift=0.5)
    out["positive_control"] = {"interior": pc[0]["interior"], "fires": pc[0]["interior"] > 100}
    # boundary-classifier control: a 2e-6 m origin shift (below the 1e-5 m perturbation) on the boundary-stress frame
    # (origins on voxel corners) must produce class mismatches that are all classified BOUNDARY (informative if none)
    bc = e2_sequence(T, LM, WI, torch, dev, GATING_PRESET, [T.boundary_frame(WI.map_config(GATING_PRESET))], GATING_DIV,
                     origin_shift=2.0e-6 / WI.map_config(GATING_PRESET).voxel_m)
    out["boundary_classifier_control"] = {"class_mismatch": bc[0]["class_mismatch"], "boundary": bc[0]["boundary"],
                                          "interior": bc[0]["interior"], "ok": bc[0]["interior"] == 0,
                                          "informative_only_if_no_mismatch": bc[0]["class_mismatch"] == 0}
    out["pass"] = bool(out["gating"]["%s/%s" % (GATING_PRESET, GATING_DIV)]["pass"] and out["positive_control"]["fires"]
                       and out["boundary_classifier_control"]["ok"])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--device", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prereg", default=PREREG)
    ap.add_argument("--dry-run", action="store_true", help="CPU code-path smoke (not B0 evidence)")
    a = ap.parse_args(argv)
    is_cuda = a.device.startswith("cuda")
    if is_cuda == a.dry_run:
        raise SystemExit("vnext_b0_warp_gpu: use --device cuda:N inside B0, or --device cpu --dry-run for the smoke")
    if is_cuda:
        problems = prereg_and_tree_problems(a.prereg)
        if problems:
            raise SystemExit("vnext_b0_warp_gpu: refused:\n  - " + "\n  - ".join(problems))
    out = pathlib.Path(a.out).expanduser()
    if out.exists():
        raise SystemExit("vnext_b0_warp_gpu: %s exists; refusing to overwrite" % out)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import torch
    dev = torch.device(a.device)
    if is_cuda:
        if not torch.cuda.is_available():
            raise SystemExit("vnext_b0_warp_gpu: CUDA not available")
        torch.backends.cuda.matmul.allow_tf32 = True          # as rl_games sets it in every training process
        torch.backends.cudnn.allow_tf32 = True
    T = _load("vnext_b0_warp_cases", ROOT / "tests" / "test_vnext_warp_cpu.py")   # stage-2 scene helpers (DEV stays cpu)
    R = T.R
    from motar_vnext import local_map as LM
    from motar_vnext import warp_integrate as WI
    t0 = time.perf_counter()
    res = {"tool": "vnext_b0_warp_gpu", "device": str(dev), "dry_run": bool(a.dry_run),
           "cuda_device": torch.cuda.get_device_name(dev) if is_cuda else None, "torch": torch.__version__,
           "tf32": bool(torch.backends.cuda.matmul.allow_tf32), "perturb_m": PERTURB_M,
           "boundary_frac": BOUNDARY_FRAC, "boundary_per_env": BOUNDARY_PER_ENV,
           "gating": {"e1": "analytic boxes", "e2": "%s %s" % (GATING_PRESET, GATING_DIV)}}
    res["e1"] = run_e1(T, R, torch, dev)
    res["e2"] = run_e2(T, LM, WI, torch, dev)
    res["pass"] = bool(res["e1"]["pass"] and res["e2"]["pass"])
    res["verdict"] = "E_PASS" if res["pass"] else "E_FAIL"
    res["seconds"] = round(time.perf_counter() - t0, 1)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x") as fh:
        json.dump(res, fh, indent=1)
        fh.write("\n")
    summary = {"verdict": res["verdict"], "e1": res["e1"]["pass"], "e1_pc": res["e1"]["positive_control"]["kind_mismatch"],
               "e2": res["e2"]["pass"], "e2_pc_interior": res["e2"]["positive_control"]["interior"],
               "seconds": res["seconds"], "device": str(dev)}
    print("[vnext-b0-e] " + json.dumps(summary), flush=True)
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
