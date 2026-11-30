# B0 — vNext Isaac Gym feasibility smoke: VRAM, step time, observation sanity, Warp equivalence on CUDA, T-GT3 (preregistration v1, 2026-12-01)

- **Status: NOT_RUN.** Written before any vNext GPU process. Once committed this file is frozen; any change is a new,
  dated amendment. The driver refuses to start unless this file is committed and unmodified and every file in the pin
  table (section 12) has the pinned bytes.
- **What B0 is:** a feasibility smoke of minutes. **It produces no result about navigation, learning, the reward or the
  safety filter.** Its outputs decide only whether, and on which path (torch reference or Warp kernels), the Isaac
  reward-ordering check and a later C1 pilot can run on this host, and what they cost.
- **Authorization:** D-2026-12-01-3 (user, 2026-12-01, "모두 승인"): "the B0 smoke (VRAM, step time, T-GT3; minutes) ...
  Each still needs a committed preregistration before launch. The C1 training run is NOT covered." Map M-c, depth
  78 x 58 (same decision). Scope of this file: one B0 run as defined in section 4 (or, after VOID_HOST_FAULT only, one
  rerun on the replacement seeds). Not covered: C1, the ordering check, any change of code, push, merge.
- **Parent-session decisions applied (2026-12-01; design choices for this file, not GPU approvals; shown to the user
  with it):** the PPO update loop inside the B0 smokes (20 and 2 epochs from random initialisation; the weights are
  never evaluated or used as a warm start) is inside the approved "B0 smoke (VRAM)" scope, because the update's memory
  cannot be measured without it; vertical speed cap 0.5 m/s (`NAVRL_ALT_HOLD_VMAX=0.5`, matching the ROS 1 gateway);
  DECLARED drift OFF in B0 (it is a C1 setting); yaw-rate cap 1.5708 rad/s (07's 1.0472 is superseded by
  D-2026-11-30-6); F before the delay buffer; R6 with the target keep-out; planner-A reach sphere 0.20 m; target box
  0.30 x 0.30 x 0.10 m with detector reference width 0.191 m; mask pooling rule fixed by B0-M (section 4.1).
- **Branch / base:** `vnext/dev`, code at `c752730` (Isaac port stage 3 + X2-F core). New files with this
  preregistration: `tools/vnext_b0_run.py` (driver), `tools/vnext_b0_warp_gpu.py` (B0-E), `tools/vnext_tgt3_compare.py`
  (T-GT3 verdicts), `tests/test_vnext_b0_tools.py` (11 CPU tests).
- **Sources:** `docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md` ("VRAM, throughput, disk", "Staged order" item
  4, risks 7, 9-11); spec `docs/plans/vnext_design_spec_2026-11-30.md` at `c946b2d` §20.5, §21; stage-2 notes
  `~/motar_tmp/vnext_20261130/port_stage2/NOTES.md` ("Open items for the GPU"); stage-3 notes and checklist
  `~/motar_tmp/vnext_20261130/port_stage3/NOTES.md`, `B0_CHECKS.md`; WORKLOG 2026-12-01 (stage 3 + X2-F core).
- **Labels:** MEASURED, DECLARED, INFERRED, PROPOSED, IMPLEMENTED.

## 1. Questions

On the RTX 3070 (8 GB) of this workstation, before any vNext GPU result:
1. Do the stage-2 Warp kernels on `cuda:0` match their CPU references within limits fixed here (stage-2 open item 1)?
2. Does the vNext environment (section 3) with the PPO update fit in GPU memory at 128 envs and minibatch 2,048 with
   the display minimised, on the torch path and on the Warp path?
3. How long does an epoch take on each path, which path does C1 use, and what does 3,000 epochs project to?
4. Are the observations finite, and is no actor-vector field constant beyond the ones expected by construction?
5. **T-GT3:** are actor observations byte-identical across twin processes, and unchanged when only ground truth the
   actor must not see is changed (two seeds), with positive controls showing the comparison can see a change?

INFERRED numbers B0 tests (07, B0_CHECKS §8): ported step ~98-113 ms -> 3.5-4.6 s/epoch; vNext PyTorch memory
~0.8-1.0 GB at minibatch 2,048 on top of an Isaac base of ~5.0 GiB (CAM-S3 smoke, MEASURED: 6.49 GiB process, 1.42 GiB
of it PyTorch). MEASURED anchors: CAM-S2a 3.520 s/epoch and S3-W 3.845 s/epoch (env step time, earlier lineages);
S3-W polled GPU peak 7,500 MiB (30 s polling).

## 2. What may and may not be said

**May:** "On the RTX 3070 with the display at X MiB, the vNext environment at 128 envs with the PPO update peaked at Y
MiB whole-GPU (polled every 0.25 s) on path P; the median env step time per epoch was Z s (epochs 6-20), projecting
W h for 3,000 epochs; no non-finite observation in N env-steps; the Warp kernels matched their CPU references within
the preregistered limits on cuda:0; T-GT3 found the actor observations byte-identical over C compared
env-observations on two seeds, with the positive controls firing" — each with its scope (seeds, epochs, random-policy
rollouts, hidden or in-view starts).

**May not:** anything about task success, the reward ordering, learning, a policy (the B0 weights are not a policy),
the filter's safety, GT isolation beyond the perturbations and the 33 observations compared, VRAM under another display
state or configuration, step time under host load, or a 3,000-epoch wall time as a measurement (it is a projection).

## 3. Environment (IMPLEMENTED at `c752730`; the receipt records every value)

`tools/train_vnext_c.sh --kind b0` -> `tools/vnext_entry.py` -> `runner.py` with `navrl_vnext.install` (NavRLTask
byte-unchanged; wrapper as documented in `aerial_gym/task/navrl_task/navrl_vnext.py`).

| Item | Value | Where |
| --- | --- | --- |
| Run | `--kind b0 --task navrl_task --num_envs 128 --headless True --use_warp True --train --seed S --max_epochs E`; runner cores 0-3,8-11,14-23; `timeout -k 120`; RSS watchdog 24 GB | launcher, entry |
| Vehicle, caps | navrl_quad, Lee controller; `NAVRL_MAX_VELOCITY=1.5`, `NAVRL_YAW_RATE_MAX=1.5708`, **`NAVRL_ALT_HOLD_VMAX=0.5`** (set by the B0 driver through `VNEXT_ALT_HOLD_VMAX`; the launcher default is 1.0), `NAVRL_MAX_TILT_DEG=45` | launcher, driver |
| Command path | policy action -> heading-frame request (norm cap 1.5 m/s, yaw rate x 1.5708) -> `VNextPipeline.command` (STOP-HOLD latch, start-up SCAN, caps, **F at decision time** with its latency rollout) -> delay U{1,2} control steps -> original controller in the current yaw (C-H) | wrapper |
| F | R6 (`VNEXT_FILTER_LEVEL=R6`), free sphere 0.20 m, target keep-out ON (2.0 m outside FINAL, 0.52 m in FINAL); planner-A reach sphere 0.20 m | wrapper constants |
| D | start-up scan ON (`VNEXT_SCAN=1`), STOP-HOLD latch ON, **RECOVER OFF** (`VNEXT_RECOVER=0`, module default) | wrapper defaults |
| Arena | 40 x 40 x 3 m, `bars_h3_thin`, 205 bars fixed (no density curriculum), placement `footprint_clearance` 0.45 m | launcher |
| Target | static, oriented box 0.30 x 0.30 x 0.10 m with random yaw, 5-15 m, hidden placement (32 candidates: line of sight from the start camera blocked by a bar, else outside the start FOV, else any clear one; original sampler as fallback); B0 main smokes: no in-view starts (`VNEXT_START_OBSERVE_FRAC=0`) | wrapper, launcher |
| Episode | 600 steps (60 s); TIMEOUT a truncation | launcher |
| Outcomes | `OutcomeTracker` (contact 0.40 m, success 0.70, safe miss 0.85, hold 2 s, GT visibility); CRASH = PhysX crash flag OR analytic clearance < 0.18 m; OUT_OF_BOUNDS outside the arena or z outside [0.2, 2.9] m | wrapper |
| Camera, depth | 624 x 468 EEPROM intrinsics / 8 -> 78 x 58; mount 0.075/0/0.025 m, pitch 1.7 deg up, renderer-only +-1.5 deg per episode; stereo noise, MinZ 0.315 m, FAR > 5 m, sky invalid, top 2 rows invalid; measured masks `mask_library_v1.npz` pooled with `centre` (B0-M confirms the rule) | wrapper, render module |
| Detector | `detector_emulator` defaults (range 10 m, p_max 0.85, W_ref 0.191 m, clip width 0.30 m, range factor 0.862-1.160 per episode) | |
| Ego estimate | drift OFF (`VNEXT_DRIFT_MPS=0`), jumps OFF | wrapper default |
| Map | M-c (0.20 m, 64 x 64 x 12); path T: torch `LocalMap.integrate` + torch reference render (`VNEXT_WARP=0`); path W: Warp render on analytic boxes + `WarpLocalMap` (`div_mode` 'auto' = 'recip' on CUDA) (`VNEXT_WARP=1`) | wrapper |
| Observations | actor 3,109 float32 (map 2 x 32 x 32 + belief 1 x 32 x 32 + vector 37), critic 1,068 | `obs_builder` |
| PPO | `ppo_vnext_c.yaml`: LR 3e-5 fixed, horizon 32, 128 actors, **minibatch 2,048**, 4 mini-epochs, gamma 0.99, tau 0.95, squashed Gaussian std 0.30/0.30/0.05/0.15, KL stop 0.04 with epoch rollback, entropy 0, torch_compile off; central-value MLP [512, 256, 128] | yaml, launcher, entry |
| Noise streams | separate generators: layout seed `NAVRL_SEED=S`; vNext streams from `VNEXT_SEED=7000+S` with fixed offsets (`navrl_vnext.STREAMS`) | |
| B0 records | `VNEXT_PROFILE=1` (CUDA-synchronised per-stage timing), `VNEXT_REPORT_EVERY=32`, `VNEXT_OBS_DIGEST` (per-observation per-env actor hashes + `.stats.json`) | launcher (kind b0) |

## 4. Procedure (tools/vnext_b0_run.py, in this order; stop at the first blocking label)

### 4.0 Preflight (refuse to start on any failure)
This file committed and unmodified (`vnext_entry.prereg_problems`); no tracked or untracked change in the worktree;
every pinned file at its pinned bytes (section 12); output folder new; exactly one GPU; no CUDA compute process except
RustDesk; display baseline (median of 20 samples, 0.25 s apart) <= **450 MiB** (S3-W smoke 2 ran at 337 MiB after
Chrome's hardware acceleration was turned off; 918 MiB with it on); 1-min load average <= 3.0 (B0 measures wall-clock
time); kernel log readable. The launcher repeats its own checks per process (disk, concurrent training, CUDA processes,
PYTHONPATH, entry refusals).

### 4.1 B0-M: mask pooling rule (CPU)
"Native" = the invalid share of the library frames at their stored resolution over the rows and columns the hook uses
(232 x 312). For each rule (`all`, `any`, `centre`) the frames are pooled to 78 x 58. The chosen rule minimises
|share(78 x 58) - native|; differences within 0.1 pp are ties, broken toward the higher share. PASS iff the chosen rule
is `centre` (the committed default). Expected from the CPU computation of 2026-12-01 (INFERRED until B0 records it):
native 14.48 %, centre 14.52 %, all 7.74 %, any 23.22 %. FAIL -> `B0_FAIL_CONFIG` (no GPU process starts).

### 4.2 B0-E: Warp kernels on cuda:0 (`tools/vnext_b0_warp_gpu.py --device cuda:0`, TF32 on, timeout 10 min)
- **E1 render** (gating: the analytic-box path, which the wrapper uses; mesh path reported): stage-2 scenes (16 envs x
  48 boxes; seeds 101, 102, 103 with randomised mount pitch; 104 with a ceiling and nominal pitch), Warp on cuda:0 vs
  `render_reference` in float64 on the CPU from the same camera poses. Per case: ambiguous <= 0.5 %; kind mismatch 0
  outside ambiguous pixels; |dr| <= 1e-4 m + 1e-5 r on every non-ambiguous hit; directions within 1e-6; >= 20 pixels of
  each kind; target pixels present. Positive control: mount pitch off by 1 deg -> >= 100 kind mismatches.
- **E2 integration** (gating: M-c with `div_mode` 'recip', the mode the wrapper's 'auto' selects on CUDA; 'true',
  M-a, M-b reported): `WarpLocalMap` on cuda:0 vs `LocalMap.integrate` on the CPU over the stage-2 sequence (6 envs x 8
  rendered frames) and the boundary-stress frame, max range 5 m. A class mismatch is BOUNDARY if one of eight perturbed
  CPU references (ray origins +-1e-5 m along x, y, z; ranges +-1e-5 m) gives that voxel the device's class, else
  INTERIOR. Per frame: INTERIOR = 0; BOUNDARY <= ceil(1e-4 x voxels observed in the frame) and <= 10 per env. Positive
  controls: origins shifted by half a voxel -> > 100 INTERIOR; a 2e-6 m shift on the boundary-stress frame -> every
  resulting mismatch BOUNDARY (classifier control; CPU dry run: 10 mismatches, all BOUNDARY).
- `E_PASS` iff E1 and E2 gating rules and all controls hold. The Warp path is eligible only with `E_PASS`.

### 4.3 Main smokes (two launcher runs, seed 69601, 20 epochs, wall cap 0.5 h each)
`b0-main-torch-s69601` (`VNEXT_WARP=0`) and `b0-main-warp-s69601` (`VNEXT_WARP=1`). Each includes rollouts and 20 PPO
updates at minibatch 2,048 from random initialisation.

### 4.4 Path choice
A path is eligible iff its smoke COMPLETED all 20 epochs, its whole-GPU peak meets rule V, no non-finite fail-fast
occurred, and (Warp only) `E_PASS`. Among eligible paths the one with the lower median step time is chosen; the Warp
path wins ties within 5 %. No eligible path -> a FAIL label (section 6); T-GT3 does not run.

### 4.5 T-GT3 (launcher runs of 2 epochs, wall cap 0.25 h each, on the chosen path)
Seed 69601: `A`, `A2` (identical), `gt` (`VNEXT_TEST=1 VNEXT_TEST_TGT3=gt`: target and bar GT copies moved and the
private hit bit set after the emulator), `move` (`VNEXT_TEST_TGT3=move`: the hidden target at the second occluded
candidate and bars farther than 21 m from the start shifted +1 m in x in the simulator), `movefar5` (`move` with
`VNEXT_TEST_FAR_M=5`, positive control), `Aobs`, `Aobs2` (identical, `VNEXT_START_OBSERVE_FRAC=1.0`: every episode
starts in view in the OBSERVE band), `det` (in-view, `VNEXT_TEST_TGT3=det`: DetectorOutput perturbed, positive control of
the hook point), `gtobs` (in-view, `gt`). Seed 69602: `A`, `A2`, `gt`, `move`. 13 processes.

Comparisons (`tools/vnext_tgt3_compare.py`, observations k = 1..33: the reset observation and the 32 steps produced by
the initial policy, before the first PPO update can change a perturbed run's actor):

| Key | Runs | Mode | PASS iff |
| --- | --- | --- | --- |
| twin/S (both seeds) | A vs A2 | twin | every env's hash equal at every k (determinism control) |
| twinobs/69601 | Aobs vs Aobs2 | twin | same (control for gtobs and det) |
| gt/S (both seeds) | A vs gt | gt | every env's hash equal at every k |
| gtobs/69601 | Aobs vs gtobs | gt | every env's hash equal at every k (GT moved while the target is in view) |
| move/S (both seeds) | A vs move | move | no difference before each env's first `sensed` or `farbar` observation; coverage: >= 64 envs with >= 16 compared observations and >= 50 % of all env-observations compared (else LOW_COVERAGE) |
| differ/69601 | A vs movefar5 | differ | >= 32 envs differ (the shift reaches the observation) |
| det/69601 | Aobs vs det | det | >= 32 envs differ; NOT_TESTABLE if < 32 envs of Aobs sensed the target |

A FAIL of gt, gtobs or move counts as a GT-isolation failure only when its twin control passed; otherwise it is
NOT_TESTABLE. The critic is not digested by the committed wrapper, so "the perturbation changed the critic" is not
recorded on the GPU; the non-vacuity of `gt` rests on `det` (the same hook point runs in the Isaac process) and on the
CPU test T-GT2 (`tests/test_vnext_isaac_wrapper.py`).

## 5. Measurements

- **VRAM:** whole-GPU `memory.used` polled every 0.25 s by the driver for the whole run (`vram_poll.csv`), peak per
  process window; PyTorch `max_memory_allocated` / `max_memory_reserved` from the last `[vnext]` line.
- **Step time:** the training dashboard's per-epoch "step time (s)" (environment steps of the epoch), median over
  epochs 6-20; projection to C1 = median x 3,000 x 1.108 (S3-W's wall / step-time ratio, MEASURED); per-stage ms per
  observation from the `[vnext]` lines (render, depth model, emulator, pipeline, critic; CUDA-synchronised, so their sum
  overstates the unsynchronised cost). PhysX, controller, command and judge are not separately timed (B0_CHECKS §2).
- **Observations:** non-finite values stop a run (`vnext: non-finite ...; fail fast`); `obs_digest.jsonl.stats.json`
  of the chosen path's main smoke gives the constant actor-vector fields, the constant map/belief cells and the critic's
  constant dims; the digest gives the D modes seen.
- **Informative only:** outcome mix, placement counts (occluded / outfov / other / fallback), intervention / scan /
  latch shares, reward terms per env-step; the checkpoints the agent writes (section 8).

## 6. Rules (fixed before measurement) and labels

- **M:** B0-M chooses `centre`.
- **E:** `E_PASS` (section 4.2).
- **V (VRAM):** whole-GPU peak <= **7,444 MiB** over the main smoke of the path. Derivation: PyTorch-reported capacity
  7.66 GiB = 7,844 MiB (CAM-S3 smoke, MEASURED) minus a 400 MiB margin (B0_CHECKS §1: capacity - 0.4 GiB; the CAM-S3
  OOM was a 246 MiB request, and a 0.25 s poll can miss short peaks). A CUDA OOM is a failure of V. This replaces the
  7,600 MiB example of the earlier draft.
- **P:** the main smoke COMPLETED 20 epochs (`report.json` verdict COMPLETED).
- **O:** zero non-finite stops in any B0 process; no unexplained constant actor-vector field. Allowed by construction:
  `mode_onehot[5]` (HOLD) and `mode_onehot[6]` (RECOVER) with RECOVER off; `box_clipped`; and, depending on the D modes
  seen in the digest: without CONFIRM all track fields (`track_*`, `r_hat`, `r_low`, `time_since_det`), modes 1-4 and
  `stop_hold_latched`; without OBSERVE modes 2-4 and the latch flag; without FINAL mode 3 and the latch flag; without
  RE_SEARCH mode 4. The map and belief crops are not all constant (fewer than 3,072 constant cells).
- **G:** every comparison of section 4.5 PASS.
- **H:** the kernel count of `Machine check|segfault|general protection` unchanged around every process.

| Label (first match) | Condition | Consequence |
| --- | --- | --- |
| `VOID_HOST_FAULT` | H fails | attempt ABORTED with its kernel log; one rerun with `--replacement` (seeds 69621, 69622) after the host count is stable |
| `B0_ABORTED` | a foreign CUDA process, or the 75-min GPU budget used, before a process | report; a rerun needs the user |
| `B0_FAIL_CONFIG` | M fails | fix the setting by commit + dated amendment |
| `B0_FAIL_GT` | gt, gtobs or move FAIL with its twin PASS | GT leak (or a test-construction fault, diagnosed afterwards): no vNext GPU result is used until a new B0 under an amendment passes |
| `B0_FAIL_OBS` | a non-finite stop in any process | fix; new B0 under an amendment |
| `B0_FAIL_VRAM` | no eligible path and every completed path failed V | the preregistered fallback: minibatch 1,024 in both `minibatch_size` fields of `ppo_vnext_c.yaml` (same batch 4,096), committed with a dated amendment; then 96 envs (needs an entry change); each needs the parent's / user's go |
| `B0_FAIL_EQUIV` | Warp not `E_PASS` and the torch path not eligible | fix the kernels; new B0 |
| `B0_FAIL_RUN` | no eligible path for another reason (a smoke did not complete) | diagnose; new B0 |
| `B0_LIMITED_NONDETERMINISTIC` | a twin control (twin/69601, twin/69602, twinobs/69601) fails | T-GT3 isolation NOT_TESTABLE on this host; V, P, O, timing stand; the user decides whether the ordering check and C1 may rely on the CPU T-GT1/T-GT2 only |
| `B0_LIMITED_GT_CONTROL` | twins pass, no leak, but a gt / move / differ / det / gtobs comparison is not PASS (LOW_COVERAGE, NOT_TESTABLE, or a control that did not fire) | T-GT3 partially NOT_TESTED; the user decides |
| `B0_PASS_O_REVIEW` | everything else passes, with unexplained constant fields | the fields are explained in a written, reviewed record before the ordering check is committed |
| `B0_PASS` | M, E or a torch-only choice, V, P, O, G, H all met on the chosen path | the ordering check may be committed on the chosen path |

Every label stays CONDITIONAL until the independent results review has finished. Projections and informative records
never change a label.

## 7. Seeds

Development seeds only; B0 opens no sealed seed. Main smokes and T-GT3 set 1: **69601**; T-GT3 seed 2: **69602**;
replacement after VOID_HOST_FAULT: **69621, 69622**. vNext noise streams: `VNEXT_SEED = 7000 + seed`. Disjoint from X1
(61001-61032; dev 69001-69432), X2-F (62001-62008, 62101-62104), the ordering check (63xxx, 69701-69711 reserved),
C1 / X3 reservations (64xxx-66xxx) and 4501-4503.

## 8. Bounds

- Per launcher process: `timeout -k 120` (0.5 h main, 0.25 h T-GT3), RSS watchdog 24 GB (`ulimit -v` is not usable
  with CUDA), `ulimit -c 0`, runner cores 0-3,8-11,14-23 (cpu4/5 excluded), host crash count before and after. B0-E:
  `timeout -k 30 600s`. The driver runs on cores 6,7,12,13 and stops launching once 75 min of GPU process time are used.
  The whole driver is run under `timeout -k 60 2h`.
- Disk: the launcher refuses below its projection + 1 GB. **Checkpoints:** at `max_epochs` the training agent writes
  one `last_*` checkpoint per process (`early_stop_a2c_agent.py`, about 14 MB each, 15 processes ~0.2 GB) into the
  git-ignored run folder; the driver records each path, size and SHA-256. They are not a policy, never evaluated or
  used as a warm start; deleting them needs the user's approval (disk rule).
- Tree freeze while the driver runs (AGENTS.md): no tracked file of this worktree is edited; CPU work of other agents
  only on disjoint cores is not allowed either (B0 measures wall-clock time: idle host).

## 9. Launch command

```bash
cd /home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext
# Chrome closed or its hardware acceleration off; no other GPU job; no CPU job on the host
CUDA_VISIBLE_DEVICES=0 PYTHONNOUSERSITE=1 timeout -k 60 2h \
  /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/vnext_b0_run.py \
  --out ~/motar_tmp/vnext_20261130/b0_run1 2>&1 | tee ~/motar_tmp/vnext_20261130/b0_run1.driver.log
```

CPU dry run of every path that needs no GPU (fake `nvidia-smi`; the entry must refuse before Isaac Gym):
`CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/vnext_b0_run.py
--dry-run --out <new folder>`. Re-derive the labels from the records: `--analyse-only --out <B0 folder>`.

## 10. Records

`~/motar_tmp/vnext_20261130/b0_run1/`: `run_config.json` (preflight, HEAD, this file's SHA-256, driver SHA-256), `b0m.json`,
`b0e_equiv.json`, `vram_poll.csv`, `process_log.json` (per process: tag, exit code, start / end, crash counts),
`process_<tag>.log`, `runs/<tag>/` (launcher: receipt.json, train.log, report.json, obs_digest.jsonl, .stats.json,
crash counts, watchdog log), `summary.json` (written once; labels, per-path records, comparisons, checkpoints).
After the results review: compact copies and SHA256SUMS under `docs/evidence/vnext_2026-11-30/b0/`, a WORKLOG entry and
the EXPERIMENTS member line.

## 11. Compute (INFERRED)

B0-E 1-3 min; two main smokes ~2 x (1.5 min start-up + 20 epochs x 4-10 s) = 6-10 min; 13 T-GT3 processes x ~2 min = ~26
min. **Total ~35-40 min of GPU time; budget 75 min.** Output ~0.3 GB (mostly the checkpoints of section 8).

## 12. Pinned SHA-256 (the driver refuses other bytes)

Committed sources at `c752730` plus the four new B0 files (bytes as written for this preregistration) and the mask
library. If any pinned file changes before the commit of this file, this table is regenerated in the same commit
(`sha256sum`), and the review must cover the final bytes.

| File | SHA-256 |
| --- | --- |
| `tools/vnext_b0_run.py` | `efd5d4c3317a1042f0046728d36bc95a0133af0b619d69c31eb5cba8f66d28e2` |
| `tools/vnext_b0_warp_gpu.py` | `fc6057174a69f251430f5e4edca6fc73c7f2bf5e1f580c9c5af5a72677009560` |
| `tools/vnext_tgt3_compare.py` | `ba01558b83b54bb1e560423f1d22e5b093fc73cb830403d784895afc3811e8ec` |
| `tools/train_vnext_c.sh` | `6ae3bc4a1fb3849cb4898564b51efbf004cc54021849e8ddf642db890e02fe1e` |
| `tools/vnext_entry.py` | `904a0c6b9c7d289b7c0babed413873ff97b9022f8b07013ffd43795402d25da0` |
| `aerial_gym/task/navrl_task/navrl_vnext.py` | `a211f61d7553dc57556f92bf4ffd665b9e41e95d56cfb96c104724305f21c169` |
| `aerial_gym/task/navrl_task/vnext_warp_render.py` | `f7813895f9916a86dac2ef7e678437d3fdb8d33bf1b70da5a2ed3fd29e9f59a6` |
| `aerial_gym/rl_training/rl_games/vnext_network.py` | `e9089ac0cddf55091699dff845eefda02a523345d7d5a333e1765e72c20c4897` |
| `aerial_gym/rl_training/rl_games/ppo_vnext_c.yaml` | `d8a84c728613bbbc116a9d7050239d51f9bba7f22bdf394f80cc19028b9fcb4a` |
| `aerial_gym/rl_training/rl_games/runner.py` | `54975b442b3aeda63b7e82b8501b67697401c293c29cdc893c7e6477d8a0842a` |
| `aerial_gym/rl_training/rl_games/early_stop_a2c_agent.py` | `6dcaf7017be9859bf5e8e7d1986cc8e7c3b93cecd6ab4e045e6449d66297ad00` |
| `aerial_gym/rl_training/rl_games/navrl_action_models.py` | `234e13f2895c1f04e3d4266b5175ea40eab9082b73d463077206cc595ea48e1f` |
| `aerial_gym/rl_training/rl_games/ppo_update_safety.py` | `e8c78d74b591dcfe0c2441f39f243cdc1ca7efd27af5ec0fd83edd425cff7556` |
| `aerial_gym/task/navrl_task/navrl_task.py` | `c54616567da64cc5fa8d210ba51f4452af623c10a1a5934db58482f5d761cd0d` |
| `aerial_gym/config/task_config/navrl_task_config.py` | `f35e1959cb6f7035937642c479bb073d05d8ce3796db9e7c8e9e036c992b6267` |
| `aerial_gym/config/env_config/navrl_bars_env.py` | `990cc63edfd635d4b3461bebd98d9981d23b9eb6e44f027f7c295e80530848f8` |
| `aerial_gym/config/asset_config/env_object_config.py` | `ec7e269548536c9781691a90ffcc92eb99905431c782eed2009f036ad17debb7` |
| `aerial_gym/config/controller_config/lee_controller_config_navrl.py` | `718482296f3a72f8eccb1528a33285e2c9151697c44a38d320f798c3a0c6de36` |
| `aerial_gym/config/robot_config/navrl_quad_config.py` | `a76f8a3dd1ce7a39614a989ecf3b6a493e7703f2f4cbaa7f77132a9e6322223e` |
| `tests/test_vnext_warp_cpu.py` | `002c411287ec5a61eaac5dfccd1419a2995144aeaa1681a0f7e9503881717201` |
| `motar_vnext/__init__.py` | `01df7848d3c3fc2068ba025ff87ff87f21f1329e1e002640c81d8eb951850b5b` |
| `motar_vnext/belief.py` | `a111d89fb4427917c8aec051817fd220a68431a5d6bb4e51f311219e0c974e34` |
| `motar_vnext/bench.py` | `5f381cedee884648314f7809d79502ece43bbfc8746fbccd1323f04f33959a08` |
| `motar_vnext/detector_emulator.py` | `91095fe27d9067444feaf85eccb1461fbd4bada2a28c48bb3997bb42fa72f806` |
| `motar_vnext/geometry.py` | `bfdcbf0a99799903df41e5efb3ff85aace569811a019ce660d6536f178065563` |
| `motar_vnext/local_map.py` | `69114c761ad78bf1e218c4bf05eb1c0e26b0d4a9f1535e90aeaf015289276439` |
| `motar_vnext/obs_builder.py` | `6ecc3ff95c34c6fcfa61563301dd9f97675f402b6dda95e04db8a7c6fd6d1627` |
| `motar_vnext/outcome_reward.py` | `b0a199e5bf6a67e7e1a429dfdd4f20aed2d12027fa11657d28855596906e36d6` |
| `motar_vnext/pipeline.py` | `c0a8b73d74db6d1976b9a46896de107cc85a7b5e7513dc23ba16c9fb2ad4a5c3` |
| `motar_vnext/planner_a.py` | `3b64f7e011e57e0477e1f33cd0b2a522546624ef43c3aefd7b7100144665d7cd` |
| `motar_vnext/safety_filter.py` | `d8cbb44c250ee2250d848bcc611c73be511e9f9264d82c2c9e1c88d363cb3b11` |
| `motar_vnext/scene.py` | `f3a13ae455bf28472fa36f710be479cf5dd309dc0ab17b61af644e8decb6089c` |
| `motar_vnext/warp_integrate.py` | `777d84a7d59343baad63a82d05d1eb1691f22e962a2f4ee4332f17f96d075021` |
| `motar_vnext/x1_memory.py` | `6d804ac9ec62829de3b0231bc7f42ed1e5e73f4c46b82568d3718109d7a05995` |
| `motar_vnext/x2f.py` | `0502dd74a3fee917c24c26ebd246dcb468c677eebee7013d0ace15ac7d587569` |
| `~/motar_tmp/cams3_20261127/mask_library_v1.npz` | `55c781136c3ce26635cab61d11c2e5fe4cbdcd28a7433cb6c315f858c603a351` |

Not pinned (not executed by B0): `tests/test_vnext_b0_tools.py`, `tests/test_vnext_isaac_wrapper.py`, this file (the
driver checks that it is committed and unmodified).

## 13. Limits, deviations and what B0 does not claim

- No navigation, reward, learning or safety result; the B0 weights and checkpoints are not a policy.
- T-GT3 covers 33 observations per run of a random-initialised policy, two seeds, hidden and (one seed) in-view starts,
  and the perturbations of section 4.5; the CPU T-GT1/T-GT2 cover other paths. The critic difference under `gt` is not
  recorded on the GPU (section 4.5).
- The render's frame consistency with the PhysX scene is not checked by a dedicated measurement: the wrapper renders
  analytic boxes from the same `obstacle_position` tensors PhysX uses (B0_CHECKS §5); a dedicated check (nearest-bar
  face range, PhysX crash flag vs analytic clearance counts) would need wrapper logging and is an open item.
- VRAM holds for the display baseline measured at launch and for this configuration; step time for an idle host.
- Planner-A step time (the ordering check's planner behaviours) is not measured by B0: the committed launcher has no
  scripted-requester runner. The ordering check's own Stage 0 measures it.
- Deviations from the earlier draft: arms follow the committed launcher (`--kind b0` training smokes) instead of
  separate hover / planner-A env smokes; the VRAM limit is 7,444 MiB instead of 7,600; the minibatch / 96-env fallbacks
  need committed code (the entry accepts only `ppo_vnext_c.yaml` and 128 envs), so they are amendments, not in-run
  steps; deterministic algorithms are not forced (the twin control measures determinism as configured for training).

## 14. Open items (not blocking B0; for the ordering check and C1)

1. The Isaac reward's filter term uses the policy request vs the final command (`navrl_vnext.VNextRuntime.command`:
   `u_policy` / `u_filt`), which includes D's overrides (scan, latch); the parent decision is F's change only
   (`finfo["u_f_in"]` / `["u_f_out"]`, as `bench.reward_filter_f_only`). To fix before the ordering check (CPU test +
   T-GT2 rerun). If it is fixed before B0 is committed, regenerate section 12.
2. The wrapper's drift is a random walk (`VNEXT_DRIFT_MPS`), not X1's E1 model (rho U[0.2, 0.7] % of distance + yaw
   1 deg / sqrt(min)) decided for C1: code needed before C1.
3. `NAVRL_ALT_HOLD_VMAX` defaults to 1.0 in the launcher; B0 sets 0.5 through the driver; the ordering check and C1
   must set it too (or the launcher default changes by commit).
4. RECOVER is off by default in the wrapper, while X2-F's D layer uses it; the ordering check and C1 must state it.
5. Early X2-F validation: R6 crashes in ~3 of 32 episodes with a requester whose own reach check is off (cause under
   diagnosis); a risk for C1, stated there.
6. A frame-consistency log in the wrapper (section 13) and a critic digest for T-GT3 (`gt` non-vacuity on the GPU).

## 15. Independent-review checklist (fresh context, Opus 5.5, read-only; code + this file, not conclusions)

1. Section 3 equals the launcher, entry, wrapper defaults and yaml at the pinned bytes; the driver's overrides are
   exactly `VNEXT_OUT_ROOT`, `VNEXT_ALT_HOLD_VMAX=0.5` and the per-arm switches of section 4.
2. The pin table covers every file B0 executes; the driver refuses other bytes, an uncommitted / modified prereg and
   a dirty tree; B0-E refuses CUDA mode on the same conditions before importing torch.
3. V is derived from the claim (fits the 8 GB card with the display minimised): poll interval, baseline rule, margin.
4. E2's BOUNDARY rule cannot absorb a real error (half-voxel control) and does classify sub-1e-5 m differences as
   BOUNDARY (classifier control); gating mode = the mode the wrapper uses on CUDA.
5. T-GT3: the compared window (k <= 33) precedes the first PPO update; twin controls gate the leak reading; coverage
   floors; positive controls (`det`, `differ`) non-vacuous; the stated gap (critic not digested).
6. O rule: the allowed constant fields follow from the modes actually seen; nothing else is excused.
7. Path choice and labels: every outcome maps to exactly one label; CONDITIONAL until the results review.
8. Bounds: timeouts, RSS cap, cores, crash count per process, GPU guard, budget, tree freeze, output never overwritten,
   nothing written inside the repository except git-ignored run folders.
9. Seeds disjoint; no sealed seed opened.
10. The CPU dry run (record in `~/motar_tmp/vnext_20261130/b0_prep/`) and `tests/test_vnext_b0_tools.py` exercise every
    path that needs no GPU, with negative and positive controls.
