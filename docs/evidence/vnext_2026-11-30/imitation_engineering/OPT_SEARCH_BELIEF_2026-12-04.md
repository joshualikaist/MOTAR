# WM-0 `opt` belief as the teacher's SEARCH / RE_SEARCH belief — DEV, 2026-12-04

DEV, descriptive. Not qualification, not a gate, not independently reviewed. Usage: USAGE_UNKNOWN.
Machine record: `OPT_SEARCH_BELIEF_2026-12-04.json`. Run plan (written before launch, amendment A1 before the ablation),
scripts and raw runs: `~/motar_tmp/vnext_opt_belief_20261204/`, bound in the JSON by SHA-256.

**Verdict: `opt` does not close any part of the search gap.** At 20 bars it lowers acquisition and success on both
seeds; at 205 bars success is lower and acquisition unchanged. Under `opt` the searcher mostly stands still.

## What was built

- **Module.** `motar_vnext/imitation/opt_belief.py` on local branch `vnext/opt-belief` (source commit 8101e513, base
  vnext/dev fcc81434). It is an opt-in teacher SEARCH / RE_SEARCH belief provider, default OFF, plugged in through the
  existing hook `bench.run_batch(teacher_belief=...)`. No existing source file changed.
- **What it ports.** The WM-0 v4 `opt` arm (`ChainBelief` with `occupancy_for_arm("opt")`), in torch and batched over
  environments (CPU or CUDA, float64):
  - state: cell × 8 headings, 0.5 m cells over the 40 m arena;
  - an exact null update with the pipeline's per-step p_detect (0.85);
  - heading-persistent transport, no corner cutting;
  - unknown = free: the only occupancy is the vehicle's own measured occluder map, the same map the native belief uses;
  - v_max geodesic gating after a loss, computed by an exact Bellman-Ford relaxation;
  - a 1 s look-ahead for the viewpoint score.
- **Protocol mapping.** As in the NMF adapter:
  - M1: prior at the first step;
  - M2: on RE_SEARCH entry, a track belief seeded at the last detection and advanced over every step since it;
  - no reseed on RE_SEARCH → SEARCH.
- **Inputs.** Pipeline step, occluder map, deployable track, modes, native `last_seen`. Never the GTView.

## Checks

| Check | Result |
| --- | --- |
| Unit tests `tests/test_vnext_opt_search_belief.py` | 16/16 PASS. Every negative check has a non-zero positive control: mass conservation, no mass into occupied cells, corner cutting, null update, seed formula, geodesic vs scipy, geodesic vs Euclidean gate, M1/M2 protocol, batched = single env, freeze/reset, OFF unchanged / ON consulted, GT-perturbation invariance, leaky provider caught, AST scan |
| Parity with WM-0 opt (5 fixed scenes, 2 % to 30 % occupancy, dt 0.25 s and 0.1 s) | max abs difference: prior 0, null 2.2e-19, predict 2.2e-19, set_track 2.8e-17, gate 5.6e-17, look-ahead 6.9e-18; geodesic within the limit 0; keep-set mismatches 0. The gate removed mass in 200 of 200 steps. Positive controls p_d 0.80, v_max 1.2 and corner cutting are detected (differences 2.5e-5 to 1.9e-2) |
| OFF reproduction (CPU, N = 8, 205 bars, seed 102, 300 steps, arm normal) vs native probe P1 (4df92164) | PASS. 53/53 trace arrays and 22/22 extra arrays byte-identical (4.1 M elements). RESULT equal; the summary is equal except `wall_s` |
| Code path vs today's cohort | All 29 hashed sources are byte-identical to 4df92164; the only new file is `opt_belief.py` |
| CUDA re-run of today's normal cells (seed 102) | 20 and 205 bars: 53/53 trace arrays byte-identical and outcomes equal. Only the recorded native-belief statistics differ, at float32 rounding (belief16 max 1.5e-5; q is a threshold and differs up to 0.54). Today's normal cells are therefore a valid reference |

## Cohort (CUDA, N = 64, today's layout; success and acquisition with Wilson 95 %)

| Bars | Seed | Arm | Success /64 | Acquired /64 | Acquired by 10 s | Median time to acquire (s) | SAFE_MISS | Crash | TARGET_COLLISION | Timeout | Search speed (m/s) / share < 0.1 m/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | 102 | normal (today, = re-run) | 39 [0.49, 0.72] | 49 [0.65, 0.85] | 33 | 5.0 | 2 | 0 | 0 | 23 | 0.75 / 0.20 |
| 20 | 102 | gt_search (oracle) | 59 [0.83, 0.97] | 64 [0.94, 1.00] | 45 | 6.4 | 1 | 0 | 0 | 4 | 0.87 / 0.17 |
| 20 | 102 | **opt_search** | 31 [0.37, 0.60] | 39 [0.49, 0.72] | 28 | 3.1 | 1 | 0 | 2 | 30 | 0.22 / 0.76 |
| 20 | 102 | opt_nola (A1, no look-ahead) | 31 [0.37, 0.60] | 41 [0.52, 0.75] | 28 | 3.6 | 2 | 0 | 2 | 29 | 0.25 / 0.73 |
| 20 | 103 | normal | 40 [0.50, 0.73] | 46 [0.60, 0.81] | 33 | 5.0 | 3 | 0 | 1 | 20 | 0.75 / 0.21 |
| 20 | 103 | **opt_search** | 33 [0.40, 0.63] | 38 [0.47, 0.71] | 27 | 3.9 | 1 | 0 | 0 | 30 | 0.19 / 0.80 |
| 20 | 103 | opt_nola (A1, no look-ahead) | 33 [0.40, 0.63] | 38 [0.47, 0.71] | 27 | 3.9 | 1 | 0 | 0 | 30 | 0.19 / 0.80 |
| 205 | 102 | normal (today, = re-run) | 28 [0.32, 0.56] | 46 [0.60, 0.81] | 29 | 6.1 | 3 | 1 | 0 | 32 | 0.68 / 0.24 |
| 205 | 102 | gt_search (oracle) | 42 [0.53, 0.76] | 64 [0.94, 1.00] | 42 | 6.9 | 1 | 1 | 0 | 20 | 0.60 / 0.36 |
| 205 | 102 | **opt_search** | 25 [0.28, 0.51] | 45 [0.58, 0.80] | 29 | 6.5 | 4 | 1 | 1 | 33 | 0.33 / 0.63 |
| 205 | 103 | normal (rerun after cap kill) | 25 [0.28, 0.51] | 44 [0.57, 0.79] | 30 | 6.1 | 3 | 0 | 1 | 35 | 0.66 / 0.29 |
| 205 | 103 | **opt_search** | 22 [0.24, 0.47] | 40 [0.50, 0.73] | 26 | 5.7 | 3 | 0 | 2 | 37 | 0.23 / 0.75 |

- **Gap share at seed 102,** (opt − normal) / (gt_search − normal) on success: 20 bars −0.40; 205 bars −0.21.
- **Per-episode at 20 bars, seed 102.** This is descriptive only; routes are coupled through the shared target RNG.
  - 7 normal successes became opt timeouts;
  - 0 episodes went the other way;
  - 1 normal success became a TARGET_COLLISION.
- **Post-acquisition funnel** (committed decomposition rule). Acquired → FINAL → hold started → success:
  - 20 bars s102: normal 49 → 47 → 41 → 39; opt 39 → 38 → 32 → 31.
  - 205 bars s102: normal 46 → 43 → 30 → 28; opt 45 → 41 → 28 → 25.
  - Never acquired (20 bars): normal 15 vs opt 23 (seed 102); 17 vs 26 (seed 103). The loss sits before acquisition.
- **TARGET_COLLISION.** opt 2 (20 bars s102), 1 (205 s102), 2 (205 s103); normal 1 (20 bars s103), 1 (205 s103).
  - All three opt cases at seed 102 are SEARCH-mode episodes in which the target was never acquired. The target
    closed on the drone (own closing speed 0).
  - So these are target-route contacts with a near-stationary searcher, not approach errors.

## Mechanism (descriptive)

- **The searcher barely moves under `opt`.** Mean horizontal speed in SEARCH / RE_SEARCH:
  - opt: 0.19–0.33 m/s; 63–80 % of search steps below 0.1 m/s;
  - normal: 0.66–0.75 m/s; 20–29 % below 0.1 m/s.
- **The belief is not less informative at the target.** Mean opt probability at the target's 1 m cell during search
  is 1.5–6.5× uniform, against 1.2–4.0× for the native belief in the same runs.
- **So the loss comes from how the teacher's viewpoint score uses this belief, not from a worse prediction.** A
  plausible reading: transport refills the cells just seen within the 1 s look-ahead, so turning in place keeps
  scoring as well as moving, and the "exhausted" fallback that drives the native searcher forward never triggers.
- **The A1 ablation `opt_nola`** removes only the look-ahead. It reads 31/64 success and 41 acquired at seed 102 and 33/38 at seed 103, with search speed 0.25 / 0.19 m/s. At seed 103 its per-episode outcomes equal opt_search's (one end time differs), although the trajectories differ. Hypothesis "the look-ahead causes the stall" rejected: without it the searcher still stands still 73-80 % of search steps. What in the chain belief makes the teacher's score prefer turning in place is NOT_TESTED.

## Limits

- DEV, one or two seeds per cell, unpaired rates (shared target-route RNG, 8dd1a889). No significance claim.
- Teacher only, with its declared privileges (GT map correction, GT target in confirmed OBSERVE / FINAL).
- Transfer choices are not calibrated:
  - 0.1 s steps replace WM-0's 0.25 s frames;
  - p_d is applied per step;
  - the own map is the persistent occluder map, which also holds moving-obstacle and untracked-target hits. In the
    opt arm, 3.4 % of 20-bar search steps had exactly zero probability at the target's cell (native 0 %). This
    hypothesis was NOT_TESTED.
- Seed 103 has no gt_search cell.
- The 205-bar seed-103 normal cell was killed by the whole-GPU memory cap while five GPU processes ran (7,675 > 7,444
  MiB). It is kept as an aborted attempt and was rerun (rerun205/normal_s103, rc 0; the A1 cell 20-bar seed-103 opt_nola was cap-killed the same way and rerun to rerun20/opt_nola_s103).
- Mechanism statements are descriptive, not causal.
