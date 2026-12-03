# TM-v4 (WM-0 v5) — dated amendment after independent review r1 (2026-12-04)

Append-only amendment to the TM-v4 records. It changes no number, threshold, criterion, label or scan output, and it
does not edit `TMV4_WM0V5_ACCEPTANCE_PLAN_2026-12-04.md`, `TMV4_WM0V5_RESULT_2026-12-04.md`,
`TMV4_WM0V5_BINDINGS_2026-12-04.json`, the WORKLOG entry of the scan or any raw file. Where the wording below
differs from those records, this amendment supersedes their wording, not their measurements.

- **Review.** `TMV4_WM0V5_REVIEW_r1.md` (committed verbatim copy of
  `~/motar_tmp/vnext_tmv4_20261204/review_r1/REVIEW.md`, sha `f6bf6f0a…`). Reviewer: Claude Opus 5.5, fresh context,
  read-only. Verdict **PASS_WITH_LIMITS**: no P0, no P1; four P2 and several P3 findings.
- **Decision.** D-2026-12-04-1, option (b), carried out by the producer ("(b)로 진행하고 너가 진행해", user,
  2026-12-04). Plan label **ACCEPT_WITH_LIMITS** stands unchanged. The review has finished, so the scan is no
  longer reported as CONDITIONAL on the review; adoption for the NMF runner still needs the independent review of the
  acceptance record, the adoption record and the rebind (separate steps, not done here).
- **Acceptance record.** `TMV4_WM0V5_ACCEPTANCE_2026-12-04.json` (copy of
  `~/motar_tmp/vnext_tmv4_20261204/adoption/ACCEPTANCE.json`). It lists the hard criterion ids it relies on (P2-4)
  and the disclosed limits below, and binds this amendment by SHA-256.
- Usage: USAGE_UNKNOWN. No GPU, training, evaluation, rebind, push or merge.

## A1. Scope wording is generator-relative (review P2-1)

The wording "corr=C covers the obstacle-structure-following goals reachable by a target that never stops" (result §1,
D-2026-12-04-1) is stronger than the evidence. It is replaced, in every v5 record and every later citation, by:

> corr=C in v5 covers the obstacle-structure-following goals **that WM-0 v4's lattice can enter and leave under these
> rules** (speed ≥ 0.525 m/s in dense zones, ≤ 45 °/s, ≤ 1.0 m/s², clearance ≥ 0.20 m). Goal cells outside that set
> are outside the scope. This is a property of this generator, not of every never-stopping target.

The plan §2 already said it this way ("goal cells the generator cannot enter and leave under these rules are outside
the scope"). The bound is a measured design bound on 40 scan scenes for this representation (0.5 m cells,
16 headings, goals = lattice states at cell centres, R_F 1.40 m, R_S 0.70 m inside a 4.0 m zone), from the v4 review
(`TMV3_WM0V4_REVIEW_r1.md`, P1-1):

| v4 review bound, corr=C, 40 scenes | mean |
|---|---|
| no zone, near-pure arcs at the rule limit r = 0.637 m | 0.693 |
| implemented R_S 0.70 m, sigma 4 | 0.687 |
| scan retention of the zone version on the same seeds (n = 15) | 0.648 |

So a few percentage points of corr=C goal mass that the motion rules allow are excluded by design choices of this
lattice, and a continuous planner is not bounded by 0.69 at all (the v4 review marks the bound LIMITED_VALIDITY). The
label does not change.

## A2. The cut is selective against the factor (review P2-2)

- **What the cut removes.** The excluded corr=C goal mass is exactly the densest, narrowest and most occluded goal
  mass (result §5 table; the direction holds in every split and every density bin). It is not a random thinning.
- **Contrast number.** On the factor's own weighting variable (local obstacle density, 7 × 7 cells), the C − I
  goal-mass density contrast falls from **0.110** (v2 support) to **0.079** (v5 kept): a ratio of 0.712, i.e.
  **−29 %** (bindings `characterisation_headline.rho3_contrast_C_minus_I`; C 0.199 → 0.145, I 0.088 → 0.066). The
  corr=C preference for structure remains, but it is about 29 % weaker on this measure.
- **"Never goals", not "not reachable".** Excluded cells are never goal endpoints, but the target still passes
  through them: on 20 dense scenes (density ≥ 0.12, 10 corr=C and 10 corr=I; reviewer `xvisit_check.out`,
  LIMITED_VALIDITY, descriptive) 2.8 % of frames lie in excluded cells (C 315/11200, I 307/11200), and about 90 % of
  frames lie on fast-recurrent cells (C 10219/11200, I 10043/11200). Result §5's sentence "the deepest, most enclosed pockets are not reachable" is
  corrected to: **"the deepest, most enclosed pockets are never goals; the target only passes through them in about
  3 % of frames in dense scenes."**
- **Named risk.** For a hidden-target position predictor trained on v5 data, the training data almost never hold the
  target in the most occluded places, so **the hardest hidden-target cases are under-represented**. The direction of
  the effect on what a predictor learns is a risk, not a measurement; its size is NOT_TESTED.
- **corr=I** loses the same kind of cells (excluded free width 1.86 m against kept 5.38 m), so both arms lose their
  enclosed-pocket goals.
- **Retraction of reassuring wording.** The scan's WORKLOG entry says: "Hypothesis 'retention 0.615 = corr=C factor
  38 % weaker' rejected as a reading: the loss is selective (pockets)." That sentence is retracted as reassurance
  (dated correction in the WORKLOG entry of this amendment). The correct reading: retention 0.615 is not a measure of
  factor strength, **and** the selection works against the factor (contrast −29 %, the hardest occluded goals
  removed). It is not evidence that the factor is intact.

## A3. Inherited open v4 review findings (review P2-3)

The v5 generator bytes are the v4 bytes, so these v4 review (`TMV3_WM0V4_REVIEW_r1.md`) findings still apply and are
**open, inherited limits** of v5:

| v4 finding | state in v5 |
|---|---|
| P2-1: the M2 agent redraw changes the agent-start distribution in 4 scenes, while the `scenes.py` docstring (lines 37-38) and the wm0_v4 README (lines 10-11) still say agent starts are unchanged; meta records only the flag | OPEN; v5 still has 4 agent redraws (review item 2d) |
| P2-2: the effective-support test is vacuous (`n_removed >= 0`); no tests for the M2 target redraw, the agent redraw or rule-B integration | OPEN |
| P3: `Lattice.goal_cells` caches the dense mask keyed by the first caller's `free_main` | OPEN (safe today: every caller passes the largest free component) |
| P3: stale `BehaviourTarget2D` docstring | OPEN |
| P3: continuous-time lateral jerk on fast turns of about 4.6 m/s³, invisible to the frame-level H9 | OPEN |
| P3: mixed cost metrics in `_plan_to_cell`; `SLOW_COST` tuning value not recorded | OPEN |
| P3: stale M1 meta after rule B | **FIXED** by the H1 data.py: `b_meta_stale_detectable` 0 of 105, B meta matched the regenerated scenes |

Not inherited: v4 P1-2 (rule-B H1 failures) is fixed by the H1 repair (H1 2052/2052); v4 P1-1 (H11 unreachable) is
handled by D-2026-12-04-1 as the disclosed limit L-H11. The reviewer model of the H1 source review and real-seed
review is recorded as `actual_model: UNKNOWN` (review P3); that stays as recorded.

## A4. Runner adapter gap (review P2-4; report only)

`generator_binding.check_hard` in runner r5_r3 does not require the declared criteria to be present (it accepts a
summary with no `hard` block, with H2 deleted, or without `failed_hard`). The v5 summary is complete (H1–H10c all
present and PASS), so this acceptance is not affected. The runner was not modified. Mitigation in this record: the
acceptance JSON enumerates the hard ids it relies on — H1, H2, H2b, H2c, H2d, H3, H4, H5, H6, H7, H8, H9, H10a, H10b,
H10c, each PASS in the summary — so a reviewer can check them against the bound summary. A required-keys check in the
adapter remains OPEN (needs its own review before use).

## A5. P3 corrections to the result wording

| result text | corrected |
|---|---|
| §2 "Smoke test … 10 rule-B scenes" | **9** rule-B scenes (`scan/smoke/s.jsonl`: B 9, C 6, I 5); none redrew. The redraw path was first exercised by the three real seeds in the full scan (and before that by the H1 real-seed review). |
| §5 table "clearance to the nearest obstacle", "local free width" | Both are **centre-to-centre** (cell centre to the centre of the nearest occupied cell). The distance to the obstacle face is about 0.25 m smaller (X 0.54 m ≈ 0.29 m to the face); `w_free` is built from the same centre distances (about +0.5 m against physical width for odd-cell corridors). |
| §5 "hidden from almost all nearby viewpoints" | The viewpoints are drawn from the **target's own fast-recurrent space**, not the agent's. X occlusion share is median 0.95, mean 0.85: "almost all" fits the median only. |
| §5 pooled K/X means | Pooled means weight scenes by mass, so X over-represents dense scenes. The per-density-bin strata keep the direction (0 reversals in 5 bins × 2 corr × 6 metrics); scene-equal rho3 means C: K 0.152, X 0.246. |
| rule-B start distribution (not stated) | Rule B's start distribution is now **conditional on admissibility**: `m1_start_w` = rule weights restricted to admissible cells, renormalised (exact on 17 B seeds). The rule mass removed per scene in that sample ranges from 0 to 0.30 (median ≈ 0.027). H10c counts only the 3 realised redraws; the small change in the other B scenes is disclosed here. |
| fallback counter of goal-family B targets | data.py would record a not-applicable fallback as 0 for a RouteTarget2D B target; never exercised (all 105 B targets are BehaviourTarget2D). Report-only; H8 uses guard counters. |

## A6. Disclosed limits carried by the acceptance

L-H11 goal-mass retention (corr=C 0.615, corr=I 0.847; no threshold); D2 tortuosity FAIL in the eth family; D3 speed
CV FAIL_BY_SPEC; ETH KS worse than v2 in 4/4 tests; `sample_size` informational FALSE (eth 74/122, wall 112/102,
mixture 86/104 dense/sparse); the scope and selection limits A1-A2; the inherited open findings A3; the adapter gap A4.
