# Post-acquisition failure decomposition at 205 bars — analysis plan (fixed before classifying)

Bead motar-5la.39. DEV, read-only analysis of EXISTING recorded runs; no simulation, no GPU, no source change.
Written 2026-12-04 before any per-episode post-acquisition field was inspected. Known beforehand only the
committed aggregates (SEARCH_SPEED_COVERAGE / SEARCH_COMPLETION 2026-12-04): normal 21/64 success, 52/64 acquired,
28 C_post failures, GT-search 31 timeouts, contacts base 2 / speed2 1 / coverage 2.

## Data

`/home/fair/motar_tmp/vnext_search_improve_20261203/runs205/{normal,gt_search,speed2,cov}_s{102..109}/`
(`trace.npz`, `extra.npz`, `RESULT.json`), recorded by `search_runner_v2.py` (sha256 d3b2319d…) at source commit
4474f02f, bench.py sha256 1d838273…. Per step k and env e the runner records, in call order: `extra` (teacher
`act` entry: mode, det_valid, true drone/target state, moving obstacles; static bars once), then `trace`
(teacher request, D/F command info `reason`/`u_f_in`/`u_f_out`/`d_latch`/`scan`, dynamics `post_p`/`post_v`,
outcome judge inputs `judge_*`, `hold`, `outcome_step`). Each archive is bound by RESULT.json sha256s; the analysis
verifies them before use. Episodes use the alive prefix (`trace.alive`).

## Definitions (all from logged fields)

- Modes: SEARCH 0, CONFIRM 1, OBSERVE 2, FINAL 3, RE_SEARCH 4, HOLD 5, RECOVER 6, SCAN 7.
- k_acq = first alive step with mode OBSERVE (the committed acquisition definition). Window W = [k_acq, last alive step].
- T_dead = 48.9 s (committed, from the normal arm). C_post = normal failure with k_acq·0.1 s ≤ T_dead (expect 28).
- Lost step: mode ∈ {SEARCH, CONFIRM, RE_SEARCH}. Track step: {OBSERVE, FINAL}. D step: {HOLD, RECOVER, SCAN}.
- Track loss event: OBSERVE→RE_SEARCH transition. FINAL entry: →FINAL; FINAL abort: FINAL→OBSERVE.
- Intervention step: `reason` ≠ NONE. Intervention magnitude: |u_f_out − u_f_in| (xy).
- Obstacle-near step: GT xy distance from `post_p` to the nearest static-bar surface or moving-obstacle surface
  (`extra.bar_xy/bar_r`, `extra.mov_xy/mov_r` of the same step) < 1.0 m.
- d = `judge_distance` (true centre distance after the step); rel = `judge_relative_speed`.
- Hold preconditions on a FINAL step (outcome_reward._step_follow): vis = `judge_target_visible`, speed = rel ≤ 0.15,
  latch = `judge_stop_latched`, unclipped = ¬`judge_box_clipped`, band = 0.40 < d ≤ 0.70, entry = detected & d ≤ 0.60.
- FINAL entry gates on OBSERVE steps: `gate_distance` (track range ≤ 2.6 m), `gate_recent_detection`, `gate_dwell`
  (3 s in OBSERVE), `gate_unclipped`, `gate_active`.

## Primary failure mode (mutually exclusive, first matching rule wins)

1. CRASH / CONTACT / OUT_OF_BOUNDS: the recorded terminal outcome. Contacts are analysed separately (below).
2. HOLD_BROKEN — `hold` ≥ 1 on some step of W but no SUCCESS. Sub-cause = the first false item, in the order
   mode≠FINAL, vis, latch, unclipped, speed, band, at the step where the longest hold run ended (DET_FRACTION if all
   were true, i.e. the 80 % detection reset; TIMEOUT_DURING_HOLD if the run reached the episode end).
3. FINAL_NO_HOLD — FINAL entered in W, `hold` never ≥ 1. Sub-cause = the hold precondition false on the largest
   share of FINAL steps among: NOT_CLOSE (entry distance d > 0.60), SPEED, LATCH, VIS, CLIPPED.
4. NEVER_FINAL — never FINAL in W. Sub-cause:
   - TRACK_LOST if lost steps ≥ 50 % of W (re-loss of line of sight / track after acquisition);
   - otherwise the FINAL-entry gate failing on the largest share of OBSERVE steps:
     - distance → APPROACH_BLOCKED if, on those distance-failing OBSERVE steps, the intervention share ≥ 0.25 or the
       obstacle-near share ≥ 0.50; else APPROACH_LAG (drone does not close although not visibly constrained; reported
       with median target speed and median drone speed, the 'target outruns' indicator is target speed ≥ drone speed);
     - recent_detection → DETECTION_GAPS; dwell → DWELL_CHURN; unclipped / active → OTHER_GATE.

Ties are broken in the listed order. A D step majority (HOLD/RECOVER/SCAN ≥ 50 % of W) is reported as a flag.

## Descriptive fields per episode (reported, not used for the label unless stated)

k_acq time, post-acquisition seconds, shares of W in lost/OBSERVE/FINAL/D modes, track-loss events, FINAL entries and
aborts, min d in W, share of track steps with vis, intervention share and obstacle-near share on track steps, median
target and drone xy speeds on track steps, maximum hold run, end mode.

## Contacts (every CONTACT outcome in the four 205-bar arms)

At the contact step and the 1 s before: time, mode, d and rel, latch state, F reason and intervention magnitude,
requested vs filtered velocity, active keep-out radius (FINAL: 0.52 m, else 2.0 m, plus 2σ not logged → NOT_RECORDED).
"Who moved into whom": with u = unit(target − drone) before the step, drone closing component v_drone·u and target
closing component −v_target·u (both from `pre_*`/`post_v`); the larger positive component is named the mover.

## Scope and outputs

Primary sets: the 28 normal C_post failures, all 31 GT-search timeouts (with their k_acq vs T_dead split), every
contact. Supplementary, same rules: all other 205-bar post-acquisition failures in speed2 and cov, and the GT-search
non-timeout failures. Outputs: POST_ACQUISITION_DECOMPOSITION_2026-12-04.json (per-episode rows, counts) and .md.
Labels are operational descriptions of logged events, not causal proof; concurrent-host LIMITED_VALIDITY of the
source cohorts carries over. CPU: cores 10-11 only, nice 10, ≤ 4 GiB, timeout -k, aerialgym python.
