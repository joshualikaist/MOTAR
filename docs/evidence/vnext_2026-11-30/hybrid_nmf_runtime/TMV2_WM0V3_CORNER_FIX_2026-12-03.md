# Target-motion lineage TM-v2 (WM-0 v3): corner near-stops removed, acceptance TM2_REJECT (2026-12-03, DEV)

**Plan label: TM2_REJECT.** The corner near-stops are gone: 0 of 4104 trajectories go below 1.0 m/s, and the
speed, turn-rate, acceleration and clearance limits all hold. The plan's hard criterion H9 fails, though: jerk p99 in
the eth family rose from 3.4 to 3.7 m/s³. H10 also fails, with 3.1 % of starts relocated (limit 1 %).

The independent review r1 (Opus 5.5) returned **PASS_WITH_LIMITS** on the implementation and scan as evidence. It
leaves 2 P1 findings open, both listed in §5.

**WM-0 v3 is not adopted for the NMF runner.** Bead motar-5la.31; user decision of 2026-12-03 to fix the corner stops
before hybrid-NMF training. The run was CPU only, with no GPU, training or evaluation. Machine-readable numbers and
SHA-256 bindings are in `TMV2_WM0V3_BINDINGS_2026-12-03.json`.

## 1. What changed (WM-0 v2 → v3)

`~/motar_tmp/vnext_20261202_claude/wm0_v3/` is a new copy of v2; v1 and v2 are unchanged. Only
`motar_vnext/wm/scenes.py` changed (sha `bef7e0be…`):

- **Option 1 core.** Every route is planned on a curvature-bounded state lattice:
  - states are cell centres × 16 grid-vector headings;
  - primitives are straight steps and exact circular arcs, R = 1.40 m, of up to 90° each;
  - the route cost is length × the v2 proximity cost, plus 1.0 m per turn primitive. That turn cost was chosen on dev
    seeds 20000–20023, after the plan was written but before the scan.
- **Clearance.** The footprint of each primitive keeps ≥ 0.20 m Euclidean distance to every GT-occupied cell square
  and to the arena border.
- **Option 5 filter.** Goals, waypoints and leg ends are restricted to the lattice's largest strongly connected
  component, so the target always has a way to continue at speed.
- **Speed profile.** Turn rate ≤ 43°/s (design value), lateral acceleration ≤ 0.8 m/s² and longitudinal ≤ 0.6 m/s².
  On an arc the speed limit is min(v_cruise, 1.051) ≥ 1.0 m/s. The generator raises an error if any planned speed falls
  below v_lo.
- **Start rule.** If no heading at the drawn start cell can reach the strongly connected set, the start moves to the
  nearest cell that can. This is deterministic.
- **Unchanged:** obstacles, agent starts, the target start rules, the family draw rules (goal weights now filtered)
  and the per-target cruise speed draw.
- **Why option 5 alone was not used** (diagnostic before the plan, 60 v2 scenes): v2 dips below 1.0 m/s 0.8–1.7 times
  per 10 m in every family. A leg filter alone would have rejected almost every leg.
- **Tests: 37/37 PASS**, made up of:
  - 13 new tests in `test_vnext_wm0_v3_corner_fix.py`: a v2 regression control, frame-difference limits, a fail-closed
    control, clearance with controls, footprint negative and positive cases, primitive geometry, the goal filter,
    deterministic relocation, cross-process determinism and mixture pieces;
  - 5 adapted tests in `test_vnext_wm0_v2_patrol_fix.py`. The v1 byte-identity check became a "generates and differs"
    check, an assertion of more than one fallback leg was dropped, and the calls use the v3 API. The reasons are in the
    file's docstring;
  - 19 unchanged WM-0 tests.

  The regression tests fail when run against v2 (`v3_tests_on_v2_control.log`: minimum speed 0.001 m/s).

## 2. Scan

- **Scope:** all 2052 planned seeds (train 100000–101507, val 200000–200153, test_id 300000–300089, test_ho
  400000–400299). They went through `data.make_split_scene`, including start rule B, for both v3 and v2. Trajectories
  audited: M1 after rule B, and M2. That is 4104 per version.
- **Setup:** cores 0–3, 9, 11, 16 and 17, never 4 or 5. Cores 8, 10, 12 and 14 were busy with another session's CPU
  jobs. Nice 10, 4 GiB per job, `timeout -k`, CUDA hidden.
- Kernel faults 0 → 0. Every job exited with rc 0. Failing seeds: 0 for v2, **0 for v3**.

## 3. Acceptance, criteria fixed before the scan

The criteria are in `TMV2_WM0V3_ACCEPTANCE_PLAN_2026-12-03.md` (sha `490dbc9a…`, from PLAN §1.6).

| id | criterion | v2 | v3 | v3 result |
|---|---|---|---|---|
| H1 | failing seeds = 0 | 0 | 0 | PASS |
| H2 | share of frames with v < 0.3 m/s, < 1 % per family | 11.3 % (all) | 0 % | PASS |
| H2b | minimum speed ≥ 1.0 − 1e-6 m/s | 0.001 | 1.00016 | PASS |
| — | trajectories with any frame < 1.0 m/s | NOT_RECORDED | 0 / 4104 | — |
| — | trajectories with any frame < 0.3 m/s | 4027 / 4104 | 0 / 4104 | — |
| H3 | longest run with v < 0.3 m/s ≤ 0.5 s | 14.25 s | 0 s | PASS |
| H4 | route-end stalls = 0 | — | 0 | PASS |
| H5 | max \|a\| ≤ 1.0 m/s² | 0.988 | 0.787 | PASS |
| H6 | max velocity-heading rate ≤ 45°/s | 45.86 | 43.0004 | PASS |
| H7 | frames in occupied cells / outside the arena / min exact clearance ≥ 0.18 m | 0 / 0 / 0.001 m | 0 / 0 / 0.226 m | PASS |
| H8 | guard events = 0 | 0 | 0 | PASS |
| H9 | pooled jerk p99, v3 ≤ v2 per family (m/s³) | goal 3.9, patrol 4.0, wander 4.0, wall 4.5, **eth 3.4**, mixture 4.1 | 3.7 in five families, wander 3.8 | **FAIL (eth)** |
| H10 | start relocations ≤ 1 % | 0 | 127 / 4104 = 3.1 % (median 0.5 m, max 11.2 m) | **FAIL → HOLD** |
| §1.6 | ≥ 200 dense and ≥ 200 sparse trajectories per family | — | wall 112/102, eth 74/122, mixture 86/104 | FAIL (seed plan; not used in the verdict) |

**Diversity.** Each value is the v3/v2 ratio minus 1, paired by seed, with a 2000-resample bootstrap 95 % CI.
PASS means the lower CI bound is ≥ −10 % in every family.

| id | metric | all families | weakest family | result |
|---|---|---|---|---|
| D1 | heading-change entropy | +17.5 % [16.7, 18.2] | wander +4.1 % [3.8, 4.4] | PASS |
| D2 | tortuosity | +9.4 % [8.2, 10.7] | eth −6.9 % [−10.7, −3.2] | **FAIL (eth)** |
| D3 | speed CV | −81.4 % [−81.8, −81.0] | all families about −72 to −86 % | **FAIL_BY_SPEC** (predicted in the plan before measuring) |
| D4 | coverage (M1 cells) | +22.4 % [21.4, 23.5] | eth +3.9 % [1.3, 7.0] | PASS |
| D5 | path length | +25.2 % [24.5, 25.8] | eth +8.1 % [6.5, 10.0] | PASS |

**ETH ds5 KS distance** (airborne; only 17 straight runs and 15 turns, so noisy). v3 is worse in all four comparisons,
so this is **FAIL**:

| scope | straight-run duration KS, v2 → v3 | turn magnitude KS, v2 → v3 |
|---|---|---|
| eth family | 0.43 → 0.53 | 0.28 → 0.39 |
| all families | 0.55 → 0.58 | 0.24 → 0.38 |

The eth family's median straight run is 2.0 s in v3, 2.8 s in v2 and 5.8 s in the ETH data.

**Verdict:** under the plan's labels this is **TM2_REJECT**, because H9 fails; H10 alone would give HOLD. Nothing was
re-labelled after measuring.

## 4. Refuted and confirmed

- **Confirmed:** with a curvature-bounded planner and a recurrent-set goal filter, the target never needs to slow
  below 1.0 m/s. In v3, 0 of 4104 trajectories do, against 4027 of 4104 below 0.3 m/s in v2.
- **Refuted:** "option 5 (goal filter plus smoothing) alone keeps family behaviour". Measured: 0.8–1.7 dips below
  1.0 m/s per 10 m in v2, so a leg filter would reject almost every leg.
- **Refuted:** "the fix keeps the jerk and the ETH shape at v2 level". Measured: eth jerk p99 3.4 → 3.7 m/s³, and all
  four KS distances got worse.

## 5. Independent review r1 (`TMV2_WM0V3_REVIEW_r1.md`)

The reviewer was a fresh-context Claude subagent on **Opus 5.5**, read-only. Verdict: **PASS_WITH_LIMITS**.

Its independent checks agree with the scan:
- 38 re-generated scenes have hashes equal to the scan's;
- minimum speed 1.0005 m/s, |a| ≤ 0.7874 m/s², turn rate ≤ 43.0004°/s;
- clearance 0.2263 m both on frames and at 2 mm resampling;
- minimum radius from positions 1.3998 m;
- the footprint is conservative;
- the metrics recomputed from the raw scan match;
- the verdict logic matches the plan;
- 37/37 tests pass.

**Open P1 findings.** They are reported, not fixed: v3 is rejected and the fix needs a v4 and decisions (§6).

- **P1-1: relocated starts break the scene's start rules, and meta does not show it.**
  - 5 of 112 relocated M1 starts leave the hidden-start support while meta still says hidden.
  - 10 of 15 relocated M2 starts break the "visible, 3–6 m from the agent" rule.
  - The suggested fix is to redraw from the same rule's support restricted to cells that can reach the strongly
    connected set, or to fail closed.
- **P1-2: the goal filter removes much of the corr=C goal weight**, which is the second factor of the 2×2 design.
  - On 60 train scenes it removes 49.6 % of the goal-weight mass on average (maximum 87 %), 22 % for corr=I, and 32 %
    of the wall family's goal cells.
  - The parent plan's "goal distribution within −10 %" criterion was not measured directly. D4 coverage is confounded
    by speed and path length.

**P2 findings:**
- H9 comes from the design. There is no transition curve between a straight and an arc; a clothoid or jerk-limited
  ramp is needed.
- The sample-size shortfall must be disclosed next to the verdict (done in §3).
- `data._apply_start_B` leaves stale meta for the discarded target. This affects pieces, cruise speed, guard events,
  relocation, clearance and the hidden flag. The scan avoided it by instrumenting `make_target`.
- The wander and eth shapes changed more than documented: wander fallback legs went from 1.19 to 3.03 per seed, and leg
  ends are now reached by curved detours.

P3 findings (wording, test strength, the analysis script not hash-frozen before the scan, the tiny ETH reference) are
listed in the review.

## 6. What the NMF runner needs next

**Do not bind WM-0 v3.** Runner r4 stays on WM-0 v2 (`ENV_BINDING_r3`, seed-scan sha `0d3225bd…`) until the user decides.

- **Option A, a v4 (TM-v2 r2).** It needs a new copy, a new plan file with fixed criteria, a full scan and a new review.
  It would address:
  1. jerk: a clothoid or ramped-curvature transition, with clearance re-checked;
  2. starts: a rule-preserving redraw or fail-closed, with meta fixed;
  3. a goal-mass criterion for corr=C, measured directly.

  The user must first decide the spec conflict in P1-2. Dense-region goals cannot be reached at ≥ 1.0 m/s with a
  turn radius ≥ 1.27 m and 0.20 m clearance. Either such goals are dropped (the corr=C factor weakens) or a slow-down
  exception near them is allowed.
- **Option B: adopt v3 with limits, by an explicit user decision.**
- **Either way, rebinding the runner needs:**
  - a new `ENV_BINDING` with the new WM-0 tree hashes;
  - a seed scan with 0 failures on the chosen version. For v3 that is `TM2_SCAN_SUMMARY.json` sha `6712f4e9…`;
    `seed_scan_gate` expects the v2 schema, so it needs adapting;
  - a new runner r5 freeze, a new phase-1 calibration (the timing changes) and review.

## Git traceability

- Branch `vnext/dev`, base `35698887`.
- This commit adds:
  - this record;
  - `TMV2_WM0V3_ACCEPTANCE_PLAN_2026-12-03.md`, a verbatim copy of the external plan (sha `490dbc9a…`);
  - `TMV2_WM0V3_BINDINGS_2026-12-03.json`;
  - `TMV2_WM0V3_REVIEW_r1.md`;
  - the EXPERIMENTS.md entry and the WORKLOG entry.
- External code, scan data and the review scripts are bound by path and SHA-256. No push, no main merge.
