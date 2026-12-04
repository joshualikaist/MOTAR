# Teacher search cohort under the new judgement rules — 2026-12-04

DEV, descriptive. This is not qualification, not a gate and not independently reviewed. Usage: USAGE_UNKNOWN.
Machine record: `NEWRULE_COHORT_2026-12-04.json`. Run plan, probe plan, scripts and raw archives are in
`~/motar_tmp/vnext_newrule_cohort_20261204/`. They are bound in the JSON by SHA-256. The plan was written before launch;
amendment A1 was added before cells 3–8 launched.

## What was run

- **Teacher and source.** The canonical vNext teacher at vnext/dev **4df92164**, run from a detached worktree with
  PYTHONPATH set to that worktree. The runner fails closed unless every `motar_vnext` and `aerial_gym` module resolves
  inside the worktree.
- **Rules.** The new judgement rules are the code defaults of `outcome_reward.py` (D-2026-12-04-2/3/4). I verified
  them in the source, and the runner asserts them:
  - hold relative speed ≤ 0.30 m/s (was 0.15);
  - contact at ≤ 0.40 m is reported, not a failure;
  - TARGET_COLLISION at a centre distance ≤ 0.30 m;
  - a 0.30–0.40 m penalty (`k_close` 0.05; reward only).

  The teacher, planner and filter do not read `OutcomeConfig`, so the rules change judgement only, not behaviour.
- **Cells.** 205 and 20 bars × arms `normal`, `gt_search`, `speed2` and `cov` (the arm definitions of
  PLAN_SEARCH_IMPROVE_2026-12-03). Each cell is one **CUDA** run: N = 64, seed 102, 60 s episodes, observed-map R6,
  target keep-out 2.0 m, TF32 off. Kernel fault count 0 → 0. All 8 runs ended with exit code 0 and no cap breach;
  peak RSS 1.6 GiB.
- **Time.** 8 cells × 64 episodes took 20.9 min of wall time. The first two cells ran sequentially. The other six ran
  concurrently, at most 4 GPU processes, after the user asked for maximal GPU use (amendment A1).

## GPU timing probe (205 bars, seed 102, first 300 steps, recording on)

| Configuration | steps/s | env-steps/s | Peak whole-GPU memory |
| --- | --- | --- | --- |
| CPU, N = 8, one core | 0.99 | 7.9 | — |
| CUDA, N = 8 | 3.87 | 31.0 | 1,157 MiB |
| CUDA, N = 64 | 2.42 | 154.7 | 2,113 MiB |

Projection for one 64-episode arm at 205 bars: about 250 s on CUDA (N = 64) against 4,840 core-seconds on the CPU
(about 1,210 s on 4 workers). One sequential N = 64 run used the GPU at 30–77 % because a single Python core drives
the step loop. With four runs in parallel the GPU reached 100 % at about 6.2 GB.

I verified the stream and layout claims (`rng/RNG_CHECK.txt`):
- CUDA seed 102 scenes differ from CPU seed 102 scenes (bar_xy max |Δ| 39 m).
- CPU N = 64 envs 0–7 share bar_xy with CPU N = 8, but bar_r and target placement differ.
- CPU N = 8 reproduces the old cohort's scenes exactly. Over 300 steps it also reproduced the old `normal_s102` trace
  byte for byte, apart from the judgement fields.

**This cohort is therefore not episode-paired with the old CPU cohorts.** Those were 8 runs × N = 8, seeds 102–109,
under the old rules. Their numbers below are a descriptive reference only.

**Arm-vs-arm pairing is not verified either.** All arms share identical static scenes, but target routes diverge after
another env terminates, because the route target uses one shared RNG (see 8dd1a889). 47–62 of 64 routes were
identical up to each env's own end, and the first divergence came at steps 319–599. So arms are compared as unpaired
rates; no McNemar test.

## Outcomes, new rules (CUDA, N = 64, seed 102; Wilson 95 % intervals)

| Bars | Arm | Success | Acquired | SAFE_MISS | Obstacle crash | TARGET_COLLISION | Contact flag | Timeout | Old rules (CPU, other scenes): success / acquired |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 205 | normal | 28 [0.32, 0.56] | 46 | 3 | 1 | 0 | 0 | 32 | 21 / 52 (contact 2) |
| 205 | gt_search | 42 [0.53, 0.76] | 64 | 1 | 1 | 0 | 0 | 20 | 31 / 64 (crash 1) |
| 205 | speed2 | 25 [0.28, 0.51] | 51 | 2 | 1 | 0 | 0 | 36 | 25 / 52 (contact 1) |
| 205 | cov | 31 [0.37, 0.60] | 46 | 4 | 1 | 0 | 0 | 28 | 19 / 51 (contact 2) |
| 20 | normal | 39 [0.49, 0.72] | 49 | 2 | 0 | 0 | 0 | 23 | 43 / 46 |
| 20 | gt_search | 59 [0.83, 0.97] | 64 | 1 | 0 | 0 | 0 | 4 | 62 / 64 |
| 20 | speed2 | 37 [0.46, 0.69] | 51 | 1 | 0 | 0 | 0 | 26 | 44 / 48 |
| 20 | cov | 38 [0.47, 0.71] | 48 | 3 | 0 | 0 | 0 | 23 | 42 / 48 |

- **Collisions with the target and contacts.** No episode had a contact (≤ 0.40 m) or a TARGET_COLLISION. The minimum
  centre distance per cell was 0.46–0.53 m.
- **Obstacle crashes.** The four 205-bar crashes are one scene, env 10, seen in all four arms: acquired at 4.3 s,
  crashed at 22.3 s in RE_SEARCH, clearance 0.177 m.
- **SAFE_MISS.** SAFE_MISS stops at 0.70–0.85 m now complete, in 1–4 episodes per cell; the old cohorts had none. This
  is consistent with the looser speed limit, but not tested as its cause.
- **Comparison with the old numbers.** These are different scenes, and one seed per cell, so the differences from the
  old column are not rule effects. The CPU probe gives a single-run illustration of the rule effect itself: one old
  timeout became a success when the hold completed under 0.30 m/s, and one old CONTACT continued 0.2 s to a
  TARGET_COLLISION.

## Post-acquisition decomposition (committed rule PLAN_POST_ACQUISITION_2026-12-04, speed precondition 0.30 m/s)

| Bars / arm | Acquired → FINAL → hold started → success | Post-acquisition failures | FINAL_NO_HOLD / NOT_CLOSE | Hold broken (reason) | Track lost | Other |
| --- | --- | --- | --- | --- | --- | --- |
| 205 normal | 46 → 43 → 30 → 28 | 18 | 13 | 2 (LATCH 1, timeout during hold 1) | 2 | crash 1 |
| 205 gt_search | 64 → 60 → 45 → 42 | 22 | 15 | 3 (LATCH 2, timeout 1) | 2 | crash 1, approach blocked 1 |
| 205 speed2 | 51 → 45 → 28 → 25 | 23 | 17 | 3 (LATCH 1, timeout 2) | 2 | crash 1 |
| 205 cov | 46 → 44 → 32 → 31 | 15 | 12 | 1 (LATCH 1) | 1 | crash 1 |
| 20 normal | 49 → 47 → 41 → 39 | 9 | 6 | 2 (LATCH 1, timeout 1) | 1 | — |
| 20 gt_search | 64 → 64 → 63 → 59 | 5 | 1 | 4 (LATCH 2, SPEED 1, timeout 1) | 0 | — |
| 20 speed2 | 51 → 49 → 39 → 37 | 9 | 6 | 2 (LATCH 1, timeout 1) | 1 | — |
| 20 cov | 48 → 47 → 40 → 38 | 9 | 6 | 2 (LATCH 1, timeout 1) | 1 | — |

SAFE_MISS episodes count as post-acquisition failures here and fall into the labels above.

- **Hold breaks by relative speed have almost disappeared.** Under the old rules this was the second label at 205 bars
  (normal 7 of 28). It is now 1 episode in all 512.
- **Started holds mostly complete.** At 205 normal, 28 of 30 holds ended in success; under the old rules it was 21 of
  30.

## Remaining bottleneck

- **20 bars: search and acquisition.**
  - The normal arm failed in 25 episodes. 15 of them never acquired the target, and only 6 failed in FINAL (NOT_CLOSE).
  - With the oracle search belief (`gt_search`), success reaches 59/64.
  - `speed2` and `cov` do not raise acquisition (48–51 vs 49).
- **205 bars: two bottlenecks of about equal size.**
  - Search: 18 normal episodes never acquired the target. `gt_search` acquires 64/64 and adds about 14 successes.
  - FINAL approach: FINAL is entered, but the drone never comes within 0.60 m with a detection (NOT_CLOSE). This is
    13 of the 18 post-acquisition failures in normal and 14 of the 20 `gt_search` timeouts, so a perfect search
    leaves this one in place.
  - Hold breaks (relative speed) and contacts are no longer a measurable share.

## Limits

- DEV only: one seed per cell, one CUDA run each. CUDA run-to-run determinism was NOT_TESTED.
- No pairing: neither with the old cohorts nor between arms at the route level.
- Teacher only: it uses the true target state in OBSERVE/FINAL; the deployable student was not measured.
- Labels are rule-based descriptions of logged fields, not causal proof.
- Wall times are not comparable across the concurrent cells.
- Execution notes:
  - The first concurrent scheduler counted wrapper processes as runners and launched one cell. It was replaced by a
    corrected copy; no running cell was touched, and both events are logged.
  - The PLAN.md hash in each cell's PLAN.json differs by launch time: before A1, after A1, and after the scheduler
    note.
