# Teacher search-failure classification and GT-search upper bound — plan (fixed before computing)

Scope: DEV analysis, not qualification (user decision 2026-12-03, "지금 진행 (권장)"). CPU only. GT target data is
used for analysis and for one upper-bound arm of the teacher's own search; it never enters a student input.

## Execution

- Source: `vnext/dev` HEAD at launch, run from a detached worktree of that commit (concurrent sessions edit the shared
  worktree). `motar_vnext/**` is byte-identical to cc184961 (the R3 search-fix commit).
- Runner `search_failure_runner.py <repo> <out> <normal|gt_search>`: `bench.run_batch` exactly as
  `teacher_trace_search_fix.py` configures it (behaviour teacher, observed-map R6, target keep-out 2.0 m,
  scan_confirm_handoff true, fallback_tiebreak false, 20 bars, 60 s, n 8), plus read-only recording.
- Cohorts: seeds 102..109 (the teacher64 seed set), 8 envs each = 64 episodes per arm. Seed 106 is the R3 cohort.
- Caps: one core each from {0,1,2,3,6,7,8,9,10,11} (never 4/5, 12/14), `nice -n 10`, `ulimit -v 16777216`, 1 torch
  thread, `timeout -k 5 1200`, `CUDA_VISIBLE_DEVICES=''`. Kernel fault count before/after every run.
- Stop rule: any exception or kernel count increase voids that run (kept, not analysed); no automatic rerun.
- Non-perturbation: seed 106 normal arm, every field it shares with `teacher_search_fix_r3_w/trace.npz` must be
  byte-equal; otherwise the R3 binding is reported NOT_REPRODUCED.
- The historical teacher64 (13/64, older source, no per-step traces) cannot be classified; it stays as recorded.
  This run is the current teacher on the same seeds, a different source contract.

## Upper-bound arm `gt_search`

Only in the teacher's own `LocalMotionA.subgoal` (never the pipeline's/student's), the belief passed in is replaced by
an oracle whose pooled 1 m probability is one-hot at the cell nearest the current GT target position (same grid;
`last_seen` from the real belief). This affects SEARCH and RE_SEARCH only (the only modes whose sub-goal uses the
belief), including the frontier fallback (centroid = GT target). Everything else is identical: reach grid with unknown
blocking, filter R6, speeds (1.2 m/s search), mode machine, detector, confirmation, canonical OBSERVE/FINAL.

## Recorded per step (true state, judgement only)

Drone p, yaw; target p, v; mode; det_valid; alive; moving obstacle centres; static bars once; student pooled belief
(float16); belief statistics at the true target.

## Definitions

- OBS(x, t): |target_xy(t) - x| <= 10.0 m (detector range) and the 2D segment x -> target_xy(t) misses every static
  bar disc (radius r) and moving obstacle disc (r 0.3 m at t). Bars are 3 m tall, flight 1.5 m.
- In view: OBS at the true drone position and |bearing - yaw| <= HFOV/2 (HFOV = full camera, 67 deg nominal).
- T_acq: first step in OBSERVE. T_post = min over successful normal-arm episodes of (t_end - T_acq).
  Deadline T_dead = 60 - T_post.
- Search failure: outcome != success and (no OBSERVE or T_acq > T_dead). Otherwise a failure is C_post.
- Direct opportunity: a run of >= 25 consecutive steps (2.5 s = worst 180 deg turn at 90 deg/s + confirmation) in
  SEARCH/RE_SEARCH with OBS at the true drone position, ending by T_dead.
- Reachable opportunity at v: grid 0.25 m over |x|,|y| <= 19.5 m; free = clearance to every static bar >= r + 0.30 m
  (filter inflation), moving obstacles ignored (lenient). D(x) = 8-connected geodesic distance from the true start.
  Opportunity at t (0.5 s grid, t <= T_dead) if some free x has D(x)/v + 2.0 s <= t and OBS(x, s) for all six steps
  s in [t, t + 0.5 s]. Primary v = 2.0 m/s (speed cap); secondary v = 1.2 m/s (search speed).
- Belief rank: pooled 1 m student belief p_c; pi* = max p over the 3x3 cells around the target's cell;
  q(t) = sum of p_c over cells with p_c > pi* (mass ranked strictly above the target). Ranked low: q >= 0.5.

## Classes (search failures; precedence top-down)

1. B (no opportunity): neither a direct nor a reachable (v 2.0) opportunity by T_dead.
2. C_det: the target was in view for >= 10 steps in total in SEARCH/RE_SEARCH before T_dead without an OBSERVE entry by
   T_dead (the camera geometry covered it; detector or confirmation failed).
3. A (prediction wrong): an opportunity existed and the median of q over the opportunity steps (direct-run steps and
   reachable-opportunity times) is >= 0.5.
4. C_exec: an opportunity existed and the belief ranked it high (median q < 0.5) without acquisition.
Also reported: B at v 1.2 m/s, earliest opportunity times, steps OBS at the true position, in-view steps, median q,
end mode, and C_post subtypes by outcome.

## Upper-bound report

Per arm (64 each, plus seed 106 alone): success, detected (any det_valid), acquired (OBSERVE), median time to first
detection and acquisition; Wilson 95 % two-sided intervals; paired discordant counts with an exact two-sided McNemar
p. DEV label only; no threshold or GO.
