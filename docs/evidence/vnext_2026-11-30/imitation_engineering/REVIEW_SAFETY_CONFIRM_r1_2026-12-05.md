# Pre-gate review r1: PREREG_SAFETY_CONFIRM_2026-12-05 (commit 5ef4cf19) and its scripts

Reviewer: independent read-only subagent (Claude Opus 5.5), 2026-12-05. Usage: USAGE_UNKNOWN. I edited nothing in the
repository or the scripts. Checks ran on CPU cores 6-11 only, with no GPU. Scratch files are in the session scratchpad
(mock run folders, simulations).

## Verdict: FAIL

There are two P1 findings, both in `analyze_confirm.py`. Both are cheap to fix. The rule itself is sound. After the
fixes, the prereg should quote the new sha256 of the script and be committed again.

## What I verified

- **sha256 values.** Every value quoted in the prereg matches the file: analyze_confirm 0affa1a3…d5e5, sf_runner
  72f321c6…2c4e, make_plan_sf 023189cd…34f5, run_job_sf 4a1d5932…62ec, sched 2df0ec09…4177, capwatch 12e1f370…10f4.
  Compared with the DEV unit's copies (`~/motar_tmp/vnext_safety_filter_20261205/scripts`):
  - sf_runner differs only in its docstring header.
  - make_plan_sf differs only in the scope names, the added `farm in ('OFF','AB')` check and the prereg hash field.
  - sched.sh and run_job_sf.sh differ only in the unit path `U`.
- **Code between DEV and this run.** `git diff 6164e7ef 5ef4cf19 -- motar_vnext aerial_gym` is one line, in
  `bench_batched.py`, which this path does not use. So the known-bad reproduction is expected to hold.
- **Outcome codes.** The `OC` map matches `outcome_reward.py` (CRASH 0, CONTACT 1, OOB 2, SUCCESS 3, SAFE_MISS 4,
  TIMEOUT 5, FINAL_REACHED 6, TARGET_COLLISION 7). CONTACT cannot occur: the runner asserts `contact_terminal=False`.
  FINAL_REACHED needs `end_at_final`, which is not set.
- **Arm flags.**
  - The flags reach the teacher's filter: bench `filter_cfg` → `pipeline.cfg.filter_cfg` → `teacher.py:184`.
  - Defaults are `brake_model="const"` and `target_escape_priority=False` (`safety_filter.py:205,211`). OFF = `{}`.
  - The scene RNG (`bench.py:329-345`) runs before any filter use, so OFF and AB scenes are identical by construction.
    The analysis check of the scenes is a correct redundant guard.
- **Newcombe method 10 (`analyze_confirm.py:39-55`).**
  - The formula matches Newcombe (1998), including the φ correction `max(ad−bc−n/2, 0)` when ad > bc, and φ = 0 when a
    margin is zero.
  - On the Bentur example used by Fagerland et al. (2014), (1, 1, 7, 12), it gives (−0.5069, −0.0256), which matches
    the published square-and-add interval (−0.507, −0.026).
  - Simulated coverage (20,000 draws each):
    - n = 1024: 0.951 and 0.952, with P(true Δ < lower bound) = 0.024.
    - n = 21: 0.962.
    - n = 60: 0.959.
- **Cluster bootstrap (`:58-63`).** Correct: the cell index is resampled with replacement, the statistic is
  Σdiff / Σn, and the 2.5th percentile is the lower bound. The seed is fixed.
- **Selftest.** `--selftest` prints `selftest OK {"all_as_expected": true} 0.0003 0.0387`.
- **DEV data through the rule.** Applied to the DEV OFF vs AB data (512 pairs), `rule()` gives Δ +4.30 pp, Newcombe
  [+0.91, +7.68] pp, bootstrap [+0.98, +8.20] pp, discordant pairs b = 50 and c = 28, SE 6 → 1.
- **Route-coupling caveat (Pairing caveat section).** The statement is correct and complete:
  - `GTRouteTarget._rng` is one numpy RNG (`moving_target.py:162`), used at the goal draws (`:600-608`).
  - `step()` moves only `active & alive` (`:1099`).
  - The detector and depth noise draw for all N and mask afterwards (`detector_emulator.py:181,197`), so they are not
    coupled.
  - The moving obstacles are a deterministic function of t.
  - The per-episode target speed is drawn at reset, before any arm difference.
  - The "routes identical to earlier termination" diagnostic (`analyze_confirm.py:177-180`) is computed correctly.
- **Run time.** DEV CUDA runs took 366-415 s (timeout 3600 s), with a whole-GPU peak of 5,186 MiB (cap 7,444) and an RSS
  peak of 1.2 GiB (cap 12 GiB). There were no breaches and the kernel count stayed at 0.

## P1 (must fix before any run)

**P1-1: the analysis never checks that a folder holds the run its name claims, so a mislabelled or wrong-size set
passes as valid.**

- **Where.** `load()` (`analyze_confirm.py:119-131`) and `main()` (`:157-183`). Arm, seed, bars and teacher arm are
  taken only from the folder name `b{bars}_s{seed}_{arm}_{OFF|AB}`.
- **What is not compared.** None of the following is compared with the folder name or the prereg:
  - `plan['filter_arm']` and `plan['filter_flags']`, or `res['filter_cfg']`;
  - `plan['seed']`, `plan['bars']`, `plan['arm']`;
  - `plan['n'] == 64`, `plan['episode_s'] == 60`;
  - `plan['scope']`, which must equal `SAFETY_CONFIRM_PREREG` for ab/ and `SAFETY_CONFIRM_KNOWN_BAD` for known_bad/
    (only "≠ SMOKE" is checked);
  - one common `plan['commit']` across all 34 runs;
  - `plan['runner_sha256']` == 72f321c6…;
  - one common `plan['prereg_sha256']`.
- **Why it matters.** The jobs file that maps these values to folders is written later. It is not part of the
  reviewed or hashed material.
- **Demonstrated with mock run folders (CPU):**
  - **Swapped set:** a harmful AB (4 crashes, −5.5 pp) stored under the OFF folder name, with each PLAN.json carrying
    its true `filter_arm`. Result: **CONFIRMED**, valid = true, no problems listed.
  - **N = 32 per cell:** 512 pairs instead of the preregistered 1,024. Result: **CONFIRMED**, valid = true.
- **Fix.**
  - Assert every field above against the folder name and the prereg constants, and add a problem on any mismatch.
  - Require `n_pairs == 1024` and `len(outs) == 64`.
  - Check that `res['filter_cfg']` contains `brake_model='first_order'` and `target_escape_priority=True` for AB, and
    `'const'` and `False` for OFF.
  - Optionally record `target_escape_steps > 0` in AB as a descriptive activation check.

**P1-2: a failed rule-sensitivity check does not make the verdict INVALID, although the prereg requires it.**

- **The rule.** Prereg, "Known-bad control and rule sensitivity": the sensitivity cases "must all be as stated, else
  INVALID".
- **The code.** `valid = not problems and kb_ok and len(off) == 16` (`:203`), and the verdict (`:220`) never reads
  `out['sensitivity']['all_as_expected']`.
- **Demonstrated.** In a mock where the OFF arm has no TIMEOUT, the "+1 target collision" and "+1 crash" cases change
  nothing, so `sensitivity ok False` is printed. The verdict is still **CONFIRMED**.
- **How likely.** With real data (DEV OFF had 160 timeouts out of 512) this is unlikely, but the code does not match the
  rule as written.
- **Fix.** Compute `sensitivity()` before the verdict and use `valid &= sensitivity['all_as_expected']`.

## P2 (should fix or document before the run)

**P2-1: an errored run crashes the analysis instead of producing an INVALID record.**

- **Cause.** For a run with `error != None`, `RESULT.json['result']` is `None`, and `load()` evaluates
  `r['outcome']` (`:127-128`).
- **Demonstrated.** Mock: `TypeError: 'NoneType' object is not subscriptable`. No output JSON is written.
- **Effect.** It fails loudly, so it is not a silent pass, but the prereg promises an INVALID verdict with the problems
  listed.
- **Fix.** Return `ok=False` with empty outcomes when `result` is `None`.
- A missing or non-finite `t_end`, or an outcome of −1 (NONE), would also raise. Map these to problems instead.

**P2-2: the rerun path is not fixed.**

- **What the prereg says.** A kernel-fault rise "voids that run … rerun goes to a new folder". All 34 runs must "end
  without error", and there is "no rerun after seeing results".
- **What the analysis does.** It reads only the fixed paths `ab/<cell>_{OFF,AB}` and `known_bad/<cell>`. A rerun in a new
  folder can be used only if the analyst points the script at it or moves files. That is a degree of freedom after the
  results have been seen.
- **Kernel count.** The count (`sf_runner.py:43-47`) includes any segfault of any process, for example a browser, so a
  voided run is plausible.
- **Not stated.** The prereg does not say:
  - whether the paired arm of a voided run is rerun too;
  - whether a non-kernel failure (a capwatch VRAM kill caused by another process's GPU memory, or a timeout) may be
    rerun, or always makes the unit INVALID.
- **Fix.** Fix it in both the prereg and the code. For example, `ab_rerun/<cell>_<arm>` replaces the original only when
  the original's sole problem is a kernel rise, at most once, with the replacement listed. Every other failure means
  INVALID.

**P2-3: the known-bad control is not a gate before the A/B runs.**

- **What happens now.** Step 3 queues "the 2 known-bad runs first, then the 32 cells". `sched.sh` keeps up to 3 GPU jobs
  in flight and does not wait for or check the known-bad outcome.
- **Why it matters.** If O1 or T1 does not reproduce, the unit is INVALID only after all 32 A/B outcomes have been
  produced and probably seen. Any repeat would then follow seen results.
- **Fix.** Run the two known-bad jobs with a separate jobs file, run the known-bad part of the analysis, and launch the
  32 cells only if both reproduce. Write this order into the prereg.

**P2-4: the claim wording is stronger than what the rule can show.**

- **Success.**
  - The claim says "does not lower success". S1 shows "not lower by 3 pp or more" (non-inferiority, margin −3 pp).
  - Simulated with DEV-like per-cell success rates and about 7.5 % discordance: S1 passes with probability 0.91 at a
    true Δ of 0, 1.00 at +2 pp, and 0.022 at −3 pp.
  - So the prereg's "moderate probability" (at Δ = 0) and "cannot pass" (at −3 pp) are both inaccurate.
- **Safety events.**
  - The claim says "does not raise safety events". S2 and S3 are point comparisons.
  - Pass probability of S2 with Poisson counts:

    | expected SE, OFF | expected SE, AB | P(S2 passes) |
    |---|---|---|
    | 12 | 12 | 0.54 |
    | 12 | 18 | 0.16 |
    | 12 | 24 | 0.03 |
    | 6 | 12 | 0.095 |

  - The DEV OFF rate, 6 per 512, implies about 12 per 1,024, not "about 10".
- **Fix.** State the claim as tested ("success not lower by ≥ 3 pp; no more observed safety events and no more observed
  crashes"). Attach these operating characteristics to the CONFIRMED label, so that CONFIRMED is not read as
  "AB does not raise the event rate".

**P2-5: target collisions alone are not guarded.**

- S2 pools CRASH and TARGET_COLLISION, and only CRASH has its own criterion (S3).
- The DEV pattern of (a) alone would pass both S2 and S3: CRASH 3 → 0, TARGET_COLLISION 3 → 6, so SE 6 → 6.
  The DEV plan called (a) alone MIXED because of its "TARGET_COLLISION ≤ +2" limit.
- This is consistent with the claim's definition of safety events, but it is a deliberate weakening of the DEV rule.
- **Fix.** Either add S4 (TARGET_COLLISION_AB ≤ TARGET_COLLISION_OFF + 2, or ≤ OFF) or state in the prereg that a
  trade of crashes for target collisions passes.

**P2-6: the seed-search statement is inaccurate, although the conclusion holds for this bench.**

- **The prereg says** 110, 111, 112 and 114 have "no hit". It does not record the search pattern.
- **Context-pattern search.** I searched `(seed|seeds|SEED|SEEDS)` within 20 characters of the number over `*.json`,
  `*.md`, `*.py`, `*.sh`, `*.txt` and `*.jsonl` in `~/motar_tmp/vnext_*`, excluding this unit:
  - 110, 111 and 114 each appear in 7 files. All are `vnext_20261202_claude/wm0/out/*.jsonl`: WM0 scene seeds 1..N from
    a separate generator, not `bench.run_batch`.
  - 112 appears in 27 files. All are copies of old-repository documents inside clone folders (`clone_cdf970f`,
    `clone_1cf065d`, `route_fix/verify_src`: kroc2027 prereg, paper drafts). These are the same kind of hit as 113,
    which the prereg excluded. Excluding 113 but keeping 112 is inconsistent.
- **bench-line seeds actually used.**
  - All `PLAN*.json` seed fields: 101-109, 203, 1001 and 5001.
  - Job lines: only 102 and 103.
  - Seed ranges: `range(102,110)` and "seeds 102-109".
  - The worktree's `docs/evidence/vnext_2026-11-30` and `WORKLOG.md` hits for 110-114 are all false positives (step
    counts, byte sizes, `"n": 114`, spec line numbers).
  - The RNG stream offsets (+1,000,003 and so on) cannot alias between seeds 102-114.
- **Conclusion.** 110, 111, 112 and 114 are unused for `bench.run_batch`.
- **Fix.** Record the exact search pattern and the hits with this classification, instead of "no hit".

**P2-7: the cluster bootstrap treats the 16 cells as independent, but cells come in pairs on one scene.**

- `normal` and `gt_search` with the same (bars, seed) share N, seed and the scene layout (and the target routes until
  divergence), so the independent units are 8 (bars × seed) layouts, not 16 cells.
- The prereg calls the bootstrap "robust to the dependence between envs of one run". It is not robust to the dependence
  between the two teacher arms of one layout.
- On DEV data the lower bound moved from +0.98 pp (8 cells) to +0.39 pp (4 layouts). This is not decisive here, but it
  is the same direction of bias.
- With 16 or 8 clusters, the percentile bootstrap also under-covers slightly (a variance factor of about (k−1)/k).
- **Fix.** Either resample the 8 layouts, or state the limitation.

**P2-8: the known-bad control is a reproduction check, not a control at claim scale.**

- The known-bad runs show that the runner, flags and judgement still produce and count O1 and T1 in OFF, which is useful.
- The rule-sensitivity cases do not show that the rule can detect harm at claim scale:
  - "+1 event" fails S2 and S3 by construction, since `≤` is the rule. That tests the code path, not the power.
  - "−31 successes" already places the point estimate at −3.03 pp, beyond the margin.
- The operating characteristics in P2-4 are the real measure of the rule's power.
- **Fix.** Put them in the record and describe the known-bad control as "event detectability / reproduction".
- Optionally, also require that the reproduced `t_end` equals the DEV values (22.3 s and 11.0 s). The DEV OFF identity
  makes this an exact check.

**P2-9: the scheduler and its children are not pinned away from cores 4 and 5.**

- `run_job_sf.sh` pins capwatch and the runner to one core from {0-3, 6-11}, which is correct.
- Nothing pins `sched.sh` itself, `make_plan_sf.py` (it hashes all sources), the `nvidia-smi` and `journalctl` calls,
  or `analyze_confirm.py`. The prereg does not say how sched.sh is launched.
- **Fix.** Launch it as `taskset -c 6-11 nice -n 10 bash sched.sh …`. Children may still narrow their affinity to cores
  0-3 through run_job's `taskset`. State the same for the analysis command.

## P3 (minor)

- **P3-1: "≤ 4 CUDA processes" can be briefly exceeded.**
  - After a launch, `sched.sh` waits only 15 s before checking the gate again. A runner that has not yet created its
    CUDA context is not counted by `nvidia-smi`.
  - The 3-own-runner cap (counted by `pgrep`, which sees the process at once) bounds this, but foreign processes
    starting in that window are not seen.
  - **Fix.** Gate on `M + G_foreign` instead.
- **P3-2: CUDA_VISIBLE_DEVICES is not exported for GPU runs.** PLAN.json records `cuda_visible_devices: '0'`, but
  `run_job_sf.sh` does not export it. This is harmless on a single-GPU host, but the record is inaccurate.
- **P3-3: the runner's scope labels are stale.** sf_runner writes `scope: 'DEV_ONLY'` in START.json and
  `'DEV_ONLY_NOT_QUALIFICATION'` in RESULT.json. It was deliberately kept byte-identical, so say in the record that the
  PLAN.json scope is authoritative.
- **P3-4: the sched.sh header comment still names the DEV plan** (`PLAN_SAFETY_FIX_AB_2026-12-05.md`).
- **P3-5: the prereg quotes truncated hashes (8 + 4 hex).** The record should bind the full sha256 values. They are
  listed above.
- **P3-6: the cluster-bootstrap percentile is not fully specified.** Its interpolation is numpy's default (linear). It
  is fixed by the script hash, but worth one word in the prereg.
- **P3-7: the claim's scope is narrower than the decision's.** The claim covers 20/205 bars and the teacher arms
  `normal`/`gt_search` only. D-2026-12-05-2 would make (a)+(b) the teacher default "for new runs (student data
  generation included)". The record should list the untested configurations, alongside the (b)-on-track NOT_TESTED
  item.
- **P3-8: a capwatch read failure counts as zero use.** `capwatch.vram()` returns −1 when `nvidia-smi` fails, so a read
  failure never triggers a kill.

## Item-by-item answers

1. **Does the rule test the claim, and is it fixed?**
   - It tests a weaker, correctly stated non-inferiority version (P2-4, P2-5).
   - Ties are fixed (`≤` passes; a lower bound of exactly −3 pp passes). Rounding is display only: S1 uses unrounded
     bounds.
   - What is not fixed: missing runs and a failed arm make the unit INVALID, with no rerun path (P2-2), and an errored
     run crashes the analysis (P2-1).
   - Sensitivity is not enforced (P1-2).
2. **Is the analysis correct?**
   - Newcombe, bootstrap, pairing, code mapping and the smoke exclusion (scope plus `max_steps is None`) are correct.
   - Invalid sets can pass through folder-name trust (P1-1).
3. **Are the seeds unused?** Yes for this bench line. The prereg's search statement is inaccurate (P2-6).
4. **Do the arms, scenes and known-bad control work as described?**
   - The runner builds exactly OFF vs AB with only the two flags differing.
   - Scenes are identical by construction.
   - The known-bad control is meaningful as reproduction but is not at claim scale (P2-8).
   - Arm identity is not verified by the analysis (P1-1).
5. **Is the route-coupling caveat right?** Yes; accurate and complete.
6. **Is the machine handled safely?**
   - Run pinning, timeouts (inner 3600 s inside capwatch's own session; outer 3630 s), the RSS and VRAM caps, and the
     kernel counting per run are sound.
   - The scheduler is not pinned (P2-9), and there is a small gate race (P3-1).
