<!-- Verbatim copy of the independent review of runner_r5_v5_r2 (amendment A6, evaluation-only resume).
Source: /home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5_r2/REVIEW.md sha256 35ef6d3f646e42febaf506fe4d1fe155fb73b5e9431293043f2736be9d2ec30b
Log sums: /home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5_r2/SHA256SUMS_logs sha256 62bf42f167fd727e9f95e342dc5561bc130f99bd6275f72e03c8f98dce9c1d32
Reviewer: Claude Code (Opus 5.5), fresh-context read-only subagent (Agent model opus). Verdict PASS_WITH_LIMITS. -->

# Independent review: runner_r5_v5_r2 (amendment A6, evaluation-only resume)

Reviewer: Claude Code (Opus 5.5), independent reviewer subagent. Fresh context, read-only toward every subject file.
Date: 2026-12-04 (13:40 to 13:58 KST). Usage: USAGE_UNKNOWN.
Subject: `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5_r2` (manifest `RUNNER_FROZEN_r5.json`
sha256 `48a385aa…7b50`). Parent: `runner_r5_v5_r1` (manifest `4de7bbcd…2a51`).

## Verdict: PASS_WITH_LIMITS. The evaluation-only resume may be launched as written.

There are no P0 or P1 findings. The orc_gen correction matches the generator's raise condition exactly. It leaves
outputs byte-identical whenever no inadmissible start is drawn, and it reaches the forked Pool workers and the
shared M2 cache. The resume entry binds the failed run correctly and runs the same evaluation as `phase2_full_dev
execute`, except for the eval entry file. The only open item at launch is host state. At the moment the preflight
memory check is marginal (P2-1). If it fails, the resume refuses cleanly and creates no output root.

## Host rules and integrity of this review

- CPU only (`CUDA_VISIBLE_DEVICES=""` from the runner's own CPU `child_env`). The runs used `taskset -c 20,21`,
  `nice -n 10`, `ulimit -v 12582912` (the suite used 8388608, as in the manifest), `timeout -k`,
  `PYTHONNOUSERSITE=1` and `python -B` with the aerialgym interpreter. Wrapper: `run_env.sh`. Two trivial helpers
  ran without the wrapper: `compare_entries.py`, which only reads JSON, and the shell `sha256sum`/`find` hashing.
- Kernel fault count before and after was 0 and 0 (`kernel_before.txt`, `kernel_after.txt`).
- I hashed 104 files before and after my work: source_h1_r1, wm0_v4/motar_vnext, runner r1, runner r2 and the
  failed exec dir. They are byte-identical (`bound_before.sha256` == `bound_after.sha256`). No new `.pyc` files
  were written. The failed run's 57-file manifest `FAILED_EXECUTE3_SHA256.txt` (e1af05df…) still verifies.
- Compute used: about 3.5 min of in-process checks on 2 cores, three single- or two-scene entry runs, and the
  107-test suite (37 s).

## Criterion 1: correction fidelity (nmf_eval_a6.py)

1. **Is the added condition the raise condition? Yes, exactly.** `RouteTarget2D._begin` (inherited unchanged by
   `BehaviourTarget2D`; every family goes through `rollout`, which calls `_begin`) raises `StartInadmissible` in
   two cases. The first is a start outside the arena. The second is when no node of the cell is in `lat.reach`
   and `dense_info(c)` is None or not `admissible_start`. `Lattice.start_admissible(cell)` returns
   `reach_cell[cell]` (= `reach.reshape(n,n,NH).any(-1)`, the same node set `c*NH+arange(NH)`), and otherwise
   `dense_info(...)["admissible_start"]`. So the two code paths are logically identical. The patch keeps the
   original arena and `free_main` filters and adds `lattice_for(cfg, occ).start_admissible(i*n+j)`. The lattice
   cache key is (occ, shape, cell_m, half_m) and does not include `horizon_s`, so the patch sees the same Lattice
   object that `GenParticleBelief` later uses with its `replace(cfg, horizon_s=...)` config.
   Empirical check (C2, `REVIEW_CHECKS.json`): I tested every free cell of test_ho 400139 (wall family, 108
   inadmissible free cells) and test_id 300001 (wander family, 10 inadmissible), at the cell centre plus one random
   in-cell point. That is 12,216 evaluations with 12,216 agreements, 0 disagreements and 0 other exceptions.
2. **Is the stream unchanged when no inadmissible start is drawn? Yes.** `rng=[seed,20]` is consumed only by
   `rng.normal(0,0.25,2)`, once per draw. The admissibility test consumes no random numbers. With no inadmissible
   accepted draw, the accepted list, the number of draws and the rng state passed to `GenParticleBelief` are
   identical to the original.
   - In-process check (C3) on LOST seeds 400001, 400002 and 400140: original and patched beliefs are byte-identical
     (traj, cells, logw, f0, cur, n), and the cache path returns identical copies.
   - Real-entry check (E3: `nmf_eval_a6.py` through `source_exec`, workers 2, seeds 400001 and 400002, arms
     orc_gen, opt, hyb and C): every m1, m2, ol_m1 and ol_m2 entry equals the failed run's partial record.
3. **Fail-closed cap: sound.** After 200×128 = 25,600 draws the patch raises `StartInadmissible`. The arm error is
   recorded and the CLI refuses the record, so a bad scene can never be silently degraded. The maximum observed
   need is 179 draws (sweep), so the cap is about 140 times that. The original loop had no cap at all.
4. **Do non-orc_gen calls delegate? Yes.** `if self.pf or not self.gen: return original(...)` with identical
   arguments. `ArmState.gen = arm == "orc_gen"` and `pf = arm in ("A","vi")`. The original function returns None,
   and so does the patch. `ArmState.prior` (M1, including open-loop M1) is not touched.
5. **Does the patch reach every evaluation path? Yes.**
   - Closed-loop M2: `seed_m2 → Wm0Arm.seed_track → ArmState.seed_track`, which is patched at class level.
   - Open-loop M2: reuses `pre["_cache"]["orc_gen"]`, which the patched function filled. Without a cache it
     recomputes with the patched code.
   - Forked workers: `install()` runs before `import vnext_nmf_eval`. The Pool uses fork (my process reported
     `mp.get_start_method() == "fork"`), and `source_exec` refuses spawn/forkserver. `main()` checks
     `V.EV.E.ArmState.seed_track is patched`.
   - Evidence: E2 (`--workers 1`, which still runs inside a forked Pool worker) evaluated 400139 without error.
     The unpatched port CLI (E1) fails on the same seed with `StartInadmissible: … start cell 2184 …`.
6. **Is the claim "true target start admissible by construction" correct? Only partly** (see P3-1). It holds for
   the generator's M1 and M2 starts (v4 redraw rule, and `_apply_start_B` restricts to admissible support). The M2
   oracle, however, is re-seeded at the track position at `f_det`, which is mid-trajectory, not at a generator
   start. I checked 32 LOST scenes (C4):
   - The true cell at `f_det` was admissible in 32 of 32.
   - The true trajectory over the seeded horizon was in an inadmissible cell in 1 of 4,256 frames (seed 400149).
   So "admissible by construction" is not literally true for the M2 seed point. The correction is still justified,
   because the generator is undefined from an inadmissible cell. The oracle stays reported-only.

400139 before and after (C1, E1, E2):
- Original: draw 130 accepts 128 starts, two of which fall in cell 2184 (inadmissible), and the rollout raises.
- A6: 132 draws, both cell-2184 draws rejected. The first 30 accepted starts are identical, and later starts shift.
  The belief builds with shape (128, 133, 2), deterministically, and the cache copy is identical.
- E2 orc_gen entries equal the producer smoke's `s2.jsonl` for all four keys. E2's m1.orc_gen equals the partial
  record. opt and vi equal the partial record.

## Criterion 2: other paths

- Grep of wm0_v4 and source_h1_r1: target rollouts happen only in scene construction (`make_scene`,
  `_apply_start_B`) and in `GenParticleBelief`, which is built only by the gen arm's `prior` and `seed_track`. No
  other arm builds target rollouts during evaluation.
- Scene construction for all 390 test scenes: the sweep reports 0 errors.
- M1 oracle support: the sweep reports 0 inadmissible cells.
- The sweep's method is correct: it replicates the original loop and the A6 loop with identical cap semantics.
- Independent reproduction (C5) on 30 seeds (test_ho 400130–400149 and test_id 300000–300009) compared m1
  inadmissible count, m2_status, original inadmissible count, original draws, fixed draws and starts_identical:
  0 mismatches with `SWEEP_ORC_GEN_STARTS.json`.
- Beyond the sweep (C6), I built the patched M2 belief and the M1 oracle prior on 7 LOST seeds the failed run never
  reached (test_ho 400141, 400172, 400202, 400235; test_id 300000, 300029, 300056). All built without exception.
  This is a sample. A rollout RuntimeError of another kind (route length, speed floor) on an unvisited scene stays
  possible in principle. It would equally affect the original code, would fail closed, and is not introduced by A6.

## Criterion 3: phase2_eval_resume.py

- **Binding of the failed run.** `load_failed` checks:
  - the receipt sha against the CLI value;
  - schema `NMF_PHASE2_RESULT_r5` and state `FAILED_PHASE`;
  - `kernel_before == kernel_after`, not None;
  - `frozen.runner_manifest_sha256 == 4de7bbcd…` (r1);
  - the same generator binding;
  - exactly the six arms;
  - each `ckpt/<arm>.pt` sha equals the receipt's `best_sha256`.

  Run in-process on the real failed run, it is ACCEPTED (`RESUME_CHECKS.json`). On fixture copies under this
  directory, every mutation is REFUSED with the correct message: state, schema, kernel fault, kernel missing, other
  manifest, other generator, missing arm, extra arm, changed checkpoint, missing checkpoint.
- **A6 sha pin.** The constant `a96c1f07…` equals the file's sha and the `.pin` file. `P2._common()` passed
  in-process: manifest 48a385aa, generator binding 589e0e57, analyzer 3107dc08, gate 3ab38d9a.
- **Checkpoint copy.** `copy_ckpts` copies all 18 entries of `ckpt/` (best, latest and status.json) into
  `NEW/ckpt` and verifies each copy byte for byte. In my fixture, every copied best `.pt` matched the receipt. It
  never opens the failed run for writing. The reviewed checkpoint preflight checks only `best_validated` and the
  status sha against the weights, not absolute paths, so the old paths inside the copied `status.json` files are
  harmless.
- **Same evaluation as execute.** `eval_command` differs from `P2.eval_command` in exactly one argv element: the
  entry (`nmf_eval_a6.py` instead of the port's `vnext_nmf_eval.py`). The following are taken from P2 unchanged:
  splits, n, caps (`P2.EVAL`), `EVAL_WORKERS=2`, `ALL_ARMS`, cores (`EVAL_CORES=(12,14)` for preflight and eval,
  `DATA_CORE=14` for analysis and gate), `check_eval`, `preflight_command`, `analyse_command`, `gate_command` and
  the gate `EVALUATED` requirement.
- **Refusal ordering.** `_common`, then A6, then `load_failed`, then layout, then preflight, and only then
  `create_root`. A refusal therefore creates nothing. The producer's smoke S4 confirms this for the wrong-sha case.
- **Partial consistency check.** It is correct and reported only. Per seed, it compares the whole record without
  `wall_s` and lists differing top-level keys and, for dict keys, the differing arms. Comparing the partial file
  with itself gives 141/141 identical. The expected outcome is 140 identical, plus 400139 differing in
  `errors`/`m2`/`ol_m1`/`ol_m2` for orc_gen only. Caveat: it runs inside `body()`, so an unreadable partial file
  would fail the unit. The file parses fully and is under a verified manifest, so this does not happen in practice.
- **Topology and preflight on this host.** CPU12/13 are one core (core_id 24) and CPU14/15 are another (core_id
  28). `layout_for((12,14), {12,13,14,15})` passes: workload 12 and 14, idle siblings 13 and 15. Called
  read-only, `R.preflight(RESUME_CORES)` refused (about 13:50 KST) on MemAvailable 20,968,696 KiB, just under 20 GiB
  (P2-1). `free` a minute later showed 21.0 GB available. Cap headroom: the failed run took 5,538 s for 141
  records, which extrapolates to about 11,800 s for 300 records against the 18,000 s cap.

## Criterion 4: generation integrity

- Versus r1, only `runner_common.py` differs. The change is exactly the `CODE_FILES` tuple, adding
  `nmf_eval_a6.py` and `phase2_eval_resume.py`. The two new files are added and the manifest is updated. The other
  13 files are byte-equal to r1, including both binding JSONs and `source_exec.py`.
- All 16 manifest hashes match the files on disk, with no unlisted files. The `code_files` list has 14 entries.
  The new `code_revisions` entry is appended, and the earlier entry is unchanged.
- `source_exec.runner_approval` approves every `code_files` entry by hash. The entries use the same bootstrap
  block as the other entries (sha 7344908e… for all four).
- Parents are unchanged. The r1 and r5_v5 manifests verify against their files. The extra
  `STAGING_CODE_BINDING.json` in r5_v5 predates this work.
- I reran the suite (`suite_r2.log`, cores 20,21, tmp under this directory): 107 tests, 104 ok, 2 FAIL, 1 skip.
  Per-test outcomes are identical to r1's `suite_r1.log`. The two failures are the same accepted
  KNOWN_STALE_TEST_ORACLE tests, with byte-identical assertion text. Nothing else changed.

## Criterion 5: consistency of A6 with RUN_PLAN_r1 and A1–A5

- The label stays DEV_NOT_INTERPRETED_AS_JUDGMENT. The claim test is unchanged: hyb-A and hyb-C on OL_m2_nll and
  M2_rmst, test_ho, all four bootstrap CI upper bounds below 0, in the frozen analyzer 3107dc08.
- The A3 gate (3ab38d9a, gated arm hyb) is unchanged. orc_gen is reported only. In the analyzer, `REF_PAIRS`
  computes hyb-A and hyb-C first on the shared bootstrap rng, so a changed orc_gen record cannot change the claim
  contrasts.
- A6 was pinned at 04:34Z, before any A6 output. It names the failed artefacts by sha. Those hashes verify:
  receipt 040eebef, STATUS c55c2bb1 and partial c565f6ff.
- Re-evaluating all 390 scenes rather than reusing the 141 partial records is the sound choice. It gives one run,
  one code path and one host state for every record. The equality check then shows whether the partial records
  reproduce. My E3 and the smoke's S3 show four reused-seed records reproducing exactly.

## Criterion 6: evidence quality

- The smoke's S2 failure was an error in the predicate, not in the code. `diff()` emits `errors.orc_gen` and
  `errors.orc_gen_tb`, while the predicate accepted only a key equal to `errors`. The original `SMOKE_A6.json`
  keeps `S2: false`, so it was recorded honestly. `smoke_r1_recheck.py` is read-only, applies the stated intent
  and returns `S2_corrected: true`, and its output and hash are listed in the producer's SHA256SUMS.
- My own reproduction confirms the substance:
  - E1: the original port fails on 400139.
  - E2: A6 passes; its orc_gen entries equal the smoke's, and the other arms equal the failed run's record.
  - E3: identity control with workers 2.
  - C1/C3: in-process byte comparison.
- The producer's SHA256SUMS verifies.

## Findings

- **P0:** none.
- **P1:** none.
- **P2-1 (operational, not code). Preflight memory margin.** `R.preflight` requires MemAvailable of at least
  20 GiB. My read-only call measured 19.997 GiB, with this reviewer's process resident at the time, and a minute
  later it was about 20.06 GiB. A launch may REFUSE on memory. Such a refusal is clean: no root is created and the
  failed run is untouched. Before launching, check MemAvailable and that nothing is pinned to or busy on CPU
  12–15, then simply retry. Do not lower the threshold.
- **P3-1. Wording of the A6 justification.** "The true target's start is admissible by construction" holds for
  the generator starts, not for the M2 oracle's seed point. That point is the track position at `f_det`, which is
  mid-trajectory. True trajectories can pass through an inadmissible cell: 1 of 4,256 frames, seed 400149. The
  0.25 m jitter can land there as well. The correct justification is that the generator cannot be started from an
  inadmissible cell, so the oracle can only represent admissible restarts. Correct the record. This needs no code
  change, and orc_gen stays reported only.
- **P3-2. Checkpoint copy check.** `copy_ckpts` compares each copy with the source hash at copy time, not
  directly with the receipt's `best_sha256`. There is a time-of-check gap of seconds after `load_failed`. The
  receipt records `ckpt_copies`, so a reader can cross-check, and the preflight re-binds weights to status. The
  risk is negligible.
- **P3-3. Partial file hash.** `compare_partial` records `failed_partial_sha256` but does not assert that it
  equals A6's `c565f6ff…`. It is reported only.
- **P3-4. Stale manifest metadata.** `plan_amendments` lists A1–A4 only, not A5 (as in r1) or A6. A6 is bound in
  code by its pin and in the `code_revisions` reason. `tests: NOT_RUN_FOR_NEW_GENERATION` and
  `test_evidence: null` were copied from r1, although the producer ran the suite (`tests/r2_full1.log`).
- **P3-5. No unit tests for the new files.** The suite has no tests for `nmf_eval_a6.py` or
  `phase2_eval_resume.py`. Their coverage is the producer smoke plus this review's C1–C6, E1–E3 and resume
  fixtures.
- **P3-6 (pre-existing, not introduced by A6). Record order and bootstrap.** The frozen analyzer's bootstrap
  depends on record file order. `imap_unordered` with 2 workers makes that order vary between runs, so CI bounds
  vary at Monte Carlo level. If an upper bound lands very close to 0, keep this in mind when interpreting it. Do
  not change the frozen analyzer for it in this unit.

## Files written (this directory only)

- Scripts: `env_dump.py`, `run_env.sh`, `review_checks.py`, `resume_checks.py`, `compare_entries.py`.
- Outputs:
  - `child_env.json`, `env_dump.log`
  - `REVIEW_CHECKS.json`, `review_checks.log`
  - `RESUME_CHECKS.json`, `resume_checks.log`
  - `compare_entries.log`, `entry_runs/` (E1–E3 jsonl, logs, rc)
  - `suite_r2.log`, `suite_r2.rc`, `runners_after_suite.sha256`
  - `bound_before.sha256`, `bound_after.sha256`, `kernel_before.txt`, `kernel_after.txt`
  - `SHA256SUMS_logs`
- Not evidence, and deletable by the user: `resume_fixtures/` (26 MB, checkpoint copies used for the refusal tests)
  and `suite_tmp/` (34 MB, synthetic suite fixtures).
