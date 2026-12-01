# Moving-target CPU contract repairs (2026-12-02): result

- **Scope:** CPU source repairs after the moving-target rework (`75cb825`, `92322e8`), started by Codex and verified and
  committed by Claude Code because the Codex session ended before committing. No GPU run. No moving-task qualification.
- **Verdict:** C1′ **NOT_READY**. The moving-target review (`REVIEW_moving_hold_r1.md`) is **HOLD**. Of its four P1
  findings, F1 (success rule) and F4 (presence motion not obstacle-bounded) are repaired here. F2 (the target keep-out
  path does not match the executed command or queued commands) and F3 (the 'either' rule combines incompatible
  continuations) remain open.

## Repairs (with independent review)
- **Success rule, D-2026-12-02-2.** `OutcomeTracker` follow mode:
  - The episode enters only within 0.60 m, with this frame's detection and an unclipped box.
  - It then follows for 1 s inside (0.40, 0.70] m with the box unclipped throughout.
  - The legacy 2 s hold is kept as an explicit replay rule.
  - Review `REVIEW_contracts_r1.md`: PASS_WITH_LIMITS. Its P2-1, where clipping was only checked at entry, was fixed
    during review.
- **Presence belief.** Mass moves only across shared cell edges that the measured occluder map does not block: a thin
  wall between cell centres blocks transport, and flux is symmetric. This repairs F4 and spec §20.2.
- **Route failure.** An unsafe start, or running out of goal draws at reset or at route end, raises an error with
  environment IDs and reasons. The target no longer silently falls back to hovering (`REPAIR_route_failure.md`).
- **GPU display budget.** The C1 launcher replaces the fixed 350 MiB display cap with a measured-baseline plus
  planned-increment check (`tools/vnext_display_budget.py`).
  - Fixed during review: the budget file was unknown to the entry guard; a failed GPU process query read as an empty
    process list (fail-open); the Warp renderer flag was outside the plan's scope.
  - Review `REVIEW_display_r1.md`: PASS for the reviewed CPU arithmetic and launcher integration only.
- **Ordering tools.** The historical static-target ordering logs replay with the explicit legacy outcome rule. New logs
  record the outcome configuration and the latch and box-clip inputs.
- **Spec.** `vnext_design_spec_2026-11-30.md` gains the moving target, the 1 s follow, observation schema v2 and the
  BC → DAgger → PPO plan.

## Validation (Claude Code, this commit's tree, CUDA hidden, cores 6/7/12/13, 24 GiB cap)

| Suite | Tests | Result |
|---|---|---|
| outcome_reward | 18 | OK |
| belief_motion | 9 | OK |
| display_budget | 12 | OK |
| route_failure | 4 | OK |
| moving_target | 8 | OK |
| isaac_wrapper | 28 | OK |
| pipeline | 38 | OK |
| c1_prereqs | 27 | OK |
| filter_v2 | 19 | OK |
| modules | 13 | OK |
| order_tools | 44 | OK |
| x2f | 27 | OK |
| experiment_index | 9 | OK, after this file was committed |

Kernel fault count 0 → 0. Codex's earlier integrated run (`final_cpu_r1.log`, 252 tests, 15 failures: 14 legacy ordering
tests on the new default rule and 1 untracked index target) predates its ordering repair. Its post-repair ordering run
gave 44 OK.

## Still open before C1′
- F2/F3: the target keep-out must check the same trajectories as the obstacle check.
- Planner A cannot follow the moving target: 0/64 success in the CPU bench, with NO_FEASIBLE stalls. Planner A is the
  C1′ teacher.
- Vehicle and gain randomisation in the vNext path: still refused (`navrl_vnext.py` forbidden prefixes).
- Quadrotor-shaped target with computed tilt and wobble; sky false depth; dynamic obstacles.
- I4 reward; S_F placement floor; Isaac DEV smoke of the moving target; the C1′ preregistration.
