# Review r2: MOTAR vNext GPU port (`vnext/gpu-port`, fixes fd16f128..e68ff592, full diff 0460b542..e68ff592)

- Reviewer: Claude Opus 5.5 (subagent), fresh context, read-only. I wrote only to this directory.
- Date: 2026-12-04. Usage state: USAGE_UNKNOWN (no provider-visible signal).
- Scope:
  - code: `git diff fd16f128..e68ff592` (53f112e0, e68ff592), re-checked against 0460b542..e68ff592 where the fixes
    interact;
  - plan: PLAN.md sections 4, 4a-4e, with their timing;
  - evidence: `level_b/` (pins, launchers, logs, `.pt` files, compares, attempts), `checks/`, and the worktree
    evidence folder `docs/evidence/vnext_2026-11-30/gpu_port/`;
  - rules: AGENTS.md (verdict, non-vacuity, one-GPU-job, amendment rules) and D-2026-12-04-6.
- What I ran. Everything ran on the CPU with `CUDA_VISIBLE_DEVICES=""`, one thread, `taskset -c 6`, `nice 10`. Other
  agents' GPU and CPU jobs were active (yaw runners and unittest suites), so I kept to light probes. Scripts are in
  `probes/`.
  1. The unit-test file once (`unittest_r2.log`): 11/11 OK in 29 s, run as `python -m unittest test_vnext_gpu_port`
     from `tests/`.
  2. `indep_n8.py`: per-env scene independence of `prepare_counter_scene`, N=8 against each env alone, seeds 7 and
     101, run on git archives of fd16f128 and e68ff592.
  3. `indep2.py`: the same comparison with the unit test's own setup (N=2 against env 1 alone, seed 7), on both
     commits.
  4. `mixprobe.py`: `bench.run_batch` (reference CPU) for 10 steps with an all-teacher, an all-student and the unit
     test's alternating mask.
  5. `cmp_pt.py`, `ret.py`, `recomp.py`, `thr.py`: these only load existing `.pt` files and recompute.
     - Level B B1 and B2.
     - The reproductions from 53f112e0 to e68ff592.
     - Digest equality.
     - CUDA repeat residuals.
     - The prep at 1 and 4 threads.

## Overall verdict: PASS_WITH_LIMITS

This verdict is for the record "port implemented; Level B LIMITED; not adopted for training pending a user
decision". It is not a verdict that the port is fit for training.

- P1-1 from r1 is resolved, and no new P1 was found.
- I checked the Level B verdicts against the 4a/4c criteria and recomputed them from the `.pt` files.
  - Main comparison: LIMITED. Known-bad control: FAIL. Positive and repeat controls: PASS.
  - The 53f112e0 B0 FAIL and the invalid stale comparison are kept, not upgraded.
- Four P2 must be fixed before any training use:
  - P2-A: the test of the mixed teacher-mask (DAgger beta < 1) path is vacuous.
  - P2-B: CUDA runs are not bit-reproducible. A float `scatter_add_` in the belief causes this. It is not recorded.
  - P2-C: the sync count is still not measured.
  - P2-D: the CPU-versus-CUDA difference in DAgger observations is not characterised.
- About fifteen P3 cover disclosure, labelling and robustness.

## Answers

### Q1: are the round-1 findings resolved?

| r1 finding | Verdict | Evidence |
|---|---|---|
| P1-1 evidence at the head; identical scenes | PASS | See "Q1 detail: P1-1" below the table. |
| P2-1 per-env independence | PASS (fix effective); in-suite test LIMITED_VALIDITY | See "Q1 detail: P2-1" below the table. |
| P2-2 harness power | LIMITED_VALIDITY | Added: B0, the CUDA repeat control (r1 against r2: B1 = B2 = 1.0), a known-bad control gated against the CPU reference, and first-divergence quartiles. The "margin-explained" gate is not implemented; 4c records its absence. The harness still cannot tell chaos from a subtle port error: known-bad B2 = 0.8125 against the correct port's 0.906, with the bar at 0.90. This is why the result is LIMITED. |
| P2-3 direct tests | PARTIAL | See "Q1 detail: P2-3" below the table. |
| P2-4 sync claim | PARTIAL | `bincount` is replaced by `scatter_add_` (dagger_batched.py:109-111, integer; PASS by reading). There is still no post-patch sync count: `step0/sync_debug.py` exists, but no log exists, and the evidence JSON has no entry. That part is NOT_TESTED (P2-C). |
| P2-5 known-bad and compare script | PASS | See "Q1 detail: P2-5" below the table. |

**Q1 detail: P1-1.**

- Level B CPU a, CUDA r3 and CUDA bad2 ran from `level_b/pin_e68ff592`. The launchers assert the import path
  (`run_*_e68ff592.sh:6`).
- I checked the pin against `git show e68ff592:` for bench_batched (4e037be4), gpu_port (f10cc1ec), rng, dagger_batched
  and bench: all identical. The pinned `level_b.py` equals `checks/level_b.py` (58c04b43).
- The int32 ray march of fd16f128 is now exercised on CUDA.
- Level A ran at 53f112e0. That is valid for e68ff592: `git diff 53f112e0 e68ff592` touches only the counter branch
  and `"scene_digest": None if legacy`.
- Scenes are identical (verified):
  - All CPU and CUDA runs at e68ff592, and the 53f112e0 CUDA runs, have 64 of 64 per-env digests equal.
  - Fresh preparations at 1 and 4 threads are equal on every field except `plan_wall_s` (`thr.py`), and their digest
    equals the CUDA digest.
- Residue: the source hash is not in the result meta or asserted in `compare` (r1 fix item 5); see P3-4.

**Q1 detail: P2-1.**

- The fixes:
  - support: `support_bound` (bench_batched.py:218-224);
  - per-env obstacle retries: `_place_dynobs_per_env` (:227-260);
  - one target per env: `_tape_one` (:115-138), with the chunk calling it per env (:141-158).
- My probe `indep_n8.py`, N=8 against each env alone:
  - fd16f128: 6 of 8 envs differ at seed 7 and 4 of 8 at seed 101 (`t_sup` 0.1485 / 0.1570, batch-dependent).
  - e68ff592: 0 of 8 at both seeds.
- `n_indep_53f112e0.log` PASS (N=4 against offset 2, 300 steps).
- The new isolation assert in `test_tape_equals_online_target_and_is_isolated` (tests:239-240) also passes on
  fd16f128: `indep2.py` gives equal = True although `t_sup` is 0.140 against 0.120. It is not a regression test for
  P2-1 (P3-3).

**Q1 detail: P2-3.**

- `test_raycast_ew_equals_raycast`: PASS and non-vacuous. It has a HIT_BAR count > 0 and a negative control. The
  tolerance is stated honestly: 98.3 % within 1e-5 m, max 2.05e-4 m.
- `test_emulate_noise_equals_emulate`: PASS. Five fields are exactly equal, with detections > 0 and a negative
  control.
- `test_tape_equals_online_target`: PASS. The tape equals online stepping and the target moves > 1 m.
- `test_mixed_teacher_mask_path_equals_run_batch`: vacuous (P2-A).
- The gpu_port.py header claim "Each replacement computes the same values as the original" is still uncorrected for
  `raycast_ew` (gpu_port.py:5, :10-11; file unchanged since fd16f128) (P3-8).

**Q1 detail: P2-5.**

- 4c records the compare-script bugs.
- `checks/level_b.py` mtime is 21:18:45, before the first 53f112e0 result at 21:30, and its hash is unchanged in
  `compare_script*.sha256`.
- The known-bad run was compared against the CPU reference.

r1 P3 status:

- Fixed:
  - P3-6: spawn context, bench_batched.py:178;
  - P3-9: scene copy;
  - P3-10: clone, dagger_batched.py:72;
  - P3-11: NaN masking, :113;
  - P3-13a: `mse_axis`, :220.
- Still open (gpu_port.py, rng.py and the module docstrings are unchanged):
  - P3-1: int32 overflow assert;
  - P3-2: `inv_ex` info flag;
  - P3-3: `mask_hint` check;
  - P3-4: `_CachedTorch` keys;
  - P3-5: RNG documentation;
  - P3-7: extra-steps disclosure;
  - P3-8: TF32 re-assert;
  - P3-12: staging memory;
  - P3-13b: StudentPolicy CPU noise;
  - P3-14: misnamed compare field;
  - P3-15: GPU co-tenancy.

### Q2: do the Level B verdicts follow the pre-fixed criteria exactly?

| Item | Verdict | Evidence |
|---|---|---|
| Main, CPU a against CUDA r3 (e68ff592) | PASS (LIMITED applied correctly) | See "Q2 detail: main" below the table. |
| Known-bad, CPU a against CUDA bad2 | PASS (FAIL applied correctly) | B1 0.4712, B2 0.8125 (12 of 64 outcomes differ), B3 passes, B0 passes. FAIL via B2 (and B1). |
| Positive control, CPU a against CPU b | PASS | Run at 53f112e0: B1 = B2 = 1.0, 31,425 compared env-steps, 29 non-timeout outcomes. It transfers to e68ff592 because CPU a at e68ff592 equals CPU a at 53f112e0 on every result and decision field (`cmp_pt.py`). |
| CUDA repeat, r1 against r2 | PASS by its criterion; LIMITED_VALIDITY as a determinism claim | B1 = B2 = 1.0, and r3 also reproduces r1's decisions and outcomes. But `return` and `terms.info` differ between CUDA repeats: ≤ 1.9e-6, in 25 to 28 of 64 envs. CPU a and CPU b are identical (P2-B). |
| B0 scene gate soundness | PASS_WITH_LIMITS | See "Q2 detail: B0" below the table. |
| 53f112e0 B0 FAIL kept | PASS | See "Q2 detail: 53f112e0 and the stale comparison" below the table. |
| Stale 2fce4e97 comparison (4d) | PASS | See "Q2 detail: 53f112e0 and the stale comparison" below the table. |

**Q2 detail: main.**

- Recomputed (`recomp.py`): B1 0.9092 (< 0.98), B2 0.90625 (58 of 64; ≥ 0.90), B3 every class within Wilson, B4
  29 non-timeout outcomes and 31,223 compared env-steps, B0 meta and 64 of 64 digests match.
- Verdict logic at `checks/level_b.py:56-60` matches 4a and 4c.
- Context:
  - The B2 margin is one episode: 7 differing outcomes would give FAIL.
  - 13 of 64 envs diverge, with median first divergence at step 270.
  - Among the 51 envs that never diverge, 0 outcomes differ.

**Q2 detail: B0.**

- What it binds: the CPU-prepared scene (bars, target start and half extents, the tape P/V/fail, yaw0, phase, moving
  obstacles), plus N, steps, seed and behaviour.
- What it caught, so it is non-vacuous: the stale result (no digest) and the 53f112e0 in-place mutation (0 of 64
  equal).
- Limits:
  - It binds neither the source nor `t_sup` (P3-4).
  - It does not bind the per-env parameters drawn on the device in the loop. `range_scale` differs CPU against CUDA by
    1.19e-7 (P3-5).

**Q2 detail: 53f112e0 and the stale comparison.**

- The 53f112e0 B0 FAIL is kept: `run_53f112e0/compare_cpuA_vs_cudaR1.json` and `_knownbad.json` read FAIL, and
  LEVEL_B_RESULT keeps them as recorded.
- The diagnosis in 4e is confirmed:
  - The CPU digests at 53f112e0 (a and b) match none of the 64 CUDA digests.
  - The CUDA digests at 53f112e0 equal the e68ff592 digests and the fresh preparations.
  - The fix changes no decision: CUDA r3 equals r1 on decisions and outcomes, and bad2 equals bad1.
- Qualifier: the e68ff592 LIMITED came from a run made after the 53f112e0 B1-B4 numbers were seen. Only the B0
  instrument changed, and the B1-B4 data are byte-identical. That is acceptable, but the verdict string should carry
  the 4e qualifier (P3-11).
- The stale comparison is archived as `compare_INVALID_*`, with the numbers seen (B1 0.828, B2 0.859) in STATUS.txt
  and 4d. The criteria were not changed.
- Inconsistency (P3-10): 4c (~21:20) says attempt 2 "was stopped before completion". STATUS.txt (21:37) says its
  `cpu_teacher_a.pt` had completed at 21:15:51, before 4c was written. Its result was reportedly not read before
  21:36.

### Q3: new value-identity or semantic issues in the e68ff592 code (digest, copies, prepared path)

- Value identity: PASS.
  - CPU at e68ff592 equals CPU at 53f112e0 on every field.
  - CUDA decisions and outcomes are identical (the only residual is P2-B, which predates this change).
  - The digest is taken before the loop (bench_batched.py:409), from the CPU `prep`, so it is device-independent.
  - The copies at :411-413 are exact `.to(dev, copy=True)` copies.
  - The objects still aliased on the CPU (`dynobs` tensors at :420, the `tape` at :422, phase and yaw0 at :415) are
    never written in the loop:
    - `MovingObstacles.xy` returns a new tensor (realism.py:89-92);
    - the tape is only read (:533, :721-723);
    - yaw is a clone.
  - The new test asserts an unchanged digest after a run with the default 2 moving obstacles. It is non-vacuous for
    this bug, because the first loop step writes `bar_xy`.
- Semantic, P3 only:
  - `target_q` is dropped (:413 passes None). Today this is harmless because the loop overwrites it.
  - With `prepared=`, a `scene_hook` argument is silently ignored.
  - The prepared-path check covers only N, offset, steps and seed (:406-408) (P3-6).
  - From 53f112e0: `_tape_one` turns any `RuntimeError` from `reset` into a route failure at step 0
    (bench_batched.py:125-128) (P3-7).

### Q4: overstatements in the evidence or README

LIMITED_VALIDITY. The numbers that are present match their JSON files; I recomputed util and perf r3 and the Level B
numbers. The wording is too strong in several places:

- README.md:13 says "P1/P2 are fixed in commit 53f112e0". In fact:
  - P2-4's measurement is missing;
  - P2-3's mixed path is vacuous;
  - P2-2's margin gate was dropped.
  The reading guide also omits PLAN 4d and 4e. Line 9 says "4c … before any Level B result was read". The CUDA-side
  2fce4e97 runs and r1's CUDA-good against CUDA-bad diagnostic were known by then; 4c itself says so (P3-10).
- EXPERIMENTS.md (uncommitted) says "Level A byte-exact".
  - The only Level A at the reviewed code, `checks/level_a_53f112e0.log`, reads `"PASS": false` for 2 of 3 cases.
  - The cause is two new metadata keys.
  - `checks/level_a.py` was edited at 21:23:28, while that run was in progress (it ran from 21:19 to 21:39), so
    r6_teacher ran under a different harness from the other two cases. LEVEL_B_RESULT keeps PASS:false with a note,
    which is honest, but the EXPERIMENTS wording is a relabel (P3-1).
- Utilisation, `loop_util_mean` 93.6 / 97.2 %:
  - Reproduced.
  - The metric is nvidia-smi `utilization.gpu` (the share of time a kernel is active), not SM saturation.
  - The window is aligned by sample count, without timestamps. Shifting it by ±20 samples gives 86.4 to 95.6 % at
    N=256.
  - Perf r3 overlapped the CPU Level B reference (4 threads, until 22:28), which the "no other GPU compute process"
    note does not say (P3-12).
- WORKLOG_DRAFT.md is stale and contradicts the JSON:
  - It says "hypothesis … rejected: measured 46-61 % mean"; the loop window gives 84-97 %.
  - It says "(7)" tests; there are 11.
  - "unported bench 154.7 at N=64" is backed by no file under the run directory (P3-13).
- DAgger:
  - LEVEL_B_RESULT names the block `dagger_bc_cuda_53f112e0`. The file is `dagger_cuda_e68ff592.json`. It ran from
    `PYTHONPATH=wt` (no pin, no source hash) because the 53f112e0 pin lacked a yaml.
  - It ran on the GPU at the same time as Level B r3 (P3-14).
  - `obs_exact_share 0.0 / obs_maxabs 1.0` is reported without interpretation (P2-D).
- "CUDA repeat identical" holds only for decisions and outcomes; returns differ (P2-B). The "decisions and outcomes"
  qualifier in LEVEL_B_RESULT is accurate.

### Q5: is "not adopted for training pending a user decision" acceptable?

PASS. It is the only label the plan allows: PLAN §7 says adoption only after Level A and Level B PASS. D-2026-12-04-6
requires the check, with "the decision-level agreement and any residual differences recorded".

The user needs the following to decide, and part of it is missing from the README:

1. What LIMITED means here.
   - Decisions agree 100 % until each env's first divergence.
   - 13 of 64 envs diverge, with median step 270 of 600.
   - Outcomes agree in 58 of 64, one episode above the bar.
   - Every rate is within Wilson.
   - Among the 51 envs that never diverge, outcomes agree in all 51.
2. What the harness can and cannot show.
   - The known-bad port (+5 cm radius) separates clearly on B1 (0.47 against 0.91) and on the number of diverging
     envs (54 against 13).
   - On the gated B2 it separates by only 6 episodes, so a smaller port error could also read LIMITED.
   - The evidence that the port is correct rests on: Level A (legacy path byte-exact), the replacement unit tests,
     per-env N-independence, and the divergence profile.
   - A PASS/FAIL that does not depend on chaos needs a new, preregistered check. Options: the margin-explained
     first-divergence gate, a one-step state-injection agreement test, or more seeds.
3. Residual differences that are not yet recorded:
   - CUDA run-to-run reward non-determinism (P2-B);
   - the DAgger observation differences (P2-D);
   - `range_scale` drawn on the device (P3-5).
4. Untested training paths:
   - the beta < 1 mixed-mask path (P2-A);
   - the sync count (P2-C).
5. Speed. There is no like-for-like CPU baseline in a JSON file (the WORKLOG's 154.7 is unbacked).
   - What the files do support: CUDA N=256 at 566 env-steps/s and N=512 at 600 env-steps/s (teacher, 150 steps,
     perf r3).
   - Level B N=64 for 600 steps: CPU 1,734 s at 4 threads against CUDA 395 s with a GPU co-tenant, wall time
     including setup.

## Findings

### P1

None.

### P2 (fix before any training use)

**P2-A: the test of the mixed teacher-mask path is vacuous, and the DAgger beta < 1 path has no equivalence
check.**

- Location: `tests/test_vnext_gpu_port.py:209-221`, which exercises `gpu_port.BatchedPipeline._command` with
  `mask_hint=None`.
- The test compares `run_batch` with `run_batch_batched(legacy)` over 10 steps, N=2, on result fields only.
- My probe `mixprobe.py` ran the reference `bench.run_batch` with an all-teacher mask, an all-student mask and the
  test's alternating mask. All three give identical result fields.
- So a swapped `torch.where`, or a wrong merge of the R6 `info` dicts, would pass. AGENTS.md requires "Checks must be
  non-vacuous".
- `dagger_cuda` at beta 0.5 measures only throughput.
- Fix:
  - Run with `record=True` and compare per-step `cmd`, `reason` and `mode`.
  - Use a horizon with confirmed tracks and R6 interventions.
  - Assert as a positive control that all-teacher ≠ all-student on those per-step fields.
  - Add a CPU-against-CUDA DAgger comparison at beta = 0.5: the executed mask, the labels and the student-exec
    commands.

**P2-B: the CUDA path is not bit-reproducible, and this is not recorded.**

- Location: `motar_vnext/belief.py:163, :168` (`PresenceBelief` diffusion, float `scatter_add_`, atomic on CUDA).
- `ret.py`: between CUDA r1, r2 and r3, `return` differs by up to 1.9e-6 in 25 to 28 of 64 envs, and `terms.info` by
  up to 9.5e-7.
- The two CPU repeats are identical.
- The belief feeds the search subgoal, so a CUDA repeat can in principle diverge on decisions. In 3 runs at N=64 it
  did not.
- D-2026-12-04-6 requires residual differences to be recorded. Training reproducibility claims depend on this.
- Fix:
  - Record it in LEVEL_B_RESULT and the README.
  - Preferably add a deterministic diffusion to the gpu_port (a fixed-order gather over the static edge lists,
    byte-equal to the CPU path), with a CUDA repeat test on `return`.
  - Set cuDNN determinism for the student.

**P2-C: the "no per-step host sync" claim is still unmeasured.**

- Locations: `bench_batched.py:13-14` and `dagger_batched.py:6`. `step0/sync_debug.py` has no output.
- Fix:
  - Run `torch.cuda.set_sync_debug_mode` (or `sync_debug.py`) for the teacher bench and for `collect_batched` at
    beta 0.5 with the student.
  - Record syncs per step in the evidence JSON.

**P2-D: the CPU-versus-CUDA difference in DAgger observations is not characterised.**

- Location: `checks/dagger_cuda_e68ff592.json` `cpu_vs_cuda`: `obs_exact_share 0.0`, `obs_maxabs 1.0` over 240
  samples, against labels within 7e-7.
- `checks/dagger_cuda.py:3` says "before the first decision divergence", but lines 46-55 do not restrict to that.
- The student trains on these observations and is evaluated on the CPU.
- Fix:
  - Report per observation block (depth, map, belief, proprioception) the share of elements with |Δ| > 1e-6, 1e-3
    and 0.5.
  - Identify the elements at 1.0, for example depth validity or map class flips at grazing rays.
  - Restrict to steps before the first divergence.
  - State whether the train/eval device mismatch is acceptable.

### P3 (minor or disclosure)

1. **Level A label and harness change** (`checks/level_a_53f112e0.log`, `checks/level_a.py` mtime 21:23:28;
   EXPERIMENTS.md "Level A byte-exact").
   - Fix: rerun `level_a.py` once at e68ff592 under the hashed final harness: CPU, about 10 min, two 600-step seeds
     for r6_teacher. Or word it as "every result field equal; raw harness flagged 2 metadata keys; harness skip list
     edited mid-run".
2. **Test-file guard placement** (`tests/test_vnext_gpu_port.py:149-150`). `if __name__ == "__main__": unittest.main()`
   comes before `class CounterOnlyPartsTest` (:153).
   - Running the file as a script runs only 7 of 11 tests. I verified this: naming `CounterOnlyPartsTest` errors.
   - Fix: move the guard to the end of the file.
3. **The isolation test does not catch the P2-1 regression** (tests:239-240). It passes on fd16f128 (`indep2.py`).
   - Fix: use N=8 at seed 7 or 101 (fd16f128 differs in 6 and 4 envs) and assert all per-env digests against
     single-env preparations.
4. **No source binding in compare** (`checks/level_b.py:30-32`). Meta has no source hash, and `t_sup` is not in the
   digest. Provenance relies on launcher pins and file names, which already failed once (4d).
   - Fix: store a sha256 of the loaded `motar_vnext` sources and `t_sup` in meta, and assert them in `compare`.
5. **Per-env episode parameters drawn on the device** (bench_batched.py, `tau_v`, `k_delay` and `rscale` in the
   counter branch). `torch.exp` on CUDA gives `range_scale` 1.19e-7 different from the CPU: an avoidable source of
   device divergence.
   - Fix: draw these parameters in `prepare_counter_scene` on the CPU, copy them, and include them in the digest.
6. **The prepared-scene path is under-validated** (bench_batched.py:406-413).
   - A `prep` built from another config with the same N and seed is accepted. Examples: `target_quad`,
     `bar_r_range`, arena, `moving_target_cfg`.
   - `scene_hook` is ignored when `prepared` is given.
   - `target_q` is dropped.
   - Fix: store a config fingerprint in `prep` and assert it; raise if `scene_hook` is passed together with
     `prepared`.
7. **Broad exception handling in `_tape_one`** (bench_batched.py:125-128). It catches every `RuntimeError` from
   `reset` and turns it into ROUTE_FAIL at step 0, so a programming error becomes an outcome class.
   - Fix: catch the specific placement error, or match its message, and count it separately.
8. **Stale docstrings.**
   - The bench_batched.py:1-17 module docstring does not list the new counter-mode differences: support bound,
     per-env obstacle retries, and route failure at reset.
   - gpu_port.py:5 still claims that every replacement computes the same values, including `raycast_ew`.
   - Fix: update both. The README already has the correct list.
9. **Spawn-pool failure without a root cause** (`checks/dagger_cuda_53f112e0_attempt0_BrokenPool.log`).
   BrokenProcessPool appeared 9 s into the first spawn-pool use. It was probably an import failure from the incomplete
   pin (attempt 1 shows a missing yaml in the same pin), but this is not recorded.
   - Fix: record the cause. Make the pin include every file the training path loads.
10. **PLAN timing and wording** (PLAN.md 4c; README.md:9).
    - 4c says attempt 2 was "stopped before completion", but STATUS.txt shows `cpu_teacher_a` completed at 21:15:51,
      before 4c.
    - The README says 4c came "before any Level B result was read", but the CUDA-side results and r1's diagnostic
      were known.
    - Amendments are appended in place, with no hash at write time; AGENTS.md says to use a new dated file.
    - Fix: correct the sentences, and hash or commit the plan at each amendment from now on.
11. **Qualifier missing from the verdict string** (LEVEL_B_RESULT `verdicts`). The main LIMITED should carry
    "B0 instrument corrected after 53f112e0 data were seen (PLAN 4e); B1-B4 data byte-identical".
12. **Utilisation and perf wording** (LEVEL_A_AND_PERF `util_loop_window` and `perf_sweep_r3_final_code_e68ff592`).
    - Name the metric: nvidia-smi `utilization.gpu`.
    - Give the window sensitivity (±20 samples: 86-96 % at N=256).
    - Disclose the CPU Level B reference that ran at the same time.
13. **WORKLOG_DRAFT.md is stale.**
    - Replace the 46-61 % "hypothesis rejected" line with the loop-window result.
    - Change 7 tests to 11.
    - Remove the unbacked 154.7 env-steps/s figure or back it with a file.
    - Fill in the placeholders from the JSON files only.
14. **DAgger evidence labelling and co-tenancy** (LEVEL_B_RESULT `dagger_bc_cuda_53f112e0` against
    `dagger_cuda_e68ff592.json`).
    - The run was unpinned (`PYTHONPATH=wt`).
    - It ran on the GPU at the same time as Level B r3, which was the author's own second GPU job. Another agent's
      1.5 GB process (pid 2967138) was also present.
    - AGENTS.md:70 says "one GPU job at a time unless the plan says otherwise", and the plan does not say otherwise.
    - Fix: rename the block, add source hashes, and state co-tenancy in the plan, or serialise the jobs.
15. **Time typo in a reconstructed note** (`run_53f112e0/cpu_teacher_a.log.RECONSTRUCTED`). The note says it was
    "truncated at 22:06". The note itself was written at 21:59:23, and the e68ff592 CPU run started at about 21:59:09
    (22:28:03 − 1,734 s).
    - Fix: correct the time.
16. **r1 P3 items still open.** P3-1, 2, 3, 4, 5, 7, 8, 12, 13b, 14 and 15 from REVIEW_r1 are still open. The
    `cmd_absdiff_max_over_agreeing_mode_reason` field still reports 3.14 over all steps; that value is a real
    ±yaw_rate_max (1.5708) flip, not a wrap artefact.
    - Fix: fix them, or list them as open in the README.

## Files in this directory

- `REVIEW_r2.md`: this report.
- `unittest_r2.log`: 11 of 11 OK (module mode).
- `probes/`:
  - `indep_n8.py`: per-env independence at fd16f128 and e68ff592;
  - `indep2.py`: the unit test's setup on both commits;
  - `mixprobe.py`: vacuity of the mixed-mask test;
  - `cmp_pt.py`: reproductions and digests from 53f112e0 to e68ff592;
  - `ret.py`: CUDA repeat residuals;
  - `thr.py`: preparation at 1 and 4 threads;
  - `recomp.py`: independent B1 and B2.
