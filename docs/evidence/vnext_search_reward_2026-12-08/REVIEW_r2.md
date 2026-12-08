# Pre-launch review r2 of the search-reward DEV package (committed copy)

- One independent reviewer, Claude Opus 5.5 (`claude-opus-5-5`), fresh context, read-only on the repository.
- Scopes and verdicts:
  - `641bdb06`, the round-1 fixes and pre-data amendment A1: **GO**, no P1 (first report below).
  - `641bdb06..f3d9279e`, pre-data amendment A2 after the user's rule change D-2026-12-08-3: **GO**, no P1 (second
    report below).
- Dispositions of the findings: `WORKLOG.md`, entry "search reward package: smoke r3 of A2, review r2 and the launch
  helper's checks; production launch".
- The two reports below are byte-identical copies of the reviewer's own files. The first report's link to
  `REVIEW_r2_A2.md` refers to the second report in this file.
  - `/home/fair/motar_tmp/vnext_search_reward_20261208/review_r2/REVIEW_r2.md`, SHA-256 `64b0ac3aeaf8cece7d654cf5b637a29ca9367a055a269c5ff4f48fa29de98397`;
  - `/home/fair/motar_tmp/vnext_search_reward_20261208/review_r2/REVIEW_r2_A2.md`, SHA-256 `2048a2ab916caae0b9538e862c9bef7e847cdb8c38bd5d47140881433bded804`.

---

# Review r2: search-reward DEV package at `641bdb06` (round-1 fixes and pre-data amendment A1)

> **Note added 23:49.** The launch commit is now `f3d9279e` (pre-data amendment A2, D-2026-12-08-3).
> - Its delta review is [`REVIEW_r2_A2.md`](REVIEW_r2_A2.md). Its verdict is GO with no P1, and it also gives the status
>   of the findings below.
> - The verdict in this file covers `641bdb06` only.
> - A2 supersedes A1's safety condition, so P2-3 is replaced by `REVIEW_r2_A2.md` P2-1.

- **Reviewer:** independent, fresh context, read-only on the repository. This is the only file I wrote outside my
  volatile scratch folder.
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`).
- **Date:** 2026-12-08, 22:40 to 23:15 KST.
- **Repository:** `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`.
  - HEAD `641bdb06f13b7e6fe6c955c9bfc7f80988606046`, clean (`git status --porcelain` empty).
  - Round-1 commit `567e2728`.
  - All five files in `FILES_AT_REVIEW_START.sha256` match.
- **Scope:**
  - the full diff `567e2728..641bdb06` (9 files, +1,515/−69);
  - the plan and amendment A1, and `REVIEW_r1.md`;
  - the parent libraries on every changed path;
  - CUDA smoke r2 (with smoke r1 for comparison);
  - `launch.sh`.
- **What I ran.** Everything was CPU-only, with `CUDA_VISIBLE_DEVICES=""`, `python -B`, `PYTHONDONTWRITEBYTECODE=1`
  and `PYTHONNOUSERSITE=1`.
  - *While smoke r2 ran (22:40–22:45):* file reads, and two sub-second exact binomial computations on cores 20-23
    at `nice 19`.
  - *After the smoke ended (22:47–23:07, no GPU job):*
    - both test files, on cores 12-15 (`nice 10`, `prlimit` 16 GB);
    - in-memory mutations of the driver and the reward, run against the real tests;
    - a CPU check of the production-only P1 wiring;
    - an independent recomputation of every smoke r2 decision field from the on-disk cells;
    - an isolated run of `launch.sh`'s SHA guard lines.
  - **Worktree check:** `git status --porcelain --ignored --untracked-files=all` was identical (154 ignored entries)
    before my first test run and after my last run.

## Verdict: GO

No P1. A1 is fully specified, implemented exactly in `decide()` and bound by SHA-256. Every round-1 P1 is fixed, and
smoke r2 at `641bdb06` confirms it on CUDA: never-detected counts equal the on-disk nulls, and all 40 cells are
bit-identical to smoke r1.
Three P2s need no change to `641bdb06`:
- a kernel-count check before any resume, in the launch helper;
- a recorded acceptance that an untracked file in the worktree now voids the run;
- reading `SEARCH_BETTER_DEV` as "no significant relative safety increase detected".

## Criteria

| # | Criterion | Status | Evidence (details in the sections below) |
| --- | --- | --- | --- |
| 1 | A1 resolves A-2 without a new misleading label | **PASS**, with P2-3 | Condition fully specified: per density, per event, directional, alpha 0.05. `decide()` `:329-366` and `relative_safety()` `:315-326` implement it exactly. The absolute status is per policy and never enters the label (`:336-344`). Exact operating characteristics at 512 paired episodes per density: a true success gain with equal safety is mislabelled `SEARCH_UNSAFE_DEV` in 2.9–3.9 % of runs. A TC increase of +2 pp at one density is missed in 60–73 % of runs, and +3 pp in 30–49 %. A 1 pp margin rule mislabels 19–34 %; a non-inferiority rule 62–97 %. |
| 2 | Binding and immutability | **PASS** | The plan bytes are unchanged (`3ae2fd58…`). The A1 hash (`ecc50103…`) is checked in `canonical_plan()` `:72-84`, merged there, and checked again by `check_plan` `:128-131`, `:159-160` and `:193-197`; `main` `:795-797` requires both files to be tracked. A1 is recorded in LAUNCH_00/01, STATE and the final record (smoke r2). Resume compares the amendment (`:466`). The four P1 hashes equal the `run_r2` files in cell order and are checked fail-closed (`:673-677`); the production wiring was verified on CPU. Writing A1 after smoke r1 is acceptable (see criterion 2). |
| 3 | Every round-1 finding fixed or accepted | **PASS**, with P3-5 | A-1/B-1 and A-2 are fixed. A-3 to A-8 are fixed in the code, with residuals P2-1, P2-2, P3-2 and P3-4. B-2 to B-5 are accepted as A1 limits; B-6a, b and f are fixed; B-7 is accepted in the WORKLOG. B-6c, d and e are open and not recorded (P3-5). |
| 4 | New code correct; cannot waste or void the run | **PASS**, with P2-1 and P2-2 | Each new path is correct (time limit, copy, verdicts, boot check, P1 hashes, NaN). Smoke r2 equals smoke r1 bit for bit, so the computation has not regressed. One behaviour change can void the run (P2-2). One host-fault gap remains (P2-1). |
| 5 | New and changed tests are non-vacuous | **PASS**, with P3-1 | 17/17 and 8/8 OK. Every rejection has a positive control. 11 of 15 driver mutations are killed, and the new bench test kills a wrong-scale mutant that the older tests miss. The four survivors are gaps where the code is correct (P3-1). |
| 6 | CUDA smoke r2 | **PASS** | PAUSED_DEV → COMPLETE; kernel 0 → 0 in both legs. Every never-detected count equals the nulls on disk (final 16/15/15; validations 2/6, 3/5, 3/6). The new decision fields are present. Both arms start from the SHA-checked copy. boot_id and A1 are recorded. P2 is equal. All 40 cells equal smoke r1's. |
| 7 | Operational readiness of `launch.sh` | **PASS**, with P3-2 | The `run` mode reproduces the plan's command, limits and output folders. The SHA guard refuses wrong SHAs but accepts `HEAD` and branch names (P3-2). The P2-1 resume check belongs here. |

## Findings

### P1 (must fix before the 6.5 h launch)

None.

### P2-1. A fault that kills the driver without an ABORT record is absorbed into the next launch's kernel baseline (residual of A-6)

**Where.**
- `tools/vnext_search_train.py:816-822`: `check_boot` compares boot ids only. Each launch then takes a fresh
  `before = SRD.kernel_snapshot(...)`.
- `:850` and `:863-865` compare only with that launch's own `before`.
- Nothing compares the count with the previous launch's count.

**Failure scenario.**
1. The driver dies without writing `LAUNCH_xx_ABORT.json`. Ways this happens:
   - it segfaults (this host's documented fault mode; the kernel logs a `segfault` line);
   - it is SIGKILLed 30 s after SIGTERM;
   - the watchdog calls `os._exit(86)` (`tools/vnext_success_replay.py:60-70`). The watchdog's
     `ABORT_watchdog_*.json` is not a `LAUNCH_*_ABORT.json`, so `start(resume=True)` allows a resume.
2. `launch.sh resume` starts the next launch in the same boot, so `check_boot` passes.
3. The new baseline already contains the fault line.
4. The run completes with no fault on record, although AGENTS.md says a rise in the count voids the run.

**Fix (no change to the commit).**
- In `launch.sh`, for `resume` and `smoke-resume` only, count the matching lines
  (`Machine check|segfault|general protection`) in the newest `$OUT/launch_NN.before.kernel.log`. That file is the
  full journal the driver saved at that launch's start.
- Count the same lines in `journalctl -k -b 0` now, and refuse to launch if the count is higher.
- This is exact: every launch that ended cleanly verified count == its `before`, so any rise means a fault after the
  last check.
- Until this check exists, a person must compare the two counts before every resume.
- In a later driver version: put the count in `LAUNCH_xx.json` and check it in `check_boot`.
- The first launch is not affected, so this does not block the launch.

### P2-2. A-5 side effect: an untracked, non-ignored file in the worktree now voids the run

**Where.**
- `checked()` (`:848-849`) raises `INVALID_SOURCE: frozen source changed` whenever `SI.source_state()` changes. That
  state includes `clean`, from `git status --porcelain`, which counts untracked files
  (`tools/vnext_student_imitation.py:84-85`).
- `abort_verdict()` (`:755-763`) now keeps that token even when the tracked-file manifest is unchanged.
- `start(resume=True)` (`:458-462`) then refuses to resume.
- At `567e2728` the same abort was `INCOMPLETE_DEV`, because the verdict came from the manifest. A resume was possible
  once the file was removed, and review r1 (A-9) called that policy-correct.
- The plan's own freeze definition is "alltracked bytes +HEAD fixed".

**Failure scenario.**
- Any session creates a non-ignored file in the worktree during the 6.5 h run. A natural example is the committed copy
  `docs/evidence/vnext_search_reward_2026-12-08/REVIEW_r2.md`, written early "to commit after the run".
- At the next event boundary the run becomes void and cannot be resumed.
- Finished bytecode caches are not a hazard. `*.pyc` (`.gitignore:1`) is ignored at every depth, and `*/__pycache__/`
  (`:17`) at depth 1 only. I checked this with `git check-ignore` on nested paths.
- One small gap remains. Python 3.8.20 writes each `.pyc` to a temporary `<name>.pyc.<id>` and then renames it.
  - `git check-ignore -v --no-index` reports `motar_vnext/imitation/__pycache__/student.cpython-38.pyc.140234` as not
    ignored. Depth-1 temporaries are ignored by `:17`.
  - So another process that imports the worktree's modules without `-B` could flip `clean` for an instant.
  - This is negligible, but it is one more reason that any Python touching the worktree during the run must use `-B`.

**Fix.** Choose one before launch.
- **(a) Accept and record it** in the WORKLOG or runbook: nothing may be created in the worktree until the run ends.
  - Copy review files into the repository only after the run.
  - Or commit them before launch, check that `git diff --name-only 641bdb06 HEAD` lists only docs and `WORKLOG.md`,
    and launch that docs-only commit.
- **(b) Change the driver later:** raise `INVALID_SOURCE` only when the manifest or HEAD changed, and raise
  `INCOMPLETE_DEV` (remove the file, then resume) when only `clean` changed. This changes the commit, so it needs a
  new smoke.

(a) is sufficient for this DEV run.

### P2-3. `SEARCH_BETTER_DEV` means "no significant relative safety increase detected", and the rule misses moderate increases

**Where.** A1 `decision.SEARCH_BETTER_DEV` (worded "SEARCH is not less safe than CTRL") and `relative_safety()`
`:315-326`.

**Numbers.** These are exact; the model and full tables are under criterion 1.
- The setting: 512 paired episodes per density, CTRL TC 3.7 %, and the two arms' TC events largely independent (as
  observed between parent checkpoints).
- A SEARCH TC increase at one density is detected with probability:
  - 0.27–0.40 for +2 pp;
  - 0.51–0.70 for +3 pp;
  - 0.74–0.90 for +4 pp.
- So a SEARCH with TC 5.7 % against CTRL's 3.7 % at one density (+54 % relative) is still labelled
  `SEARCH_BETTER_DEV` in 60–73 % of runs.

**Training-run variance is outside the test.**
- Under the same reward, the parent lineage's TC at 205 bars went from 3 to 10 of 256 between k18 and k24 (0 vs 7
  discordant, exact McNemar p = 0.016).
- A one-seed difference between the arms can therefore come from divergence rather than from the reward.
- The same applies to the primary success comparison; the plan already lists this limit as "one seed".

**Fix (no change to the commit or to A1).** In the result record, the WORKLOG and any summary:
- write "no significant relative safety increase detected (per density, CRASH and TC)", never "equally safe";
- quote, next to the label, the per-density `relative_safety[d][event]` counts, `diff` and p, and the per-policy
  absolute status;
- state the detectable size given above.

### P3

**P3-1. Test gaps.** The code is correct by reading and by the smoke recomputation; each gap is a mutation that
survives the tests.
- **M2:** `test_decision_labels` uses a single density, so computing the relative test over pooled densities also
  passes. Add a two-density case in which SEARCH is worse at one density only.
- **M3:** no test resumes with a different amendment.
- **M4:** no test shows that the arms load the copy rather than the original. For example, delete the original after
  `start()` and run to the end.
- **M15:** the out-of-bound loop in `test_reward_audit_term_set_is_checked` asserts only `ValueError`. Assert the
  `INVALID_PARITY: P3` token on the direct search-bound failure too.
- **VALIDATION.json:** no CPU test checks its `detection` field. I verified it on smoke r2 instead.

**P3-2. `launch.sh:12` accepts symbolic refs as the reviewed SHA.**
- `launch.sh run HEAD`, `vnext/dev` or `HEAD~0` all pass after any later commit, which defeats the guard (tested in
  isolation, below).
- **Fix:** check the argument against `^[0-9a-f]{7,40}$` before `rev-parse`.

**P3-3. A refused resume leaves little record.**
- `check_boot` raises before the `try` (`:817`), so no `LAUNCH_xx_ABORT.json` is written and `CURRENT_STATUS.json`
  keeps the previous verdict. The refusal appears only in the launch log.
- The message says "a person must review before any resume", but no override exists: a reboot voids the run, and a new
  folder is needed.
- This is acceptable for DEV; say so in the runbook.

**P3-4. Time-limit residual.**
- An event that starts just before 31,800 s can still be SIGTERMed at the 32,400 s hard limit. The abort is
  `INCOMPLETE_DEV` and resumable, and the partial event is renamed on resume.
- The final test takes about 1 h, so it is at risk only if it starts after about 28,600 s. That needs a run at least
  40 % slower than the 6.5 h estimate.
- Optional fix: do not start an event when the elapsed time plus its expected length exceeds the hard limit minus a
  margin.

**P3-5. Unrecorded acceptances and a promised check.**
- B-6c (no hand-computed detection during SCAN), B-6d (no per-step audit on CUDA) and B-6e (the 6-term float32 replay
  runs only on CUDA) are neither fixed nor listed in A1 or the WORKLOG.
- A1 promises a cross-arm `scene_digest` comparison per (kind, k, cell) after the run.
- Record the three acceptances in the results WORKLOG entry, and do the comparison in the results review.

**P3-6. P1 reference hashes are checked late.**
- They are checked only after the four CTRL validation cells, about 10–12 minutes in (`:673-677`).
- A missing reference file raises `FileNotFoundError`, which becomes `INCOMPLETE_DEV`, not `INVALID_PARITY`.
- A launch-time check in `main()` would fail before any GPU work. The CPU wiring check below shows the binding is
  correct today.

## Evidence by criterion

### 1. Amendment A1 and the decision rule

**Specification, checked against the code.**

| Element | A1 | Code |
| --- | --- | --- |
| Per density | "at each density", `per_density: true` | `for d in dens` (`:319`); `dens` = the final-test densities (`:331`) |
| Per event | CRASH and TARGET_COLLISION "separately", `events: [crash, target_collision]` | `SAFETY_EVENTS` (`:312`); `check_plan` pins the list (`:195`) |
| Directional | "SEARCH-only > CTRL-only" | `test['only_a'] > test['only_b']` (`:324`); `a` = SEARCH (`:322`) |
| Test and alpha | exact two-sided McNemar, alpha 0.05 | `RC.paired` → `SI.mcnemar_exact`, compared with `rule['safety_condition']['alpha']` (`:334`); `check_plan` requires 0 < alpha < 1 (`:194`) |
| Episodes | paired final test, prior-route exclusions removed | outcomes from `episodes()` (`:289-291`); identical exclusions enforced by the pairing signature (`:736-740`) |
| Combination | BETTER needs all four tests "not less safe"; any failure → UNSAFE | `less_safe = any(...)` (`:335`); label (`:343-344`); the primary is unchanged (`:333`, `:341-342`) |
| Absolute 2 % | per policy, reported, never decisive | `absolute` over INITIAL, CTRL and SEARCH (`:336-340`); not used in `label` |
| Reported | counts, rates, difference, McNemar | `n, a, b, only_a, only_b, diff, mcnemar_exact_p` plus `search_rate, ctrl_rate, search_less_safe` |

- There is no multiplicity adjustment: four directional tests, and any one makes the label UNSAFE. The A1 text states
  this.
- The outcome field is `per_env.outcome` (watch_v1), as for the absolute rates. The text leaves this implicit; it is
  not ambiguous in practice.
- Unit tests kill the old absolute rule (M5), a test without direction (M6) and a test without p (M7).
- Smoke r2: every `relative_safety` and `absolute_safety` field recomputes exactly from the disk records.

**Operating characteristics.** Exact computation (`oc.py`, `ni.py`; the core model is in the appendix).
- **Model.** For each of the n = 512 episodes per density, (S, C) are the two arms' event indicators, with
  P(S) = pS, P(C) = pC and P(S and C) = q.
- The number of discordant pairs D follows Bin(n, pS + pC − 2q).
- Given D, the CTRL-only count follows Bin(D, (pC − q)/(pS + pC − 2q)).
- **Base rates.** At k24 validation, TC was 9/256 (170 bars) and 10/256 (205 bars), and CRASH 1/256 at each density.
- **Overlap.** In the parent `run_r2` validations (the same 512 episodes at k6, k12, k18 and k24), the TC events of two
  checkpoints 6–18 updates apart share 0.1–0.5 of each arm's events. Examples:
  - k12 vs k24: 5 and 9 shared 2 at 170 bars; 7 and 10 shared 3 at 205 bars;
  - k06 vs k24: 5 and 9 shared 1.

  Overlaps 0, 0.25 and 0.5 below cover this range.

| Event and base rate | Overlap | E[discordant] | A1: false "less safe" per test | 1 pp margin | 2 pp margin |
| --- | --- | --- | --- | --- | --- |
| TC 3.5 % | 0 / 0.25 / 0.5 | 35.8 / 26.9 / 17.9 | 1.65 / 1.50 / 1.44 % | 17.8 / 14.3 / 9.6 % | 4.0 / 2.1 / 0.7 % |
| TC 3.9 % | 0 / 0.25 / 0.5 | 39.9 / 30.0 / 20.0 | 1.72 / 1.54 / 1.47 % | 19.1 / 15.7 / 10.8 % | 4.8 / 2.8 / 1.0 % |
| TC 5 % | 0 / 0.25 / 0.5 | 51.2 / 38.4 / 25.6 | 1.84 / 1.70 / 1.49 % | 22.1 / 18.7 / 13.8 % | 7.1 / 4.5 / 1.9 % |
| CRASH 0.4 % | 0 / 0.25 / 0.5 | 4.1 / 3.1 / 2.0 | 0.27 / 0.11 / 0.02 % | 0.41 / 0.15 / 0.03 % | 0 |
| CRASH 1 % | 0 / 0.25 / 0.5 | 10.2 / 7.7 / 5.1 | 1.11 / 0.87 / 0.46 % | 4.2 / 2.4 / 0.8 % | ≈ 0 |

**False `SEARCH_UNSAFE_DEV` when SEARCH has a true success gain and equal safety.** Four tests: TC 3.5 % and 3.9 %, and
CRASH 0.4 % twice.

| Rule | Overlap 0 | Overlap 0.25 | Overlap 0.5 |
| --- | --- | --- | --- |
| **A1** | **3.9 %** | **3.2 %** | **2.9 %** |
| 1 pp margin | 34 % | 28 % | 19 % |
| 2 pp margin | 8.6 % | 4.8 % | 1.6 % |
| 3 pp margin | 1.2 % | 0.4 % | 0.05 % |
| Non-inferiority, 1 pp | 97 % | 95 % | n/c |
| Non-inferiority, 2 pp | 74 % | 62 % | n/c |
| Non-inferiority, 3 pp | 35 % | 20 % | n/c |

Notes: non-inferiority means the one-sided 95 % Wald upper bound of the paired difference must be ≤ the margin. n/c
means not computed.

**Power at one density.** CTRL TC 3.7 %; SEARCH's additional events fall in episodes where CTRL has none.

| Increase | A1 (overlap 0 / 0.25 / 0.5) | 2 pp margin (same overlaps) |
| --- | --- | --- |
| TC +1 pp | 0.09 / 0.10 / 0.13 | 0.21 / 0.18 / 0.14 |
| TC +2 pp | 0.27 / 0.32 / 0.40 | 0.48 / 0.48 / 0.48 |
| TC +3 pp | 0.51 / 0.60 / 0.70 | 0.75 / 0.77 / 0.80 |
| TC +4 pp | 0.74 / 0.82 / 0.90 | 0.91 / 0.93 / 0.95 |
| TC +5 pp | 0.89 / 0.93 / 0.97 | 0.97 / 0.98 / 0.99 |
| CRASH (CTRL 0.4 %) +1 / +2 / +3 pp | 0.27 / 0.74 / 0.95 | 1 pp margin: 0.44 / 0.90 / 0.99 |

- If the increase occurs at both densities, A1 detects +2 pp with probability 0.47–0.64 and +3 pp with 0.76–0.91.
- The smallest discordant splits that fire: SEARCH-only ≥ 6 vs 0, ≥ 8 vs 1, ≥ 10 vs 2, ≥ 12 vs 3, ≥ 13 vs 4 and
  ≥ 15 vs 5.

**Judgement: acceptable for a DEV label.**
- It removes A-2: under the old rule a SEARCH success win was labelled UNSAFE with near certainty (review r1:
  P ≈ 3e-4 of meeting the 2 % bar at both densities).
- It keeps the false-UNSAFE rate near 3–4 % whatever the base rate and the overlap.
- A fixed margin does not control that rate:
  - 1 pp mislabels 19–34 % of runs;
  - 2 pp is comparable (2–9 %), but its error depends on unknown quantities, reaching 7 % per TC test at a 5 % base rate;
  - 3 pp has lower power than A1 for small increases.
- Non-inferiority is unworkable at 512 episodes per density.
- The price is low power. That calls for wording (P2-3), not a different rule.

### 2. Binding and immutability

**Plan bytes.**
- `PLAN_SEARCH_REWARD_2026-12-08.json` is `3ae2fd58…`, equal to `PLAN_SHA256` (`:55`); the `.md` is `b7212589…`.
- `git diff 567e2728 641bdb06` touches neither file, and nothing under `motar_vnext/`.
- The test asserts the plan JSON has no `amendment` key (`tests/test_vnext_search_train.py:210`).

**Amendment binding.**
- The file is `ecc50103…`, equal to `AMENDMENT_SHA256` (`:58`).
- `canonical_plan()` (`:72-84`) checks both hashes and that A1 `amends` this exact plan path and SHA. It then merges
  `decision`, sets `k24_reference.sha256`, and adds `amendment` (id, path, sha256).
- `check_plan` compares the whole plan with this merge as canonical JSON (`:128-131`). It also requires four reference
  hashes (`:159-160`) and pins the rule id, the alpha range, the event list and the cap keys (`:193-197`).
- `main()` requires both files to be tracked (`:795-797`).
- A changed A1 hash raises an error (test `:211-212`). Setting any key of `decision`, `k24_reference` or `amendment`
  to `None` is rejected (test `:199-204`).

**Records (smoke r2).**
- `LAUNCH_00.json` and `LAUNCH_01.json` carry `amendment`, an `effective_plan` with
  `safety_condition.id = relative_paired_mcnemar_v1`, and four reference hashes.
- `STATE.json` and `final/final_test_RESULT.json` carry the same `amendment`.

**Resume.**
- `:464-467` refuses a different amendment.
- Smoke r2 leg 2 exercised the accepting path.
- No test exercises the refusal (M3, P3-1). A different amendment would also mean a different source SHA, which the
  same condition refuses first.

**P1 reference records.**

| Cell | `sha256sum` of `run_r2/W/validation_k24_W_<i>/RESULT.json` | `p1_reference_sha256[i]` |
| --- | --- | --- |
| 0 | `d1f7f42ebb86013282e1dbdba982b153a5d859ec7464534e81f4edb4a2f1861d` | equal |
| 1 | `35181306f203f4263d19d7df7ade615cd2bec6632df4cd7daf15aff27bb5619e` | equal |
| 2 | `1f43efdff6fef6f95bcc11c2016b048aee45187337dd7d53918e94f95a521090` | equal |
| 3 | `31782fc16cbd222b7a7f7e09cd84fbbc3a3cec485beae0390aa75e07fece3ace` | equal |

- **Fail-closed.** A wrong or missing binding raises `INVALID_PARITY: P1 reference cell <i>` (`:674-677`; test
  `:444-449`; mutation M8 is killed).
- **Production wiring** (`p1_wiring.py`), which neither the smoke nor the tests exercise:
  - with `smoke=False` and no injection, `check_plan` accepts the plan, and the Runner uses the plan's reference
    pattern and the four bound hashes;
  - with byte copies of the references in place as the CTRL cells, P1 returns `REPRODUCED` and records the four
    hashes;
  - a swapped copy (cell 1 in slot 0) raises `INVALID_PARITY: P1 reference cell 0 is not the record bound by SHA-256`.
- **Smoke mode** sets `k24_reference = None` (`:439-440`), so P1 is `SKIPPED_SMOKE` and the hashes go unused.

**An amendment after a smoke: acceptable.**
- The only data before A1 was smoke r1: 8 environments, 120 steps (12 s), 32 episodes per policy.
- Smoke r1 used smoke seeds only: scene seeds from 149201, and event seeds 149400–149403 and 149499. It used none of
  the production seeds.
- Its safety outcomes (1 TC of 32 for INITIAL and SEARCH, 0 for CTRL, at a 12 s horizon) say nothing about production
  rates.
- A1's motivation is the parent's k24 validation, already reported in `RESULT_WATCH_V1_K24`, and the decision uses the
  fresh seeds 147001/147002.
- The rule change was proposed by an independent reviewer (A-2), not fitted to data. No production folder (`run/` or
  `tb/`) exists.

### 3. Round-1 findings, checked in the code

| Finding | Status at `641bdb06` | Evidence |
| --- | --- | --- |
| A-1 / B-1 (P1): never-detected episodes counted as detected | FIXED | `episodes()` `:280-298` and `detection_times()` `:301-309`. Mutation M1 fails 2 tests. Smoke r2 counts equal the nulls on disk (criterion 6); smoke r1 recorded 0 for each. |
| A-2 (P1): the absolute 2 % rule | FIXED by A1 | Criterion 1 |
| A-3: time limit checked after an event | FIXED; residual P3-4 | `run()` `:531-532`, `time_left` `:841-844`, test `:630-642`. M11 is killed: under the old placement, `update_k26_SEARCH/` would exist. |
| A-4: SEARCH needs the parent's file about 3.3 h in | FIXED | `start()` `:484-500`. Smoke r2 STATE: `initial.state.path` = `smoke_r2/initial_k24_state.pth`, whose SHA I recomputed as `79cde655…`. Test gap M4 (P3-1). |
| A-5: some INVALID aborts stayed resumable | FIXED; side effect P2-2 | `abort_verdict` `:755-763`, resume check `:458-462`, P3 wrapping `:261-269`. Tests `:417-423`, `:596-617`. M9, M10 and M14 are killed; M15 survives. |
| A-6: a reboot hides a fault | FIXED for reboots; residual P2-1 | `check_boot` `:766-773`, `main` `:815-820`. The test covers the first launch, the same boot, another boot and a missing id (`:618-628`). M12 is killed. |
| A-7: P1/P2 coverage; P1 references unbound | Binding FIXED; coverage ACCEPTED as an A1 limit | Criterion 2. The post-run `scene_digest` comparison is still to do (P3-5). |
| A-8: the launch helper takes any HEAD | FIXED; P3-2 | `launch.sh:10-13` |
| A-9: operational hazards | Informational; the untracked-file case changed | P2-2 |
| B-2: offset at the end of SCAN; B-3: device-to-host sync; B-4: spinning versus searching; B-5: inert config fields | ACCEPTED as A1 limits | Yaw rate and path length are NOT_RECORDED (A1). |
| B-6: test gaps | a, b and f FIXED; c, d and e OPEN and unrecorded (P3-5) | The new `test_term_magnitude_on_bench_rows` (`tests/test_vnext_search_reward.py:212-235`) kills a 2k-scale mutant that the older semantics test misses. Item e is covered on CUDA: the smoke r2 SEARCH audit passes with 6 terms in `exact_sequential_float32`. |
| B-7: `P1_CONTROL.json` binds the `567e2728` driver | ACCEPTED (WORKLOG) | `parity()`, `load_record()` and `P1_KEYS` are unchanged in the diff; `p1_control.py` uses only these. |

### 4. The new code paths

**Time limit.**
- Checked in `run()` before every event not yet completed, including skipped events and the final test (`:529-532`).
- It raises `TimeoutError('INCOMPLETE_DEV: … before <eid> (resumable)')` before writing any output, so there is
  nothing to rename on resume.
- An event that ends after 31,800 s is admitted. Residual: P3-4.

**Initial copy.**
- In order: `disk_guard(out, size + 5 MB)`; then `shutil.copyfile`; then `load_full` checks the copy's SHA against
  the plan's (`tools/vnext_reward_contrast.py:411-413`); then the actor digest (`:491-492`).
- Both arms' first checkpoint reference is the copy (`:499`).
- **Rotation** (`:565-576`) deletes only `updates[*].checkpoint` paths that are no arm's current checkpoint.
  - The copy can enter `updates` only through a safety stop at k25.
  - It then stays that arm's current checkpoint, so it is never deleted.
  - In smoke r2 the k25 states were rotated, and the copy and the k26 states were kept.
- **Resume** reads references from STATE and never touches the copy.
- **Disk:** the copy is 9.1 MB.
- **Failures:** a partial copy fails closed on its SHA; a crash before `STATE.json` exists leaves a non-resumable
  folder at minute 0.

**`abort_verdict`.**
- Precedence:
  1. A host fault (`host_fault is not False`, so `UNVERIFIED` counts) → `INVALID_HOST`.
  2. A changed or unreadable source (`source_equal is not True`) → `INVALID_SOURCE`.
  3. Otherwise, the first `INVALID_[A-Z]+` token in `repr(exc)`.
  4. Otherwise, `INCOMPLETE_DEV`.
- Every token on the run path matches the regex in full: `INVALID_HOST`, `SOURCE`, `PARITY`, `RULE`, `PAIRING` and
  `EXCLUSIONS`, across `tools/vnext_search_train.py`, `vnext_watch_train.py`, `vnext_reward_contrast.py` and
  `vnext_success_replay.py`.
- Every P3 failure in `WT.reward_audit` is a `ValueError`, so the wrapper covers it.
- The `SystemExit` raised by SIGTERM maps to `INCOMPLETE_DEV`.
- Resume refuses any `INVALID_*` verdict (`startswith`).
- Side effect: P2-2.

**`check_boot`.**
- It runs before `LAUNCH_xx.json` is written, so a refused resume does not use up a launch number and is refused
  again on every retry. P3-3 covers the missing record.
- The fault-count kernel pattern is identical in `RC.KERNEL_PATTERN` and `SRD.kernel_snapshot`.
- Residual: P2-1.

**P1.** Production wiring was verified on CPU (criterion 2).

**`episodes()` and `detection_times()`.**
- NaN (in memory) and `None` (on disk) both mean never detected, and both are stored as `None`. `episodes([memory])`
  equals `episodes([disk])` (test `:484`).
- The non-finite branch of `detection_times` cannot be reached through `episodes()`. M13 survives; the branch is
  defensive.

**Regressions since `567e2728`.**
- **Computation: none.**
  - Smoke r2 and smoke r1 share seeds. All 40 cells (CTRL, SEARCH and final) are equal in every P1 key and in both
    diagnostic keys.
  - The final CTRL and SEARCH full states have identical SHA-256 in both smokes.
  - The three final actor digests are equal.
- **Behaviour change:** P2-2.
- The new `decide()` ran end to end in smoke r2 with the production cell structure (2 densities × 4 cells). An
  exception there would in any case cost only the final test, which can be resumed.

### 5. Tests

- `tests/test_vnext_search_train.py`: 17/17 OK in 7.9 s. `tests/test_vnext_search_reward.py`: 8/8 OK in 115 s.
- **Positive controls for each rejection:**
  - resume after `INCOMPLETE_DEV` succeeds, while each `INVALID_*` is refused (`:389-391`);
  - a correctly bound P1 gives `REPRODUCED`, while a wrong or missing binding is refused (`:437-449`);
  - the verdict cases include `INCOMPLETE_DEV`;
  - the boot check passes on the first launch and in the same boot;
  - after the time limit, a resume finishes the run;
  - decision: UNSAFE for 10 vs 0 events, against BETTER for 3 vs 0, for fewer events, and for "above 2 % but equal";
  - never-detected counting, against an all-detected record;
  - the magnitude test guards against vacuity (mass > 0 on SCAN rows, on rows after a detection and on paying rows)
    and has a doubled-scale negative control.
- **Mutations.** Applied in memory only (`exec` of edited source patched onto the imported module, no file changed)
  and run against the real tests.

| Mutation | Result |
| --- | --- |
| M1 `episodes()` back to `567e2728` | killed (2 tests) |
| M2 relative test pooled over densities | **survives** (P3-1) |
| M3 resume amendment check removed | **survives** (P3-1) |
| M4 arms start from the original path; the copy is still made and recorded | **survives** (P3-1) |
| M5 the old absolute rule decides | killed |
| M6 direction ignored | killed |
| M7 p ignored | killed |
| M8 P1 hash check removed | killed (2 subtests) |
| M9 abort token ignored | killed (3 subtests) |
| M10 resume refused only for the three old verdicts | killed (3 subtests) |
| M11 time check after the event | killed |
| M12 boot check disabled | killed |
| M13 `detection_times()` back to `567e2728` | survives (unreachable branch) |
| M14 no `INVALID_PARITY` wrapper on `WT.reward_audit` | killed |
| M15 search-bound message without the token | **survives** (P3-1) |
| R1 search term at 2k | killed by the new magnitude test only; the older semantics test passes it |
| R2 pays during SCAN | killed (both bench tests) |
| R3 pays after a detection | killed (both bench tests) |
| R4 cap removed | survives both bench tests (the cap never binds in 120 steps); killed by `test_hand_computed_sequence` |

### 6. CUDA smoke r2 (`smoke_r2/`, commit `641bdb06`, clean tree in both launches)

**Legs.**
- Leg 1, `smoke_smoke_r2_20261208_223925.log` (52 lines): `PAUSED_DEV` after `update_k25_SEARCH`.
- Leg 2, `smoke-resume_smoke_r2_20261208_224130.log` (114 lines): `COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW`.
- Logs: 0 tracebacks and 0 lines with "error"; the only warnings are `torch.load` `FutureWarning` lines (20 and 52).
- No CPU was offline.

**Host and resources.**
- Kernel counts 0 → 0 in `LAUNCH_00_DONE` and `LAUNCH_01_DONE`, and 0 now.
- Watchdog peaks: GPU 1,228 / 1,218 MiB; RSS 1.74 / 1.68 GiB; minimum available RAM 19.3 GiB; minimum free disk
  10.40 GB.

**Events.**
- 8 events in plan order, with event seeds 149400–149403 and 149499.
- Wall times: validations 38.3, 35.7 and 37.9 s; updates 8.8–12.1 s; final test 214.1 s.

**Never-detected counts.** Recomputed by `verify_smoke.py` from each cell's `RESULT.json`, with prior-route exclusions
removed (the smoke had none).

| Record | Recorded | `null` on disk |
| --- | --- | --- |
| final, INITIAL | 16 | 16 |
| final, CTRL | 15 | 15 |
| final, SEARCH | 15 | 15 |
| validation k24 CTRL, 170 / 205 bars | 2 / 6 | 2 / 6 |
| validation k26 CTRL, 170 / 205 bars | 3 / 5 | 3 / 5 |
| validation k26 SEARCH, 170 / 205 bars | 3 / 6 | 3 / 6 |

These also recompute exactly from disk:
- the never-detected timeouts (16 / 15 / 15);
- the detected and censored medians and the censored means;
- the outcome counts;
- `never_detected_search_vs_ctrl`;
- the primary test;
- every `relative_safety[d][event]` (n, a, b, discordant counts, p, rates, flag);
- every `absolute_safety` status;
- the `per_env` copies inside each `VALIDATION.json`.

Smoke r1 had recorded 0 for each of these counts.

**New decision fields.** All present: `safety_rule`, `search_less_safe_than_ctrl` (false), `relative_safety`
(170 and 205 × crash and TC), and `absolute_safety`.
- INITIAL and SEARCH: `SAFETY_ABOVE_2PCT` (1 TC of 16 at 170 bars). CTRL: `SAFETY_OK`.
- The label is `NO_DETECTED_DIFFERENCE_DEV`.

**Initial copy.**
- `initial.state.path` is the copy; its SHA equals the plan's; `copied_from` is the `run_r2` path.
- P2 shows the two arms' k25 collections are equal.
- Both arms' final states are byte-identical to smoke r1's, whose arms loaded the original, so the copy changes
  nothing.

**boot_id and amendment.**
- boot_id `4cef7f90-7775-478d-bc61-6e68d2a56e38` is in both LAUNCH files and equals the current boot.
- The amendment is in LAUNCH_00, LAUNCH_01, STATE and the final record.

**Parity.**
- P2 is equal on all four keys; P1 is `SKIPPED_SMOKE`.
- The first-batch audits PASS in `exact_sequential_float32`, with 5 terms for CTRL and 6 for SEARCH. SEARCH's
  per-episode search sums range from 0 to 0.388, 5 of 8 are positive, and none reaches the cap.

**Byte-identical to smoke r1:** the leg-1 log (`01cfe3ae…`) and the P2 record (`b2dc9535…`).

### 7. Launch helper

- **The `run` mode** (`launch.sh`, `9cca7ef8…`) runs
  `timeout -k 30 32400 nice -n 10 taskset -c 0-3,6-11 prlimit --as=60000000000 env PYTHONPATH=<worktree> PYTHONNOUSERSITE=1 OMP/MKL/OPENBLAS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8 python -B tools/vnext_search_train.py --out …/run --tb-root …/tb --expected-sha <HEAD>`.
  That matches the plan's command, hard limit and output folders.
- **Shell details:**
  - An empty `EXTRA` array under `set -u` is safe in bash 5.0.17 (checked).
  - `nohup setsid` detaches the job; `$!` is the `timeout` PID.
  - The kernel count and the offline CPU list are saved beside the log.
  - The helper refuses to start while another vNext driver runs.
- **Reviewed-SHA guard** (lines 6-16, run in isolation; nothing launched):
  - refused: an empty argument, `0000000` and `567e2728`;
  - accepted: `641bdb06` and the full SHA;
  - also accepted: `HEAD`, `vnext/dev` and `HEAD~0` (P3-2).
- **State at 23:07:**
  - 9.7 GB free disk; the launch needs 3.5 GB.
  - No `run/` or `tb/` folder exists.
  - No vNext driver is running, and neither is the coordinator's CPU test family, which also ran on the run's cores
    0-3 and 6-11.
- **Launch:** `launch.sh run 641bdb06f13b7e6fe6c955c9bfc7f80988606046`. If a docs-only commit lands first, apply
  P2-2 (a).

## SHA-256 of the files reviewed

**Repository at `641bdb06`.**

```
88c8c4047fd671729527bd54faa41d538cb6a85d62eb772dc4180362b7636255  tools/vnext_search_train.py
b9d725c9068773d032df2491e2c9b6b1d207ea6f7822ea672064d3e598c3e4f9  tests/test_vnext_search_train.py
46106958d774ce0634946f1cc4a12f002459d331ed0593b160a6c6d86557553a  tests/test_vnext_search_reward.py
ecc50103bb693c49dcc1a63520baf860172105e3d3c8ee74db7b8d79114da341  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A1_2026-12-08.json
f1ddbd4fd6e3043dfaf0dba18ccf384aeae7608cb30eecd0b47dc69e18dfd39b  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A1_2026-12-08.md
3ae2fd58b0d8ad86b080cda7b663979a6fffab55dd8e5e1becf736c5cf26662f  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json
b72125894430e7ba7e7d2e481a4c275c2421c1c095a4779923bf0e0311b3922c  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.md
377a79ff9f44e8956560c7931ab2869f371274937cc1c3763e34c4e850063a92  docs/evidence/vnext_search_reward_2026-12-08/REVIEW_r1.md
e08353ca36e5cfd213a527c3057246fbe26e09533cc1cf088532ad156666d338  docs/evidence/vnext_search_reward_2026-12-08/p1_control.py
2ae2089c151275e64abf52c7d3ca835b7cbba6927e24c642ffde6fff7ee1520a  tools/vnext_watch_train.py
4aae802bd3828b586f34000c7c0b3fa17f4fa22ef8ea99a2686574fafedfa9c3  tools/vnext_reward_contrast.py
767f5b4b0537ad61d3fa4f992bcc8380214c418839d50effd73d0f43ad1a1b60  tools/vnext_success_replay.py
1256b3598701738d539421e5092e52dc0d2e9d655b7ed60e6a3dc9165f52425f  tools/vnext_student_imitation.py
63e975d4c339db4df1cebd15c9ae024c963717c35e682930c101662109a12e9e  motar_vnext/outcome_reward.py
d4705253bc66cd95f7b54368a0b00320cbc6b7276b02eeb340ec4a81571aba8d  WORKLOG.md (diff only)
a80ca09d7f2bbd0ff93497e84f2284c7f47dfb106f21a4c7b27f455042d0a36b  .gitignore
26f4c24799172b0de11c3550af723836ed37fcfd51bf3014ebd1b25ce788af82  output of git diff 567e2728 641bdb06
```

**Outside the repository.** Paths are relative to `/home/fair/motar_tmp/vnext_search_reward_20261208/` unless
absolute.

```
9cca7ef833283980603b9b9e9f4e5a393b045064080a228550c1e3de666cfb1d  launch.sh
82a5be861664502e7133035e637e051ed8bf8d1b1cc3f47a7f2b8c55b9f4252f  launch.sh.r2_before
81aeffa7bb389dcc241f9cc35f26ad91b7a3ff77d9fcfb9fcc88bd264f5e7a13  launch.sh.r1
85c54a3f8c388226c70a1621912ca0a01fcf6f51bbab756dad31cd22ce1d5776  check_smoke.py (read, then run)
b71f12ba87855a0b4e606a42d05702ac76dabe23ca8f7b81ea4e11e474d9e320  review_r2/FILES_AT_REVIEW_START.sha256
d5d571706bf8fbf4b13742801486517835697dbecc27c0d109aebf36bc9230a9  review_r2/DIFF_STAT.txt
639ae77b6d9d7bf637e69e3358e8a7ce03694052334b45fac9afb0f3481414de  review_r1/REVIEW_A.md (= A1 review_sources.A; contained verbatim in REVIEW_r1.md)
caa42ba1e0f6e514fa489846f75210dfeabfe4bd3822b581f80fd57d06b54c4c  review_r1/REVIEW_B.md (= A1 review_sources.B; contained verbatim)
01cfe3ae617c81400e2d0d17b412c2c087bd55d4e06063a6f36beeff9e6289a8  smoke_smoke_r2_20261208_223925.log
af4fe54710bfb297058673c7dcd1b5b3a28114ee67bda3c14fff83b9eceb5cd0  smoke-resume_smoke_r2_20261208_224130.log
1c457e3de9d811c8e6677cae64ca8475e168bfcb4a46aef7d367a5c68362f8af  smoke_r2/LAUNCH_00.json
a8f627e1c0803278e2f9b1865ec9c8d88df8135f81a92cba57b6f83350e1ff1e  smoke_r2/LAUNCH_01.json
7d411395369b7a62d27626849649ed835e317a03e5306edcc64344f2c30d6d4c  smoke_r2/LAUNCH_00_DONE.json
90e1401823060e71a3f1952e8a33e96073b0538dbfbd3bf3a08ed61fc5d23519  smoke_r2/LAUNCH_01_DONE.json
12d6f4608302d3a9da9677f2e9367bb20a282b9dd6c0dadc56b314e3dc21e00d  smoke_r2/STATE.json
79ae46aa83cc25b279a6a8f5ae20d8193d2b3b2a87c2076dac2d3cfe5103209b  smoke_r2/final/final_test_RESULT.json
f23a5efb3030f7ee101793ec34fdc6445228389b5d0bc65d0df2d9a3571e2e22  smoke_r2/CTRL/validation_k24_CTRL_VALIDATION.json
7f1b74f189380a507532fa6dc0ab63ff1f9dafa5c12adcc5f9f2c2f1b9ce44fd  smoke_r2/CTRL/validation_k26_CTRL_VALIDATION.json
0bfa73b4ddf32726583d04e6f321e37573e72368b32e357ef466eb63ffe36604  smoke_r2/SEARCH/validation_k26_SEARCH_VALIDATION.json
b2dc9535148d869385572d174ae75d71aafd3491c4b5572276c507a396fd1043  smoke_r2/SEARCH/update_k25_SEARCH_PARITY_P2.json
79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972  smoke_r2/initial_k24_state.pth (hash only, not loaded)
65a39b77485ba426067b763207c494ce793fef1af8f04bca9329e6c9e4373135  smoke/STATE.json (smoke r1)
6211715925255e2f911b9892a6fd890d29037c142e61ab543f8464bed383745a  smoke/final/final_test_RESULT.json (smoke r1)
79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/update_k24_W_state.pth (hash only)
d1f7f42ebb86013282e1dbdba982b153a5d859ec7464534e81f4edb4a2f1861d  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_0/RESULT.json
35181306f203f4263d19d7df7ade615cd2bec6632df4cd7daf15aff27bb5619e  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_1/RESULT.json
1f43efdff6fef6f95bcc11c2016b048aee45187337dd7d53918e94f95a521090  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_2/RESULT.json
31782fc16cbd222b7a7f7e09cd84fbbc3a3cec485beae0390aa75e07fece3ace  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_3/RESULT.json
```

The smoke r2 and smoke r1 cell files (`{CTRL,SEARCH,final}/*/RESULT.json`, 40 in each folder) and the parent's
`validation_k{06,12,18,24}_W_VALIDATION.json` were read by the scripts below but not hashed one by one.

**Reviewer scripts.** They are in the volatile folder `/tmp/claude-1000/s/244904162024/scratchpad/r2/` and are not
committed.

```
01bd007d34e517cfba6ab8423637ff21d1e0274ca91e16615eb2cfc9d8c32562  discord.py            event overlap between parent checkpoints
05a3cb015cc9aa809cc21b0342240137f797fdb0aa73e6fb18329958b4bb7b47  oc.py                 exact operating characteristics (A1, margins)
bf2b6f21dff0719ea4c0b4e29b262ce34a322b5286bf9f3946cd3a121705b2af  ni.py                 non-inferiority alternative
607b2d63d11485af71eaa0f63f2fd76024e0f98cedbd529013c47919abf7abb5  verify_smoke.py       smoke r2 decision fields recomputed from disk
6bd29364ba297ee778384d1bfe78a792ceee5f9577d794f47d24eaaa3a9b1c13  verify_records.py     boot id, amendment, STATE and initial copy
c8664532ddca620b06e3597ac12ad50c23653e594afe3ecf5615372a9ca6951b  verify_determinism.py smoke r1 vs r2, cell by cell
865c0f0b8aaef3d98ca922b58d6a888470f6d5d87e778211fccd81a2d05ab050  mutate.py             M1-M15
3cea486c5386f19df4333a0b698b39b9178b300c7dcca3de173e897d3f6ce871  mutate_reward.py      R1-R4 against the bench tests
15e4afe0dd44cb7220af316082512341830a5bd228d314770b90a21f9036557a  mutate_cap.py         R4 against the term tests
563ee6da0994b8189c8b2b9f5e77061fdcb29537a54ee928deff4e89d243fb9a  p1_wiring.py          production P1 wiring, with a swapped-copy control
cb6d8d34633fa58df8be846e6643e2b29444e430cbc2ad36d9ed47ddba6a7d64  guard_only.sh         launch.sh lines 6-16 plus an echo
```

## Appendix: the core of `oc.py`

The criterion-1 numbers can be rebuilt from this code. It uses only the standard library, and it uses the same
exact McNemar as `SI.mcnemar_exact`.

```python
import math
def binpmf(n, p):
    lp, lq = math.log(p), math.log1p(-p)
    return [math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * lp + (n - k) * lq)
            for k in range(n + 1)]
def mcn(b, c):                                    # = tools/vnext_student_imitation.mcnemar_exact
    n = b + c
    if n == 0: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)
def fire_a1(n, pS, pC, q, alpha=0.05):            # P(SEARCH-only > CTRL-only and p < alpha)
    rs, rc = pS - q, pC - q
    total = 0.0
    for D, w in enumerate(binpmf(n, rs + rc)):
        if D == 0 or w < 1e-15: continue
        cond = binpmf(D, rc / (rs + rc))
        total += w * sum(cond[c] for c in range(D + 1) if D - c > c and mcn(D - c, c) < alpha)
    return total
def fire_margin(n, pS, pC, q, m):                 # P((S events - C events) / n > m)
    rs, rc = pS - q, pC - q
    total = 0.0
    for D, w in enumerate(binpmf(n, rs + rc)):
        if D == 0 or w < 1e-15: continue
        cond = binpmf(D, rc / (rs + rc))
        total += w * sum(cond[c] for c in range(D + 1) if D - 2 * c > m * n + 1e-9)
    return total
# Family-wise false UNSAFE = 1 - prod(1 - fire_a1(512, p, p, rho * p)) over p in (0.035, 0.039, 0.004, 0.004).
# Power: fire_a1(512, 0.037 + delta, 0.037, rho * 0.037).
```

---

# Review r2, A2 delta: `641bdb06..f3d9279e` (pre-data amendment A2, D-2026-12-08-3)

- **Reviewer:** the same independent round-2 reviewer as `REVIEW_r2.md` (which covers `641bdb06`), in fresh context
  and read-only on the repository.
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`).
- **Date:** 2026-12-08, 23:30 to 23:49 KST.
- **Commit under review:** `f3d9279e41c58171c1c14a8874e17ce305484e2a`, whose parent is `641bdb06`.
  - The worktree was clean at HEAD `f3d9279e` throughout.
  - The diff touches 9 files (+461/−79). The plan bytes (`3ae2fd58…`) and A1 bytes (`ecc50103…`) are unchanged.
  - `git diff 641bdb06 f3d9279e` is 779 lines, SHA-256 `d341a6af…`.
- **What I ran.** Everything was CPU only, with `CUDA_VISIBLE_DEVICES=""`, `python -B`, `PYTHONDONTWRITEBYTECODE=1`,
  `nice -n 10`, a 16 GB `prlimit`, and cores 16-23. Smoke r3 used cores 0-3 and 6-11, with its preparation workers on
  12-15.
  - Exact operating characteristics of the new caps (`a2_oc.py`, under a second).
  - A2's `decide()` on smoke r2's recorded final test (`recompute_a2.py`).
  - `test_vnext_search_train` (17/17, 13.0 s) and `test_experiment_index` (9/9).
  - 18 in-memory mutants of the A2 code, run against the real tests (`mutate_a2.py`, 23:36–23:41).
  - Smoke r3 compared with smoke r2, cell by cell (`verify_smoke_r3.py`), after smoke r3 ended.
- **Worktree check.** `git status --porcelain --ignored --untracked-files=all` was identical before and after all my
  runs, at 155 entries.
  - The 155th entry is `tools/__pycache__/vnext_search_train.cpython-38.pyc`. It is ignored and appeared at 23:23:57,
    before any A2 run of mine (see P3-6).

## Verdict: GO

No P1. `f3d9279e` implements D-2026-12-08-3 exactly as the A2 JSON, its Markdown, `DECISIONS.md` and spec §28 state
it, and binds A1 and A2 fail-closed. It changes no computation: smoke r3 equals smoke r2 in all 40 cells and in both
final states. All 12 decision-logic mutants are killed.
- P2-1 is a reporting duty for the results review; it needs no code change.
- Launch with `launch.sh run f3d9279e41c58171c1c14a8874e17ce305484e2a`. HEAD may be a docs-only descendant that carries
  the review copies.

## Criteria

| # | Criterion | Status | Evidence (details below) |
| --- | --- | --- | --- |
| 1 | The user's rule = A2 text = code, in every document, including "obstacle bars unchanged" | **PASS** | `decide()` `:366-381` and `absolute_safety()` `:353-363` match the A2 JSON, its Markdown, D-2026-12-08-3 and spec §28 element by element (table 1). The obstacle-bar list in D-2026-12-08-3 and §28 matches spec §23.3 (`:1479`) and §26 (`:1580-1582`). Reading only TC into the user's sentence is reasonable (see criterion 1). |
| 2 | Binding: SHA, order, restatement, records, resume; no stale A1 field or wrong cap reaches `decide()` | **PASS**, with P3-1 | `canonical_plan()` `:81-106`, `check_plan()` `:152` and `:216-221`. A1's six decision keys are all restated by A2, and `dict.update` replaces whole values. Smoke r3 records `amendments` in both LAUNCH files, STATE and the final record. `git grep` finds no stale field. The A13, A14, A17 and A18 mutants survive (P3-1). |
| 3 | No computation change outside plan load, `check_plan()` and `decide()` | **PASS** | The diff hunks are listed below. Smoke r3 vs smoke r2: 40/40 cells equal on every P1 key and both diagnostic keys; identical final state SHA-256 for both arms; P2, event seeds and the completed list equal. The leg-1 log is byte-identical. |
| 4 | New tests are non-vacuous and catch a wrong cap, `<` for `<=`, a decisive relative test and a density mismatch | **PASS**, with P3-1 | 17/17. All 12 decision-logic mutants are killed (A1–A12), including the four the criterion names. The cap cases sit at the boundary (4/200 and 20/200 pass; 5/200 and 21/200 fail), and each failure case has a passing control. |
| 5 | Late-failure risk at the final test | **PASS**, with P3-4 and P3-5 | The new final-test code ran end to end in smoke r3 with the production structure (3 policies × 2 densities × 4 cells) and on smoke r2's recorded final test. The density keys are `'170'` and `'205'` in both `summary` and `episodes`. Two residuals cannot occur at production sizes. |
| 6 | WORKLOG and docs against the records | **PASS** | Every number checked is right: the k24 counts 9/256 and 10/256 TC and 1/256 CRASH (recounted from the four bound P1 records), the smoke r2 facts, the family run, the offline A2 recomputation, KL equality, detection medians, 936 lines, the A2 SHA and A1's hash abbreviation. |
| Q | Coordinator's questions: does A2 implement the rule exactly; can the label mislead at production numbers; is the reading reasonable | exact: yes; mislead: P2-1; reading: reasonable (P3-3) | See criterion 1 and P2-1 |

## Findings

### P1 (must fix before the 6.5 h launch)

None.

### P2-1. Under A2, `SEARCH_BETTER_DEV` says nothing about safety relative to CTRL, and at production base rates the caps almost never bind

**Where.**
- A2 `decision.SEARCH_BETTER_DEV`.
- `decide()` `:375` and `:380-381`, where the label uses `within_caps` only.
- `relative_safety` is reported with `relative_safety_decisive: false` (`:398`).

**Numbers.** These are exact, from `a2_oc.py`: 512 paired episodes per density at the k24 base rates (TC 3.5 % and
3.9 %, CRASH 0.39 %).
- **False `SEARCH_UNSAFE_DEV`** when SEARCH is exactly as safe as CTRL: 1.5e-5 over the four checks.
- **P(the cap flags SEARCH) at one density.** The flag needs more than 51 of 512 TC, or more than 10 of 512 CRASH.

  | SEARCH true TC | P(flagged) | SEARCH true CRASH | P(flagged) |
  | --- | --- | --- | --- |
  | 7 % | 0.005 | 1 % | 0.016 |
  | 8 % | 0.047 | 1.5 % | 0.15 |
  | 9 % | 0.20 | 2 % | 0.45 |
  | 10 % | 0.47 | 2.5 % | 0.73 |
  | 11 % | 0.75 | 3 % | 0.90 |

- **P(the label is BETTER while A1's reported flag fires)** at one density. The CTRL rate is fixed; ρ, the share of
  CTRL's events that SEARCH also has, is 0, 0.25 or 0.5.

  | SEARCH vs CTRL | P(BETTER and the relative flag fires) |
  | --- | --- |
  | TC 3.7 → 5.7 % | 0.27–0.40 |
  | TC 3.7 → 6.7 % | 0.51–0.70 |
  | TC 3.7 → 7.7 % | 0.71–0.87 |
  | TC 3.7 → 8.7 % | 0.75–0.83 |
  | CRASH 0.39 → 1.39 % | 0.19–0.24 |

**Failure scenario.**
1. SEARCH doubles its target collisions (3.7 → 7.7 %) and gains successes.
2. The record reads `SEARCH_BETTER_DEV` with `search_within_caps: true`, and the reported
   `search_less_safe_than_ctrl: true`.
3. A summary that quotes only the label is read as "better, and no worse in safety".

**Fix (reporting only; no change to `f3d9279e`).** This is the user's rule, and A2's limits already say so.
- Describe the label as "more successes than CTRL; SEARCH within the user's caps (CRASH ≤ 2 %, TC ≤ 10 % at each
  density)". Never write "safer" or "as safe".
- Next to the label, give per density SEARCH's and CTRL's CRASH and TC counts and rates, and the reported relative
  test with its flag.
- State that the caps bind only near 10 % TC or 2 % CRASH.

### P3

**P3-1. Test gaps.** Four mutants survive. In each case the code is correct by reading, and the check guards a
SHA-bound file or duplicates another check.
- **A13:** removing the check that each amendment restates every earlier decision field.
- **A14:** removing the check that `id` equals the file stem.
- **A17:** removing the `report['decisive'] is not False` constant check. `decide()` never reads that flag.
- **A18:** removing the resume comparison of `amendments`. The source-SHA check refuses first; this is the same gap as
  M3 in `REVIEW_r2.md`.
- **Fix.** Patch `AMENDMENTS` with a temporary copy of A2 and its SHA:
  - without one A1 key → expect `leaves earlier decision fields unrestated`;
  - with a wrong `id` → expect `does not amend`;
  - with `decisive: true` → expect `decision rule differs from amendment A2`.

  Add a resume test whose STATE carries different `amendments`.

**P3-2. The caps test observed rates.**
- Near a cap the label is noisy:
  - a true TC of 11 % passes in 25 % of runs;
  - a true TC of 9 % fails in 20 %;
  - a true CRASH of 2.5 % passes in 27 %.
- That is the plan's form and is fine for a DEV label.
- If SEARCH's TC is at least 7 % or its CRASH at least 1.5 % at some density, the results review should give the exact
  95 % interval beside the status.
- Judgement gates use the confidence-bound form their preregistration fixes (D-2026-12-02-2).

**P3-3. The scope of D-2026-12-08-3 beyond this run needs explicit confirmation.**
- For this run the reading is reasonable (see criterion 1).
- Item 1 of the decision also applies the 10 % bar to §23.3's teacher DEV gate and the student acceptance list, and to
  "any plan that gates on target collisions".
- Two things support that reading:
  - the user said "이건 규칙 수정" (this is a rule change);
  - the bar the agent had reported against was exactly D-2026-12-04-4's gate.
- Still, the change relaxes a judgement criterion five-fold.
- Both readings, TC only and the wider scope, are recorded as "stated to the user for correction". The next user report
  should quote them and get an explicit yes. This does not affect this run.

**P3-4. The density-equality check raises a plain `ValueError` (`:370-371`).**
- If it fired at the final test, the abort would be `INCOMPLETE_DEV`, and every resume would repeat the roughly 1 h
  final test.
- It cannot fire in practice:
  - every policy is evaluated on one test population;
  - `INVALID_PAIRING` (`:778`) checks seeds, bars, offsets, scene digests and exclusions first;
  - the check passed on smoke r2's and smoke r3's real records.
- In a later version, give it an `INVALID_PAIRING` token.

**P3-5. A density with no episodes would crash `absolute_safety()`.**
- If every episode of a density were route-excluded, `RC.density_summary` gives `None` rates, and `None <= cap` raises
  `TypeError` in `absolute_safety()`.
- `relative_safety()` already divided by `n` at `641bdb06`.
- This cannot happen at 512 episodes per density: k24 had 0 exclusions in 256.

**P3-6. Bytecode hygiene during the run.**
- `tools/__pycache__/vnext_search_train.cpython-38.pyc` (mtime 23:23:57, ignored) shows that some process imported
  the driver without `-B`.
- Depth-1 caches are ignored. The temporary `*.pyc.<id>` files written below depth 1 are not (`REVIEW_r2.md`, P2-2).
- During the 6.5 h run, any Python process that imports worktree modules must use `-B`. It is better that none does.

**P3-7. Keep concurrent CPU work off cores 12-15.**
- The plan pins the preparation workers to cores 12-15 (`resources.preparation_cpu_cores`, `tape_workers` 4).
- "Cores 12-23" for side work therefore overlaps the run. Use 16-23, as I did.

## Evidence by criterion

### 1. The rule in the code and in each document

| Element | A2 JSON | A2 `.md` | D-2026-12-08-3 | Spec §28 | Code at `f3d9279e` |
| --- | --- | --- | --- | --- | --- |
| Success condition unchanged | `SEARCH_BETTER_DEV` ("unchanged") | "The rest of the decision is unchanged" | item 4 | n/a | `better` `:378`, unchanged |
| SEARCH only decides | `safety_condition.policy: SEARCH`; "only SEARCH's status enters a label" | same | item 4 | n/a | `within_caps = absolute['SEARCH'] == 'SAFETY_OK'` `:375`; label `:380` |
| At each density, both events | `per_density: true`, `events [crash, target_collision]` | "At each density" | item 4 | n/a | `absolute_safety` per density `:356-359`; the status needs every density `:360-361` |
| Caps 0.02 and 0.10 | `absolute_safety_caps` | CRASH ≤ 2 %, TC ≤ 10 % | items 1, 2, 4 | ≤ 10 % | `SAFETY_CAPS` `:67`; `check_plan` `:219` |
| A rate equal to its cap passes | `test`: "a rate equal to the cap passes" | same | "≤" | "≤" | `<=` `:357-358`. k/n against the literal is exact in float; the tests pass 4/200 and 20/200 |
| Prior-route exclusions removed | `test` | same | n/a | n/a | `RC.density_summary` drops them (`tools/vnext_reward_contrast.py:144-169`) |
| INITIAL and CTRL reported only | `absolute_safety_report` | same | n/a | n/a | status for every policy `:360-362`; only SEARCH's is used `:375` |
| A1's relative test reported, never decisive | `relative_safety_report` (`decisive: false`, alpha 0.05) | same | item 4 | n/a | alpha from the report `:376`; `less_safe` is not in the label; `relative_safety_decisive=False` `:398` |
| Obstacle bars unchanged | `interpretation`, `unchanged` | "Reading" | item 2: teacher gate zero obstacle crashes; student list obstacle ≤ 5 %, filter-OFF ≤ 10 %, intervention ≤ 10 %; CRASH ≤ 2 % here | same list | CRASH cap 0.02 |
| Training-batch stop unchanged | `unchanged` ("CRASH or TC ≥ 10 %") | same | n/a | n/a | plan `safety_stop`: ≥ ceil(0.10 n), the exact equivalent for integer counts |

- The obstacle list in D-2026-12-08-3 and §28 matches the spec:
  - §23.3 (`:1479`): "success ≥80%, … target contact ≤2%, and zero obstacle crashes";
  - §26 (`:1580-1582`): the student list, "obstacle collision ≤5 %, … filter-OFF collision ≤10 %, intervention ≤10 %".
- Exactly 10 % stops a training batch but passes the final-test label. These are different quantities, and both agree
  with "10 % is the last line". No action is needed.

**Reading of the user's sentence (TC only; CRASH and every obstacle bar unchanged): reasonable.**
1. The user was replying to a report about target collisions only.
2. On 2026-12-04 the user's own shorthand "'충돌 ≤ 2 %'" named the target-collision gate (D-2026-12-04-4, source line).
   It is the same word, 충돌, as in this message.
3. The user keeps obstacle collisions apart:
   - D-2026-11-30-4: any obstacle collision is CRASH, and obstacles are never missed on purpose;
   - D-2026-12-02-2: obstacle collision ≤ 5 % is its own bar.
4. For this run, the narrower reading is the conservative one. Keeping CRASH at 2 % can only turn BETTER into UNSAFE.
   At k24's CRASH rate of 0.39 %, P(observed > 2 %) is 7.6e-6 per density.

The wider scope beyond this run is P3-3.

### 2. Binding

**`canonical_plan()` (`:81-106`).** For each amendment, in order, it checks:
- the SHA-256 against the constant;
- `id` against the file stem;
- that the `amends` list equals the chain so far: the plan for A1, then the plan and A1 for A2;
- that every earlier decision key is restated.

It then merges with `dict.update`, takes the P1 hashes only from amendments that carry them (A1 only), and records
`plan['amendments'] = [A1, A2]`.

**No stale A1 field can reach `decide()`.**
- `dict.update` replaces whole values. A1's `safety_condition` (id `relative_paired_mcnemar_v1`, alpha 0.05) is
  replaced, not deep-merged.
- All six of A1's keys are in A2's seven. I checked this from the files.
- `decide()` reads only `absolute_safety_caps`, `safety_condition.id` and `relative_safety_report` (id and alpha),
  from `self.plan['decision']` of the checked plan.
- `plan_for_mode` does not touch `decision`, so the smoke and production use the same rule.
- `git grep` at `f3d9279e` finds no `plan['amendment']`, `AMENDMENT_SHA256`, `safety_condition…alpha` or
  `SAFETY_ABOVE_2PCT` in `tools/vnext_search_train.py` or its tests. The only matches are in other units: BOIA, SITL,
  and the reward-contrast experiment's own labels.

**No wrong cap can reach `decide()`.**
- `check_plan` requires the whole plan to equal the merge, as canonical JSON (`:152`).
- It also pins the rule id, `policy`, the events, `per_density`, `caps == SAFETY_CAPS`, the report id,
  `decisive is False` and 0 < alpha < 1 (`:216-221`).

**Records (smoke r3).**
- `LAUNCH_00.json` and `LAUNCH_01.json` carry `amendments` [`ecc50103…`, `570a258c…`] and an `effective_plan` with
  rule `absolute_caps_v2`, caps {0.02, 0.1} and `decisive: false`.
- `STATE.json` carries `amendments`, and the old `amendment` key is absent.
- `final_test_RESULT.json` carries `amendments`.

**Resume (`:504-505`).**
- It compares `amendments`. Smoke r3 leg 2 exercised the accepting path.
- A STATE from `641bdb06` (key `amendment`) is refused, as is any other source SHA.

**Tests.** The tamper checks cover a changed byte in each amendment, the reversed order, a missing A1, and constants
that disagree with A2. Mutants A15 and A16 are killed; A13, A14, A17 and A18 survive (P3-1).

### 3. No computation change

**The driver's diff hunks:**
- the docstring and the constants;
- `canonical_plan`;
- `check_plan`'s rule check;
- `relative_safety`'s docstring;
- the new `absolute_safety`;
- `decide`;
- `Runner.start`: the resume comparison and the STATE key;
- the key in the final-test record;
- `main`: the `ls-files` list and the LAUNCH key.

Nothing touches training, evaluation, parity P1–P3, the event order or the seeds.

**Smoke r3 (`f3d9279e`) compared with smoke r2 (`641bdb06`), same smoke seeds.**
- 40/40 cell records (CTRL, SEARCH, final) are equal on `per_env`, the scene, observation and critic digests, the
  native return and terms, and both diagnostic keys.
- Event seeds, the completed list and P2 are equal. P1 is `SKIPPED_SMOKE`.
- The CTRL and SEARCH final states have identical SHA-256 and actor digests, and I recomputed each file's SHA.
- The initial copy's SHA equals the plan's.
- The leg-1 log (`01cfe3ae…`) is byte-identical to smoke r2's and smoke r1's.
- The leg-2 log differs only in the line number of the `torch.load` warning (731 → 770, from the 39 lines added above
  it).
- Kernel counts were 0 → 0 in both legs.
- The watchdog GPU peak was 1,465 and 1,457 MB, against r2's 1,228 and 1,218 MB. This is a device-wide figure: the
  RustDesk server (PID 2841681, 190 MiB) started about 22:55, after smoke r2.

### 4. Tests

- `test_vnext_search_train`: 17/17 in 13.0 s. `test_experiment_index`: 9/9.
- The positive and negative pairs in `test_decision_labels` (`:611-661`):

  | Case | Expected |
  | --- | --- |
  | (0, 7) | BETTER |
  | (0, 21) | UNSAFE |
  | (4, 20), both rates exactly at their caps | BETTER |
  | (5, 0) | UNSAFE |
  | relative flag true at TC 5 % | BETTER |
  | 205 bars over the cap while 170 is within | UNSAFE |
  | INITIAL and CTRL above a cap | still BETTER |
  | density mismatch | raises; matched densities pass |
  | SEARCH events under a WORSE result | WORSE |

**Mutants.** Applied in memory with `exec` of edited source; no file was changed.

| Mutant | Result |
| --- | --- |
| A1 TC `<` for `<=` / A2 CRASH `<` for `<=` | killed (case (4, 20)) |
| A3 TC judged against the 2 % cap | killed |
| A4 TC cap ignored / A5 CRASH cap ignored | killed ((0, 21) / (5, 0)) |
| A6 only the first density counts | killed |
| A7 relative test still decides / A12 the A1 rule restored | killed |
| A8 caps on CTRL / A9 caps on every policy / A11 caps ignored | killed |
| A10 density check removed | killed |
| A13 restatement check removed / A14 id-stem check removed | **survive** (P3-1) |
| A15 amends-chain check removed | killed (`test_plan_contract_events_and_seeds`) |
| A16 caps constant not compared | killed |
| A17 `decisive` constant not compared / A18 resume ignores `amendments` | **survive** (P3-1) |

### 5. Late-failure risk

- **What is new at the final test:** `absolute_safety`, the density check, the label and the new record fields. All of
  them ran in smoke r3 with the production structure (3 policies × 2 densities × 4 cells) and in the recomputation of
  smoke r2's final test.
- **Key format:** `bars` is an int in every record, including the four k24 P1 records. `summary` (`str(int(bars))`)
  and `episodes` (`str(bars)`) therefore both use `'170'` and `'205'`.
- **Everything else new runs at launch:** plan load and `check_plan`, plus the resume comparison.
- **Residuals:** P3-4 and P3-5, neither reachable at production sizes.

### 6. WORKLOG and documents against the records

| Claim | Where | Check |
| --- | --- | --- |
| k24 validation TC 9/256 (3.5 %) at 170 bars, 10/256 (3.9 %) at 205 bars, CRASH 1/256 at each | WORKLOG, A2 JSON and `.md`, D-2026-12-08-3 | Recounted from the four bound P1 records (`d1f7f42e…`, `35181306…`, `1f43efdf…`, `31782fc1…`): n = 256 per density, 0 exclusions, CRASH 1/1, TC 9/10 |
| Smoke r2 leg times, kernel 0 → 0, GPU peak 1,228 MB, RSS 1.74 GiB, never-detected table | WORKLOG | Equal to `REVIEW_r2.md` criterion 6 |
| Detected-only median 3.55–3.60 s, previously `null` | WORKLOG | smoke r2: INITIAL 3.55, CTRL 3.60, SEARCH 3.60; smoke r1: all `null` |
| Every update's final KL equal (r1 vs r2) | WORKLOG | All 13 KL fields of each of the 4 `UPDATE.json` records are equal |
| `--family vnext`: 895 tests, 894 s, 1 failure (the design-page test) | WORKLOG | Log: `Ran 895 tests in 893.867s`, `FAILED (failures=1, skipped=1)`, `test_record_values_equal_their_sources` (a missing quote) |
| Offline A2 recomputation: label unchanged, tests equal, all `SAFETY_OK`, SEARCH and INITIAL TC 1/16 at 170 bars | WORKLOG | Reproduced with A2's `decide()`, and confirmed by smoke r3's record |
| A1's Markdown abbreviates the plan hash as `3ae2fd58…6f` | A2 `.md`, WORKLOG | True (A1 `.md` line 3); the full hash ends `…662f` |
| Driver is 936 lines; A2 SHA `570a258c…4f42` | CODE_MAP, WORKLOG | True |
| Index rows D-2026-12-08-1 and -2 were missing | WORKLOG | True: the diff adds them |

### Status of the `REVIEW_r2.md` findings after `f3d9279e` and the new `launch.sh` (`1881227…`)

| Finding | Status |
| --- | --- |
| P2-1: kernel count before a resume | **Addressed** in `launch.sh:39-48`. The check is exact, because `kernel_snapshot` saves the full journal and counts with the same pattern (`tools/vnext_success_replay.py:295-303`). |
| P2-2: an untracked file voids the run | **Addressed at launch.** `launch.sh:26` refuses any untracked file, and `:19-25` admit only docs-only descendants of the reviewed 40-hex SHA. `REVIEW_r2_A2.md` matches that list. During the run the rule is still "create nothing in the worktree"; record it in the run's WORKLOG entry or handoff, and see P3-6. |
| P2-3: wording of A1's label | Superseded by A2; replaced by P2-1 above |
| P3-2: symbolic refs | **Fixed** (`launch.sh:19-20`) |
| P3-6: P1 references checked late | **Fixed at launch.** `check_p1_refs.py` (`7f5d5004…`) runs under `python -I` with the standard library only, and checks the A1 hashes before any GPU work. |
| P3-1 (M2, M4, M15; M3 is now A18), P3-3, P3-4, P3-5 | Open as before, outside A2's scope. M2 no longer matters for the label; A6 covers per-density caps. |

## SHA-256 of the files reviewed

**Repository at `f3d9279e`.**

```
b5483c60653aec1f6d018a29d26e586ad2e38c9ecfbf778c9f8be7be1fe42ffc  tools/vnext_search_train.py
7604643afd4a7af8f056c3d6d3d3eaa1230c441c21e9fca39022da17959d6235  tests/test_vnext_search_train.py
570a258c8ba8e3fba39b9ffba4fa2fb4978afb063312a7e6f9b2d4b2bfa74f42  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A2_2026-12-08.json
9445d73dcea468f7d8a7ac2b46bbd8b45973de61731d800fcff4d822737009fc  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A2_2026-12-08.md
ecc50103bb693c49dcc1a63520baf860172105e3d3c8ee74db7b8d79114da341  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A1_2026-12-08.json (unchanged)
3ae2fd58b0d8ad86b080cda7b663979a6fffab55dd8e5e1becf736c5cf26662f  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json (unchanged)
ec9af7f864f9e6808235552f67efdebe10adaee0f1141a066605ab0e294cf68f  docs/DECISIONS.md
d5d3ba3d20132c68922283972027ff404dc06e8ddc5a460e9cf7bef8dfce14b4  docs/plans/vnext_design_spec_2026-11-30.md
db1861321eb68b1c8902abf9cf18ccd2f23b068e59d78b3e1f73222b7fe84ce8  docs/EXPERIMENTS.md
fecb4d4fed8088603534e67ffd2dee504a29bb8ded9827546c68739edebaf53f  docs/CODE_MAP.md
b24e725a919079113805f1ff8a5427413444e1c7eeb5ebe1385b6611fb1f8e29  WORKLOG.md
d341a6afe08dcadb8f4d84b6d500b2bc56ea71c780e63687279d27214cbb3f62  output of git diff 641bdb06 f3d9279e
```

**Outside the repository.** Paths are relative to `/home/fair/motar_tmp/vnext_search_reward_20261208/`.

```
1881227198a3c14a408f47aed4ac4d5eae931f046481db199bd7b3cca2c13326  launch.sh
9cca7ef833283980603b9b9e9f4e5a393b045064080a228550c1e3de666cfb1d  launch.sh.r3_before (= the launch.sh reviewed in REVIEW_r2.md)
7f5d50048af57dea09ec0d3ab22e703822215ed16695c47c7f1c506ffa2dc4f2  check_p1_refs.py
10e7b073a6b0bf75480fbf20e502d31f6b4ad549694a098c51867852b812f2bf  family_vnext_641bdb06.log
cce7e5fb327d0901ddfab2d3047a709b40d11a9c41eaaf1a46e383a58a57fa92  smoke_r3/LAUNCH_00.json
75133c4f8b0f791cb7187a75e11379b668a8cfe57875b67e562f3ca54e2842ec  smoke_r3/LAUNCH_01.json
1dce2e4f8099103b22c48f309ac89b20ef0f10f814b6079b79ac329b85eaed09  smoke_r3/LAUNCH_00_DONE.json
1c46e169e89652aff6f09c7fb279f55f761aa23ada9a1d64a5d86f41bdf7ec02  smoke_r3/LAUNCH_01_DONE.json
1ce03fe1a17c3395d120ee97a79ac7d4d13ee14ec5b2b89409bb4fd4d4ea6320  smoke_r3/STATE.json
546021d8eeedef364e77d87bff5c96c4a5d894ecf3b47d205f6ab9efc05dd057  smoke_r3/final/final_test_RESULT.json
01cfe3ae617c81400e2d0d17b412c2c087bd55d4e06063a6f36beeff9e6289a8  smoke_smoke_r3_20261208_233241.log (= smoke r2 and r1 leg 1)
7fa7b58993ea4646c1baaf8a4bd9cf7dd698d717f51a73163e907eb66af7e1be  smoke-resume_smoke_r3_20261208_233450.log
```

The 40 cell records of each of smoke r2 and r3 and the four k24 P1 records were read by the scripts below. The P1
records' hashes are in `REVIEW_r2.md`.

**Reviewer scripts.** Volatile, in `/tmp/claude-1000/s/244904162024/scratchpad/r2/`.

```
06ef138a059083b6b85da218541996aaf70ad0e5ebbbe7a68c63b36f2401e3a3  a2_oc.py           exact operating characteristics of the A2 caps
ddd2d6420d3c2e2e7fec900073055b81030200aadb3d4914f283e1b492dc6c84  mutate_a2.py       A1-A18 against tests/test_vnext_search_train.py
add296d75577d27ee91a23f036c9d7ced5e1cc0c395c79d8054b5818be3895db  recompute_a2.py    A2 decide() on smoke r2's final record
50f0b3203d7756f5e3a80d82d532339fa8ea7bb9b7a4ddfc6079361344e389cb  verify_smoke_r3.py smoke r3 vs r2, records and decision fields
```

## Appendix: the core of `a2_oc.py`

This uses the standard library only, with the same McNemar as `SI.mcnemar_exact`; `binpmf` and `mcn` are as in
`REVIEW_r2.md`. `top(n, cap)` is the largest k with `k / n <= cap` in float: 51 for TC and 10 for CRASH at n = 512.

```python
def p_fail(n, p, cap):                 # P(observed SEARCH rate > cap) = P(count > top(n, cap))
    return sum(binpmf(n, p)[top(n, cap) + 1:])
def joint(n, pS, pC, q, cap, alpha=.05):
    """P(cap passes and A1's flag fires): discordant D ~ Bin(n, rs + rc); CTRL-only c | D ~ Bin(D, rc / (rs + rc));
    both-event count | D ~ Bin(n - D, q / (1 - rs - rc)); SEARCH count = (D - c) + both."""
# False UNSAFE = 1 - (1 - p_fail(512, .035, .10)) (1 - p_fail(512, .039, .10)) (1 - p_fail(512, .0039, .02))^2 = 1.5e-5
```
