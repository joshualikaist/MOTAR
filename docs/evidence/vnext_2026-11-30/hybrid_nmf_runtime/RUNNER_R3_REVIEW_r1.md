# Independent review: WM-0 v2 patrol fix and NMF runner r3 (round r1)

- Reviewer: fresh-context Claude subagent, Opus 5.5, read-only. Date 2026-12-03. Usage: USAGE_UNKNOWN.
- Not done: no `--execute`, no training, evaluation or phase stages, and no edits outside this directory.
- How I ran things: everything was pinned with `taskset -c 2,3`, `nice -n 10`, `ulimit -v 12582912` and `timeout`.
  Cores 4, 5, 14 and 15 were never used.

## Verdict: PASS_WITH_LIMITS, on condition that P2-1 is closed before the freeze

- The code is correct: the generator fix, the core-layout gate, the seed-scan gate, the 12 GiB cap and the r3
  receipt binding.
- I found no P1.
- P2-1 is one provenance gap. It is a document and binding fix, not a code defect. Close it before writing
  RUNNER_FROZEN_r3.json.

## Findings

### P2 (must fix before the run)

**P2-1: The SHA-pinned plan still describes the r2 setup.**

- What r3 changes: the cores, the address-space cap, the output root and the generator lineage.
- What the plan says: `RUN_PLAN_r1.json`, pinned by `PLAN_SHA256`, `phase1_calibration.py:36`:
  - `resources.cores` = [14, 15] (line 26)
  - `virtual_memory_cap_kib` = 4194304 (line 30)
  - `future_output_root` = `..._20261203_r1` (line 19)
  - its stop rules treat "source/dependency drift" as blocking.
- What r3 does instead:
  - phase 2 runs on CPU12 and CPU14;
  - the address-space cap is 12 GiB;
  - the default root is `..._r3`;
  - it imports WM-0 v2 instead of v1.
- Every r3 receipt (`phase1_calibration.py:251,288`; BUDGET.json) would still cite plan SHA `6acd1911…` as its
  contract.
- No amendment file exists in the repair directory or the transfer directory. The seed-101279 decision and the
  core-pair decision exist only as code strings (`phase2_full_dev.py:62,67`).
- Fix:
  1. Write a reviewed plan amendment, or RUN_PLAN_r2, that records: WM-0 v2 plus the scan SHA `0d3225bd…`; workload
     cores 12/14 with siblings 13/15 idle; RLIMIT_AS 12 GiB and its MemoryError reason; the new root; and the user
     decisions with their dates.
  2. Pin the amendment's SHA-256 in the runner (refuse if it drifts) and record it in every receipt.

### P3 (minor or wording)

1. **The "no stops" claim does not hold literally, in v1 or v2.**
   - Speeds are measured with `traj_stats`; a "hover run" means at least 1 s below 0.3 m/s.
   - In v1, 409 of 1138 patrol trajectories (36 %) touch the 0.001 m/s `vlim` floor. 96 % have at least one hover run
     (mean 9.0, median 8, p90 16).
   - Goal trajectories: 52 % touch the floor.
   - Seed 101279 in v2:
     - m1: v_min 0.034, 3 hover runs. That is the 8.5th percentile of v1 patrol trajectories.
     - m2: v_min 0.001, 8 hover runs (42nd percentile); 10.4 % of frames below 0.3 m/s (33rd percentile).
   - "Within the v1 distribution" is therefore fair. A precise wording would be: "101279 v2 lies inside the v1
     patrol slow-speed distribution (hover runs 3/8, v1 median 8). WM-0 never plans a stop, but corner speed limits
     take the speed to ≈0 in about a third of v1 and v2 trajectories. 'No stops' means no planned stop, not
     v > 0 everywhere."
   - This is pre-existing and outside the scope of the fix. It is in tension with the user rule D-2026-12-01-5
     ("hovering target is useless; target moves 1.0–1.5 m/s"). Flag it to the user separately.
2. **One pre-existing turn-rate violation.** Seed 100379 m2 has `turn_max_dps` 45.86 > 45 in both v1 and v2
   (SCAN_SUMMARY `limit_violations`), as measured by frame-rate finite differences.
   - Correct wording: "4103/4104 trajectories ≤ 45 deg/s; one v1-identical exceedance (45.9)".
   - The fix does not make this worse.
3. **The seed-scan gate trusts the summary's self-declared ranges** (`phase2_full_dev.py:77-98`).
   - It checks only `failing.v2`, `wm0_dir`, `scenes_sha` and `ranges.planned`. It does not check `n_seeds`,
     per-split counts or `limit_violations`, and it does not check the phase-1 calibration ranges.
   - The SHA pin makes this safe for the current file: I checked its coverage independently (below). A future
     re-pin, though, could pass a summary that only declares its ranges.
   - The scan also does not record the SHA of data.py, numpy or Python. Its binding to data.py rests on data.py being
     in SOURCE_FROZEN_r1: SHA `7f1b2c97…` matches, mtime 12-02 16:27, which is before the scan.
   - Optional fix: add `n_seeds == 2052` and a per-split `n` check to the gate, and record the SHA of data.py in any
     future scan.
4. **The layout check fails closed if CPU4/5 are offlined** (`runner_common.py:214`).
   - `check_core_layout` reads `cpu4/5/topology`. Linux removes the topology directory of an offline CPU, so the
     check would raise "topology of CPU4 unreadable" and both phases would refuse.
   - That is safe, but offlining the faulty cores is a known mitigation on this host. Document it, or treat an
     offline forbidden CPU as "not a sibling of any workload CPU".
5. **The budget was calibrated with one busy core; phase 2 loads two P-cores at once.**
   - All-core turbo and shared L3 can slow the concurrent run, and the two cores were never timed under joint load.
     The B formula has a 1.5× margin.
   - An overrun truncates the epoch. The `epochs_completed == 1` checkpoint gate then fails closed, so this risks a
     failed run, not an invalid result.
   - Note it as a known limit in the amendment.
6. **`load_data_receipt` does not check `schema == NMF_CALIBRATION_DATA_r3`** (`phase1_calibration.py:220`).
   - An r2 data receipt is still refused, because `runner_files` differs (test file and ENV_BINDING names) and the
     ENV_BINDING SHA differs. Not exploitable; for symmetry only.
7. **Cosmetic issues.**
   - Comments say "physical core 6/7 (lscpu -e)", but the code compares sysfs `core_id` 24/28. The code is right
     either way.
   - In `test_vnext_wm0_v2_patrol_fix.py`, `test_changed_seed_differs_from_v1_control` only asserts that v2 has no
     error. The real v1-fails control is in the first test.

## Verified (with positive and negative controls)

### Generator diff
- `diff -r` shows exactly one hunk in `scenes.py:640-652` and the root path in `tools/wm0_env.sh`. The new test is
  the only other difference.
- The loop is bounded (guard 400), so a boxed-in scene still fails loudly in `rollout`.
- The mixture branch keeps the v1 single leg.

### WM-0 v2 test suite
- 25/25 OK (`wm0v2_suite.log`).
- Includes the v1-fails/v2-passes control for 101279 and byte identity on 24 samples (6 families × 4 kinds).

### Scan coverage, checked independently (`controls/scan_stats.py`)
- Both versions have exactly the expected 2052 seeds:
  - planned: train 100000–101499, val 200000–200149, test_id 300000–300089, test_ho 400000–400299;
  - phase 1: 101500–101507 and 200150–200153.
- No duplicates; split labels are consistent.
- The file headers carry the v1 and v2 `scenes.py` SHAs, which match the files on disk.
- The only v1 failure is 101279; v2 has 0 failures.
- 2051 of 2051 seeds that succeed in v1 have the same m1, m2 and scene SHAs in v2.
- `SCAN_SUMMARY.json` matches the pinned SHA `0d3225bd…`.

### Hash reproduction and mutation controls (`controls/repro_mutation.py`)
- Reproduction:
  - 33 v1 seeds and 34 v2 seeds recomputed: 0 mismatches against the scan.
  - 101279 fails again in v1.
- Mutation C (velocity × (1+1e-9)): 33/33 hashes change. The hash detects any trajectory change.
- Mutation B (one extra tail leg in the patrol no-waypoint branch): only 101279 changes.
- Mutation A (chained fallback applied to mixture as well): 0/95 test_ho mixture seeds change. The mixture exception
  is unobservable on these seeds, so "mixture unchanged" rests on the code guard. The guard is correct.
- A spy (`controls/branch_count.py`) shows the no-waypoint branch is taken only at 101279 across all 665
  patrol/mixture seeds.

### Runner diff vs r2
- Matches the stated intent: WM-0 root, 12 GiB cap, layout gate, seed-scan gate, r3 schemas, ALLOWED {12..15}.
- The child Supervisor is restricted to {12, 14} in phase 2 and {14} in phase 1, so 13 and 15 are never given a
  child.
- Preflight covers all four cores.
- No test hook leaks into production: `R3_TEST_CORES` appears only in the test file, and the production modules read
  no environment variables.

### Topology (`lscpu -e` and sysfs)
- 12 and 13 share core_id 24, 14 and 15 share core_id 28, and 4 and 5 share core_id 8. All are P-cores at
  5.3 GHz; the offline list is empty.
- `check_core_layout([12, 14])` returns idle_required [12, 13, 14, 15]; `[14]` returns [14, 15].
- [14, 15], [12, 13] and [4, x] are refused (suite tests on synthetic and real sysfs).

### Environment binding
- `bind_env.py --compare ENV_BINDING_r3.json` under the child environment: PASS.
- Negative control with `WM0_ROOT` pointing at v1: DRIFT (import_origins, package_paths, imports_outside_roots), rc 3.

### v1 and r2 artifacts
- The suite refuses the r2 receipt schema and the r2 ENV binding.
- Seed-scan variants are refused: v2 failure, short train or test_ho range, v1 `wm0_dir`, v1 `scenes_sha`, wrong SHA.
  Each has a positive control.
- An r2 data receipt fails on `runner_files` and ENV SHA.

### Runner suite
- `test_runner_r3`: Ran 61 tests, OK (`runner_suite.log`).
- Run with R3_TEST_CORES=2,3 under `env -i` and the 12 GiB ulimit.
- RUNNER_FROZEN_r3.json is absent as expected, so `--execute` refuses ("runner manifest missing").
