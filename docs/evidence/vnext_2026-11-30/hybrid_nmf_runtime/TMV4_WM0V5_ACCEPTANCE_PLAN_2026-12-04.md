# TM-v4 (WM-0 v5) — scope-limited acceptance plan, fixed BEFORE any v5 scan (2026-12-04, DEV)

Written before any v5 scan record exists. CPU only; no GPU, no training, no evaluation. Bead motar-5la.31. Decision
D-2026-12-04-1 (`docs/DECISIONS.md`). Thresholds are those of the TM-v3 plan
(`TMV3_WM0V4_ACCEPTANCE_PLAN_2026-12-03.md`, sha `e2d2ef0b…`), unchanged except where this file says so. That plan,
its scan and its TM3_REJECT verdict stay as recorded.

## 1. What v5 is

- User decision (2026-12-04, "(b)로 진행하고 너가 진행해"): option (b) of
  `open_issues/ISSUE_target_generator_feasibility_2026-12-03.md`, scope-limited acceptance.
- **v5 = the WM-0 v4 generator, unchanged** (`~/motar_tmp/vnext_20261202_claude/wm0_v4/`, `scenes.py` sha
  `9ee28a8a…`, the 17 files bound in `~/motar_tmp/vnext_tmv3_20261203/FREEZE_SHA256.txt`) **+ the reviewed H1
  data-only repair** of `motar_vnext/wm/nmf/data.py` (`_apply_start_B` redraws within `start_admissible_mask`):
  source root `~/motar_tmp/vnext_codex_takeover_20261203/source_h1_r1`, manifest `../H1_SOURCE_SHA256.txt`,
  data.py sha `83458421…`, patch `H1_DATA_REPAIR_r1.patch`, real-seed check `H1_REAL_SEEDS_2026-12-04.json`.
- No motion rule, design parameter or generator byte changes. Nothing is tuned; there is no dev-seed tuning step.
- Lineage name: TM-v4 = WM-0 v5. Results are not pooled across lineages.

## 2. Scope of corr=C in v5

corr=C goals are "obstacle-structure-following goals reachable by a target that never stops": speed ≥ 0.525 m/s
in dense zones (≥ 1.0 m/s elsewhere), velocity-heading rate ≤ 45 °/s, total |a| ≤ 1.0 m/s², GT clearance ≥ 0.20 m.
Goal cells the generator cannot enter and leave under these rules are outside the scope. "Visit within d m" is not
introduced. H11 (corr=C goal-mass retention ≥ 0.90) is **not a gate** in v5; it is a disclosed limit (§5).

## 3. Scan

- All 2052 planned seeds (train 100000–101507, val 200000–200153, test_id 300000–300089, test_ho 400000–400299)
  through `data.make_split_scene` (start rule B included) with `NMF_ROOT` = the H1 source root and `WM0_ROOT` = the
  v4 root. 4104 trajectories: M1 (after rule B where it applies) and M2.
- Scan tooling: copies of the TM-v3 scan tools (`scan_v4.py` → `scan_v5.py`, `analyse_v4.py` → `analyse_v5.py`,
  `run_scan.sh`; `tm_metrics_v4.py` copied byte-identical) under `~/motar_tmp/vnext_tmv4_20261204/scan/`. The changes
  are only those this plan requires (§4 H1/H8/H10, §5, §6, §7, §8). The originals are not modified.
- Baselines: v2 and v3 per-seed records of the TM-v2 scan and v4 records of the TM-v3 scan (sha-bound). v3/v4
  retention is taken from those records; it is not recomputed.
- Host: CPU only, never cores 4/5, only cores found idle at launch; nice 10; 4 GiB address-space cap per job; one
  thread per job; `timeout -k`; per-seed alarm 300 s (a timeout is a failed seed); `CUDA_VISIBLE_DEVICES=""`;
  kernel fault count (`journalctl -k -b 0 | grep -cE "Machine check|segfault|general protection"`) before and after.
  A rise voids the scan.
- Order: plan sha and time pinned (`PLAN_SHA256.txt`) → scan code written → smoke on non-NMF seeds 20000–20019
  through the test_ho path (contains rule-B scenes) into `scan/smoke/` → scan code, analysis code, generator and
  H1 source hashed into `FREEZE_SHA256.txt` → full scan → analysis. A bug found after the freeze is not fixed in
  place: the frozen outputs stay, and a dated amendment says what changed and why.

## 4. Hard criteria (all trajectories; frame differences at dt = 0.25 s)

Identical to TM-v3 H1–H10b and their thresholds, with the H1 / H8 / H10 precisions below.

| id | metric | criterion |
|---|---|---|
| H1 | seeds that generate (`ok`) | **2052 / 2052** (0 failures, timeouts included) |
| H2 | frames with v < 0.3 m/s | 0 |
| H2b | minimum frame speed | ≥ 0.5 − 1e-6 m/s |
| H2c | frames with v < 1.0 − 1e-6 m/s farther than R_Z + 1.5 = 5.5 m from every dense endpoint recorded for that trajectory | 0 |
| H2d | share of frames with v < 1.0 m/s, pooled per family | ≤ 15 % in every family |
| H3 | longest run with v < 0.3 m/s | 0 s |
| H4 | route-end stalls (end frames with v < 0.3) | 0 |
| H5 | max frame-difference \|a\| incl. centripetal | ≤ 1.0 + 1e-6 m/s² |
| H6 | max velocity-heading rate (frames with both speeds > 0.4 m/s) | ≤ 45 + 1e-6 °/s |
| H7 | frames in occupied cells / outside / min exact clearance | 0 / 0 / ≥ 0.18 m |
| H8 | guard events | 0, counted from measured counters only (below) |
| H9 | pooled jerk p99 (0.1 m/s³ bins) per family | v5 ≤ v2 per family (v2: goal 3.9, patrol 4.0, wander 4.0, wall 4.5, eth 3.4, mixture 4.1) |
| H10a | start-rule integrity | 0 violations (below) |
| H10b | meta truthfulness | 0 mismatches (below) |

HOLD criterion H10c: trajectories whose start cell differs from the rule's first draw (M1 I/C redraw, M2 redraw,
**and rule-B redraw by the H1 repair**) > 127/4104 (3.1 %) → HOLD. Denominator 4104 (all trajectories, as H1
requires every seed to generate).

**H8 and unknown counters.** After the rule-B override the H1 data.py sets the scene aggregates
`meta["target_fallbacks"]` and `meta["target_guard_events"]` to `None` (`target_counter_scope =
TOTALS_NOT_RECORDED_AFTER_RULE_B_OVERRIDE`), because the M2 part of the old total cannot be recovered.
- H8 is summed from the counters of the final target objects (the M1 object after rule B, i.e. the rule-B target,
  and the M2 object), captured in-process by wrapping `S.make_target` (source unchanged). Each must be an integer.
  A missing or `None` object counter is recorded as `null` and makes H8 **FAIL**; it is never counted as 0.
- Scene aggregates are never used as measured values. Non-B scenes: the aggregate must equal the object sum
  (H10b). B scenes: the aggregate must be `None` with the scope string above (H10b); these are counted as
  `meta_counters_unknown` (reported, expected = number of B scenes), and `rule_B_m1_guard_events` /
  `rule_B_m1_fallbacks` must equal the rule-B target object's counters (H10b).
- Fallbacks are reported only. A target class without a fallback mechanism (`RouteTarget2D`, family goal) is
  recorded as `null` (not applicable), not 0; the reported mean is over measured counters only.

**H10a** (start-rule integrity): M1 I/C start inside the unrestricted M1 rule support (as TM-v3); M2 start
GT-visible from the M2 agent, in free_main, 3–6 m; **B start inside the H1 data.py rule support** (`free_main & ~occ
& ~visible(agent, 10 m) & d ≥ 8 m`, no fallback) **and admissible** (`S.start_admissible_mask` on that support).

**H10b** (meta truthfulness, on `make_split_scene` output): for every M1 (I/C and B): `m1_start_cell`, hidden-pocket
flag, `target_start_redrawn[0]` consistent with `target_start_first_draw[0]`, effective support
`extra["m1_start_w"][cell] > 0`, `m1_traj_sha256` = actual trajectory; for B additionally `rule_B_start_first_draw` =
`target_start_first_draw[0]` and `rule_B_start_redrawn` = `target_start_redrawn[0]`; for M2: start cell, redraw flag,
`m2_traj_sha256`; and the counter rules of H8.

## 5. Disclosed limit L-H11 (not a criterion)

Reported, with no threshold, outside the `hard` block and outside the verdict: goal-weight mass retained vs v2
(Σ goal_w over the generator's goal cells / Σ goal_w over free_main; M1 scene goal weights; same formula as the
TM-v3 scan) for corr=C and corr=I: mean, median, p5, min, n; and the v3 and v4 values on the same seeds. Expected
to equal v4 on the 2049 seeds v4 generated, since rule B does not change the occupancy.

## 6. Descriptive characterisation of excluded vs kept goal mass (no thresholds)

Purpose: test reviewer critique ② (selection bias). Retention (§5) does not show by how much the corr=C factor is
weakened, because the excluded mass may sit in a different kind of place from the kept mass. No threshold is set,
and the record does not turn retention into a "factor weakened by X %" statement.

Per scene, on free_main cells: kept K = generator goal cells (`lat.goal_cells(free_main)`), excluded X =
free_main \ K. Cell weight = the scene's goal weight normalised so the scene's free_main mass is 1 (corr=C:
(box_mean(occ, 3) + 0.02)²; corr=I: uniform). Metrics per cell:
1. **clearance** `c_obs`: `S.obstacle_distance_m` (cell-centre distance to the nearest occupied cell or border, m).
2. **local free width** `w_free`: 2 × the largest radius r ∈ {0.50, 0.75, …, 5.00} m such that a disk of radius r,
   centred on a free_main cell c′ with `c_obs(c′) ≥ r`, covers the cell (|c − c′| < r) (inscribed-disk width; ≥ 1 m).
3. **local obstacle density** `rho3`, `rho6`: `box_mean(occ, 3)` (7 × 7 cells, the corr=C weighting variable) and
   `box_mean(occ, 6)` (13 × 13 cells).
4. **pocket depth** `d_geo`: 8-connected free-space geodesic distance (no corner cutting, `S.grid_graph`) from the
   cell to the nearest fast-recurrent cell (`lat.rec_cell & free_main`), m; unreachable = overflow bin.
5. **occlusion** `occl`: 1 − (share of viewpoints within 10 m that have GT line of sight to the cell), with 32
   viewpoints drawn without replacement from the fast-recurrent free_main cells (rng `[seed, 9901]`;
   `S.gt_visible_from`, 10 m). A cell with no viewpoint within 10 m goes to a separate "no viewpoint" bin.

Stored per scene: weighted histograms on fixed bins (c_obs 0–8 m step 0.25; w_free 0–12 m step 0.5; rho 0–1 step
0.025; d_geo 0–20 m step 0.5 + overflow; occl 0–1 step 0.05 + "no viewpoint") for K and X, and the exact weighted
means. Pooled distributions add the per-scene histograms (each scene's mass normalised to 1, so a scene contributes
its kept share to K and its excluded share to X). Reported: weighted mean and p10/p25/p50/p75/p90 (bin-interpolated)
for K and X; corr=C primary, corr=I secondary; strata all, split (train/val/test_id/test_ho) and density bins of
0.04. Also reported: the goal-mass-weighted mean `rho3` under the v2 support (all free_main) and under the v5 kept
support, for C and I, and the C − I contrast under each (how much of the corr=C density preference the kept
support keeps; descriptive only).

## 7. Diversity, ETH, parity (reported, as TM-v3)

- Diversity D1–D5 vs v2, paired by seed, seed-level bootstrap (2000, 95 % CI), PASS if the CI lower bound of
  (v5 − v2)/v2 ≥ −10 % in every family; definitions and code as TM-v3. D3 is expected to FAIL by specification
  (FAIL_BY_SPEC, disclosed).
- ETH KS (straight-run durations, turn magnitudes; eth family and all): KS(v5) ≤ KS(v2) each. NOT_RUN if the ETH
  file is unreadable.
- v4 parity (reported, not in the verdict): seeds whose M1 and M2 trajectory sha equal the TM-v3 scan record.
  Expected: every seed except rule-B scenes whose first B draw was inadmissible (redrawn) and the 3 v4 failures.
  Any other mismatch is disclosed and flagged to the reviewer.
- Reported as TM-v3: slow-share strata, dense goal-leg share, longest run below 1.0 m/s, per-family dense/sparse
  counts (`sample_size`, informational, not in the verdict).

## 8. Verdict labels and scan-summary layout (rebind-compatible)

Labels (fixed now; chosen from the labels the runner r5 rebind adapter accepts):
- **ACCEPT**: all hard H1–H10b PASS, H10c PASS, all diversity PASS and ETH PASS.
- **ACCEPT_WITH_LIMITS**: all hard H1–H10b PASS and H10c PASS; some diversity / ETH FAIL, each disclosed. L-H11 and
  the §6 characterisation are always disclosed.
- **REJECT**: any hard FAIL among H1–H10b.
- **HOLD**: H10c FAIL with no hard FAIL.

Summary `~/motar_tmp/vnext_tmv4_20261204/scan/TMV4_SCAN_SUMMARY.json`, same layout as `TM3_SCAN_SUMMARY.json`:
- `schema = "TM3_ACCEPTANCE_SCAN"` (identical JSONL layout; rebind `--scan-format TM3_ACCEPTANCE_SCAN --scan-tag v5`);
  `n_seeds = 2052`; `failing.v5` = list of failed seeds; `headers.v5` = one entry per JSONL file
  `full/wm0_v5_*.jsonl` with `file`, `split`, `start`, `n`, `wm0_dir`, `scenes_sha`, `data_sha`; each JSONL starts with
  a header line (`header: true`, `split`, `start`, `n`, `scenes_file`, `scenes_sha`, `data_file` = the H1 data.py,
  `data_sha`, `metrics_sha`, `scan_sha`, `wm0_dir`, `pid`, `affinity`) followed by one record per seed in order
  (`seed`, `split`, `ok`, …). v2/v3/v4 baseline headers and failures are kept under their own tags.
- `hard` declares exactly H1, H2, H2b, H2c, H2d, H3, H4, H5, H6, H7, H8, H9, H10a, H10b, H10c (each with a boolean
  `PASS`), plus `sample_size` (informational). **H11 is not declared in `hard`**; it is under
  `disclosed_limits.L_H11_goal_mass_retention` with no PASS/FAIL field. `failed_hard` lists the failing ids of
  H1–H10b (empty when none).
- `verdict_plan_label` and `verdict_pre_review` = the label above. No CONDITIONAL string is written into a verdict
  field; instead `review_status = "PENDING_INDEPENDENT_REVIEW"`. Every human-readable record reports the result as
  CONDITIONAL (label) until the independent review has finished. The summary is never edited after it is written;
  acceptance, review and adoption JSONs for the runner are separate documents written by others after the review.
- The producer does not write acceptance/review/adoption JSONs and does not run rebind, GPU, training or evaluation.
