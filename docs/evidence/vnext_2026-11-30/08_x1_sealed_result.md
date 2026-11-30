# 08 — X1 memory benchmark, sealed run (seeds 61001–61032): result

- **Status: CONDITIONAL** — the independent results review has not finished (AGENTS.md: a gate is at most CONDITIONAL
  until it has).
- **Preregistration:** `docs/plans/prereg_vnext_x1_v1_2026-11-30.md` with amendment 1 (pins, metric contract, rules) and
  amendment 2 (reporting rules, launch plan).
- **Launch** (amendment 2 §5–§6): clean clone of `cdf970f`; full PUBLIC_CPU suite there first, 36 failures, all also
  failing on `ab79944` (condition met); sealed run 2026-11-30 20:18–21:03, `--stage all --envs 32 --seed-base 61001`,
  cores 18–21, `ulimit -v` 16 GB, host crash count 0 → 0, rc 0. Attempt 1 (clone of `33cb675`) was stopped by the suite
  condition before opening (4 `test_field_data` failures: vnext lacked f3eb502); see `x1_sealed_61001/`.
- **Records:** `x1_sealed_61001/summary.json` (the runner's output, unchanged), `run_config.json`, `SEALED_MARKER.json`,
  `out_61001_run1_SHA256SUMS.txt` (binds the 26 cell files kept in
  `~/motar_tmp/vnext_20261130/x1/sealed_run/out_61001_run1/cells/`), launch status of both attempts.

## Validity
VALID: both known-bad controls FAIL as required, E0 passes, coverage 24 / 24 / 31 bar encounters per trajectory type
(floor 10) and 29 jump episodes (floor 20), no kernel fault in any cell. 28 of 32 episodes had GT-occupied points inside
the 1.0 m envelope (the episode unit of the primary metric).

## Primary metric: false-free rate inside the 1.0 m stopping envelope

| Cell | Verdict | Mean FFR | Event episodes | Episode-share bound (one-sided 95 %) | False-free / GT-occupied points |
|---|---|---|---|---|---|
| Stage A, all 18 cells (M-a/b/c × τ 5/10/20 × 78×58 / 156×117) | PASS_NO_EVENT | 0 | 0 / 28 | 10.1 % | 0 / 14,844 each |
| E0 reference (no VIO error) | PASS_NO_EVENT | 0 | 0 / 28 | 10.1 % | 0 / 14,844 |
| CONTROL unknown = free (known-bad) | FAIL (required) | 29.5 % | 16 / 28 | 73.1 % | 4,539 / 14,844 |
| CONTROL free sphere 0.60 m (known-bad) | FAIL (required) | 0.96 % | 5 / 28 | 33.9 % | 275 / 14,844 |
| INFO drift × 10 (ungated) | FAIL (information) | 1.33 % | 3 / 28 | 25.4 % | 176 / 14,844 |

## Stage A (amendment 2 §3 reading)
- All cells pass with no event, as amendment 1 predicted under the DECLARED drift: Stage A discriminates conservatism and
  cost, not risk, and τ_trust is not discriminated.
- Conservatism at τ = 10 s (share of GT-free envelope points the grid blocks), mean over episodes:

  | Map | 78×58 | 156×117 |
  |---|---|---|
  | M-a (0.10 m, ±3.2 m) | 0.507 | 0.505 |
  | M-b (0.15 m, ±4.8 m) | 0.385 | 0.383 |
  | M-c (0.20 m, ±6.4 m) | 0.444 | 0.442 |

- Within each map the two resolutions differ by less than 1.0 pp, a tie, so the cheaper 78×58 ranks first. The two
  recommendations from different maps: **M-b at 78×58** (first), **M-c at 78×58** (second). The runner's raw printout
  (`A_Mb_tau10_d4`, `A_Mb_tau10_d8`) is superseded by this rule, as amendment 2 fixed before opening.

## Stage B (amendment 2 §1–§2 reading)
- n_B = 17 episodes with GT-occupied points in a post-jump window (< 20) → every Stage B label carries **LOW_POWER**;
  zero-event episode bound 16.2 %.
- B_NONE had no event in the post-jump windows (0 / 17), so Stage B is **NOT_INFORMATIVE** (not HANDLING_NOT_NEEDED, the
  runner's raw label). STALE, REPOSE_EST and REPOSE_ORACLE also had no event (0 / 17 each).
- Design input (decides nothing by itself): post-jump conservatism STALE − REPOSE_EST = +19.3 pp (CI 13.4–25.9), i.e.
  marking the map stale after a jump blocks about a fifth more of the free envelope than re-posing it.

## What this supports and what it does not
- Supports (simulation, idealised sensors, DECLARED drift, 32 layouts): the explicit map with unknown and stale treated as
  blocked and a 0.20 m own-sphere showed no false-free point inside the 1.0 m envelope in any map configuration; the
  0.60 m free sphere that planner A and the R4/R5 filter used produced false-free points in 5 of 28 episodes, so 0.20 m
  is the safe setting (filter v2 already exposes it as `free_sphere_r_m`).
- Does not support: any claim about jump handling (Stage B not informative); any claim that the map stays safe under
  drift larger than DECLARED (the ×10 information arm had false-free points in 3 of 28 episodes); any real-vehicle claim.
