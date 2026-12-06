# Pre-data amendment A1 to the L-vs-P reward contrast plan, 2026-12-07

Amends [`PLAN_REWARD_CONTRAST_2026-12-07.md`](PLAN_REWARD_CONTRAST_2026-12-07.md) before any full-run data. The
original plan files are not edited. The machine record
[`PLAN_REWARD_CONTRAST_A1_2026-12-07.json`](PLAN_REWARD_CONTRAST_A1_2026-12-07.json) binds the plan JSON by sha256.
The driver merges its decision fields at load and binds both file hashes in `STATE.json`, so a resume needs both
files unchanged. Reason: pre-launch review finding P2-1
([review](REVIEW_REWARD_CONTRAST_PRELAUNCH_2026-12-07.md), Opus 5.5, PASS_WITH_FINDINGS, no P1).

## What changes

- **Contrast label:** `P_PROMISING_DEV` if macro(P_final) − macro(L_final) ≥ +3 pp, and at each density
  P's CRASH rate ≤ L's + 1 pp and P's TARGET_COLLISION rate ≤ L's + 1 pp, on the paired final test.
  Otherwise the label is `NO_CLEAR_GAIN_DEV`. The rule now compares P with L.
- **Absolute safety:** a separate label per policy. `SAFETY_OK` means CRASH ≤ 2 % and TC ≤ 2 % at each density;
  otherwise `SAFETY_ABOVE_2PCT`. It is reported, but it is no longer a condition of the contrast label.
- **Best-by-validation:** a checkpoint is admissible if, at each density, CRASH ≤ max(2 %, initial k=0 rate + 1 pp),
  and TC likewise. The ordering is unchanged. When the best is k=0 it is recorded as `INITIAL_SELECTED`. When no
  checkpoint is admissible it is recorded as `NO_ADMISSIBLE_CHECKPOINT`, and the initial policy is evaluated in
  its place.
- **Unchanged:** the learning label (pooled exact McNemar p < 0.05, L_final vs initial), and the arms, seeds,
  budget, schedule, stop rules and resources.

## Limits added

- With the same initial student, A8 measured TARGET_COLLISION at about 1.5–3 %: training 8–15/656, and up to
  4/128 at 205 bars in validation. An absolute 2 % cap therefore does not discriminate between policies.
- **Power.** At a ~2–3 % success base rate, the learning label needs roughly 15 vs 5 discordant pairs to reach
  p < 0.05 (about +1 pp net over 1,024 episodes). The +3 pp contrast is a single training-seed point estimate,
  with no interval for seed-to-seed variance.
- P differs from L by the band_v1 overshoot boundary (0.60 → 0.40 m, which changes the objective) as well as by
  PBRS. A P effect cannot be attributed to shaping alone, because there is no band_v1-only arm.
- Review notes kept for the results review:
  - The masked KL ignores drift on overridden rows; the full-row KL is now logged.
  - The logged actor_loss is diluted by minibatches that have no actor rows.
  - TensorBoard scalars are written twice when an event reruns after a resume.
  - Prefetch runs only during P's collection, so per-arm wall times cannot be compared.
  - P's critic must also learn −Phi_prev; this is part of the reward treatment, not a separate confound.

## Code hardening in the same commit

- **P3-3:** a fail-closed L/P pairing check per k (scene digest and step-0 observation digest; the
  whole-episode observation digest at k = 1).
- **P3-4:** an assertion that PPOUpdate's GAE gamma and lambda equal the plan.
- **P3-5:** the full-row final KL is logged.
- **P3-7:** explicit best-fallback labels.
- **P3-9:** SIGTERM now writes `LAUNCH_xx_ABORT.json` and updates the status file; `STATE.json` remains authoritative.
