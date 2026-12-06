# DEV run plan: continuous L-vs-P reward contrast, 2026-12-07

Status: **PLANNED_NOT_RUN**, label DEV (D-2026-12-03-1). Machine record and exact seeds:
[`PLAN_REWARD_CONTRAST_2026-12-07.json`](PLAN_REWARD_CONTRAST_2026-12-07.json). Driver: `tools/vnext_reward_contrast.py`.
Written before any data of this unit. Launch only after the independent review and the user's go-ahead.
Design and CPU stage of the rewards: [`DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md`](DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md).

## Question and why this design

Does `potential_v1` (band_v1 overshoot boundary 0.40 m plus bounded PBRS, Phi in [0,3], gamma 0.99) train the
camera-only student better than the `legacy` reward? A8 could not answer this: four updates per round, a rejected
round restored the incumbent (no accumulated learning), and validation used 128 episodes per density at a ~3 %
base rate ([A8 stop](RESULT_SUCCESS_REPLAY_DENSE_A8_STOP_2026-12-07.md)). This plan trains continuously for 48
updates per arm with a matched control.

## Arms (identical except the reward)

| | L | P |
|---|---|---|
| reward | `legacy` | `potential_v1`, shaping_gamma 0.99 = PPO gamma (asserted) |
| initial actor | `run_T1/dagger_best.pth` sha256 `921e7fef…6710a` | same |
| critic | fresh, seed 87002 | same initial state (one saved initial state loaded into both) |
| PPO | actor lr 3e-5, critic lr 1e-4, gamma 0.99, lambda 0.95, clip 0.2, 4 epochs, KL 0.04 rollback, entropy 0, minibatch 2624 | same |
| actor mask | `actor_mask_overridden=True` | same |
| success replay | none | none |

`actor_mask_overridden` (new, default OFF): rows whose command the native D override replaced (`d_latch | d_scan |
d_enforced`) are excluded from the actor PPO loss, the actor advantage normalisation and the KL statistic; every
alive row stays in GAE and the critic loss. During the latch an external tracker replaces XY/yaw, so those sampled
actions had no effect, and potential_v1 concentrates shaping exactly there. A minibatch without actor rows takes no
actor Adam step. The pre-update behaviour-equality KL check still uses all rows.

## Schedule

- k = 0: one shared deterministic validation of the initial policy, then the entry-funnel JSON.
- For k = 1..48: collect 656 episodes x 600 steps with L, update L; then the same scene (seed 121000+k, bars from
  the fixed list in the JSON, uniform 165..205) and the same action seed (124000+k) with P, update P.
  Training is continuous: a KL rollback discards only that update; no incumbent is ever restored.
- Validation at k = 6, 12, ..., 48 for each arm: 256 episodes per density (170 and 205 bars, two 128-env cells,
  seeds 122001/122002), deterministic actions. Best-by-validation per arm is recorded separately (k = 0 included):
  admissible = CRASH <= 2 % and TARGET_COLLISION <= 2 % at both densities, then macro success, lower macro
  CRASH+TC, lower intervention share, earlier k.
- Final test once, after k = 48, on fresh seeds 123001 (170 bars) and 123002 (205 bars), 512 episodes per density
  (four 128-env cells each), deterministic, for initial, L_final, P_final, L_best, P_best (identical actors are
  evaluated once). Test results never feed selection.
- Recorded per validation/test: success, CRASH, TARGET_COLLISION, nonterminal contact episodes, admissible hold
  entry, success given entry, intervention share, SAFE_MISS. TensorBoard runs `L`, `P`, `host` under
  `~/motar_tmp/vnext_reward_contrast_20261207/tb/`: reward-term means, episode and discounted return, actor/critic
  loss, KL, rollback, actor/masked rows, training success/crash/TC/entry, validation per density, wall times.

## Stop rules

- Per arm: a training batch with CRASH >= ceil(0.10 n) or TARGET_COLLISION >= ceil(0.10 n) stops that arm before
  its update; the other arm continues. A stopped arm's final policy is its state before the stop batch.
- Unit: kernel fault count change, source change, watchdog breach (GPU 7900 MiB, RSS 15 GiB, available RAM 3 GiB,
  free disk 2 GB), 1800 s per batch (collection + update), 1200 s per scene preparation, whole launch
  `timeout -k 30 108000`. An interrupted run resumes from the last completed event with `--resume`
  (same plan bytes and source SHA enforced; partial outputs of the interrupted event are renamed aside).

## Decision rule (fixed now, descriptive DEV labels)

- **Primary:** final-test success macro over the two densities.
- **Contrast:** `P_PROMISING_DEV` if macro(P_final) - macro(L_final) >= +3 pp and P_final has CRASH <= 2 % and
  TC <= 2 % at each density; otherwise `NO_CLEAR_GAIN_DEV`.
- **Learning (control arm):** `L_PPO_LEARNS_DEV` if L_final beats initial on the pooled 1,024 paired test episodes
  (more L-only than initial-only successes) with exact two-sided McNemar p < 0.05; otherwise `NO_LEARNING_DEV`.
  Per-density McNemar is reported, not decisive.
- **Mechanism:** entry rate and success given entry per density; the k = 0 entry funnel (never entered, split by
  overlapping reasons at closest approach, versus entered then broken, reason at the first break).
- **Safety:** CRASH <= 2 %, TC <= 2 % per density for each reported policy.
- Best-checkpoint results, training curves and reward terms are reported, never used to upgrade a label.

## Resources, disk and duration

Same execution options as A8 (owned scene cache, CPU compaction 4096 rows, allocator fraction 0.82, chunked
search/critic/LOS, TF32 off), main process on cores 0-3,6-11, preparation 12-15, never 4/5. Free disk at writing
3.8 GB; guard 2 GB. To fit, training cells keep RESULT.json only (no per-step file), evaluation cells keep compact
telemetry, per-cell kernel logs keep only matching lines, non-validation-point PPO states are deleted once a newer
one exists, and consumed training scenes leave the cache (manifests kept). Heuristic forecast about 0.8 GB.
Duration from A8 timings (670 s per 656x600 batch incl. update, 141 s per 128-env evaluation cell): 96 batches
17.9 h + 17 validations x 4 cells 2.7 h + final test up to 40 cells 1.6 h, about 22 h; see the smoke receipt for
this driver's measured overheads.

## Limits

DEV, one training scene sequence and one seed pair; labels are descriptive. Reward efficacy is measured only with the
actor mask and the unchanged latched controller. 256 validation episodes per density select coarsely at a ~3 % base
rate. CUDA bitwise reproducibility and CUDA resume equality are not proven (CPU resume equality is unit-tested).
A positive label is not evidence for a judgement claim; that needs a preregistration and review.
