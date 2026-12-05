# MOTAR vNext — camera-only student by imitation (BC → DAgger) on the GPU: run plan

**FINAL run plan (DEV), 2026-12-05, committed before any data.** User 2026-12-05: "진행해. 고쳐서 학습 시작해줘. 학습
과정 볼 수 있게 텐서보드 띄워주고" (go; fix the plan, start training, TensorBoard for the training progress). The draft of
2026-12-04 (`~/motar_tmp/vnext_student_plan_20261204/PLAN.md`, sha256 `46bbd214…fe17`, written at `e642bfda`) is
kept below unchanged in substance; **§12 (resolved decisions and changes from the draft) overrides any earlier
section where they differ**, and §11 is replaced by §12.9. Usage: USAGE_UNKNOWN.

- **Author.** Claude subagent (Opus 5.5) for the coordinator; final version by the DEV worker (Opus 5.5).
- **Repository state read.**
  - Draft: `vnext/dev` @ `e642bfda`; GPU port `vnext/gpu-port` @ `e68ff592`.
  - Final: `vnext/dev` @ `6fd6afe2` (GPU port merged, D-2026-12-05-1; SAFE_MISS closing gate D-2026-12-04-7;
    teacher F fixes default ON, D-2026-12-05-2). `$SHA` below is the later `vnext/dev` commit that adds the reviewed
    driver (§12.2); every receipt records it.
- **Class.** DEV. Every phase below is a development run under D-2026-12-03-1: this plan, made final and committed,
  is the run plan written before launch, and results are labelled DEV. A student judgement, the spec §23.3 acceptance
  of C1′, needs its own committed preregistration and an independent review. It is out of scope here (§9).
- **Assumption (draft; resolved).** The draft assumed Level B PASS. Actual: Level B is LIMITED and the port is adopted
  for training anyway (D-2026-12-05-1): CPU and CUDA runs are never paired episode by episode (§5.3 already).

Rules that bind this plan:

| Rule | Where it enters |
| --- | --- |
| D-2026-12-04-6 and its amendment: training on the GPU; evaluation defaults to the GPU; the CPU is the reference only, with a stated reason | All phases run on CUDA; the CPU appears only in §5.5 |
| D-2026-12-04-2/3/4/7 | Judgement rules of every cohort (the current `OutcomeConfig` defaults): hold ≤ 0.30 m/s; contact is a flag; TARGET_COLLISION ≤ 0.30 m is a failure; the gate is TARGET_COLLISION ≤ 2 %; SAFE_MISS does not fire while the drone is closing |
| D-2026-12-02-1 | This is the teacher → student half of the world-model imitation. The ETH ds5 half (target motion) is not touched. `datasets/eth_ds5*` are never deleted or modified |
| Observation contract (AGENTS) | No GT target information in the student's input (§1) |
| D4, spec §23.2 | No density, bar-count or curriculum label enters the actor. Density varies only through sampling, and results are reported per density |
| D-2026-12-03-1 and AGENTS | One GPU job at a time, memory caps, `timeout -k`, kernel fault counts before and after, verified launch (PID and log), tree freeze during runs |

---

## 0. What exists and what is missing

Already in the code (source `vnext/dev` + the port):

- **Student.** `imitation/student.py`. It is the PPO actor `vnext_c` built exactly as rl_games builds it, so a BC
  checkpoint loads into PPO strictly.
- **BC.** `imitation/bc.py`: weighted MSE on `tanh(mu)` plus the latent-margin penalty, with constant-label and
  untrained-network baselines.
- **CPU DAgger.** `imitation/dagger.py`: `BetaSchedule` (β0 = 1, decay 0.5, β_min 0.05) and `StopRule` (max 6
  iterations, plateau with patience 2 and rel_tol 0.05).
- **Dataset.** `imitation/dataset.py`: an exact RAM `RingBuffer` of about 4.57 kB per sample, and shards with a disk
  budget.
- **Batched DAgger and BC on CUDA (port).** `imitation/dagger_batched.py`:
  - `collect_batched` and `collect_many`, with scene prefetch;
  - the counter-RNG β draw;
  - `DeviceBCTrainer`.
- **Teacher.** `imitation/teacher.py`: `TeacherConfig`, `PrivilegedTeacher`, and the privilege flags of
  `privilege.py`.

Missing, and needed before any GPU phase (phase S0):

1. **A driver CLI.** It will be `tools/vnext_student_imitation.py`, specified in §7. Today only the CPU validator
   `tools/vnext_bc_bench_validate.py` and the smoke script `checks/dagger_cuda.py` exist.
2. **`teacher_view_hook` in the batched requester.** `BatchedImitationRequester` has no `teacher_view_hook`, so the
   GT-perturbation twin test exists only for the CPU path. It must be added, with tests (§1.3).
3. **A record stride.** It keeps the RAM budget (§3.4). It goes in the driver, as a requester subclass that ANDs
   `keep` with `step % stride == 0`.
4. **A teacher-identity receipt.** It makes the teacher swappable (§2.3).
5. **Teacher flags on the batched teacher.** For every opt-in teacher flag the plan may use (`search_yaw_scan` on
   `vnext/search-yaw`, the FINAL breadcrumb trailing under test), check that `gpu_port.batched_teacher_class()`
   carries it.

---

## 1. Student observation (fixed: schema `vnext-obs-v2`, 3,112 values)

The student's only input is `obs_builder.pack_actor(out.actor)`, a float32 tensor [N, 3112]. It has three parts,
listed below, and is built by `VNextPipeline.step()` from a `SensorFrame`.

### 1.1 The tensors

| Block | Shape | Content | Sensor source |
| --- | --- | --- | --- |
| `actor_map` | [2, 32, 32] binary | Heading-aligned crop of the local voxel map; 0.2 m cells (±3.2 m), 2 × 2 columns × 3 layers in the band z_est ± 0.15 m. Ch 0: OCCUPIED or STALE_OCCUPIED. Ch 1: UNKNOWN, STALE_FREE or outside the window | **Depth.** 78 × 58 depth image (624 × 468 setting D, downsampled 8×) with the invalid top rows, random invalid blobs and the sky false-depth prior. Integrated by the FAR rule (free space up to 5 m) at the **estimated** (VIO) pose |
| `actor_belief` | [1, 32, 32] in [0, 1] | Heading-aligned crop of the presence belief, 1 m cells (±16 m); q = pM/(1+pM) | **Colour via the detector, plus depth.** Negative information from frames without a detection inside the detection-range window, with line of sight on the own occluder map; re-seeded about the last track on RE_SEARCH |
| `actor_vec` | [40] | `track_active`, `track_confirmed`, `track_rel_H`(3), `track_std_H`(3), `track_corr_xy`, `r_hat`, `r_low`, `time_since_det`, `box_clipped`, `ego_vel_B`(3), `gravity_B`(3), `yaw_rate`, `prev_cmd_H`(4), `mode_onehot`(8), `subgoal_rel_H`(2), `subgoal_heading`(2), `stop_hold_latched`, `track_vel_H`(3) | **Detector.** Track fields come from the CV Kalman track on the detector boxes; `r_hat` is the range from box width with the per-episode scale error s. **Own state.** Ego fields come from the VIO estimate. **Own memory and D.** Mode, sub-goal and latch come from the deployable D (`ModeMachine`) and `LocalMotionA` on the own map and belief |

What enters, by kind:

- **Detector output** (`DetectorOutput`: detected, u, v, w, h, conf, clipped). It enters only through the track, the
  belief and the three box-derived scalars. In simulation it comes from `detector_emulator.emulate()`, the single
  GT → deployable boundary of the sensor model. Its noise model is a [PRIOR]; the real detector is UNMEASURED, and
  `fp_rate` defaults to 0.
- **No raw pixels.** Neither RGB nor depth pixels reach the network. Colour reaches it only through the detector.
- **Own map and memory.** The map crop, the belief crop, the track, and D's mode, sub-goal and latch. There is no
  recurrent state in the network: memory is explicit (spec "explicit 3D memory R").
- **Not in the input.** No density, bar count, curriculum stage, iteration, β, privilege flag or teacher field.

Camera note:

- The bench camera has HFOV 2·atan(312/473.8) ≈ 66.7° (`geometry.PinholeCamera`, 624 × 468, DECLARED).
- The real OAK-D Pro FF IMX378 colour stream is 1280 × 720 at about 64°.
- The detector emulator projects onto the 624 × 468 frame. This mismatch is a known sim-to-real item and is not
  changed here.

### 1.2 Code path that excludes GT (as read)

1. **Pipeline input.** `pipeline.VNextPipeline.step(frame)` reads only `FRAME_FIELDS`: estimated pose, attitude,
   velocity and yaw rate; the depth image with its validity mask; the detector output. `critic_state()` is the only
   function that takes GT, and it takes it as an explicit argument.
2. **Student input.**
   - `dagger_batched.BatchedImitationRequester.__call__` computes `obs = OB.pack_actor(out.actor)`.
   - The student is called as `self.student(obs.detach().clone())`.
   - `sim`, `gt` (a `PV.GTView`), `tout` and `pipe` go only to the teacher.
   - `StudentPolicy.__call__` refuses any input that is not [N, 3112].
3. **Stored samples.** Samples hold only obs | label | ids | flags. `dataset.FORBIDDEN_FIELD_WORDS` and its test bar GT
   field names.
4. **Teacher-executed steps.** When the teacher executes (`teacher_mask`), `pipeline.command()` uses the teacher's
   private latch and the GT-aware filter keep-out. This changes the executed trajectory, which is the intended
   privilege of a demonstration, but it never changes the bytes of `out.actor`. The observation of step k is built
   before the command of step k.

### 1.3 Checks (all must PASS in S0, on the merged `$SHA`, before any GPU phase)

Existing tests:

| Test | What it shows |
| --- | --- |
| `tests/test_vnext_pipeline.py::test_emulator_boundary_pipeline_reads_only_deployable_fields` | Armed-proxy runtime check plus a static string check that the deployable modules never import the scene or renderer; includes positive controls |
| `tests/test_vnext_pipeline.py::test_t_gt1_hidden_target_moves_do_not_change_actor_bytes` | Perturbation twin: moving the hidden target or far bars leaves the actor bytes unchanged |
| `tests/test_vnext_imitation.py::test_teacher_gt_target_never_reaches_student_or_search_labels` | Teacher-view GT shift: observations stay byte-identical; OBSERVE/FINAL labels change (positive control); SEARCH labels do not |
| `tests/test_vnext_imitation.py::test_student_rollout_digest_independent_of_teacher_view` | β = 0: obs digests are identical over the rollout; a scene change alters them (positive control) |
| `tests/test_vnext_imitation.py::test_recorded_obs_is_the_actor_obs` | Recorded obs = traced actor obs, byte for byte |
| `tests/test_vnext_imitation.py::test_no_gt_or_density_field` | No GT or density field in a sample |
| `tests/test_vnext_imitation.py::test_student_rejects_wider_input` | Width guard |
| `tests/test_vnext_gpu_port.py` | Port claims, GPU_REQUIRED profile |

New tests for this stage (written in S0, reviewed with the driver):

- **N1. Batched perturbation twin on CUDA.** File `tests/test_vnext_student_batched_isolation.py`, GPU_REQUIRED.
  - Setup: `collect_batched` with N = 64, 600 steps, β = 0 and a fixed random student. Run once with the teacher's
    view of `target_p` shifted by +1.5 m and once without.
  - Expectation: the per-step obs digests are identical for all envs and steps.
  - Positive control 1: OBSERVE/FINAL labels differ on at least one step.
  - Positive control 2: a `scene_hook` that places a bar ring about the start changes the digests.
  - Also checks that recorded obs equal the batched bench's own actor trace, byte for byte.
- **N2. AST check.** File `tests/test_vnext_student_gt_ast.py`, CPU. Over `imitation/dagger.py`,
  `imitation/dagger_batched.py` and `tools/vnext_student_imitation.py`, `ast.parse` every call whose callee is a
  student (`self.student`, `student`, `pol`, `StudentPolicy` instances).
  - (a) It has exactly one argument, and that argument's data flow is a Name assigned from
    `OB.pack_actor(out.actor)` (optionally with `.detach().clone()`).
  - (b) No Name, Attribute or Subscript in it is one of
    {`sim`, `gt`, `tout`, `oracle`, `pipe`, `target_p`, `target_v`, `p_true`, `scene`, `critic`}.
  - (c) `student.py`, `vnext_network.py` and `navrl_action_models.py` import none of `bench`, `bench_batched`,
    `scene`, `detector_emulator`, `moving_target`, `imitation.privilege` or `imitation.teacher`.
  - Non-vacuous:
    - assert at least 3 student call sites are found;
    - a synthetic leaky snippet (`self.student(torch.cat([obs, sim["target_p"]], -1))`) must be flagged;
    - the real files must pass.
- **N3. Runtime guards in the driver.**
  - It asserts `OB.SCHEMA_VERSION == "vnext-obs-v2"` and an obs width of 3112 before every batch.
  - It refuses a buffer whose header schema or `teacher_id` differs (§2.3).
  - It refuses filter levels in `SF.GT_LEVELS` and `R6_ORACLE_L` (already in `collect_batched`).

---

## 2. Student architecture, teacher binding, on-board budget

### 2.1 Network (fixed)

`vnext_c` from `ppo_vnext_c.yaml`, unchanged:

- **Map CNN.** 2 → 16 → 32 → 32 channels, stride 2 twice, then 2048 → 128 with LayerNorm.
- **Belief CNN.** 1 → 8 → 16 channels, then 1024 → 64 with LayerNorm.
- **Vector MLP.** 40 → 64.
- **Fusion MLP.** [256, 128] ELU, then μ (4).
- **Action model.** `navrl_squashed_gaussian` with fixed std `0.225, 0.225, 0.05, 0.15`. The deterministic action is
  `tanh(μ)`.
- **Size.**
  - Parameters: **445,657**, counted on 2026-12-04 from `build_actor_model(seed=0)`.
  - Compute: about 2.6 M multiply-accumulates per inference (hand count over the layers above).
  - Weights: about 1.8 MB in fp32.
  - Input normalisation: an rl_games RunningMeanStd, fitted once on the BC training split and then frozen.

Why it is not changed:

- The BC/DAgger checkpoint must warm-start PPO with a strict load (spec §23.2 C1′; `check_state_dict_compat`).
- A larger encoder, a GRU, or an image encoder on raw RGB/depth would break that contract and the 3,112-value schema.
  Such a change is an open decision for the user (§10), to consider only if fidelity fails for capacity reasons
  (§6, R6).

### 2.2 Latency budget notes (Orin NX)

| Item | Status | Note |
| --- | --- | --- |
| Student forward, batch 1 | NOT_MEASURED on Orin NX | About 2.6 M MAC; 10 small kernels; launch-bound. Expected ≤ 2 ms on the Orin NX GPU (TensorRT or torch) and a few ms on its CPU. This is an expectation, not evidence. Desktop CPU eager, this host, batch 1: 2.3 ms (not idle, so not latency evidence per AGENTS) |
| Control period | Fixed | 10 Hz policy, 100 ms. The bench models 1–2 steps of command delay (`delay_steps_range`) |
| Non-learned per-step pipeline: map integration, belief update, R6 filter rollouts, D, `LocalMotionA` | NOT_MEASURED on Orin NX | The dominant on-board cost, far larger than the student; the 205-bar CPU bench ran at 7.9 env-steps/s per core on the desktop |
| Detector on IMX378 1280 × 720 | NOT_MEASURED in this pipeline | Separate YOLO lineage |

Consequence:

- The student does not constrain the budget. The pipeline does.
- A whole-step Orin NX latency test, with the measured latency fed back into `delay_steps_range`, is a prerequisite
  for any real-flight step. It is not part of this plan.

### 2.3 Teacher binding and swapping

The teacher is identified by `teacher_id = sha256(canonical JSON)` over these fields:

- `source_sha` (`$SHA`);
- `TeacherConfig` (all fields, including `trailing_approach`, `search_yaw_scan` and `gt_target_modes`);
- `PlannerConfig`;
- the belief provider (`None` or an NMF/opt-belief provider with its checkpoint digest);
- `FilterConfig.level` (R6, observed map);
- `OutcomeConfig` (rule set D-2026-12-04-2/3/4/7).

Swap rules:

- **One run, one teacher.** A run directory holds exactly one `teacher_id`. The driver refuses to aggregate samples
  across ids.
- **A swap means recollection.** Swapping the teacher (for example yaw scan in SEARCH, or breadcrumb trailing in
  FINAL) starts a new run directory and **recollects**. Old states cannot be relabelled offline, for two reasons: the
  teacher is stateful (`LocalMotionA` commitment, private latch), and it needs the simulator state (GT occupancy and
  the target), which is not stored.
- **Cost of a swap.** About 45 min for the BC data, plus DAgger (§4).
- **Warm start across a swap.** A new run may initialise from the previous student's checkpoint. It is labelled
  `init_from=<ckpt sha>` and is still DEV.
- **Teacher reference per teacher.** Each `teacher_id` gets its own teacher reference on the DEV-eval set (§5.2).
  Student-to-teacher fidelity is always measured against the same `teacher_id`.
- **Privilege review of a new teacher flag.**
  - Yaw scan uses deployable inputs only (belief, occluder map, estimated pose). It is fine.
  - A breadcrumb trail in FINAL would use **past GT target positions**. Spec §23.2 allows only the *current* GT
    target position and velocity in confirmed OBSERVE/FINAL. Such a teacher needs either a deployable trail (from the
    track history) or a recorded spec/privilege amendment by the user before it may label student data (§10, D3).

---

## 3. Data

### 3.1 Throughput and memory basis (measured; source in brackets)

- **Teacher-only bench at N = 512.**
  - Measured: **600 env-steps/s**, 205 bars, R6, steps 0–150, tape workers 4. Peak allocated 3,390 MB
    (6.6 MB/env); torch reserved 5,128 MB. [`checks/perf_r3_n512.json`, pin `e68ff592`]
  - Not measured: steps 150–600 and the 20-bar rate. S1 measures both.
- **Scene and target-tape preparation.** It runs on the CPU: 124 s for a 150-step tape at N = 512. The 600-step tape
  cost is not measured; if it scales with steps, about 8 min. `collect_many` prefetches the next batch during the
  current one, so only the first batch of a process pays it.
- **DAgger collection with a student on CUDA, N = 64, 200 steps.**
  - β = 1: loop 37.9 s, 12,710 samples (99 % of env-steps alive).
  - β = 0.5: loop 52.3 s.
  - Overhead factor: **1.38**, from different seeds. The plan budgets 1.4×.
  - [`checks/dagger_cuda_e68ff592.json`]
- **BC on CUDA (smoke).**
  - 144 steps/s at batch 256. The rate is bound by the CPU gather and unpack.
  - Val MSE 0.021 against 0.099 for the constant baseline (12.7 k samples).
- **Episode.** 60 s at 10 Hz, 600 steps. A batch keeps stepping until every env has ended. With timeouts present, a
  batch is 600 steps.
- **Batch costs.**
  - Teacher-only batch at N = 512: 307,200 env-steps / 600 per s = **8.5 min** of loop.
  - With a student: about **12 min**.
- **Alive samples per episode.** Planning value **420**, to be replaced by S1's measurement. It comes from the
  2026-12-04 cohort: timeouts run to 600 steps, successes end earlier, and the success-time distribution was not
  read.
- **Sample size.** `dataset.bytes_per_sample()` = 4,570 B (map bit-packed; belief float32).

### 3.2 GPU memory budget (VRAM ≤ 7 GB; spec §23.3 states 7,444 MiB)

| Item | MB |
| --- | --- |
| Bench + teacher, N = 512 (measured peak allocated / reserved) | 3,390 / 5,128 |
| Device staging before each flush: 50 steps × 512 × 12.45 kB (obs) + labels | ≈ 330 |
| Student and its activations at N = 512 | < 50 |
| Display process (seen: 190–574) | ≤ 600 |
| **Expected whole-GPU total (reserved basis)** | **≈ 6.1 GB** |

Rules:

- N = 512 is the maximum. N = 1024 is NOT_RUN and projected above 7 GB.
- Fallback: N = 384 if S1 shows a whole-GPU total above 6.8 GB.
- BC training runs alone on the GPU: the student plus a batch of 1,024 is under 0.5 GB. Collection and training
  never overlap.

### 3.3 Densities and seeds

- **Densities.** Training uses only 20 and 205 bars, sampled per batch. Density is not an input (D4). Results are
  reported per density, and no stratum is pooled.
  - Optional third density for heterogeneity: 100 bars (§10, D5).
- **Seed blocks.** They are disjoint from every earlier cohort (31/32, 101–109, 301–303, 901). Episode id =
  `seed · 10⁶ + gid`. Scenes depend only on (seed, gid, bars), independent of N and of the device.

| Use | Seeds | Rule |
| --- | --- | --- |
| BC demonstrations | 2101–2104 | Collected once per `teacher_id` |
| DAgger iteration i (i = 1..8) | 2200 + 10i + {1, 2} | Fresh scenes every iteration |
| DEV-eval set (teacher reference, student evals) | 7001 (20 bars) and 7002 (205 bars), gids 0–511 each | Reused, so DEV only; at most 4 looks per run, logged |
| Held-out judgement set | 9001–9016 | **Never run under this plan.** Reserved for the C1′ preregistration |

### 3.4 BC dataset (iteration 0, β = 1, teacher executes)

- **Size.** 4 batches × N = 512 = **2,048 episodes**: seeds 2101 and 2103 at 20 bars, 2102 and 2104 at 205 bars.
- **Record stride 2.** One sample every 0.2 s. Samples are correlated at 10 Hz, and the stride halves RAM. This gives
  about 2,048 × 420 / 2 ≈ **430 k samples**.
- **Weights.** Samples whose executed command was D's (SCAN, STOP-HOLD latch, enforced RECOVER/HOLD, dead) get
  weight 0. This is existing behaviour (`override_weight` 0).
- **Split.** By episode hash: 20 % validation. Also a fixed **DEV-eval label probe**: the teacher-reference run on the
  DEV-eval set (§5.2) is recorded and used only as an off-training validation set.
- **Size check (cheap, BC only).** Train on ¼, ½ and all of the data. If val MSE still drops by more than 10 % from ½
  to all, recommend more demonstrations (+2 batches) before DAgger.
- **BC configuration** (`BCConfig`; fixed before data):
  - lr 3e-4, batch 1,024, up to 20,000 steps, eval every 500;
  - keep the best-val checkpoint;
  - axis weights (1, 1, 0.1, 1), latent margin 2.0 with coefficient 0.01, gradient clip 1.0, weight decay 0;
  - seed 0.
- **Determinism settings.** TF32 off for matmul and cuDNN, set *after* importing rl_games. Also cuDNN deterministic,
  benchmark off, `torch.use_deterministic_algorithms(True)` and `CUBLAS_WORKSPACE_CONFIG=:4096:8`.

### 3.5 DAgger schedule (iterations 1..8)

- **β schedule.** β_i = 0.5^i, set to 0 below 0.05 (the existing `BetaSchedule`): 0.5, 0.25, 0.125, 0.0625, then 0,
  0, 0, 0.
- **Mixing.** One draw per env and step from the counter RNG's `beta` stream. The teacher labels every alive state,
  whoever acted.
- **Episodes per iteration.** 2 batches × N = 512 = **1,024 episodes**. At stride 2 that is about **215 k samples**.
- **Density curriculum** (sampling only; per-iteration pair of batches):

| Iteration | β | Batches (bars) | Reason |
| --- | --- | --- | --- |
| 1 | 0.5 | 20, 20 | First on-policy states where student errors are cheap and the teacher is strongest (39/64) |
| 2 | 0.25 | 20, 205 | |
| 3 | 0.125 | 20, 205 | |
| 4 | 0.0625 | 205, 205 | 205 bars has the larger teacher–student gap risk (FINAL NOT_CLOSE) |
| 5–8 | 0 | 20, 205 | Pure on-policy; outcomes are unbiased student closed-loop rates on unseen scenes |

  Moving to iteration 2 requires iteration 1's stop checks (§8) to pass.

- **Aggregation.** All iterations go into one RAM `RingBuffer` with capacity **2.2 M** samples (10.1 GB,
  preallocated). The total at 8 iterations is about 0.43 M + 8 × 0.215 M ≈ 2.15 M, so nothing is evicted. If S1's
  samples per episode exceed 450, lower the per-iteration count to 1.5 batches (N = 384) rather than evict.
- **Refit after each iteration.** Continue from the previous weights with 8,000 steps at batch 1,024, sampling
  uniformly over the aggregate (Ross et al. 2011 aggregation). Normalisation statistics stay frozen from BC.
- **Stopping** (`StopRule` with `max_iters` = 8, patience 2, rel_tol 0.05):
  - stop at plateau, meaning that once β = 0, the on-policy MSE (alive, non-override samples of the newest iteration)
    has not improved by more than 5 % for 2 iterations;
  - or stop at 8 iterations;
  - or stop on a rule in §8.
- **Checkpoint selection.** The checkpoint kept is the iteration with the best β = 0 success, as the mean of the two
  density rates on that iteration's own fresh scenes. It is chosen without looking at the DEV-eval set.

### 3.6 Storage and recovery

- **No dataset on disk by default.** Free disk is 4.5 GB on 2026-12-04, and the root filesystem is 96 % full.
- **Saved per iteration.**
  - The student checkpoint: `kind = weights`, about 2 MB, written with `open(..., "xb")`.
  - `iter_<i>.json` with summaries, outcomes and on-policy MSE.
  - A per-batch SHA-256 of the concatenated sample digests.
- **Saved once.** The DEV-eval label probe, one float32 shard of 200 MB or less, under the existing `save_shard`
  budget (reserve 512 MB).
- **Recovery: deterministic replay.** `--resume <run>` recollects iterations 0..k with the saved checkpoints. CUDA
  runs repeat bit-exactly on this GPU (port result; reconfirmed in S1). The driver verifies each batch digest against
  the record and aborts on the first mismatch. Replay costs the original collection time.
- **Memory caps.** The process runs under `ulimit -v 60000000`, the port's pattern for CUDA virtual memory, plus a
  driver RSS watchdog that aborts above 15 GiB RSS. The preflight requires at least 14 GiB of available RAM.

---

## 4. Wall-time and GPU-time estimate

Basis: 8.5 min per teacher-only batch and 12 min per student batch at N = 512. About 8 min of first-batch setup per
process (unmeasured; S1 measures it). BC at 40 steps/s or more at batch 1,024 (assumed; the smoke ran 144/s at 256).

| Phase | Content | GPU time, expected | GPU time, max |
| --- | --- | --- | --- |
| S1 | Calibration: CUDA repeat at N = 64 (2 × 150 steps), plus the BC data (4 teacher batches) | 50 min | 60 min |
| S2a | Teacher reference on the DEV-eval set (2 batches, recorded as the label probe) | 25 min | 30 min |
| S2b | Teacher-gap arm `gt_target_modes=()` on the DEV-eval set (2 batches) | 25 min | 30 min |
| S3 | BC training plus controls (shuffled labels, ¼ and ½ size) | 25 min | 40 min |
| S4 | E-BC: BC student on the DEV-eval set, filter ON (2 batches) | 32 min | 35 min |
| S5 | DAgger: 2 × 12 min + 4 min refit per iteration; expected 6 iterations, max 8 | 3.1 h | 4.1 h |
| S6 | Final DEV eval: student filter ON plus filter OFF (4 batches) | 55 min | 60 min |
| | **Total GPU** | **≈ 6.4 h** | **≈ 7.8 h** |

- **Teacher swap.** Each swap of the teacher adds S1's BC part, S2a, S3, S4 and S5: about 5 h.
- **Optional CPU reference** (§5.5): about 1.5 h on 4 disjoint cores. It is not GPU time and runs after the GPU
  phases.
- **Sensitivity.** If the late-episode rate is 400 env-steps/s rather than 600, every collection line grows by 1.5×,
  and the total becomes about 9 h.

---

## 5. Evaluation

### 5.1 Metrics per cohort (per density, never pooled)

- **Outcome rates.** SUCCESS, SAFE_MISS, CRASH (obstacle), TARGET_COLLISION (≤ 0.30 m), OUT_OF_BOUNDS and TIMEOUT,
  each with a Wilson 95 % interval. ROUTE_FAIL exclusions are counted separately.
- **Contact flag rate.** Centre distance ≤ 0.40 m, with the closer attributed (own vehicle or target).
- **Filter intervention share.** `interv_steps / alive_steps` (filter or D change), excluding SCAN. Also the
  pre-FINAL share, the mean intervention magnitude, and the filter-OFF obstacle crash rate.
- **Post-acquisition decomposition.** Uses the committed rule `PLAN_POST_ACQUISITION_2026-12-04`: acquired → FINAL →
  hold started → success, with NOT_CLOSE, hold breaks and track loss.
- **Imitation metrics.**
  - Per-mode MSE on the DEV-eval label probe (off-policy).
  - On-policy MSE: the teacher labels the student's own β = 0 states.
  - Per-axis MSE.

### 5.2 Cohort design

- **DEV-eval set.** 512 episodes per density (seeds 7001/7002, gids 0–511, one N = 512 batch each), on CUDA. TF32
  stays off.
  - At p = 0.5 the Wilson half-width is about 4.3 pp.
  - With 0 TARGET_COLLISION in 512 episodes, the Wilson upper bound is about 0.74 %, so the 2 % gate is testable.
- **Arms.**
  - **T** (S2a): the teacher, β = 1, R6 with observed map.
  - **T0** (S2b): the teacher with `gt_target_modes=()`. It never uses the GT target, so it is the deployable-privilege
    teacher and measures the GT-target part of the imitation gap.
  - **S-BC** (S4), **S-final** filter ON, and **S-final-OFF** with filter level `OFF` (S6). These are the student,
    β = 0, with the deployable D/F.
- **Device.** The GPU, by default (D-2026-12-04-6 amendment).

### 5.3 Pairing

- **Why pairing is possible now.** The port fixed the route-RNG coupling: there is one route generator per env, the
  target tape is precomputed, and the target keeps moving after its env ends. The scene, target route, moving
  obstacles and every noise stream are therefore keyed by (seed, gid, step, stream) and do not depend on the policy
  or on other envs. On the same `$SHA` and the same device type, arms T, T0, S-BC and S-final share the scene and the
  target route episode by episode. The target does not react to our vehicle (D-2026-12-04-2).
- **Test.** Exact McNemar on success discordant pairs; the paired retention ratio is
  student success / teacher success, with a paired bootstrap 95 % CI (10,000 resamples, seed fixed in the driver).
- **Caveats.**
  - The noise draws are identical by index, but the trajectories diverge, so a draw lands on different geometry.
    Pairing controls scene and route, not perception luck.
  - Pairing holds only within the counter-RNG CUDA path, on the same `$SHA`, the same GPU model (RTX 3070) and the same
    torch/driver. It is never assumed across CPU and CUDA: decisions agree only about 91 % per step, and the
    observations are not bit-exact (§6, R5). Records from the GTX 1650 Ti host are never pooled with these.
  - ROUTE_FAIL exclusions are decided at CPU scene preparation, independent of the policy. The driver asserts that
    the excluded gid set is identical across paired arms.
  - Earlier cohorts (CPU seeds 102–109; the CUDA N = 64 seed 102 cohort before the route fix) are not paired with this
    one. Their numbers are a descriptive reference only.
- **S1 positive control.** Run N = 64 twice on seed 7001 for 150 steps: outcome and digest vectors must be identical.
  **Negative control:** seed 7003 must differ.

### 5.4 TARGET_COLLISION ≤ 2 % gate

TARGET_COLLISION ≤ 2 % (D-2026-12-04-4) is checked per density on the 512-episode DEV-eval set. The point estimate
must be ≤ 2 %; the Wilson upper bound is reported. The student never sees GT, so the GT-aware teacher filter and
latch are not available to it. This gate therefore tests the deployable latch and filter keep-out (0.40 m; FINAL
0.52 m) under student commands.

### 5.5 CPU reference (stated reason: equivalence and reproduction, not judgement)

- **Run.** The final student on the CPU through `run_batch_batched(rng="counter", device="cpu")`: N = 64, seed 7001
  gids 0–63, 4 workers on the disjoint cores 6, 7, 12 and 13, with `CUDA_VISIBLE_DEVICES=""`. It runs only after the
  GPU phases.
- **What it reports.** The per-step decision agreement against the CUDA run of the same gids, and the rates, unpaired.
- **Purpose.** It only bounds the CPU/CUDA effect on a CUDA-trained student. It is never pooled.

---

## 6. Risks

| # | Risk | Mechanism here | Mitigation / measurement |
| --- | --- | --- | --- |
| R1 | Covariate shift | BC sees only teacher-executed states: the GT-aware filter keep-out, the private latch and committed sub-goals. The student drives with the deployable D/F, so its states differ from the start of FINAL onward | DAgger (S5). On-policy MSE against off-policy MSE per mode. The β = 0 success curve over iterations |
| R2 | Teacher privilege gap (irreducible part) | In confirmed OBSERVE/FINAL the teacher uses GT target position, velocity and acceleration, plus the GT-aware filter and latch. The student has a delayed, noisy track whose range carries an unobservable per-episode scale error s ∈ [0.862, 1.160]. Labels then depend on information absent from the input, and MSE regresses to the conditional mean (the imitation gap of Weihs et al. 2021 and Swamy et al. 2022). Expected symptom: FINAL NOT_CLOSE or hedged approaches; TARGET_COLLISION is guarded by the deployable 0.40/0.52 m keep-out | Arm T0 measures the GT-target part of the teacher's own success. If T0 ≈ T (paired, McNemar n.s. and within 5 pp), switch the labelling teacher to T0 for OBSERVE/FINAL (user decision D2). Report FINAL-mode MSE against the T-vs-T0 label variance |
| R3 | GT occupancy gap | The SEARCH reach grid uses GT occupancy, corrected only on cells the student has observed | Small by construction (spec §23.2). Per-mode MSE in SEARCH; no change planned |
| R4 | DAgger label cost | The teacher must run on every step of every DAgger batch (stateful, needs simulator state), so labelling costs a full rollout. There is no offline relabelling, and a teacher swap means recollection | Budgeted in §4. Record stride saves RAM, not compute. Deterministic replay instead of storage. Iterations capped at 8 |
| R5 | CPU vs CUDA observations are not bit-exact | The port's check had obs exact share 0.0 and max |Δ| 1.0: map bits flip at voxel boundaries because `raycast_ew` differs by about 1e-4 m. Teacher labels agree within 7e-7; decisions agree about 91 % per step | Train and evaluate on CUDA only. Pair only within CUDA. CPU reference as in §5.5. TF32 off. Report device, torch and driver in every record |
| R6 | Student capacity / architecture | 0.45 M parameters, no recurrence. Memory lives in the explicit map, belief and track. A target hidden behind a bar is represented only by the belief and track | If off-policy val MSE plateaus far above the T-vs-T0 label variance, the problem is capacity or input, not shift. That case is a user decision (D6) |
| R7 | Unqualified teacher | Teacher DEV gate (spec §23.3: success ≥ 80 %, LB ≥ 70 %, zero crash) is NOT met: 39/64 at 20 bars, 28/64 at 205 bars (CUDA N = 64, seed 102). The student ceiling is about the teacher | Fidelity metrics relative to the same `teacher_id`. No judgement until a qualified teacher exists (D1) |
| R8 | Bench → Isaac shift | The student is trained on the pure-torch bench; C1′ PPO runs in Isaac with a different depth renderer | Out of scope; flagged for the PPO warm-start plan |
| R9 | Realism priors off | VIO drift 0, jumps 0 and detector false positives 0 by default (bench defaults, as in the teacher cohorts) | Kept off for teacher-comparable fidelity. A realism arm is a later DEV (D7) |
| R10 | Host faults | Corrected MCEs on one P-core; cpu4/5 | Kernel counts before and after every invocation; never use cores 4/5; a rise voids the run |
| R11 | RAM and disk | 10 GB buffer; 4.5 GB free disk | Watchdog, preflight thresholds, no dataset shards |

---

## 7. Driver specification (written and reviewed in S0)

`tools/vnext_student_imitation.py`. It is new. It imports the existing modules and does not modify them.

```
preflight  --out RUN [--min-free-ram-gib 14 --min-free-disk-gib 2]
           # schema, SHA, TF32/determinism flags, GPU idle (no other compute process), kernel count, RAM, disk,
           # PYTHONPATH resolves inside the pinned worktree, teacher_id written to RUN/teacher.json
calib      --out RUN --seed 7001 --n 64 --steps 150 --repeat 2 [--neg-seed 7003]
bc-collect --out RUN --seeds 2101:20,2102:205,2103:20,2104:205 --n 512 --stride 2 --capacity 2200000
           [--teacher-json T.json] [--then-train]          # keeps the buffer in RAM; --then-train continues to bc-train
bc-train   (in-process after bc-collect)  --steps 20000 --batch 1024 --eval-every 500 --controls shuffled,quarter,half
dagger     --out RUN --iters 8 --beta-decay 0.5 --beta-min 0.05 --refit-steps 8000
           --curriculum "1:20,20;2:20,205;3:20,205;4:205,205;5-8:20,205" --seed-base 2200 [--resume RUN]
           # runs bc-collect + bc-train first if RUN has no iteration 0 (one process: RAM buffer)
eval       --out RUN/eval_<tag> --policy {teacher,teacher0,student} [--ckpt C.pth] --seeds 7001:20,7002:205
           --n 512 [--filter-level R6|OFF] [--record-probe] [--pair-with RUN/eval_T]
report     --out RUN    # per-density tables, McNemar, paired bootstrap, gates of §8 -> RUN/REPORT.json
```

Every subcommand:

- writes `RUN/<step>.json` with `$SHA`, `teacher_id`, device, torch, CUDA, driver, N, seeds, kernel counts and
  wall times;
- refuses an existing output (`xb`);
- flushes the log per batch.

---

## 8. Gates and stop rules (fixed before any data)

### 8.1 Stop immediately: the run is VOID or ABORTED and recorded as such

- The kernel MCE, segfault or GP count rises during an invocation. The run is VOID; rerun only after the host is
  fixed.
- A GT-isolation check fails (N1–N3, or any test in §1.3). Stop everything.
- The whole-GPU memory exceeds 7.0 GB (nvidia-smi sampled every 5 s by the launcher), or a CUDA OOM occurs. Stop, then
  relaunch at N = 384 as a new run.
- RSS exceeds 15 GiB, or free disk falls below 2 GB.
- Teacher GT-occupancy overflow (`kmax`), a non-finite observation or label, or a schema or `teacher_id` mismatch.
- ROUTE_FAIL excluded in more than 2 % of a batch's envs.
- In S1, the CUDA repeat is not identical, or the negative control is identical. Pairing (§5.3) is then
  NOT_SUPPORTED, and replay recovery (§3.6) is disabled. Stop and report.

### 8.2 G-BC (offline, after S3). All must hold to start S4/S5

- **Val MSE.** The held-out-episode val MSE is ≤ 0.5 × the constant-label baseline, at each density separately.
- **Per-mode MSE.** In SEARCH, OBSERVE and FINAL it is below the constant baseline of that mode.
- **Negative control.** The shuffled-label control's val MSE is ≥ 0.9 × the constant baseline. If it is not, the
  check is vacuous and G-BC fails.
- **Untrained network.** The untrained-network MSE is above the BC MSE (an existing baseline).

### 8.3 DAgger continuation checks (after each iteration)

- **Unsafe student, stop.** Stop DAgger and diagnose if, in a β = 0 iteration, the student's obstacle CRASH exceeds
  10 % or TARGET_COLLISION exceeds 5 % at either density. The deployable filter is ON, so such rates point to an
  action-frame, latch or filter bug, not to imitation quality.
- **Divergence, stop.** The on-policy MSE rises by more than 50 % for two consecutive iterations, or β = 0 success
  drops by more than 10 pp below the best earlier β = 0 iteration at the same density (unpaired, fresh scenes). Keep
  the best checkpoint and stop.
- **Plateau or limit, normal end.** The `StopRule` plateau, or 8 iterations.
- **Iteration 1 only.** Proceeding to the mixed-density iterations needs iteration 1's checks to pass.

### 8.4 DEV verdict of the stage (after S6, on the DEV-eval set, each density separately)

| Label | Condition (all per density) |
| --- | --- |
| **STUDENT_DEV_GO** | Paired retention (student success / teacher-T success) ≥ 0.75. TARGET_COLLISION ≤ 2 %. Obstacle CRASH ≤ 5 % with the filter ON. Intervention share ≤ 10 % |
| **STUDENT_DEV_PARTIAL** | All the safety criteria hold, and retention is < 0.75 |
| **STUDENT_DEV_FAIL** | Any safety criterion fails (TARGET_COLLISION > 2 %, CRASH > 5 % or intervention share > 10 %) |

- **Reported, not gated (DEV).**
  - Filter-OFF obstacle crash (the judgement bound is ≤ 10 %).
  - The McNemar p-value.
  - Student against T0.
  - Absolute success. The spec §23.3 judgement bar of ≥ 70 % is unreachable by imitation of the current teacher alone
    (T is 61 % and 44 % on the N = 64 cohort). It is the PPO stage's target.
- **Status.** Until an independent Opus review of the S6 results has finished, the verdict is reported as CONDITIONAL
  at most.
- **Next gate.** Entering the next gate (C1′ PPO warm-start, or a judgement preregistration) is the user's decision.
  It does not follow from GO.

---

## 9. Out of scope

- The C1′ PPO warm-start in Isaac.
- The judgement preregistration and the held-out seeds 9001–9016.
- Realism arms.
- Orin NX latency measurement.
- ETH ds5 target-motion imitation.
- NMF changes.
- Any change to the teacher, filter, rules, rewards or observation schema.

---

## 10. Open decisions for the user

- **D1. Unqualified teacher.** Start S1–S4 now with the current best teacher, labelled TEACHER_UNQUALIFIED (DEV,
  fidelity relative to the teacher), or wait for the teacher variants (yaw scan in SEARCH, FINAL changes)?
  - **Recommendation.** Run S1–S3 now (≈ 2 h), because they validate the GPU imitation pipeline at scale. Hold S5
    DAgger (≈ 3–4 h) until the teacher version is chosen.
- **D2. Labelling teacher for OBSERVE/FINAL.** T (GT target) or T0 (no GT target)? Decide after S2a/S2b. Rule:
  T0 if it is within 5 pp of T, paired, at both densities.
- **D3. FINAL breadcrumb trailing.** If it reads past GT target positions, it exceeds the spec §23.2 privilege
  ("current GT target position/velocity"). Either make it deployable (from the track history), or approve a
  privilege amendment before it labels student data.
- **D4. Record stride 2 and the 2.2 M-sample RAM buffer** (about 10 GB of the host's 31 GB), or a smaller buffer with
  FIFO eviction.
- **D5. A third training density (100 bars)** for heterogeneity (D4 / spec §23.2 "density must vary"). Cost: +1 BC
  batch and the same per-iteration count.
- **D6. Architecture.** Keep `vnext_c` (PPO-compatible), or allow a larger or recurrent student if G-BC shows a
  capacity limit. The latter breaks the strict PPO warm-start.
- **D7. Realism randomisation in training** (VIO drift and jumps, detector false positives): off as now, or a later
  arm.
- **D8. DEV-eval looks.** Cap at 4 per run (T, T0, S-BC, S-final). Further looks need a new DEV-eval seed block.

---

## 11. Exact commands (after `vnext/gpu-port` is merged into `vnext/dev` at `$SHA`)

These commands are a draft until this plan is final and committed. The tree is frozen during every invocation
(AGENTS).

```bash
# ---- common -------------------------------------------------------------------------------------------------------
REPO=~/workspaces/aerial_gym_ws/src/MOTAR-vnext
SHA=$(git -C $REPO rev-parse vnext/dev)                 # merged SHA, recorded in every receipt
W=~/motar_tmp/vnext_student_20261205                    # run root, outside every repository; add to ~/motar_tmp/INDEX.md
PIN=$W/pin_${SHA:0:8}
git -C $REPO worktree add --detach $PIN $SHA            # pinned source; the run imports only from here
RUN=$W/run_T1                                           # one run dir per teacher_id
mkdir -p $RUN

# launcher used by every GPU step: $1 = tag, rest = driver args
cat > $W/gpu.sh <<'EOF'
#!/bin/bash
set -u
TAG=$1; shift
source ~/miniconda3/etc/profile.d/conda.sh && conda activate aerialgym
export PYTHONNOUSERSITE=1 PYTHONPATH=$PIN OMP_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
LOG=$RUN/$TAG.log
F0=$(journalctl -k -b 0 --no-pager | grep -cE 'Machine check|segfault|general protection')
echo "pre faults=$F0 gpu=$(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | tr '\n' ';')" > $LOG
python -c "import importlib.util as u,sys; o=[u.find_spec(m).origin for m in ('motar_vnext','aerial_gym')]; sys.exit(0 if all(p.startswith('$PIN/') for p in o) else 1)" \
  || { echo IMPORT_OUTSIDE_PIN >> $LOG; exit 3; }
( while sleep 5; do nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits; done ) > $RUN/$TAG.vram & VP=$!
ulimit -v 60000000
timeout -k 30 ${TMO:-18000} nice -n 10 taskset -c 0-3,6-11 python -B $PIN/tools/vnext_student_imitation.py "$@" >> $LOG 2>&1
RC=$?; kill $VP
echo "exit $RC faults=$(journalctl -k -b 0 --no-pager | grep -cE 'Machine check|segfault|general protection')" >> $LOG
EOF
chmod +x $W/gpu.sh; export PIN RUN
# after each launch: confirm PID and log exist (pgrep -af vnext_student_imitation; tail -n 3 $RUN/<tag>.log)

# ---- S0: checks (CPU, then GPU_REQUIRED), no training ----------------------------------------------------------------
cd $PIN
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH=$PIN python -B -m unittest -v \
  tests/test_vnext_imitation.py tests/test_vnext_student_gt_ast.py
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH=$PIN python -B -m unittest -v \
  -k boundary -k t_gt1 tests/test_vnext_pipeline.py
PYTHONNOUSERSITE=1 PYTHONPATH=$PIN python -B tools/run_tests.py --profile GPU_REQUIRED   # gpu_port + N1 isolation
$W/gpu.sh preflight preflight --out $RUN --teacher-json $W/teacher_T1.json

# ---- S1: calibration + BC demonstrations ---------------------------------------------------------------------------
TMO=1200  $W/gpu.sh calib  calib --out $RUN --seed 7001 --n 64 --steps 150 --repeat 2 --neg-seed 7003
#   gate 8.1 (repeat identical, negative differs); read env-steps/s, setup s, VRAM, samples/episode before continuing
# S1 data + S3 BC are one process (RAM buffer); S2 needs the GPU too, so order: S2a, S2b first, then S1-data+S3.

# ---- S2: teacher reference arms on the DEV-eval set ----------------------------------------------------------------
TMO=3600  $W/gpu.sh eval_T   eval --out $RUN/eval_T  --policy teacher  --seeds 7001:20,7002:205 --n 512 --record-probe
TMO=3600  $W/gpu.sh eval_T0  eval --out $RUN/eval_T0 --policy teacher0 --seeds 7001:20,7002:205 --n 512 \
          --pair-with $RUN/eval_T

# ---- S1 data + S3 BC (one process) -----------------------------------------------------------------------------------
TMO=7200  $W/gpu.sh bc  bc-collect --out $RUN --seeds 2101:20,2102:205,2103:20,2104:205 --n 512 --stride 2 \
          --capacity 2200000 --teacher-json $W/teacher_T1.json --then-train \
          --steps 20000 --batch 1024 --eval-every 500 --controls shuffled,quarter,half --probe $RUN/eval_T/probe.npz
#   gate G-BC (8.2) in $RUN/bc.json

# ---- S4: BC student closed loop ------------------------------------------------------------------------------------
TMO=3600  $W/gpu.sh eval_SBC  eval --out $RUN/eval_SBC --policy student --ckpt $RUN/bc_best.pth \
          --seeds 7001:20,7002:205 --n 512 --filter-level R6 --pair-with $RUN/eval_T

# ---- S5: DAgger (recollects iteration 0 in-process unless the RAM buffer is replayed with --resume) ----------------------
TMO=18000 $W/gpu.sh dagger  dagger --out $RUN --iters 8 --beta-decay 0.5 --beta-min 0.05 --refit-steps 8000 \
          --curriculum "1:20,20;2:20,205;3:20,205;4:205,205;5-8:20,205" --seed-base 2200 --n 512 --stride 2 \
          --capacity 2200000 --resume $RUN       # resume = deterministic replay of iteration 0 from bc_best.pth digests
#   continuation checks 8.3 run inside; best checkpoint -> $RUN/dagger_best.pth

# ---- S6: final DEV eval ---------------------------------------------------------------------------------------------
TMO=3600  $W/gpu.sh eval_S    eval --out $RUN/eval_S    --policy student --ckpt $RUN/dagger_best.pth \
          --seeds 7001:20,7002:205 --n 512 --filter-level R6  --pair-with $RUN/eval_T
TMO=3600  $W/gpu.sh eval_SOFF eval --out $RUN/eval_SOFF --policy student --ckpt $RUN/dagger_best.pth \
          --seeds 7001:20,7002:205 --n 512 --filter-level OFF --pair-with $RUN/eval_S
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH=$PIN python -B $PIN/tools/vnext_student_imitation.py report --out $RUN
PYTHONNOUSERSITE=1 PYTHONPATH=$PIN python -B $PIN/tools/vnext_bc_check_ckpt.py $RUN/dagger_best.pth --json   # strict-load check

# ---- optional CPU reference (after the GPU phases; stated reason in 5.5) ----------------------------------------------
CUDA_VISIBLE_DEVICES="" taskset -c 6,7,12,13 nice -n 10 timeout -k 30 10800 \
  python -B $PIN/tools/vnext_student_imitation.py eval --device cpu --out $RUN/eval_S_cpu --policy student \
  --ckpt $RUN/dagger_best.pth --seeds 7001:20 --n 64 --workers 4 --pair-with $RUN/eval_S
```

Note on S5 and the RAM buffer: S5 runs in a new process, so the iteration-0 buffer must be rebuilt.

- **As specified** (`--resume`): replay the 4 BC batches, about 40 min, verified against the recorded digests. This
  replay is included in S5's maximum.
- **Alternative.** Run `dagger` in the same process as `bc-collect`, with `--then-dagger` after G-BC and S4. This saves
  the replay but puts S4 inside the process. It is the driver's choice, reviewed in S0.

After the GPU phases:

- The WORKLOG entry, `docs/EXPERIMENTS.md` membership (vNext family, a new evidence folder
  `docs/evidence/vnext_2026-11-30/student_imitation/`), JSON bindings by SHA-256 and the independent review (Opus) go
  into a separate local commit.
- No push, no merge into `main`.

---

## 12. Resolved decisions and changes from the draft (fixed 2026-12-05, before any data; overrides §1–§11)

### 12.1 Decisions of §10, as resolved by the coordinator for the user (2026-12-05)

| # | Resolution |
| --- | --- |
| D1 | Teacher = the canonical teacher at `$SHA` with the teacher F fixes ON, label **"teacher F fixes ON"** (D-2026-12-05-2: `FilterConfig.teacher_safety_fixes=True`, expert F = `SF.teacher_filter_config(F)` = R6 + target keep-out + `brake_model="first_order"` + `target_escape_priority=True`). The teacher remains below the spec §23.3 DEV gate at 205 bars (SAFETY_CONFIRM AB arm: 81.4 % at 20 bars, 60.0 % at 205 bars, N = 64 cells), so every number is fidelity relative to this teacher (R7). S1–S4, then S5 DAgger and S6 run; the draft's hold on DAgger is lifted |
| D2 | Decided by the rule after S2 (§12.4) |
| D3 | Breadcrumb trailing (`trail_follow`) is not used (default OFF). The search yaw scan (`search_yaw_scan`) is not used either (no success gain, `SEARCH_YAW_SCAN_2026-12-04`) |
| D4 | Record stride 2. RAM buffer sized so that available RAM stays ≥ 6 GB (§12.5) |
| D5 | No third density: training at 20 and 205 bars only |
| D6 | Keep `vnext_c` (PPO-compatible) |
| D7 | Realism priors off (bench defaults) |
| D8 | At most 4 DEV-eval looks per run: T, T0, S-BC, S-final. S-final-OFF is the same final checkpoint on the same set in the same stage S6 and counts as part of the S-final look |

### 12.2 Teacher and configuration (exact)

- `TeacherConfig()` defaults at `$SHA` (`trailing_approach=True`, `trail_follow=False`, `search_yaw_scan=False`,
  `gt_target_modes` = (OBSERVE, FINAL), `gt_map=True`, `map_unknown_blocks=True`). Arm T0 differs only by
  `gt_target_modes=()`.
- `PlannerConfig()` defaults (`scan_confirm_handoff=True`, `fallback_tiebreak=False`); belief provider None.
- Pipeline (student / deployed) F = `replace(FilterConfig(), level="R6", r6_target_keepout=True)` with the old
  defaults `brake_model="const"`, `target_escape_priority=False`; the teacher-executed steps use
  `SF.teacher_filter_config(F)` inside `gpu_port.BatchedPipeline._command` (the batched path the driver uses).
  S-final-OFF sets the pipeline F level to `OFF`.
- `OutcomeConfig()` defaults (D-2026-12-04-2/3/4/7, SAFE_MISS closing gate on); `BenchConfig()` defaults otherwise
  (60 s, 10 Hz, moving route target, 2 moving obstacles, realism off), bars 20 or 205.
- Every collection and evaluation goes through `dagger_batched.BatchedImitationRequester` (behaviour `planner` plus the
  requester, counter RNG, `route_fail="exclude"`), so all arms share one code path. Teacher arms: β = 1, no student.
  Student arms: β = 0; the teacher still labels every alive state (on-policy MSE on the DEV-eval set).
- `teacher_id` = sha256 of the canonical JSON of {source SHA, `TeacherConfig`, `PlannerConfig`, belief provider,
  pipeline F, teacher F = `SF.teacher_filter_config(F)`, `OutcomeConfig`}. The driver asserts that the teacher F has
  `brake_model == "first_order"` and `target_escape_priority` (the current teacher default) and that the batched
  pipeline's source calls `SF.teacher_filter_config` (§0 item 5).

### 12.3 S0 additions to the code (tools and tests; committed on `vnext/dev` before the runs)

- `BatchedImitationRequester`: `teacher_view_hook` (tests: fn(sim) → the sim the teacher's `GTView` sees) and
  `record_stride` (a sample is recorded only on steps with `step % stride == 0`; statistics still use every alive step).
  `collect_batched` / `collect_many` pass both through, and `collect_batched` passes `scene_hook`. Defaults keep the
  previous behaviour byte for byte.
- N1 as specified (GPU_REQUIRED, registered in `tools/run_tests.py`). Label positive control: OBSERVE/FINAL labels differ
  on at least one sample; if the random β = 0 student reaches no OBSERVE/FINAL state, the check falls back to a β = 1
  twin (as the CPU test does) — the positive control must be non-zero either way.
- N2 deviation: the driver makes no direct student call (every student call is inside the two requesters), so the
  "≥ 3 call sites" assertion becomes "exactly the known set of call sites" ({`dagger.ImitationRequester.__call__`,
  `dagger_batched.BatchedImitationRequester.__call__`}) — a new call site anywhere in the scanned files fails until it
  is reviewed. Calls of `deterministic_action` / `latent_mu` in the driver are scanned with rule (b).
- Determinism: TF32 off (asserted every batch), cuDNN deterministic, benchmark off, `CUBLAS_WORKSPACE_CONFIG=:4096:8`,
  `torch.use_deterministic_algorithms(True, warn_only=True)` (warn-only, because the bench uses scatter/index_put
  kernels; the S1 repeat gate decides reproducibility).

### 12.4 Rule D2 (T vs T0), fixed before S2

On the DEV-eval set, per density, paired by gid: Δ = success(T0) − success(T). **T0 becomes the labelling teacher iff
|Δ| ≤ 5 pp and the exact McNemar p ≥ 0.05 at both densities**; otherwise T. The choice is recorded in
`RUN/D2.json` before S1-data. The DEV-eval label probe used for BC is the one recorded with the chosen teacher's arm.
Retention in §8.4 stays relative to T; S vs T0 is reported.

### 12.5 RAM buffer (D4)

Capacity C = min(2.2 M, 1.6 M, ⌊(MemAvailable − 12 GiB) / 4,570 B⌋) measured at the start of the training process
(6 GiB stays available, about 6 GiB is the process and prefetch-worker headroom), recorded in `bc.json`. With
≈ 19–20 GB available C ≈ 1.6 M samples (7.3 GB). The aggregate at 8 iterations is about 2.15 M, so **FIFO eviction of
the oldest samples (iteration 0 first) is allowed** once C is reached; evicted counts per iteration are recorded.
Watchdog (every 5 s, in the driver): abort if MemAvailable < 3 GiB, RSS > 15 GiB, free disk < 2 GB, or whole-GPU
memory (nvidia-smi) > 7.0 GB. Preflight requires ≥ 14 GiB available.

### 12.6 Processes and recovery

- S2 (eval T, eval T0) are separate processes before the training process.
- One training process runs S1-data → S3 BC → G-BC → (G-BC pass) S4 eval S-BC → S5 DAgger → S6 (filter ON, then OFF),
  options `--then-eval --then-dagger --then-final` (the draft's alternative to the 40-min replay). Every stage writes its
  JSON and checkpoint (`open(..., "xb")`) before the next starts.
- Recovery after a crash: `dagger --resume RUN` replays the recorded collections (iteration 0 with β = 1, then each
  iteration with its saved pre-iteration student) and aborts on the first batch whose sample digest differs.
- The DEV-eval label probe: recorded in S2 with record stride 20 (≈ 20 k samples, ≤ 200 MB shard), for T and for T0.
- BC controls (shuffled labels, ¼ and ½ data) use the same `BCConfig` and step count as the main fit.
- G-BC per-mode baseline: the mode's own constant (mean label of that mode on the training split) evaluated on the
  validation samples of that mode; the global constant is reported too. Per-density baseline likewise.
- DAgger refit: train split = all aggregate samples whose episode hash is not in the 20 % validation split (same hash
  rule as BC), 8,000 steps per iteration from the previous weights; normalisation frozen from BC.
- Iteration 1 (β = 0.5) also applies the §8.3 unsafe-student limits (CRASH > 10 % or TARGET_COLLISION > 5 % at a
  density) to the mixed rollout. Checkpoint selection (§3.5) considers β = 0 iterations only; if DAgger stops before
  any β = 0 iteration, S6 is not run and the stage reports DAGGER_STOPPED_EARLY.

### 12.7 TensorBoard (user request)

The driver writes `torch.utils.tensorboard.SummaryWriter` events (flush ≤ 20 s) under
`~/motar_tmp/vnext_student_20261205/tb/<run>/<stage>` (`calib`, `eval_T`, `eval_T0`, `bc`, `bc_ctrl_*`, `eval_SBC`,
`dagger`, `eval_S`, `eval_SOFF`): BC train loss, val MSE (total, per density, per mode SEARCH/OBSERVE/FINAL), constant
and shuffled baselines as reference lines, learning rate, collection throughput (env-steps/s), buffer size, GPU and
host memory; per DAgger iteration β, on-policy MSE, success / CRASH / TARGET_COLLISION per density and intervention
share; eval summaries. TensorBoard is a view only; the JSON records are the evidence.

### 12.8 Machine rules for every GPU invocation

≤ 4 compute processes on the GPU; launch only if ≤ 3 processes and ≤ 5.2 GB used (checked right before the start);
whole-GPU ≤ 7.0 GB; `taskset -c 0-3,6-11` (never cores 4/5); `nice -n 10`; `ulimit -v`; `timeout -k`; kernel fault
counts (MCE / segfault / GP) before and after; PID and log verified right after launch; the pinned detached worktree
`~/motar_tmp/vnext_student_20261205/pin_<sha8>` is the only import root (checked: `motar_vnext` and `aerial_gym` resolve
inside it). Disk ≥ 2 GB free; no dataset shards except the two probe shards.

### 12.9 Commands (replace §11)

```bash
W=~/motar_tmp/vnext_student_20261205; PIN=$W/pin_<sha8>; RUN=$W/run_T1; export PIN RUN
$W/gpu.sh <tag> <subcommand> ...        # launcher: env, import check, caps, kernel counts, taskset, timeout
gpu.sh preflight preflight --out $RUN
gpu.sh calib     calib --out $RUN --seed 7001 --n 64 --steps 150 --repeat 2 --neg-seed 7003
gpu.sh eval_T    eval --out $RUN/eval_T  --policy teacher  --seeds 7001:20,7002:205 --n 512 --record-probe
gpu.sh eval_T0   eval --out $RUN/eval_T0 --policy teacher0 --seeds 7001:20,7002:205 --n 512 --record-probe
python tools/vnext_student_imitation.py decide-teacher --run $RUN          # rule §12.4 -> RUN/D2.json
gpu.sh train     train --out $RUN --seeds 2101:20,2102:205,2103:20,2104:205 --n 512 --stride 2 \
                 --steps 20000 --batch 1024 --eval-every 500 --controls shuffled,quarter,half \
                 --then-eval --then-dagger --iters 8 --refit-steps 8000 \
                 --curriculum "1:20,20;2:20,205;3:20,205;4:205,205;5-8:20,205" --seed-base 2200 --then-final
python tools/vnext_student_imitation.py report --run $RUN                  # -> RUN/REPORT.json
```
