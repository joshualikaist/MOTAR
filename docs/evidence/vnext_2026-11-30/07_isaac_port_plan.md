# 07 — Isaac Gym port plan for the vNext C plan (read-only planning review, 2026-11-30)

- **Author:** a read-only planning subagent (Claude Opus 5.5, "Plan" agent) of this session, at HEAD `42db8fb` with the
  working-tree edits of the same day. Condensed here by the main session; numbers marked INFERRED are the planner's
  arithmetic, not measurements.
- **Question:** the smallest correct port that trains the C plan (learned local motion E on the explicit map, belief
  crop, track, ego state and mode; D and F non-learned) in Isaac Gym with the §21.9 reward and §21.1 outcomes and an
  asymmetric critic.

## Answer
Keep `NavRLTask` byte-unchanged and add a runtime wrapper `aerial_gym/task/navrl_task/navrl_vnext.py`
(`install_task`, like `navrl_cams2.py` / `navrl_camsafe.py`): vision on, perception off, governor off, legacy static
target, fixed bar count, 600-step episodes, MAX_VELOCITY 1.5, YAW_RATE_MAX 1.0472. It replaces the observation, the
reward, the outcome judgement and the command path. Everything vNext computes lives in one pure-torch pipeline
(`motar_vnext/pipeline.py`) shared by the bench and Isaac. Two Warp kernels are needed (body-fixed depth render, map
integration), with the torch code as the reference.

## Reuse (file:line at 42db8fb)
SimBuilder, `navrl_bars_env`, bar pools and placement; Lee controller, altitude PI, yaw scaling (call the original
`transform_action_to_command`, `navrl_task.py:4953-5009`, with the filtered action); crash, height, out-of-bounds and
the swept contact test (`success_radius = 0.40` as in `navrl_cams2.py:71-83`); truncation and reset flow;
`navrl_cams2.delayed()` (`86-91`); Warp mesh ids (`navrl_detector.py:407`) and kernel pattern; the depth-noise formula
and the measured invalid-mask library; the critic `states` plumbing (`runner.py:77-90`, `148-170`); PPO safety switches;
the `tools/realveh_entry.py` entry pattern.
Not reused: the 898-D perception module and Transformer, LiDAR, riskcap and the blind cap, the cams2 capture rule, all
NavRL reward terms, the moving PhysX target and its routes, the capture-gated curricula, `train_navrl_v2_search.sh`.
Current camera depth is a Warp ray cast at 40x24, upsampled, **yaw-only** (`navrl_detector.py:820-831`); vNext needs a
body-fixed render.

## Per-step order in the wrapped task
1. Wrapped `transform_action_to_command`: delay history -> heading-frame velocity (norm cap 1.5) -> F (R4 + R5) with the
   estimated state -> record intervention, reason, feasible share -> original controller.
2. Wrapped `compute_state_reward_and_terminations`: original flags only, then `OutcomeTracker` and `RewardComputer`
   overwrite rewards and terminations; TIMEOUT stays a truncation.
3. `add_static_safety_reward` -> no-op.
4. Wrapped `reset_idx`: map (epoch + 1), belief, track, D, outcome and reward state, delay buffer, drift; hidden placement
   inside a wrapped `_sample_general_target` (exact slab test against active bar AABBs).
5. Replaced `process_obs_for_task`: Warp render (body-fixed, mount 0.075/0/0.025 m, pitch **-1.7 deg +-1.5** in the
   `geometry.py` convention where positive pitch is nose-down) -> depth model -> **detector emulator**
   (`motar_vnext/detector_emulator.py`, the only place GT target data enters; output `detected, u, v, w, h, conf,
   clipped`) -> pipeline (recentre, integrate, self-free, belief, track, D, sub-goal, actor obs, critic features).

## Must be rewritten for 128 envs (INFERRED sizes)
| Code | Problem | Fix |
|---|---|---|
| `LocalMap.integrate` | ~60.8 M samples/step, ~31 chunks with host syncs, 0.3-0.4 GB transient | Warp kernel + equivalence test |
| `OccluderMap2D.los_blocked` | ~1.1 GB transient per call at 0.25 m cells | drop invalid-LOS fallback in v1, or 2-D DDA kernel; 1 m grid for the sub-goal |
| `PlannerA._search` | [N, 13, 12, Cn] ~1.4 GB per float tensor | 1 m pooled belief, every 5 steps |
| `PresenceBelief.seen_cells` | dense arena, 250-350 MB | detection-range window |
| `classes`, `_sphere_window`, `rollout_points`, `CVTrack.correct`, `recentre` | recomputation, Python loops, host syncs | cache per step, closed forms, masked `torch.where` |
| einsum / `affine_grid` under rl_games TF32 | GPU/CPU mismatch | element-wise maths or TF32 off around the env step |

## VRAM, throughput, disk (INFERRED unless marked)
- Spec-literal inputs (actor 3x32x32x8, critic = actor + GT) need ~1.95 GB of rollout buffers: does not fit 8 GB.
  Compact inputs (2-channel map crop + belief + vectors; critic ~4 k dims) ~0.7 GB; whole GPU ~7.1-7.6 GB of 8,192 MiB:
  fits only with the display minimised; to be measured in a B0 smoke run.
- Ported step ~98-113 ms -> 3.5-4.6 s/epoch -> 3,000 epochs ~2.9-3.8 h, 12,000 ~11.7-15.3 h. Unported 16-24 h per
  12,000. Anchors (MEASURED): CAM-S2a 3.520 s/epoch env-only (13.1 h wall for 12,000), S3-W 3.845 s/epoch.
- Disk: compact checkpoints ~10-20 MB, 3,000-epoch run ~0.15-0.3 GB; a default MLP critic on duplicated 33.8 k-dim
  states ~104 MB per checkpoint (~1.4 GB per pilot). Free disk 1.5 GB (MEASURED): preflight must refuse a launch below
  projected size + 1 GB.

## Staged order and tests
0. Records: crop resolution and channels, tau_trust, FINAL entry, belief cell size, keep-out, reward fixes.
1. CPU: emulator, `ModeMachine` (D) split from `LocalMotionA` (E_A), `obs_builder`, `pipeline.step`, scaling rewrites;
   tests: **T-GT1** byte-identical actor observations when only the hidden target or out-of-range bars move (positive
   control: a visible change must alter them); an emulator boundary test (GT attributes raise on access); D transition
   rows with positive and negative cases; emulator statistics; equivalence with the reference; bench reward ordering
   incl. FINAL cycling.
2. GPU unit tests (seconds): Warp render vs analytic AABB ray cast; Warp integration vs torch reference.
3. CPU: wrapper, `tools/vnext_entry.py` (settings validation, receipt), compact actor CNN (~0.4 M params), fixed-LR yaml,
   tests incl. F-OFF pass-through and **T-GT2** (mutating GT after the emulator leaves the actor bytes unchanged).
4. GPU (approval + preregistration): B0 smoke (VRAM, step-time breakdown, T-GT3 twin processes), Isaac scripted reward
   ordering (also the A baseline for X3).
5. C1 pilot: preregistration, Opus review, approval. 6. X3: A vs C, filter ON/OFF arms, 3 seeds for direction, 5 for
   adoption.

## Pilot preregistration items
Commit SHA, PYTHONPATH guard, receipt; environment contract (arena 40x40x3, fixed bar count, hidden placement, target
5-15 m static, 600 steps, delay U{1,2}, intrinsics and mount distribution, depth model and mask-library SHA, FAR 5 m,
drift on/jumps off); exact actor/critic schemas; reward coefficients; PPO (LR 3e-5 fixed, critic LR <= actor, horizon 32,
minibatch 2,048 or 1,024, 4 mini-epochs, gamma 0.99, tau 0.95, squashed Gaussian with xy std < 0.35, KL stop 0.04 with
rollback); separate generators per noise source; disjoint layout seed ranges for dev / validation / sealed test (not
4501-4503); 3,000 epochs with a check at 1,000 (NO-GO if SUCCESS + SAFE_MISS = 0 and first detection is no better than
hover); NaN fail-fast; host crash count; gate order CPU suite -> T-GT1/2/3 -> bench ordering -> B0 -> Isaac ordering ->
review.

## Risks raised (and what the main session did)
1. FINAL re-entry could farm the approach reward -> **fixed**: the approach term pays only new closest distances
   (`outcome_reward.py`, test `test_final_cycling_cannot_farm_approach`).
2. First-detect gate of 0.5 m never pays beyond ~3 m because of the 16 % range bias -> **fixed**: gate
   max(0.5 m, 0.25 x range).
3. Filter penalty after the 10-20x cut is weak; the policy may lean on F -> open; the F-OFF arm will show it.
4. Holding still (<= 0.15 m/s for 2 s) under training noise may be near impossible -> **user decision**: lower xy std, or a
   non-learned STOP-HOLD latch in D/F once r_hat <= d*.
5. Sparse success chain -> curriculum decision (e.g. some episodes start in the OBSERVE band).
6. Bench (cylinders, first-order dynamics) vs Isaac (boxes, PhysX, Lee) -> Isaac scripted ordering check.
7. Integer-step delay vs measured 154/185 ms + PX4 0-50 ms; where F acts (after the delay or at decision time).
8. Target model (box width 0.191 vs 0.28 vs 0.30 m; target-pixel depth bias).
9. Vision-without-perception code path untested recently -> smoke.
10. VRAM margin 0.5-1 GB at best. 11. TF32. 12. Map crop resolution. 13. Unimplemented spec parts (F arcs, R4
    invalid-as-obstacle) to be stated in the preregistration.
14. GT leak in the bench (`dyn` from the renderer's target label, occluder exclusion by `HIT_TARGET`) -> **fixed**: the
    dynamic mask and occluder exclusion come from the track estimate; the S0 corridor and floor tests no longer read GT
    labels.
