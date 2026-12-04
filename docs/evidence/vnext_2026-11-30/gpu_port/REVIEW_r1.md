# Review r1: MOTAR vNext GPU port (`vnext/gpu-port`, diff 0460b542..fd16f128)

- Reviewer: Claude Opus 5.5 (subagent), fresh context, read-only. I wrote only to this directory.
- Date: 2026-12-04. Usage state: USAGE_UNKNOWN (no provider-visible signal).
- Scope: `motar_vnext/rng.py`, `gpu_port.py`, `bench_batched.py`, `imitation/dagger_batched.py`,
  `tests/test_vnext_gpu_port.py`, PLAN.md sections 4/4a/4b, `checks/*`, `level_b/*`, AGENTS.md, D-2026-12-04-6.
- What I ran (CPU only, `CUDA_VISIBLE_DEVICES=""`, one core, nice 10):
  1. The unit-test file once: 7/7 OK in 15 s (`unittest_r1.log`).
  2. `checks/level_b.py compare` on two existing CUDA outputs, good r1 against known-bad bad2
     (`reviewer_cudaR1_vs_cudaBAD2.json`; this only loads two 0.7 MB files).
  3. Loaded `checks/pvn_pin.pt` and `pvn_new.pt`: all five decision tensors are identical (N=4, 100 steps).
- Level B status at review time: no `LEVEL_B_RESULT*.json`. The two CPU reference runs (`cpu_teacher_a/b`, pin
  2fce4e97) were still running. The CUDA good run (`cuda_teacher_r1.pt`) and the known-bad run
  (`cuda_teacher_bad2.pt`) are complete, with kernel faults 0. I reviewed the harness, not a Level B result.

## Overall verdict: FAIL (adoption gate not met for the reviewed head fd16f128)

- I found no value-identity defect in the CPU-path equivalence claims. LocalMap, OccluderMap2D, CVTrack,
  slab_distance, the GT-occupancy certificate, the command layer and the legacy draw order are all correct as
  claimed. Details under Q1.
- One P1 blocks adoption: the equivalence evidence does not cover the code that training would use.
  - Level A ran at 90faef1f.
  - Level B runs at 2fce4e97, where scenes were still generated on each device.
  - The head fd16f128 is covered only by small unit tests and a CPU pin-versus-new check.
- Five P2 must be fixed before training use:
  - The "independent of N / env_offset" property does not hold. Three batch couplings remain.
  - The Level B harness has limited power.
  - The counter-only components have no direct tests against the originals.
  - There is no measured sync count after the patch.
  - The known-bad control does not separate from device noise at the B3 level.

## Findings

### P1 (blocks adoption)

**P1-1: the evidence chain is pinned to older commits, and Level B at its pin does not compare identical scenes.**

- Which commit each piece of evidence covers:
  - `checks/level_a_r3.sha256` gives gpu_port fc4fedf7 and bench_batched 7b57e410, which is 90faef1f.
  - `level_b/run_*.sh` run with `PYTHONPATH=level_b/pin_2fce4e97` (gpu_port 67e518a5, bench_batched 43105d89).
  - The head fd16f128 has gpu_port f10cc1ec and bench_batched dbcaefd5.
- Two changes in fd16f128 are not covered:
  - At 2fce4e97, the counter scene (bars, target placement with `raycast_ew`, cos/sin of the candidates, and the
    dynamic-obstacle room test) was computed on the run device (`git diff 2fce4e97 fd16f128 -- bench_batched.py`,
    removed block).
  - fd16f128 moved this to the CPU (`prepare_counter_scene`, bench_batched.py:200-244) precisely so that scenes are
    identical. Until then, CPU and CUDA target placements can differ through ulp-level cos/sin and grazing-ray `occl`
    flips. The tape is then planned from different starts.
  - Level B therefore tests a pair of runs whose scenes were not verified identical. D-2026-12-04-6 requires
    "identical scenes".
  - fd16f128 also changed the ray march to int32 (`gpu_port.py:96-109`). On CUDA this is covered by nothing.
  - `pin_vs_new.py` checks the CPU only (I confirmed its decisions are identical; there is no log file).
- `checks/level_b.py compare` does not verify scene identity (no per-env scene hash, no comparison of target
  start, tape or bars). It also does not check that the two metas match (seed, N, steps, source pin).
- Fix:
  1. Freeze the commit that training will use.
  2. Rerun Level A at that commit, at the PLAN scale (r6_teacher 600 steps, at least two seeds).
  3. Rerun Level B at that commit: CPU reference, CPU repeat, CUDA, and CUDA with `bad_control`.
  4. Add a scene-identity gate to `compare`: a sha256 per env of `scene.bar_xy/bar_r/bar_h`, the target start,
     tape P/V/fail, `tau_v`, `k_delay` and `range_scale`, stored by `run` and required to be equal.
  5. Record the source sha256 in the result meta and assert it in `compare`.

### P2 (fix before training use)

**P2-1: per-env episodes still depend on the batch composition (N / env_offset). The design claim is false.**

The claim appears in rng.py:9, bench_batched.py:8-10 and the WORKLOG draft. Three couplings remain.

- (a) The support radius is the batch maximum.
  - `t_sup = MT.xy_support_from_half(scene.target_half.amax(0).tolist())` (bench_batched.py:225).
  - With `target_quad=True` (the default, bench.py:141), each env draws its own width in [.165, .222], so
    t_sup ranges over [0.117, 0.158] m depending on which envs share the batch.
  - t_sup feeds three things:
    - the route-start room test and `in_box` in `_place_target_u` (:95-105);
    - the dynamic-obstacle `target_extent` (:178);
    - the route planner support in `target_tape` (:239). This changes routes.
  - It is inherited from bench.run_batch (bench.py:438), but the counter mode claims independence.
- (b) The dynamic-obstacle retry index is shared.
  - `_place_dynobs` (bench_batched.py:179-194) evaluates the route-room test only when no env in the batch fails
    the cheap test (`if moving and not bool(bad.any())`, :183).
  - A failing env receives `proposal_u(attempt)` with the GLOBAL attempt index.
  - So the attempt at which env g is re-drawn, and the numbers it gets, depend on the other envs.
- (c) The tape retry re-runs route extension for every other env in the chunk.
  - In `_tape_chunk` (:127-136), after a `RuntimeError` it calls `mt.step(cfg.dt, alive)` again.
  - `GTRouteTarget.step` re-runs `_extend_routes(mov)` for all moving envs (moving_target.py:1099, 953-981).
  - An env whose lookahead was short but not urgent gets an extra set of relaxed attempts at that step, with extra
    draws from its own generator.
  - Its route then depends on whether another env in the same chunk failed at the same step. Chunk composition
    depends on N and on `tape_workers`.
- Evidence on record:
  - The only end-to-end N-independence log, `checks/n_indep_r1.log`, is `"PASS": false` (`t_first_det` differs).
    It has no rerun and no explanation. Under the current code, `t_first_det` cannot differ when the recorded
    `det_valid` decisions are identical, so the log predates the code it is cited for.
  - The unit test `test_counter_env_independent_of_batch` covers 12 steps, N=3 versus 1, and omits `t_first_det`.
    It cannot see (a) to (c), which act through placement and routes later in the episode.
- Fix:
  - For (a), use a constant support from the config (the upper bound of the width range, `xy_support_from_half`
    of (.111, .111, .01776)), or a per-env support.
  - For (b), give each env its own attempt counter and run the room test per env as soon as that env passes the
    cheap test.
  - For (c), compute the tape per env (chunks of one env; the pool already exists), or snapshot and restore the
    per-env generator states and route buffers before the retry.
  - Then rerun `n_indep.py` with N=64 against subsets and offsets for 600 steps on all result fields, including
    `target_records`, and keep the log.
  - Until then, document counter-mode N-independence as INCOMPLETE.

**P2-2: Level B (criteria 4a/4b) has low power, and B1 mainly measures chaos.**

- My diagnostic, CUDA good r1 against CUDA known-bad bad2 (same pin, same scenes):
  - B1 = 0.483 and B2 = 0.828, so FAIL.
  - B3 passed every class. At N = 64 the Wilson half-width is about 0.12 for the common classes.
  - B4 is trivially met (29 non-timeout outcomes).
  - The first divergence median is step 151; 53 of 64 envs diverge.
- So the known-bad control is caught only by B1 and B2.
  - Both measure closed-loop divergence, which ulp-level CPU/CUDA differences (sin, cos, atan2, sqrt, fp32 GEMM
    order in `camera_pose_O`) can also trigger.
  - Whether the control is meaningful depends on the CPU-versus-CUDA baseline, which does not exist yet. If device
    noise also gives B2 of about 0.83, the harness cannot tell a wrong port from a correct one.
- Structural limits:
  1. Level B compares the same new code on two devices. It cannot detect a port error common to both devices
     (raycast_ew, emulate_noise, the certificate teacher, the tape, mask merging).
  2. B1 counts every step after the first divergence, including chance agreement. The "every divergence
     margin-explained" requirement of the section 4 draft was dropped in 4a (first divergence is only recorded).
  3. There is no CUDA-versus-CUDA repeat control. CUDA run-to-run determinism is not shown. The positive control is
     CPU versus CPU only.
  4. There is no scene-identity gate (P1-1).
- Fix, as a dated amendment made before the CPU reference result is read. It must not re-gate after the result.
  - Add a CUDA repeat control (it must give B1 = 1.0).
  - Add a scene-identity gate.
  - Gate a per-env first-divergence analysis. At each env's first disagreeing step, record the decision margins:
    the R6 candidate gain gap, the mode-threshold distances, and |dv|. Require every first divergence to sit at a
    margin of at most 1e-4 (the original section 4 criterion).
  - Optionally add a state-injection one-step check: load the CPU state at step k into the CUDA run and compare the
    step-k decision. This measures per-step agreement without amplification.
  - Report B1 restricted to steps before each env's first divergence.

**P2-3: the counter-only components have no direct test against their originals, and two claims are unsupported.**

- `raycast_ew` (gpu_port.py:146-226) and `scene.raycast`:
  - The arithmetic matches by reading (oc and c hoisted out of the loop, and `b` at :178 written out).
  - The docstring claim "same arithmetic order per element" does not make it bit-identical. On the CPU,
    `einsum("npi,nki->npk")` is a batched GEMM whose 2-term dot product may be fused or accumulated differently.
  - Level A uses `S.raycast` in legacy mode, so `raycast_ew` is never compared with `S.raycast`.
- `emulate_noise` (:252-336):
  - The docstring says "it reproduces emulate() exactly (test)". There is no such test in
    `tests/test_vnext_gpu_port.py`.
  - I compared it with detector_emulator.py:116-208 line for line and the body is identical, but the claimed test
    is missing.
- The mixed-mask path (`mask_hint=None`, gpu_port.py:437-477, used by DAgger at 0 < beta < 1):
  - It is not exercised by Level A (the teacher uses 'all') or by the unit tests.
- `BatchedRouteTarget` and `target_tape` against `GTRouteTarget`: no test. For example, N=1 with the same per-env
  generator injected should give an identical trajectory.
- Fix:
  - Add a `raycast_ew` versus `S.raycast` test: equal kinds and bar ids, ranges within 1 ulp relative, on random
    scenes including grazing rays.
  - Add `emulate_noise` versus `emulate`, feeding the legacy draws taken from the same generator order.
  - Add `BatchedPipeline._command` versus `VNextPipeline._command` with a random partial `teacher_mask`, an all-True
    mask, an all-False mask, and a tensor `allow_latch` that is all False.
  - Add a tape-versus-`GTRouteTarget` test for one env.
  - Correct the gpu_port.py header claim "Each replacement computes the same values as the original" for
    `raycast_ew`: equal up to ulp.

**P2-4: the "no per-step host sync" claim is unmeasured after the patch, and the DAgger recorder adds per-step
syncs.**

- PLAN.md cites "about 95 per step before this patch" (gpu_port.py:675).
- `step0/sync_debug.py` exists, but no log of its post-patch count does.
- What I found by reading (the list is under Q2):
  - The bench loop is sync-free except the sync block.
  - `torch.bincount` on CUDA reads `min()` and `max()` back to the host. So `BatchedImitationRequester.after_command`
    syncs about 4 times per step (dagger_batched.py:109, :111). This contradicts the docstring at :6 and :121.
- Fix:
  - Replace bincount with `one_hot(...).mul(keep).sum(0)` into fixed-size counters, or `scatter_add_`.
  - Run `sync_debug.py` for bench_batched (teacher) and for `collect_batched` (beta = 0.5 with a student), and
    record the count per step as evidence.

**P2-5: the known-bad control is gated at the B-level only and its result is pending.**

- PLAN 4a requires the known-bad control to FAIL against the CPU reference "at the same N".
- The pinned compare script `level_b/pin_2fce4e97/level_b.py:56` uses `OUTCOME_NAMES.index("TIMEOUT")`. The names
  are lowercase (outcome_reward.py:42), so the pinned compare raises ValueError. Only the edited
  `checks/level_b.py` works.
- That is acceptable only if the edit is recorded as a harness fix made before any result.
- Fix:
  - Record the compare-script edit and its time in PLAN 4b.
  - Run the known-bad comparison against the CPU reference with the fixed script.
  - Also report the CUDA-good versus CUDA-bad numbers (my diagnostic above) as the control's separation from
    device noise.

### P3 (minor)

1. `gpu_port.py:96`: the int32 flat index `env * 98304` overflows at N >= 21846, silently.
   - Fix: `assert N * X * Y * Z < 2**31`.
2. `gpu_port.py:782`: `inv_ex` is silent on a singular S, whereas the original raises.
   - S is positive definite while sigma > 0, so this is not reachable today.
   - Fix: OR `info != 0` into a deferred error flag checked at the sync block.
3. `gpu_port.py:437-439`: `mask_hint` is trusted without a check. A requester stating 'all' with a partial mask
   would silently run the teacher filter for student envs. With hint None and a mask that happens to be all True or
   all False, both filters are evaluated (values are equal to the original) and `filter_hook` is called twice.
   - Fix: accumulate a deferred flag `(hint=='all' & ~mask.all()) | (hint=='none' & mask.any())` and check it at
     the sync block.
4. `gpu_port.py:678-708` (`_CachedTorch`): cache keys use `repr(data)`. Every current call site passes Python
   literals or config tuples, so the values are correct today. With numpy 1.23 (the aerialgym env) three latent
   collisions exist:
   - arrays are summarised to 8 significant digits, or elided with `...`;
   - `repr(np.int32(5)) == '5'` collides with a Python int, giving a cached dtype of int32 against int64;
   - tensors inside lists have 4-digit reprs, and the repr itself is a host sync.
   - Fix: cache only nested lists or tuples of Python bool/int/float, and pass anything else through.
5. `rng.py:53-67`: the chained hash state is 32 bits.
   - Different (stream, env) prefixes can collide, making two streams identical. The chance is about 1e-4 per
     stream at N = 1024.
   - Different (env, step) prefixes repeat whole slot vectors (tens of times per stream over 600 steps × 1024
     envs).
   - This is harmless for simulation noise, but should be documented. Optionally carry two 32-bit lanes.
6. `bench_batched.py:156-160`: `target_tape(workers>0)` forks after CUDA is initialised (`gids` and `C` on the
   device at :271-272, before `prepare_counter_scene`). `dagger_cuda.py` uses `tape_workers=4` on CUDA. A deadlocked
   (not dead) child hangs without a timeout.
   - Fix: use the spawn or forkserver context, as `collect_many` already does, or prepare before CUDA is
     initialised.
7. `bench_batched.py:702`: the loop runs up to `sync_every-1` extra steps after the last env ends. Per-env results
   are unaffected (all accumulators are masked by `alive`; I checked each one). However `res["steps"]`,
   `critic_last` and the DAgger `steps` statistic differ from run_batch.
   - Fix: disclose this in the module docstring.
8. `bench_batched.py:266`: `disable_tf32()` changes global flags and never restores them. The assert runs once at
   start, so TF32 re-enabled later (rl_games, or a student constructed lazily) is not caught.
   - Fix: restore the flags at exit and re-assert in the sync block.
9. `bench_batched.py:326`: on the CPU `prep["scene"].to("cpu")` aliases the prepared tensors. The in-place dynamic
   obstacle writes at :452 and :627 mutate `prep`. This is benign today (overwritten before use), but reusing a
   `prepared` dict is a hazard.
   - Fix: clone.
10. `dagger_batched.py:72`: the student receives `obs.detach()` without a clone (the original uses
    `.detach().clone()`, dagger.py:109), and `obs` is staged for the buffer. A student that normalises in place
    would corrupt the recorded observations.
    - Fix: clone.
11. `dagger_batched.py:114`: `((a_s - actions)**2 * m)` turns NaN or inf from a non-kept env into a NaN
    `sq_err_sum`, which disables the StopRule plateau. The original indexes with `[m]` first.
    - Fix: use `torch.where(m[:, None], ..., 0)`.
12. `dagger_batched.py:103, 127-132`: about N × flush_every × 3.1k floats are staged on the GPU (317 MB at N = 512),
    and `torch.stack` doubles that at flush time. attempt1 already hit an OOM with other GPU tenants.
    - Fix: copy each step's kept rows to pinned CPU memory with `non_blocking=True`, or flush more often.
13. `dagger_batched.py:208-226`: `DeviceBCTrainer.evaluate` lacks `mse_axis` (bc.py:61), but
    `tools/vnext_bc_bench_validate.py:123` reads it. There is also a smaller issue: `StudentPolicy` with
    `deterministic=False` draws CPU noise (student.py:167) and fails on CUDA.
14. The `checks/level_b.py` field `cmd_absdiff_max_over_agreeing_mode_reason` is computed over all steps where both
    envs are alive, not over steps where mode and reason agree. The name is misleading (it reports 3.14 in my
    diagnostic).
15. Process: the Level B CUDA runs shared the GPU with three other Python GPU processes (the `pre:` lines in
    `cuda_teacher_*.log`; `wait_and_run_bad.sh` admits up to three). D-2026-12-04-6 keeps "one GPU job at a time
    unless a plan says otherwise".
    - Results are deterministic, but attempt1 died of an OOM.
    - Fix: state co-tenancy in the plan, or wait for an idle GPU.
16. `route_fail='exclude'` removes route-failure episodes. Rates computed from such runs are conditional on route
    success (1 of 64 in Level B). Any evaluation use must report the excluded count; collect does report it.

## Answers to the review questions

### Q1 Value identity

| Item | Verdict | Evidence |
|---|---|---|
| `SyncFreeLocalMap.recentre` | PASS | gpu_port.py:53-72 against local_map.py:93-115. With no env moved, `stale` is all False and `new == origin` for initialised envs, so the result equals the early return. |
| `SyncFreeLocalMap.integrate` | PASS (N ≤ 21845) | :74-125. The per-component float expressions equal `world_index(origin + dirs*s)`. `env*XYZ + (bx*Y+by)*Z + iz` equals `_flat` algebraically. Only `count>0` is read, so the boolean `index_fill_` is order-independent. Masked elements go to a dummy slot. Evidence: unit test (I reran it, OK) and Level A at 90faef1f. The int32 version is covered by `pin_vs_new` on the CPU only. |
| `SyncFreeOccluderMap2D.update` / `los_blocked` | PASS | :129-139. Rebinding `self.occ` instead of writing in place is safe: every reader takes `pipe.occl` at call time, and I found no stored alias. `los_blocked` changes only the chunk size (belief.py:352-360 documents that the chunk is value-neutral). |
| `SyncFreeCVTrack.correct` | PASS | :762-792 against belief.py:245-288. The only changes are H on the device and `inv_ex` in place of `inv` (the same LU path; `inv` = `inv_ex` + check). S ≥ sig²I with sig > 0. The silent singular case is P3-2. |
| `raycast_ew` against `scene.raycast` | LIMITED_VALIDITY | The formula is the same. It is not proven bit-equal on the CPU (einsum is a GEMM) and no test exists (P2-3). |
| `emulate_noise` against `emulate` | PASS by reading; claimed test missing | The body after the five draws is identical line for line (:256-336 against detector_emulator.py:126-208). See P2-3. |
| `_command`: STOP-HOLD latch always evaluated | PASS | `stop_hold` writes only `self.latched` (planner_a.py:487-525). With every `latch_enabled` False, `latched &= False` gives zeros and `where` keeps `v_des` and the yaw rate. This is identical to the original else branch (pipeline.py:473-484). The only difference is a ValueError for an invalid `latch_frame` config. |
| `_command`: teacher_mask with `mask_hint` | PASS (when the hint is correct) | 'all' equals the original `all()` branch; 'none' equals the original none branch. With None, R6 info holds only tensors and the same key set (safety_filter.py:556-559), so with an all-True or all-False mask the merge gives the same values. The differences are `filter_hook` call counts and an unchecked hint (P3-3). |
| `slab_distance_nosync` | PASS | gpu_port.py:714-756 against safety_filter.py:423-461: the same values in int32, with offsets built on the CPU. Unit test with positive and negative controls. |
| `gt_window_occupancy_cert` | PASS | The certificate is sound: every cell box lies in the window box, and the 1 mm margin is far larger than float32 coordinate error (about 3e-6 m). The fp16 `bmm` sums integers ≤ 64 < 2048 exactly, even with fp16 reduction. Overflow raises at the sync block. Unit test and `occ_cert.py`; the latter has no log. |
| `_CachedTorch` (clone, as_tensor dtype) | PASS for current call sites | `tensor` and `as_tensor` return clones. The scalar path keeps the CPU dtype rule (`as_tensor` then `.item()` then `full`), which is value-exact. The repr-key hazards are P3-4. |
| Legacy draw order | PASS | g / g_real / g_depth / g_det / g_ego and g_tgt are used in the same order as bench.py:333-497 (bench_batched.py:291-319, 355-356, 374, 465-503). Level A is byte-equal on every field (`level_a_r1..r3.log`). |

### Q2 Host syncs in the counter-mode CUDA loop

These are found by reading only; there is no post-patch measurement (P2-4).

- Bench, every `sync_every` steps (bench_batched.py:702-710):
  - `bool(teacher.overflow.any())`, with the teacher;
  - `bool(route_fail_alive.any())`, plus `nonzero().tolist()` only when it raises;
  - `bool(alive.any())`.
- Bench, outside the loop: `torch.cuda.synchronize` at start and end, and the `.cpu()` of the results and
  decisions.
- DAgger recorder, every step:
  - two `torch.bincount` calls on CUDA, each reading min and max back to the host (dagger_batched.py:109, :111);
  - plus whatever the rl_games student forward does (not audited).
- DAgger recorder, every `flush_every` steps:
  - about 10 D2H copies (`keep`, then each `col()`, `episode.cpu()`, `gids.cpu()`);
  - `RingBuffer.add` checks `isfinite` (CPU tensors).
- Collection end: `bool(overflow.any())` and `summary()` scalars.
- Not syncs, checked:
  - `one_hot` with `num_classes` given on CUDA;
  - `cmd_hist[ar, k_delay]` advanced indexing;
  - `repeat_interleave` with an int repeat;
  - `topk`;
  - `inv_ex`;
  - the CounterRNG Python-int words;
  - the proxied `torch.tensor` constants (cached clones);
  - the cached `R_B_C`;
  - `_corners` cached per device.

### Q3 RNG

PASS, with P3-5.

- Integer arithmetic: `_mul32` (rng.py:36-39) keeps every product below 2^48, so there is no int64 overflow. It is
  exact modulo 2^32, and the Python-int path and the tensor path are the same function.
- Uniforms are the top 24 bits over 2^24, exact in float32 and identical on every device.
- Normals use log, sqrt and cos, so device differences are ulp-level (disclosed). The tail is truncated at about
  5.9 sigma.
- `randint` modulo bias is range/2^32.
- Values depend only on (seed, stream, gid, step, slot), not on N or `env_offset` (unit test).
- Scene independence of N is a separate matter and does not hold (P2-1).

### Q4 Deliberate semantic changes in counter mode

The precomputed tape, the per-env generators and the deferred raise are disclosed (bench_batched.py:8-16).
`route_fail='exclude'` is disclosed in PLAN 4b and the code comment at :444. Two changes are not explicit:

- The target keeps moving after its env ends (the original freezes it through `mov = active & alive`,
  moving_target.py:1098).
- The `steps` and `critic_last` differences (P3-7).

None of them changes a recorded per-env value while the env is alive:

- The target never reads the vehicle.
- An excluded env ends at the start of its failing step, while P[k] is still valid.
- The extra steps after all envs end are fully masked.

The exceptions are the batch couplings of P2-1 (tape retry, support, dynamic-obstacle retry). These can change an
alive env's target route or scene depending on its batch.

### Q5 Equivalence harness

- Level A: PASS (non-vacuous).
  - It is byte-equal on every result field, with success outcomes (code 3) present: r6_teacher seed 7, 554 steps.
  - The negative control (another seed) differs in the unit test.
  - Limits:
    - N = 4, and the run is at 90faef1f.
    - The legacy path bypasses `raycast_ew`, `emulate_noise`, the certificate teacher, the CounterRNG, the tape,
      the hint=None merge, `_CachedTorch` and `slab_distance_nosync`.
    - Drift and jumps are off by default.
- Level B: LIMITED_VALIDITY (P1-1, P2-2, P2-5).
  - Alignment by step and env index is correct.
  - NaN in `cmd` counts as disagreement (conservative).
  - The class coding (`OUTCOME_NAMES` index = code, plus running -1 and route_fail -2) is correct.
  - Missing: scene identity, a meta match, and a CUDA repeat.
  - B3 cannot discriminate at N = 64: the known-bad control passes it.
  - Whether `bad_control='hard_r'` is meaningful depends on the CPU-versus-CUDA baseline. Against CUDA-good it
    shows B1 = 0.48 and B2 = 0.83.

### Q6 DAgger and BC

PASS, with P3-10, P3-11 and P2-4 (bincount).

- `keep` is the alive mask taken before termination. Route-excluded envs are already removed.
- The override bits and weights are identical to dagger.py:136-145.
- Beta mixing is a per (seed, gid, step) uniform below beta, with the hint consistent with `exec_t`.
- GT isolation holds: the student receives only `pack_actor(out.actor)` (dagger_batched.py:67, 72). `sim`, `tout`
  and `pipe` are never passed to it.
- Flush alignment holds:
  - `keep.nonzero(as_tuple=True)` gives a step-major (kk, ee) order, the same order as the original;
  - `obs`, `action`, `mode`, `priv`, `override`, `exec_t`, `weight` and `student_action` all come from
    `stack[kk, ee]`;
  - `step` comes from `steps[kk]`;
  - `episode` and `env` come from `gids[ee]`.
  - There is no misalignment.
- Disclosed differences:
  - `env` is the global id;
  - `episode` is seed·1e6 + gid;
  - the on-policy squared-error accumulator is float64 (so it is not bit-equal to dagger.py's float32 sum).
- BC on the device follows `bc.train`: same loss, margin, clipping and history structure. `mse_axis` is missing
  (P3-13).

### Q7 Other risks to trusting GPU results

- TF32 is off for matmul and cuDNN and asserted at start (P3-8). The fp16 `bmm` in the certificate is exact.
- CUDA run-to-run determinism is untested (no CUDA repeat control).
  - Most kernels used here are deterministic or idempotent: `index_fill_` with True, `bincount` with integer-valued
    double weights, `topk`, `max_pool3d` forward.
  - `cudnn.benchmark` and `cudnn.deterministic` are not set for the student CNN, so DAgger at beta < 1 may not be
    reproducible.
- Memory:
  - The element budgets are independent of N: about 0.8 GB for the raycast chunk, about 0.67 GB for LOS at 2^24
    samples, about 0.3 GB for slab.
  - The measured peak is 1.0 GB at N = 64; the WORKLOG reports 6.6 MB per env at N ≥ 256.
  - DAgger staging adds about 0.3 to 0.6 GB at N = 512 (P3-12).
  - With GPU co-tenants, OOM already occurred (attempt1).

## Files in this directory

- `REVIEW_r1.md`: this report.
- `unittest_r1.log`: 7 tests OK.
- `reviewer_cudaR1_vs_cudaBAD2.json`: diagnostic compare of CUDA-good against CUDA-known-bad. This is not a Level B
  criterion run.
