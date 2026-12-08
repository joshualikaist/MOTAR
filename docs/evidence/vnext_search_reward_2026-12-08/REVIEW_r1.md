# Pre-launch review r1 of the search-reward DEV package (committed copy)

- Two independent reviewers, Claude Opus 5.5 (`claude-opus-5-5`), fresh context, read-only, split by scope.
  - A: plan, driver, isolation, durability and smoke.
  - B: the search term, its wiring and the tests.
- Both reviewed commit `567e2728` (and A the uncommitted `episodes()` fix and the CUDA smoke r1). Verdicts: A
  GO_WITH_FIXES, B GO_WITH_FIXES.
- Fixes and the pre-data amendment: [`PLAN_SEARCH_REWARD_A1_2026-12-08.md`](PLAN_SEARCH_REWARD_A1_2026-12-08.md).
- The two reports below are byte-identical copies of the reviewers' own files:
  - A: `/home/fair/motar_tmp/vnext_search_reward_20261208/review_r1/REVIEW_A.md`, SHA-256 `639ae77b6d9d7bf637e69e3358e8a7ce03694052334b45fac9afb0f3481414de`;
  - B: `/home/fair/motar_tmp/vnext_search_reward_20261208/review_r1/REVIEW_B.md`, SHA-256 `caa42ba1e0f6e514fa489846f75210dfeabfe4bd3822b581f80fd57d06b54c4c`.

---

# Review A: pre-launch review r1, search-reward DEV experiment (driver and plan)

- **Reviewer:** A, independent, fresh context, read-only on every repository.
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`).
- **Date:** 2026-12-08, about 21:00 to 22:00 KST.
- **Repository:** `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`.
- **What I reviewed:**
  - **Commit `567e2728`.** I started on the uncommitted working tree at base `7dcf34f2`. The unit was then committed
    as `567e2728`, and every file in `FILES_AT_REVIEW_START.sha256` matched the commit.
  - **The coordinator's uncommitted fix of finding 1**, which arrived after my first draft. It changes
    `tools/vnext_search_train.py` and `tests/test_vnext_search_train.py` (42 insertions, 4 deletions; sha256 of the
    `git diff` output `4ad2d751…`). These two files no longer match `FILES_AT_REVIEW_START.sha256`; every other
    file still does.
  - **The CUDA smoke**, judged after the coordinator's message that it had ended.
- **Line numbers** refer to `567e2728`. In the working tree, lines of `tools/vnext_search_train.py` after 255 are
  5 higher.
- **Scope:** criteria 1, 2, 4, 5, 7 and 8. Criteria 3 and 6 belong to reviewer B; my notes on them are at the end.
- **What I ran.** Everything was CPU-only: cores 16-23, `nice -n 10`, `CUDA_VISIBLE_DEVICES=""`, and no `.pth`
  file loaded.
  - `tests/test_vnext_search_train.py`: 14 tests OK at `567e2728`, and 15 tests OK on the working tree.
  - A negative control. I swapped the `567e2728` `episodes()` back in, in memory only, without changing any file.
    Both tests that check never-detected counts then fail.
  - A replay of the working-tree `episodes()`, `detection_times()` and `decide()` on the smoke's own RESULT.json
    files.
  - A direct test of the shared JSON writer's type conversions.
  - Small JSON reads of `run_r2` and the smoke, and the coordinator's read-only `check_smoke.py`.
  - The two smoke logs, read with grep only.

## Verdict: GO_WITH_FIXES

| Finding | Status | What it needs before launch |
| --- | --- | --- |
| 1. Wrong never-detected counts and first-detection times (code) | Fixed in the working tree; I verified the fix | Commit the reviewed diff unchanged (sha256 `4ad2d751…`). Re-run the short smoke into a new folder (`launch.sh smoke smoke_r2`, then `launch.sh smoke-resume smoke_r2`). Check that each `never_detected` count equals the number of `null` `t_first_det` values on disk. |
| 2. The plan's decision rule (plan) | Open | A dated amendment, or a recorded acceptance. As written, the run cannot in practice report `SEARCH_BETTER_DEV`: if SEARCH wins on success, the label will almost surely be `SEARCH_UNSAFE_DEV`, whatever SEARCH's safety compared with CTRL. |

Everything else in my scope works as the plan states, or carries only P3 notes:

- isolation of the two arms;
- parent equivalence;
- durability, resume and rotation;
- seeds, schedule, parity P1, P2 and P3, the safety stop and the final test.

The coordinator asked where else in-memory and on-disk records could disagree. `episodes()` was the only consumer
that read a value differently in memory than from disk (see the sweep after the findings).

## Criteria

| # | Criterion | Status | One-line reason |
| --- | --- | --- | --- |
| 1 | Plan ↔ code | **PASS** for `567e2728` plus the reviewed diff. **FAIL** for `567e2728` alone. | At `567e2728` the plan's mechanism metrics were wrong (finding 1); the diff corrects them. The remaining deviations are P3 (findings 3 and 5). Every other item matches; see the evidence below. |
| 2 | Isolation | **PASS** | Same full state, same seeds keyed by (kind, k), scenes keyed by arm, a fresh updater per event, P2 at k25 (equal in the smoke). No leak path found. Scope limit: finding 7. |
| 4 | Parent equivalence | **PASS** | Same cell path, configurations, seeds, PPO and state. P1 is exact on 4 cells. The fields P1 compares have the same layout in `run_r2` and in this commit, so P1 cannot fail on layout alone. P1 alone is not sufficient, but the other evidence closes the gap (finding 7). |
| 5 | Durability, resume, rotation | **PASS** | Events are admitted only after their checks. Resume across the arm switch is exact (CPU test and CUDA pause/resume). Rotation keeps every needed state. P3 gaps: findings 4, 5 and 6. |
| 7 | Smoke | **FAIL** for the smoke as run at `567e2728`. The fix is **NOT_TESTED** on CUDA. | All mechanics passed: CUDA, P2 equal, P3 PASS, pause and resume, kernel counts 0 → 0, clean logs. But the decision record held fabricated zeros (finding 1). A CPU replay of the fix on the smoke's own records gives the right counts; a re-smoke of the commit with the fix is still needed. |
| 8 | Waste risk | **FAIL** | Finding 2: the label will almost surely mislead if SEARCH wins. Finding 1 is fixed. I found no crash or void risk above P3; numbers are in the evidence below. |

## Findings

### 1. P1, fixed in the working tree: never-detected episodes were counted as detected

**Where (at `567e2728`).**
- `tools/vnext_search_train.py:265`: `d['detected'].append(per['t_first_det'][i] is not None)`.
- The same values feed `detection_times` (`:270-277`), `never_detected_timeouts` (`:298-300`),
  `never_detected_search_vs_ctrl` (`:295-296`) and the validation `detection` field (`:626-627`).

**Cause.**
- `episodes()` receives the in-memory records that the backend returns, built at
  `tools/vnext_success_replay.py:551-575`. There `t_first_det` comes from `SI.per_env`, which calls
  `res[k].tolist()` on the bench tensor. The bench initialises that tensor to NaN (`motar_vnext/bench_batched.py:552`).
- So a never-detected episode is `float('nan')` in memory, never `None`.
- `write_x` turns NaN into `null` only in the copy it writes to disk: `SI.clean_nan`
  (`tools/vnext_student_imitation.py:146-153`) returns a new structure.
- `is not None` is therefore True for every episode. In `detection_times`, NaN enters both `censored` and `seen`,
  the medians and means become NaN (written as `null`), and `never_detected` is 0.

**Evidence at `567e2728`.**

| Record | `never_detected` in the record | `null` `t_first_det` on disk |
| --- | --- | --- |
| Smoke final test, INITIAL | 0 | 16 of 32 valid episodes, all TIMEOUT |
| Smoke final test, CTRL | 0 | 15 of 32, all TIMEOUT |
| Smoke final test, SEARCH | 0 | 15 of 32, all TIMEOUT |
| Smoke validation k24 CTRL, 170 and 205 bars | 0 and 0 | 2 of 8 and 6 of 8 |
| Smoke validation k26 CTRL, 170 and 205 bars | 0 and 0 | 3 of 8 and 5 of 8 |
| Smoke validation k26 SEARCH, 170 and 205 bars | 0 and 0 | 3 of 8 and 6 of 8 |

In the smoke's `final_test_RESULT.json`, `never_detected_timeouts` is also 0 for all three policies, and every
`censored_median_s` is `null`.

**Failure scenario without the fix.** The production `final_test_RESULT.json` and every `VALIDATION.json` would
report these values for every policy:
- zero never-detected episodes;
- zero never-detected timeouts;
- a McNemar test of 0 against 0;
- `null` detection times.

The real rate is far from zero: the k24 reference cell 0 has 27 of 128 episodes never detected. This is the very
mechanism the plan's question names ("reduce never-detected timeouts"). The label is not affected, because it is
decided by success only. But the official result record would carry fabricated zeros, which AGENTS.md forbids.

**The fix, as reviewed.**
- `episodes()` now computes `seen = t is not None and bool(np.isfinite(t))` and stores `float(t) if seen else None`.
- So NaN (in memory) and `None` (on disk) both count as never detected, and downstream code only ever sees `None`.
- `detection_times()`, `decide()` and the validation `detection` field all read this output, so the one change
  corrects all of them.
- The fake test record now uses NaN in memory, as the bench does. `FakeBackend` returns that in-memory record and
  writes the disk copy through the real writer, so the tests now exercise the production form.
- The new test `test_episodes_count_nan_and_none_as_never_detected` checks the memory and disk forms against each
  other. It has a positive control: when every episode is detected, the count is 0.
- The full-run test asserts, per policy, that `never_detected` equals the on-disk `None` count and is above 0.

**Verification.**
- **Tests:** 15 OK on the working tree.
- **Negative control:** with the `567e2728` `episodes()` swapped in, both targeted tests fail, one with "0 not
  greater than 0" and one with the mismatched `detected` list.
- **Replay on the real CUDA smoke records**, read from disk (`None`) and converted to the in-memory form (NaN):

| Policy | `null` on disk | Fixed code, disk form | Fixed code, memory form | Recorded at `567e2728` |
| --- | --- | --- | --- | --- |
| INITIAL | 16 | 16 | 16 | 0 |
| CTRL | 15 | 15 | 15 | 0 |
| SEARCH | 15 | 15 | 15 | 0 |

- **The replay's other results:**
  - Never-detected timeouts come out at the same numbers.
  - The decisions from the memory form and from the disk form are identical as JSON.
  - The label (`NO_DETECTED_DIFFERENCE_DEV`) and the primary comparison equal the recorded ones.
  - The detection medians are now numbers: for CTRL, a detected median of 3.6 s and a censored median of 8.25 s.
  - The three smoke validations give exactly the on-disk counts in the table above.

**Remaining.**
- Commit the diff unchanged, then re-smoke and check the counts, as in the verdict.
- P3 test gap: no test asserts the `VALIDATION.json` `detection` field against the on-disk nulls. It uses the same
  `episodes()`, and my replay covers the smoke's three validations.

### 2. P1, open: the decision rule's absolute 2 % target-collision bar is already failed by the starting policy, so the label will almost surely mislead if SEARCH wins

**Where.**
- Plan JSON `:327-328`: `SEARCH_BETTER_DEV` requires "SEARCH CRASH <= 2 % and TC <= 2 % at each density", and
  `SEARCH_UNSAFE_DEV` applies otherwise.
- `tools/vnext_search_train.py:285-290`.

**Evidence.**
- The k24 reference validation (`run_r2/W/validation_k24_W_VALIDATION.json`) has target collisions of
  9/256 = 3.52 % at 170 bars and 10/256 = 3.91 % at 205 bars.
- `RESULT_WATCH_V1_K24_2026-12-08.md:29-30` says: "No evaluation satisfies the plan's per-density CRASH <=2% and
  TARGET_COLLISION <=2% eligibility".
- Target collisions rose from 5/6 at k6 to 9/10 at k24.
- The final test has 512 episodes per density, so the bar allows at most 10 TC. With exact binomial probabilities at
  the k24 rates, P(TC ≤ 10) is 0.028 at 170 bars and 0.0096 at 205 bars, about 3e-4 for both together.
- The rule never looks at CTRL's or INITIAL's safety.

**Failure scenario.**
- SEARCH raises success significantly (McNemar p < 0.05) and keeps the lineage's target-collision rate of about 3.7 %,
  the same as CTRL and INITIAL.
- The fixed label is then `SEARCH_UNSAFE_DEV`. It reads as a safety cost of the search term, although CTRL is just
  as far above the bar.
- `SEARCH_BETTER_DEV` is reachable only if SEARCH roughly halves target collisions.
- The rule is fixed before the run, so this cannot be repaired after measurement.

**Fix.** Decide before launch, either with a dated amendment bound in the driver (as `PLAN_REWARD_CONTRAST_A1` did)
or by recording explicit acceptance. Options:

- Make the safety condition relative to CTRL per density. For example, require SEARCH CRASH and TC ≤ CTRL + a margin,
  or a paired McNemar on target-collision episodes that is not significantly worse.
- Report the absolute 2 % status as a separate per-policy label, `SAFETY_OK` or `SAFETY_ABOVE_2PCT`, for INITIAL,
  CTRL and SEARCH.
- If the absolute rule is kept, state in the plan that all three policies are expected to fail it, so that
  `SEARCH_UNSAFE_DEV` is not read as an effect of the term.

### 3. P3: the time limit is checked only after an event, and the event that crosses it is thrown away

**Where.** `tools/vnext_search_train.py:741-744`. The check runs inside `after_event` at `:479-481`, before
`completed.append`.

**Failure scenario.**
- An event that ends after 31,800 s is discarded and renamed `.aborted_*` on resume.
- Nothing stops an event from starting late, so it can also be killed mid-event by the 32,400 s hard limit.
- The final test is one event of about 63 minutes: 8 test cells with fresh preparation plus 16 cached cells.
- If the run is about 35 % or more slower than `run_r2`, that hour is redone on resume.
- The plan says the driver "stops at the first event boundary after 31,800 s". It does not say that the event that
  reached the boundary is discarded.

**Duration estimate.** The plan's 6.3 h omits about 1,100 s:
- four updates without a prefetched scene (CTRL and SEARCH k25 and k31), about 150 s more each. In `run_r2`, k01,
  k05, k07, k13 and k19 took 794-840 s instead of 655 s;
- the first-time preparation of CTRL validation k24 and SEARCH validation k30 (SEARCH's scene identity differs),
  about 150 s more each;
- 8 test-scene preparations.

From `run_r2` `event_wall_s` I estimate about 23,300-23,500 s (6.5 h). That leaves a margin of about 8,300 s to
31,800 s, so the risk is low.

**Fix (optional).** Before an event, check the elapsed time plus an estimate of the event's length. Admit an event
that completed before the hard limit.

### 4. P3: SEARCH depends on a file in the parent run's folder, about 3.3 h after launch

**Where.**
- `tools/vnext_search_train.py:419-431`: both arms' checkpoint is `run_r2/W/update_k24_W_state.pth`.
- `:437-440`: SEARCH's first `load_full` happens about 3.3 h into the run.
- The parent's `rotate()` (`tools/vnext_watch_train.py:342-364`) deletes superseded states.

**Failure scenario.**
- If `run_r2` is resumed (its update k25 would rotate the k24 state away) or cleaned during the CTRL arm, SEARCH
  cannot start, and CTRL's 3.3 h are stranded.
- This needs a rule violation: the plan says the parent is not resumed, and only one GPU job runs at a time. The
  probability is low.

**Fix (cheap).** At start, copy or hard-link the SHA-checked k24 state into `out/` and point both arms at it.

### 5. P3: some invalidity aborts are recorded as `INCOMPLETE_DEV` and stay resumable

**Where.**
- The verdict mapping is at `tools/vnext_search_train.py:769`. Resume is refused only for `INVALID_HOST`,
  `INVALID_SOURCE` and `INVALID_PARITY` (`:395-399`).
- These checks fall outside that list:
  - `INVALID_RULE`: `:352`, `:356` and `:538`;
  - `INVALID_PAIRING`: `:664`;
  - `INVALID_EXCLUSIONS`: `tools/vnext_success_replay.py:512-513`;
  - P3 failures, raised as a plain `ValueError`: `:243` and `tools/vnext_watch_train.py:162`.
- The plan MD, line 90, says that each parity check, P3 included, "stops the run as INVALID_PARITY; resume is then
  refused".
- A refused resume also writes a new ABORT with `INCOMPLETE_DEV`, which overwrites the verdict in
  `CURRENT_STATUS.json`.

**Failure scenario.**
- A P3 failure, a latch or configuration mismatch, or a test-pairing mismatch produces an abort labelled
  `INCOMPLETE_DEV`. An operator may then resume a run that the plan says must stop.
- The checks are deterministic and rerun on resume, so no invalid event can be admitted. The problem is the
  misleading label.

**Fix.** Give every `INVALID_*` message its own verdict and refuse resume on it. Raise `INVALID_PARITY: P3 …` for
P3 failures.

### 6. P3: the host-fault baseline is taken per launch, so a reboot between launches hides a fault

**Where.** The baseline `before` is taken per launch at `:722`. The checks are at `:747` and `:771-776`, and the
resume check at `:395-399`.

**Failure scenario.**
- A machine-check crash that resets the host kills the driver without an ABORT file. This host has a history of
  such errors.
- `journalctl -k -b 0` restarts at the new boot, so the resumed launch takes a fresh baseline of 0 and continues.
- The fault that ended the previous launch is never compared.
- The same happens if the journal cannot be read inside the `except` block: `audit_error` is set and the verdict
  stays `INCOMPLETE_DEV`.

**Fix.** Record the boot ID per launch. Refuse resume across a boot change, or compare `-b -1` counts, unless a
person reviews it.

### 7. P3: P1 and P2 cover less than "CTRL equals the parent's continuation" and "arms see identical scenes"

**P1 covers only the deterministic evaluation path at k24** (`:595-613`). It does not cover:
- the critic weights: `critic_digest` hashes the critic's *input* states (`tools/vnext_success_replay.py:429`), not
  the critic network;
- the Adam states;
- the updater's RNG state;
- the stochastic collection path.

That state rests on other evidence, which I judge sufficient for a DEV continuation:
- the SHA-bound state file;
- `PPOUpdate.state_dict` covers all of that state (`motar_vnext/imitation/success_replay.py:373-396`), and the actor
  stays in eval mode;
- the parent's CPU test shows that a resumed updater equals the persistent one
  (`tests/test_vnext_watch_train.py:250-273`);
- the production-scale repeated k5 collection matched its original (`RESULT_WATCH_V1_K24_2026-12-08.md:64`).

P1 could still pass while CTRL differs on paths that the 512 deterministic validation episodes never visit, such as
the default-OFF branches added in `78f32ef4`. I read that diff: the OFF arithmetic is unchanged.

**P1 is first exercised in production.** The smoke skips it.
- It fails fast, after about 12 minutes, and a failure voids the folder.
- The two equal re-runs in `P1_CONTROL.json` predate this unit's reward and bench changes.
- I found nothing in the CTRL path that changes:
  - the `simple_v1` arithmetic is unchanged;
  - `scan_override` is unused under `simple_v1`;
  - `scene_digest` does not hash the configuration;
  - `per_env` has no reward fields.
- **Layout check (new in this revision).** I compared the smoke's CTRL k24 cell 0 with `run_r2`
  `validation_k24_W_0`. Every P1 key is present in both, and these match exactly:
  - the `per_env` keys;
  - the `native_reward_terms` keys (approach, first_sight, terminal, time, watch);
  - the `reward_diagnostics` keys;
  - the sub-keys of `per_env_terms`.

  So P1 can fail only on values, not on record layout.

**P2 checks scenes only at k25** (`:582-593`).
- Later training and validation scenes are prepared per arm, because the cache identity includes `reward_cfg`.
  They are never cross-checked during the run.
- In the smoke, scene digests are equal at k25, at k26 and in all four validation-k26 cells.
- A post-run comparison of `scene_digest` per (kind, k, cell) across arms would close this gap.

**P2 runs about 3.3 h after launch.** A failure there voids the run after CTRL has completed. The k5 repeat supports
production-scale reproducibility, so the risk is low.

**P1's reference records are not bound by SHA-256 in the plan.** The P1 record stores their hashes at run time. I
verified them; the full values are in the list at the end.

### 8. P3: the launch helper binds to whatever HEAD exists at launch, not to the reviewed SHA

**Where.** The current `/home/fair/motar_tmp/vnext_search_reward_20261208/launch.sh` (sha256 `82a5be86…`): line 9
sets `HEAD=$(git -C "$WT" rev-parse HEAD)` and line 31 passes `--expected-sha "$HEAD"`.
- The version I first reviewed is now `launch.sh.r1` (`81aeffa7…`), with the same lines 8 and 27.
- The only change adds an optional smoke-folder argument (`smoke_rN`), so a re-smoke writes to a new folder and
  keeps the first smoke's evidence. That change is correct.

**Failure scenario.** After the fix commit, any later commit, reviewed or not, would be launched. `--expected-sha`
then no longer guards the reviewed code.

**Fix.** Pass the reviewed SHA as an argument and compare it with HEAD.

### 9. P3: operational hazards that void or stop the run (each is policy-correct; listed for the operator)

- **A tracked edit in the worktree** gives `INVALID_SOURCE`, which cannot be resumed. `WORKLOG.md` was being edited
  during this review.
- **Untracked, non-ignored files:**
  - *At launch:* the driver refuses a tree with any untracked file (`:691`, where `SI.source_state` uses
    `git status --porcelain`). It does so before creating the output folder, so nothing is lost, even though
    `launch.sh` checks tracked files only.
  - *During the run:* a new untracked file fails the per-event check (`:745-746`). The abort is recorded as
    `INCOMPLETE_DEV`, because the tracked-file manifest is unchanged, and the current event is discarded.
- **Any kernel `segfault` line**, from any process including desktop apps, gives `INVALID_HOST`, because the count
  is compared with `!=`.
- **Device-wide GPU memory above 7,900 MiB** trips the watchdog, which reads the total from `nvidia-smi`.
  - A browser could cause this; the abort is resumable.
  - The parent's peak was 5,354 MiB, and about 858 MiB was in use when the GPU was idle.

## Memory versus disk: where else could the two forms disagree?

The coordinator asked me to look for other places like finding 1.

**How the forms differ.** Every record is written by `SI.jdump(SI.clean_nan(x))`
(`tools/vnext_student_imitation.py:130-153`). I tested the writer directly:

| In memory | On disk |
| --- | --- |
| Python or `np.float64` NaN or ±inf | `null`, silently |
| `np.float32` NaN | the write raises `ValueError` (`allow_nan=False`): a crash, never a silent difference |
| `np.bool_` | the string `"False"` or `"True"` (via `repr`), which reads back as truthy |
| tuple | list |
| integer dictionary key | string key |

**Every consumer of an in-memory record in the driver:**

| Consumer | Fields it reads | Can the forms disagree? |
| --- | --- | --- |
| `episodes()`, and through it `decide()` and the validation `detection` field | `t_first_det` | Yes. This was finding 1, now fixed. |
| P1 and P2 (`parity`, `:214-230`) | `per_env`, digests, native terms, diagnostics | No. Both sides are read from disk through the same writer (`load_record`, `:210-211`). |
| `Backend._cell` configuration check (`:351-356`) | `config` | No. Both sides go through `clean_nan` and `jdump`. |
| Final-test pairing signature (`:661-664`) | seed, bars, offset, scene digest, exclusions | No. It compares in-memory records with in-memory records, of the same types. |
| `RC.density_summary` | outcome, hold entry, exclusions, table counts | No. None of these fields can be NaN. |
| `WT.watch_metrics` | the `watch_*` counters | No. They are lists in both forms, and the step-index fields that may be NaN are skipped. |
| `audit` and `WT.reward_audit` | reward terms and returns | No. They run in memory only, and a NaN raises. |
| Arm stops in `decide()` | `stopped` in STATE.json | No. Integers and strings round-trip exactly. |
| Safety-stop, rollback and abort flags | table counts, update result | No. They are Python ints and bools; `success_replay.py:462` and `:560-568` set the literals. |

**Checks on real outputs.**
- None of the 438 smoke JSON files holds a value written with `repr()`: there are no "True" or "False" strings and
  no `array(` values. `safety_stop` and `rollback` are JSON booleans.
- The record layout P1 compares is identical in `run_r2` and in this commit (finding 7).
- Other `t_first_det` readers in vNext code convert NaN explicitly: `vnext_filter_v2_bench.py:117`,
  `vnext_student_imitation.py:490`, `x2f.py:173-175` and `:201`, and `bench.py:871`. Of these, only `SI.per_env`,
  which just copies the values, is on this run's path.

**Residual (P3, no action needed now).** A future record field of type `np.bool_` or `ndarray` would be written as a
repr string and read back differently. No such field exists today.

## Evidence for the PASS items

### Criterion 1: plan ↔ code, item by item

| Plan item | Where the code does it | Result |
| --- | --- | --- |
| Arms and rewards | `reward_config` (`:98-100`). `check_plan` (`:158-167`) pins the versions, the `simple_v1` defaults and the search coefficients k = 5 and cap = 5. The cell configuration check is at `:353-356`. In the smoke, the SEARCH k25 cell configuration is `simple_search_v1` with 5.0 and 5.0. | Matches |
| Initial state | `load_full` checks SHA-256 and format; the actor digest is checked at `:420-424` and `:441-442`, and the learning rates at `:443-445`. I verified the file's SHA-256 (`79cde655…`) and the `run_r2` STATE digest (`34e306fa…`); the smoke's INITIAL actor digest is `34e306fa…`. | Matches |
| Event order | `events()` (`:178-187`) gives 30 events, as the test checks. | Matches |
| Seeds | `event_seed` (`:190-195`) uses `event_index` keyed by (kind, k), the same in both arms. `check_plan` (`:149-152`) checks that index against the parent's event positions; for example, update k25 is 29, giving 145029. The updater is built before `seed_globals` (`:471-472`). The action seed is 144000 + k (`:533-534`). The final test calls `seed_globals(145900)` before each policy (`:659`). | Matches |
| Training scenes | `train_spec` (`:198-203`); `check_plan` checks equality with the parent's k25..k36 (`:137-138`). | Matches |
| Validation and test cells | Validation equals the parent's 4 cells (`:139-140`). Test seeds 147001 and 147002 are absent from every parent population (`:143-145`); I found no vNext use of them in the repository. | Matches |
| PPO | `plan.ppo` equals the parent's (`:124`). Minibatch 2624 and the actor mask are set at `:366-367`. Clip 0.2, 4 epochs, grad-norm clip 1.0, KL 0.04 with rollback, and no entropy term are fixed in `PPOUpdate` (`success_replay.py:479-560`). | Matches |
| Per-arm safety stop | `:544-549`. The stop happens before the update, and the arm keeps its prior checkpoint. Its later events are recorded as skipped (`:468-469`). The other arm and the final test still run. The label gets `+ARM_STOPPED_Kk` (`:291-292`). The CPU test covers this path. Training-batch target collisions at k24 were 21/656; the stop threshold is 66. | Matches |
| P1, P2, P3 | **P1** (`:595-613`): 6 keys plus 2 diagnostic keys, exact, on all 4 cells; a mismatch gives `INVALID_PARITY` and resume is then refused. **P2** (`:582-593`) runs before the stop check and the update. **P3** runs through `audit` on every update (`:539`) and on every validation and test cell (`record_diagnostics`, `:512-516`), with the exact term set and the float32 replay. `native_float32` is always present (`reward_diagnostics.py:36-44`). The search sum is checked against [0, cap + 1e-4]. | Matches, except the P3 abort verdict (finding 5) |
| Final test | `:637-675`. The CTRL reward (`simple_v1`) is used for all policies. The weights are hash- and digest-checked, the signature check guards pairing, and identical actors are evaluated once. | Matches |
| Decision labels | `:280-292` matches the plan's text. Mechanism metrics: finding 1, now fixed. The rule itself: finding 2. | Labels match; mechanism metrics fixed in the working tree |
| Resources and limits | `resources` equals the parent's, and the launch caps match the plan's command. The internal 31,800 s limit is at `:743`. The launch disk check requires 3.5 GB (`:714`). | Matches, except finding 3 |
| Smoke transform | `plan_for_mode` (`:71-95`) matches the plan's overrides and seeds 149201-149499. The smoke's event indices run from 0 (`validation_k24`, `update_k25`, `update_k26`, `validation_k26`), as its STATE shows, and minibatch stays 2624. | Matches |

### Criterion 2: isolation of the two arms

- **Initial state.** Both arms start from the same checkpoint reference (`:430`). In the CPU test, the k25 full
  states of CTRL and SEARCH both equal the initial state, Adam and RNG included.
- **Scenes.**
  - The prepared-scene keys include the arm (`:320-322`).
  - `set_arm` joins and clears pending work on an arm switch (`:324-330`).
  - The on-disk cache identity hashes the full configuration, reward included
    (`vnext_scene_preparation.py:165-173`), so each arm has its own cache entries.
  - `scene_digest` hashes only the scene tensors (`bench_batched.py:311-329`).
- **RNG.** A fresh updater is built, and `load_full` restores the arm's own RNG before the global seed is set, so no
  RNG state crosses arms.
- **Prefetch.** A prefetch is requested only for the same arm's next training scene (`:531`).
- **Reward coupling.** The reward path builds new tensors and never writes into pipeline outputs.
- **P2 keys.** The fields P2 compares hold no reward values (`SI.per_env` keys).
- **Smoke.** P2 is equal on all 4 keys, and scene digests are equal across arms for every event.
- **Final test.** It does not depend on evaluation order:
  - the global seed is reset per policy;
  - scenes are loaded from the cache with the same identity;
  - evaluation is deterministic.

### Criterion 4: parent equivalence

- `check_plan` (`:116-152`) pins the parent plan's SHA-256 and checks equality of:
  - PPO and resources;
  - the safety stop, the outcome rule and the planner;
  - the updater constructor seeds;
  - the training scenes and validation cells;
  - the seed bases and event indices.
- `Backend._cell` mirrors `WT.NativeBackend._cell`: the same `SRD.cell` arguments, plus a configuration check.
- The prefetch pattern equals the parent's (k % 6 matches `validate_at`). It affects timing only.
- P1 is exact on the 4 k24 cells, and the layout of the fields it compares is unchanged. Its limits are in finding 7.

### Criterion 5: durability, resume and rotation

- **Admission.** An event is admitted only after `after_event` (`:479-483`), and the STATE write is atomic with
  fsync. The test `test_invalid_event_is_not_committed` covers this.
- **Resume checks** (`:394-415`):
  - it refuses the three invalid verdicts;
  - it requires the same source SHA, plan SHA-256 and mode;
  - the completed list must be a prefix of the event list;
  - partial outputs of the next event are renamed. The globs cover the cell directories, receipts, `_state.pth`
    files, the P1 and P2 records, and `final/`.
- **Arm switch.**
  - In the CPU test, a run paused at `validation_k26_CTRL` and resumed ends with the same states and decision as an
    uninterrupted run. With the fix, the test records carry NaN in memory, so this now also covers the decision's
    detection fields.
  - The CUDA smoke paused after `update_k25_SEARCH` (`PAUSED_DEV`) and resumed to `COMPLETE`, with kernel counts
    0 → 0.
- **Rotation.**
  - The kept set is each arm's current checkpoint (`:496`).
  - Only files inside `out` are deleted (`:502`), and only after STATE commits.
  - The borrowed k24 state, the INITIAL weights and the validation weights are never deleted.
  - A safety-stop entry points to the still-current checkpoint.
  - In the smoke, the k25 states were rotated away and the k26 states kept.

### Criterion 7: smoke, judged after the coordinator's smoke-ended message

- **Two legs, both at source `567e2728` with a clean tree:**
  - Leg 1, `smoke_20261208_212309.log` (52 lines), ran with `--pause-after-event update_k25_SEARCH` and ended
    `PAUSED_DEV` (`LAUNCH_00_DONE.json`).
  - Leg 2, `smoke-resume_20261208_212525.log` (114 lines), ran with `--resume` and ended
    `COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW` (`LAUNCH_01_DONE.json`).
- **Host.** Kernel counts were 0 → 0 in both launches and are still 0 now; no CPU was offline.
- **Logs.** 0 tracebacks and 0 lines containing "error"; the only warnings are torch.load `FutureWarning` lines
  (20 and 52).
- **Events.** 8 events completed in plan order, with the smoke's event seeds (149400-149403 and 149499). Updates took
  9-14 s, validations 40-43 s and the final test 233 s.
- **Watchdog peaks.** GPU 1,157 MiB; RSS 1.71 GiB; minimum available RAM 17.9 GiB; minimum free disk 10.47 GB.
- **CUDA.** Every event type ran on `cuda:0` (RTX 3070) with TF32 off: validation k24 and k26, updates k25 and k26 in
  both arms, and the final test.
- **Parity.** P1 is `SKIPPED_SMOKE`, as the plan says. P2 is equal on all four keys.
- **P3.**
  - The first-batch audits pass with `exact_sequential_float32`: CTRL has the 5 terms and SEARCH has 6.
  - SEARCH's per-episode search sums lie in [0, 0.388]; none reaches the cap.
  - The KL values of the two arms differ, so the reward reaches the update.
- **Final test.**
  - Three distinct actor digests, each evaluated separately on 8 cells.
  - CTRL's and SEARCH's records differ (for example `min_tdist`), although their first-detection times coincide.
    That is plausible after two 8-environment updates.
- **Rotation.** The k25 states were removed; the k26 states and the initial weights were kept.
- **Anomaly.** Finding 1: wrong mechanism counts in the decision and validation records. It is fixed in the working
  tree and verified on these records by CPU replay; the fix commit still needs a CUDA re-smoke.

### Criterion 8: quantified non-risks

| Resource or risk | Measured or estimated | Limit |
| --- | --- | --- |
| Disk | 10.47 GB free at the smoke's lowest point; plan forecast 0.3 GB | 2 GB guard; 3.5 GB needed at launch |
| RSS | Parent peak 11.3 GiB; same rollout size here | 15 GiB |
| GPU memory | Parent peak 5.35 GB | 7.9 GB |
| PPO update time | About 40 s | About 1,185 s left of the 1,800 s batch budget |
| Route exclusions in the 8 fresh test cells | `run_r2` rate of 14 in 13,120 episodes gives P(≥ 3 of 128) ≈ 4e-4 per cell, ≈ 0.3 % over 8 cells | `INVALID_EXCLUSIONS` at ≥ 3 of 128, which would repeat on resume |

## Notes for reviewer B's scope (criteria 3 and 6)

- **Mechanism test.** The vacuous mechanism test I reported at `567e2728` (`FakeBackend` emitted `None`, the disk
  form) is fixed by the diff: the fake record now carries NaN in memory, and both new assertions fail on the old
  code.
- **Remaining small gap.** No test asserts the `VALIDATION.json` `detection` field.
- **TensorBoard path untested on CPU.** The CPU tests run with `tb=None`; only the smoke covers the TensorBoard
  scalars. `SI.TB.scalars` skips `None` and non-finite values, so a safety-stop receipt with `final_mean_kl=None` is
  safe.

## SHA-256 of the files reviewed

**Repository:** commit `567e2728`, plus the uncommitted diff to two files.

```
# the two files the diff changes: 567e2728 version, then working-tree version
262819d64e144006c0cc6e65a21bd7587553fbcfe69570356864bf2150d246f2  tools/vnext_search_train.py @567e2728
44fa645e48a85e3b792b748c5a57caf51255951e43cb145c43cd1541f165b85a  tools/vnext_search_train.py (working tree, with the fix)
415cf120550c34ad04084231eff42d77159452116fa63c83f064002eb6e164c6  tests/test_vnext_search_train.py @567e2728
f0be0579319ae1c369de412ce45b90634a8c6669a6aff52623decaf9a11fece2  tests/test_vnext_search_train.py (working tree, with the fix)
4ad2d751dcc24096a2b687546b34e57e0793d5a2af320c19b0dd522eae84deb7  output of `git diff` (the reviewed fix)
# unchanged since 567e2728
2ae2089c151275e64abf52c7d3ca835b7cbba6927e24c642ffde6fff7ee1520a  tools/vnext_watch_train.py
4aae802bd3828b586f34000c7c0b3fa17f4fa22ef8ea99a2686574fafedfa9c3  tools/vnext_reward_contrast.py
767f5b4b0537ad61d3fa4f992bcc8380214c418839d50effd73d0f43ad1a1b60  tools/vnext_success_replay.py
fa721a6b0c21bd888f68c701bb174e61f329a39f152eec02d480909edcac17bc  tools/vnext_scene_preparation.py
1256b3598701738d539421e5092e52dc0d2e9d655b7ed60e6a3dc9165f52425f  tools/vnext_student_imitation.py
d656c1cd47388a4fd9a9a7941b9f3be473233cf196ee26b11d0e09bc1a5fe8db  motar_vnext/imitation/success_replay.py
04f0318549fad7eeb88432af3532c8e73e4c293a664add8218e8e1dce178ef5a  motar_vnext/imitation/student.py
e14b8bdcb35b1c3462549e10224ebfad478e682d0380fae45bdad907ef8912c4  motar_vnext/imitation/reward_diagnostics.py
63e975d4c339db4df1cebd15c9ae024c963717c35e682930c101662109a12e9e  motar_vnext/outcome_reward.py (diff only)
94bb055990497efe65d98f0a85b8027058c5564119cc3274a6a037c2eb4b4038  motar_vnext/bench.py (diff only)
e106587a3360cedc52a290c4af30fd41e18cc99bf69e5dff5f6bde10ed70d94b  motar_vnext/bench_batched.py (diff, reward call, scene_digest)
b19e8c7f7c738a6bfc2a37482141abe167548073580b29df9816c10bd0d30252  motar_vnext/x2f.py (_opt and t_first_det use only)
f15d4a96d119bb827b6e4a74a67c073308e1be7501ea002bc08683794212db97  tests/test_vnext_watch_train.py (resume test only)
3ae2fd58b0d8ad86b080cda7b663979a6fffab55dd8e5e1becf736c5cf26662f  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json
b72125894430e7ba7e7d2e481a4c275c2421c1c095a4779923bf0e0311b3922c  docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.md
e08353ca36e5cfd213a527c3057246fbe26e09533cc1cf088532ad156666d338  docs/evidence/vnext_search_reward_2026-12-08/p1_control.py
b3c82b7f7f177b307a0dd99ede57961d693e323f11fdcdd824bb230b05d5195a  docs/evidence/vnext_search_reward_2026-12-08/P1_CONTROL.json
46b75df4407668b4e6f1d49c27fd6426900b48290031a8b20ac4f55bc8e77ba0  docs/evidence/vnext_search_reward_2026-12-08/DESIGN_ANALYSIS.json (cited numbers only)
c049cd1cef4ecec4a06ee59de43ef2aaa133a3a59f19d3e1f71df3731267ec88  docs/evidence/vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_TRAIN_2026-12-07.json
42a2c937044455a2e415993b7b26450f6ab6f26b2a74a8b70c2d1c9433c595dd  docs/evidence/vnext_2026-11-30/student_imitation/RESULT_WATCH_V1_K24_2026-12-08.md (parts)
```

**Outside the repository:** paths relative to `/home/fair/motar_tmp/vnext_search_reward_20261208/` unless absolute.

```
50738263d61267f68f9e1043e04eb26293b805005f0c5a25f62c9d05698d6775  review_r1_brief.md
82a5be861664502e7133035e637e051ed8bf8d1b1cc3f47a7f2b8c55b9f4252f  launch.sh (current)
81aeffa7bb389dcc241f9cc35f26ad91b7a3ff77d9fcfb9fcc88bd264f5e7a13  launch.sh.r1 (the version first reviewed)
85c54a3f8c388226c70a1621912ca0a01fcf6f51bbab756dad31cd22ce1d5776  check_smoke.py
01cfe3ae617c81400e2d0d17b412c2c087bd55d4e06063a6f36beeff9e6289a8  smoke_20261208_212309.log (grep only)
32f76cf27ee280e92f63893eb5aef5b6be9b30fb504b59c334712ebe824eabbc  smoke-resume_20261208_212525.log (grep only)
36cbd9f21d77acc3e4279f5467febb62a5a50afdd296418fd413209f7a5e35ad  smoke/LAUNCH_00_DONE.json
bca45e043821409864044a3d2a970bbef73a8c02b93f6f1e2a11493525a4cd0b  smoke/LAUNCH_01_DONE.json
65a39b77485ba426067b763207c494ce793fef1af8f04bca9329e6c9e4373135  smoke/STATE.json
6211715925255e2f911b9892a6fd890d29037c142e61ab543f8464bed383745a  smoke/final/final_test_RESULT.json
9b670a8709737ef01aa3e7162131d357aa69935b6848a5cdcbebf5397850fd71  smoke/CTRL/validation_k24_CTRL_VALIDATION.json
b2dc9535148d869385572d174ae75d71aafd3491c4b5572276c507a396fd1043  smoke/SEARCH/update_k25_SEARCH_PARITY_P2.json
423f7611b1312a46fd80c32f864aa06328860d52bb189d71803fb780dd633075  smoke/CTRL/update_k25_CTRL_FIRST_BATCH_AUDIT.json
f76032644d05f4c3403f21ed15d1daa7075e11724b103723bb4f7d9887b8f0f0  smoke/SEARCH/update_k25_SEARCH_FIRST_BATCH_AUDIT.json
79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/update_k24_W_state.pth (hash only, not loaded)
d1f7f42ebb86013282e1dbdba982b153a5d859ec7464534e81f4edb4a2f1861d  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_0/RESULT.json
35181306f203f4263d19d7df7ade615cd2bec6632df4cd7daf15aff27bb5619e  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_1/RESULT.json
1f43efdff6fef6f95bcc11c2016b048aee45187337dd7d53918e94f95a521090  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_2/RESULT.json
31782fc16cbd222b7a7f7e09cd84fbbc3a3cec485beae0390aa75e07fece3ace  /home/fair/motar_tmp/vnext_watch_train_20261208/run_r2/W/validation_k24_W_3/RESULT.json
```

The smoke's per-cell `RESULT.json` files (`smoke/final/final_test_*_[0-7]`, `smoke/CTRL/validation_k2[46]_CTRL_[0-3]`
and `smoke/SEARCH/validation_k26_SEARCH_[0-3]`) were read for the replay but not hashed one by one. They are
unchanged smoke outputs, and the files above that bind them did not change.

---

# REVIEW_B: search reward (CTRL simple_v1 vs SEARCH simple_search_v1), pre-launch review r1

- Reviewer: B, an independent fresh-context reviewer. Read-only on every repository. This is the only file it wrote,
  apart from probe scripts in its own scratch folder.
- Model: Claude Opus 5.5 (`claude-opus-5-5`)
- Date: 2026-12-08
- Worktree: `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, base `7dcf34f2`
- Bytes reviewed:
  - The unit as it stood at review start. It was committed during the review as `567e2728`; every reviewed file at
    HEAD has the review-start SHA-256 (table at the end; it matches `FILES_AT_REVIEW_START.sha256`).
  - Later, the author changed two files in the working tree, uncommitted, to fix finding 1:
    `tools/vnext_search_train.py` and `tests/test_vnext_search_train.py`. Those current bytes were also reviewed
    (finding 1).
- Scope: criterion 3 (the term), criterion 6 (the tests), bench wiring, the timing of `mass_ruled_out` and
  `det_valid`, the `reward_audit` `term_names` change, and the observation contract. Findings 1 and 7 are outside
  this scope; they are noted.
- Reviewer A's report was not read, to keep the two reviews independent.

## Verdict: GO_WITH_FIXES

The search term is implemented as the plan specifies, and it is wired identically in both benches. No change to the
reward is needed.

Before launch:
1. Commit the driver fix for finding 1 (P1).
2. Re-run the CUDA smoke at the new HEAD. Check that the never-detected counts in `final/final_test_RESULT.json` and
   in the validation `detection` summaries equal the `None` entries of `t_first_det` (excluding prior-route
   exclusions) in the matching on-disk `RESULT.json` files.

## Status per scope item

| Item | Status |
| --- | --- |
| Criterion 3. The term matches the plan formula: eligibility before the first detection, start-up SCAN exclusion, per-episode cap, reset, per-env independence, no ground truth, simple_v1 unchanged | PASS |
| Criterion 6. Tests are non-vacuous and every rejection test has a positive control | PASS (coverage gaps in finding 6, P3) |
| Bench wiring. `scan_override=finfo["d_scan"]` gives the same term, with the same timing, in the CPU and batched benches | PASS. CPU and batched were compared row by row only on legacy-RNG CPU (test). The CUDA path was checked by code reading and by the smoke's per-episode sums. |
| Timing of `mass_ruled_out` and `det_valid`: same step, 0 on detection frames, never paid after the first detection or during SCAN | PASS (finding 2 is a P3 boundary note) |
| `reward_audit` `term_names` change: parent behaviour unchanged, term-set check non-vacuous | PASS |
| Observation contract: no ground-truth path into the actor | PASS |
| Outside scope: the driver's mechanism metrics (finding 1) | FAIL at `567e2728`. The fix in the working tree passes on CPU and is caught by a negative control (finding 1). The CUDA re-smoke is NOT_TESTED. |

## Evidence

### Code reading

**The term.** `motar_vnext/outcome_reward.py:684-727`, `_step_simple(search=...)`.
- All input checks (lines 692-702) run before any state changes.
- Lines 718-727:
  - `found = search_found | detected`, so a detection at step t is included;
  - `eligible = ~found & ~scan`;
  - `raw = k * clamp(mass, min=0)` on eligible rows;
  - `pay = min(raw, clamp(cap - search_sum, min=0))`;
  - `search_sum += pay`; `search_found = found`.
- This equals the plan: search_t = min(k·max(m_t,0)·e_t, cap − Σ_{s<t} search_s), floored at 0. Every operation is
  elementwise over envs.
- `reset()` zeroes `search_sum` and `search_found` for the reset ids. The hand-computed test checks this after a
  reset (`tests/test_vnext_search_reward.py:84`).
- Only `simple_search_v1` passes `search=(mass_ruled_out, detected, scan_override)` (lines 760-772). The
  simple_v1 path calls `_step_simple(search=None)`, whose arithmetic is unchanged.

**The inputs, all from the same step.**
- `det_valid`: `motar_vnext/pipeline.py:349` (detector emulator; `fp_rate` 0.0).
- `mass_ruled_out`: `pipeline.py:409`, `p_detect · Σ belief.prob · (seen & ~det_valid)`. It is exactly 0 on a
  detection frame. It is computed before `belief.update` (410) and before `modes.update` (419).
- `d_scan`: `pipeline.py:504/632` on CPU and `motar_vnext/gpu_port.py:460/566` in the batched bench. It reads the
  mode after the same step's `modes.update`.
- `BatchedPipeline` inherits `_step`; its own `_command` sets `d_scan` with the same code.
- Both benches pass `scan_override=finfo["d_scan"]`: `motar_vnext/bench.py:806` and `motar_vnext/bench_batched.py:870`.
  `detected` is `det_valid & alive`. The bench sums terms only over alive rows (`bench.py:808-809`).
- RECOVER is off and `reset_map` is never triggered, so the start-up SCAN is the only SCAN before the first
  detection.

**No ground truth.**
- The three inputs are the belief map (cells seen by the camera), the emulated detector's validity flag and the
  planner mode. None of them is an actor observation, and the reward reaches only returns and critic targets.
- The smoke's P2 parity is `equal: true` at `SEARCH/update_k25_SEARCH_PARITY_P2.json`. Its keys include `per_env`
  and `observation_digest` (`tools/vnext_search_train.py` `P2_KEYS`). So from the same k24 state, SEARCH's first
  collection has the same observations and outcomes as CTRL's.

**`reward_audit`.**
- `tools/vnext_watch_train.py` `reward_audit(record, term_names=OR.SIMPLE_TERMS)` replaces the literal 5-term set
  with `set(term_names)`. With the default, behaviour is the parent's.
- `tools/vnext_search_train.py:235-247` `audit()` passes the SEARCH term set and bounds each per-episode search sum
  to [0, cap + 1e-4].

### Tests run (CPU only)

All were run with `CUDA_VISIBLE_DEVICES=""`, `taskset -c 16-19` or `16-23`, `nice -n 10`, `prlimit`.
- `tests/test_vnext_search_reward.py`: 7/7 OK.
- `tests/test_vnext_search_train.py` at HEAD, selected:
  - `test_reward_audit_term_set_is_checked`: OK
  - `test_arm_rewards_and_native_configuration`: OK
  - `test_cell_checks_latch_and_the_arm_configuration`: OK
- `tests/test_vnext_watch_train.py` (parent) controls:
  - `test_reward_audit_positive_and_negative_controls`: OK
  - `test_native_float32_drift_and_corruption_controls`: OK
- Current working tree: see finding 1.

### Probes

The scripts are in the volatile scratch folder `/tmp/claude-1000/s/244904162024/scratchpad/`. They are not
committed.

**`probe_search_term.py`** (sha256 `a669eeff…`). CPU bench with a production-like config: seed 7001, 185 bars,
8 envs, 600 steps, legacy RNG, watch_v1, R6, latch off, SCAN on, with hover and spin requesters.
- On every row, the term equals the plan formula recomputed from per-step mass, `det_valid` and `d_scan`.
- Mass is 0 on every detection frame.
- `detected == det_valid & alive`.
- `d_scan == (mode == SCAN)` on every row.
- 7 detection rows fell inside SCAN; nothing was paid after them.
- Pay on the first 3 steps after SCAN ends: 0.010-0.016 per episode.
- Never-detected hover: 0.36-0.37 per episode. Spin at 0.8 rad/s with detection near 50 s: 1.06-1.09.

**`probe_testcfg.py`** (sha256 `e19ec6bc…`). The bench test's own config.
- 246 SCAN rows and 79 post-detection rows have mass > 0, so the zero assertions bite today.
- 2 detection rows fall during SCAN.
- 1 of 6 envs is detected.

**`probe_audit.py`** (sha256 `6daa4cfc…`).
- Search sums of 5.001 and -0.001 are rejected ("search term outside [0, cap]").
- NaN is rejected earlier, by `reward_audit`'s finiteness check.
- The production `exact_sequential_float32` replay accepts a 6-term SEARCH record with the SEARCH term set. It
  rejects the same record with the default term set, and when the native search term is missing.

**`probe_nan_fix.py`** (sha256 `4cf4f831…`): finding 1.

### CUDA smoke (the author's, inspected read-only)

Folder: `/home/fair/motar_tmp/vnext_search_reward_20261208/smoke`, COMPLETE at `567e2728`.
- CTRL has 5 terms and SEARCH 6.
- Audits PASS in `exact_sequential_float32` mode.
- P2 is equal.
- SEARCH per-env search sums are 0 when the target was detected during SCAN, and about 0.29-0.39 when it was never
  detected within the 12 s horizon.
- The final test scores every policy with simple_v1.

## Findings

### 1. P1: never-detected episodes are counted as detected in the driver's mechanism metrics

This is outside my scope; I found it in the smoke.

**Where (567e2728).**
- `tools/vnext_search_train.py:265`: `d['detected'].append(per['t_first_det'][i] is not None)`, and `:266`, which
  stores the raw value.
- Consumers:
  - `detection_times` (`:270-278`);
  - the `decide` mechanism block: `never_detected_search_vs_ctrl` (`:295`) and `never_detected_timeouts` (`:298`);
  - the validation `detection` summary (`:626`).

**Cause.**
- The bench returns `t_first_det` as a tensor with NaN for never detected (`bench.py` `t_first_det.cpu()`). In memory,
  the record's `per_env` list therefore holds NaN.
- Only the on-disk copy (`write_x` / `clean_nan`) holds `None`.
- The driver computes its summaries from the in-memory records, so `NaN is not None` counts as detected.

**Observed in the smoke.**
- `final_test_RESULT.json` reports `never_detected = 0` and `never_detected_timeouts = 0` for every policy, and the
  censored and detected medians are null (a NaN median, written as null).
- The SEARCH final-test `RESULT.json` files hold 15 of 32 never-detected episodes, all of them timeouts.
- The validation `detection` summaries also report 0 never-detected, while the records show 8/16 (CTRL k24) and
  9/16 (SEARCH k26).

**Impact.** In the 6.3 h run, every mechanism number would be wrong:
- the paired never-detected comparison;
- the censored first-detection time;
- the never-detected timeouts.

These are the quantities the search term is meant to move. The primary label (paired success) is not affected.

**Fix status: uncommitted in the working tree.**
- `tools/vnext_search_train.py`, now sha256 `44fa645e…`:
  - lines 266-271 set `seen = t is not None and bool(np.isfinite(t))` and store `None` when not seen;
  - every consumer reads through `episodes()` (lines 300-304, 631-632, 672), so the fix covers every path.
- `tests/test_vnext_search_train.py`, now `f0be0579…`:
  - the fake records now write NaN, as the bench does;
  - a new test, `test_episodes_count_nan_and_none_as_never_detected`, covers NaN and None and has an all-detected
    positive control;
  - the full-run test now cross-checks the never-detected counts against the None entries in the on-disk
    `RESULT.json` files.

**My check** (`probe_nan_fix.py`, CPU, in-memory patch only).
- Current code: the new test, the full-run test and `test_decision_labels` pass (3/3).
- With `episodes()` patched back to the HEAD version, two fail:
  - the new test: the detected list comes out all True;
  - the full-run test: `0 not greater than 0`.

  So the negative control bites.

**Required.**
- Commit both files.
- Re-run the CUDA smoke at the new HEAD and compare the counts with disk, as in the verdict. The CPU tests cover the
  NaN path. The CUDA bench path, end to end, is NOT_TESTED until the re-smoke.

### 2. P3: one-step frame/command offset at the end of the start-up SCAN

**Where.** The frame-time mass is set at `pipeline.py:409-419`, `d_scan` at `pipeline.py:504/632`, and the reward
call is at `bench.py:806`.

**Scenario.**
- Step t's frame is captured at the start-of-step pose, before step t's command. `d_scan(t)` is the mode after
  `modes.update` at t.
- When SCAN ends at step t0, the next 1 + command delay (1-2) steps view poses still set by the SCAN rotation, and
  those views are paid.

**Size.** 0.010-0.016 per episode in the CPU probe, 0.2-0.3 % of the cap of 5. No action needed. The plan may list
it as a limit.

### 3. P3: a per-step device-to-host sync in the SEARCH arm only

**Where.** `motar_vnext/outcome_reward.py:702`, `bool(torch.isfinite(search[0]).all())`.

**Effect.**
- On CUDA, every SEARCH step forces a sync that CTRL does not. This affects wall time only; results are
  deterministic and unchanged.
- The batched bench already syncs every step (`bench_batched.py:908`, `:912`), so the extra cost is likely small.
  In the smoke at n = 8, compute was 8.9 s and 9.4 s for SEARCH against 8.6 s and 8.2 s for CTRL.
- Keep the check, because it fails closed. Do not read any wall-time difference between the arms as a result.

### 4. P3: the term separates searching from spinning in place only weakly (an interpretation limit)

**Where.** `DESIGN_ANALYSIS.json` `result.{SPIN,POLICY,PLANNER}.A2_mass_ruled_out.never_detected.paid`. The plan
quotes only the POLICY value (`PLAN_SEARCH_REWARD_2026-12-08.md:35`, `:53`).

**Numbers.** Median never-detected eligible mass (p90 in brackets):

| Arm | Median mass (p90) | Reward at k = 5, per episode |
| --- | --- | --- |
| SPIN (1.56 rad/s, no travel) | 0.2657 (0.2708) | 1.33 |
| POLICY | 0.3108 (0.4651) | 1.55 |
| PLANNER | 0.3374 (0.4680) | 1.69 |

Spinning in place earns about 85 % of the policy's median.

**Scenario.**
- SEARCH can collect most of the term by rotating more, without travelling to unseen space.
- A null result, or a "rotates more, finds no more" result, is then a property of the term, not evidence against
  search shaping.
- This is not a defect, because the term is what the plan specifies. Add it to the plan's limits.
- After the run, report the yaw rate and path length of never-detected episodes per arm if they are recorded.
  Otherwise mark them NOT_RECORDED.

### 5. P3: inert search parameters appear in every config record

**Where.** `motar_vnext/outcome_reward.py:626-627` sets the defaults `simple_k_search = 5.0` and
`simple_search_cap = 5.0`.

**Scenario 1.** CTRL's `RESULT.json` config shows `simple_k_search: 5.0` although CTRL runs simple_v1, where the
term is inactive. A reader may assume CTRL had a search term.

**Scenario 2.**
- `dataclasses.asdict(RewardConfig)` now has 45 keys; every record written before `567e2728` has 43. I checked
  `run_r2/W/validation_k18_W_1/RESULT.json` (43 keys, no `simple_k_search`).
- Any exact config comparison against an older record therefore now fails closed. For example,
  `tools/vnext_success_replay.py:738-740` (`_check_continuation_cell`) raises "continuation cell native
  configuration mismatch" when it continues an old run.
- This run is unaffected: the P1 and P2 keys exclude config.

**Suggestion.** No code change before launch. Note in the plan or WORKLOG that the two fields are inert under
simple_v1.

### 6. P3: test coverage gaps (criterion 6)

**What is covered.** Every rejection test has a positive control:
- fail-closed checks against a valid call;
- config validation against valid values;
- k = 0 bitwise equal to simple_v1, against k = 5;
- the bench test asserts that SCAN rows, positive-term rows, a detected env and an undetected env all exist.

**Behaviours no test covers.**
- **a. No row-level magnitude check on real bench rows.** The transition snapshot has no `mass_ruled_out`
  (`tests/test_vnext_search_reward.py:181` keys), so the bench tests check only zeros and positivity. A wrong scale,
  or mass taken before the `~det_valid` mask, would still pass. My probe checked the magnitude once
  (`term_equals_rederived` True).
- **b. The zero checks at lines 200-201 are not guarded against vacuity.** They bite only if mass > 0 on SCAN and
  post-detection rows, and no test asserts that. Today there are 246 and 79 such rows. A future change that zeroed
  mass during SCAN would make line 200 vacuous without any failure.
- **c. The hand-computed sequence (lines 60-86) never has a detection during SCAN.** The bench test's config has 2
  such rows; the cumulative `found` covers them only implicitly.
- **d. The CUDA path and the driver have no row-level audit.** With `telemetry_keys=()` the run saves no per-step
  rows. The per-episode bound [0, cap + 1e-4] cannot detect pay during SCAN or after a detection. The CUDA path rests
  on CPU-vs-batched equality on legacy RNG and on code identity.
- **e. The CPU tests do not run the `exact_sequential_float32` replay** with a 6-term SEARCH record through
  `reward_audit(term_names=SIMPLE_SEARCH_TERMS)`. `probe_audit.py` shows it accepts and rejects correctly.
- **f.** Before the uncommitted fix, no test fed a NaN `t_first_det` (finding 1). The fix adds one.

### 7. P3: `P1_CONTROL.json` will bind the pre-fix driver

**Where.** `docs/evidence/vnext_search_reward_2026-12-08/P1_CONTROL.json` `driver_sha256 = 262819d6…`, the
`567e2728` driver. It is written by `p1_control.py:66`.

**Scenario.**
- After the finding-1 commit, the launched driver's hash differs from this binding.
- The P1 control uses only `S.parity` with `P1_KEYS` (`p1_control.py:28`), not `episodes()`, so its PASS still
  applies. Nothing reads `P1_CONTROL.json` at launch.
- Re-run `p1_control.py` at the new HEAD, or record in the WORKLOG that the change is outside the P1 path.

## Files reviewed (SHA-256)

### At review start (equal to HEAD `567e2728`)

| File | SHA-256 |
| --- | --- |
| `motar_vnext/outcome_reward.py` | `63e975d4c339db4df1cebd15c9ae024c963717c35e682930c101662109a12e9e` |
| `motar_vnext/bench.py` | `94bb055990497efe65d98f0a85b8027058c5564119cc3274a6a037c2eb4b4038` |
| `motar_vnext/bench_batched.py` | `e106587a3360cedc52a290c4af30fd41e18cc99bf69e5dff5f6bde10ed70d94b` |
| `tools/vnext_watch_train.py` | `2ae2089c151275e64abf52c7d3ca835b7cbba6927e24c642ffde6fff7ee1520a` |
| `tools/vnext_search_train.py` (review start = HEAD) | `262819d64e144006c0cc6e65a21bd7587553fbcfe69570356864bf2150d246f2` |
| `tests/test_vnext_search_reward.py` | `84baf42a224d51d0da36e17e36a193258a531e73e83a3a6ae96bb6a39160bdb3` |
| `tests/test_vnext_search_train.py` (review start = HEAD) | `415cf120550c34ad04084231eff42d77159452116fa63c83f064002eb6e164c6` |
| `docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json` | `3ae2fd58b0d8ad86b080cda7b663979a6fffab55dd8e5e1becf736c5cf26662f` |
| `docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.md` | `b72125894430e7ba7e7d2e481a4c275c2421c1c095a4779923bf0e0311b3922c` |
| `docs/evidence/vnext_search_reward_2026-12-08/DESIGN_ANALYSIS.json` | `46b75df4407668b4e6f1d49c27fd6426900b48290031a8b20ac4f55bc8e77ba0` |
| `docs/evidence/vnext_search_reward_2026-12-08/design_analysis.py` | `62195de899c50c51052f6b4bb8ace363e35fbd028df0fbde761d335b61ebe0f4` |
| `docs/evidence/vnext_search_reward_2026-12-08/p1_control.py` | `e08353ca36e5cfd213a527c3057246fbe26e09533cc1cf088532ad156666d338` |
| `docs/evidence/vnext_search_reward_2026-12-08/P1_CONTROL.json` | `b3c82b7f7f177b307a0dd99ede57961d693e323f11fdcdd824bb230b05d5195a` |

### Unchanged context files read

| File | SHA-256 |
| --- | --- |
| `motar_vnext/pipeline.py` | `b59334a0c96df27cdbb1cd31a1a2270c06af92ca5df427e401cd2f0309483b82` |
| `motar_vnext/gpu_port.py` | `4c2fb9127a9c546374baf2e72a138094393ed10e4007ece93b16efef75a2f8c9` |
| `motar_vnext/belief.py` | `ad9f8f6b5bf0df6ca27ba05ce0b34166a266c21a25137781190534bcc77d5a2e` |
| `motar_vnext/detector_emulator.py` | `f9c2da3115f72addb2bf9388775543dc3680c4c136feb6a5c7c0dfc96d0870ab` |
| `motar_vnext/planner_a.py` | `9491d617630a195e7004394ceb9e7e245cb2ed8409fb3e9be69fbc5c4b2589eb` |
| `motar_vnext/imitation/reward_diagnostics.py` | `e14b8bdcb35b1c3462549e10224ebfad478e682d0380fae45bdad907ef8912c4` |
| `motar_vnext/imitation/success_replay.py` | `d656c1cd47388a4fd9a9a7941b9f3be473233cf196ee26b11d0e09bc1a5fe8db` |
| `tools/vnext_success_replay.py` | `767f5b4b0537ad61d3fa4f992bcc8380214c418839d50effd73d0f43ad1a1b60` |
| `tools/vnext_student_imitation.py` | `1256b3598701738d539421e5092e52dc0d2e9d655b7ed60e6a3dc9165f52425f` |
| `tools/vnext_reward_contrast.py` | `4aae802bd3828b586f34000c7c0b3fa17f4fa22ef8ea99a2686574fafedfa9c3` |
| `tests/test_vnext_watch_train.py` | `f15d4a96d119bb827b6e4a74a67c073308e1be7501ea002bc08683794212db97` |

### Current working tree (uncommitted, reviewed for finding 1)

| File | SHA-256 |
| --- | --- |
| `tools/vnext_search_train.py` | `44fa645e48a85e3b792b748c5a57caf51255951e43cb145c43cd1541f165b85a` |
| `tests/test_vnext_search_train.py` | `f0be0579319ae1c369de412ce45b90634a8c6669a6aff52623decaf9a11fece2` |

### Reviewer probes (volatile scratch, not committed)

Folder: `/tmp/claude-1000/s/244904162024/scratchpad/`

| File | SHA-256 |
| --- | --- |
| `probe_search_term.py` | `a669eeff91d446ec1d7900dedc821a6e730514f208b4842195278603942e139e` |
| `probe_testcfg.py` | `e19ec6bc93b9f4f2c76d65b7afe9d7b268a4682d82c64f8da19f7604d1ff0ad6` |
| `probe_audit.py` | `6daa4cfc992ae1bbe1689d9cfcbe8adbfd5b9760b29b203df8c73df638cb963c` |
| `probe_nan_fix.py` | `4cf4f831dbca87466f50a4a0fb18254f1252eaf53c7e1f150e76d9ca1bf6ebeb` |
