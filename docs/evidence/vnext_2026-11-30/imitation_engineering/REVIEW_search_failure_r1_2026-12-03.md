# REVIEW r1 — teacher search-failure classification and GT-search upper bound (DEV)

- Reviewer: Claude Code subagent, model Opus 5.5 (fresh context, read-only on the repository; CPU core 6 only)
- Date: 2026-12-03
- Subject dir: `/home/fair/motar_tmp/vnext_search_failure_20261203/`
- Independent recomputation: `review_r1/indep_recompute.py` -> `review_r1/INDEP_RECOMPUTE.json`, written from the plan
  text, not from `analyze_search_failure.py`. It uses its own LOS code, a scipy Dijkstra geodesic, scipy's exact binomial
  test, and q recomputed from the stored float16 belief.

## Verdict: PASS_WITH_LIMITS

The runner follows the plan, and the normal arm is unperturbed: I checked byte-equality myself. The analyzer applies the
plan's definitions. My independent pipeline reproduced every headline number and the class of all 21 failures. The
counts are A 6, C_exec 13, C_post 2, B 0 (also B 0 at v 1.2). One count differs, by one, and it changes no class.
Integrity is clean. No P1 findings.

The limits concern what the numbers mean. B = 0 is close to guaranteed by how the lenient reachability test is built.
The student belief is close to uniform, so the A/C_exec split is weak and C_exec must not be read as "the belief
located the target". The gt_search arm is an oracle-information arm of this teacher, not a ceiling. The required
wording is at the end.

## 1. Plan fidelity of the runner

| Check | Result |
|---|---|
| Source: `wt` HEAD df84d6d, clean; `git diff cc18496 df84d6d -- motar_vnext` empty | PASS: `motar_vnext/**` is byte-identical to cc18496 |
| Run config (`search_failure_runner.py:141-144`): behaviour teacher, R6, target keep-out 2.0 m, scan_confirm_handoff True, fallback_tiebreak False, 20 bars, 60 s, n 8, 2 moving obstacles | Matches the plan |
| Non-perturbation: I compared `runs/normal_s106/trace.npz` with `teacher_search_fix_r3_w/trace.npz` | **PASS**: the 52 shared fields are identical in field set, shape, dtype and bytes (no field exists in only one file) |
| Recording is pure | Wrappers copy tensors only. `belief.pooled` is pure (`belief.py:77-78,196-212`: `logp.exp()`). The byte-equality above confirms this end to end for the normal arm |
| Oracle scope (`runner:70-74, 94`) | Applies only when `id(self)` is the teacher's `LocalMotionA`, registered in `act()` before the teacher runs. The pipeline calls its own `self.motion.subgoal` (`pipeline.py:423`), a separate instance, so the student sub-goal, belief, detector (`bench.py:509`), filter and mode machine get no oracle input. They change only through the different trajectory, which is the intent |
| Oracle form (`runner:58-68`) | One-hot on the real pooled grid at the cell nearest the current GT target; `last_seen` comes from the real belief. Only `_search`/`update_futility` read it (`planner_a.py:718-724`), so its effect is limited to SEARCH/RE_SEARCH viewpoints and the frontier fallback, whose centroid becomes the GT cell. This matches the plan |
| Frame | The oracle uses the world-frame `s['target_p']`, while the teacher plans in the estimated frame. Here `drift_mps = jump_rate_hz = 0` (`bench.py:108-109`), and I measured max abs(p_est - p_true) = 0 in both arms, so the frames coincide. This is a latent hazard (F5) |

## 2. Analyzer correctness

I found no indexing, alive-prefix, time-grid, geodesic, LOS or unit bug that changes a result.

- Alive prefix (`analyze:66-70`): asserts that `alive` is monotone. Every failure is a 600-step timeout. The outcomes in
  both arms are only success or timeout.
- Time grid: `T_acq = k*0.1` (first OBSERVE) and `t_end = (k+1)*0.1` (`bench.py:732`). T_post = 11.6 s and
  T_dead = 48.4 s, both of which I reproduced. `k_dead = 484` is inclusive.
- Direct runs (`analyze:94-99`): a 25-step SEARCH/RE_SEARCH ∧ OBS window whose last step is ≤ k_dead. This is the
  plan's "ending by T_dead". My run-length implementation gives identical step counts.
- Reachability (`analyze:100-125`): free means clearance ≥ 0.30 m, which equals vehicle_r 0.20 + margin 0.10
  (`safety_filter.py:135-136`). The geodesic is 8-connected, D/v + 2 s ≤ t on a 0.5 s grid, the same x must hold for
  the six steps k..k+5, and moving obstacles are included in the LOS test at time s. My scipy Dijkstra version matches
  on every failure except one count (seed 103 env 4, `reach_opp_n_v12`: 82 vs 83). That is a tie at the D/v threshold
  and changes no class.
- q (`runner:76-90`): max_pool 3×3 on the [N,1,40,40] view is consistent with the `indexing='ij'` row-major centres
  (`belief.py:41-43`). I recomputed q from `belief16` and the class counts are unchanged.
- Precedence (`analyze:176-185`): search-fail, then B, then C_det, then A, then C_exec. This matches the plan.
- Statistics: Wilson intervals and McNemar match scipy's exact binomial test (2·0.5^19 = 3.8e-6; 2·0.5^18 = 7.6e-6).

## 3. Independent recomputations (`INDEP_RECOMPUTE.json`)

| | normal (64) | gt_search (64) | normal s106 (8) | gt_search s106 (8) |
|---|---|---|---|---|
| success | 43 [0.550, 0.774] | 62 [0.893, 0.991] | 4 [0.215, 0.785] | 8 [0.676, 1.0] |
| detected | 46 [0.599, 0.814] | 64 [0.943, 1.0] | 5 | 8 |
| acquired (OBSERVE) | 46 [0.599, 0.814] | 64 [0.943, 1.0] | 5 | 8 |
| median t_first_det / T_acq (s) | 2.65 / 2.85 | 6.10 / 6.60 | 2.30 / 2.50 | 6.20 / 6.45 |

- Paired (normal-only / gt-only / both): success 0/19/43, p = 3.8e-6; acquired 0/18/46, p = 7.6e-6; detected 0/18/46,
  p = 7.6e-6. All identical to ANALYSIS.json.
- Paired T_acq on the 46 episodes both arms acquire: median Δ(gt − normal) = 0.0 s, gt faster in 14, slower in 1. The
  cross-arm median gap (6.6 s vs 2.85 s) is therefore a composition effect from the 18 harder episodes only gt_search
  acquires. It does not mean the oracle searches more slowly.
- Classes: I recomputed all 21 failures, not only 4.

| seed/env | Class | Direct-run steps | First reachable opportunity at v 2.0 (s) | Median q at opportunity | Note |
|---|---|---|---|---|---|
| 103/5 | A | 322 | 3.0 | 0.9994 | inview 0; yaw off ~143°; belief had ruled the true cell out (lift 0.05) |
| 106/0 | A | 113 | 2.5 | 0.997 | — |
| 106/2 | A | 0 | 3.0 | 0.587 | — |
| 105/4 | C_exec | 0 | 4.0 | 0.370 | — |
| 108/2 | C_exec | 0 | 6.0 | 0.086 | — |
| 106/4 | C_exec | — | — | 0.357 | T_acq 56.0 > T_dead, so a search failure |
| 103/1 | C_post | — | — | — | T_acq 38.6 ≤ 48.4 |
| 107/5 | C_post | — | — | — | — |

- gt_search on the classified failures: C_exec 13/13 succeed. A 5/6 succeed and 6/6 acquire; 107/4 times out after
  acquiring. C_post 1/2 succeed and 2/2 acquire. All match ANALYSIS.json.

## 4. Integrity

All 16 runs are clean. Errors are null, there is no error.log, `valid_host` is true, the kernel count (Machine
check|segfault|GP) went 0 → 0 in RESULT and in my recount of both logs, and the global count before and after is 0/0.
Each run has the full 600 steps; gt_search runs that end earlier record fewer teacher steps because every env
terminated. In every run, `plan_sha256` matches the file in START and RESULT, and `trace_sha256` and `extra_sha256`
match. The runner sha is eb84ebd0… in all PLANs and matches the file. The plan sha is e2e092db… in all PLANs, in
ANALYSIS.json and in the file. The commit is df84d6d everywhere, `sources_equal_r3_fix_plan` is true, and the cores
are drawn from {0,1,2,3,6,7,8,9,10,11}.

## Findings

**F1 (P2): the A/C_exec split rests on q over a near-uniform belief, so it is weak evidence.**
- What I measured: across all normal-arm search steps, the belief's normalised entropy has median 0.967 (p10 0.955,
  p90 0.974). The post-hoc diagnostic agrees: support ~1,380–1,480 of 1,600 cells, target-cell lift 1.07–1.38× uniform,
  near3 about 1.3× uniform.
- Why q is fragile here: with strict `p_c > π*` ranking on a flat field, q swings on tiny probability differences.
  Recomputing q per step from the float16 copy changes it by up to 0.90 (`q16_vs_qrec_maxabs`), and the median at
  104/7 moves from 0.28 to 0.10. The class medians survived this, but two C_exec cases sit at q 0.4987 (102/1) and
  0.49985 (104/6), within 0.0015 of the threshold, so A could just as well be 6–8.
- Wording required: C_exec here does not mean "the belief ranked the target high and execution failed". It means "no
  direct opportunity; the belief was close to uninformative and its tiny tilt did not disfavour the target".
- Only 103/5 and 106/0 are robustly A: long direct-run LOS, q ≈ 1, with the belief having ruled out the target's
  region.
- Source of q: `search_failure_runner.py:86`. Thresholds: `analyze_search_failure.py:182`, PLAN §Definitions.

**F2 (P2): B = 0 is close to vacuous by construction.**
- The lenient reachable opportunity (`analyze:100-125`) asks only whether some free point, reachable at 2 m/s from the
  start, has 10 m LOS for 0.5 s. That ignores whether a searcher without knowledge of the target could choose that
  point. In a 40×40 m arena with 20 thin bars this is almost always true: every failure has its first such opportunity
  at 2.0–9.5 s, with 78–93 of ~97 grid times qualifying. B at v 1.2 is also 0.
- Supported claim: "no failure was caused by the target being geometrically unobservable." Not supported: "every
  failure was avoidable by a realistic searcher".

**F3 (P2): gt_search is an oracle-information arm of this teacher, not a performance ceiling.**
- The oracle knows the exact current target cell, with no prediction lag, at every recomputation. It still uses this
  teacher's motion primitives: forward-only along the heading, unknown space blocks, a 1.2 m/s search speed, and the
  same mode machine and detector. It succeeds 62/64, not 64/64.
- Supported claims: "giving the teacher's viewpoint choice the GT target cell raises acquisition from 46/64 to 64/64
  and success from 43/64 to 62/64 (paired 18/0 and 19/0; DEV)". The remaining machinery (detection, confirmation,
  approach) is therefore not the bottleneck on these seeds.
- The cross-arm median T_acq must not be quoted as an oracle slowdown (see §3).

**F4 (P3): search failures are mostly coverage failures; report this alongside the classes.**
- In 15/19 search failures the drone never had 10 m LOS to the target during SEARCH/RE_SEARCH up to T_dead, and in
  19/19 there were 0 in-view search steps. So C_det = 0 is expected, not informative.
- The descriptive mechanism, from the post-hoc diagnostic and so labelled post hoc: the viewpoint search on a flat belief
  does not bring the target into range. It does not support the stronger claim that the detector was fine in general.

**F5 (P3): oracle frame hazard (`search_failure_runner.py:97`).** The oracle uses world-frame `target_p`. It is correct
only because drift and jumps are 0 here (abs(p_est − p_true) = 0 measured). Any rerun with `drift_mps > 0` or
`jump_rate_hz > 0` must transform the target with `GTView._points_est` (`privilege.py:68-73`).

**F6 (P3): small plan/implementation deviations with no effect on results.**
- `analyze:86` and `:119` use a 3D range, with z assumed 1.5 for x. The plan says xy. Drone and target z are 1.5 at
  every recorded step, so the results are identical.
- The q median over opportunities (`analyze:129-130`) can count a step twice if it is both a direct-run step and a
  reachable time. This is plan-consistent and immaterial here.
- The analyzer's sha is recorded only in ANALYSIS.json, not bound in PLAN.json before the data existed. Its mtime
  (15:45:59) predates every RESULT.json (first at 15:56), and the interim `scratch_analysis_106.json` carries the same
  analyzer sha, so I see no sign of post-data tuning.
- The OBS model is geometric: a point target, 2D LOS, no p_d from size, edge clip or partial occlusion. This is as the
  plan defines it.

**F7 (P3): scope.**
- 8 seeds × 8 envs, 20 bars, 60 s, 2 moving obstacles, a 1.0–1.5 m/s target, one host, CPU, DEV only.
- Moving obstacles are ignored in the reachability free space but included in LOS.
- T_post is data-derived (the minimum over normal successes, 11.6 s).
- This is the current source (motar_vnext identical to cc18496). The normal arm's 43/64 must not be compared with the
  historical teacher64 13/64 (older source, no traces) as an improvement measured here.
- POSTHOC_BELIEF_DIAG is post hoc, outside the fixed plan.

## Required wording limits

1. "DEV analysis, not qualification; 64 paired episodes (8 seeds × 8), 20 bars, current source = cc18496 motar_vnext;
   not comparable with the historical teacher64 (13/64)."
2. "B = 0 under a lenient GT-informed reachability test that ignores moving obstacles and whether a searcher could know
   where to go. It rules out geometric unobservability only."
3. "A 6 / C_exec 13 by the pre-registered q rule. The student belief was near-uniform (normalised entropy ≈ 0.97) and
   two C_exec cases are within 0.0015 of the threshold, so the A/C_exec split is not a reliable mechanism label. Only
   103/5 and 106/0 are robust belief-wrong cases."
4. "Giving the teacher's SEARCH/RE_SEARCH viewpoint choice the GT target cell (oracle-information arm, not a ceiling):
   success 43/64 → 62/64 [Wilson 0.89–0.99], acquisition 46 → 64/64; paired discordant 19/0 and 18/0, exact McNemar
   p 3.8e-6 and 7.6e-6 (DEV)." Do not quote the unpaired T_acq medians as an oracle slowdown; the paired median Δ is 0 s.
5. "The failures are dominated by search coverage on an uninformative belief (15/19 never in 10 m LOS while searching;
   0 in-view steps). Detection and confirmation were not exercised in the failures (C_det = 0 by absence), so this does
   not demonstrate detector adequacy." Mark the post-hoc diagnostic as post hoc.
6. "Valid only with zero ego drift (the oracle is in the world frame)."
