# Target-motion lineage TM-v4 (WM-0 v5): WM-0 v4 + H1 data repair, scope-limited acceptance — CONDITIONAL (ACCEPT_WITH_LIMITS), pending independent review (2026-12-04, DEV)

**Plan label: ACCEPT_WITH_LIMITS. Reported as CONDITIONAL until the independent review has finished.**
- All hard criteria pass on all 2052 seeds, including H1 (2052/2052, v4: 2049) and H8 from measured counters.
- Limits, each disclosed: H11 goal-mass retention is a limit, not a gate (corr=C 0.615, corr=I 0.847); diversity D2
  fails in the eth family and D3 fails by specification; all four ETH shape tests are worse than v2.
- Not adopted. No acceptance, review or adoption JSON for the runner was written; rebind, GPU, training and
  evaluation were not run. Bead motar-5la.31. Numbers and SHA-256 bindings: `TMV4_WM0V5_BINDINGS_2026-12-04.json`.

## 1. What v5 is

User decision of 2026-12-04, option (b) (D-2026-12-04-1).
- **Generator:** the WM-0 v4 generator, byte-identical (`~/motar_tmp/vnext_20261202_claude/wm0_v4/`, 17 files
  equal to the TM-v3 freeze; `scenes.py` `9ee28a8a…`).
- **Data repair:** the reviewed H1 repair of the NMF `data.py` (`834584212…`, source root
  `~/motar_tmp/vnext_codex_takeover_20261203/source_h1_r1`). Rule B now redraws its start inside the admissible cells.
- **No other changes.** The motion rules, design parameters and tuning are all unchanged.
- **Scope:** corr=C covers the obstacle-following goals that a target which never stops can reach (≥ 0.525 m/s in
  dense zones, 45 °/s, ≤ 1.0 m/s², 0.20 m clearance).
- v4 keeps its TM3_REJECT verdict; no v4 record was changed.

## 2. Order and setup

- **Plan before the scan.** The plan `TMV4_WM0V5_ACCEPTANCE_PLAN_2026-12-04.md` (sha `df5c435d…`) was pinned at
  01:51:30 and committed at d52192f8 before any scan code existed.
- **Smoke test** on non-NMF seeds 20000–20019 (test_ho path, 10 rule-B scenes).
- **Freeze.** At 01:58:04 the scan code, analysis code, generator and H1 source were hashed (`FREEZE_SHA256.txt`,
  51 entries, re-verified after the scan).
- **Scan** from 01:58:09 to 02:08:30 (KST).
- **Host.** 12 single-core jobs on cores 1, 2, 3, 6, 7, 9, 10, 11, 13, 15, 16 and 17, at nice 10, with a 4 GiB cap,
  `timeout -k`, and CUDA hidden. Cores 4 and 5 ran no scan Python process. The idle `timeout` wrappers were not
  pinned and the scheduler placed them on any core. Every job exited with rc 0. Kernel faults 0 → 0.
- **Tooling.** Copies of the TM-v3 tools, changed only as the plan requires. `tm_metrics_v4.py` is byte-identical.

## 3. Acceptance (criteria fixed before the scan)

| id | criterion | v4 (TM-v3 record) | v5 | result |
|---|---|---|---|---|
| H1 | seeds generated | 2049 / 2052 | **2052 / 2052** | PASS |
| H2 / H3 | frames below 0.3 m/s; longest such run | 0; 0 s | 0; 0 s | PASS |
| H2b | minimum speed ≥ 0.5 m/s | 0.5253 | 0.5253 | PASS |
| H2c | frames below 1.0 m/s farther than 5.5 m from every dense endpoint | 0 | 0 | PASS |
| H2d | share of frames below 1.0 m/s, ≤ 15 % per family | 0.1–4.1 % | 0.1 % (eth) – 4.1 % (goal) | PASS |
| H4 | route-end stalls | 0 | 0 | PASS |
| H5 | max \|a\| ≤ 1.0 m/s² | 0.818 | 0.818 | PASS |
| H6 | max turn rate ≤ 45 °/s | 43.0015 | 43.0015 | PASS |
| H7 | frames in occupied cells / outside / min clearance ≥ 0.18 m | 0 / 0 / 0.206 | 0 / 0 / 0.206 | PASS |
| H8 | guard events, measured counters only | 0 | 0, with 0 null counters | PASS |
| H9 | jerk p99 per family ≤ v2 (3.4–4.5 m/s³) | 2.8–2.9 | 2.8 (wander 2.9) | PASS |
| H10a | start-rule violations (M1 I/C, M2, B with admissibility) | 0 | 0 | PASS |
| H10b | meta mismatches (rule B and counter scope included) | 0 | 0 | PASS |
| H10c | redraw share ≤ 3.1 % (HOLD rule), rule-B redraws counted | 85 / 4098 | 88 / 4104 = 2.14 % | PASS |
| — | ≥ 200 dense and ≥ 200 sparse trajectories per family (informational) | | eth 74/122, wall 112/102, mixture 86/104 | short |

**Unknown counters.** After a rule-B override, `data.py` sets the scene totals `target_fallbacks` and
`target_guard_events` to `None`. This happened in all 105 rule-B scenes and in no other scene.
- None of these values was counted as 0. H8 sums the counters of the final target objects instead, and no
  counter was missing.
- For rule-B scenes, `rule_B_m1_guard_events` and `rule_B_m1_fallbacks` match the B target object. For other
  scenes, the totals match the object sums.
- The goal family has no fallback mechanism, so its 1148 fallback counters are recorded as "not applicable", not 0.

**v4 parity.** 2049 of 2049 seeds give the same M1 and M2 trajectory SHA-256 as the v4 scan. The three seeds where
v4 failed (400028, 400041 and 400289) are the only rule-B redraws in v5. So v5 equals v4 plus those three seeds.

**Diversity vs v2** (paired; ratio − 1 with 95 % CI):
- D1 heading-change entropy +17.6 %, PASS.
- D2 tortuosity FAIL in eth (−7.8 % [−11.7, −3.8]); all families +7.4 %.
- D3 speed CV −76.5 %, FAIL_BY_SPEC (predicted in the plan).
- D4 coverage +21.6 %, PASS.
- D5 path length +23.7 %, PASS.

**ETH KS** is worse than v2 in all four tests: eth family straight runs 0.43 → 0.50 and turns 0.28 → 0.39; all
families 0.55 → 0.58 and 0.24 → 0.38.

## 4. Disclosed limit L-H11: goal mass kept

This is the goal-weight mass on the generator's goal cells as a share of v2's support (free_main). It has no
threshold.

| | n scenes | mean | median | p5 | min | v4 mean | v3 mean |
|---|---|---|---|---|---|---|---|
| corr=C | 1011 | 0.615 | 0.652 | 0.224 | 0.046 | 0.616 | 0.528 |
| corr=I | 1041 | 0.847 | 0.870 | 0.641 | 0.248 | 0.847 | 0.786 |

On the seeds both versions generated, v5 equals v4. The kept share falls with density: corr=C keeps 0.74 at
occupancy 0–0.04 and 0.41 at 0.16–0.20.

## 5. What the excluded goal mass looks like (descriptive, no thresholds)

This section answers critique ② (selection bias). The excluded goal mass is not a random sample of the corr=C
goals; it sits in a different kind of place. So a retention of 0.615 cannot be read as "the corr=C factor is 38 %
weaker".

corr=C, all 1011 scenes, goal-mass weighted (K = kept, X = excluded):

| metric | K mean | X mean | K median | X median |
|---|---|---|---|---|
| clearance to the nearest obstacle (m) | 0.89 | 0.54 | 0.73 | 0.63 |
| local free width, largest free disk covering the cell (m) | 3.6 | 1.6 | 3.2 | 1.4 |
| local obstacle density, 7 × 7 cells | 0.145 | 0.285 | 0.128 | 0.278 |
| local obstacle density, 13 × 13 cells | 0.118 | 0.217 | 0.113 | 0.206 |
| path distance from the fast-recurrent space (m) | 0.13 | 2.24 | < 0.5 | 1.70 |
| share of nearby viewpoints without line of sight | 0.63 | 0.86 | 0.66 | 0.95 |

- **Where the excluded mass sits.** It is in narrow pockets about 1.5 m wide. These lie about 2 m (median 1.7 m)
  off the space where the target circulates, in denser surroundings, and are hidden from almost all nearby
  viewpoints.
- **The pattern is stable across strata.** It holds in every split (train, val, test_id, test_ho) and every density
  bin. In the densest bin (0.16–0.20) the excluded mass lies 3.1 m from the circulating space, against 1.5 m in the
  sparsest. corr=I shows the same pattern: X width 1.9 m against K 5.4 m.
- **Density preference.** corr=C goal mass sits in denser cells than corr=I under both supports. The C − I
  difference in mean local density (7 × 7) is 0.110 under the v2 support and 0.079 under the v5 kept support (C 0.199
  → 0.145; I 0.088 → 0.066).
- **What the data supports.** The corr=C preference for structure remains, but the deepest, most enclosed pockets
  are not reachable. The analysis does not say how this affects what a predictor learns.
- **Resolution.** Quantiles are interpolated within bins (0.5 m bins for distance and width). Medians below 0.5 m are
  therefore not resolved; use the means. 1.5 % of the excluded mass had no viewpoint within 10 m.

## 6. For the reviewer and the runner

- **Scan summary.** `~/motar_tmp/vnext_tmv4_20261204/scan/TMV4_SCAN_SUMMARY.json`, sha `65111560…`.
  - Schema `TM3_ACCEPTANCE_SCAN`, tag `v5`, the same JSONL layout as TM-v3.
  - 12 record files in `scan/full/`.
  - `hard` declares H1–H10c and `sample_size`, not H11. H11 is in `disclosed_limits`.
  - `verdict_plan_label` = `verdict_pre_review` = ACCEPT_WITH_LIMITS; `review_status` =
    PENDING_INDEPENDENT_REVIEW.
- **Read-only adapter pre-check.** The scan-level functions of `runner_r5_r3/generator_binding.py`
  (`check_verdict_fields`, `check_hard`, `_scan_tm`) accept the summary: full JSONL record proof, 12 files.
  - Output: `~/motar_tmp/vnext_tmv4_20261204/ADAPTER_PRECHECK.txt`, sha `23fc40aa…`.
  - Before the freeze, a synthetic dry run showed that these functions refuse a declared failing H11, a
    CONDITIONAL verdict string, a REJECT label and a failing seed.
  - `check_tree`, `check_source` and the acceptance, review and adoption checks were not run. Rebind was not run.
- **Next steps.**
  - An independent review of this scan by a fresh-context reviewer on Opus 5.5.
  - Then the user's adoption decision.
  - Only after both, the acceptance, review and adoption JSONs and rebind.

## Git traceability

- Branch `vnext/dev`.
- The plan and decision commit is d52192f8 (base 073e0088).
- This record is in the following commit, together with the bindings JSON, the open-issue correction, and the
  EXPERIMENTS.md and WORKLOG entries.
- External scan data and code are bound by path and SHA-256. No push, no main merge.
