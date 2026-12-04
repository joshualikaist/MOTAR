# Breadcrumb trailing A/B at 205 bars (step 1) — 2026-12-04

DEV, descriptive, unpaired. Not a gate, not reviewed. Usage: USAGE_UNKNOWN.

- **Machine record:** `TRAIL_FOLLOW_AB_2026-12-04.json`, built by `make_record_tf.py`.
- **Unit folder** `~/motar_tmp/vnext_final_diag_20261204/`: run plan `RUN_PLAN_TF.md` (written before launch), the
  scripts, `tf.jsonl`, `SHA256SUMS_TF` and the raw `tf/` (30 MB).
- **Branch:** `vnext/final-diag`, source 6a66ca50, local only.
- **Approval:** the user approved the proposal in `UNK_DIAG_2026-12-04.md` ("진행", relayed by the coordinator).

## Change

`PrivilegedTeacherA(trail_follow=False)` / `TeacherConfig.trail_follow`, default off.

- **When it applies:** mode FINAL, target known, not latched, deployable track speed > 0.2 m/s, and estimated
  distance to the TRACK > 1.0 m.
- **Request:** track_v + 0.8 (p_ref − p_est), with the correction capped at 0.5 m/s.
- **Reference point:** p_ref is the deployable track position Δ ago. It comes from a teacher-side ring buffer
  (3 s at 0.1 s), with Δ = clamp((d_track − 0.57)/|track_v|, 0, 3 s).
- **Deployable inputs only, never GT,** so a student can learn it.
- **Unchanged:** within 1.0 m the GT-relative hold law and the latch apply as before; the filter, D and the rules are
  untouched.

## Checks

- **Unit test** (`test_vnext_teacher_breadcrumb.py`) covers:
  - a straight trail;
  - a curved trail, whose reference is the stored track position Δ ago, on the first leg;
  - the inactive cases (OBSERVE; d < 1 m), which reproduce the legacy request exactly;
  - GT inputs, which never move the reference.
- **Teacher, imitation and diag tests:** 44 OK.
- **Flag OFF** (CPU, N = 8, 300 steps): reproduces the native probe P1 in 75/75 arrays.
- **Flag ON smoke run:** the breadcrumb was active on 244 of 260 FINAL steps.

## Rule

Both arms and the controls use the current judgement rule of this branch:
- stop speed 0.30;
- contact reported;
- TARGET_COLLISION at 0.30 m.

D-2026-12-04-7 (SAFE_MISS needs range rate ≥ −0.05 m/s, vnext/dev e642bfda) is not applied to either.

## Runs

- **Test:** CUDA, N = 64, 205 bars, seeds 102 and 103, normal + gt_search, logging ON, compact.
- **Controls:** the UNK runs, which are byte-identical to the default.
- **Run conditions:** kernel fault count 0 → 0, every run rc 0. Launches were gated at ≤ 3 compute processes and
  ≤ 5.2 GB; at most 4 processes ran machine-wide.

## Results (64 per cell; success with Wilson 95 % CI)

Column key: blk/s = blocked FINAL steps per FINAL second; aborts = FINAL aborts per FINAL episode; closest = median
closest centre distance in FINAL; SM = SAFE_MISS; TC = TARGET_COLLISION.

| Seed / arm | Success, off → on | NOT_CLOSE | blk/s | Aborts | Closest | SM | Crash | TC / contact | Min clearance |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 102 normal | 28 [.32,.56] → 6 [.04,.19] | 13 → 31 | 2.26 → 3.27 | 1.00 → 2.26 | 0.58 → 1.22 m | 3 → 1 | 1 → 1 | 0/0 → 2/2 | 0.177 → 0.177 |
| 102 gt_search | 42 [.53,.76] → 14 [.14,.33] | 15 → 40 | 2.42 → 3.03 | 1.05 → 2.10 | 0.58 → 1.02 m | 1 → 2 | 1 → 1 | 0/0 → 3/3 | 0.177 → 0.177 |
| 103 normal | 25 [.28,.51] → 12 [.11,.30] | 12 → 24 | 2.42 → 2.70 | 0.78 → 1.88 | 0.58 → 1.10 m | 3 → 0 | 0 → 0 | 1/1 → 2/2 | 0.209 → 0.203 |
| 103 gt_search | 35 [.43,.66] → 20 [.21,.43] | 21 → 34 | 2.49 → 2.84 | 0.87 → 1.72 | 0.58 → 0.80 m | 4 → 1 | 0 → 0 | 1/1 → 3/3 | 0.184 → 0.222 |

**Pooled over both seeds (128 per cell):**

| Arm | Success, off | Success, on | NOT_CLOSE, off → on |
| --- | --- | --- | --- |
| normal | 53 [0.33, 0.50] | 18 [0.09, 0.21] | 25 → 55 |
| gt_search | 77 [0.52, 0.68] | 34 [0.20, 0.35] | 36 → 74 |

**Blocked-step classes with the breadcrumb on:**
- never-observed unknown rises to 34–39 % (from 23–27 %);
- real bars fall to 27–34 % (from 32–35 %).

## Verdict: NOT_SUPPORTED. The breadcrumb as designed is harmful.

**Mechanism (design flaw, found in the data).** The breadcrumb never lets the drone close the distance.
- Δ = (d − 0.57)/|v| puts p_ref about (d − 0.57) metres of path behind the target, which is roughly where the drone
  already is.
- So the correction is close to zero and the command just matches the track velocity.
- The median distance on breadcrumb steps is 3.0–3.1 m, against 0.76–1.18 m on the other FINAL steps.
- The breadcrumb was active on 77–82 % of FINAL steps.
- Holding about 3 m behind the target among the bars doubles the occlusion aborts.

**TARGET_COLLISION.** All 10 in the test arm, and the 2 in the controls, were caused by the target.
- The drone's own closing speed was about 0; the target's was 0.20–1.12 m/s.
- Most occurred in OBSERVE after an abort.
- Waiting on or near the target's route lets the target's route come back through the drone.

## Next (not run)

**A corrected variant** would use a fixed look-ahead, so p_ref sits near the target on its trail and the drone actually
closes along the path. Δ = L/|track_v|, with L ≈ 0.8 m, which is below the 1.0 m hand-over.

**Its precondition** is a check of where the target's route goes next. Today the route planner does not avoid our
drone, so sitting on its trail is collision-prone.

**Approval needed:** both changes are new designs and need user approval before any run.
