# Independent CPU contract review r1 — 2026-12-02

Verdict: **PASS_WITH_LIMITS for the inspected outcome, measured-belief transport and route-failure repairs after the P2 fix below.** No remaining P1/P2 finding was identified in this limited scope. This is not C1/C1′ readiness, a GPU gate, an end-to-end performance/safety qualification, or authorization to execute anything.

Reviewer: fresh delegated OpenAI Codex agent `/root/cpu_contracts_review`, GPT-6-based assistant. The runtime does not expose a more specific model identifier to this reviewer. This was not Claude Opus 5.5. I read the actual working-tree source/diff and tests; I did not adopt an author report as the review conclusion. The root supplied the scope and known readiness exclusions, then repaired my independently reported finding during review.

Current usage: **USAGE_UNKNOWN**. The helper's 30% observation is explicitly dated December 1 and LAST_OBSERVED_NOT_LIVE; it is not current account telemetry or a reset allowance.

## Snapshot and scope

- Worktree: `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`.
- HEAD/base: `92322e8cb3f426bb8039cc8e3eaa421659d541a3`; reviewed actual dirty changes against that base, including new untracked belief/route tests.
- Authority read: actual AGENTS.md, latest handoff/session status, latest WORKLOG and read-only Beads state; D-2026-12-01-5, D-2026-12-02-2 and design spec §23. Relevant source snapshot hashes are in `source_sha256_r1.txt` alongside this report.
- Source: `outcome_reward.py`, `belief.py`, `moving_target.py`, their bench/pipeline/Isaac-wrapper wiring, and the four corresponding test files.
- Launcher/display-budget repair, teacher/planner qualification, safety-filter keep-out repair, unfinished root documentation/index updates and full C1′ readiness are outside this report. Other agents own those checks. Existing preregistrations/static results remain unchanged and retain their original scope.
- Writes by this reviewer were confined to this external review directory. No repository edits, staging, commits, Beads mutations or GPU activity.

## Finding P2-1 — resolved during review

The initial reviewed `OutcomeTracker._step_follow` applied `unclipped` only to entry. Once `self.hold > 0`, `box_clipped=None` did not invalidate `follow`. A valid unclipped entry followed by nine calls omitting clipping produced SUCCESS under the default ten-step hold. This contradicted the source docstring and §23.1 statement that missing clipping inputs cannot qualify success. Existing tests exercised missing clipping at entry only, so they passed despite this hole. Current bench/wrapper callers supply clipping, so this was an API fail-closed defect; I did not establish an observed simulator failure from it.

Independent CPU reproduction before repair: entry returned `[-1]`; nine subsequent calls with `box_clipped=None` returned eight `[-1]` and then `[3]` (SUCCESS). Initial use of system python could not import torch; the successful reproduction used `/home/fair/miniconda3/envs/aerialgym/bin/python`, CUDA disabled, one thread and a 4 GiB address-space cap.

Root then added `unclipped` to `follow` itself, and added both missing and true clipping to the interruption/new-near-entry test cases. I reread the actual repaired diff and independently reran the affected pure CPU suites. The new cases verify rejection of the interrupted sequence, no restart at 0.65 m, and successful restart after a fresh near entry. **Resolved in the source hashes attached to this report.** The fix also restarts a hold on an explicitly clipped current detection, a conservative tightening consistent with the existing clipping interruption behavior.

## What the inspected implementation establishes

Outcome: the default uses one second with ceil-based step counting. Entry requires true distance in (0.40,0.60], FINAL, current detection, supplied unclipped state, supplied GT visibility/clear LOS, supplied deployable latch and relative speed <=0.15 m/s. Maintenance requires the band (0.40,0.70], visibility, FINAL, latch, unclipped state and the relative-speed limit; detection fraction is still 80%. An interruption clears entry credit. SAFE_MISS has separate counters and cannot provide success entry credit. CRASH > CONTACT > OUT_OF_BOUNDS remains above SUCCESS/SAFE_MISS and timeout. The legacy two-second majority rule requires explicit replay configuration. Bench and wrapper supply the deployable latch/current clipping and relative speed; judgement GT remains on the reward/termination side of this change.

Belief: shared undirected cardinal edges are screened against the measured occluder map's fine-cell supercover, rather than occupied coarse centres. A thin wall between centres blocks transport. Flux is symmetric; each source retains the shares assigned to blocked directions or arena boundaries, conserving motion mass without depending on final normalization. Substeps keep nonnegative weights when travel exceeds one cell. There is no diagonal edge. Unknown/unmeasured cells remain traversable, and moving-target start exclusion affects the prior rather than permanent region eligibility. Pipeline wiring passes the measured map, not GT/predicted occupancy. No new GT-to-actor path was found in the inspected changes.

Route failure: unsafe reset starts and exhausted initial/replan goal draws raise with environment IDs and reasons. The failure dictionary blocks later `step` calls before movement, including calls masking every environment as not alive. Successful reset of affected environments clears their sticky failure. Existing accepted environments and valid initial/replanned routes have positive motion controls; this is not an always-rejecting guard.

## Validation and coverage limits

Independently executed, in a single Python process, outcome-reward (18), belief-motion (9) and route-failure (4): **31 tests PASS**, 0.216 s test runtime after the fix, rc=0. Evidence: `pure_contracts_r2.log`. `pure_contracts_r1.log` preserves the earlier same-suite PASS before the repair, illustrating the original coverage gap. Invocation used CUDA_VISIBLE_DEVICES='', PYTHONNOUSERSITE=1, OMP/OPENBLAS threads=1, taskset core 6, 4 GiB RLIMIT_AS and timeout 60 s with 5 s kill grace. These are short CPU development checks, not a benchmark or measured simulator run.

Read existing author/root logs without reclassifying them as my own execution:

- `/home/fair/motar_tmp/vnext_20261202_codex/validation/outcome_wrapper_r2.log`: 45 tests OK, 16.453 s, CPU Warp device and no CUDA device; this predates the final clipping fix.
- `/home/fair/motar_tmp/vnext_20261202_codex/route_failure/test_route_failure.log`: 4 tests OK, 0.027 s.
- The suggested separate `belief_motion/` external log directory was not found by directory discovery; independent belief tests above provide the evidence used here.

`git diff --check` passed during review. No full PUBLIC_CPU suite or GPU/wall-clock benchmark was run. Shared-process purity is supported for these pure torch suites; it does not establish full PUBLIC_CPU isolation.

Important remaining coverage limits:

- Wrapper SUCCESS positives use a stationary fake task; they prove API wiring, not relative following of an actually turning moving target in Isaac. Real dynamics/detection timing, wrapper throughput and B0 schema-v2 qualification remain untested by this review.
- Presence transport is a coarse Markov baseline, not learned motion or a hard continuous-time reachable bound. Even small dt permits a one-cell jump. Gaussian collapse/reseed may initialize mass on both sides of walls; the tests correctly establish the subsequent transport property only. Persistent target trails in the measured map remain an acknowledged readiness blocker.
- Failure tests inject exhausted draws using `goal_tries=0`, paired with valid routes and successful reset recovery. They do not measure natural planner failure frequency or define experiment-level serialization of aborted route attempts.
- The 31-test result does not qualify the keep-out trajectory, teacher flight, BC/DAgger/PPO path, world-model benefit, target shape/depth, dynamic obstacles or numerical acceptance targets. Known keep-out F2/F3 work remains separate/open under `motar-5la.17` per the root's status; I did not independently audit it here.

C1′ therefore remains **NOT_READY / NOT_RUN** under §23.3; no C1 GO is implied.

## Git Traceability

Branch: `vnext/dev`. Base SHA/HEAD: `92322e8cb3f426bb8039cc8e3eaa421659d541a3`. New Commit SHA: none (read-only review). Changed Files by reviewer: only this external review report, source hash manifest and two test logs. Tests: independent 31 PASS after repair; existing 45-test wrapper log read only; no full suite/GPU qualification. Working Tree: dirty author/root work, deliberately left intact. Remote Push: NO. Main Merge: NO. Raw/Checkpoint Integrity: existing results, preregistrations, raw data and checkpoints were not modified by this reviewer.

### Immediate factual corrections (appended, original review preserved)

The final `pure_contracts_r2.log` records **0.221 s**, not 0.216 s; 0.216 s is the earlier r1 log runtime. Both have 31 tests PASS. The clipping-true interruption is a conservative tightening covered by the added test; the phrase above about consistency with "existing clipping interruption behavior" should not be read as a separate verified claim about controller behavior.

## Addendum — scripted moving-frame wrapper positive

Root added `RewardWiring.test_scripted_moving_frame_follow_uses_relative_speed` at `tests/test_vnext_isaac_wrapper.py:675`. I read its actual source and the wrapper `true_state`/judgement wiring. It leaves the route generator off via the explicit test-only switch, supplies both bodies' velocities as 1.2 m/s, translates both poses by velocity × dt, refreshes the normal observation/detector/KF path, calls the actual command/latch path and wrapper judgement, and requires SUCCESS after at least ten calls with the latch engaged. The final world-speed assertion is above the allowed relative-speed threshold. This is a non-vacuous wrapper positive: replacing the judged relative speed with the pursuer's world speed would prevent its success.

It does not manually force the latch or OutcomeTracker success counters. FINAL mode, target velocity and both pose trajectories are scripted test inputs, so this qualifies relative-speed **API/judgement wiring** only. It does not qualify GTRouteTarget, moving-target simulator dynamics, command tracking, turning flight, sensor timing in Isaac or controller safety. It narrows the earlier statement that wrapper positives were stationary: there is now a scripted translating-frame positive, with those limits. A complementary wrapper case supplying a large actual relative speed would further guard against accidentally replacing the judged speed with a constant zero; absence of that additional case is a coverage limit, not a newly identified production defect.

Read-only validation evidence supplied by root: `validation/outcome_wrapper_r3.log`, **46 tests PASS**, 16.293 s. I did not independently rerun this wrapper suite. SHA-256 of that log: `529153d240a0e737f643923f5f6c5b6339ec0b316b4ff05c396a8dd617286d98`; wrapper test source: `78c98b2d490ec48b57f3fcfdbe3dfc3605ec2c18f228b1de375e4ac079209ead`. The reviewed production outcome/belief/route hashes remain unchanged from the r1 manifest.

Verdict remains **PASS_WITH_LIMITS for this limited repair scope**. The separately discovered ordering recorder/analyser API gap is outside this addendum and requires its own repaired-format review before relying on those tools. Root reports the combined suite had 15 failures (14 ordering fixtures and one new-report index case); I have not independently classified that run, and make no combined/full-suite PASS claim. C1′ remains **NOT_READY / NOT_RUN**. Provenance, USAGE_UNKNOWN, no repository/Beads mutations, no GPU execution, no commit/push/merge and raw/checkpoint integrity statements above remain unchanged.
