# Safety-filter fixes (a) brake model and (b) target escape — DEV run plan, 2026-12-05

Label: **DEV, descriptive**. Not a judgement run, not qualification, no GO. Written and committed before any A/B run.
User approval 2026-12-05 ("권장대로", relayed by the coordinator): implement the two opt-in fixes that
`SAFETY_DIAG_2026-12-04.md` proposes, verify, then a GPU A/B. Usage: USAGE_UNKNOWN.
Branch `vnext/safety-filter` from vnext/dev d9c593b3, worktree `~/motar_tmp/vnext_safety_filter_20261205/wt`.

## What changes (both opt-in, default OFF; `motar_vnext/safety_filter.py`, module docstring "Opt-in fixes")

- **(a) `brake_model="first_order"`**: every plant response in an R6 rollout (commands in flight, the candidate, the brake
  as a zero command) is first order with `tau_v_max_s` = 0.35 s (slowest of the bench prior 0.15–0.35 s), integrated
  exactly per 0.05 s check step, acceleration limit `plant_a_max_mps2` = 6 m/s² (the bench plant's). The command delay
  stays the latency budget (0.2 s = 2 commands in flight = the prior's largest delay).
- **(b) `target_escape_priority=True`** (R6 with the target keep-out): when the keep-out is active for the env, the
  target's own velocity toward the vehicle exceeds 0.2 m/s, and braking in place would come within the FINAL floor
  (0.52 m + 2σ) of the constant-velocity target prediction within the 2.5 s horizon, candidates up to 1.0 m/s whose
  standard and escape-hold rollouts stay clear of SOFT around OCCUPIED space and whose minimum predicted separation
  beats braking's by 0.05 m are admitted although they enter SOFT unknown space. They are used only when F would
  otherwise select the brake (a feasible normal or escape candidate is never displaced; review r1 P1-1), choosing the
  admitted candidate with the largest separation. FINAL included. An extra 16-direction ring at 0.5 / 1.0 m/s is added
  and is admissible only through this rule. Nothing is checked inside the unknown space it enters (limit).
- **Target-state source (unchanged rule).** F reads only `FilterInputs`. In deployment (`pipeline.command`, no teacher
  mask) the target state is the measured track (`self.track`). The privileged teacher's own F (teacher mask) receives
  the GT target shifted into the estimate frame, gated by OBSERVE/FINAL and confirmation — as before this unit. This
  A/B runs the teacher, so (b) is measured on the teacher's GT-derived target state, not on track noise (limit).

## Verification before the A/B (committed tests + scratch evidence)

`tests/test_vnext_safety_fixes.py`: OFF identity against the base commit's `safety_filter.py` (loaded from git) on
72 cases, positive control that each fix changes the digest; (a) model reach ≥ `bench.dynamics_step` reach along the
current velocity and non-reversing candidates over τ 0.15–0.35, delay 1–2 (const model ≥ 5 cm short at τ 0.35); (a) O1-like
decision change; (b) frozen-vs-escape, receding target unchanged, observed bar still vetoes, no ground-truth field.
Scratch: real-scene snapshot replays (O1 / T1 / T2 states captured at d9c593b3) and run-level OFF identity (OFF smoke
vs the base-commit captures, `post_p` / `applied` byte comparison). Smoke every arm on CUDA before the A/B.
Independent review of the diff (Agent, Opus 5.5) before the A/B; P1 findings fixed first.

## Arms and cells

- Filter arms: **OFF**, **A** (brake_model first_order), **B** (target_escape_priority), **AB** (both).
- Cells: 20 and 205 bars × seeds 102, 103 × teacher arms `normal` and `gt_search` → 8 cells per filter arm, 32 runs.
- Runner: `sf_runner.py` = the new-rule cohort's `newrule_runner.py` (CUDA, N = 64, 60 s episodes, R6 + keep-out 2.0 m,
  scan_confirm_handoff, fallback_tiebreak off) with the filter flags from PLAN.json; belief16 not recorded (disk).
  The GPU port's equivalence verdict is LIMITED; this A/B keeps the established `bench.run_batch` CUDA path because the
  cohort, the diagnosis scenes (O1, T1) and the base captures are all on it.
- Rules: outcome_reward code defaults incl. the SAFE_MISS closing gate (D-2026-12-04-7, 0.05 m/s), asserted by the
  runner; a fresh OFF baseline under the same rules — older cohort numbers are not compared.
- T2 lives in the CPU N = 8 layout (205 bars, seed 102, env 5): 4 extra CPU runs (N = 8, 300 steps, normal), one per arm.

## Endpoints (per cell, pooled over the 8 cells and per density; Wilson 95 % CIs)

SUCCESS, CRASH (obstacle), TARGET_COLLISION, SAFE_MISS, TIMEOUT, OUT_OF_BOUNDS, contact flag; NO_FEASIBLE time
(steps × 0.1 s, total and per episode); target-escape threat / selected steps (B, AB); brake rejected by F.
**Scene-paired**: same seed, N and device → same scenes per cell. **Not route-paired**: `GTRouteTarget` shares one
numpy RNG across envs, so a target route may change when another env ends at a different step; per-env discordant
outcome counts vs OFF are reported as descriptive only, no test statistic.
Named scenes in every arm: O1 (205, s102, env 10), O2 (205, s103, env 5), T1 (205, s103, env 10), T2 (CPU N = 8 run).

## What counts as better / worse (fixed now)

- **(a)** better: pooled obstacle CRASH lower than OFF and O1 not a CRASH (both teacher arms). Cost limits: pooled
  SUCCESS not more than 3 pp below OFF; TARGET_COLLISION not more than 2 episodes above OFF.
- **(b)** better: pooled TARGET_COLLISION lower than OFF and T1 / T2 not TARGET_COLLISION. Cost limits: pooled obstacle
  CRASH not above OFF (obstacle safety must not degrade); SUCCESS not more than 3 pp below OFF.
- **AB**: both of the above against OFF.
- Verdict per fix: **SUPPORTED** (better and within the cost limits), **MIXED** (better, a cost limit broken),
  **NOT_SUPPORTED** (not better). DEV only; small counts (crash and collision events are a few per 512 episodes).
- **Known-bad control** (detection at claim scale): the OFF arm must reproduce O1 as CRASH and T1 as TARGET_COLLISION
  (both teacher arms) and T2 as TARGET_COLLISION in the CPU N = 8 run; if it does not, the A/B cannot show the fixes'
  effect on the diagnosed scenes and the scene checks are reported as NOT_TESTED.

## Machine rules

≤ 4 CUDA compute processes machine-wide (a remote-desktop process holds one): a run starts only when ≤ 3 are present
and ≤ 5,200 MiB is used, re-checked right before each start; at most 3 own GPU runners. TF32 off. `timeout -k`;
capwatch (process-group RSS 12 GiB, whole-GPU 7,444 MiB) on CUDA, `ulimit -v` 16 GiB on CPU. One core each from
{0–3, 6–11} (never 4/5). Kernel fault counts before and after every run (a rise voids the run). Verified launches (PID
and log). Bulky traces stay in `~/motar_tmp/vnext_safety_filter_20261205/runs/`; only summaries are committed.
