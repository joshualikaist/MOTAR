# Pre-gate review r2: amendment A1 (da4bfb1a) and the revised scripts

**Reviewer:** the same independent read-only subagent (Claude Opus 5.5), 2026-12-05. Usage: USAGE_UNKNOWN. I edited
nothing. All checks ran on CPU (`taskset -c 6-11 nice -n 10 timeout`, `CUDA_VISIBLE_DEVICES=""`).
**Scratch files:** the reviewer's mock script `mock_r2.py` is in the session scratchpad (`.../scratchpad/r2/`).

## Verdict: PASS_WITH_FINDINGS

Both r1 P1 findings are fixed, and I found no new P1. Two P2 findings remain, both about procedure and wording. I
recommend handling them before the first measured run, but neither lets an invalid set pass.

## What I checked

- **Hashes.** All nine sha256 values in the A1 table match the files on disk. The original prereg is byte-unchanged
  (`git diff 5ef4cf19 HEAD` on that file is empty). The worktree is clean at da4bfb1a. The committed review copy is
  identical to `review_r1/REVIEW_r1.md`.
- **No runs yet.** `runs/ab`, `runs/known_bad` and `runs/smoke` are empty.
- **Jobs files.**
  - `jobs_ab.txt` has 32 unique lines: 16 cells × {OFF, AB}, all `cuda 64 … full SAFETY_CONFIRM_PREREG`, and each
    folder name matches its line's fields (checked line by line).
  - `jobs_known_bad.txt` and `jobs_smoke.txt` match A1.
- **Test runs.** `--selftest` passes. `mock_check.py` passes 12 of 12 (ALL_OK).
- **My own mock scenarios** against the new script (`mock_r2.py`):

| scenario | verdict | correct? |
|---|---|---|
| r1 P1-1 repeated: every OFF folder holds an AB run and vice versa, AB harmful | INVALID (filter arm / flags / filter_cfg listed) | yes, **P1-1 fixed** |
| plan says AB but RESULT `filter_cfg` says const | INVALID | yes |
| r1 P1-2 repeated: no OFF timeouts | INVALID ("rule sensitivity not as expected") | yes, **P1-2 fixed** |
| OFF kernel-voided, only `OFF_rerun1` exists (no AB rerun) | INVALID after rerun | yes, both arms required |
| rerun pair made at a different commit | INVALID (2 identity combinations) | yes |
| all runs at a commit ≠ HEAD; mixed commits | INVALID | yes |
| known-bad end time 22.5 s instead of 22.3 s; known-bad folder missing | INVALID | yes |
| kernel rise **and** exception in the same run, with a rerun pair | CONFIRMED (rerun used) | see P3-1 |
| valid original plus an unjustified `_rerun1` pair with a harmful AB | CONFIRMED (original used, rerun ignored) | verdict not biased; see P3-2 |
| extra `b20_s110_normal_A` folder in ab/ | CONFIRMED (folder ignored) | see P3-2 |
| outcome −1 (NONE) in a run | analysis crashes with `KeyError: -1` | see P3-3 |

- **The identity check is correct against real runs.** The `filter_cfg` and `outcome_cfg` substrings that `load()`
  tests are exactly what the DEV runs' RESULT.json contains: `level='R6'`, `d_min_target_m=2.0`,
  `r6_target_keepout=True`, `brake_model='first_order'/'const'`, `target_escape_priority=True/False`,
  `safe_miss_closing_gate=True`, `safe_miss_max_closing_mps=0.05`. Each appears once in the repr. RESULT `arm` and
  `filter_arm` exist.
- **Layout bootstrap (`rule()`, `analyze_confirm.py:79-91`).** The cluster key is `'/'.join(k.split('/')[:2])`, which
  gives the 8 layouts `20/s110` … `205/s114` (both teacher arms together, 128 episodes each). `n_clusters` is recorded.
  Correct.
- **S4 and the sensitivity check.**
  - S4 is `tc_ab <= tc_off` (`:99-100`) and enters the verdict (`:306`).
  - The sensitivity check now also requires OFF vs OFF to pass S4 and "+1 target collision" to fail both S2 and S4
    (`:126-128`). Correct.
  - S2 is now implied by S3 ∧ S4. It is redundant but harmless.
- **pick_pair (`:181-201`).**
  - The original pair is used if both of its runs are fine.
  - Otherwise the rerun pair is used only when every failing original run is kernel-voided and nothing else failed.
  - A rerun pair must have both arms valid.
  - Problems are added only when no pair is used.
  - The logic matches A1 item 4, apart from P3-1.
- **gate_known_bad.py.** It reuses `load()` with the exact known-bad identity and checks the outcome of env 10 and its
  end time within 0.05 s. Exit codes: 0 on pass, 3 on fail.
  - A run with fewer than 11 envs would raise `IndexError` at `:17` rather than FAIL. It cannot pass either way, since
    `load()` also flags 'envs'.
- **run_job_sf.sh / sched.sh.**
  - CUDA jobs now export `CUDA_VISIBLE_DEVICES=0`. `mine()` still classifies them as GPU, because only an empty value
    means CPU.
  - The only other change in sched.sh is its header.

## P1

None.

## P2 (handle or document before the first measured run)

**P2-1: the identity check against HEAD makes the analysis order-dependent and not repeatable.**

- **The code.** `main()` (`:273-280`) requires every run's PLAN `commit` to equal the repository HEAD at analysis time.
  The runner itself requires a clean tree and HEAD equal to the plan commit at the start and end of each run.
- **Mid-run trap.** Any commit made after the first measured run and before the analysis splits the set across two
  commits, and the analysis returns INVALID. Examples: the r2 review copy committed after the known-bad runs, a gate
  note, a WORKLOG line.
- **Not repeatable.** After the record itself is committed (step 4), re-running `analyze_confirm.py` for an audit
  returns INVALID, so the record's verdict cannot be reproduced by the bound script.
- **Fix, either way:**
  - write into A1's execution order: "no commit between the first smoke or known-bad run and the analysis; the r2 review
    copy is committed before the smoke"; and state that the bound verdict is the one computed before the record commit;
  - or pass the run commit explicitly, for example `--run-commit <sha>` recorded at the gate. Then check that all runs
    carry it, that it is an ancestor of HEAD, and that
    `git diff --quiet <sha> HEAD -- motar_vnext aerial_gym docs/.../PREREG_SAFETY_CONFIRM_2026-12-05.md docs/.../PREREG_SAFETY_CONFIRM_A1_2026-12-05.md`
    holds.

**P2-2: A1 states the operating characteristic of S2 alone, but the safety part is now S3 ∧ S4.**

- The statement "S2 passes ≈ 0.54 when rates are equal" now understates how strict the safety part is.
- My Poisson simulation (400,000 draws), with about 6 crashes and 6 target collisions per OFF arm, as the DEV rates
  imply at 1,024:

| AB event rates | P(S2 ∧ S3 ∧ S4 pass) |
|---|---|
| equal (6, 6) | 0.31 |
| DEV-like AB (0, 2) | 0.95 |
| AB +50 % on both | 0.067 |
| AB target collisions doubled only | 0.052 |
| crashes traded for target collisions (0, 6) | 0.56 |

- A1 already says a NOT_CONFIRMED from S2–S4 is weak evidence of harm. Add these numbers so the record reads it
  correctly. The rule is otherwise fixed. This is documentation only.

## P3

- **P3-1: the code and A1 differ on a run that has both a kernel rise and an exception.**
  - A1 item 4: "Any other failure (exception, timeout, cap kill) → INVALID, no rerun."
  - The code treats such a run as kernel-voided and allows the rerun pair (mock: CONFIRMED).
  - The code is deterministic, so there is no analyst freedom, but state in the record that a kernel rise takes
    precedence.
  - A runner that dies from a hardware segfault leaves no RESULT.json and is INVALID with no rerun. That is consistent
    with A1 and conservative.
- **P3-2: unexpected folders in ab/ are ignored silently.** Examples are an unjustified `_rerun1` pair beside a valid
  original, `_rerun2`, or other arms. The verdict uses the correct data, but a breach of "no other runs" would go
  unreported. List every folder that does not belong in `validity` (as a warning, or as INVALID if the record wants
  that).
- **P3-3: a run with an outcome of −1 crashes the analysis.**
  - `load()` maps outcomes through `OC[o]` (`:173`) before the `max_steps` check can mark the run invalid, so −1 (NONE)
    raises `KeyError`.
  - NONE occurs only in truncated runs: `bench.py:715` sets TIMEOUT on the last step of a full episode. For example, a
    smoke run with 30 steps copied into ab/ would crash the analysis instead of giving INVALID.
  - This fails loudly and cannot pass. Use `OC.get(o, 'none')`, or return before mapping when `max_steps` is set.
- **P3-4: the original run's problems are dropped when a rerun pair is used.** `out['pairing'][k]` says only `rerun1`,
  while A1 says voided runs are "kept, recorded". Add the original's `why` list.
- **P3-5: the docstring is stale and `RUNNER_SHA` is unused.**
  - `analyze_confirm.py:11-24` still describes the cluster bootstrap "over the 16 cells", a verdict from S1–S3, and
    S1–S3 sensitivity.
  - `RUNNER_SHA = None` ("set by --expect") is dead code.
  - The script compares the runner hash with the file on disk, not with the A1 table (72f321c6…). Hard-coding the A1
    hashes for sf_runner.py and analyze_confirm.py would close that gap.
- **P3-6: the CPU pinning of the scheduler is documented, not enforced.** It appears in the sched.sh header and A1
  item 10 (r1 P2-9). A one-line self-check in sched.sh would enforce it, for example refusing to start if
  `taskset -pc $$` includes 4 or 5.
- **P3-7: r1 P3-1 (the GPU gate race in the 15 s after a launch) is still open and not mentioned in A1.** It is bounded
  by the 3-own-runner cap.

## Status of the r1 findings

| r1 | status |
|---|---|
| P1-1 folder-name trust | **fixed** (verified by mock_check and by my mocks) |
| P1-2 sensitivity not enforced | **fixed** |
| P2-1 errored run crashes | fixed for error / missing / no-result; residual NONE case = P3-3 |
| P2-2 rerun path | fixed (both arms, once, kernel-only); nuance P3-1 |
| P2-3 known-bad not a gate | fixed procedurally (A1 item 5 + gate_known_bad.py; run manually between two sched.sh calls) |
| P2-4 claim / OC wording | addressed; S3 ∧ S4 joint OC missing = P2-2 |
| P2-5 TC unguarded | fixed (S4) |
| P2-6 seed statement | fixed (A1 item 8 matches my search) |
| P2-7 layout clustering | fixed (8 layouts) |
| P2-8 known-bad scale wording | fixed (A1 item 5 wording; end times within 0.05 s checked) |
| P2-9 scheduler pinning | documented; not enforced = P3-6 |
| P3 (CVD export, labels, full hashes, percentile, scope note, capwatch −1) | addressed in A1 items 7, 10, 11 and the hash table |
| P3 gate race | open = P3-7 |
