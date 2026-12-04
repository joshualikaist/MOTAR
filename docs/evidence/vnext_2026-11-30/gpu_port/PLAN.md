# MOTAR vNext GPU port — plan (short form, 2026-12-04)

Scope: D-2026-12-04-6 (all training on the GPU; evaluation may stay on the CPU). User 2026-12-04 (via coordinator):
"지금 바로 gpu로 다 바꿔" — implement now, plan kept short. Implementation on local branch `vnext/gpu-port`
(worktree `~/motar_tmp/vnext_gpu_port_20261204/wt`, base `vnext/dev` 0460b542). No push.
Static scan: `static/scan_syncs.py` -> `static/scan_syncs.tsv` (910 rows; AST walk, no runs).

## 1. Inventory (static, base 0460b542)

Already batched over N (pure torch, tensor shapes [N, ...]): `bench.run_batch` loop body, `scene.raycast`,
`local_map.LocalMap` (dense [N,64,64,24] voxels), `belief.PresenceBelief` [N,1600], `CVTrack`, `OccluderMap2D`
[N,160x160], `planner_a.ModeMachine` / `LocalMotionA` (mode machine already masks; `_search` [N,13,12,1600]),
`safety_filter.apply`/R6 (89 candidates x 50 rollout points), `detector_emulator.emulate`, `outcome_reward`,
`obs_builder`, `imitation/teacher.py` (PrivilegedTeacher), `imitation/privilege.py`.
"Per-env Python decision logic" is NOT in D/E/F; it is in the simulation side and the data path:

| Where | What per step | Host syncs / per-env Python |
|---|---|---|
| `moving_target.GTRouteTarget._extend_routes` (moving_target.py:953) | lookahead check for every moving env | `mov.nonzero().tolist()` + per env `float(self.s[e])`, `float(self.cum[e,int(self.npts[e])-1])`, `float(self.speed[e])`, `len(self._legs[e])`, numpy leg lengths: ~5 scalar syncs per env per step (this is the bulk of the "43" at N=8). A* + goal draws (numpy, `self._rng` shared across envs) when a lookahead is short |
| `GTRouteTarget.step` (:1090) | carrot follower (batched) | `bad.nonzero().tolist()` (:1123) |
| `bench._place_target` -> `route_start_room_mask` (:1141) | reset only | N x 32 Python calls of `start_has_route_room` (numpy flood fill) |
| `local_map.LocalMap.recentre` (:93) | window shift | `bool(moved.any())`, `bool(stale.any())` x2 |
| `LocalMap.integrate` (:117) | ray march S=100 samples | chunk = 2e6/(N*S) rays -> P/chunk iterations, each `bool(m.any())` + boolean-mask gather (`env[m]` = nonzero); `bool(hm.any())` |
| `belief.OccluderMap2D.update` (:319) | hits -> 2-D map | boolean index `(...)[ok]` (nonzero) |
| `pipeline._command` (:474, :571, :575, :590) | D/F layer | `bool(latch_enabled.any())`, `bool(teacher_mask.all()/any())` (x3) |
| `bench.run_batch` (:759) | early exit | `bool(alive.any())` every step; trace `.cpu()` (tests only) |
| `scene.exact_surface_distance` (:196) | ORACLE levels only | `int(keep.sum(-1).max())` |
| `imitation/dagger.ImitationRequester.after_command` (:144-161) | sample recording | `bool(keep.any())`, `keep.nonzero()`, `int(keep.sum())` x2, `.tolist()` Python loop over every alive sample (priv counts), `.cpu()`; RingBuffer on CPU (`dataset.py:100`), `bool(isfinite.all())` x2 per add |
| `imitation/bc.BCTrainer.train` (:117) | per BC step | `float(loss)`, `float(margin)`; model built on CPU (`student.py:101`) |
| `imitation/nmf_belief.NMFSearchBelief.update` (:326) | opt-in teacher belief | CPU only (refuses CUDA, :103); per-env Python + numpy loop |

TF32 exposure on CUDA: `scene.raycast` einsum (bmm, :100), `geometry.camera_pose_O` matmuls (:132-133), `CVTrack`
(@, inv; inside `tf32_disabled`), `geometry.depth_to_points_O` einsum. Bench-side `true_camera`/`raycast` run outside
`tf32_disabled()`. cuDNN TF32 defaults ON in torch 2.4 (student CNN).

Reproducibility hazard found statically (to verify in step 0): `GTRouteTarget._rng` is ONE numpy generator shared by all
envs; `_extend_routes` draws in env order only for `active & alive` envs, so env e's later target route depends on N and
on the death times of envs < e (cross-env coupling; also across arms of a paired comparison). The batched path uses one
generator per env (keyed by seed and global env id).

## 2. Hypothesised cost centres (to confirm in step 0)
1. Target route bookkeeping (per-env scalar syncs every step; A* on extension) — grows linearly with N.
2. Raycast [N, 4524 rays, 96 bars] (+ detector LOS raycasts) — ~1.6 MB/env per temporary.
3. Map integrate (100 samples x 4524 rays, scatter) — Python chunk loop grows with N.
4. Teacher GT occupancy `gt_window_occupancy` ([N,64,64,24,24] bool per 24-bar chunk, 9 chunks) and the teacher's own
   `_search` (second LocalMotionA): `los_blocked` [N,13,1600,16].
5. R6 filter `slab_distance` (~14k points x 45 offsets per env).
Memory estimate per env (fp32): map state 1.4 MB, raycast temporaries ~16 MB/4096-ray chunk, R6 ~5 MB/chunk,
teacher occupancy chunk ~2.4 MB, search LOS ~13 MB -> ~25-40 MB/env transient at the default chunks: N=128 fits in 8 GB,
N=256 needs ray chunking by env budget; N=1024 needs smaller fixed chunks. To be measured.

## 3. Target architecture (implemented in `motar_vnext/gpu_port.py`, `motar_vnext/rng.py`, `motar_vnext/bench_batched.py`)
- All N envs in lock-step; existing modules reused where already batched; sync-free subclasses for LocalMap
  (dummy-slot scatter, no early returns), OccluderMap2D (index_put with dummy slot), pipeline command (mask arithmetic).
  CPU modules stay byte-unchanged (local_map.py is bound by the X1 preregistration).
- Rays: same analytic cylinder/box intersection, einsum replaced by element-wise products (TF32-free).
- Host syncs only every K steps (alive check, deferred error flags).
- RNG: `rng.CounterRNG` — 32-bit integer hash of (seed, stream, global env id, step, draw slot) in int64 torch ops,
  bit-identical on CPU and CUDA and independent of N; uniforms exact (24-bit); normals via Box–Muller (ulp-level device
  differences possible, recorded). Legacy mode (`rng="legacy"`) keeps the torch.Generator streams for byte-identity
  with `bench.run_batch` on the CPU.
- Target routes: per-env numpy generators; A* stays on the CPU (simulation-side scene generation), called only for envs
  whose lookahead is short (one sync per step for the batched precheck). OPEN DECISION for the user: GPU A* (large).

## 4. Equivalence check (adoption gate)
Level A (restructuring): batched path, legacy RNG, CPU == `bench.run_batch` byte-exact on all result fields.
Level B (device): batched path, counter RNG, CPU vs CUDA on identical scenes, TF32 off (asserted), exact norms.
  Per step: mode, F reason, chosen command (|dv| <= 1e-4 m/s), teacher label; first-divergence step per env.
  Per episode: outcome, t_end. Cohort: outcome rates.
  PASS: Level A byte-exact; Level B per-step decision agreement 100 % before the first numeric divergence and every
  divergence margin-explained (scalar within 1e-4 of a threshold / argmax gap), outcome agreement >= 95 % of episodes
  and every rate difference inside the Wilson 95 % interval of the CPU rate. LIMITED: rate agreement but unexplained
  per-step divergences. FAIL otherwise.
  Known-bad control: a deliberately perturbed port (R6 hard radius +0.05 m, `bad_control=True`) must FAIL;
  positive control: identical CPU vs CPU run must PASS with non-zero compared steps.

## 5. Training pipelines
- DAgger/BC: `collect(..., device)` through the batched bench; RingBuffer on the device; student and BC on CUDA;
  syncs only at logging. Episode id = seed * 100000 + env (lifts the N < 1000 limit).
- NMF arms: all six arms on the GPU lane (C and hyb_conv off their CPU lanes; B = accum episodes batched is the
  later speed-up). Runner copy under `~/motar_tmp/vnext_gpu_port_20261204/nmf_runner/`.
- PPO (Isaac Gym) is GPU already; CPU parts: rl_games host loop and logging only.

## 6. Milestones
M0 step-0 profiling (commands in `step0/`), M1 batched loop on CPU == reference (Level A), M2 CUDA smoke + profile,
M3 Level B equivalence + known-bad control, M4 DAgger/BC on CUDA, M5 NMF lanes, M6 Opus review, local commit.
Risks: behaviour drift (ulp/transcendental differences, grazing rays disc~0 as in C-Planner M2), TF32, memory,
route-A* CPU cost, cohort sharing of the single GPU. CPU path stays the reference for every evaluation.

## 7. Review and approval
Independent Opus review of the diff and equivalence evidence before any training uses the port; adoption only after
Level A and Level B PASS. Local branch only; push/merge reserved to the user.

## 4a. Level B criteria, fixed 2026-12-04 19:55 KST before any Level B data (supersedes the draft in section 4)
Run: `checks/level_b.py run` on CPU and on CUDA with the same config (counter RNG; R6; behaviour teacher and planner;
N = 64, 600 steps), then `checks/level_b.py compare`.
- B1 decision agreement: share of env-steps where both runs are alive and mode, F reason are equal and the executed
  command (vx, vy, yaw rate) differs by <= 1e-4 >= 0.98.
- B2 episode outcome agreement >= 0.90.
- B3 every outcome-class rate differs by no more than the Wilson 95 % half-width of the CPU rate.
- B4 non-vacuous: > 0 compared env-steps and >= 1 non-TIMEOUT outcome in the CPU run.
PASS = B1-B4. LIMITED = B2-B4 hold but B1 fails. FAIL otherwise.
Controls: positive = CPU vs CPU rerun must PASS with B1 = 1.0. Known-bad = the CUDA run with
`bad_control='hard_r'` (R6 hard and soft radius +0.05 m) against the CPU reference must FAIL (gated at the same N).
Also recorded: first-divergence step per env and the distribution of command differences.

## 4b. Amendment to 4a, 2026-12-04 20:40 KST, before any Level B result
The first CPU reference attempt (seed 101, N=64, pinned 90faef1f) aborted twice with "moving target route failure
while alive (global env id 11)". This is the original bench behaviour: route_fail='raise' aborts the whole batch.
Level B now runs with route_fail='exclude', an opt-in batched rule. The failing env ends with outcome ROUTE_FAIL
(-2) at the step where its route fails and is excluded; the other envs continue. 'route_fail' becomes its own
class in B3, and the CPU and CUDA runs must agree on it. Criteria B1-B4 and the controls are otherwise unchanged.
The aborted attempt is kept in level_b/attempt0_* (no result).

## 4c. Amendment after independent review r1 (FAIL: P1-1, P2-1..5), 2026-12-04 ~21:20 KST, before any Level B result
Read: review_r1/REVIEW_r1.md. No Level B CPU result has been read. Attempt 2 at pin 2fce4e97 was stopped before
completion and archived as level_b/attempt2_pin2fce4e97. The reviewer's diagnostic CUDA-good vs CUDA-bad comparison
is a reviewer artefact, not a Level B result.
- Source: Level A and Level B rerun at the final candidate commit (the one training will use), pinned by git archive.
- Scene gate (new, B0): per-env `scene_digest` (bars, target start, target tape, yaw0, moving obstacles) must be
  identical in the two runs compared, and seed / N / steps must match. Any mismatch is FAIL.
  Since this amendment, counter-mode scenes are built on the CPU for every device, with per-env independence: a config
  support bound instead of the batch maximum, per-env moving-obstacle retries, and one route target per env.
- Determinism control (new): CUDA vs CUDA repeat on the same commit must have B1 = 1.0 and B2 = 1.0.
- B1 interpretation: closed-loop divergence is chaotic (float32 ulp, transcendental and einsum/FMA differences;
  measured raycast conditioning ~1e-4 m, test_raycast_ew_equals_raycast). B1 thresholds are unchanged. The
  first-divergence step per env is reported (median and quartiles) and is not gated. The section-4 "margin-explained
  divergence" gate is NOT implemented, so its absence is recorded and nothing is claimed.
- Known-bad control: CUDA with bad_control='hard_r' vs the CPU reference must FAIL, as before.
- P2-5: the pinned 2fce4e97 copy of level_b.py had compare-only bugs (upper-case 'TIMEOUT', torch.load default). The
  compare used is checks/level_b.py at the final commit's evidence time, hashed in the result.
- Power note (review P2-2): B3 at N = 64 is weak. B2 (outcome agreement) is the main outcome-level gate.

## 4d. Note (no criteria change), 2026-12-04 21:40 KST
A stale attempt-2 CPU result (pin 2fce4e97) was compared by mistake with the 53f112e0 CUDA run. The B0 scene gate
failed, so the comparison is invalid; it is archived in level_b/attempt2_pin2fce4e97/ with the numbers the agent saw
(B1 0.828, B2 0.859). The criteria of 4a/4c stay unchanged. The valid Level B uses only 53f112e0 runs.

## 4e. B0 digest-timing bug, 2026-12-04 ~22:05 KST (recorded verdicts unchanged)
At 53f112e0 the CPU run's scene_digest was computed after the loop. On the CPU the prepared scene shares memory
with the run's scene, and the loop updates moving obstacles in place, so the CPU digest differed from the CUDA digest.
Measured: the CUDA digest equals a fresh preparation's digest. The CPU digest equals the same preparation after
applying the loop's final in-place obstacle update. Fresh preparation at 1 and 4 threads is identical on every field.
As recorded under 4c, the 53f112e0 comparisons read B0 FAIL and stay FAIL:
compare_cpuA_vs_cudaR1.json and compare_cpuA_vs_cudaBAD1_knownbad.json.
Fix in e68ff592: digest before the loop, the scene copied, a test added. Level B reruns at e68ff592 (CPU a, CUDA r1,
CUDA known-bad) under the same 4a/4c criteria. Their decisions are expected to reproduce the 53f112e0 runs bit for
bit, which is checked and reported.

## 4f. Corrections after review r2 (PASS_WITH_LIMITS), 2026-12-04 ~22:50 KST
- 4c says attempt 2 was "stopped before completion". In fact its CPU-a run had finished at 21:15:51, before 4c was
  written (attempt2_pin2fce4e97/STATUS.txt). Its result was not read until the mistaken comparison of 4d.
- Level A at 53f112e0: two of the three raw log lines read PASS:false. In both, the only differing keys are the two
  metadata keys added at 53f112e0 (scene_digest, support_m). level_a.py's skip list was edited while that run was
  going. The third case (R6 teacher, 600 steps) was byte-exact under the edited script.
- Open before any training use (review r2 P2):
  - A: the mixed teacher-mask test is vacuous, and the DAgger beta < 1 path has no equivalence check.
  - B: CUDA repeats are bit-identical in decisions and outcomes. Float scatter_add_ in belief.py:163/168 makes
    returns differ by up to 1.9e-6 in 25-28 of 64 envs between repeats.
  - C: the per-step host-sync count was never measured after the patches.
  - D: CPU vs CUDA DAgger observations differ in every sample (max 1.0, map-bit flips), with no breakdown.
