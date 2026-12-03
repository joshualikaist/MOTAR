# TM-v3 (WM-0 v4) independent review r1

Reviewer: Claude Opus 5.5, fresh context, read-only audit (2026-12-03). I wrote only to `review_r1/`. CPU only, cores
18-21, nice 10, `ulimit -v 8000000`, every job under 20 min. Usage: USAGE_UNKNOWN (no provider signal seen).

## Overall verdict: PASS_WITH_LIMITS

The implementation and the scan are sound evidence for the verdict the plan's rules produce, **TM3_REJECT** (hard FAIL
on H1 and H11; every other hard criterion PASS). I re-generated 45 seeds and they match the scan byte for byte (sha256).
The kinematic, clearance, slow-zone, start-rule and meta claims hold when I check them with my own code. The analysis
code was hash-frozen before the scan, and thresholds and labels match the sha-pinned plan.

The limits: the reason for the REJECT has to be reported together with it.
- **H11 cannot be met by this design.** Even with slow primitives allowed everywhere at the user's minimum radius, the
  lattice upper bound is corr=C 0.69 and corr=I 0.87 on 40 scan scenes, both below 0.90 (P1-1).
- **H1 is a consumer-integration failure, not a generator defect.** All 3 failures are start-rule-B seeds in data.py
  (P1-2).
- Small honesty and test gaps are listed under P2/P3.

## Findings

### P1 (must fix before the verdict is used for a decision)

**P1-1: the H11 threshold (mean retention >= 0.90 for both corr=C and corr=I) cannot be reached with this lattice
under the user's constraints. TM3_REJECT via H11 is structural, and no v4 parameter tuning can change it.**
- Evidence (independent, `bound_check.py`, 40 random train scenes from the scan): I took the strongly connected
  component of the full graph (fast and slow edges, no zone restriction) that contains the fast-recurrent set, then
  measured the goal-weight mass on free_main cells that have a state in that component.
  - At r = 0.5 m/s / 45 deg/s = 0.6366 m with near-pure arcs (sigma 1000): corr=C bound mean **0.693** (median
    0.761, only 10 % of scenes >= 0.9); corr=I bound mean **0.871** (53 % of scenes >= 0.9).
  - At the implemented R_S 0.70 m and sigma 4: 0.687 / 0.868.
  - On the same seeds, the scan's v4 retention is 0.648 (C, n=15) and 0.852 (I, n=25), against bounds of
    0.667 / 0.862. The slow-zone restriction therefore costs only about 1-2 pp; the gap to 0.90 comes from the
    lattice and the constraints.
- This confirms `dev/bound.py` (12 dev seeds: 0.62-0.63 C, 0.89 I).
- The plan's source for the threshold ("within -10 % of TM-v1") refers to a generator that stopped (0.001 m/s
  floor), so it reached pocket cells that a never-stopping target with turn radius >= 0.64 m and 0.20 m clearance
  cannot turn out of.
- Scope / LIMITED_VALIDITY: the bound holds for this representation only: 0.5 m cells, 16 headings, goals = lattice
  states at cell centres, footprint clearance 0.20 m + 0.005 m pad. It is not a proof for a continuous planner, and
  it does not cover a looser "visit" definition, such as passing through the goal cell or reaching within d m of the
  goal. Neither of those is tested.
- Fix: report the REJECT together with this bound. Get a user decision (relax or redefine H11, or accept a disclosed
  mass loss) before any v5 iteration; otherwise the next iteration will chase a criterion it cannot meet.

**P1-2: all 3 H1 failures (400028, 400041, 400289; test_ho, mixture/eth, kind mixed, corr C) are start-rule-B scenes.**
- Mechanism: `data._apply_start_B` (data.py:69-93, consumer, not part of v4) draws the B start without checking
  admissibility. v4 `rollout` then fails closed with `StartInadmissible` (scenes.py:797-799).
- I reproduced all 3 failures. In my sample, the 8 B seeds that succeed have admissible starts.
- The plan (§2.3) planned for exactly this raise but still requires H1 = 0 over all 2052 seeds including rule B, so
  the plan contradicts itself. Under the plan's rules, counting H1 as FAIL is correct.
- For adoption: any NMF data generation on test_ho would crash on about 3/105 B scenes. The consumer has to redraw B
  from its support restricted to admissible cells (`S.start_admissible_mask` exists for this), with truthful meta.

### P2 (should fix)

**P2-1: the M2 agent redraw changes the agent-start rule, but the docs say agent starts are unchanged.**
- Code: scenes.py:1356-1380 (redraw on stream [seed, 3, 9] in 4/2049 scenes).
- The plan §2 says "Unchanged: obstacles, agent starts". So do the scenes.py docstring at line 37 and README.md
  line 10. The change is disclosed only in DESIGN_TUNING.txt ("found during development").
- It is conditionally rule-preserving: uniform over the same `cand2` set, conditioned on the agent having at least one
  admissible visible 3-6 m target cell. But it changes the agent's marginal distribution in those scenes.
- Meta records only the flag, not the original agent.
- No test exercises this path.
- H10a checks the redrawn agent's target support but not that the agent is in the `clear` candidate set.

**P2-2: the test for the effective start support is partly vacuous** (test_vnext_wm0_v4_tmv3.py:257-266).
- `assertGreaterEqual(n_removed, 0)` is always true, so the test has no positive control.
- It never checks that the cells in the effective support are admissible, or that the removed cells are
  inadmissible. A generator that did not restrict at all would pass.
- My `regen_check.py` closes this for 34 non-B scenes: `m1_start_w` equals the rule restricted to admissible cells and
  renormalised, exactly. The test itself should still be fixed.
- There are also no tests for the M2 target redraw, the agent redraw, or rule-B integration.

### P3 (minor)

- **Stale meta after rule B:** `target_dense_endpoints[0]`, `target_goal_legs[0]`, `m1_start_cell`,
  `m1_target_start_hidden_pocket`, `target_start_redrawn[0]`, `target_min_clearance_m[0]` and
  `extra["m1_start_w_rule"]` keep describing the replaced trajectory. Only the `m1_traj_sha256` mismatch flags this
  (102/102 detectable). The scan used the target objects, so its results are not affected. Consumers must check the
  sha first.
- **Stale docstring:** scenes.py:999-1001 (`BehaviourTarget2D`) still says "speed in [v_lo, v_cruise]" and "exact
  arcs of radius LAT_R". The patrol line at 1003 is over-long; cosmetic.
- **Latent cache hazard:** `Lattice.goal_cells` caches `_dense_mask` from the first caller's `free_main`
  (scenes.py:651-660), while the lattice cache is keyed on occupancy only. This is safe today, because every caller
  passes `largest_free_component(occ)`, but a different `free_main` would silently reuse the old mask.
- **Mixed cost metrics:** `_plan_to_cell` (scenes.py:836-846) adds the fast-graph distance (with obstacle-proximity
  cost) to zone costs (length x SLOW_COST + turn penalty, no proximity cost). This affects which entry state is
  chosen, not correctness.
- **Missing tuning note:** `SLOW_COST = 2.0` is a plan-listed tunable ("slow-primitive cost factor"), but
  DESIGN_TUNING.txt records no value or reason for it. A_LON was changed from the plan's 0.6 to 0.4; this is recorded
  and within "<= 0.6".
- **Jerk under G2:** with SIGMA_FAST = 4 /m^2 the clothoid ramp is about 0.18 m. Continuous-time lateral jerk on fast
  turns can reach about v^3 sigma ≈ 4.6 m/s^3. The frame-level H9 metric (dt 0.25 s) does not see this, and part of
  the H9 gain (2.8 vs v3 3.7) probably comes from A_LON 0.6→0.4. "Bounded jerk" is true but weak. This is not a plan
  criterion.
- **Weaker B check in the scan:** `scan_v4.b_support` builds the B fallback from the unrestricted rule support, while
  data.py on v4 uses the restricted `m1_start_w`. This differs only in fallback branches. The scan's check is weaker
  but cannot produce false violations.
- **H10c denominator:** the scan uses 4098 trajectories, not 4104 (the 3 failed seeds are excluded). 85/4098 = 2.07 %
  against a limit of 3.09 %, so this is immaterial.
- **Unverifiable ordering:** the plan says it was "written before v4 existed", but the filesystem cannot prove this:
  there are no birth times, and the `wm0_v4` directory mtime (11:27) was copied from v3. The v4 dev scripts (15:48)
  and scenes.py (16:18) postdate the plan pin (15:44).

## Item-by-item results

| # | item | result | scope / note |
|---|---|---|---|
| 1 | Implementation vs plan §2 | PASS_WITH_LIMITS | Dense endpoint = goal-weight goal or start cell with no fast-recurrent state; zone = cell centres within R_Z = 4.0 m (tuned in [2.5, 4.0] on dev seeds, recorded); slow edges only in the induced zone subgraph (both end cells in Z); fast graphs filter slow edges (scenes.py:524-528); admissible = entry and exit inside Z; clothoid–arc–clothoid with κ = 0 at primitive ends; starts never relocated; meta from the cell used plus traj sha. Deviations: the M2 agent redraw (P2-1) and the plan-tunable SLOW_COST not recorded (P3). Graph cache now keyed by cost hash; determinism confirmed. |
| 2 | Kinematics / clearance on regenerated scenes | PASS | 45 seeds (42 ok + 3 expected B failures), all families × corr, 19 dense corr=C scenes, 8 B seeds, redraw cases, dense starts, the 3 top slow-share seeds. sha256 equal to the scan for all 84 trajectories. v_min 0.5253; max \|a\| 0.815; max turn rate (frames > 0.4 m/s) 43.0015 deg/s; brute-force clearance over all occupied squares and the border: frames 0.2277 m, 10× linear sub-samples 0.2277 m, dense plan samples 0.2056 m; 2139 frames < 1 m/s, all within 4.05 m of a recorded dense endpoint (limit 5.5); 315 slow primitives, 0 with an end cell outside a recorded endpoint's zone; recorded endpoints on fast-recurrent cells: 0; slow κmax 1/0.70, fast κmax 1/1.40. |
| 3 | Start-rule integrity / meta (H10a/b/c) | PASS (M1 I/C, M2), LIMITED (agent redraw, rule B) | The M1 effective support equals the rule ∩ admissible, renormalised (34/34). It is exactly the effective distribution: draw-then-redraw gives w(c)/A on admissible cells. Redraw flag = first draw inadmissible (4/4 redrawn in the sample). The scan's support recomputations use the same scene functions (verified identical to v2 by test) and the data.py B formula. M2 agent redraw: P2-1. Rule B: no redraw, so it fails closed (P1-2), and its meta is stale but detectable (P3). |
| 4 | H11 measurement and reachability | Measurement PASS; threshold reachability FAIL (LIMITED_VALIDITY) | Σ goal_w over goal cells / Σ over free_main with the M1 scene weights is computed as the plan defines it. Recomputed means: C 0.6161 (n 1008), I 0.8466 (n 1041). Upper bound: P1-1. |
| 5 | Scan validity | PASS | 2052/2052 planned seeds, no duplicates; 12 jobs rc=0; cores 3,7,8,9,13,15,16,17 (v4) and 18-21 (v3 retention), never 4/5/12/14; 4 GiB cap; per-job timeout 7200 s and per-seed timeout 300 s (max seed wall 5.7 s); kernel faults 0 → 0; FREEZE (16:23:18) before the first JSONL (scan start 16:23:41); `sha256sum -c FREEZE_SHA256.txt` all OK now (scenes.py, analysis, metrics, scan, data.py, tests); plan sha e2d2ef0b matches; v2/v3 scenes.py shas equal the TM-v2 scan headers; no wm0/wm0_v2/wm0_v3 file is newer than the plan. Thresholds in analyse_v4.py equal the plan (0.15, 0.90, 127/4104, 0.18, 5.5). Verdict logic matches the plan. Recomputed from raw JSONL: H1 3 failures; H2b 0.52534; H2c 0; H5 0.81759; H6 43.0015; H7 0/0/0.20551; H8 0; H10a/b 0/0; redraws 77 + 8 (4 agent); 0 relocations; per-family slow share 0.15-4.1 %. All equal TM3_SCAN_SUMMARY.json. |
| 6 | Tests | PASS_WITH_LIMITS | tests_final.log: 51 tests OK, rc=0. The "fails on v3" regressions assert v3's failing value inside a child process (curvature jump > 0.5 on v3, no goal mass off rec on v3, v3 relocates > 1 m), so they do fail on v3. The negative controls in the zone and fail-closed tests are live. P2-2: vacuous `n_removed >= 0`; no M2 or agent-redraw tests. |
| 7 | Wording | PASS_WITH_LIMITS | README.md:10 and scenes.py:37 say agent starts are unchanged (P2-1); stale BehaviourTarget2D docstring (P3). DESIGN_TUNING numbers match dev/*.out (sf_*.out shares 0.278/0.428/0.463/0.576, v3 0.580; ret_tune 0.490/0.573). Seeds 20000-20059 only. |

Diversity and ETH (reported, not a reason for the REJECT): D1/D4/D5 PASS. D2 FAIL (eth CI lower bound −0.120). D3 FAIL
by spec (as disclosed in advance). ETH KS FAIL on all four comparisons. The per-family sample-size target of >= 200 is
missed for eth, mixture and wall (disclosed). If H1 and H11 had passed, the verdict would have been
TM3_ACCEPT_WITH_LIMITS.

## Independent checks run (all in `review_r1/`)

| script | output | what |
|---|---|---|
| `recompute.py` | `recompute.out` | Key hard numbers, coverage, failures (and their start rule via a copy of the data.py split formula), retention, redraws, recomputed from the raw v4 JSONL. |
| `pick_seeds.py` | `seeds.txt` | Fixed seed sample: family × corr × density strata, dense corr=C ×2, redraws, agent redraws, B, dense starts, failures, top slow share. |
| `regen_check.py` | `regen_check.out` | Re-generation through `data.make_split_scene` (NMF_ROOT/WM0_ROOT as run_scan.sh): sha match; speed floor; \|a\|; turn rate; brute-force clearance on frames, sub-samples and plan; slow frames vs recorded endpoints; slow-primitive zone membership from the plan chain; endpoint ≠ fast-recurrent; meta endpoints; m1_start_w = rule ∩ admissible; redraw flag. |
| `summarize_regen.py` | `regen_summary.out` | Aggregates of the above (numbers quoted in item 2/3). |
| `bound_check.py 0.6366 1000` | `bound_0.6366_1000.out` | H11 upper bound at the user's minimum radius on 40 scan scenes. |
| `bound_check.py 0.70 4.0` | `bound_0.70_4.0.out` | Same bound at the implemented slow parameters. |

Also checked: `sha256sum -c FREEZE_SHA256.txt` (all OK), diff v3→v4 scenes.py (734 lines read in full), file
timestamps, and the logs and kernel fault files.
