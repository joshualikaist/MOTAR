# X1 amendment 1 (2026-11-30): claim-scale primary metric, zero-event and episode rules, post-jump Stage B, sealed-run guards

- **Status: NOT_RUN.** This amends `docs/plans/prereg_vnext_x1_v1_2026-11-30.md` as committed in `0c5956a`
  (SHA-256 `784968bc1b1c0c4aed5d96e1fa1589886378a390467ddcc3c5c99ae10a747ece`; that file is not edited). No sealed seed
  (61001-61032) has been opened. Re-review of this amendment and its code diff is pending; the sealed run waits for it.
- **Why:** the independent pre-run review r1 (Claude Opus 5.5, fresh context, 2026-11-30;
  `~/motar_tmp/vnext_20261130/x1/review_prerun_r1/REVIEW.md`, verdict **GO_WITH_FIXES**) found that, as written, the run
  would print labels its data do not support (P1-1 to P1-4). The P1 resolutions below are the parent session's decisions
  (2026-11-30); the P2/P3 items follow the review's suggested fixes.
- **Authorization:** unchanged (user, 2026-11-30, "11번까지 승인하면서 진행해줘"; item 4 "X1 사전등록(지도 기억 검증)").
- **Spec citations:** spec at `b927bd5` (`docs/plans/vnext_design_spec_2026-11-30.md`), as in v1.
- **Code:** `motar_vnext/x1_memory.py`, `tools/vnext_x1_run.py`, `tests/test_vnext_x1.py` (35 CPU tests, about 10 s).
  The bytes the sealed run may use are pinned in section 12; the runner refuses any other bytes.
- Everything in v1 that this file does not change stays as written in v1.

## 1. Summary of changes

| # | Item | v1 | Amended | Review r1 |
| --- | --- | --- | --- | --- |
| A1 | Primary metric | FFR over the 1.5 m disc | FFR over the **1.0 m stopping envelope** (0.25 < r ≤ 1.0 m); 1.5 m and three distance bands secondary | P1-4 |
| A2 | Cell verdict | PASS if bootstrap upper 95 % CI ≤ 1 % | zero events: no CI, `PASS_NO_EVENT` with the episode-level bound; events: **≤ 1 event episode** and a bound that is not anti-conservative | P1-1, P2-7 |
| A3 | Known-bad controls | unknown = free only (mean ≥ 5 %) | unknown = free **and the 0.60 m free sphere**, both gated, both must FAIL at 1.0 m with ≥ 3 event episodes | P1-4, checklist 2, 4 |
| A4 | Stage A | ranks 18 cells; recommends any two | Stage A FFR expected 0 by construction (stated); ranks **distinct (map, resolution) pairs at τ 10 s**; τ reported, not ranked; ungated drift-stress arm | P1-2 |
| A5 | Stage B | whole-episode FFR; 10 pp conservatism margin | **post-jump windows** (true jump to +5 s); safety-only labels; conservatism difference reported without a label | P1-3, P2-4 |
| A6 | Secondary metrics | — | configuration-space FFR; at-risk points; per-type results; error shift over 5 s / 10 s | P2-1, P2-3 |
| A7 | Coverage | ≥ 2,000 GT-occupied points per cell (vacuous) | ≥ 10 distinct bars per trajectory type in the 1.0 m disc; ≥ 20 jump episodes in Stage B; ≥ 3 event episodes per known-bad | P2-3 |
| A8 | Exactness clearance | trajectory clearance from the bar-removal step (tautological) | measured clearance of the true vehicle centre at every step | P3-1 |
| A9 | Sealed run | seeds/settings/clean tree | also: `--stage all` only, no `--cell`, no `--allow-cuda`, pinned SHA-256, opened once (marker), module inside the worktree, threads/batch fixed on resume | P2-5, P3-3, P3-4, P3-5 |
| A10 | Reporting | labels printed whatever the validity | labels `NOT_INTERPRETED` unless VALID; raw per-cell verdicts kept separately; per-cell console lines carry numbers only | P2-10 |
| A11 | Wording and deviations | — | §2 wording; spec deviations listed; timeout 3 h; exactness rationale; robustness fixes | P2-2, P2-6, P2-9, P3-6, P3-7, P3-8 |

## 2. Question and what may be said (replaces v1 §2)

The question of v1 §1 stands. Three facts are now stated up front:

- **Stage A cannot show a drift risk under the DECLARED drift.** For a GT-occupied point to be counted, every voxel in
  the 0.30 m inflation neighbourhood of its estimated location must be FREE. That needs a shift of roughly the
  inflation plus the bar radius between writing and querying the evidence. E1 gives a total error of about 0.11 m after
  30 s (review r1 dev replication: mean 0.107 m, max 0.155 m). **Stage A FFR is therefore expected to be 0 by
  construction.** Stage A discriminates conservatism and cost between configurations that showed no false-free point,
  not risk. **τ_trust is NOT_DISCRIMINATED for risk** in Stage A, because under E1 it only adds blocking.
- **REPOSE_EST equals REPOSE_ORACLE by construction.** The idealised detector's error is about 5 mm per step, so a
  REPOSE result means "an ideal re-pose". A realistic detector error, a detection delay and §20.5's "re-pose only after
  the VIO stabilises" are not modelled.
- **The jump rate is PROPOSED.** Whole-episode Stage B values scale with it, so they are secondary. The Stage B labels
  use post-jump windows only.

**May:** "In the analytic bar scene (205 bars / 40 × 40 m), on 32 preregistered scripted episodes at ≤ 1 m/s, the
filter grid of local map M at depth resolution D, **with a 0.20 m free sphere (not the current R4/R5 setting of
0.60 m)**, presented X % of the GT-occupied points within the 1.0 m stopping envelope as traversable under the E1
drift model, in k of n episodes (episode-level 95 % upper bound Y %)". The Stage A and Stage B labels may be quoted
with their scope. The 0.60 m control may be quoted as "the 0.60 m free sphere of the current R4/R5 filter and planner A
presented X % … in k of n episodes".

**May not (added to v1):**
- that the current R4/R5 filter (0.60 m free sphere) meets the threshold;
- that a Stage A configuration is robust to drift;
- that a particular τ_trust is safer than another;
- anything about admitted vehicle-centre positions closer than the vehicle radius to a bar, except through the
  secondary configuration-space metric (A6);
- that a REPOSE result holds for a real detector;
- any Stage B statement at a jump rate other than the one modelled, except through the post-jump values.

## 3. Cells (26; replaces v1 §3.7)

All cells are paired on the same 32 episodes.

| Stage | Cells | Ego | Map | τ | Resolution | Handling | Grid | Free sphere | Gated |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 18 `A_M{a,b,c}_tau{5,10,20}_d{8,4}` | E1 | a, b, c | 5, 10, 20 | 78 × 58, 156 × 117 | NONE | unknown blocks | 0.20 m | yes |
| control | `CONTROL_unknown_free` | E1 | a | 10 | 78 × 58 | NONE | unknown = free | — | yes (must FAIL) |
| control | `CONTROL_free_sphere_060` (was `DIAG_E1_Ma_tau10_d8_fs60`) | E1 | a | 10 | 78 × 58 | NONE | unknown blocks | **0.60 m** | yes (must FAIL) |
| reference | `E0_reference` | E0 | a | 10 | 78 × 58 | NONE | unknown blocks | 0.20 m | yes (must PASS) |
| B | `B_NONE`, `B_STALE`, `B_REPOSE_EST`, `B_REPOSE_ORACLE` | E2 | a | 10 | 78 × 58 | per arm | unknown blocks | 0.20 m | yes (ORACLE: reference) |
| info | `INFO_E1x10_Ma_tau10_d8` | **E1 × 10** | a | 10 | 78 × 58 | NONE | unknown blocks | 0.20 m | no (reported only) |

E1 × 10 multiplies ρ and the yaw random walk of E1 by 10, giving 2-7 % of distance and 10°/√min. This is a stress arm,
not a VIO model. Review r1's probe found 0.42 % FFR (1.5 m disc) with it, so it is not expected to fail with margin.
That is why it is reported for information and not gated.

## 4. Metrics (amends v1 §4)

- **Primary (A1):** per episode, FFR = false-free / GT-occupied points over the lattice points with
  0.25 < r ≤ 1.0 m (horizontal), at the three z levels and the 54 evaluations.
  - 1.0 m is the stopping envelope that v1 §4 derives: 1.5 m/s, 0.2 s latency, 3 m/s² braking, 0.3 m margin
    (INFERRED).
  - Spec §20.8 sets its example threshold "inside the stopping-distance envelope".
  - The 1.5 m disc of v1 diluted close-range false-free about 14-fold (review r1 P1-4) and is now secondary.
- **Distance bands (secondary):** 0.25-0.60, 0.60-1.00 and 1.00-1.50 m, with counts per band.
- **Configuration-space FFR (secondary, A6, review r1 P2-1):**
  - GT = lattice points whose clearance to the nearest bar surface is < 0.22 m (vehicle radius 0.20 + 0.02 m, the
    ORACLE rule of `safety_filter.py`). Points inside bars are included.
  - Reported at 1.0 m and 1.5 m with the same statistics, without a verdict.
  - It is not primary: the 0.35 m trajectory clearance leaves only 0.15 m of configuration-space clearance, and the
    trajectories would need redesigning.
- **At-risk points (secondary, A6):** GT-occupied points that no OCCUPIED or STALE_OCCUPIED voxel's inflation covers.
  These are protected only by the unknown rule, or are false-free. Reported per cell and per type.
  - Review r1 suggested "FREE evidence in the neighbourhood". The dev check showed that this equals the whole
    denominator (observed free space surrounds every bar), so the definition above is used.
- **Per-type results (A6):** primary FFR, event episodes, denominator and at-risk points per trajectory type.
- **Perturbation coverage (A6):** per episode, the largest change of the ego error at the vehicle between an evidence
  age of 5 s or 10 s and the query time, to compare with the 0.30 m inflation.
- **Conservatism:** as v1, on the 1.0 m disc (primary) and the 1.5 m disc.
- **Post-jump (Stage B, A5):** the same counts restricted to evaluations within [t_jump, t_jump + 5 s] of the most recent
  **true** jump. Overlapping windows count once. Episodes without a post-jump evaluation are excluded and counted.
  The detector found every true jump in all dev runs (section 10), so detected and true windows coincide here.
- The 0.60 m sphere-zone split of v1 stays secondary. "False-free inside the cell's own free-sphere zone" now uses the
  same voxel-centre reach (r_fs + half the voxel diagonal; review r1 P3-2).

## 5. Statistics and the cell verdict (replaces v1 §5 and the cell rule of §6)

For a per-episode FFR vector, let n be the episodes with a non-zero denominator and k the **event episodes** (an
episode with any false-free point).

- **k = 0:** no bootstrap CI is printed (32 zeros give a degenerate 0-0 interval, review r1 P1-1). Report "0 of D
  points in n episodes" and the exact one-sided 95 % Clopper-Pearson upper bound on the share of event episodes,
  1 − 0.05^(1/n) (8.9 % at n = 32). Verdict **PASS_NO_EVENT**.
- **k ≥ 1:** upper bound on the mean FFR = max(percentile cluster-bootstrap 97.5 % point, CP_upper(k, n) × the largest
  per-episode FFR).
  - The second term keeps the bound from being anti-conservative when the events sit in one or two episodes (review r1
    P2-7: one episode at 10 % FFR gave a bootstrap upper of 0.94 %; the new bound is 1.40 %).
  - The Clopper-Pearson interval on the share of event episodes is reported alongside.
- **PASS** requires both:
  - **k ≤ 1** (at most 1 of 32 episodes may contain any false-free point);
  - the bound ≤ 1.0 %.

  Otherwise **FAIL**. No episode with a denominator gives **NO_DATA** (never a pass).
- **Derivation, stated honestly:**
  - The episode co-criterion is a **design choice**, not derived from a risk model. A rare but severe failure should not
    pass because it is averaged over many clean episodes.
  - With k ≤ 1 of 32, the one-sided 95 % upper bound on the share of event episodes is 14.0 %.
  - The rule passes a configuration whose true event-episode share is 5 % with probability 0.52, and one whose share is
    10 % with probability 0.16 (binomial, INFERRED).
  - With k = 1 the largest per-episode FFR that can pass is 7.2 %.
  - The 1.0 % threshold itself stays the spec §20.8 example value. It is not derived from a safety claim (deviation D5,
    section 9).

## 6. Decision rules (replaces v1 §6)

- **Stage A (A4):**
  - Pairs: the six (map, resolution) pairs.
  - A pair is **eligible** if its τ = 10 s cell is PASS or PASS_NO_EVENT.
  - Ranking: eligible pairs by the τ = 10 s cell's mean conservatism on the 1.0 m disc, rounded to 0.1 percentage point;
    ties go to the coarser voxel, then fewer depth pixels.
  - Recommendation: up to **two distinct pairs**, each with τ_trust fixed at 10 s. The τ = 10 s cells are named.
  - The τ = 5 s and 20 s verdicts are reported per pair. A pair with a FAIL at any τ next to a pass is flagged
    **TAU_SENSITIVE**; τ is otherwise NOT_DISCRIMINATED.
  - Label: **CANDIDATES** or **NO_CANDIDATE**.
- **Stage B (A5):** NONE, STALE and REPOSE_EST each get PASS or FAIL on the **post-jump** primary FFR with the section 5
  rules (n = episodes with a post-jump evaluation). Labels, in this order:
  - NONE passes → **HANDLING_NOT_NEEDED**;
  - STALE and REPOSE_EST pass → **BOTH_ARMS_PASS**;
  - only STALE passes → **STALE_ONLY_PASSES**;
  - only REPOSE_EST passes → **REPOSE_ONLY_PASSES** (an ideal re-pose, section 2);
  - otherwise **NO_ARM_PASSES**.

  The labels use safety only. The post-jump conservatism difference STALE − REPOSE_EST is reported as a paired
  per-episode mean with a bootstrap CI, with no margin and no label. The 10 pp margin of v1 is withdrawn: it was not
  derived. The adoption choice between passing arms is left to the design, citing these numbers. REPOSE_ORACLE is a
  reference only.
- **INFO_E1x10** enters no verdict.
- Until an independent results review has finished, every label is reported as CONDITIONAL.

## 7. Validity (replaces v1 §7)

All checks apply to the 25 gated cells. If any fails, the run is INVALID, and the Stage A and Stage B labels are
**NOT_INTERPRETED** (A10). Raw per-cell verdicts and the raw labels stay under `raw_cell_verdicts`, `stage_a_raw` and
`stage_b_raw`.

1. **Known-bad controls at claim scale (A3):**
   - `CONTROL_unknown_free` is FAIL, has ≥ 3 event episodes and has a mean primary FFR ≥ 5 %;
   - `CONTROL_free_sphere_060` is FAIL with ≥ 3 event episodes.

   Otherwise the metric is not sensitive at claim scale (`KNOWN_BAD_NOT_DETECTED`).
   - The 0.60 m sphere is the hazard the team already found (v1 §12). Within 0.69 m it presented 9.7 % of GT-occupied
     points as free in review r1's dev run, but only 0.68 % over the 1.5 m disc.
   - The amended dev smoke (section 10) checks that it fails at 1.0 m.
2. **Positive control:** `E0_reference` is PASS or PASS_NO_EVENT.
3. **Coverage (A7, replaces the 2,000-point floor):**
   - per trajectory type, ≥ 10 distinct bars enter the 1.0 m disc over the type's episodes. The dev smoke (section 10)
     measured 2.0 per episode, so about 22 per type are expected at 32 episodes; the floor is about half of that
     (PROPOSED).
   - in Stage B, ≥ 20 episodes have at least one post-jump evaluation. A jump before t = 29.5 s has probability
     1 − e^(−29.5/15) = 0.86, so about 27.5 are expected (INFERRED).
   - The number of Stage B episodes with GT-occupied points inside a post-jump window (the n of the Stage B verdicts) is
     reported. The dev smoke had 6 of 12.
4. **Exactness:**
   - the 64th-nearest active bar of the camera stays ≥ 8.8 m away. A ray steeper than the 10° sky rule leaves the 3 m
     bars within about 8.6 m, so no bar that could change its class is skipped. A lower ray that misses a bar beyond 5 m
     is FAR either way (review r1 P3-7).
   - the 32nd-nearest bar of the GT computation stays ≥ 1.8 m away;
   - the **measured** clearance of the true vehicle centre to every active bar stays ≥ 0.35 m at every step (A8).
5. **Host:** as v1. A kernel-fault rise gives VOID_HOST_FAULT. An unreadable kernel log gives
   LIMITED_VALIDITY_KERNEL_LOG_UNRECORDED; this is also not VALID, so the labels are NOT_INTERPRETED.

## 8. Sealed run (amends v1 §8-9; A9)

- The seeds stay 61001-61032 (sealed). The runner accepts them only with all of the following:
  - `--envs 32 --seed-base 61001 --episode-s 30 --stage all`, no `--cell` and no `--allow-cuda`;
  - committed, unmodified `x1_memory.py`, `local_map.py`, `scene.py`, `geometry.py`, the runner, v1 and this amendment,
    with SHA-256 equal to the table in section 12;
  - `motar_vnext` imported from inside the worktree (the module path is recorded).
- **Opened once:** the first sealed launch creates `~/motar_tmp/vnext_20261130/x1/SEALED_61001-61032.opened`
  exclusively (O_EXCL) and records its `--out`, HEAD and time. A later sealed launch must name the same `--out`
  (resume); any other `--out` is refused. Refused launches create no marker.
- `run_config.json` now records the threads, the batch and the module path. A resume with different values is refused.
- **Command:** as v1 §9 with `timeout -k 60 3h` (the runner docstring now says 3 h too, review r1 P3-6).

## 9. Deviations from the spec and review r2, stated (A11, review r1 P2-2, P2-6)

| # | Spec / review item | X1 v1 + amendment 1 |
| --- | --- | --- |
| D1 | Spec §21.2: X1 compares the VALID/FAR split at 3 / 5 / 7 m | fixed at 5.0 m; not compared |
| D2 | Spec §7: class accuracy as an evaluation criterion | only the class histogram of GT-occupied (and false-free) points; no class-accuracy metric over free space |
| D3 | Spec §7 item 3(b): per-voxel pose_unc growing with age | not modelled |
| D4 | Spec §11 row 2: scripted **and teleoperated** trajectories | scripted only |
| D5 | Spec §20.8 and review r2 §5 item 1: threshold derived from the safety claim first | 1.0 % is the spec's example value, a design choice (v1 §5); the episode co-criterion is also a design choice (section 5) |
| D6 | Spec §7.7 / §17: M-2.5D; Isaac GPU update time and VRAM; Orin NX timing | out of scope (v1); GPU/VRAM → B0 |
| D7 | Spec §20.5: re-pose only after the VIO stabilises, STALE before that | not modelled; REPOSE_EST is an ideal re-pose (section 2) |

## 10. Development smoke of the amended runner (dev seeds; not results)

Run `~/motar_tmp/vnext_20261130/x1/amend1_smoke_12env_30s/`:
- the amended runner, `--stage all`, all 26 cells;
- dev seeds 69301-69312 (12 episodes, 4 per type), 30 s, batch 12, 4 threads;
- `taskset -c 18-21`, `nice -n 10`, `CUDA_VISIBLE_DEVICES=""`;
- 948 s wall, peak RSS 0.83 GB, exit 0, kernel fault count 0 → 0.

The verdicts with the final code are in `amend1_smoke_12env_30s_reverdict_final_code.json`. The run's own
`summary.json` used a coverage floor of 20, before it was set to 10 above; the result is the same.

**Validity: INVALID**, through the 32-episode coverage floors only, as expected at 12 episodes: 8 / 7 / 9 bars per type
(< 10) and 9 jump episodes (< 20). Every other check passed:
- both known-bad controls FAIL with ≥ 3 event episodes;
- E0 is PASS_NO_EVENT;
- exactness: raycast 64th bar ≥ 11.18 m, GT 32nd bar ≥ 7.76 m, measured trajectory clearance ≥ 0.392 m;
- labels printed as NOT_INTERPRETED;
- detector: 22 of 22 jumps found, 0 false detections.

Primary metric (1.0 m disc; 12 episodes; 4,173 GT-occupied points per cell):

| Cell | Raw verdict | Mean FFR | Event episodes | Bound | False-free / den | Conservatism | 1.5 m FFR | C-space FFR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A, all 18 cells | PASS_NO_EVENT (episode bound 22.1 % at n = 12) | 0 | 0/12 | — | 0 / 4,173 | 0.386-0.574 | 0 | 0 |
| E0_reference | PASS_NO_EVENT | 0 | 0/12 | — | 0 / 4,173 | 0.520 | 0 | 0 |
| CONTROL_unknown_free | **FAIL** | 40.4 % | 7/12 | 81.9 % | 1,280 / 4,173 | 0.007 | 42.2 % | 41.5 % |
| CONTROL_free_sphere_060 | **FAIL** | 2.77 % | 4/12 | 14.8 % | 124 / 4,173 | 0.358 | 1.40 % | 4.78 % |
| INFO_E1x10 (ungated) | (FAIL) | 0.34 % | 1/12 | 1.40 % | 24 / 4,173 | 0.508 | 0.42 % | 0.70 % |

The 0.60 m control's false-free points sit close in: band 0.25-0.60 m 52.8 % (103 / 195), band 0.60-1.00 m 0.53 %
(21 / 3,978), band 1.00-1.50 m 0 / 8,958. That is why the 1.5 m disc hid it.

Stage A conservatism at τ 10 s (1.0 m disc):

| Map | 78 × 58 | 156 × 117 |
| --- | --- | --- |
| M-a | 0.520 | 0.519 |
| M-b | 0.389 | 0.386 |
| M-c | 0.448 | 0.446 |

At τ 5 s, conservatism is 0.53 / 0.53 / 0.57 (M-a / M-b / M-c); τ 20 s is within 0.3 pp of τ 10 s. The raw Stage A
label (not interpreted, the run being INVALID) would be CANDIDATES `A_Mb_tau10_d4`, `A_Mb_tau10_d8`; no pair is
TAU_SENSITIVE.

Stage B (post-jump windows, 1.0 m disc; 9 episodes with a post-jump evaluation, 6 with points; 576 points):

| Cell | Post-jump verdict | Mean FFR | Event episodes | Bound | False-free / den | Post-jump conservatism | Whole-episode FFR (secondary) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B_NONE | **FAIL** | 26.7 % | 2/6 | 72.9 % | 168 / 576 | 0.439 | 6.66 % |
| B_STALE | PASS_NO_EVENT | 0 | 0/6 | — | 0 / 576 | 0.646 | 0 |
| B_REPOSE_EST | PASS_NO_EVENT | 0 | 0/6 | — | 0 / 576 | 0.443 | 0 |
| B_REPOSE_ORACLE | PASS_NO_EVENT | 0 | 0/6 | — | 0 / 576 | 0.443 | 0 |

Post-jump conservatism STALE − REPOSE_EST = +20.3 pp (paired, 9 episodes, bootstrap 95 % CI 12.2-28.7 pp). The raw
label would be BOTH_ARMS_PASS. Across the whole episode the same difference was +4.9 pp (0.572 vs 0.523), so averaging
over the episode hid most of it, as review r1 P1-3 expected.

Other secondary values:
- At-risk points (not covered by occupied evidence): 0 in every FWD_TURN episode, so FWD_TURN cannot produce a Stage A
  event.
- Error shift at the vehicle over 10 s (E1): 0.065-0.191 m, against a 0.30 m inflation. With E1 × 10 it is
  0.65-1.90 m.

## 11. Compute

INFERRED from the smoke's group wall times (12 episodes, cores 18-21) scaled to 32 episodes:

| Group | 12 episodes (measured) | 32 episodes (projected) |
| --- | --- | --- |
| E1 156 × 117 (9 cells) | 435 s | ≈ 19 min |
| E1 78 × 58 (11 cells) | 180 s | ≈ 8 min |
| E2 (4 cells) | 210 s | ≈ 9 min |
| E0 | 58 s | ≈ 2.6 min |
| E1 × 10 | 63 s | ≈ 2.8 min |

Total ≈ 42 min (an upper bound: batching amortises some cost). The P-cores 8-11 used for the v1 estimate are faster.
Allow 60 min on a shared host; the 3 h timeout is a hang guard. Peak RSS 0.83 GB at 12 episodes (1.15 GB at 32 in the
v1 timing smoke). Output about 0.7 MB.

## 12. Pinned SHA-256 (the sealed run refuses other bytes)

The runner (`pin_mismatches`) parses this table and refuses the sealed seeds unless every listed file has these
bytes. `local_map.py`, `scene.py` and `geometry.py` are unchanged since review r1 (same SHA-256 as its
`REVIEWED_SHA256SUMS`); v1 is the committed `0c5956a` file. If the re-review changes any code, this table must be
updated in the same commit, and the re-review must cover the final bytes.

| File | SHA-256 |
| --- | --- |
| `motar_vnext/x1_memory.py` | `6d804ac9ec62829de3b0231bc7f42ed1e5e73f4c46b82568d3718109d7a05995` |
| `tools/vnext_x1_run.py` | `3147a9a6a91ba43c7469c7447707db81f0934cfdb354dbf132f1436b8aafc7c9` |
| `motar_vnext/local_map.py` | `69114c761ad78bf1e218c4bf05eb1c0e26b0d4a9f1535e90aeaf015289276439` |
| `motar_vnext/scene.py` | `f3a13ae455bf28472fa36f710be479cf5dd309dc0ab17b61af644e8decb6089c` |
| `motar_vnext/geometry.py` | `bfdcbf0a99799903df41e5efb3ff85aace569811a019ce660d6536f178065563` |
| `docs/plans/prereg_vnext_x1_v1_2026-11-30.md` | `784968bc1b1c0c4aed5d96e1fa1589886378a390467ddcc3c5c99ae10a747ece` |

Not pinned (not executed by the sealed run): `tests/test_vnext_x1.py`, and this file. The runner checks that this file
is committed and unmodified.

## 13. Review r1 items and where they are handled

| Item | Handling |
| --- | --- |
| P1-1 zero events | section 5 (PASS_NO_EVENT, episode bound, co-criterion); `episode_stats`; tests `StatisticsTest` |
| P1-2 Stage A | sections 2, 3, 6 (expected 0 stated; distinct pairs at τ 10 s; τ flagged; INFO drift × 10) |
| P1-3 Stage B | sections 4, 6 (post-jump windows; safety-only labels; difference without margin) |
| P1-4 claim scale | sections 4, 7 (1.0 m primary; 0.60 m control gated and must FAIL) |
| P2-1 C-space | section 4 (secondary) |
| P2-2 threshold | section 9 D5 |
| P2-3 coverage | sections 4, 7 (per type, at-risk, shift; bar and jump-episode floors; ≥ 3 events per control) |
| P2-4 REPOSE = ORACLE | section 2 |
| P2-5 opened once, pinned bytes | sections 8, 12; runner `sealed_open`, `pin_mismatches`; tests `RunnerTest` |
| P2-6 dropped spec items | section 9 |
| P2-7 bootstrap | section 5 (CP × max bound, CP reported) |
| P2-8 end-to-end smoke | section 10 (all 26 cells, full length) |
| P2-9 wording | section 2 |
| P2-10 labels next to INVALID | section 7 (NOT_INTERPRETED; raw kept; numbers-only console lines) |
| P3-1 tautological clearance | section 7.4 (measured every step) |
| P3-2 own-sphere zone | section 4 |
| P3-3 `--allow-cuda` | section 8 |
| P3-4 module path | section 8 |
| P3-5 threads/batch | section 8 |
| P3-6 timeout text | section 8 |
| P3-7 exactness rationale | section 7.4 |
| P3-8 robustness | `build_summary` ignores and lists stray files; `verdicts` tolerates missing conservatism |
