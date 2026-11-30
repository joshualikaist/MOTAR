# X1 sealed run (seeds 61001–61032): independent results review r1

- **Reviewer:** Claude Opus 5.5 (`claude-opus-5-5`), fresh context, read-only. 2026-11-30.
- **Target:** `vnext/dev` at `4d7cba2` (report `docs/evidence/vnext_2026-11-30/08_x1_sealed_result.md`, copies in
  `x1_sealed_61001/`, WORKLOG entry, EXPERIMENTS status line). Run: clean clone of `cdf970f`,
  `~/motar_tmp/vnext_20261130/x1/sealed_run/out_61001_run1/`.
- **Rules applied:** prereg v1, amendment 1 (rules, pins), amendment 2 (reporting rules), AGENTS.md.
- **What I did:** hashed the clone's files; compared the suite failure lists with `comm`; checked the marker, status
  files, script and logs; recomputed every quoted number from the per-episode vectors in the 26 cell files, not from
  `summary.json` (`recompute.py`, output in `recompute_output.txt`, both in this folder); compared with the dev runs of
  the pre-run reviews. I did not rerun or touch the sealed seeds. I changed no repository file.

## Verdict: **PASS_WITH_LIMITS**

The run was executed as preregistered: pins, settings, suite condition, one opening and host checks all hold. The one
deviation is cosmetic (P3-2). Validity is VALID. Every number in the report and the WORKLOG matches the raw data,
except one rounding (P3-1). The labels follow amendment 2:
- Stage A: CANDIDATES `A_Mb_tau10_d8`, then `A_Mc_tau10_d8`;
- Stage B: NOT_INFORMATIVE (LOW_POWER).

The report stands as the X1 result only after the two P1 items are fixed and the P2 limits are written in:
- P1-1: one sentence, and the WORKLOG "decision input", claim more than X1 allows (an upgraded safety statement).
- P1-2: the first recommendation is stated without the one secondary metric that speaks against it.

AGENTS.md does not allow editing committed result records. So put the corrections in a new dated file in the unit
folder, for example an addendum to 08 or the committed copy of this review, and leave 08 unchanged.

## 1. Was the run executed as preregistered?

| Item | Required | Observed | Result |
| --- | --- | --- | --- |
| Pinned bytes (am. 1 §12) | 6 SHA-256 | Clone files and `git show cdf970f:` both give `6d804ac9…` (x1_memory), `3147a9a6…` (runner), `69114c76…` (local_map), `f3a13ae4…` (scene), `bfdcbf0a…` (geometry), `784968bc…` (v1). Amendment 1 is committed and unmodified: `08b6d84f…`, the value recorded in `run_config.json` and in every cell | PASS |
| Clean clone | clone of the commit, no local change | HEAD `cdf970fb…`, `git status --porcelain` 0 lines. All 26 cells record head `cdf970f` and `dirty_or_untracked: []` | PASS |
| Changes since amendment 2 | no X1 file | `33cb675..cdf970f`: `.gitignore`, WORKLOG, 17 field-data `.npz`/`.log`, `tests/test_field_data.py` only. `7ed2e53..cdf970f`: nothing under `docs/plans/`, `motar_vnext/` or the runner | PASS |
| Unpinned `motar_vnext/__init__.py` (am. 2 §7) | SHA-256 in the report | `01df7848d3c3fc2068ba025ff87ff87f21f1329e1e002640c81d8eb951850b5b`, last changed in `3df7ca4`. **Not in the report** (P2-5) | report gap |
| Settings | 32 envs, seed base 61001, 30 s, `--stage all`, no `--cell`, no `--allow-cuda` | Every cell: envs 32, seed_base 61001, episode_s 30.0, threads 4, batch 32, affinity 18–21, dev_run false. Script: `--stage all --envs 32 --seed-base 61001 --out …`, no `--cell`, no `--allow-cuda`, `CUDA_VISIBLE_DEVICES=""`, `ulimit -v` 16 GB, `timeout -k 60 3h`, `nice -n 10`. **`--episode-s 30` omitted.** Its default is 30.0, and the guard requires that value (`vnext_x1_run.py:245`) | PASS (P3-2) |
| Suite condition (am. 2 §5) | no failure beyond ab79944's list, same clean-clone environment | `suite_cdf970f.fail` 36 lines (Ran 4775; failures 23, errors 14). Reference `suite_ab7994444….fail` 36 lines. `LC_ALL=C comm -23` and `comm -13` are both **empty**: the sets are identical (only the line order differs, from the locale of the script's `sort`). The reference comes from daily_publish's clean clone at 18:40, in the same environment (after the 16:34 PX4 change; the 9ae9526 list at 18:59 is byte-identical to it). X1 tests are in PUBLIC_CPU and none fails | PASS |
| Attempt 1 | stopped before opening | `suite_33cb675.fail` 40 lines. `comm -23` gives exactly the four `test_field_data` items, so `SUITE_BLOCKED` at 19:58:10 and exit 3 before `mkdir $OUT`. Attempt 2's script refuses if `$OUT` **or** the marker exists. At 19:59:00 it proceeded, so neither existed: attempt 1 opened nothing. The attempt-1 clone directory was not kept; its suite log, fail list and status are | PASS |
| Opened once (am. 1 §8) | one marker, same out | One marker, mode 0444, created 20:18:23.77, `{"head": "cdf970f…", "seeds": [61001, 61032], "out": ".../out_61001_run1"}`. The log says "sealed seeds opened into" (a first open, not a resume). The only `run_config.json` with seed_base 61001 under `~/motar_tmp` is this run's. Committed copy byte-identical | PASS |
| Host (v1 §7.5, AGENTS) | kernel count unchanged | Status: 0 at 19:59 and at 20:18, 0 after at 21:03. Every cell 0 → 0; `kernel_fault_cells` [] and `kernel_log_unrecorded_cells` []. My reading after the run: 0 on the boot since 2026-11-27 00:11, journal readable | PASS |
| Output integrity | | 28/28 files pass `sha256sum -c out_61001_run1_SHA256SUMS.txt`. Committed `summary.json` and `run_config.json` are byte-identical to the raw ones (`bcfb6b93…`, `5f9f65f3…`) | PASS |
| Wall time | ≈ 42–60 min | 20:18–21:03 (45 min), rc 0 | — |

Concurrency (informational, P3-5):
- Filter v2 (`00ec4c4`) was committed on `vnext/dev` at 20:37, during the run. The run executed from the clone, and every
  cell records `cdf970f` and a clean tree, so the commit could not reach it. This is the purpose of amendment 2 §6.
- Filter-v2 bench jobs used cores 14–17 until about 20:27, disjoint from the runner's 18–21. The clone's suite
  (19:59–20:18, cores 8–11 and 14–17) overlapped them. That affects only the suite's timing.

## 2. Do the committed numbers match?

Recomputed from the cell files (`recompute_output.txt`):

| Quantity | Report / WORKLOG | Recomputed | Match |
| --- | --- | --- | --- |
| Stage A (18) and E0: verdict, k/n, points | PASS_NO_EVENT, 0/28, 0/14,844 | same, all 19 cells | yes |
| Episode-share bound, k = 0 | 10.1 % | 1 − 0.05^(1/28) = 10.15 % | yes |
| CONTROL_unknown_free | FAIL, 29.5 %, 16/28, 73.1 %, 4,539/14,844 | 0.2946, 16/28, CP 0.7309, 4,539/14,844 (mean bound also 0.7309, because one episode has FFR 1.0) | yes |
| CONTROL_free_sphere_060 | FAIL, 0.96 %, 5/28, 33.9 %, 275 | 0.00956, 5/28, CP 0.3394, 275; mean bound 4.73 % | yes |
| INFO_E1x10 | 1.33 %, 3/28, 25.4 %, 176 | 0.01333, 3/28, CP 0.2542, 176; mean bound 5.87 % | yes |
| Control rules (am. 1 §7.1) | both FAIL as required | unknown_free: FAIL, k 16 ≥ 3, mean 29.5 % ≥ 5 %. fs060: FAIL (k 5 > 1 and bound 4.73 % > 1 %), k 5 ≥ 3 | yes |
| Coverage | 24/24/31 bars, 29 jump episodes | 24/24/31 (floor 10); 29 (floor 20) | yes |
| Exactness | (not quoted) | raycast 64th bar ≥ 11.09 m (8.8); GT 32nd bar ≥ 7.31 m (1.8); measured clearance ≥ 0.3522 m (0.35) | VALID |
| Conservatism, τ 10, 1.0 m | M-a .507/.505, M-b .385/.383, M-c .444/**.442** | .50675/.50535, .38538/.38305, .44375/**.44145** | **M-c 156×117 is 0.441**, not 0.442 (the runner log also prints 0.441). P3-1 |
| Am. 2 §3 re-ranking | M-b 78×58, then M-c 78×58 | Ties within each map (0.14 / 0.23 / 0.23 pp < 1 pp). Order: Mb_d8, Mb_d4, Mc_d8, Mc_d4, Ma_d8, Ma_d4. Two maps: `A_Mb_tau10_d8`, `A_Mc_tau10_d8`. The M-b < M-c order is robust: paired d8 difference −5.8 pp (bootstrap 95 % −6.8 to −4.8), M-b lower in 32 of 32 episodes | yes |
| Stage B n_B | 17, bound 16.2 % | 17 episodes with GT points in a post-jump window (3,300 points); 1 − 0.05^(1/17) = 16.16 %; 29 episodes with a post-jump evaluation | yes |
| Stage B label (am. 2 §1–2) | NOT_INFORMATIVE, LOW_POWER | B_NONE post-jump 0/17, so NOT_INFORMATIVE (not the runner's HANDLING_NOT_NEEDED); n_B < 20, so LOW_POWER; no arm recommended | yes |
| STALE − REPOSE_EST | +19.3 pp (13.4–25.9) | +0.1932 (0.1342–0.2590), **over 29 episodes**; +16.1 pp over the 17 n_B episodes | yes (P2-1 on the n) |
| Detector | — | 52/52 jumps detected, 0 false, 0 missed | — |

## 3. Findings

### P1 (fix before the verdict is final)

**P1-1. The report and the WORKLOG upgrade the 0.20 m / 0.60 m result into a safety statement X1 does not support.**
- *Text.*
  - 08: "so 0.20 m is the safe setting (filter v2 already exposes it as `free_sphere_r_m`)".
  - WORKLOG: "the 0.60 m own-sphere used by planner A and R4/R5 is **unsafe** … 0.20 m is the setting to carry forward
    (filter v2 `free_sphere_r_m`)".
  - EXPERIMENTS: "… FAILs as a known-bad control -> 0.20 m".
- *Why it exceeds scope:*
  1. The 1 % threshold is a design choice that "does not bound a collision probability" (v1 §5; amendment 1 D5). PASS
     is not "safe".
  2. Zero events in 28 episodes still allows an event-episode share of up to 10.1 %. Only 16 of the 28 episodes could
     produce an event at all (P2-2).
  3. The trajectories keep ≥ 0.35 m clearance by construction. v1 §12 itself notes that the 0.20 m sphere's voxel-centre
     reach is 0.37 m for M-c. Closed-loop flight closer to bars is not tested.
  4. Amendment 2 §7 fixes "the filter grid" as the R4/R5 grid at `5a0aa4b`, **not filter v2**. At HEAD, filter v2's
     default is still `free_sphere_r_m: float = 0.60` (`safety_filter.py:111`), with the comment "else the narrow FOV
     blocks every start". X1 is open loop and measures nothing about that liveness cost. The 0.20 m grid's own
     conservatism is 0.56–0.94 in ORBIT and about 0.6 in STRAFE (P2-2).
  5. The 0.60 m arm was preregistered as a known-bad control that must FAIL. Its mean FFR, 0.96 %, is below the 1 %
     threshold. It fails on the episode co-criterion (k = 5 > 1) and the heuristic mean bound (4.73 %).
- *Fix:* use the amendment 1 §2 wording:
  - "With the 0.60 m free sphere of the R4/R5 filter and planner A (grid at `5a0aa4b`), 0.96 % of GT-occupied points
    within 1.0 m were presented as traversable, in 5 of 28 episodes (episode share up to 33.9 %; 21.9 % = 235/1,074 in
    the 0.25–0.60 m band)."
  - "With a 0.20 m free sphere, 0 of 14,844 in 0 of 28 episodes (episode share up to 10.1 %), under E1 drift, on
    trajectories with ≥ 0.35 m clearance."

  The choice of radius for filter v2 is a design decision that cites these numbers and the open liveness question. It
  is not an X1 result.

**P1-2. The first Stage A recommendation (`A_Mb_tau10_d8`) is the only Stage A configuration with configuration-space
false-free points at 1.0 m, and the report does not say so.**
- *Evidence* (`cspace_1m`, amendment 1 A6):
  - `A_Mb_tau10_d8` and its τ 20 twin: 14 of 110,355 C-space points in 2 of 28 episodes (ORBIT_LOOK_IN episodes 2 and
    11: 12 and 2 points). They lie in the 0.60–1.00 m band, so this is not the own-sphere reach. At 1.5 m: 60 points in
    5 episodes (τ 5: 27 points in 3 episodes).
  - Every other Stage A cell, including M-b at 156×117 and all M-c and M-a cells, has 0 at 1.0 m. M-c has 0 at 1.5 m
    too. E0, M-a and M-b at 156×117 have 1 episode at 1.5 m (6–8 points).
  - The pre-run dev32 had 0 for M-b, so this appears only on the sealed episodes. Mechanism: NOT_TESTED.
- *Why it matters:*
  - Amendment 2 §7 says secondary metrics decide nothing, so the preregistered ranking and the label stand. I do not
    change them.
  - But amendment 1 §2 makes this metric the only allowed source for statements about vehicle-centre positions closer
    than the vehicle radius to a bar.
  - The WORKLOG selects "M-b (0.15 m, ±4.8 m) at 78×58 … unless the results review objects" as the Isaac map.
- *Fix:* write these numbers next to the recommendation. Note that the second recommendation, `A_Mc_tau10_d8`, and the
  tied `A_Mb_tau10_d4` have no C-space event at 1.0 m. Leave the Isaac map choice to the design decision, with this
  input cited. This review records an objection to adopting M-b 78×58 without this caveat.

### P2 (write in as limits)

**P2-1. Stage B: the context that makes NOT_INFORMATIVE readable is missing.**
- *The contrast with development:* B_NONE failed in every dev run (smoke 2/6, dev32 8/20; pooled 10/26, review r2).
  The code and config are identical: the `run_config.json` diff shows only seed_base, dev_run and the module path.
  - P(0 of 17) is 2.6 × 10⁻⁴ at the pooled rate 0.385, and 0.013 at its one-sided lower bound 0.226 (INFERRED).
  - Sealed post-jump exposure is smaller: 3,300 points over 17 episodes, against 5,883 over 20.
  - Dev events came mostly from FWD_TURN (5 of 6 FWD_TURN window episodes). Sealed: 0 of 5.
- *The mechanism was active in the sealed run:*
  - B_NONE's whole-episode FFR on the 1.5 m disc is 267 of 45,975 in 4 of 30 episodes, all in the 1.00–1.50 m band.
  - Its C-space FFR at 1.0 m is 73 points in 3 episodes.
  - STALE and REPOSE have 0 in both.
- *Also state:*
  - Under the idealised detector, STALE and REPOSE cannot produce a false-free point, by construction (amendment 2 §2),
    and REPOSE_EST = REPOSE_ORACLE.
  - The +19.3 pp conservatism figure is over the 29 episodes with a post-jump evaluation (+16.1 pp over the 17 n_B
    episodes), and it holds for an ideal detector only.
  - Rephrase "blocks about a fifth more of the free envelope": it is +19.3 pp of the GT-free envelope points (0.687
    against 0.493), about 39 % more in relative terms.

**P2-2. Write down what produces the zero.** The secondary metrics of amendment 1 A6 (at-risk, per type) are not in the
report, and they change how "no false-free point" reads.
- *FWD_TURN cannot produce an event.* In every E0/E1 cell, FWD_TURN has 0 at-risk points: every GT-occupied point is
  covered by occupied evidence. False-free points are a subset of the at-risk points.
  - Only 16 of the 28 episodes (8 STRAFE, 8 ORBIT) carry any at-risk point.
  - Over those 16, the zero-event bound would read 17.1 % (descriptive; the preregistered n = 28 stands).
  - Every control event is in STRAFE or ORBIT: unknown_free 8 + 8, fs060 1 + 4. Every INFO event is in STRAFE.
- *Protection comes mostly from the unknown rule and inflation, not from remembered bars:*

  | Map | Points protected only by the unknown rule | Raw class of GT-occupied points | Out-of-view recall (0–2 / 2–5 / 5–10 s) |
  | --- | --- | --- | --- |
  | M-a | 30.6 % | UNKNOWN 52 %, FREE 10.4 %, OCCUPIED 37 % | 56 / 49 / **1.1 %** |
  | M-b | 18.4 % | | 76 / 78 / 14 % |
  | M-c | 16.1 % | | 80 / 79 / 21 % |

- *Conservatism by type (τ 10, 78×58):*

  | Map | FWD_TURN | STRAFE | ORBIT |
  | --- | --- | --- | --- |
  | M-a | 0.017 | 0.60 | 0.94 |
  | M-b | 0.017 | 0.59 | 0.56 |
  | M-c | 0.04 | 0.67 | 0.64 |

- *Why only 28 of 32 episodes enter the primary metric:*
  - Four episodes had no bar within 1.0 m at any evaluation: FWD_TURN 3 and 15, ORBIT 5 and 23.
  - Two more FWD_TURN episodes (12, 24) had 6 points each.
  - ORBIT supplies 6,624 of the 14,844 points.
- *Write in:* in a memory benchmark, the reader needs to know that the zero rests on "unknown is blocked" plus
  inflation, over 16 effective episodes, at the price of blocking 56–94 % of the free envelope in lateral motion.

**P2-3. The drift ×10 arm contradicts amendment 2 §7's prewritten sentence. The report rightly does not use it, but
should say so.**
- Amendment 2 §7 required the report to say that X1 "cannot detect drift-caused false-free space even at ten times the
  DECLARED drift". That sentence rested on the dev run (3 points in 1 of 30 episodes).
- Sealed: 176 points in 3 of 28 episodes, all STRAFE: episode 4 at 23.1 %, 28 at 12.6 %, 31 at 1.6 %. Mean 1.33 %,
  heuristic bound 5.87 %, C-space at 1.0 m in 11 of 28.
- State explicitly that the prewritten sentence is not used because the sealed data contradict it. At 10× the DECLARED
  drift, X1 did register drift-caused false-free space, in STRAFE only. Keep "no verdict".

**P2-4. The only committed machine-readable record carries the superseded labels.**
- `x1_sealed_61001/summary.json` has `stage_b_label: "HANDLING_NOT_NEEDED"` and `stage_a_recommended:
  [A_Mb_tau10_d4, A_Mb_tau10_d8]`.
- The amendment 2 readings (NOT_INFORMATIVE with LOW_POWER; M-b d8, M-c d8) exist only as hand-written Markdown.
- Before any of this reaches EVIDENCE.md, the site or a figure, add a small script and JSON that apply amendment 2
  §1–3 to `summary.json`, with a test. `recompute.py` here reproduces both readings. Otherwise a generator reading
  `summary.json` would publish HANDLING_NOT_NEEDED, the upgraded label amendment 2 forbids.

**P2-5. Amendment 2 §7 asks for the SHA-256 of `motar_vnext/__init__.py` in the report; it is missing.** The value:
`01df7848d3c3fc2068ba025ff87ff87f21f1329e1e002640c81d8eb951850b5b`, unchanged since `3df7ca4` (verified).

### P3

- **P3-1.** Conservatism of M-c at 156×117 and τ 10 is 0.44145, which rounds to **0.441**, not 0.442. This does not
  affect the ranking.
- **P3-2.** The launch command omitted `--episode-s 30` (amendment 2 §6 text). Effect: none, since the default is 30.0,
  the guard enforces it and every record shows 30.0. Record it as a stated deviation.
- **P3-3.** The INFO row's Verdict column reads "FAIL (information)". Amendment 1 says it enters no verdict, so write
  "no verdict (the per-cell rule would read FAIL)". For the event cells, also give the amendment 1 §5 mean bound and
  call it a heuristic bound (amendment 2 §7): unknown_free 73.1 %, fs060 4.73 %, INFO 5.87 %.
- **P3-4.** Write the Stage B label in one literal form, "NOT_INFORMATIVE (LOW_POWER)", where the label is stated.
- **P3-5.** Record the concurrent `00ec4c4` commit (20:37) and the filter-v2 bench jobs on 14–17 next to the launch
  facts. No effect on the run (section 1).
- **P3-6.** `docs/evidence/vnext_2026-11-30/SHA256SUMS` covers 01–07 only. 08 and `x1_sealed_61001/*` are not added,
  although the b927bd5 convention is to add them. No test enforces this.
- **P3-7.** E1's largest 10 s error shift at the vehicle is 0.309 m (STRAFE episode 4), just above the 0.30 m
  inflation (dev32: up to 0.235 m). "Expected 0 by construction" (amendment 1 §2) holds on these data, but with no
  margin in that episode. Add it as a footnote to the Stage A statement.
- **P3-8.** The "Supports" sentence says "32 layouts". Write "32 episodes, 28 with points inside 1.0 m", and give the
  episode bound and E1 in the amendment 1 §2 form.

## 4. Anything else that would make the result misleading?

- The labels and numbers are right. What misleads is what is left out. A reader of 08 would conclude:
  - that 0.20 m is "safe" (P1-1);
  - that the first-ranked map is clean on every preregistered measure (P1-2);
  - that jumps produced no hazard (P2-1);
  - that the explicit map remembers its surroundings (P2-2).

  None of these follows from the data.
- With P1-1 and P1-2 fixed and P2-1 to P2-5 written in, the report stands as the X1 result:
  - VALID;
  - Stage A CANDIDATES `A_Mb_tau10_d8`, `A_Mc_tau10_d8` (conservatism and cost, not risk; τ not discriminated);
  - Stage B NOT_INFORMATIVE (LOW_POWER);
  - both known-bad controls FAIL as required;
  - drift ×10: false-free points in 3 of 28 STRAFE-dominated episodes, no verdict.

## Files (this folder only)

- `REVIEW.md`: this file.
- `recompute.py`: independent recomputation from the cell files. Run with `PYTHONNOUSERSITE=1` and the aerialgym python,
  `-I`.
- `recompute_output.txt`: its output.

## Git traceability (reviewer)

- Branch `vnext/dev`, reviewed at `4d7cba2` (run commit `cdf970f`).
- Changed, staged or committed: none in any repository.
- Remote push NO; main merge NO.
- Raw outputs, the clone, the sealed marker and the seeds untouched; no sealed seed rerun.
