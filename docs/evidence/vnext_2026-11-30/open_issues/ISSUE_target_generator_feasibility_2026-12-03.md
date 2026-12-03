# Open issue: the simulated target's motion rules cannot all hold in dense scenes (2026-12-03)

Status: **OPEN, user decision needed before generator v5.** Bead motar-5la.31. This note summarises three generator
attempts for discussion. The full records are linked at the end. It adds no new measurement.

## 1. What the target must do

The target is a cooperative quadrotor that the drone must find and follow. Its simulated motion feeds the hidden-target
predictor (hybrid NMF) as training data. The rules come from user decisions:
- speed 1.0–1.5 m/s and **no stops** (D-2026-12-01-5: a hovering target is useless);
- velocity-heading rate ≤ 45 °/s (D-2026-12-02-9);
- total acceleration ≤ 1.0 m/s², including centripetal (D-2026-12-02-5);
- collision-free on the ground-truth map, with clearance;
- behaviour families: goal routes, patrol, wander, wall-following, ETH-shaped and mixtures. One design factor, corr=C,
  makes goals follow the obstacle structure, so many goals lie in clutter.

At 1.0 m/s and 45 °/s the minimum turn radius is 1.27 m. A corner that needs a tighter turn can only be taken by
slowing down.

## 2. Three attempts

| | v2 (WM-0 v2, in use) | v3 (TM-v2) | v4 (TM-v3) |
| --- | --- | --- | --- |
| Approach | corner speed limits | turn-radius-limited lattice (r 1.40 m), drop goals that cannot be reached without slowing | v3 + clothoid transitions + slow turns (≥ 0.525 m/s, r 0.70 m) only within 4 m of dense goals/starts, start rules kept |
| Minimum speed | 0.001 m/s (near-stops) | 1.00016 m/s | 0.5253 m/s |
| Frames < 0.3 m/s | 11.3 % | 0 | 0 |
| Longest stretch < 0.3 m/s | 14.25 s | 0 s | 0 s |
| Jerk p99 (m/s³) | 3.4–4.5 | 3.7–3.8 | 2.8–2.9 |
| Max \|a\| / turn rate / min clearance | 0.988 / 45.86 °/s / 0.001 m | 0.787 / 43.0 °/s / 0.226 m | 0.818 / 43.0 °/s / 0.206 m |
| Start-rule violations | — | 15 (starts moved) | 0 |
| corr=C goal mass kept (vs v2) | 1 | 0.529 | **0.616** |
| corr=I goal mass kept | 1 | 0.786 | 0.847 |
| Failed seeds (of 2052) | 0 | 0 | 3 (start rule B) |
| ETH shape match (4 KS tests) | reference | all worse | all worse |
| Verdict (fixed before measuring) | — | TM2_REJECT | TM3_REJECT |

All three were scanned on the same 2052 planned seeds. Every acceptance plan was fixed before measuring, and each
version had a fresh-context review.

## 3. The core conflict

About 30 % of the corr=C goal mass sits in narrow pockets of the clutter. At ≥ 0.5 m/s, 45 °/s and 0.20 m clearance
the target cannot enter such a pocket and leave again without stopping. The review measured an upper bound with slow
turns allowed everywhere: corr=C retention reached only **0.69**, against the pre-set bar of 0.90. Under these rules
the bar cannot be reached by any tuning of this design.

The v4 failure H1 (3 seeds) is a separate, easy fix. The data code draws the start-rule-B position without checking
admissibility (`data._apply_start_B`). It should redraw from `start_admissible_mask` and update the metadata.

## 4. Options for v5 (user decision)

- **(a) Redefine "goal kept".** A goal counts as visited when the target passes within d m of it, for example the
  camera's useful range for "this area was occupied". This keeps the no-stop rule and keeps corr=C meaningful.
  Recommended by the agent; d is to be fixed before measuring.
- **(b) Accept the loss and disclose it.** About 38 % of corr=C goal mass is lost, which weakens the second factor of
  the 2×2 scene design.
- **(c) Relax a motion rule.** Options are a lower speed floor near goals (for example 0.3 m/s), a higher turn rate,
  or a smaller clearance. Each conflicts with a user rule or with safety margins.
- Ideas outside these three, for example goals defined as regions instead of cells, or loiter patterns (orbits)
  that never stop, are open for discussion.

## 5. What this blocks

- Hybrid NMF GPU training waits for an accepted generator. The GPU port is done (df84d6df), the collision criterion
  is fixed (35698887) and the user has approved the training.
- Related finding (4474f02f): the teacher's search fails because its belief is nearly uniform (normal 43/64 vs
  GT-search 62/64; no failure was for lack of opportunity). The trained NMF is the planned fix.

## Records

- v3: `TMV2_WM0V3_CORNER_FIX_2026-12-03.md`, `TMV2_WM0V3_ACCEPTANCE_PLAN_2026-12-03.md`,
  `TMV2_WM0V3_REVIEW_r1.md` (commit 0dfc5acd).
- v4: `TMV3_WM0V4_RESULT_2026-12-03.md`, `TMV3_WM0V4_ACCEPTANCE_PLAN_2026-12-03.md`, `TMV3_WM0V4_REVIEW_r1.md`,
  `TMV3_WM0V4_BINDINGS_2026-12-03.json` (commit ec658b6a).
- All of the above are in `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/`.
- Earlier issue: `ISSUE_target_corner_pivot_2026-12-02.md` (this folder).
