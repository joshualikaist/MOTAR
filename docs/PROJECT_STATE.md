# Project state

A short index of where MOTAR stands now. It is not a log; history lives in [`HISTORY.md`](HISTORY.md),
[`WORKLOG.md`](../WORKLOG.md) and the evidence folders. Established results and their limits live in
[`EVIDENCE.md`](EVIDENCE.md); what the project is lives in [`PROJECT.md`](../PROJECT.md). Every status
below names its record. Where this file and a record disagree, the record is right.

**Last verified:** 2026-12-08 KST, `vnext/dev`; GitHub `main` publication through `f5c56265` verified
on 2026-12-06 13:11:51 KST. Subsequent implementation/result commits remain local.
[watch_v1 PPO completed the user-capped 24 updates](evidence/vnext_2026-11-30/student_imitation/RESULT_WATCH_V1_K24_2026-12-08.md):
fixed validation success 205/512 (40.0%) to 320/512 (62.5%); independent PASS_WITH_LIMITS,
source unchanged/kernel0 to0. No learner remains; user pause after evaluation24 explains native INCOMPLETE_DEV.
The original 48-update fresh final test is NOT_RUN. At24, target contacts3.52%/3.91% exceed2% at both densities;
no safety-admissible best checkpoint. Latest full k24 state is preserved; k18 weights were rotated out.
Recent18 to24 gain is only1.17pp with contacts10 to19: diagnose near-target contacts before another training unit.
Original k5 audit abort is preserved; diagnostic-only child continuation and automatic12/18/24 assessments are
recorded in that result. Scratch-vs-student initialization remains NOT_TESTED. Usage is user-reported voluntarily
(D-2026-12-08-1). External continuation: `~/motar_tmp/vnext_watch_train_20261208/CONTINUATION.json`.
Historical research-line rows on 2026-12-04 (repository cleanup).
The historical-line snapshot below was verified 2026-11-28 on `main` (PUB-2026-11-28).
Newer state is at the bottom of [`WORKLOG.md`](../WORKLOG.md).

Current vNext fixed CPU target-route gate is **PASS**: all 448 episodes complete (224 per density),
with independent raw review PASS and no contacts, unsafe sweeps or stationary steps. This is a bounded
route result, not expert qualification. Original v1 FAIL/INCOMPLETE remains recorded unchanged.
Teacher remains NOT_QUALIFIED and C1′ PPO NOT_READY/NOT_RUN; its next gate is the user's decision. Read the
[transactional route result](evidence/vnext_2026-11-30/moving_repairs/TRANSACTION_RESULT_v2_2026-12-02.json).

Current student BC → eight DAgger iterations → S6 GPU DEV is complete: **STUDENT_DEV_FAIL** at both densities
under the fixed intervention/retention rule. The T0 information ablation is invalidated by a GT-provenance/confirmation
latch coupling; its zero success does not establish an irreducible privilege gap. OFF improves student success but
raises collisions, so no filter default changes follow. Evidence audit **LIMITED_VALIDITY**: missing internal kernel
after-counts are preserved, with enclosing launcher/journal corroboration. Read the
[student result and T0 diagnosis](evidence/vnext_2026-11-30/student_imitation/RESULT_STUDENT_IMITATION_2026-12-05.md).
The user-approved T0 confirmation/provenance repair removed the structural latch bug. Subsequent logging-only
hold diagnosis is complete (independent PASS_WITH_LIMITS): T0 FINAL87/88 → admissible entry20/8 → SUCCESS5/1
of128 episodes at20/205 bars. Most FINAL failures precede hold entry; speed_high accompanies20/23 and14/18
hold interruptions (overlapping predicates). Dense T0 has one CRASH and one TARGET_COLLISION. Native logging
OFF/ON equality holds; no controller or training change. Next decision: measured-acceleration response-lead A/B
(motar-5la.45), efficacy NOT_TESTED. Read the
[hold diagnosis](evidence/vnext_2026-11-30/student_imitation/RESULT_HOLD_DIAGNOSIS_2026-12-06.md).
User now authorizes a separate publish-first iterative PPO/success-replay DEV (D-2026-12-06-1, motar-5la.46),
[plan](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_2026-12-06.md). Publication is complete;
implementation CPU controls pass ([record](evidence/vnext_2026-11-30/student_imitation/CPU_SUCCESS_REPLAY_2026-12-06.json)).
The first128env GPU run was stopped early at the user’s request after one accepted A update; **USER_ABORTED / INCOMPLETE_DEV**, no comparison result.
Larger GPU batches and four CPU route workers are prepared under the
[capacity plan](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_CAPACITY_2026-12-06.md),
Capacity probes completed atN640 (sampledwholeGPUpeak89.7%); no current learning job.
The [656startup-only plan](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_PILOT656_2026-12-06.md)
is prepared, **completed**: both656env50steppilots acceptedPPO, wholeGPUpeaks91.2%/92.2%, kernel0→0.
[Result](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_PILOT656_2026-12-06.md).
Full A2 learning remains NOT_RUN. User now authorizes fresh
[dense A3 learning](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_DENSE_A3_2026-12-06.md):
train165–205 batchrandom, evaluate170/205, N656. First attempt **INCOMPLETE_DEV**: initial validation passed
(success4/128 and5/128); first training batch exceeded1,800s during CPU route preparation, zero completed updates.
[Dense result](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A3_2026-12-06.md).
The CPU-only diagnosis isolated repeated route replanning and segment/grid checks, with static-chunk stragglers.
The execution-only [dense A4 amendment](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_DENSE_A4_2026-12-06.md)
adds deterministic native computation, dynamic route tasks, exact prepared-scene reuse and separately bounded CPU/GPU stages.
A4 completed one accepted full656×600 PPOupdate (388187validrows/fourepochs) then stopped during the second collection:
wholeGPU7813MiB exceeded the fixed7800MiB cap, while allocated tensors were1793MiB and allocator reserved6916MiB.
[Result](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A4_2026-12-06.md): **INCOMPLETE_DEV**,
sourceexact/kernel0→0/allownedgroupsended. First checkpoint preserved; no post-update efficacy measurement.
The [A5 execution continuation](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_DENSE_A5_2026-12-06.md)
releases unusedGPUcache and restores firstaccepted optimizer/bank/RNG state to recollect the unfinished second cell.
A5 also stopped during secondcollection:7804MiB>7800MiB, zero newacceptedupdates.
[Result](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A5_2026-12-06.md).
[A6](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_DENSE_A6_2026-12-06.md) explicitlyboundsallocatorfraction/perframecachepressure; latestuseraccepts7804MiB, so newwholeGPUcap7900MiB.
Same24totalcells/threepairedrounds; baseline/originalBinitial and safety limits unchanged. Latest user permits8000MiB ceiling, selected7900MiB is within it.
A6r1/r2 both failed before a second update: device-index API error then search allocatorOOM.
[Result](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A6_2026-12-07.md).
[A7](evidence/vnext_2026-11-30/student_imitation/PLAN_SUCCESS_REPLAY_DENSE_A7_2026-12-07.md) reduced search/critic/LOS working memory and accepted the second full656×600 PPO update. Third collection finished, then CPU RSS15.198GiB>15GiB stopped before its update: [INCOMPLETE_DEV](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A7_2026-12-07.json). Two accepted updates are preserved; no fixed post-update efficacy result yet.
[A8](evidence/vnext_2026-11-30/student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A8_STOP_2026-12-07.md) stopped at the user's eighth-batch assessment:8accepted updates total, six new full656×600 updates completed underRSS15GiB; both four-batch candidates not promoted. Second validation success3/128 and4/128 versusinitial4/128 and5/128; no improvement established. Ninth partial collection excluded, owned learner ended/sourceexact/kernel0→0. **INCOMPLETE_DEV**, B/finaltests NOT_RUN; no automatic continuation. D-2026-12-07-1 requests reward/observability redesign; [entry/hold design](evidence/vnext_2026-11-30/student_imitation/DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md) implements default-OFF band/potential CPU candidates and diagnostic logging. GPU efficacy NOT_TESTED; Beads motar-5la.47 remains open for student predicate diagnosis and a new reviewed learning plan.
During any source freeze, live status is external at `~/motar_tmp/vnext_success_replay_20261206/CONTINUATION.json`.
Global PUBLIC_CPU remains FAIL and expert qualification is not passed. GPU DEV needs a written plan,
not per-run approval (D-2026-12-03-1); a next gate or new repair needs the user's decision.

## In one line

MOTAR is a simulation study of an aerial pursuer that tracks and closes in on a moving target among
dense vertical obstacles. The historical line uses RGB-D camera + LiDAR fusion and one frozen policy
(Policy F). From November 2026 a camera-only line trained policies for a real vehicle that carries no
LiDAR. Since 2026-11-30 the current line is MOTAR vNext: hidden-drone search and non-contact observation with
an explicit local 3D memory, camera and VIO only (D-2026-11-30-1).

## Research lines

| Line | Status | Record |
| --- | --- | --- |
| **MOTAR vNext (current, since 2026-11-30)** | Earlier STOP-HOLD failures retained; separate watch_v1 PPO fixed-validation success40.0% to62.5% at user stop24, target-contact safety gate not met. Next recommended step: contact diagnosis; original48 final NOT_RUN. Read the current paragraph above and [`WORKLOG.md`](../WORKLOG.md) | [design spec](plans/vnext_design_spec_2026-11-30.md), [`evidence/vnext_2026-11-30/`](evidence/vnext_2026-11-30/), family `vnext` in [`EXPERIMENTS.md`](EXPERIMENTS.md) |
| Sensor contract | RGB-D camera + LiDAR governs Policy F and the historical records; the real-vehicle line is camera-only by user decision (D-2026-11-04-3, D-2026-11-06-1) | [`SENSOR_CONTRACT.md`](SENSOR_CONTRACT.md), [`DECISIONS.md`](DECISIONS.md) |
| Camera-only line, simulation (previous line) | CAM-S3-E: S3-W crash 25.4 %, BAR_NOT_MET_POINT; W − S0 NO_IMPROVEMENT; pointer STRUCTURAL_NEXT; results review PASS_WITH_LIMITS | [`evidence/camonly_2026-11-04/cams3/`](evidence/camonly_2026-11-04/cams3/REVIEW_E_results_r1.md) |
| Camera-only line, vehicle runtime | RT-S3W: S3-W observation and action match the training-side functions on 7 analytic CPU scenes (built from the runtime's own configuration); review GO for a desk / hand-held shadow test only; no flight approved | [`evidence/camonly_2026-11-04/rt_s3w/`](evidence/camonly_2026-11-04/rt_s3w/REVIEW_r1.md) |
| Outdoor depth (hand-held, 2026-11-26) | Ground read as near obstacles depends strongly on the assumed camera height; sky false-near returns are a few percent of frame-bins | [`evidence/camonly_2026-11-04/outdoor_1126/`](evidence/camonly_2026-11-04/outdoor_1126/README.md) |
| Target-motion replication (historical) | REPLICATED, 7 seeds | [`../results/target_motion_replication_7seed/`](../results/target_motion_replication_7seed/README.md) |
| Classical baselines B1-R (historical) | Policy F above both reactive baselines; C1/C2 SUPERIOR | [`evidence/b1r_v1/`](evidence/b1r_v1/analysis_summary.json) |
| BOIA (historical RGB-D + LiDAR line) | Shadow-only; Q02-B and Q03 review FAIL / HOLD; G5 HOLD | [`research/boia-progress.md`](research/boia-progress.md) |
| Sensor-fusion corrections S-L1 | S-L1A/B/C/D v1 GO in their recorded scopes | [`evidence/s_l1c_v2_2026-10-18/`](evidence/s_l1c_v2_2026-10-18/QUALIFICATION.md) |
| KROC2027 study | H-A supported; H-A2/I_A and H-B inconclusive | [`evidence/mt_precision_review_2026-10-16/`](evidence/mt_precision_review_2026-10-16/README.md) |

All families, with what to read first and what compares, are in [`EXPERIMENTS.md`](EXPERIMENTS.md).

## Branch and phase

- **Branch:** research commits land on local `vnext/dev` (worktree `src/MOTAR-vnext`). `main` is the publishing
  branch and is updated only when the user asks (D-2026-12-02-10). GitHub `main` (`origin/main`) received the
  camera-only line in the 2026-11-28 merge of `camonly/s2b` and vNext up to `c445453c` on 2026-12-03; the local
  `main` branch is older. GitHub keeps `main` and `archive/*` tags only (user, 2026-11-26). The other
  research branches and worktrees were removed on 2026-12-04 ([cleanup record](cleanup/repo_cleanup_2026-12-04.md)).
- **Phase:** MOTAR vNext engineering and DEV runs (D-2026-11-30-1). The camera-only line stopped fine-tuning
  the S2b-FT → S3-W lineage after CAM-S3-E (STRUCTURAL_NEXT). GPU runs need no per-run approval
  (D-2026-12-03-1); a judgement run needs a committed, reviewed preregistration and a DEV run a run plan.
- **Vehicle:** OAK-D, VIO, PX4, Jetson Orin NX, about 1.1 kg (D-2026-11-08-1, D-2026-11-18-2). The S3-W
  bundle goes to a desk / hand-held shadow test; no autonomous flight is approved.

## Known problems and blockers

- **Current vNext follow-up:** T0 repair .41 and hold diagnosis .44 completed; response-lead A/B decision `motar-5la.45`, student filter diagnosis `motar-5la.42`, internal kernel observation `motar-5la.43`; original evidence is preserved; separate iterative PPO/success replay DEV .46 is user-approved, formal C1 remains unqualified.
- **Not flight-ready.** S3-W crashes in 25.4 % of simulated episodes; ground handling of outdoor depth and
  sky false-near returns are open; the target detector for an unmarked drone is not integrated.
- **Shadow-test checks open (RT-S3W review P3):** the top-band invalid share of the vehicle's depth must match
  training; Orin NX step time is not measured.
- **Review findings open before any CAM-S3-E rerun:** package review r2 P2-1 (output root must lie under the
  unit folder) and P3-1..8.
- **PUBLIC_CPU on `main` (2026-11-28):** 4,664 tests, 4 failures, 0 errors, all pre-existing: the CAM-S2a-E and
  CAM-K1-E receipt checks, the SITL S4R1 prereg command check, and the CAM-S3-E launch-allowlist guard (failing since
  RT-S3W `4f6b709`; Beads `motar-7zc`).
- **Host faults:** cpu4/5 machine-check history; check the kernel crash count before and after long runs.
- **No external backup.** Raw results are local only (BACKUP_DECLINED_BY_USER).

## Recent decisions

Full list with reasons: [`DECISIONS.md`](DECISIONS.md).

- **2026-12-03:** GPU runs no longer need a per-run user approval (D-2026-12-03-1).
- **2026-12-02:** `main` is published only on the user's request; the cron daily publish is off (D-2026-12-02-10).
- **2026-11-30:** MOTAR vNext starts as a new lineage on local `vnext/dev` (D-2026-11-30-1).
- **2026-11-28:** merge `camonly/s2b` into `main`, publish with README and site rewritten (unit PUB-2026-11-28).
- **2026-11-27:** S3-W trained without false-near measurement; CAM-S3-E evaluated under its amendment 1.
- **2026-11-26:** GitHub keeps `main` plus `archive/*` tags; no new branches.
- **2026-11-23:** the simulated target is the same quadrotor; capture = centre distance ≤ 1.0 m at
  closing speed ≤ 1.0 m/s.
- **2026-11-06:** the real vehicle has no LiDAR; camera-only lineage on the OAK-D.
- **2026-11-04:** new PPO training allowed again (D-2026-11-04-1); camera-only study opt-in (D-2026-11-04-3).

## Next priorities

Run `bd ready` for the live list. vNext: the `vnext` family *Status* in [`EXPERIMENTS.md`](EXPERIMENTS.md).
Open decisions for the previous camera-only line:

- the next structural design for the camera-only line;
- a measured outdoor depth-artefact model (CPU) and the vehicle-side shadow test results;
- the hold-k / delay-d evaluation probe (GPU, needs approval).

## Where things are

- **Commands, test profiles and run rules:** [`OPERATIONS.md`](OPERATIONS.md). The default check is
  `python -B tools/run_tests.py`.
- **Experiment families:** [`EXPERIMENTS.md`](EXPERIMENTS.md).
- **Plans:** [`plans/`](plans/). **Evidence:** [`evidence/`](evidence/). **Long-term direction:**
  [`ROADMAP.md`](ROADMAP.md).
- **Tasks:** Beads (`bd ready`, `bd show <id>`). The database is untracked and local, in the main
  checkout's `.beads/`.
