#!/usr/bin/env python3
"""CPU pipeline validation of C1' imitation on the vNext bench (DEV; validates the PIPELINE, not policy quality).

  CUDA_VISIBLE_DEVICES= PYTHONNOUSERSITE=1 PYTHONPATH=<repo> taskset -c 6,7,12,13 nice -n 10 \
      python tools/vnext_bc_bench_validate.py --out <dir outside the repo> [--num-envs 8 --steps 150 ...]

Phases: (1) teacher demonstrations (beta = 1) on the moving target, (2) BC on episode-split data with held-out MSE vs
the constant-label and untrained-network baselines, (3) DAgger iterations with beta mixing, aggregation and the stopping
rule, (4) held-out evaluation on unseen seeds: teacher-visited states (beta = 1) and the student's own rollout (beta = 0),
both labelled by the teacher, (5) GT-isolation checks (observation width/schema, sample fields, twin digests with a
shifted teacher view), (6) rl_games checkpoint (kind 'full') written and strict-loaded into a fresh actor and critic.
Writes report.json (and the checkpoint unless --no-ckpt) into --out. Nothing is written to the repository.
"""
import argparse
import json
import os
import pathlib
import sys
import time
from dataclasses import replace

import torch

from motar_vnext import bench as BB
from motar_vnext import obs_builder as OB
from motar_vnext.imitation import bc as BC
from motar_vnext.imitation import dagger as DG
from motar_vnext.imitation import dataset as DS
from motar_vnext.imitation import student as ST


def ints(s):
    return [int(x) for x in s.split(",") if x]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--num-envs", type=int, default=8)
    ap.add_argument("--num-bars", type=int, default=20, help="DEV fixture; dense-route qualification is separate")
    ap.add_argument("--steps", type=int, default=150)
    ap.add_argument("--demo-seeds", default="101,102,103")
    ap.add_argument("--dagger-seeds", default="301,302,303")
    ap.add_argument("--eval-seeds", default="901")
    ap.add_argument("--bc-steps", type=int, default=600)
    ap.add_argument("--dagger-bc-steps", type=int, default=300)
    ap.add_argument("--capacity", type=int, default=20000)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--no-ckpt", action="store_true")
    ap.add_argument("--shard", action="store_true", help="also write a tiny float16-belief shard (disk budgeted)")
    a = ap.parse_args(argv)
    torch.set_num_threads(a.threads)
    out = pathlib.Path(a.out).resolve()
    root = ST.repo_root()
    if out == root or root in out.parents:
        raise SystemExit("--out must be outside the repository")
    if out.exists() and any(out.iterdir()):
        raise SystemExit("--out must be new or empty; existing evidence is immutable")
    out.mkdir(parents=True, exist_ok=True)
    rep = {"label": "DEV (pipeline validation; not evidence)", "obs_schema": OB.SCHEMA_VERSION, "args": vars(a),
           "bytes_per_sample": DS.bytes_per_sample()}
    t_all = time.time()
    cfg0 = BB.BenchConfig(num_envs=a.num_envs, num_bars=a.num_bars, episode_s=a.steps * 0.1)
    buf = DS.RingBuffer(a.capacity)

    # (1) demonstrations
    rep["demos"] = []
    for sd in ints(a.demo_seeds):
        s, _, _ = DG.collect(replace(cfg0, seed=sd), buf, max_steps=a.steps, iteration=0)
        rep["demos"].append(s)
        print("[demo] seed %d samples %d wall %.1fs outcomes %s" % (sd, s["samples"], s["wall_s"], s["outcomes"]), flush=True)
    rep["buffer_ram_mb"] = round(buf.ram_bytes() / 2 ** 20, 1)

    # (2) BC
    tr, va = buf.split_by_episode(0.2)
    model = ST.build_actor_model(seed=0)
    const = BC.label_mean(buf, tr)
    untrained = BC.evaluate(model, buf, va, const_action=const)
    trainer = BC.BCTrainer(model, buf, BC.BCConfig(steps=a.bc_steps, eval_every=100))
    rep["obs_norm"] = trainer.fit_norm(tr)
    t0 = time.time()
    hist = trainer.train(tr, va)
    rep["bc"] = {"train_samples": int(tr.numel()), "val_samples": int(va.numel()), "wall_s": round(time.time() - t0, 1),
                 "loss_first20": sum(h["loss"] for h in hist[:20]) / max(1,len(hist[:20])),
                 "loss_last20": sum(h["loss"] for h in hist[-20:]) / max(1,len(hist[-20:])),
                 "val_curve": [(h["step"], h["val_mse"]) for h in hist if "val_mse" in h],
                 "val_untrained": untrained, "val_after": BC.evaluate(model, buf, va, const_action=const)}
    print("[bc] loss %.4f -> %.4f; val mse %.4f (const %.4f, untrained %.4f)" % (
        rep["bc"]["loss_first20"], rep["bc"]["loss_last20"], rep["bc"]["val_after"]["mse"],
        rep["bc"]["val_after"]["mse_const_baseline"], untrained["mse"]), flush=True)

    # (3) DAgger
    sched = DG.BetaSchedule(1.0, 0.5, 0.2)
    stop = DG.StopRule(max_iters=1 + len(ints(a.dagger_seeds)), rel_tol=0.05, patience=1)
    stop.update(1.0, float("nan"))
    rep["dagger"] = []
    for i, sd in enumerate(ints(a.dagger_seeds), start=1):
        beta = sched(i)
        pol = ST.StudentPolicy(model)
        s, _, _ = DG.collect(replace(cfg0, seed=sd), buf, student=pol, beta=beta, iteration=i, max_steps=a.steps)
        tr, va = buf.split_by_episode(0.2)
        trainer.train(tr, va, steps=a.dagger_bc_steps)
        ev = BC.evaluate(model, buf, va, const_action=BC.label_mean(buf, tr))
        halt, why = stop.update(beta, s["onpolicy_mse"])
        rec = {"iteration": i, "beta": beta, "collect": s, "aggregate_size": len(buf), "val_after": ev["mse"],
               "val_const": ev["mse_const_baseline"], "stop": halt, "reason": why}
        rep["dagger"].append(rec)
        print("[dagger] it %d beta %.2f onpolicy mse %.4f outcomes %s; agg %d val %.4f stop=%s %s" % (
            i, beta, s["onpolicy_mse"], s["outcomes"], len(buf), ev["mse"], halt, why), flush=True)
        if halt:
            break

    # (4) held-out evaluation on unseen seeds
    rep["heldout"] = []
    pol = ST.StudentPolicy(model)
    for sd in ints(a.eval_seeds):
        hb = DS.RingBuffer(a.capacity)
        s_t, _, _ = DG.collect(replace(cfg0, seed=sd), hb, max_steps=a.steps, iteration=99)
        ev_t = BC.evaluate(model, hb, hb.indices(), const_action=BC.label_mean(buf, buf.indices()))
        s_s, _, _ = DG.collect(replace(cfg0, seed=sd), None, student=pol, beta=0.0, max_steps=a.steps, iteration=99)
        rep["heldout"].append({"seed": sd, "teacher_states": {"n": ev_t["n"], "mse": ev_t["mse"],
                                                              "mse_const": ev_t["mse_const_baseline"],
                                                              "per_mode": ev_t["per_mode"], "mse_axis": ev_t["mse_axis"]},
                               "teacher_outcomes": s_t["outcomes"],
                               "student_rollout": {"onpolicy_mse": s_s["onpolicy_mse"],
                                                   "onpolicy_mse_axis": s_s["onpolicy_mse_axis"],
                                                   "outcomes": s_s["outcomes"], "mode_counts": s_s["mode_counts"]}})
        print("[heldout] seed %d teacher-state mse %.4f (const %.4f); student rollout mse %.4f outcomes %s" % (
            sd, ev_t["mse"], ev_t["mse_const_baseline"], s_s["onpolicy_mse"], s_s["outcomes"]), flush=True)

    # (5) GT isolation
    shift = lambda sim: dict(sim, target_p=sim["target_p"] + torch.tensor([1.5, -1.0, 0.0]))   # noqa: E731
    digs, labels = [], []
    for hook in (None, shift):
        _, req, _ = DG.collect(replace(cfg0, seed=ints(a.eval_seeds)[0], num_envs=4), None, student=pol, beta=0.0,
                               max_steps=60, teacher_view_hook=hook, keep_trace=True)
        digs.append([DS.obs_digest(r["obs"]) for r in req.trace])
        labels.append(torch.stack([r["label"] for r in req.trace]))
    rep["gt_isolation"] = {
        "obs_dim": OB.ACTOR_FLAT_DIM, "sample_fields": sorted(DS.FIELDS),
        "fields_free_of_gt_and_density": not any(w in f for f in DS.FIELDS
                                                 for w in DS.FORBIDDEN_FIELD_WORDS + ("density", "uniform")),
        "twin_obs_identical": digs[0] == digs[1], "twin_steps": len(digs[0]),
        "twin_labels_differ (positive control)": not torch.equal(labels[0], labels[1])}
    print("[gt] %s" % rep["gt_isolation"], flush=True)

    # (6) checkpoint
    if not a.no_ckpt:
        p = out / "bc_dagger_full.pth"
        meta = ST.save_checkpoint(model, str(p), {"source": "vnext_bc_bench_validate", "label": "DEV",
                                                  "demo_seeds": a.demo_seeds, "dagger_seeds": a.dagger_seeds,
                                                  "bc": trainer.config(), "samples": len(buf)}, kind="full")
        ck = torch.load(p, map_location="cpu", weights_only=False)
        compat = ST.check_state_dict_compat(ck["model"])
        cv = ST.build_central_value()
        cv.load_state_dict(ck["assymetric_vf_nets"], strict=True)
        rep["checkpoint"] = {"path": str(p), "bytes": os.path.getsize(p), "compat": compat["ok"],
                             "model_sha256": meta["model_sha256"], "keys": sorted(ck)}
        print("[ckpt] %s %.1f MB strict-load %s" % (p, os.path.getsize(p) / 2 ** 20, compat["ok"]), flush=True)
    if a.shard:
        sh = buf.save_shard(str(out / "demo_shard.npz"), max_bytes=64 * 2 ** 20, min_free_bytes=1024 * 2 ** 20,
                            belief_dtype="float16")
        rep["shard"] = sh
    rep["wall_s"] = round(time.time() - t_all, 1)
    (out / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    print("[done] %.0fs -> %s" % (rep["wall_s"], out / "report.json"))


if __name__ == "__main__":
    sys.exit(main())
