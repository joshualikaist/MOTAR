# Target-motion lineage TM-v3 (WM-0 v4): slow-down only near dense goals, clothoid turns, rule-preserving starts — acceptance TM3_REJECT (2026-12-03, DEV)

**Plan label: TM3_REJECT.** Two hard criteria fail:
- **H1:** 3 of 2052 seeds fail. All three are start-rule-B scenes, where the consumer `data._apply_start_B` draws a
  start that v4 refuses on purpose (fail closed).
- **H11:** corr=C goal-weight mass retained is 0.616 of v2, against ≥ 0.90 required; corr=I is 0.847.

Every other hard criterion passes, including jerk, start-rule integrity, meta and the slow-share cap. The independent
review r1 (Opus 5.5) returned **PASS_WITH_LIMITS** on the implementation and scan as evidence, with 2 P1 findings open.

**WM-0 v4 is not adopted.** The NMF runner stays on WM-0 v2. Bead motar-5la.31. CPU only: no GPU, no training, no
evaluation. Numbers and SHA-256 bindings are in `TMV3_WM0V4_BINDINGS_2026-12-03.json`. The scan summary
`TM3_SCAN_SUMMARY.json` has sha `bbf4e5a5…`.

## 1. What changed (v3 → v4)

User decision of 2026-12-03 (AskUserQuestion, "밀집 목표 근처만 감속 허용"): the target may slow down only near dense or
narrow goals, never below 0.5 m/s, and otherwise keeps 1.0–1.5 m/s. `~/motar_tmp/vnext_20261202_claude/wm0_v4/` is a
new copy of v3; v1, v2 and v3 are unchanged. Only `motar_vnext/wm/scenes.py` changed.

1. **Dense endpoints and slow zone.**
   - A *dense endpoint* is a goal-weight goal (goal leg, patrol waypoint, wall goal or escape leg), or the start
     cell, whose cell has no state in the fast lattice's recurrent set (R = 1.40 m, 0.20 m clearance).
   - Inside a 4.0 m zone around a dense endpoint, slow arcs of radius 0.70 m are allowed (at least 0.525 m/s), on
     the entry path from and the exit path to the fast-recurrent set only.
   - A dense goal is kept when the zone gives it both an entry and an exit.
   - The generator raises (fails closed) if the speed drops below 0.5 m/s, or below 1.0 m/s more than 5.5 m from
     every dense endpoint.
2. **Clothoid turns.** Each turn primitive is clothoid–arc–clothoid, so curvature is continuous and is 0 at
   primitive ends. A_LON is 0.4 m/s².
3. **Starts.**
   - The target never relocates a start. An inadmissible start raises `StartInadmissible`.
   - `make_scene` redraws M1 and M2 starts from the same rule's support restricted to admissible cells, on their own
     RNG streams. `m1_start_w` records that restricted support, which is the effective start distribution.
   - When no admissible M2 target cell exists for the drawn agent, the M2 agent is redrawn by its own rule. This
     happened in 4 scenes and is disclosed under §5, P2-1.
   - Meta is taken from the cell actually used and carries the sha256 of the trajectory it describes.
4. **Tuned on dev seeds 20000–20059 before the scan** (`DESIGN_TUNING.txt`):
   - R_Z = 4.0 m;
   - σ_slow = 4 m⁻²;
   - σ_fast = 4 m⁻². The value 0.5 reduced the fast-recurrent share in dense uniform scenes to 0.28, with a minimum
     of 0;
   - walk turn penalty 3.

The plan (`TMV3_WM0V4_ACCEPTANCE_PLAN_2026-12-03.md`, sha `e2d2ef0b…`) was pinned at 15:44, before any v4 code. The
analysis code was hash-frozen at 16:23:18 and the scan started at 16:23:41.

Tests: 51 of 51 pass (`tests_final.log`). They include a new file of 13 tests and the v3 corner-fix tests, adapted as
its docstring documents. Three regressions fail on v3, checked in a child process: G2 continuity, dense goal mass, and
fail-closed instead of relocation.

## 2. Scan

- **Scope:** all 2052 planned seeds through `data.make_split_scene`, including start rule B: train 100000–101507,
  val 200000–200153, test_id 300000–300089, test_ho 400000–400299. That is 4104 trajectories (M1 after rule B, and
  M2). The v2 and v3 baselines are the sha-bound TM-v2 scan records.
- **Setup:** 12 jobs, one per core, on cores 3, 7–9, 13 and 15–21. Cores 4, 5, 12 and 14 were not used; 0, 1, 2 and 6
  were busy with another session. Nice 10, 4 GiB per job, `timeout -k`.
- **Outcome:** every job exited with rc 0. Kernel faults 0 → 0. Run time about 10 minutes.

## 3. Acceptance (criteria fixed before v4 existed)

| id | criterion | v2 | v3 | v4 | v4 result |
|---|---|---|---|---|---|
| H1 | failing seeds = 0 | 0 | 0 | 3 (400028, 400041, 400289: all rule B, `StartInadmissible`) | **FAIL** |
| H2 / H3 | frames with v < 0.3 m/s; longest such run | 11.3 % ; 14.25 s | 0 ; 0 s | 0 ; 0 s | PASS |
| H2b | minimum speed ≥ 0.5 m/s | 0.001 | 1.00016 | 0.5253 | PASS |
| H2c | frames below 1.0 m/s farther than 5.5 m from every dense endpoint | — | — | 0 | PASS |
| H2d | share of frames below 1.0 m/s, ≤ 15 % per family | 23.0–55.9 % | 0 % | 0.1 % (eth) – 4.1 % (goal), all 2.7 % | PASS |
| H4 | route-end stalls | — | 0 | 0 | PASS |
| H5 | max \|a\| ≤ 1.0 m/s² | 0.988 | 0.787 | 0.818 | PASS |
| H6 | max turn rate ≤ 45 deg/s | 45.86 | 43.0004 | 43.0015 | PASS |
| H7 | frames in occupied cells / outside / min clearance ≥ 0.18 m | 0 / 0 / 0.001 | 0 / 0 / 0.226 | 0 / 0 / 0.206 | PASS |
| H8 | guard events | 0 | 0 | 0 | PASS |
| H9 | pooled jerk p99 per family, v4 ≤ v2 (m/s³) | goal 3.9, patrol 4.0, wander 4.0, wall 4.5, eth 3.4, mixture 4.1 | 3.7–3.8 | 2.8 (wander 2.9) | PASS |
| H10a | start-rule violations (M1 I/C, M2, B) | — | 5 M1 + 10 M2 (review r1) | 0 | PASS |
| H10b | meta mismatches | — | stale | 0 | PASS |
| H10c | redraw share ≤ 3.1 % (HOLD rule) | — | 3.1 % relocations | 85 / 4098 = 2.07 % (M1 77, M2 8, of which 4 agent redraws); 0 relocations | PASS |
| H11 | goal-weight mass retained vs v2, mean ≥ 0.90 | 1 | C 0.529, I 0.786 | **C 0.616** (median 0.653, p5 0.224), **I 0.847** | **FAIL** |
| — | per-family dense / sparse ≥ 200 (disclosed, not in the verdict) | | | eth 74/120, wall 112/102, mixture 82/104 | FAIL |

Reported only:
- **Dense goal legs:** 18.2 % of goal legs in corr=C and 9.4 % in corr=I.
- **Slow share:** rises with density, from 0.8 % (density 0–0.04) to 5.8 % (0.16–0.20).
- **Longest run below 1.0 m/s:** 21.0 s.
- **Rule B meta:** 102 of 102 rule-B scenes carry stale M1 meta from data.py, and the sha mismatch flags all of them.

**Diversity vs v2.** Each value is the v4/v2 ratio minus 1, paired by seed, with a 95 % bootstrap CI.

| metric | result |
|---|---|
| D1 heading-change entropy | +17.6 %, PASS |
| D2 tortuosity | **FAIL** in eth (−7.9 % [−12.0, −4.2]); all families +7.4 % |
| D3 speed CV | −76.5 %, FAIL_BY_SPEC (predicted in the plan) |
| D4 coverage | +21.5 %, PASS |
| D5 path length | +23.7 %, PASS |

**ETH KS** fails in all four comparisons. v4 is about equal to v3 and worse than v2:
- eth family: straight runs 0.43 (v2) → 0.53 (v3) → 0.50 (v4); turns 0.28 → 0.39 → 0.39;
- all families: straight runs 0.55 → 0.58 → 0.58; turns 0.24 → 0.38 → 0.38.

**Verdict:** TM3_REJECT (failed H1 and H11). Without those two it would have been TM3_ACCEPT_WITH_LIMITS. No label
was changed after measuring.

## 4. Refuted and confirmed

- **Confirmed:** clothoid transitions with a softer longitudinal budget remove the H9 jerk failure. Jerk p99 falls to
  2.8 m/s³ in every family, against v2's 3.4–4.5 and v3's 3.7.
- **Confirmed:** a rule-preserving redraw keeps the start rules. There are 0 violations and 0 meta mismatches,
  against v3's relocations that broke 15 starts.
- **Refuted:** "allowing 0.5 m/s near dense goals keeps the corr=C goals". Measured: retention 0.529 → 0.616 for
  corr=C. The review's upper bound, with slow turns allowed everywhere at the user's minimum radius of 0.637 m, is
  corr=C 0.693 and corr=I 0.871 (40 scan scenes). The gap to 0.90 therefore comes from geometry and the lattice, not
  from the zone: about 30 % of corr=C goal mass lies in pockets that a target that never stops cannot turn out of,
  with radius ≥ 0.64 m and 0.20 m clearance.
- **Refuted:** "σ_fast = 0.5 is a free jerk knob". On dev seeds it fragments the fast lattice in dense uniform scenes.

## 5. Independent review r1 (`TMV3_WM0V4_REVIEW_r1.md`)

Fresh-context Claude subagent on **Opus 5.5**, read-only. Verdict: **PASS_WITH_LIMITS**.
- It re-generated 45 seeds and their sha256 equal the scan's.
- With its own code it confirmed v_min 0.5253 m/s, |a| 0.815 m/s², turn rate 43.0015 deg/s, brute-force clearance
  0.2056 m on plan samples, all slow frames within 4.05 m of a recorded dense endpoint, and no slow primitive outside
  a zone.
- It confirmed the freeze preceded the scan, recomputed every key number from the raw JSONL, and found the verdict
  logic matches the plan.

**Open findings (reported, not fixed).** The v4 code is bound to this scan, and the next step needs user decisions.

| id | finding | what it needs |
|---|---|---|
| P1-1 | H11 is unreachable for this design under the user's constraints (upper bound C 0.69, I 0.87). The 0.90 threshold came from TM-v1, which could stop in pockets. | A user decision: relax or redefine H11 (for example, pass-through or within-d visits), accept a disclosed loss of goal mass, or loosen the speed floor or clearance. |
| P1-2 | H1 is a consumer-integration failure. `data._apply_start_B` does not check admissibility, so about 3 of 105 rule-B scenes would crash NMF data generation. | data.py, in runner r5, must redraw B starts from the B support restricted to admissible cells with `S.start_admissible_mask`, and refresh meta. |
| P2-1 | The M2 agent redraw changes the agent-start distribution in 4 scenes, while the docstring and README say agent starts are unchanged. | Correct the wording and record the original agent. |
| P2-2 | The effective-support test is partly vacuous. | Add a positive control and an admissibility check; add tests for the M2 and agent redraws. |

P3 findings:
- stale meta after rule B (detectable through the sha);
- a stale `BehaviourTarget2D` docstring;
- the `goal_cells` cache is keyed by the first `free_main`;
- mixed cost metrics at the zone entry;
- `SLOW_COST` was not recorded in the tuning file;
- continuous-time jerk on fast turns may reach about 4.6 m/s³, which frames do not show;
- the weaker B fallback in the scan check;
- the H10c denominator is 4098, not 4104.

## 6. What the NMF runner needs next

Do **not** bind WM-0 v4. Runner r4 stays on WM-0 v2 (`ENV_BINDING_r3`). A runner r5 on a TM-v3 follow-up needs the
following.

1. A user decision on P1-1: the goal-mass criterion versus the "never below 0.5 m/s, radius ≥ 0.64 m, 0.20 m
   clearance" rule.
2. A rule-B admissibility redraw in the consumer data.py (P1-2).
3. A new scan with 0 failures and a review.
4. A new `ENV_BINDING`. `seed_scan_gate` must be adapted to the TM3 schema.

This scan's summary `TM3_SCAN_SUMMARY.json` (sha `bbf4e5a5a72b2ea947f9ea0e5004b6853f7c822995d7e9ecee18cad151864867`)
records the failures, so it is not a valid r5 seed-scan binding as is.

## Git traceability

- Branch `vnext/dev`, base `bfc1e6a3`.
- This commit adds:
  - this record;
  - the verbatim plan copy (sha `e2d2ef0b…`);
  - the bindings JSON;
  - review r1;
  - the EXPERIMENTS.md and WORKLOG entries.
- External code, scan data and review scripts are bound by path and SHA-256. No push, no main merge.
