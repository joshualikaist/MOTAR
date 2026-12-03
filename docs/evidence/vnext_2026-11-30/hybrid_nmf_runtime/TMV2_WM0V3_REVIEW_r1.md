# Independent review r1: WM-0 v3 / TM-v2 target motion (lattice planner) and its acceptance scan

Reviewer: Opus, fresh context, read-only (wrote only to this directory). CPU cores 18-21, no GPU. 2026-12-03.

## Verdict: PASS_WITH_LIMITS

- **The scan supports the reported verdict.** CONDITIONAL TM2_REJECT follows the plan exactly. H9 (jerk p99, eth family:
  v2 3.4 vs v3 3.7 m/s^3) is a real hard-criterion FAIL. H10 (start relocations 3.1 % > 1 %) would give HOLD on its own.
  I found no criterion that was changed after measurement.
- **The kinematic and clearance claims hold.** I checked them against the code, the full scan and my own re-generation.
  The speed is always in [1.0, v_cruise] m/s, the turn rate is <= 43.0004 deg/s, |a| is <= 0.787 m/s^2, and the
  clearance to GT is >= 0.2263 m. There were no failures and no guard events.
- **Some semantic claims in the code and README are false:** "the target's start cell rule and the family draw rules
  are unchanged" (README.md:7-8, scenes.py:35). See P1-1 and P1-2. Fix both before any adoption of v3 or a v4 built on
  this back end.

## Findings

### P1 (must fix)
- **P1-1. Start relocation breaks the scenario start rules, and meta does not show it.** Code: scenes.py:574-583
  (relocation), scenes.py:1040 (`m1_target_start_hidden_pocket` is computed from the drawn cell, not the cell actually
  used).
  - Relocation happens in 127/4104 trajectories. It is concentrated in corr=C M1 starts: 79/965 = 8.2 % for rule C and
    4/46 for rule B, against 3.0 % for rule I.
  - I re-generated every relocated seed (reloc_check.out):
    - 5/112 relocated M1 starts lie outside the scene's start support (`m1_start_w == 0`: seen, in view, or < 4 m),
      while meta still says hidden. Seeds: 100124, 100437, 100871, 101070, 101382.
    - 10/15 relocated M2 starts break the M2 rule "visible, 3-6 m". Examples: 100156 at 9.39 m, 100797 at 8.75 m,
      400141 at 13.87 m, and 100252, 100317 and 100358 not visible.
  - Fix: re-draw from the same rule's support restricted to `reach_cell`, or fail closed. Do not take the nearest
    reachable cell.
- **P1-2. The option-5 goal filter changes the C stratum's goal distribution a lot, and the plan's goal-distribution
  criterion was never measured.** Code: scenes.py:551 and scenes.py:899.
  - On 60 train scenes (goalmass.out), restricting goals to recurrent cells removes on average 49.6 % of the corr=C
    goal-weight mass (median 55 %, max 87 %). For corr=I it removes 22 % (max 62 %). It removes 32 % of wall-family
    goal cells (max 65 %).
  - corr=C is defined as "goals weighted toward dense cells (behind walls, between clusters)", and the I/C split is the
    second factor of the study's 2x2 design. Halving that mass changes the factor.
  - The parent plan's §1.6 row "goal-selection rule impact: goal distribution and coverage within -10 % of TM-v1" was
    reduced to D4 coverage. D4 is confounded: v3 moves faster (mean speed 1.14 vs about 0.90 m/s) and paths are 25 %
    longer. So D4 +22 % says nothing about where the goals are.
  - Fix: measure the goal / visit distribution per stratum (for example, the occupancy-density histogram of visited
    cells, C vs I, v2 vs v3) and state the change. Do not call the draw rules "unchanged".

### P2 (should fix)
- **P2-1. The cause of H9 is in the design.** Straight-to-arc joins have a curvature step, with no clothoid or eased
  transition (scenes.py:675-678). The lateral acceleration jumps from 0 to 0.787 m/s^2 within one frame, so
  frame-difference jerk is about 3.2-3.7 m/s^3 in every family, and the eth family's v2 baseline (3.4) is lower.
  - The pooled p99 uses 0.1 m/s^3 bins (analyse_scan.py:43). The eth gap (3 bins) and the per-trajectory medians (v2
    3.15 vs v3 3.61) both confirm the FAIL is not a quantisation artefact.
  - A transition curve, or a jerk-limited ramp of lateral acceleration, is the obvious v4 fix. Clearance must be
    re-checked with it.
- **P2-2. The parent plan's sample-size condition was not carried into the acceptance plan.** §1.6 asks for >= 200
  dense and >= 200 sparse episodes per family.
  - analyse_scan.py:128 computes it but leaves it out of the verdict (analyse_scan.py:168), and it FAILs for wall
    (112/102), eth (74/122) and mixture (86/104). The held-out families exist only in test_ho.
  - This does not bias the result, but it must be disclosed next to the verdict. The wall/eth/mixture results (H9 eth,
    D2 eth -6.9 % with CI [-10.7, -3.2] %, ETH-KS) rest on about 100 seeds each.
- **P2-3. Meta is stale under start rule B and after relocation.**
  - `_apply_start_B` (consumer data.py:69-91, unchanged) replaces the M1 target but keeps `m1_pieces`, `m1_target_v`,
    `target_guard_events`, `target_start_relocated_m[0]`, `target_min_clearance_m[0]` and
    `m1_target_start_hidden_pocket` from the discarded target (scenes.py:1037-1043).
  - The scan avoided this by spying on `make_target`, but any downstream user of meta would get wrong values.
- **P2-4. The family shapes changed beyond "where to go".**
  - In wander/eth, a leg end is accepted if any lattice route reaches it within 1.5 L + 5.5 m of cost
    (scenes.py:792-829). In v2 it had to be a free straight segment. Executed legs are therefore curved detours, not
    the drawn heading walk.
  - Wander escape legs (goal-family fallbacks) rose from 1.19 to 3.03 per seed. Eth fell from 1.24 to 0.27.
  - ETH KS became worse on all 4 comparisons. Eth straight-run median fell from 2.8 s (v2) to 2.0 s (ETH: 5.8 s).
  - This is documented in the docstring, but the README calls the draw rules unchanged.

### P3 (minor)
- **Goal "ahead" test changed (scenes.py:646).** The test for preferring goals ahead changed from the route's initial
  direction (v2: 3rd route cell) to the goal's bearing. The 5 m minimum now uses lattice cost including 1 m per turn.
  Neither change is documented.
- **Fragile graph cache (scenes.py:458-463).** `Lattice.graph(name, cost)` caches by name only. Every current caller
  passes a cost that depends only on occupancy, so results are correct, but a different cost under the same name would
  silently reuse the old graph.
- **Tests:**
  - "Obstacles unchanged vs v2" is checked by occupied-cell count and agent start only (corner_fix:92), not by array
    identity.
  - `test_failing_seed_generates_in_v2` (patrol_fix:112) runs on the v3 root, so its name is misleading.
  - The v2 control log runs only the 2 regression tests. That is acceptable, because the other v3 tests call v3-only
    API.
  - The adapted patrol_fix tests are justified. The dropped "> 1 fallbacks on 101279" check is still covered by the
    forced no-waypoint test (`fallbacks > 1`), and the v1-identity check correctly became "differs plus generates".
- **analyse_scan.py was not frozen before the data.** It is timestamped 14:16:43, after the v3 records were written
  (14:14-14:17), and is not hash-frozen in PLAN_SHA256.txt. Its thresholds and labels match the plan line by line, so I
  see no evidence of tuning, but freeze the analysis code before the scan next time.
- **Tiny ETH reference.** There are 17 straight runs and 15 turns, so the KS point estimates are noisy. The plan
  already treats them as point estimates only.
- **The H7 tolerance is looser than it needs to be.** It is justified by "chord sag between frames", but frame
  positions are interpolated on the 0.02 m dense path, so they lie on the path within micrometres. The measured minimum
  (0.2263 m) clears 0.20 m anyway.

## Independent checks run (scripts and outputs in this directory)
1. **v3 test suite** (tests_v3.log): corner_fix, patrol_fix, belief and methods ran 37 tests, all OK. The v2 control
   log shows that both regression tests fail on v2 (v_min 0.001, dpos 0.00056).
2. **Primitive library** (foot_check.py / .out): 144 primitives, with unique `(k0, di, dj, k1)` keys, so there are no
   duplicate CSR edges.
   - Arc radius error is 2.8e-12 and end headings are exact.
   - Footprint conservatism, resampled at 0.5 mm: the nearest cell outside the footprint is 0.2263 m from the path
     (>= 0.20 required). The farthest cell inside the footprint is 0.2036 m (little over-conservatism).
   - Cells outside the arena are padded as occupied, so the border is covered.
3. **Code reading:**
   - The recurrent set (largest SCC with out-edges) and the reach set (BFS on the transposed graph) are correct.
     Rec-to-rec paths stay inside the SCC.
   - `_commit` / `prim_between` reconstruction is exact.
   - Speed profile: the forward/backward passes cannot go below min(vlim) >= min(v_cruise, 1.0507) >= 1.0, and the
     `v.min() < v_lo` check is a working fail-closed (tested with v_lo = 1.2).
   - Lattice caches are keyed on the occupancy sha and hold only occupancy-determined content, so they are
     deterministic.
4. **Re-generation audit** (audit.py / .out): 38 scenes (12 train, 4 val, 4 test_id, 12 test_ho, plus 6 relocated)
   through `data.make_split_scene`. This covers M1 after rule B and M2.
   - All 38 m1/m2 sha256 match the scan records (determinism across processes).
   - Frames: v_min 1.00050 m/s, v_max 1.4924 m/s, |a| max 0.7874 m/s^2, turn max 43.0004 deg/s.
   - Clearance against all occupied squares and the border, brute force with my own code: frames 0.22635 m. The
     executed dense path resampled at 2 mm: 0.22635 m.
   - Curvature from positions: 0.71437 per m max (R_min 1.39983 m).
   - Position-velocity consistency: <= 0.012 m per frame.
5. **Relocation audit over all relocated scan seeds** (reloc_check.py / .out): 5/112 M1 relocated starts are outside
   the start support, and 10/15 M2 relocated starts are not visible or not 3-6 m (P1-1).
6. **Goal-mass audit** (goalmass.py / .out): removed by the rec filter, corr=C mean 49.6 %, corr=I 22.4 %, wall goals
   31.9 % (P1-2).
7. **Recompute from the raw JSONL** (recompute.py / .out):
   - Seed coverage is exact: 2052 seeds; val is 200000-200153; split labels correct; 0 failures in either version.
   - Per family: v_min >= 1.00016 m/s, acc 0.7874 m/s^2, turn 43.0004 deg/s, clearance 0.2263 m, 0 frames in
     occupied cells, 0 outside the arena.
   - Pooled jerk p99, v2 / v3: goal 3.9/3.7, patrol 4.0/3.7, wander 4.0/3.8, wall 4.5/3.7, eth 3.4/3.7 (FAIL),
     mixture 4.1/3.7.
   - D2 eth with an independent bootstrap (5000 resamples): -6.9 %, CI [-10.8, -3.1] %, FAIL, matching the summary.
   - v2 context: share of time below 1 m/s is 23-56 % per family; v3 has 0 trajectories with any frame below 1 m/s.
8. **Verdict logic** (analyse_scan.py:168-178) matches the plan: any hard FAIL gives REJECT, ahead of HOLD. D3 is
   reported as FAIL as pre-declared (FAIL_BY_SPEC). ETH-KS FAILs on 4/4 comparisons.
