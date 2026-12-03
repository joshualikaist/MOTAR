# Hybrid NMF recovery — preparation up to the training launch (2026-12-03)

**Phase 1 (calibration training) is READY_FOR_APPROVAL but NOT_RUN. Phase 2 (the full DEV) is BLOCKED.**
No arm was trained and no evaluation was run. Nothing ran on the GPU, nothing was pushed and nothing was merged into
main. The only scientific-pipeline step executed was generating the 12 phase-1 calibration scenes, which the user
authorized on 2026-12-03 ("prepare everything up to the moment right before training").

This record follows `RECOVERY_PLAN_2026-12-03.md`. The machine-readable bindings are in
`PREPARATION_BINDINGS_2026-12-03.json`. Bead: motar-5la.30.

## 1. Preserved state, hashes and import paths

| Check | Result |
| --- | --- |
| 69 post-stop hashes of the original attempt | 69/69 match (checked at start and again in the preflight) |
| 21 files of the frozen successor source (`SOURCE_FROZEN_r1.json`, sha `8bc783e1…`) | 21/21 match |
| Plan `RUN_PLAN_r1.json` and its transfer copy | identical, sha `6acd1911…` |
| Original checkpoints | hashed only, never deserialized |

- **Pinned import roots:**
  - `motar_vnext` comes from the imitation `src_snapshot`; only its `__init__.py` is imported.
  - `motar_vnext.wm` comes from WM-0 (`scenes`, `episodes`, `sensing`, `beliefs`).
  - `motar_vnext.wm.nmf` comes from the successor source (12 modules).
  - No `motar_vnext` module, CLI module or `_boot` resolves outside these three roots. The editable install maps
    only `aerial_gym`.
- **Environment:**
  - Python 3.8.20 (`aerialgym/bin/python3.8`, sha `14444553…`), torch 2.4.1+cu121 (CUDA hidden, 1 thread),
    NumPy 1.23.0, SciPy 1.10.1.
  - Tree digests: WM-0 package (5 `.py` files) `77a9e7fa…`; imitation `src_snapshot` (613 `.py` files) `1fb675d4…`.
  - Per-file hashes are in the external `ENV_BINDING_r2.json` (sha `96aef493…`). The runner recomputes this
    binding before every stage and refuses on any drift.

## 2. The data-generation error of the original attempt

- **What failed:** train seed **101279** (split train, start index 1279) raised
  `RuntimeError: route shorter than the horizon`. The original shard therefore has m1 = 1,499 instead of 1,500, and
  its errors map holds exactly this seed.
- **How it was read:** the seed and the exception text were read from the original `train.pkl.gz`. The file was
  scanned with `pickletools.genops`, which lists the pickle's contents without constructing any object, and it was
  not modified.
- **Reproduction:**
  - Run in a new scratch folder: `~/motar_tmp/vnext_nmf_prep_20261203/seed_repro/`.
  - Single seed, CPU14, nice 10, 4 GiB, 110 s timeout.
  - The seed fails the same way twice; the two runs give identical output apart from wall time.
  - Each run takes 0.03 s. **The failure is deterministic.**
- **Root cause (WM-0 code, read-only):** the seed draws family `patrol` with kind `walls`.
  1. `BehaviourTarget2D._patrol_points` cannot find two waypoints that are at least 6 m apart pairwise and within
     22 m reach in 60 draws, so it returns None.
  2. `_patrol_extend` then calls `_escape` **once**. That appends a single goal-family leg and returns, without
     looping up to the requested length.
  3. The polyline is 53.5 m long instead of the requested 220 m (`v_hi * horizon_s + 10`). At v = 1.27 m/s that lasts
     about 41 s, against the 140 s target horizon.
  4. `rollout` raises the error. The traceback runs `make_scene → tgt.rollout`.
- **Consequence:** the plan requires every requested seed with errors = 0, so the phase-2 regeneration of train
  seeds 100000–101499 is **BLOCKED**. The runner hard-codes this blocker: `phase2_full_dev.KNOWN_DATA_BLOCKERS`
  refuses before creating any output.
- **Related exposure:**
  - WM-0's own log records 11 errors with the same text. Whether they share this cause has not been checked.
  - The evaluation's `eval_scene` builds scenes outside its per-arm error capture. A test seed with the same defect
    would therefore make the whole evaluation fail, not just one record. Test seeds were not checked.

### Repair proposal (not applied; needs a decision, review and plan amendment)

- **A. Fix WM-0.** In `_patrol_extend`, when there are no patrol points, repeat `_escape` until `add_len` is
  covered, as the goal family already does, and restrict the change to non-mixture families.
  - Affected scenes: for a non-mixture family, every scene that reaches this branch currently fails, so the fix
    changes only those scenes.
  - Not affected: the `mixture` family also calls `_patrol_extend` (15–35 m pieces). Changing it there would alter
    held-out mixture trajectories, which is why the change must leave mixture alone.
  - Requirements: a new WM-0 version and hash, a re-run of WM-0's tests, and an amendment that notes the trajectory
    change for the affected scenes.
- **B. Eligibility rule.** Add a preregistered NMF-layer rule: a scene whose WM-0 generator raises is excluded and
  reported, with the rule fixed before generation and applied identically to all splits and arms.
  - This changes the plan's "every requested seed" completion rule, so it needs an explicit amendment and approval.
- **Never:** silently drop or substitute seed 101279.
- **Precheck for either option:** a scene-only check (no models, no endpoints) of the train, validation and test
  seed ranges would show the full set of affected seeds. It is not run here.

## 3. Runner r2 and its review

The runner lives outside the repository in `~/motar_tmp/vnext_nmf_repair_20261202/runner_r2/`. Its manifest
`RUNNER_FROZEN_r2.json` has sha `50bd3a52…`, and every runner entry point refuses to execute unless that manifest
matches.

| File | Purpose | SHA-256 |
| --- | --- | --- |
| `runner_common.py` | Process groups, `/usr/bin/timeout -k`, watchdog, one core / nice 10 / 4 GiB address space / fixed environment, signal handling, first-failure peer kill and reap, atomic STATUS, exit codes, kernel fault counts | `cf94f645…` |
| `nmf_timed_train.py` | External timing around the reviewed `vnext_nmf_train.main`: train and validation separated, per-kind m1/m2 counts and maxima, save cost, RSS and VmPeak | `5daf020d…` |
| `shard_check.py` | Exact seed list, errors = 0, one m1 per seed, m1/m2 counts in the `--limit` slices | `c6070aff…` |
| `bind_env.py` | Environment and import-origin binding | `8311f3c1…` |
| `phase1_calibration.py` | Stage `data` (run) and stage `train` (the launch step) | `fefbb56d…` |
| `phase2_full_dev.py` | `prepare` (data and budget, stops at AWAITING_APPROVAL) and `execute` (pairs, gate, evaluation, record checks) | `4a2feb6d…` |
| `test_runner_r2.py` | 52 synthetic controls | `c62b9ebd…` |
| `ENV_BINDING_r2.json` | Frozen environment binding | `96aef493…` |

- **Tests:** 52 PASS in 12.2 s on CPU14/15, capped. Every control uses fake child scripts; no scientific data, model
  or checkpoint is touched.
- **What the tests cover:**
  - timeouts, including escalation from SIGTERM to SIGKILL;
  - killing and reaping a failed child's peer and grandchildren, and the leftovers of a child that exited cleanly;
  - SIGTERM to the runner, and that the receipt is written before a pending signal is delivered;
  - exit codes and STATUS for success, phase failure, internal error, host fault and AWAITING_APPROVAL with a fault;
  - refusals: an existing output root (and a symlink or file in its place), an unfrozen runner, a mismatched data
    receipt or environment binding, phase 2 without a completed phase-1 receipt or with a tampered timing file, an
    unapproved budget hash, a host fault during `prepare`;
  - the known-blocker and SMT gates, the budget formula and ceilings, and the evaluation record checks;
  - a positive control end to end for each refusal.
- **Independent review:** a fresh-context Claude subagent on **Opus 5.5**, read-only. Copies are in this folder.
  - `RUNNER_REVIEW_r1.md`: FAIL with three P2 findings. A host fault during `prepare` was masked by exit 10;
    `ENV_BINDING` was not frozen; CPU14/15 are SMT siblings.
  - `RUNNER_REVIEW_r2.md`: PASS_WITH_LIMITS for phase 1. It found P2-A, phase-2 pairing on SMT siblings, which has
    no code gate.
  - `RUNNER_REVIEW_r3.md`: PASS_WITH_LIMITS with no P1 or P2. Fixes were verified with the reviewer's own controls.
  - One self-introduced bug was caught by the tests during fixing: children inherited the launch-time signal block.
    It was fixed in the child's `preexec`, and r2 and r3 confirmed the fix.
- **After r3:** one change was made, so that a failed finalize sets `state=FINALIZE_FAILED`. This was r3's
  informational note 2; a test asserts it, and the suite still passes 52/52.
- **Remaining limits, disclosed:**
  - A PID-reuse window of microseconds after a reap.
  - The timing receipt of a cancelled training peer survives only within the 10 s grace.
  - Caps bound child processes, not the gap between approvals.

## 4. Phase-1 data and preflight (executed: data generation only)

The phase-1 data stage ran through the frozen runner. Its output is in
`~/motar_tmp/vnext_nmf_recovery_20261203_r1/`, and the root was created exclusively.

| Split | Seeds | Scenes | Episodes (m1/m2) | Errors | Slice read by `--limit 8` (m1/m2) | Wall time | Shard SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | 101500–101507 | 8 | 16 (8/8) | 0 | 8 (4/4) | 3.28 s | `8c44ae4d…` |
| val | 200150–200153 | 4 | 8 (4/4) | 0 | 8 (4/4) | 1.25 s | `8d25ccb0…` |

- `DATA_RECEIPT.json` (sha `4a2b3ed3…`): state DATA_READY, kernel faults 0 → 0, environment binding PASS with no
  drift.
- `PREFLIGHT_READY.json` (sha `ba242a60…`) reads **READY_FOR_APPROVAL**. Nine checks passed: plan hash,
  frozen source and runner, environment and import binding, host (CPU14/15 online and idle, MemAvailable 20.8 GiB),
  data receipt and shards, training output `calib/` absent, 69 original hashes, kernel fault count, phase-2 gates
  closed.
- **Phase-2 data was not generated.** The train range contains the deterministic blocker seed 101279, and the
  user's instruction was to stop and report BLOCKED in that case.

Phase-1 launch command, NOT executed and awaiting approval:

```bash
( ulimit -v 4194304; env -i PATH=/usr/bin:/bin HOME=/home/fair LC_ALL=C CUDA_VISIBLE_DEVICES= PYTHONNOUSERSITE=1 \
  PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  /usr/bin/timeout -k 10 1800 /usr/bin/nice -n 10 /usr/bin/taskset -c 14 \
  /home/fair/miniconda3/envs/aerialgym/bin/python -B \
  /home/fair/motar_tmp/vnext_nmf_repair_20261202/runner_r2/phase1_calibration.py \
  train --root /home/fair/motar_tmp/vnext_nmf_recovery_20261203_r1 \
  --data-receipt-sha256 4a2b3ed324177f686b848bcb6ba25d13ac63e7496a8549f3cdcd2ba1f0f14eb9 --execute )
```

- **Hard caps:**
  - Six arms run sequentially on CPU14, with CPU15 required idle.
  - Each arm runs `--epochs 1 --limit 8 --lr 0.003 --accum 4 --seed 0 --time-budget-s 120
    --checkpoint-every-steps 1`, with an outer cap of 180 s and a 10 s kill grace.
  - The children's caps add up to at most 1,170 s, and the whole stage is capped at 1,800 s.
  - nice 10, 4 GiB address space, 1 thread, CUDA hidden.
- **Success condition:** for every arm, exit 0, `status=completed`, `epochs_completed=1`, step > 0, validation
  complete and scored (8 episodes), `best_validated=true` and a matching `best_sha256`.
- **Coverage rule:** if any arm lacks an m1 or m2 timing sample in either split, the result is
  INSUFFICIENT_TIMING_COVERAGE.
- **Output:** `calib/TIMING_RECEIPT.json`. This is DEV timing only, not a performance result.

**Phase-2 template:**

```bash
phase2_full_dev.py prepare --phase1-receipt <ROOT>/calib/TIMING_RECEIPT.json --out-root <new root> --execute
phase2_full_dev.py execute --prepared-root <root> --budget-sha256 <BUDGET.json sha> --execute
```

- **Budget per arm:** `B = ceil(1.5*(N_train*max(t_train_m1,t_train_m2) + N_val*max(t_val_m1,t_val_m2)) + 600)`,
  taken from that arm's maxima in the receipt and the actual episode counts.
  - Refused if B > 14,400 s, if the three training pairs' caps add up to more than 44,100 s, or if the whole unit
    adds up to more than 86,400 s.
  - Outer cap B + 300 s.
- **Order:** hyb+hyb_mod → C+hyb_unif → hyb_conv+hyb_nores, one arm each on CPU14 and CPU15.
- **Before evaluation:** the gate and the reviewed checkpoint preflight must pass.
- **Evaluation:** test_ho 300 (18,000 s) and test_id 90 (7,200 s), workers 2. The records are checked for the exact
  seed set, no duplicates, all 10 arms with M2 only on LOST scenes, and empty errors. No endpoint analysis is run.
- **Status: BLOCKED by two code gates.**
  1. The data blocker, seed 101279.
  2. `SMT_PAIR_DECISION = None`. CPU14/15 are hyperthreads of one physical core: calibration times one arm with the
     sibling idle, while phase 2 runs two arms at once on the pair. Options for the user: calibrate in pairs, apply
     a measured slowdown factor, or use other cores (never 4/5).

## 5. Collision criterion: the analyzer's SUPPORTED is not a full claim pass

`tools/vnext_nmf_analyse.py` (frozen sha `3107dc08…`) reports collision counts. Its `claim.verdict` is built only from
the four endpoint conditions: the upper bounds of the paired scene-bootstrap 95 % CI below 0 for hyb−A and hyb−C, on
M2 NLL over 0–10 s and on M2 RMST capped at 30 s. Collisions do not enter the verdict.

- D-2026-12-02-7 requires collisions to stay unchanged, but neither it nor the original README PLAN fixes a numeric
  tolerance, a comparator or a test. **The quantitative collision criterion is NOT_FIXED.** No number is proposed or
  invented here.
- An analyzer output of `SUPPORTED` therefore means only "four endpoint conditions met". It must not be reported as
  support for the full original claim.
- Before held-out results are examined, the collision report is to be read descriptively, as counts per arm, and
  carries no pass/fail.
- Any use as judgment evidence needs a new committed preregistration or amendment containing:
  - the numeric collision criterion: comparator arms, statistic, tolerance and the scenes it covers;
  - the training protocol, sample-eligibility rule and source, data and checkpoint pins;
  - an independent review;
  - and then a separately approved judgment run.
- The phase-2 runner deliberately runs no analysis, and its final state is `EXECUTION_COMPLETE_NOT_CLAIM_VERDICT`.

## Git traceability

- Branch `vnext/dev`, base `39c9d37f`.
- This commit adds this record, `PREPARATION_BINDINGS_2026-12-03.json`, `RUNNER_REVIEW_r1..r3.md`, a family-index
  entry and a WORKLOG entry.
- External runner, data, receipts and reviews are bound by path and SHA-256.
- No push and no main merge. Original raw data and checkpoints are unchanged.

## Status note appended 2026-12-03 (amendment A3)

The collision criterion that this record calls NOT_FIXED is now fixed by
`NMF_COLLISION_CRITERION_A3_2026-12-03.md` (JSON `NMF_COLLISION_CRITERION_A3_2026-12-03.json`), before any phase-2
training or evaluation output exists: the `hyb` total closed-loop collisions over all test_ho scenes (M1, plus M2 on
LOST scenes) must be 0; final verdict = analyzer `claim.verdict` AND that gate, applied by
`tools/vnext_nmf_collision_gate.py`. It is a sanity check of the shared non-learned searcher, not a research result.
The text above is unchanged. Runner r4, BUDGET.json and the phase-2 execute command are unaffected; execute is still
NOT_RUN and needs the user's approval.
