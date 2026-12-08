# Decisions

Important architecture, experiment and process decisions, with their reasons. Each entry gives:
- the date and the decision;
- the alternatives;
- the reason, the impact and the reversal condition;
- the sources.

A decision that replaces an earlier one marks the earlier one **superseded** and keeps it. Nothing is
deleted. Routine choices are not recorded here; they live in the [`WORKLOG.md`](../WORKLOG.md) entries
and the Beads issues.

This file was seeded on 2026-10-19 from existing records. Each entry cites where the decision was
first recorded, and that source stays authoritative.

## Index

All decisions in date order. The entries below come in two blocks: first 2026-10-19 back to 2026-10-14 (newest
first), then, after *Earlier decisions*, oldest first from 2026-10-19 on. **The newest decision is at the bottom of
this file.** *Superseded or amended* lists only what a later entry states explicitly; the entry text is
authoritative. Add a row when you add a decision.

| Decision | Title | Superseded or amended |
| --- | --- | --- |
| D-2026-10-14-0 | KROC2027 plan v2: Policy F only, no new PPO | superseded by D-2026-11-04-1 |
| D-2026-10-16-0 | The E1/E2 collision cause is TF32 in `torch.cdist`; `direct_l2_v1` is adopted |  |
| D-2026-10-17-0 | The 30 GPU-h budget is lifted |  |
| D-2026-10-17-1 | Git traceability protocol |  |
| D-2026-10-18-0 | The sensor contract is RGB-D camera + LiDAR fusion | stands for Policy F and its records; camera-only exceptions D-2026-11-04-3, D-2026-11-06-1; vNext is camera + VIO (D-2026-11-30-1) |
| D-2026-10-18-1 | The environment is LIMITED_VALIDITY; correction lineage order is fixed |  |
| D-2026-10-18-2 | S-L1 accepted; C-v2 scoped GO |  |
| D-2026-10-18-3 | H-R3 P01 is exploratory only |  |
| D-2026-10-18-4 | H-R3 P02 integrity failure: confirmation NO-GO and HOLD |  |
| D-2026-10-19-0 | H-R3 P03-Q01: GO for qualification only |  |
| D-2026-10-19-1 | External backup declined (BACKUP_DECLINED_BY_USER) | partly superseded: WIP/stash clause by D-2026-10-31-0 |
| D-2026-10-19-2 | Beads for TODOs, Claude-Mem for reference memory |  |
| D-2026-10-19-3 | Occlusion-algorithm v1: G1-R and G4 (CPU-only U1–U7) approved | partly superseded: WIP/stash clause by D-2026-10-31-0 |
| D-2026-10-21-0 | G4-R4 controlled Git state and independent nominal safety | partly superseded: WIP/stash clause by D-2026-10-31-0 |
| D-2026-10-31-0 | Cleanup bans removed from AGENTS.md and the traceability protocol |  |
| D-2026-10-31-1 | Experiment records are connected by an index, not reduced by deletion |  |
| D-2026-11-04-1 | New PPO training allowed again; GPU runs approved for control gain randomization | partly superseded: per-run GPU approval by D-2026-12-03-1 |
| D-2026-11-04-3 | Camera-only comparison study: LiDAR may be removed in an opt-in research condition |  |
| D-2026-11-05-1 | Concurrent CPU work alongside GPU runs: a definition replaces the blanket ban |  |
| D-2026-11-05-2 | Dev08 skip/late tolerance fixed at 0.15 s |  |
| D-2026-11-05-3 | Complete dev08 through main measurement in a new five-hour session |  |
| D-2026-11-05-SESSION | All-agent five-hour closeout and account-neutral handoff | superseded by the usage-based closeout rule of 2026-11-11 (then in AGENTS.md), itself replaced by D-2026-12-08-1 (no usage checks; AGENTS.md, *Session continuation and handoff*) |
| D-2026-11-06-0 | Diagnose existing failures and repair formal-validation preparation |  |
| D-2026-11-06-1 | Real vehicle without LiDAR: camera-only lineage on the OAK-D Pro, FOV-keeping reward | partly superseded: "about 0.5 kg" by D-2026-11-08-1 |
| D-2026-11-08-1 | The real vehicle: 1.1 kg, 5-inch props, T-Motor Velox 2550KV (replaces "about 0.5 kg") | partly superseded: wheelbase by D-2026-11-18-1 |
| D-2026-11-13-1 | Camera-only real system for outdoor flight; sky fix required, no GO while obstacles may be missed | partly superseded for vNext by D-2026-11-30-1 |
| D-2026-11-15-1 | Stop synthetic patching of the outdoor profile; next are real OAK-D Pro recordings |  |
| D-2026-11-18-1 | Real-system facts from the TA: VIO instead of GNSS, Orin NX, PX4 1.14, forest site | partly superseded: open items by D-2026-11-18-2, camera-sensor guess by D-2026-11-23-2 |
| D-2026-11-18-2 | Follow-up facts from the user: the VIO shares the OAK-D, no earlier logs, target is another drone |  |
| D-2026-11-23-1 | Camera-only policy from scratch (CAM-S1); the flight of 2026-11-24 is manual with recording | partly superseded: simulated object by D-2026-11-23-3 |
| D-2026-11-23-2 | Stop CAM-S1 run 1; retrain only after the full vehicle information |  |
| D-2026-11-23-3 | CAM-S2a tonight; simulated target is the same quadrotor; capture rule; runtime on ROS 1 |  |
| D-2026-11-29-1 | Daily automatic publish to GitHub main; field-data package public | partly superseded: cron publish switched off by D-2026-12-02-10 |
| D-2026-11-30-1 | MOTAR vNext lineage: hidden-drone search and non-contact observation, local branch, Gazebo stack | partly superseded: 0.5 m terminal radius by D-2026-11-30-2; scripted-or-hovering target by D-2026-12-01-5 (moving target); contact as a failure by D-2026-12-04-2/-3 (failure only at ≤ 0.30 m); GPU preregistration clause by D-2026-12-01-4 (judgement runs only) and D-2026-12-03-1 |
| D-2026-11-30-2 | vNext final approach: stop within 0.7 m centre distance, keep more than 0.3 m | amended: minimum distance 0.40 m by D-2026-11-30-3; 2.0 s hold to 1 s by D-2026-12-02-2; hold speed 0.15 to 0.30 m/s by D-2026-12-04-2 |
| D-2026-11-30-3 | vNext final approach: minimum centre distance 0.4 m (amends D-2026-11-30-2) | amended: 2.0 s hold to 1 s by D-2026-12-02-2; contact no longer a failure by D-2026-12-04-2, collision failure at 0.30 m by D-2026-12-04-3 |
| D-2026-11-30-4 | vNext stop target 0.60 m; a miss is a miss of the target drone only | stop target and SAFE_MISS not part of watch_v1 (D-2026-12-07-2); latch OFF in watch_v1 runs (D-2026-12-07-3) |
| D-2026-11-30-5 | Correction: the vehicle runs PX4 v1.17.0, not v1.18.0 |  |
| D-2026-11-30-6 | vNext yaw-rate cap 90 deg/s (correction of 60) |  |
| D-2026-11-30-7 | vNext STOP-HOLD latch; the target must be visible (no "0.6 m through a wall") | latch OFF in watch_v1 runs by D-2026-12-07-3; code default stays ON |
| D-2026-12-01-1 | WITHDRAWN (not a user decision): vNext filter v2 (R6) free sphere 0.20 m, with a start-up scan | withdrawn; replaced by D-2026-12-01-2 |
| D-2026-12-01-2 | vNext filter v2 (R6) free sphere 0.20 m, with a start-up scan (approved) |  |
| D-2026-12-01-3 | vNext GPU runs approved: B0 smoke and the Isaac reward-ordering check; map size M-c |  |
| D-2026-12-01-4 | Two classes of experiment: preregistration only for judgement runs; development runs need approval only | partly superseded: per-run GPU approval by D-2026-12-03-1 |
| D-2026-12-01-5 | vNext target is a MOVING drone (1.0–1.5 m/s, GT-planned collision-free flight); our max speed 2.0 m/s; the static-target design is withdrawn | amended: "Contact (≤ 0.40 m) … failures" by D-2026-12-04-2 and D-2026-12-04-3 |
| D-2026-12-02-1 | The world model includes imitation: real-drone motion imitation (ETH ds5) and expert-flight imitation (teacher-student) |  |
| D-2026-12-02-2 | Central claim W, C1′ (expert imitation → PPO), 1 s success hold, items to add before C1′ (from the gap audit) | amended for new runs: success item by D-2026-12-07-2 (watch_v1); target-contact item by D-2026-12-04-3/-4 (TARGET_COLLISION ≤ 0.30 m) and D-2026-12-09-1 (CRASH + TARGET_COLLISION ≤ 10 %); gateway item carried out by D-2026-12-09-2; moving obstacles removed by D-2026-12-09-4 |
| D-2026-12-02-3 | Target appearance motion: virtual (kinematic) target with computed tilt and about 5° wobble |  |
| D-2026-12-02-4 | Claim framing: self-built map in an unknown environment; how unknown space enters the target belief; no prior on obstacle density or its uniformity |  |
| D-2026-12-02-5 | Target motion limits: turn rate ≤ 45 °/s, total acceleration ≤ 1.0 m/s² including corners, visible tilt ≈ acceleration tilt + 5° wobble |  |
| D-2026-12-02-6 | World-model focus moves from occupancy prediction to hidden-target motion prediction (after WM-0) |  |
| D-2026-12-02-7 | Main method: a hybrid structured–learned network for hidden-target motion (goal-conditioned neural motion filter) |  |
| D-2026-12-02-8 | Publish vNext to main manually; keep the existing cron configuration | partly superseded: "cron unchanged" by D-2026-12-02-10 |
| D-2026-12-02-9 | Retain the target velocity-heading rate cap at45 degrees/s |  |
| D-2026-12-02-10 | Publication only on the user's request; the cron daily publish is switched off |  |
| D-2026-12-03-1 | GPU runs no longer need a per-run user approval |  |
| D-2026-12-04-1 | Target generator v5 = WM-0 v4 + H1 data repair, scope-limited acceptance; H11 becomes a disclosed limit |  |
| D-2026-12-04-2 | vNext success hold uses relative speed ≤ 0.3 m/s; contact is reported, not a failure; target flies smooth pre-planned routes; v5 adopted for the NMF | amended by D-2026-12-04-3; relative-speed hold not used by new runs (D-2026-12-07-2) |
| D-2026-12-04-3 | Vehicle–target collision fails at centre distance ≤ 0.30 m (replaced by the measured vehicle size) |  |
| D-2026-12-04-4 | Hold restart on contact, target-collision gate ≤ 2 %, −15 collision reward, small penalty inside 0.40 m | partly superseded: the 2 % gate value by D-2026-12-08-3 (TARGET_COLLISION ≤ 10 %), read as CRASH + TARGET_COLLISION ≤ 10 % for new plans (D-2026-12-09-1); item 1 (hold restart) applies to the follow rule only (D-2026-12-07-2) |
| D-2026-12-04-5 | Repository cleanup 2026-12-04: guide documents follow the vNext line, indexes, WORKLOG frozen by month; B1-R kept |  |
| D-2026-12-04-6 | All training runs on the GPU; evaluation may run on the CPU; the vNext bench/teacher gets a GPU-batched path | amended the same day: evaluation also defaults to the GPU (note below) |
| D-2026-12-04-7 | SAFE_MISS does not end an episode while the drone is still closing on the target | not applicable to watch_v1 (no SAFE_MISS, D-2026-12-07-2) |
| D-2026-12-05-1 | GPU port adopted for training despite Level B LIMITED; breadcrumb variant deferred |  |
| D-2026-12-05-2 | Safety-filter fixes (a)+(b) merged opt-in; teacher default only after a preregistered confirmatory A/B | outcome: confirmatory A/B CONFIRMED; teacher default ON in `6fd6afe2` |
| D-2026-12-06-1 | Publish iterative-success-replay plan, then run separate student PPO DEV | usage clause superseded by D-2026-12-08-1 (no usage checks); ended by D-2026-12-07-1 |
| D-2026-12-07-1 | Stop after eighth-batch assessment; redesign reward before further learning | carried out by D-2026-12-07-2 (watch_v1 and a simplified reward) |
| D-2026-12-07-2 | New vNext success rule watch_v1 (GT, whole target body in frame, 0.40–0.80 m, cumulative 1 s; no relative-speed rule) and a simplified reward; old STOP-HOLD line stopped; latch use decided after evaluation | amends D-2026-12-04-2 and D-2026-12-02-2 for new runs; latch question closed by D-2026-12-07-3 |
| D-2026-12-07-3 | STOP-HOLD latch OFF for watch_v1 training (`PlannerConfig.stop_hold_latch=False`); global default unchanged | completes the latch question left open by D-2026-12-07-2 |
| D-2026-12-08-1 | User reports allowance voluntarily; proceed with watch_v1 training |  |
| D-2026-12-08-2 | Publish vnext/dev to main; add a search reward and run one simple DEV experiment |  |
| D-2026-12-08-3 | TARGET_COLLISION bar raised from 2 % to 10 %, the hard last line; obstacle bars unchanged | supersedes the 2 % value of D-2026-12-04-4 item 2; reading corrected by D-2026-12-09-1 (CRASH + TARGET_COLLISION ≤ 10 %) |
| D-2026-12-09-1 | Collision bar: obstacle and target collisions together ≤ 10 %, classified by what was hit | corrects the recorded reading of D-2026-12-08-3 |
| D-2026-12-09-2 | Real-vehicle gateway horizontal clamp 2.0 m/s, matching training |  |
| D-2026-12-09-3 | Faster DEV-run process, short session start, aligned rule wording |  |
| D-2026-12-09-4 | Training environment: fixed bars + density only; the two moving obstacles are removed |  |

## D-2026-10-19-2 — Beads for TODOs, Claude-Mem for reference memory

- **Decision:** Beads (`bd`) is the only tracker for actionable work: status, priority, dependencies
  and blockers. Claude-Mem is searchable memory of past sessions, and it never outranks code, tests
  or records.
  - Long-term direction lives in [`ROADMAP.md`](ROADMAP.md) and the current state in
    [`PROJECT_STATE.md`](PROJECT_STATE.md).
  - `WORKLOG.md` stays the append-only research log.
- **Alternatives:** Markdown TODO lists; the evidence folders' `NEXT_*.md` files as the only plan.
- **Reason:** one source of truth for open work, queryable by any session.
- **Impact:**
  - Open items were migrated as issues `motar-*`.
  - `NEXT_*.md` files remain records of what was planned at the time; they are not live TODO lists.
- **Reversal:** a user decision.
- **Sources:** the user's 2026-10-19 setup instruction; [`OPERATIONS.md`](OPERATIONS.md) §Task tracking.

## D-2026-10-19-1 — External backup declined (BACKUP_DECLINED_BY_USER)

- **Decision:** no external raw backup, Git bundle or transfer to another machine. Raw data stays in
  the local layout.
- **Alternatives:** an external SSD, a server or Git bundles. The user has no such destination.
- **Reason:** the user's decision.
- **Impact:**
  - Backups are not proposed again and are not used as a precondition for Git cleanup.
  - **This does not authorise deleting anything.** Raw data, checkpoints, Policy F, the WIP and stash,
    and the symlinks are all preserved. (WIP/stash clause superseded by D-2026-10-31-0.)
- **Reversal:** the user names a destination.
- **Sources:** the user's 2026-10-19 instruction. It supersedes the "external backup NOT_ESTABLISHED,
  destination pending" notes in WORKLOG and in
  [`evidence/mt_precision_review_2026-10-16/README.md`](evidence/mt_precision_review_2026-10-16/README.md).

## D-2026-10-19-0 — H-R3 P03-Q01: GO for qualification only

- **Decision:** the mechanics qualify. Pure-viewpoint attribution is INCONCLUSIVE, and no automatic
  pilot follows.
- **Reason:** B3−B2/B4/B5 imbalance exceeded the margin.
- **Impact:** the user must choose the estimand next (`motar-6nn.1`).
- **Source:** [`evidence/h_r3_p03_preparation_2026-10-19/REPORT.md`](evidence/h_r3_p03_preparation_2026-10-19/REPORT.md).

## D-2026-10-18-4 — H-R3 P02 integrity failure: confirmation NO-GO and HOLD

- **Source:** [`evidence/h_r3_p02_2026-10-18/decision.json`](evidence/h_r3_p02_2026-10-18/decision.json).

## D-2026-10-18-3 — H-R3 P01 is exploratory only

- **Decision:** stop before any confirmatory run. The independent review returned
  ACCEPT_WITH_CORRECTIONS.
- **Source:** [`evidence/h_r3_pilot_2026-10-18/REVIEW.md`](evidence/h_r3_pilot_2026-10-18/REVIEW.md).

## D-2026-10-18-2 — S-L1 accepted; C-v2 scoped GO

- **Decision:**
  - S-L1A/B/C/D v1 are accepted.
  - C-v2 gets a GO limited to its preregistered scope.
  - D stays disabled on C-v2.
- **Sources:** [`SENSOR_CONTRACT.md`](SENSOR_CONTRACT.md);
  [`evidence/s_l1c_v2_2026-10-18/QUALIFICATION.md`](evidence/s_l1c_v2_2026-10-18/QUALIFICATION.md).

## D-2026-10-18-1 — The environment is LIMITED_VALIDITY; correction lineage order is fixed

- **Order:** E-L0 → S-L1 → P-L1 → G-L1.
- **Source:** [`evidence/eq1d_qualification_2026-10-18/REPORT.md`](evidence/eq1d_qualification_2026-10-18/REPORT.md).

## D-2026-10-18-0 — The sensor contract is RGB-D camera + LiDAR fusion

- **Impact:** camera-only and LiDAR-free goals are **superseded** (withdrawn). Where an older note
  proposes a LiDAR-free camera lineage, this decision wins: for example §5 of
  [`evidence/eq1d_qualification_2026-10-18/LINEAGE_DIFFS.md`](evidence/eq1d_qualification_2026-10-18/LINEAGE_DIFFS.md).
- **Also:** H-R1/H-R2/H-R3 are PROVISIONAL and not preregistered.
- **Sources:** [`SENSOR_CONTRACT.md`](SENSOR_CONTRACT.md);
  [`plans/sensor_contract_amendment_2026-10-18.md`](plans/sensor_contract_amendment_2026-10-18.md).

## D-2026-10-17-1 — Git traceability protocol

- **Decision:** verified work is committed locally. Push and merge each need separate approval.
- **Source:** [`research_git_traceability_protocol.md`](research_git_traceability_protocol.md).

## D-2026-10-17-0 — The 30 GPU-h budget is lifted

- **Decision:** design is driven by measurement quality. This **supersedes** the budget cap in the
  2026-10-14 plan.
- **Source:** WORKLOG, 2026-10-17 entries.

## D-2026-10-16-0 — The E1/E2 collision cause is TF32 in `torch.cdist`; `direct_l2_v1` is adopted

- **Impact:** historical moving cells are TF32-exposed. Qualifying the public claims is tracked as
  `motar-lp5.3`.
- **Sources:** [`plans/kroc2027_moving_target_cause_plan.md`](plans/kroc2027_moving_target_cause_plan.md);
  [`audits/moving_target_tf32_readonly_2026-10-16.md`](audits/moving_target_tf32_readonly_2026-10-16.md).

## D-2026-10-14-0 — KROC2027 plan v2: Policy F only, no new PPO

- **Superseded on 2026-11-04** by [D-2026-11-04-1](#d-2026-11-04-1--new-ppo-training-allowed-again-gpu-runs-approved-for-control-gain-randomization):
  new PPO training is allowed again. The text below is kept as recorded.
- **Decision:** Policy F (ep25000 riskcap) is the only policy, with no new PPO training. The capture
  metric `capture_0p5m` is primary.
- **Source:** the temporary KROC2027 Phase 1 exception, formerly in [`AGENTS.md`](../AGENTS.md)
  (added in `01c5b19`). It expired at the 2026-10-28 freeze and was removed on 2026-10-31; its text
  is in `git show 5f5a768:AGENTS.md`.

## Earlier decisions

Decisions before October 2026 are recorded in:
- [`HISTORY.md`](HISTORY.md);
- [`discipline_review_2026-08-22.md`](discipline_review_2026-08-22.md) (standing prohibitions);
- [`cleanup/cleanup_record_2026-09-24.md`](cleanup/cleanup_record_2026-09-24.md).

## D-2026-10-19-3 — Occlusion-algorithm v1: G1-R and G4 (CPU-only U1–U7) approved

- **Authority:** user instruction 2026-10-19 (original-PDF G1-R and CPU-only G4 attachment).
- **Approved:** original 25+4 papers, preserved v1/v2 manifests and factual reading corrections;
  then CPU-only opt-in U1–U7, each locally committed. The design-delta gate precedes implementation:
  G3_REVIEW_REQUIRED permits only unaffected U1–U3. Proposed changes to07–09 remain unapplied.
- **Not approved:** G5 simulator integration/raw calibration, G6+ GPU/simulator/pilot, production
  changes, PPO, checkpoint/actor replacement, remote push or main merge.
- **Disk amendment:** the user's subsequent instruction explicitly supersedes the attachment's8GB
  floor with **3,000,000,000 bytes**. Initial startup stopped at7,975,260,160bytes; the user removed
  files and requested resume. Resume check measured9,547,649,024bytes. No agent data deletion or
  backup/bundle action was taken. Preserve PDFs, historical raw, symlinks, main WIP and stash. (WIP/stash clause superseded by
  D-2026-10-31-0.)
- **Boundary:** G4 unit tests do not qualify performance, safety, calibration or recovery. G5 and
  above need separate user approval. Session quota deadline is unknown; conservative wrap-up17:38KST.

### D-2026-10-19-3 amendment — U4 target miss versus hard failure

The user explicitly confirmed that a braking-prior error above10% is **LIMITED_VALIDITY**;
when it remains within25%, subsequent CPU units may proceed. Retain the τ_v=.4 prior, record
both criteria and do not claim10% agreement. Above25% still fails the model-form gate. This
clarifies G4 execution only; no raw calibration, simulator or GPU authority is added.

The usage-limit interruption left G1-R f103721 and U1 dc2b6d3 committed; U2 had no source files.
Resume20:51KST Oct19, actual quota deadline UNKNOWN, conservative wrap-up00:51KST Oct20. Disk
stop remains3GB. All still-authorized CPU work resumes without a new GPU/push/merge permission.


## D-2026-10-21-0 — G4-R4 controlled Git state and independent nominal safety

- **Authority:** user G4-R4 instruction, received2026-10-20UTC/2026-10-21KST work completion.
- **Research entry point:** [BOIA Master Plan](research/occlusion_algorithm_v1/BOIA_RESEARCH_MASTER_PLAN.md)
  for current direction; it preserves old evidence/specs instead of overwriting them.
- **Git:** source8689efcd preserved; verified research/P1 changes committed separately from Git
  administration/master docs. Main WIP3/stash/Raw/results/checkpoints/symlinks are protected. (WIP/stash clause superseded by
  D-2026-10-31-0.)
  Only169verified nonRawCPython caches receive anchored local info/exclude rules; no Raw hiding.
- **Safety:** utility failure must not erase a valid current backup. Independent env/episode/decision/
  candidate/version/time/model/provenance and complete-prefix/backup bindings are now required,
  including F. Booleans only veto; all qualification is nominalCPU, not physical certification.
- **Execution:** R0/R1+docs only. R2 onward, online/GPU/Isaac/learning/push/merge remain unapproved;
  G5HOLD. Current instruction supersedes earlier PART C no-auto-local-commit only for this scope.
- **Evidence:** [R1 report](evidence/boia_g4r4_2026-10-20/R1_REPORT.md),
  [Git audit](evidence/boia_g4r4_2026-10-20/GIT_HYGIENE_REPORT.md).

## D-2026-10-31-0 — Cleanup bans removed from AGENTS.md and the traceability protocol

- **Decision:** the user removed the rules against deleting a worktree as session cleanup, against
  resetting, stashing or incorporating another person's WIP, and against deleting, resetting or
  hiding work to produce a clean status. Worktree and branch lifecycle rules are in
  [`AGENTS.md`](../AGENTS.md) ("Git rules"). Push, merge into `main`, path contracts and staging by
  name are unchanged.
- **Alternatives:** keep the rules and approve each cleanup as a one-off exception, as PLAN_v4 did.
- **Supersedes:** the WIP/stash preservation clauses of D-2026-10-19-1, D-2026-10-19-3 and
  D-2026-10-21-0. The main WIP is kept as `refs/archive/2026-10-31/main-wip` and the stash as
  `refs/archive/2026-10-31/stash-20261015` (local refs, not pushed).
- **Also recorded:** the user's 2026-10-16 instruction to carry recommended steps through and report
  once at the end ("이제부터는 너가 자동으로 나머지 과정까지 다 한다음에 나 불러주면 좋겠어": from now
  on, do the remaining steps yourself and call me when done). `AGENTS.md` states it under "What
  needs the user, and what does not"; reserved decisions still need the user.
- **Reversal:** the user restores the rules.
- **Sources:** the user's instructions of 2026-10-31 ("agents.md파일에 그런 내용을 삭제해", "2번 규칙도
  삭제해도 될거같아"); [`WORKLOG.md`](../WORKLOG.md) 2026-10-31.

## D-2026-10-31-1 — Experiment records are connected by an index, not reduced by deletion

- **Decision:** the user chose to keep every committed Markdown record in place and add
  [`EXPERIMENTS.md`](EXPERIMENTS.md), which puts every experiment record in its scope (result,
  evidence and research folders, plans, specs, audits, and top-level preregistrations and result
  notes) in exactly one family. `tests/test_experiment_index.py` checks that each record in that
  scope is in exactly one family and that a record first committed on or after 2026-10-31 is named
  literally.
  `AGENTS.md` ("Recording work") limits future growth: one evidence folder per unit with numbered
  review and repair rounds inside it, and no separate handoff files.
- **Why:**
  - Of 574 tracked Markdown files on 2026-10-31, 277 were immutable evidence, preregistrations or
    path-bound files, and 13 were canonical documents.
  - Tests, code or machine-readable records cite 247 of the other 284 by path.
  - At most 37 more could have been moved or deleted without breaking a test, code or record
    binding. Some of those are still cited by immutable Markdown, such as the B1-R draft, which
    `plans/prereg_b1r_classical_baseline_v1.md` binds by SHA-256.
  - Tracked Markdown files grew from 381 to 574 in October (the base is `2da5b12`, the last
    commit before 2026-10-01 KST).
- **Alternatives:** also move the at most 37 unbound files to `docs/archive/` (a separate plan,
  review and approval); delete records (rejected, because it breaks receipts and tests).
- **Reversal:** the user asks to remove the index or the growth rules.
- **Sources:**
  - the user's question of 2026-10-31 ("md파일 같은게 엄청나게 지금 많잖아. 줄일 필요가 있어 …
    비슷한 실험같은 경우는 연결성 있게 확인해보는게 중요하지 않겠어?": there are far too many
    Markdown files, they need reducing, and similar experiments should be checked together), and
    their choice of the recommended option;
  - [`WORKLOG.md`](../WORKLOG.md) 2026-10-31, the experiment-index entry;
  - the inventory `~/motar_tmp/docs_consolidation_20261031/inventory.csv` (SHA-256
    `412a6df6bd6a3ac66ea598c26e6cff62d72a3c06b22af81329a9152242749a5d`), made by `inventory.py`
    (`6d3d1f23cebf17a72dff84b3e6a5b6eebf8c6340dcbb654e40b98bbf86dc97e6`).

## D-2026-11-04-1 — New PPO training allowed again; GPU runs approved for control gain randomization

- **Decision:**
  - The ban on new PPO training (D-2026-10-14-0) is lifted.
  - The user approves the GPU runs of the control-gain-randomization unit (GR), both evaluation and
    training.
  - Frozen Policy F (ep25000 riskcap) is not changed. Any newly trained checkpoint is a new policy,
    compared with F and never substituted for it.
- **Scope and conditions:**
  - Every GPU run still has a preregistration committed before launch, a fail-closed runner (worktree
    `PYTHONPATH` guard, per-process caps, kernel fault record before and after) and an independent
    review before any positive label.
  - Gain randomization is an opt-in switch with default OFF. Before measuring it ON, OFF must be shown
    to reproduce the native run.
  - Push and merge still need separate approval.
- **Alternatives:** keep F as the only policy and test robustness by evaluation only. That is the first
  step of GR (GR-0) in any case. Training follows only if the measurement motivates it.
- **Reason:** every Policy F result so far comes from one airframe (`navrl_quad`) with fixed controller
  gains (`randomize_params = False`, midpoint gains). The 2026-08 adaptation to the 1.2 kg ref5in
  airframe failed its gates (`policy-r-ref5in` in [`EXPERIMENTS.md`](EXPERIMENTS.md)). The user wants
  to know whether the method holds on other airframes and controller tunings.
- **Impact:** AGENTS.md's research rules already say that the ban holds "unless the user reverses
  that decision"; this entry is that reversal. GR work happens on branch `gainrand/dev` (worktree
  `src/MOTAR-gainrand`).
- **Reversal:** a user decision.
- **Sources:** the user's message of 2026-11-04 ("새 ppo 금지 없애도 되고, gpu 승인은 마음껏 내가 해줄게.
  교정하려는 작업 하면서 병행으로 먼저 control gain randomization 수행 가능할까?": the new-PPO ban can be
  removed, GPU approvals will be given freely, and the user asks whether control gain randomization can
  run first, in parallel with the C-Planner V1 repair). The same message's earlier part chose to repair
  the C-Planner V1 direction gap rather than accept it as tolerance (recorded on `cplanner/dev`).

## D-2026-11-04-3 — Camera-only comparison study: LiDAR may be removed in an opt-in research condition

- **Decision:**
  - A study may compare the current RGB-D camera + LiDAR system with the camera alone. It measures what difference
    appears when the LiDAR is not used.
  - For this comparison only, the LiDAR may be removed in an opt-in condition. The condition defaults to OFF and is
    selected only through the study's own entry point.
  - Frozen Policy F and the official RGB-D + LiDAR sensor contract (`docs/SENSOR_CONTRACT.md`) are unchanged.
  - The user accepted the plan's recommendations K1-K4 and K6. For K5 they judged a native-resolution camera arm
    hard. The plan separates camera quality from field of view by removing the LiDAR by bearing instead.
- **Scope and conditions:**
  - Work happens on branch `camonly/dev` (worktree `src/MOTAR-camonly`).
  - The CPU switch and its leak tests (C0) may proceed.
  - Every GPU stage (C1 identity, C2 zero-shot conditions, C3 training, C4 matched evaluation) needs a
    preregistration committed before launch and the user's approval of that stage.
  - The pinned `navrl_task.py` and `navrl_perception.py` stay byte-identical.
  - Push and merge need separate approval.
- **Alternatives:**
  - Keep the LiDAR in every option and study only depth fidelity. That was the first draft, which the user
    corrected.
  - Add a native-resolution camera arm. The user judged it hard: it changes the observation statistics and GPU
    memory.
- **Reason:** the user wants to know what the LiDAR contributes, and whether a camera-only system can work.
- **Impact:**
  - AGENTS.md and the sensor contract forbid removing the LiDAR "without a new explicit user instruction". This
    entry records that instruction and its scope.
  - D-2026-11-04-2 (the C-Planner V1 repair) is recorded on `cplanner/dev`.
- **Reversal:** a user decision.
- **Sources:** the user's messages of 2026-11-04:
  - "기존의 우리 방식은 카메라와 라이다를 둘 다 쓰는건데, 라이다를 쓰지 않았을때 어떠한 차이가 나타나는지를 보고
    싶어서 그런거야 … 방향성 수정 부탁할게": the existing method uses both camera and LiDAR; they want to see what
    difference appears without the LiDAR, and asked for the direction to be corrected.
  - "오케이 일단 진행해. 그렇게. 해상도 문제를 따로 분리하기는 어려울 것 같은데. 너도 한번 생각해봐": proceed as
    proposed; separating the resolution problem seems hard; think about it too.

## D-2026-11-05-1 — Concurrent CPU work alongside GPU runs: a definition replaces the blanket ban

- **Decision:** the one-line rule "Do not start heavy CPU or disk work alongside an evaluation" is replaced by
  AGENTS.md "Concurrent work":
  - **Always forbidden while a run is active** (these routes are certain):
    - writing the run's worktree, the main checkout or the run's output;
    - CUDA use by another job;
    - an uncapped job;
    - the offlined cores.
  - **CPU compute during PPO training:** allowed on disjoint cores, recorded.
  - **CPU compute during an evaluation:** allowed only after the load-invariance test T-LOAD reads LOAD_INVARIANT
    (DISJOINT_ONLY: disjoint cores only; otherwise still forbidden).
- **Reason:** an evaluation can change under another process's load only through a shared resource or a
  timing dependence inside it.
  - Code reading (2026-11-05) found no clock-dependent logic in the evaluation path. The two
    `time.perf_counter()` sites are timing telemetry.
  - It cannot exclude thread-timing effects (PhysX CPU workers, `num_threads = 10`).
  - The evidence is mixed:
    - against: one loaded evaluation differed in 2026-09 (A8 `S_off` 22.35 % vs 21.47 % twice; mechanism not
      identified; that run was also the first cell after three training runs);
    - for: three loaded cells on 2026-11-04 were byte-identical to idle twins
      (`gainrand/dev` `352b919`, `load_overlap/`).
  - T-LOAD settles it at a stronger load than either.
- **Alternatives:**
  - keep the blanket ban: it costs idle CPU time during every run;
  - allow everything now: one unexplained difference stands against it.
- **Impact:**
  - AGENTS.md "Concurrent work" and "What needs the user" (the PPO wording now cites D-2026-11-04-1).
  - docs/OPERATIONS.md sections 1 and 7.
  - The same rule text is copied to `gainrand/dev`.
- **Reversal:** a user decision, or a T-LOAD reading other than LOAD_INVARIANT (then the evaluation clause stays
  closed).
- **Outcome and narrowing (2026-11-05, T-LOAD review r1 MAJOR-1):** T-LOAD read LOAD_INVARIANT; review r1 was
  PASS_WITH_LIMITS.
  - The evaluation clause applies to the per-episode outcome files of Isaac Gym evaluation cells.
  - These keep an idle host: wall-clock timing results (latency gates, benchmarks, durations), real-time SITL runs
    and CPU-side decision paths T-LOAD did not cover. The reason is that disjoint cores slowed cells by 15-27 %.
- **Sources:** the user's messages of 2026-11-05:
  - "gpu 작업이랑 근데 cpu작업이랑 같이 하면 무슨 문제가 있어? … 그건 프로세스상 문제 될 일이 없잖아. 자 그 부분은
    확실하게 정의해야돼": what is wrong with running CPU work alongside GPU work; process-wise there should be no
    problem; define it precisely.
  - "동시 실행 정의 난 괜찮아. 반영해도 돼. 비었는데 굳이 안쓸 이유가 있나?": the definition is fine, apply it;
    why leave an idle CPU unused.
  - "AGENTS.md가 아직 예전 PPO 금지(D-2026-10-14-0)를 현행으로 적고 있어 문구 수정이 필요합니다. -> 수정해.": fix the
    stale PPO wording.


## D-2026-11-05-SESSION — All-agent five-hour closeout and account-neutral handoff

- **Decision:** Codex, Claude Code, Cursor and delegated workers must proactively close out a five-hour session without another reminder. Begin wrap-up at4h, finish handoff and stop by4h50; an earlier visible quota/user deadline wins. Restart/compaction/worktree switches never reset the allowance.
- **Reason:** the user wants to switch accounts and immediately resume the actual implementation from disk instead of reconstructing a lost conversation.
- **Implementation:** shared AGENTS session policy, corrected session-handoff skill and Cursor always-apply pointers across the five active worktrees; tools/agent_session.py records the outside-repository clock and immutable handoff. Known Git paths, verified/incomplete work, owned process details, validations, pending approvals and one next command are preserved in WORKLOG/Beads and the account-neutral handoff.
- **Scope/limits:** this is a cooperative agent procedure and on-demand clock, not an application timer/guaranteed quota API. Existing long-job/source-freeze/approval rules remain. No auto-push, auto-revert, job kill or gate promotion. Locked historical worktrees and evidence/checkpoints are untouched.
- **Alternatives:** Codex-only memory, implicit chat timestamps or a forced process-kill timer; none reliably preserves a transferable, truthful project state.
- **Reversal:** explicit user schedule change.
- **Source:** user2026-11-05: "코덱스만의 규칙은 아니고, 전체 에이전트들한테 규칙을 세우고 싶은데, 5시간 세션 끝날때 쯤 알아서 정리해서 끝내줘. 그래야 내가 다른 계정으로 바로 구현하고 있었던거 이어서 하지."

## D-2026-11-05-2 — Dev08 skip/late tolerance fixed at 0.15 s

- **Decision:** the user selects `skip_max_s = 0.15` seconds (150 ms) for the dev08 observed-prefix diagnostic.
  The subsequent scoped execution approval must carry this value for both `CLOCK_SKIP` and `RUNNER_LATE`,
  fixed before the smoke and retained across native/candidate members of the proposed unit.
- **Basis:** explicit user choice after the runtime-stack handoff presented the timing-only CPU measurements
  and Fable's analysis. The benchmark rule's recorded conclusion that 0.10 s suffices after the one-thread fix
  remains as measured; this decision selects 0.15 s without changing that result.
- **Scope and conditions:** this records the tolerance decision only. Amendment4's one-compute-thread setting
  remains in force. Review of `821706d` remains pending and `motar-5md` remains open. CLI entry activation,
  the two-episode smoke and the main measurement still require a separate scoped approval; measurement is
  NOT_RUN and live assumptions are NOT_VERIFIED.
- **Alternatives:** the measured rule's 0.10 s; Fable recommended 0.15 s from the earlier dev07 conditions.
- **Reversal:** a new explicit user decision, recorded before execution; committed preregistrations and
  measurements retain their original bytes.
- **Sources:** the user's 2026-11-05 instruction, "skip_max_s : 0.15s 로 지정 부탁할게";
  [amendment4](plans/prereg_sitl_dev08_candidate_gains_v1_amendment4_2026-11-05.md);
  [Fable analysis](evidence/sitl_2026-11-05/dev08/runtime_stack/ANALYSIS_skip_bound_fable.md).

## D-2026-11-05-3 — Complete dev08 through main measurement in a new five-hour session

- **Decision:** the user authorizes the essential CPU fixes, guarded CLI, source review, two native smoke
  episodes and forty main members of the existing dev08 observed-prefix-v1 schedule, then analysis, independent
  result review and local records. This supersedes the earlier pending smoke-only execution request; retain the
  original combined schedule and stop before main if a smoke fails. No additional permission question is needed
  inside this approved unit. Failed attempts remain preserved; no outcome-dependent rerun/substitution follows.
- **Fixed conditions:** Frozen Policy F, the twenty scenes and admitted target prefixes, native/candidate gain
  maps and pair order remain unchanged. `skip_max_s=0.15` and one compute thread remain fixed. Amendment5 is
  written/reviewed/committed before launch; the execution approval binds its final clean source commit.
- **Research preference:** prioritize informative experiments after the core execution/recording fixes; carry
  explicitly documented minor coverage limits forward. Reports explain the problem, its effect, the proposed
  repair and the remaining work rather than only reporting issue IDs or PASS labels.
- **Session:** the user explicitly starts a new five-hour work window at2026-11-05 13:45:22 UTC. Wrap-up17:45:22,
  finish-by18:35:22 UTC. This is a user-defined work window, not a claim about hidden provider quota.
- **Scope limits:** development diagnostic only; no GPU, later formal gate, flight, push or main merge.
- **Sources:** user2026-11-05: "안전한 연구보다는 모험심 많은 연구를 지향하고 싶어"; "오케이. 본 측정까지 하고
  나한테 말해. 얼마나 걸려?"; "지금부터 새 5시간 작업 세션으로 진행";
  [amendment5](plans/prereg_sitl_dev08_candidate_gains_v1_amendment5_2026-11-05.md).

## D-2026-11-06-0 — Diagnose existing failures and repair formal-validation preparation

- **Decision:** the user requests priority diagnosis of the existing four dev08 failure/counterpart logs,
  a report/judgment on control response, justified repairs and environment preparation toward formal validation.
  This authorizes the CPU audit, additive model/readiness implementation, tests/reviews and local records.
- **Implementation scope:** preserve Frozen F, old raw/preregistrations and all historical launchers/assets.
  Prepare an opt-in external model with the training collision box, keeping native OFF byte-identical.
  Do not choose gains from the old bundled contrast or infer EKF causality from terminal snapshots.
- **Boundary:** no new GPU measurement, full-horizon input regeneration, live diagnostic or formal stage is
  silently included in the consumed D-2026-11-05-3 approval. The new follow-up plan makes the geometry-only
  intervention and S3a numerical controls concrete; each new execution unit needs its scoped reviewed approval.
  S3a remains NOT_EQUIVALENT and complete state0..600 input coverage remains blocked.
- **Clock:** continuation retains the known13:45:22UTC start/18:35:22UTC finish-by. An early closed helper record
  is preserved; separate continuation metadata uses the identical dates, with no new time allowance.
- **Source:** user2026-11-06KST: "공식 검증 들어갈 정도까지의 환경 세팅좀 마무리하고, 제어 응답에서 어떤 이상이
  있었는지 보고 및 판단해서 수정해줘."
- **Record:** [AGQ preparation](evidence/sitl_2026-11-05/dev08/agq/README.md),
  [next-unit proposal](plans/sitl_agq_followup_v1_2026-11-06.md).

## D-2026-11-06-1 — Real vehicle without LiDAR: camera-only lineage on the OAK-D Pro, FOV-keeping reward

- **Decision (user, 2026-11-06).**
  - The real vehicle carries no LiDAR. Its sensors are a Luxonis OAK-D Pro: a stereo depth pair (HFOV 80° / VFOV
    55°, baseline 7.5 cm) and an autofocus IMX378 RGB camera (HFOV 66° / VFOV 54°).
  - The simulated camera follows the RGB camera's field of view ("use this as the reference").
  - Because the camera is the only sensor, the reward for keeping things in the camera's view is raised.
  - Motor specifications are to be randomized around a nominal small-motor model.
  - The real vehicle weighs about 0.5 kg.
- **Implementation.**
  - A new camera-only policy lineage, CAM-K1, continues from Frozen Policy F with `no_lidar`, a 66° × 54° camera,
    `yaw_align_weight` 0.6 and `visibility_bonus` 0.03 (prereg `docs/plans/prereg_camonly_k1_train_v1_2026-11-06.md`).
  - Policy F stays frozen as the reference.
  - The 0.5 kg vehicle, motor randomization, the stereo depth model (minimum depth, z² noise, holes) and separate
    RGB/depth renders come in later, separately preregistered units.
- **Boundary.**
  - This changes the target sensor set of the real-vehicle line. The RGB-D + LiDAR contract of D-2026-10-18-0 and
    AGENTS.md still governs Policy F's records and comparisons. `SENSOR_CONTRACT.md` and the AGENTS.md research-rule
    text are not edited here; that revision is open.
  - Each GPU run still needs its approval. The CAM-K1 training was approved on 2026-11-07, conditional on its
    review.
- **Source:** user 2026-11-06 KST:
  - "라이다를 못쓰게 되서 ppo학습 리워드 튜닝부터 다시 해야될 것 같은데";
  - "카메라 모델은 OAK-D Pro 이고, 모터 스펙은 작은 모터야. 기본 스펙으로 해야될거같은데";
  - "카메라 밖에 센서가 없으니까 FOV 리워드 값을 조금 더 많이 줘야 될거야. 실기 무게는 500g정도".
- **Record:** plan draft `~/motar_tmp/camonly_plan_20261106/PLAN.md` (Claude Fable 5.1);
  [CAM-K1 evidence](evidence/camonly_2026-11-04/camk1/README.md).

## D-2026-11-08-1 — The real vehicle: 1.1 kg, 5-inch props, T-Motor Velox 2550KV (replaces "about 0.5 kg")

- **Decision (user, 2026-11-08 about 16:10 KST, relaying their senior).**
  - "드론은 무게 1.1kg, 프로펠러 5x4.3x3 // 모터 velox 2550kV. 이정도로 코덱스 주면 어느정도는 맞출 수 있을거에요".
  - The user added: "이에 맞춰서 데이터 다시 수집하면 될거같아".
- **What it changes:**
  - D-2026-11-06-1's "about 0.5 kg" is superseded. Its camera (OAK-D Pro) and no-LiDAR parts stand.
  - CAM-K2 v1 (`62e2699`, T/W 2.25 cap for a 0.5 kg placeholder) is WITHDRAWN_BEFORE_RUN.
  - CAM-K2 v2 (`docs/plans/prereg_camonly_k2_train_v2_2026-11-08.md`) models the real vehicle's thrust-to-weight on
    navrl_quad at run time, by raising the per-motor limit to T/W 4.0. The robot lineage is unchanged.
- **T/W 4.0 is INFERRED.** LIGPOWER's V2306 V2 2400KV with T5143S on 4S gives 1,084 g at 100 %, so
  4 × 1.084 / 1.1 = 3.94. 2550KV adds RPM, and bench thrust overstates thrust in flight.
- **Open, for the user:** the battery cell count (4S assumed), the wheelbase (about 225 mm assumed), whether 1.1 kg
  includes the battery, and any thrust-stand data.

## D-2026-11-13-1 — Camera-only real system for outdoor flight; sky fix required, no GO while obstacles may be missed

- **Decision (user, 2026-11-13).**
  - "MOTAR는 OAK-D 카메라만 사용하는 Camera-only 시스템입니다. LiDAR(Mid-360 포함)는 없으며, LIO도 사용하지 않습니다.
    추가 센서 장착을 전제로 설계하지 마세요."
  - "하늘 오류는 실외 비행 전 반드시 해결해야 합니다." No outdoor flight GO while a dangerous obstacle could be missed
    or ground/height estimation is uncertain.
  - Keep the 40 × 40 m box, the 3 m virtual ceiling, the geofence and the wind/braking terms. Height and ground come
    from the camera plus the flight controller's estimate only, refusing fail-closed.
  - Order: code → synthetic tests → real OAK-D data → SITL. Do not change the agreed camera-only architecture.
- **Scope.** The real-flight runtime (`tools/camera_*`, `ros2/motar_camera_policy/`). It does not change the
  repository's research sensor contract for Policy F (AGENTS.md *Research rules*).

## D-2026-11-15-1 — Stop synthetic patching of the outdoor profile; next are real OAK-D Pro recordings

- **Decision (user, 2026-11-15, option A):** "A로 진행해줘. oakd-pro 로 카메라 진행해주면 될 것 같아." Fix the clearly
  fixable items once, then stop synthetic patching and validate on real OAK-D Pro recordings.
- **Why:** three independent reviews (r1-r3) failed the near-obstacle criterion. A single-frame depth-0 pixel has no
  range, so every synthetic sky rule trades phantom walls against misses; only real data can set the thresholds.
- **State:** outdoor GO not given; residuals are listed in WORKLOG 2026-11-18 and `OUTDOOR_REVIEW_r3.md`.

## D-2026-11-18-1 — Real-system facts from the TA: VIO instead of GNSS, Orin NX, PX4 1.14, forest site

- **Source (TA answers relayed by the user, 2026-11-18).** Recorded as given; items marked unconfirmed need a reading
  from the vehicle.
  - **Camera:** "아마 OV9782일건데, 정확한건 드론 켜서 데이터를 읽어보긴 해야합니다." OV9782 is the colour option of the
    OAK-D Pro W (Luxonis: 150/127/79.5° D/H/V, 1280 × 800, global shutter); the standard OAK-D Pro colour sensor is
    the IMX378. **Unconfirmed.** If confirmed, the adapter's 12 MP IMX378 pipeline does not apply.
  - **Mount (nominal, not calibrated):** 8 cm forward and 3 cm up from the vehicle centre, facing straight ahead.
  - **Companion:** Jetson Orin NX already mounted, JetPack version unknown, software ROS 1 (ROS 2 via Docker is
    acceptable to the TA), DepthAI installable, USB3 available.
  - **Flight controller:** PX4 about 1.14, exact version unknown. The TA can reflash; MOTAR asks for exactly v1.14.3
    (the px4_msgs binding and SITL version).
  - **Localization:** no GNSS in the target environments (indoor, forest). An onboard camera + IMU VIO is already set
    up. Which camera it uses is not yet known.
  - **Vehicle:** 250 class (replaces the 225 mm wheelbase assumption of D-2026-11-08-1); flight time about 10 min.
  - **Site and safety:** a forest-like area beside the playground in front of the mechanical engineering building,
    on campus. In the TA's experience no flight report is needed on campus. A licensed person holds the RC. Wind is
    not considered for sheltered sites. A manual log flight is not possible right away.
  - **Recording:** OAK-D data are recorded on the drone's Orin and copied off.
- **What it changes:**
  - The outdoor geofence and estimator checks run on the VIO local frame, not GNSS.
  - The site is the outdoor profile's hardest case (trunks, thin branches).
- **Open:**
  - which camera the VIO uses (one DepthAI host connection per device);
  - the Orin-PX4 link (MAVROS?) and a free port for uXRCE-DDS;
  - the exact camera, JetPack and PX4 versions;
  - existing ULogs;
  - the target object;
  - the ground-station link;
  - whether the site lies in a prohibited zone. Since September 2026 an unapproved flight there is a criminal
    offence, so check the official map before the first flight.

## D-2026-11-18-2 — Follow-up facts from the user: the VIO shares the OAK-D, no earlier logs, target is another drone

- **Source (user, 2026-11-18, after D-2026-11-18-1).** This entry supersedes the matching "Open" items of
  D-2026-11-18-1; the rest of that entry stands.
  - **Camera:** "카메라는 일단 oakd라니까". Proceed with the OAK-D as given. The lens variant is not a blocker: the
    field recorder reads the sensor at recording time and the converter picks the preset.
  - **VIO camera:** "vio도 동일하다고". The onboard VIO uses the same OAK-D.
  - **PX4:** the firmware can be set to exactly v1.14.3.
  - **Earlier flight logs:** none exist. The first ULog comes from the next flight.
  - **Target:** another drone.
- **What it changes:**
  - A DepthAI device accepts one host connection, so the VIO is stopped while the field recorder runs.
  - In flight the policy cannot open the device itself. It must take RGB and depth from the streams of the VIO-side
    camera driver. Which streams that driver publishes is not yet known.
  - The policy's target detector is the trained red-colour rule. An unmarked drone is not detected by it; a red
    marker on the target or a separate detector integration is needed before any tracking trial.
- **Still open (asked of the TA):** the ROS topic list with the VIO running and a free PX4 port for uXRCE-DDS, the
  in-flight monitoring link, and a ULog from the next flight.

## D-2026-11-23-1 — Camera-only policy from scratch (CAM-S1); the flight of 2026-11-24 is manual with recording

- **Source (user, 2026-11-23).** "빨간 공만 찾게 하지 말라고 했잖아. 상대 드론을 동일한걸로 만들어서 인식하는거라고
  했잖아." / "학습 시켜야된다고 하면 첨부터 다시 해야지." / "지금 학습량을 조금 줄여서 하는게 답이지 않을까? ...
  처음부터 학습 시작해." Then, answering the questions: the 898-D layout kept; curriculum gates lowered with a stop
  rule; about 12,000 epochs, evaluation the next afternoon; the 2026-11-24 flight manual with camera and flight-log
  recording. The user also asked for an independent check and for a mathematical check of the reward by Fable.
- **Decision.**
  - A camera-only policy is trained from random initialisation (CAM-S1,
    `docs/plans/prereg_camonly_s1_scratch_2026-11-23.md`), not continued from F or CAM-K2, because a continuation
    inherits a LiDAR-trained policy's weights and habits.
  - Recognising the other drone is a perception task (an image detector), not a policy input: the policy receives a
    track. In simulation the object stays the analytic proxy; the P9 error injector is used, and recorded as a
    detection-loss placeholder (design review r1 P1-3), not as drone recognition.
  - No autonomous flight on 2026-11-24. The flight runtime cannot load a CAM-S1 checkpoint, has no blind cap and still
    uses the red-colour detector (design review r1 P0-F).
- **Supersedes:** nothing. D-2026-11-04-3 (camera-only study) and the official RGB-D + LiDAR contract stand.

## D-2026-11-23-2 — Stop CAM-S1 run 1; retrain only after the full vehicle information

- **Source (user, 2026-11-23 ~20:03).** "오늘 밤 학습하는거 어차피 오늘 확인 못하는거 이러한 정보들 다시 다 받은 다음에
  했으면 하는데?" and "원래 하던 학습 꺼."
- **Why.** The vehicle-side session measured the real camera the same evening: OAK-D-PRO-FF (colour IMX378, not the
  Pro W / OV9782 that D-2026-11-18-1 recorded as "probably"); the VIO-side driver streams 400p depth 640 x 400
  (77.6 x 53.3 deg, right-mono frame, not aligned to colour) and colour 1280 x 720 (63.9 x 38.7 deg); indoor depth is
  invalid in 30-39 % of pixels per frame with 12-13 % flicker and a 0.315 m minimum range. The training assumed one
  66 x 54 deg camera for colour and depth, 800P depth (f*B 66.19 px m versus the real 29.86), 2 % iid holes and the
  `blob_near` rule that turns dense invalid depth into a 0.4 m surface. PX4 is v1.14.3 with EKF2 on VIO only (height
  from VIO). Copy: `~/motar_tmp/cams1_20261123/vehicle_facts/README.md`.
- **Decision.** CAM-S1 run 1 stopped at epoch 849 (ABORTED_BY_USER, no result). The next camera-only training is
  designed after the outdoor depth recording, the stereo and colour stream settings, the hover thrust (ULog) and the
  latency budget are known.
- **Supersedes:** the run scope of `prereg_camonly_s1_scratch_2026-11-23.md` (its single run is used up); D-2026-11-18-1's
  camera-sensor guess.

## D-2026-11-23-3 — CAM-S2a tonight; simulated target is the same quadrotor; capture rule; runtime on ROS 1

- **Source (user, 2026-11-23 night).** "시뮬레이션 할때도 빨간공이 아니라 같은 기체로 실험해야되는거 까먹지 말고";
  approval of the target, detection, capture and latency rules; "비행 높이는 약 1.5m"; "A안으로 비행 프로그램 수정해야지";
  "학습 코드를 지금 얼른 짰어야지. 내일 아침에 실행되는거 봐야된다니까".
- **Decision.**
  - The simulated target is the quadrotor (supersedes D-2026-11-23-1's "the object stays the analytic proxy").
  - Capture = centre distance <= 1.0 m, closing speed <= 1.0 m/s, target detected; < 0.40 m is a collision.
  - Train CAM-S2a tonight with the rules that exist (`docs/plans/prereg_camonly_s2a_2026-11-23.md`); the rest
    (body-fixed camera, ground, forest, PX4 lag, ego noise, measured invalid depth) follows in CAM-S2b.
  - The flight runtime is ported to ROS 1 (rospy) + MAVROS (option A).
- **Supersedes:** D-2026-11-23-1's sentence on the simulated object.


## D-2026-11-29-1 — Daily automatic publish to GitHub main; field-data package public

- **Source (user, 2026-11-29).** "로컬 커밋만 된거면 항상 git 하루에 한번씩 업데이트 해줬으면 하는데"; asked whether a
  separate private repository should hold the daily sync, then: "그게 아니라 원래 우리 motar에다가 그 부분 올리라고 그냥";
  chose "검사 통과 시 main 자동 push", "사이트 페이지 + 스크립트", and to leave the sampled raw frames out; "다 되면 말해줘".
- **Decision.**
  - Standing push authorization, limited to the committed `tools/daily_publish.sh` run by cron: hourly, it acts once
    the last successful publish is at least 20 h old, defers while a Python CUDA process runs (or `nvidia-smi` fails) or the
    disk is low, and pushes the local research branch (`camonly/s2b`) to GitHub `main` only when that is a
    fast-forward, the exposure gate `tools/publish_gate.py` passes on the changed files (no office documents, decks,
    PDFs, photographs, raw logs, archives, checkpoints, drafts, files over 10 MB or secrets), and a throw-away clone
    of the exact commit passes `tools/check_public_docs.py`, `tools/field_data_check.py`, the field-page check,
    `tests/test_status_site.js`, and the PUBLIC_CPU suite with no failure that origin/main does not also have in the
    same clone (a clean clone lacks untracked raw results and checkpoints), without a kernel crash-count change. A failed commit is not
    retried until the branch moves. It never force-pushes, merges or touches a working tree; a non-fast-forward is
    recorded as BLOCKED for a person. Records: `~/motar_tmp/daily_publish/publish.log` and `last.json`.
  - Every other push, merge, tag push and `bd dolt push` still needs its own approval (AGENTS.md).
  - The hand-held OAK-D analysis of 2026-11-26 is published as `field_data/oakd_2026-11-26/` with the page
    `docs/status/field-2026-11-26.html` and `tools/field_data_check.py`. Sampled raw RGB-D frames, drone-stop
    photographs, PX4 `.ulg` logs and colour photographs (people, identifiable site) are not published
    (`EXCLUDED.json`).
- **Consequence.** A commit on `camonly/s2b` reaches the public site within about a day without a separate review;
  anything not meant to be public must not be committed to that branch.

## D-2026-11-30-1 — MOTAR vNext lineage: hidden-drone search and non-contact observation, local branch, Gazebo stack

- **Source (user, 2026-11-30).**
  - Asked for a repository-grounded vNext spec covering RGB-D spatial perception and non-contact navigation.
  - Excluded: contact guidance with people or vehicles, subduing a vehicle, and tactical interception or collision
    optimisation against an evader. Moving objects are dynamic objects for perception evaluation or avoidance.
  - Mission: "목표 지점이 아니라 가려진 곳에 있는 드론을 탐지해서 비접촉으로 항법하는거지." Then: "탐지 후: 접촉 없이
    안전거리를 지키며 그 드론을 계속 관측합니다. 최종은 0.5M이내로 최종 접근해서 종료하기."
  - On the spec's questions: "2번 승인, 3번 디스크랑 설치 승인할게. 기체 팀 측정 전에 가능한 부분 다 진행해. 학습도
    사실 가능하잖아."
- **Decision.**
  - **New lineage MOTAR vNext**, separate from the S3-W Transformer line. For vNext only, it supersedes D-2026-11-13-1's
    "do not change the agreed camera-only architecture". Frozen Policy F and the camera-only records are unchanged.
  - **Mission:** search for a drone hidden behind obstacles, confirm detection, observe it at a standoff without
    contact, and finally approach to a centre distance of 0.5 m or less and end.
    - The target is cooperative (scripted or hovering) and never evasive.
    - Contact is a failure.
    - There is no fixed goal point.
    - The proposed numbers (standoff d_min 2.0 m, terminal closing speed <= 0.3 m/s, contact < 0.40 m) are fixed in
      each preregistration, not here.
  - **Branch:** work happens on the local branch `vnext/dev` (worktree `src/MOTAR-vnext`, created from `camonly/s2b`
    `b2b2c64`).
    - `tools/daily_publish.sh` pushes `camonly/s2b` only, so vNext commits are not published automatically.
    - Pushing or merging vNext needs its own approval.
  - **Gazebo validation stack:** the user approved disk use and the installation of PX4 v1.17.0 SITL (the vehicle's
    version) plus ROS 1 Noetic and MAVROS.
    - The existing v1.14.3 PX4 checkout and its build stay as they are; earlier SITL evidence cites them.
    - Deleting anything still needs a per-item approval.
  - **Scope before vehicle measurements:** everything that does not need the vehicle team's measurements may proceed,
    including training.
    - Every GPU run still needs a committed preregistration and the independent review rule of AGENTS.md.
    - Measurement-dependent values (dynamics, latency, intrinsics) are randomised around the current DECLARED values
      and revalidated once measured.
- **Spec:** `docs/plans/vnext_design_spec_2026-11-30.md`; evidence `docs/evidence/vnext_2026-11-30/`.
- **Superseded in part (2026-12-01 to 2026-12-04).** Contact is not a failure; TARGET_COLLISION at centre distance
  ≤ 0.30 m is (D-2026-12-04-2, D-2026-12-04-3). Only judgement runs need a preregistration (D-2026-12-01-4), and GPU
  runs need no per-run approval (D-2026-12-03-1).

## D-2026-11-30-2 — vNext final approach: stop within 0.7 m centre distance, keep more than 0.3 m

- **Source (user, 2026-11-30).** After the review r2 finding N-P1a (box-size ranging cannot hold a stop inside
  (0.40, 0.50] m) and three options (extended-disparity depth, a wider success band, an added sensor): "추가하고, 중심
  거리 0.7m, 최소거리 0.3m초과로 진행해서 문서 작성해서 저쪽에다가 보내자."
- **Decision.**
  - vNext FINAL_APPROACH succeeds when the vehicle stops (relative speed at most 0.15 m/s) at a centre distance of at
    most 0.70 m and holds for 2.0 s; the minimum centre distance over approach, stop and hold must stay above 0.30 m.
    Other conditions of spec §20.1 are unchanged.
  - The OAK-D extended-disparity test is added to the vehicle team request (R6-2), together with the propeller-tip
    reach (R5-3).
  - Applies to vNext only; the earlier lineage's 0.4 m contact rule and its results are unchanged.
- **Caveat raised to the user (INFERRED).** With a prop-included width of about 0.30 m, two identical vehicles touch
  head-on at about 0.30 m centre distance (about 0.36 m diagonally). vNext simulation therefore also counts any overlap
  of the two collision shapes as contact; the shapes are replaced by the R5 measurement.
- **Supersedes** the 0.5 m terminal radius in D-2026-11-30-1 for vNext.
- **Spec:** `docs/plans/vnext_design_spec_2026-11-30.md` §20.11. Request sent from
  `~/motar_tmp/vnext_20261130/send/` (PDF sha256 `3a6465d97566fe89ae90ce368cc529d904c30f68b2a520518723d1681faccc62`).

## D-2026-11-30-3 — vNext final approach: minimum centre distance 0.4 m (amends D-2026-11-30-2)

- **Source (user, 2026-11-30).** After the agent flagged that 0.3 m is about the head-on prop contact distance of two
  identical vehicles and recommended 0.4 m: "오케이 0.4m로 설정하자."
- **Decision.** vNext FINAL_APPROACH: stop at a centre distance of at most 0.70 m and hold 2.0 s; the minimum centre
  distance over approach, stop and hold must stay above **0.40 m** (was 0.30 m in D-2026-11-30-2). The 0.70 m stop
  radius is unchanged. D-2026-11-30-2 stays as the record of the earlier value.
- **Consequence (INFERRED).** With size-based ranging only, the worst-case margin on the near side is about 2 cm, and
  about half of the expected stop distances fall below the standard depth minimum range. Extended disparity (unverified)
  moves from supporting to near-required; the vehicle request marks it as required (R6-2). Spec §20.12.
- **Vehicle request** rev 2 also splits items into required and optional (camera re-calibration with a checkerboard is
  optional until the EEPROM dump contradicts the corrected intrinsics).

## D-2026-11-30-4 — vNext stop target 0.60 m; a miss is a miss of the target drone only

- **Source (user, 2026-11-30).**
  - "접촉을 하지 않고 살짝 빗나가는 정도도 아주 좋으니까 다시 계산해서 적당한 값으로 알려줘."
  - "빗나감 시 드론을 빗나감인거지 장애물을 다 피해야돼. 그 부분은 꼭 명심해."
  - "0.6이나 0.62나 똑같아. 그 부분 다시 명심해서 승인하고, 그 다음 과정 진행해."
- **Decision.**
  - FINAL_APPROACH stop target d* = 0.60 m (0.62 m considered equivalent). Outcomes SUCCESS (0.40 to 0.70 m) and
    SAFE_MISS (0.70 to 0.85 m, upper bound provisional) are reported separately.
  - **Obstacles are never missed on purpose.** Any obstacle collision is CRASH, judged before every other outcome;
    SUCCESS and SAFE_MISS both require zero obstacle collisions over the episode. The stop target never reduces obstacle
    margins or overrides the safety filter.
- **Spec:** §20.13 (calculation), §21 (detailed design: outcome priority, perception, control, reward).
- **Scope (2026-12-07).** Governs the follow rule and its records; under watch_v1, d* is not a success condition and
  there is no SAFE_MISS (D-2026-12-07-2).

## D-2026-11-30-5 — Correction: the vehicle runs PX4 v1.17.0, not v1.18.0

- **Source.** The vehicle team read AUTOPILOT_VERSION from the flight controller on 2026-11-30 14:55: v1.17.0 official
  release, git `d6f12ad1c4`, FMUv6C (`field_data/jetson_reply_2026-11-30/R2_px4/px4_version_20261130_145552.txt`). The
  firmware has not changed since 11-26. This corrects the user statement recorded on 2026-11-30 ("1.18.0이야") and
  every record that followed it (spec §20.0, WORKLOG, the SITL overlay and the request R2 wording). Those records stay as
  history; spec §22.1 holds the corrected fact.
- **Consequence.** The existing SITL (PX4 v1.18.0) is a development proxy. Vehicle-representative SITL results need a
  v1.17.0 build, which needs disk the workstation does not have (1.5 GB free); the user decides what to free.
- **Update (same day, 16:38; user "1.17.0이 맞아", "1.18.0 버전으로 되어있는거는 삭제").** After the disk cleanup the
  checkout was converted in place to v1.17.0 (`d6f12ad1c4`) and rebuilt; SITL smoke 5 on v1.17.0 COMPLETED. The v1.18.0
  objects, build and build logs were deleted.

## D-2026-11-30-6 — vNext yaw-rate cap 90 deg/s (correction of 60)

- **Source (user, 2026-11-30).** On the report "yaw 상한 60°/s 정확히 적용": "이거 90도잖아".
- **Decision.** vNext commands are clamped at |yaw rate| <= 90 deg/s (planner A, command gateway, spec §21.6/§21.8).
  60 deg/s was the CAM-S2b contract value (vehicle team advice of 11-25) and was carried into vNext by mistake on 11-30.
- **Open risk.** The 11-25 advice made 60 deg/s conditional on VIO surviving 90 deg/s (1.5x margin). The same margin for
  a 90 deg/s cap means about 135 deg/s; not measured (to check with the R2 yaw-step flight bag).
- **Records made with 60 deg/s stay as history:** SITL smoke r1-r4 (clamp test -90 -> -60) and the bench runs of
  2026-11-30 up to and including the v2 reward-ordering runs.

## D-2026-11-30-7 — vNext STOP-HOLD latch; the target must be visible (no "0.6 m through a wall")

- **Source (user, 2026-11-30).** On the proposal of a rule-based stop once the estimated distance is <= 0.60 m: "이게 맞아.
  0.6m안에 들어가면 규칙 정지 후 성공 판정하고 종료. 다만 벽을 끼고 0.6m가 아니라 카메라 시야 안에 있어야돼."
- **Decision.**
  - In FINAL_APPROACH a non-learned latch stops and holds the vehicle when, in the same frame, the detector sees the
    target, its box is not clipped at the image edge, and r_hat - v * t_lat <= 0.60 m. Success is then judged (§21.1) and
    the episode ends. For learned policies it is a switch `stop_hold_latch`, default ON.
  - Success and SAFE_MISS require the target to be visible during the whole stop-and-hold: centre inside the camera field
    of view and a line of sight not blocked by any obstacle (simulator ground truth, judgement only). A stop 0.6 m away
    through a wall or bar is neither.
- **Spec:** §21.1 and §21.6. Code: `motar_vnext/outcome_reward.py` (`target_visible`), the latch in the Isaac-port stage-1
  work (ModeMachine / pipeline).
- **Amended (2026-12-07).** watch_v1 training and evaluation run with the latch OFF (D-2026-12-07-3); the code default
  stays ON.

## D-2026-12-01-1 — WITHDRAWN (not a user decision): vNext filter v2 (R6) free sphere 0.20 m, with a start-up scan

- **Withdrawn the same day.** The user's quote was a request for an explanation, not an approval (next message:
  "이게무슨말이야?"). The entry below is kept as a record of the misreading; nothing was implemented under it. The radius
  stays open until the user decides.

- **Source (user, 2026-12-01).** The user quoted the recommendation "0.20 m는 X1에서 오판이 없었지만, 지도가 비어 있는
  출발 직후에는 앞으로 나가지 못합니다 … 제 추천은 0.20 m + 출발 시 제자리 회전으로 먼저 지도를 채우는 규칙입니다" in reply
  to the question about R6's free-sphere radius; read as approval of that recommendation.
- **Decision.** R6's free sphere (unknown/stale-free space treated as free around the vehicle) is 0.20 m, the vehicle's
  own radius. Because a cold map then blocks every forward start, the mode layer runs a start-up scan: rotate in place
  (yaw rate within the 90 deg/s cap) until a full turn has been observed, before any translation; the same scan is used
  after a map reset (VIO jump handling, RECOVER timeout).
- **Basis:** X1 sealed run (08 + addendum 09): with 0.60 m, obstacle points within 1.0 m were presented as traversable in
  5 of 28 episodes; with 0.20 m, 0 of 14,844 points in 0 of 28 episodes (scope in 09; not a collision bound).
- **Open:** map size M-b vs M-c (recommendation M-c), GPU approval for B0 and the Isaac reward-ordering check.

## D-2026-12-01-2 — vNext filter v2 (R6) free sphere 0.20 m, with a start-up scan (approved)

- **Source (user, 2026-12-01).** After an explanation of the term (the bubble around the vehicle that is assumed empty
  although unseen; 0.6 m hides never-seen bars beside the path, 0.2 m blocks a cold start) and the proposal "0.2 m with
  one full in-place turn at start-up to fill the map first": "어어 그ㅔ 방향이 맞는 것 같아."
- **Decision.** R6's free sphere is 0.20 m. The mode layer runs a start-up scan (rotate in place within the 90 deg/s cap
  until a full turn is observed, about 4 s) before any translation, and repeats it after a map reset (VIO jump handling,
  RECOVER timeout). Replaces the withdrawn D-2026-12-01-1.
- **Basis:** X1 sealed run (08 + addendum 09; scope there, not a collision bound).
- **Open:** map size M-b vs M-c; GPU approval for B0 and the Isaac reward-ordering check.

## D-2026-12-01-3 — vNext GPU runs approved: B0 smoke and the Isaac reward-ordering check; map size M-c

- **Source (user, 2026-12-01).** On the two open items (map size M-b vs M-c with the recommendation M-c; GPU approval for
  the B0 smoke and the Isaac reward-ordering check): "모두 승인. 다만 지도 크기는 무슨 말이야? 조금 더 설명해줄 수
  잇을까?" The term was then explained (blocks of the moving local map; 64x64 blocks, so block size sets the range;
  X1: all three sizes had no false-free point, M-c widest and cheapest, blocks 44 % vs M-b 38 % of free space).
- **Decision.**
  - GPU: the B0 smoke (VRAM, step time, T-GT3; minutes) and the Isaac scripted reward-ordering check with the planner-A
    baseline (about 1-2 h). Each still needs a committed preregistration before launch (AGENTS.md). The C1 training
    run is NOT covered; it gets its own approval after its preregistration.
  - Map size for the Isaac port: M-c (0.20 m voxels, 64x64x12, +-6.4 m), 78x58 depth. Revisit if the user prefers M-b
    after the explanation.


## D-2026-12-01-4 — Two classes of experiment: preregistration only for judgement runs; development runs need approval only

- **Source (user, 2026-12-01).** The user asked what a preregistration is and whether it is mandatory. The proposal was:
  - keep preregistration for judgement runs, whose results feed a claim or the paper (policy evaluation, baseline
    comparison);
  - drop it for development runs (debugging, sanity checks such as the reward-ordering check, short smokes). These
    still need run approval, and their results are recorded as development only.
  The user answered: "ㅇㅇ 이렇게 바꾸자. 그게 훨씬 시간 절감되겠네" ("Yes, let's change it to this; that saves a lot of
  time"). The trigger was the reward-ordering check, which needed three new dated files, reviews and approvals (v2, v3, v4).
- **Decision.**
  - **Judgement runs** (results cited as evidence for a claim, in EVIDENCE, the site or the paper): unchanged. They need
    a committed preregistration, independent pre-run and results review, and the user's approval for the run.
  - **Development runs** (debugging, sanity checks, smokes, tuning):
    - Need the user's GPU approval, which states the scope, and a short run plan in the WORKLOG or the run folder, both
      before launch.
    - Need no preregistration and no pre-run review.
    - Results are labelled `DEV` and are never cited as a gate pass, as evidence or as a claim.
    - Host-fault checks, memory/time caps, a clean committed source (no edits during the run) and raw preservation
      still apply.
  - A development result may motivate a judgement run. That run is then preregistered before it is measured.
  - PPO training (C1 and later) is a judgement-run input: its evaluation is preregistered. A training smoke may be a
    development run.
- **Applies now:** the Isaac reward-ordering check continues as a development run (v4 DEV). Its outcome is a C1 readiness
  signal, not an ORDER_PASS claim.
- **Supersedes** the "every GPU run needs a committed preregistration" wording of AGENTS.md for development runs; AGENTS.md
  is updated to point here.

## D-2026-12-01-5 — vNext target is a MOVING drone (1.0–1.5 m/s, GT-planned collision-free flight); our max speed 2.0 m/s; the static-target design is withdrawn

- **Source (user, 2026-12-01).** After the assistant had described the vNext FINAL approach as limited to a hovering
  target (spec §20.1 "track speed ≤ 0.2 m/s, else stay in OBSERVE") and the simulator target as static
  (`NAVRL_TARGET_SPEED_FINAL=0`): "아니 말도 안되는 소리야. 당연히 움직이는 표적으로 하고, 움직이는 표적은 gt 정보가
  있어서 절대 안부딪히고 비행한다고 말해놨던거 기억 안남? … 그래서 움직이는 표적에 대한 정보도 학습할 때 너무나도
  중요하다고 했잖아. 가만히 그자리에서 호버링하는거는 아무 쓸모가 없으니까"
- **Decision.**
  - **Target motion:**
    - The simulated target is the same quadrotor (earlier rule). It moves at a random speed in 0.3–1.5 m/s as first written, which the user then raised (follow-up below) to **1.0–1.5 m/s**, drawn uniformly per episode.
    - It plans its own collision-free flight with simulator ground truth, so it never hits an obstacle (the existing
      GT target route planner, `NAVRL_TARGET_ROUTE_MODE`).
    - It is cooperative: scripted or planned motion, no evasive manoeuvres toward or away from our vehicle.
    - Hovering-only targets are not the task.
  - **What is withdrawn:** the vNext spec §20.1 entry and abort rules "track speed ≤ 0.2 m/s / target speed > 0.2 m/s"
    and `PlannerConfig.final_target_vmax` as a FINAL gate. The FINAL approach, the STOP-HOLD and the success judgement
    must work relative to a moving target: hold the standoff (0.40 < centre distance ≤ 0.70 m, d* = 0.60 m, target
    visible with a clear line of sight) in the target's frame by matching its velocity, using relative velocity
    throughout.
  - **What is unchanged:**
    - Contact (≤ 0.40 m) and any obstacle collision are failures.
    - The vehicle never optimises toward contact.
    - A miss means a miss of the target only (D-2026-11-30-4).
    - Ground truth of the target may drive the target's own motion, supervision, reward, termination, the critic and
      metrics, never the actor's inputs.
  - **Learning:** target motion (velocity, motion while hidden) is a central learning signal. The world-model claim's
    target-presence prediction must model where a moving target goes while unobserved.
- **Consequences to rework:**
  - spec §20.1/§21 FINAL definitions;
  - the planner-A FINAL hold and latch (relative frame);
  - the outcome judge's stop condition (relative speed);
  - the presence-belief motion model (speed bound 1.5 m/s);
  - the C1 launcher (`NAVRL_TARGET_SPEED_FINAL=0` pin) and the wrapper's allowed target settings;
  - the reward-ordering scripted controls (static-target assumptions);
  - the B0/ordering evidence, which covered the static target only, and its limits.
- **Follow-up (user, same day).**
  - Target speed. Asked what "0.3 is too slow, set 1 m" referred to, the user chose "표적 1.0–1.5 m/s 랜덤" (target
    1.0–1.5 m/s, random).
  - Our speed. To follow at the 0.6 m standoff our vehicle must be faster than the target. The user chose "최대 2.0 m/s로
    상향 (권장)" (raise the maximum to 2.0 m/s, recommended).
  - So the vehicle's horizontal maximum becomes 2.0 m/s (`NAVRL_MAX_VELOCITY`, which is also the action scale and an
    observation normaliser, so it changes before C1 training). The OBSERVE and FINAL caps rise to follow a 1.5 m/s target
    with margin. The vertical caps and the 90 deg/s yaw cap are unchanged. PX4 v1.17.0 allows 12 m/s horizontally;
    2.0 m/s is our own clamp.

## D-2026-12-02-1 — The world model includes imitation: real-drone motion imitation (ETH ds5) and expert-flight imitation (teacher-student)

- **Source (user, 2026-12-02).** On the ETH ds5 extracted video kept on disk: "이거를 해놓은 이유는 우리가 월드모델 하면서
  imitation thinking까지 껴서 하자고 한거였는데? 다시 생각해봐" ("The reason we set this up was that we agreed to include
  imitation thinking in the world-model work. Think again"). No repository record of that plan existed; the vNext
  world-model draft had omitted it. Asked which imitation was meant, the user chose both: "① 실제 드론 움직임 모방"
  (imitating real drone motion) and "② 전문가 비행 모방 학습" (imitation learning from expert flight).
- **Decision.**
  - **Real-drone motion imitation.** Real flight trajectories train the world model's target-motion component, which
    predicts where a hidden moving target goes. ETH ds5 drone0 has about 187 s of GT pose with synchronised fixed-camera
    video (https://github.com/CenekAlbl/drone-tracking-datasets, commit `2c857c97`, CC BY-NC-SA 4.0). The same
    statistics are used to make the simulated target's motion realistic.
    - Limits: ETH cameras are fixed on the ground, not on board. It is one flight, so its views are not independent
      replications.
  - **Expert-flight imitation (teacher-student).** A privileged expert, planner A with simulator ground truth, flies
    the task. Its demonstrations train or warm-start the camera-only policy. The world model can learn from the same
    rollouts.
    - Ground truth is used only by the teacher and for supervision, never as the student's input (observation contract).
  - Both enter the world-model plan alongside the joint occupancy + target-presence predictor (D-2026-12-01-5 moving
    target; claim drafts in `~/motar_tmp/vnext_20261201_codex/claim_wm/`).
  - Keep `datasets/eth_ds5` and `datasets/eth_ds5_cam0_extracted`; they are not deletion candidates.

## D-2026-12-02-2 — Central claim W, C1′ (expert imitation → PPO), 1 s success hold, items to add before C1′ (from the gap audit)

- **Source (user, 2026-12-02).** The answers below followed the full gap audit
  (`~/motar_tmp/vnext_20261201_codex/gap_audit/GAP_AUDIT.md`: 59 requirements; 25 reflected, 20 partial,
  4 contradicted, 3 missing).
- **Decisions.**
  - **Central claim (claim W):** "짧게 … 이대로 확정 (권장)" (confirm as is, recommended).
    - Jointly predicting unobserved occupancy and an obstacle-bounded, learned motion of the hidden target finds a
      hidden moving drone faster (M1, first detection) and re-acquires it faster after loss (M2), with collisions not
      increased.
    - Tested with the 2×2 scene factorial (obstacle structure × target-motion correlation with structure, plus a
      density-preserving shuffle control) and an adversarial-predictor safety arm.
    - Drafts: `~/motar_tmp/vnext_20261201_codex/claim_wm/*_v2.md`, not yet reviewed.
  - **C1 becomes C1′:** "C1′: 전문가 모방 → PPO (권장)" (expert imitation, then PPO; recommended).
    - BC, then DAgger from a privileged GT teacher (planner A + GT), then PPO.
    - In SEARCH the teacher gets the GT map and the student's belief, never the GT target.
    - GT is never a student input.
  - **Success judgement:** "짧게 유지한 뒤 성공 (예: 1초)" (succeed after a short hold, e.g. 1 s).
    - Within 0.60 m, with the target visible and a clear line of sight, the rule stop engages. The vehicle then follows
      the moving target for **1 s** without contact (> 0.40 m) and within the band; that is SUCCESS and the episode
      ends.
    - Replaces the 2 s hold.
  - **Added before C1′:**
    - "합격 기준 숫자화" (numeric acceptance criteria). The first draft (collision ≤ 20 %, success clearly above 50 %)
      was rejected by the user: "합격 기준은 다시 정의해. 숫자 다시" ("Redefine the acceptance criteria. New numbers").
      The user then chose "균형안 (권장)" (the balanced set, recommended). For the judgement evaluation with the moving
      target (1.0–1.5 m/s):
      - **success ≥ 70 %** (within 0.60 m, 1 s hold);
      - **obstacle collision ≤ 5 %**;
      - **target contact (≤ 0.40 m) ≤ 2 %**;
      - **collision ≤ 10 % with the filter OFF**;
      - **filter intervention share ≤ 10 %**.
      The C1′ preregistration fixes the confidence-bound form.
    - "표적 형상을 실제 드론으로" (real target shape): a quadrotor-shaped target with the measured frontal width
      0.165–0.222 m instead of the 0.30×0.30×0.10 m box, and depth see-through of the thin body.
    - "하늘 가짜 depth + 동적 장애물" (false sky depth and dynamic obstacles): sky false-depth modelling (D-2026-11-13-1)
      and moving obstacles.
  - **Left for before real flight:** VIO jump injection and uneven ground. They were not selected now.
- **Also from the gap audit, already implied by earlier user statements; to be fixed without a new decision:**
  - vehicle dynamics and motor randomisation are allowed in vNext (11-06 "모터 스펙도 학습해야함(랜덤화)" (the motor
    specs must also be learned, randomised); D-2026-11-30-1), centred on the measured vehicle;
  - the C1 launcher's GPU display cap uses the measured-baseline rule;
  - spec text: remove the static-target and ≤ 0.2 m/s wording;
  - real-vehicle gateway `vxy_max` 1.5 → 2.0 to follow the simulator (vehicle-team change);
  - the public site's target and speed text.
- **Open, for the user or the vehicle team:** RC-loss action (the user suggested landing; the vehicle team kept RTL with a
  30 m climb); a camera+LiDAR comparison arm; daily publish deferred for disk.
- **Amended (2026-12-04 to 2026-12-09).** For new runs, the success item is judged under watch_v1 (D-2026-12-07-2); the
  target-contact item reads TARGET_COLLISION, centre distance ≤ 0.30 m (D-2026-12-04-3, D-2026-12-04-4); the collision
  bar of new plans is CRASH plus TARGET_COLLISION ≤ 10 % at each density (D-2026-12-09-1); the gateway item is carried
  out by D-2026-12-09-2.

## D-2026-12-02-3 — Target appearance motion: virtual (kinematic) target with computed tilt and about 5° wobble

- **Source (user, 2026-12-02).** The options explained to the user:
  - **Virtual target.** The wrapper moves the target along its GT route. Its tilt is computed from its acceleration as
    θ = atan(a/g): about 5.8° at the 1.0 m/s² acceleration limit and 6–13° in turns at 1.5 m/s. A small wobble is added.
  - **Physical target.** This needs the pursuer switched to ref5in in the existing code.

  The user first leaned towards the physical target ("4번은 B로 하는데 맞지 않나? 실제처럼 기울고 흔들려야되는데"; "for
  item 4 we pick B, right? It should tilt and wobble like the real thing"). After the numbers, the user said: "1~2도는 너무
  짧은거 같은데? 5도 정도로 해놓는게 어때?" ("1–2° seems too little. How about about 5°?")
- **Decision (interpreted; the user may revise).** Keep the virtual target. Render it with the acceleration tilt
  atan(a/g), and add random attitude wobble of about 5° amplitude, the user's value, replacing the assistant's 1–2°
  guess. Smooth the route corners that produced 7.9 m/s² spikes (about 39°). Keep the acceleration limit at 1.0 m/s²: the
  ETH ds5 drone0 median acceleration is 0.77 m/s² at a 2.97 m/s median speed (DEV statistics).
- **Also decided (same exchange):**
  - Target keep-out radius outside FINAL: compare 2.0 m against 1.2 m on the CPU bench before choosing ("2번은
    cpu벤치로 검증"; "verify item 2 on the CPU bench").
  - PPO action std: keep the real-unit exploration at 0.45 m/s, i.e. normalised 0.225 at 2.0 m/s ("3번은 권장대로";
    "item 3 as recommended").

## D-2026-12-02-4 — Claim framing: self-built map in an unknown environment; how unknown space enters the target belief; no prior on obstacle density or its uniformity

- **Source (user, 2026-12-02).** Full-text prior-work check: `~/motar_tmp/vnext_20261202_claude/SOTA_FULLTEXT.md`.
  - The closest works:
    - Hague & Wolek, arXiv 2511.07822: a known 3D map, a hand-designed road-network Markov motion model.
    - RPF-Search, arXiv 2503.02188: a ground robot with 2D LiDAR, an online map, Dijkstra × v_max gating.
  - Claim W as worded had no component that is new on its own. The user chose option B (the system and its evaluation
    as the contribution) and asked: "지도를 몰라서 비행할때 스스로 맵을 만든다는 거는 겁나게 큰 차이 아닌가?" ("Isn't
    building its own map while flying, because it doesn't know the map, a huge difference?")
  - The assistant's sharpened framing: with a narrow-FOV camera only, much of the space around the target stays unknown,
    so the key question is how unknown space enters the target-motion belief: optimistic (free), pessimistic (blocked) or
    predicted occupancy.
  - The user: "어어 딱 그건데? 점유 예측을 스스로 하는거지. 다만 현재 환경의 밀도를 모르고 그 밀도가 균일한지
    안균일한지 이런거에 대한 정보는 하나도 없다고 생각하면 됨." ("Yes, exactly that. It predicts occupancy by itself.
    But assume it has no information at all about the current environment's density, or whether that density is
    uniform.")
- **Decision.**
  - **Claim:** flying with only a narrow-FOV camera in an environment with no prior map, on the incomplete map it builds
    itself, the vehicle finds a moving drone that starts hidden (M1), re-acquires it after loss (M2) and holds a
    non-contact standoff.
    - Core question: how unknown space enters the target-motion belief. Optimistic (unknown = free, RPF-like), pessimistic
      (unknown = blocked) and self-predicted occupancy are compared. A known-map oracle (Hague-like) is the upper reference.
    - The predictions stay isolated from the safety decisions; the adversarial-predictor arm shows this.
  - **No density prior:** the agent is given no information about the environment's obstacle density or whether it is
    uniform. Not as an input, a parameter, a curriculum label or an episode flag.
    - Any density or structure estimate must be inferred online from its own observations.
    - Training and evaluation must randomise density (sparse to dense) and heterogeneity (uniform, clustered, walls,
      mixed regions within one episode) without exposing them.
    - Evaluation reports results stratified by these hidden factors.
    - Ground-truth density may be used only for evaluation strata and the critic, never for the actor.
- **Consequences:**
  - The WM-0/WM-2 design adds the three unknown-space treatments plus the oracle.
  - The scene generator must cover hidden density and heterogeneity (it extends the 2×2 factorial).
  - The C1′ environment contract must randomise density without exposing it.
  - The "teacher-privilege matching" and "joint prediction" items are no longer claimed as new.

## D-2026-12-02-5 — Target motion limits: turn rate ≤ 45 °/s, total acceleration ≤ 1.0 m/s² including corners, visible tilt ≈ acceleration tilt + 5° wobble

- **Source (user, 2026-12-02).** Shown the ETH-vs-sim path-shape comparison (`~/motar_tmp/vnext_20261202_claude/RESULTS.md`
  Task B):
  - target heading rate: ETH p99 44 °/s against 125–216 °/s peaks at the simulated route corners;
  - tilt atan(a/g): ETH measured max 16° against 37° in the simulation.

  The user: "이거를 그러면 제한을 걸어야겠네. 급선회같은경우는 우리 60도로 제한 건거 아니었어?" ("Then we need to put
  limits on these. Didn't we limit sharp turns to 60°?") It was clarified that 60 → 90 °/s (D-2026-11-30-6) is our own
  vehicle's yaw-rate cap; the target's path had no turn-rate limit.
- **Decision (recommended values, user asked to limit):**
  - Simulated target heading-rate cap: **45 °/s** (ETH p99).
  - Total acceleration cap: **1.0 m/s²** on the velocity-vector change, corners included. This removes the corner
    spikes; the acceleration tilt is at most 5.8°.
  - Corners: slow down beforehand and take them as fillets (tracking margin 0.75 m).
  - Rendered tilt: atan(a/g) plus about 5° wobble (D-2026-12-02-3), about 11° at most, within ETH's measured 16°.
  - No hover stop at route ends; straight legs of about 3.5–9 s. These are DEV calibration values from ETH (one flight;
    limits in RESULTS.md).
  - Our vehicle keeps its 90 °/s yaw cap, twice the target's turn rate.

## D-2026-12-02-6 — World-model focus moves from occupancy prediction to hidden-target motion prediction (after WM-0)

- **Source (user, 2026-12-02).** WM-0 DEV result (`~/motar_tmp/vnext_20261202_claude/wm0/out/WM0_TABLES.md`): 400 scenes,
  0 errors, density and structure hidden. M1 = time to first detection, M2 = time to re-acquisition.

  | Arm | M1 RMST | M2 RMST |
  |---|---|---|
  | Optimistic, unknown = free | 43.1 s | 12.8 s |
  | Exact GT occupancy | 43.5 s | 14.0 s |
  | Known map | 43.5 s | 13.9 s |
  | Pessimistic, unknown = blocked | 60.5 s | 24.8 s |
  | Current-code isotropic diffusion | 43.6 s | 21.0 s |
  | True target generator | 32.8 s | 9.4 s |

  - Even a perfect occupancy predictor showed no gain over optimistic (M1 contrast +0.5 s [−1.9, +2.8]) in any density or
    structure stratum.
  - Knowing where the target goes gave −24 % on M1 and −27 % on M2. Obstacle-gated motion beat isotropic diffusion by
    8.2 s on M2.

  The user: "숨은 표적의 움직임 예측으로 가." ("Go with predicting the hidden target's motion.")
- **Decision.**
  - The claim's learned component becomes hidden-target motion prediction, not occupancy prediction.
    Unknown-as-free stays the deployed occupancy treatment unless later evidence shows otherwise.
  - **Proposed method order:**
    - A. A non-learned goal-inference particle filter: particles carry position, velocity and goal, plan routes on the
      vehicle's own map under the target motion limits, and use the exact null-detection update.
    - B. A learned goal/route prior inside A, where real-drone motion imitation enters (D-2026-12-02-1).
    - C. Direct heatmap forecast, as an alternative.
    - D. The obstacle-gated heading-persistent chain: the current best baseline, RPF-Search-like.
  - **Required, to avoid learning our own generator:**
    - the simulated target gets several behaviour families: goal-directed, patrol, wander, wall-following, ETH-shaped;
    - evaluation uses held-out behaviour families;
    - real target-drone flight logs are sought if available.
- **Limits:** WM-0 is a 2-D grid with a noiseless sensor and one viewpoint rule. The generator oracle knows the
  simulator's own rules. The decomposition arms were not run (usage limit).

## D-2026-12-02-7 — Main method: a hybrid structured–learned network for hidden-target motion (goal-conditioned neural motion filter)

- **Source (user, 2026-12-02).** The user asked: "A와 B를 일정 부분 섞어서 새로운 신경망을 만들 수는없나?" ("Can't we mix
  A and B to some extent and build a new neural network?") The assistant proposed a goal-conditioned neural motion filter.
  The user: "어어 주력 방법으로 가자. 진행해줘" ("Yes, let's make it the main method. Go ahead.")
- **Decision: the main method is a network with three parts.**
  1. A learned goal-prediction network gives a goal heatmap from the vehicle's own map, the belief and the recent track.
  2. A differentiable route-planning layer turns each goal into obstacle-aware motion on the own map (the structure of
     method A, made differentiable). A learned behaviour residual covers deviations from the shortest path (wander,
     patrol, wall-following).
  3. The exact null-detection Bayes update is kept, not learned, so the output stays a calibrated probability for
     viewpoint selection.

  It is trained end to end on simulated rollouts. The loss is the probability given to the true target position over a
  horizon after loss.
- **Comparisons that carry the claim:**
  - A, structure only, no learning;
  - C, a pure network without structure;
  - the hybrid;
  - all on held-out maps and held-out target behaviour families;
  - the true-generator oracle as the upper reference.

  The claim is supported only if the hybrid beats both A and C on unseen maps and behaviours, with collisions unchanged.
- **Order:**
  1. Method A as the baseline and the skeleton of parts 2 and 3.
  2. Target behaviour families.
  3. The hybrid in the WM-0 2-D environment (CPU).
  4. A prior-work check of the combination. Differentiable filters and differentiable planners exist separately; the
     combination for hidden moving-target search under null observations on a self-built map was not found so far.
     It needs a dedicated check before any novelty claim.


## D-2026-12-02-8 — Publish vNext to main manually; keep the existing cron configuration

- Source: the user authorizes completion of the pending vNext GitHub main publication and answers the
  automatic-publication question: “당분간 수동 공개, cron 설정 유지” (temporary manual publication; retain cron).
- Decision: this authorized publication fast-forwards GitHub `main` to a checked vNext commit using plain push.
  No new remote branch, force push, cron edit or camonly/s2b branch movement is authorized.
- The existing camonly/s2b cron remains configured. Once main advances beyond that branch, its fast-forward
  guard is expected to refuse publication until a future authorized synchronization. A refusal does not
  authorize changing cron, bypassing the guard or rewriting either branch.
- Publish checks remain mandatory against the exact commit being pushed; an earlier dry-run does not cover
  later source changes. This records authorization and operating policy, not a completed push.


## D-2026-12-02-9 — Retain the target velocity-heading rate cap at45 degrees/s

- Source: after the ETH implementation was identified as velocity-heading rate, the user explicitly selects
  “속도 방향45°/s 유지” (retain45 degrees/s for velocity direction).
- Decision: D-2026-12-02-5's45 degrees/s cap remains on the direction of the actual velocity vector, including
  corners. It is not reinterpreted as a body-yaw-only cap to permit faster trajectory turns.
- The total velocity-vector acceleration cap remains1.0m/s². Body attitude rendering remains acceleration tilt
  atan(a/g) plus approximately5-degree wobble. This decision approves the interpretation, not a TM-v2 gate result.
- Local evidence: ETH `taskB/shape_stats.py` derives heading rate as `(vx*ay-vy*ax)/|v|²` from position derivatives;
  WM-0 2-D and repository motion implementations also cap velocity direction. The takeover audit records exact paths.

## D-2026-12-02-10 — Publication only on the user's request; the cron daily publish is switched off

- **Source (user, 2026-12-02).** "github and cron설정은 다시 하자. 내가 알아서 공개해달라고 할게. … main에 공개해 이제."
  ("Let's redo the GitHub and cron settings. I'll ask for publication myself. … Publish to main now.")
- **Decision.**
  - The cron daily publish (D-2026-11-29-1) is switched off by commenting out its crontab line. The original line is
    kept in `~/motar_tmp/daily_publish/crontab_line_disabled_20261202.txt`.
  - GitHub `main` is published only when the user asks. It uses the same guarded `daily_publish.sh` checks with
    `MOTAR_PUBLISH_BRANCH=vnext/dev`, followed by a plain fast-forward push.
  - Supersedes the "cron unchanged" part of D-2026-12-02-8.
  - **Publication now:** authorised. The PUBLIC_CPU suite timeout in the operator copy of the script is raised from
    3,000 s to 7,200 s, because the vnext suite exceeded 3,000 s at 75f6caf (`public_cpu_suite_incomplete`, not a
    test failure). All other checks are unchanged.

## D-2026-12-03-1 — GPU runs no longer need a per-run user approval

- **Source (user, 2026-12-03).** "승인. gpu승인 내가 꼭 해야된다는 조항 agents에서 삭제해줘" ("Approved. Delete the clause in
  AGENTS that says I must approve GPU runs"). The same message approved the hybrid-NMF GPU training on the accepted
  WM-0 v4 data.
- **Decision.** AGENTS.md no longer reserves GPU training or evaluation for a per-run user approval. Supersedes the
  per-run GPU approval in D-2026-11-04-1 and D-2026-12-01-4 (the experiment classes of D-2026-12-01-4 stay).
- **Kept.** Judgement runs need a committed preregistration and an independent review before execution; DEV runs need
  a run plan before launch and are labelled DEV; caps, `timeout -k`, kernel fault counts, verified launch, tree freeze;
  every GPU run is reported. Push, main merge, changing Frozen Policy F or checkpoints, entering the next gate of a
  staged plan and real flight stay reserved for the user.

## D-2026-12-04-1 — Target generator v5 = WM-0 v4 + H1 data repair, scope-limited acceptance; H11 becomes a disclosed limit

- **Source (user, 2026-12-04).** "(b)로 진행하고 너가 진행해" ("Proceed with (b), and you carry it out"), answering
  option (b) of `docs/evidence/vnext_2026-11-30/open_issues/ISSUE_target_generator_feasibility_2026-12-03.md`.
- **Decision.**
  - Generator v5 (lineage TM-v4) = the WM-0 v4 generator, unchanged (`~/motar_tmp/vnext_20261202_claude/wm0_v4/`),
    plus the reviewed H1 data-only repair of `motar_vnext/wm/nmf/data.py` (`_apply_start_B` redraws within
    `start_admissible_mask`; source root `~/motar_tmp/vnext_codex_takeover_20261203/source_h1_r1`, patch
    `hybrid_nmf_runtime/H1_DATA_REPAIR_r1.patch`, real-seed check `hybrid_nmf_runtime/H1_REAL_SEEDS_2026-12-04.json`).
  - v4 keeps its TM3_REJECT verdict. No committed v4 record, preregistration or raw result is rewritten.
  - H11 (corr=C goal-mass retention ≥ 0.90) is not met and becomes a **disclosed limit, not a gate**. corr=C is
    redefined in scope as "obstacle-structure-following goals reachable by a target that never stops" (speed ≥
    0.525 m/s in dense zones, 45 °/s, ≤ 1.0 m/s², clearance ≥ 0.20 m).
  - No change to the motion rules and no "visit within d m" redefinition (option (a) not taken).
  - Acceptance follows `hybrid_nmf_runtime/TMV4_WM0V5_ACCEPTANCE_PLAN_2026-12-04.md`: the TM-v3 hard criteria and
    thresholds, H1 = 2052/2052 seeds, unknown counters never counted as 0, and a descriptive characterisation of the
    excluded corr=C goal mass. Adoption for the NMF runner still needs an independent review.
- **Alternatives.** (a) count a goal as visited within d m; (c) relax a motion rule (lower floor, higher turn rate,
  smaller clearance).
- **Reason.** Under the user's motion rules about 30 % of corr=C goal mass lies in pockets that a never-stopping
  target cannot enter and leave (measured upper bound 0.69 on 40 scenes for this lattice design). Every other hard
  criterion of v4 passed.
- **Impact.** corr=C results from v5 data describe the in-scope goals only; the excluded mass and its kind of place
  are reported with every v5 result. Supersedes nothing; the motion rules D-2026-12-01-5, D-2026-12-02-5 and
  D-2026-12-02-9 stand.
- **Reversal.** A user decision (for example option (a) or (c)).

### Note to D-2026-12-04-1 (appended 2026-12-04, wording correction after the v5 scan review r1)

- The scope wording above ("goals reachable by a target that never stops") is stronger than the evidence (independent
  review r1, P2-1). Cite it as: corr=C in v5 covers the obstacle-structure-following goals **that WM-0 v4's lattice can
  enter and leave under these rules**. The 0.69 bound is a measured design bound of this lattice on 40 scenes
  (v4 review: 0.693 / 0.687 / 0.648), not a property of every never-stopping target.
- The excluded goals are the densest, narrowest and most occluded ones; they are never goals but are still traversed.
  The decision itself, the motion rules and the label are unchanged. Details:
  `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/TMV4_WM0V5_AMENDMENT_2026-12-04.md`.

## D-2026-12-04-2 — vNext success hold uses relative speed ≤ 0.3 m/s; contact is reported, not a failure; target flies smooth pre-planned routes; v5 adopted for the NMF

- **Source (user, 2026-12-04).** After the agent showed that the 0.15 m/s relative-speed hold condition was carried
  over from the static-target rule (D-2026-11-30-2) and never re-decided for a moving target:
  - "이거는 수정하자. 상대속도 0.3m/s정도면 충분해."
  - "접촉 저거는 실패로 안해도 될 것 같아. 만날 수도 있으니까 그 부분은 괜찮은 것 같아."
  - "실제 표적 드론의 비행 방식은 정해진 경로를 부드럽게 나는게 일단. 나중 추후에 곡예비행은 생각해놓는걸로."
  - On making the target avoid our vehicle: "표적 드론은 우리 드론이 어떻게 날아오는지 어떻게 알아? 그 부분은 조금
    어려운 것 같은데."
- **Decision.**
  - **Success hold:** after the rule stop (within 0.60 m, target visible with a clear line of sight, D-2026-11-30-7),
    SUCCESS needs a 1 s hold within 0.70 m centre distance, target visible, with relative speed **≤ 0.30 m/s** (was
    0.15 m/s). Applies to new runs only; results recorded with 0.15 m/s stay as recorded.
  - **Contact (centre distance ≤ 0.40 m) is no longer a failure outcome.** It is reported separately on every episode,
    with who closed the distance (target or our vehicle). Unchanged: nothing may reward or induce contact (standing
    rule: contact induction is outside the design), the safety filter and the rule stop keep their 0.40 m keep-out,
    and any obstacle collision is still CRASH, judged first.
  - **Real target flight:** smooth pre-planned routes at 1.0–1.5 m/s. This is what the current motion rules model
    (D-2026-12-01-5, D-2026-12-02-5, D-2026-12-02-9), so they stand. Aerobatic / sharp-manoeuvre targets are deferred.
  - **The target does not avoid our vehicle** (not pursued now; it would need our state to be shared with the target).
  - **Generator v5 is adopted for NMF training** (D-2026-12-04-1; independent review PASS_WITH_LIMITS,
    `hybrid_nmf_runtime/TMV4_WM0V5_REVIEW_r1.md`), since the real target flies the smooth routes v5 models.
- **Reason.** A moving target with a 2-step command delay cannot be matched to 0.15 m/s within 1 s; 7 of 28 dense-scene
  post-acquisition failures broke the hold at a median 0.18 m/s (motar-5la.39). All three recorded contacts were the
  target flying into our vehicle.
- **Impact.** `motar_vnext/outcome_reward.py` and the teacher bench use 0.30 m/s and a CONTACT flag instead of a
  contact failure for new runs; earlier DEV numbers are not re-labelled in place.
- **Reversal.** A user decision.
- **Amended (2026-12-07).** New runs use watch_v1, which has no relative-speed hold (D-2026-12-07-2). The contact
  report stays.

## D-2026-12-04-3 — Vehicle–target collision fails at centre distance ≤ 0.30 m (replaced by the measured vehicle size)

- **Source (user, 2026-12-04).** Answering how close is still acceptable now that contact is reported rather than
  failed (D-2026-12-04-2): the user first proposed 0.2 m ("완전 충돌은 안되지. 접근하는거니까. … 0.2m 이내로 들어오면
  실패로 하는거는 어때?"), the agent showed that two identical vehicles with a prop-included width of about 0.30 m
  already touch at about 0.30 m centre distance (0.36 m diagonally, D-2026-11-30-2 caveat), and the user chose
  "0.30 m(실측으로 교체)로 할지, 이거로 진행해."
- **Decision.**
  - Centre distance **≤ 0.30 m** (simulation: overlap of the two collision shapes) is a **failure**
    (TARGET_COLLISION), judged right after obstacle CRASH and before success.
  - 0.30 m < distance ≤ 0.40 m is a reported close approach (CONTACT flag of D-2026-12-04-2), not a failure.
  - The 0.30 m value is provisional: it is replaced by the vehicle team's measured prop-tip reach (request R5-3)
    when that arrives.
  - Unchanged: safety filter / rule-stop keep-out 0.40 m; nothing rewards or induces contact.
- **Amends** D-2026-12-04-2 (contact was "no longer a failure" at any distance).
- **Reversal.** A user decision or the R5 measurement.

## D-2026-12-04-4 — Hold restart on contact, target-collision gate ≤ 2 %, −15 collision reward, small penalty inside 0.40 m

- **Source (user, 2026-12-04).** On the four open details after D-2026-12-04-2/-3 ("1초 유지 중 접촉 시 다시 세기,
  '충돌 ≤ 2 %', 보상 −15, 0.30–0.40 m 작은 벌점"): "오케이 이대로 진행해."
- **Decision.**
  1. A contact step (centre distance ≤ 0.40 m, point or swept) during a running SUCCESS / SAFE_MISS hold restarts the
     hold; contact never ends the episode and does not block a later SUCCESS (as implemented in 120414f8/ca97ec90).
  2. Spec §23.3 "target contact ≤ 2 %" (teacher DEV gate and student acceptance) now means **TARGET_COLLISION
     (≤ 0.30 m) ≤ 2 %**; the 0.30–0.40 m contact flag is reported as a rate only.
  3. TARGET_COLLISION terminal reward stays −15.
  4. A **small shaping penalty** applies while the centre distance is in (0.30, 0.40] m, so the policy itself learns
     not to close in (the safety filter stays an auxiliary backstop, user rule of 2026-11-25). It must stay well below
     the success reward and the −15 collision reward; its value is set in the reward design and recorded.
- **Reversal.** A user decision.
- **Superseded in part (2026-12-08).** The 2 % value of item 2 is now 10 % (D-2026-12-08-3); the definition
  (TARGET_COLLISION, centre distance ≤ 0.30 m) and items 1, 3 and 4 stay.

## D-2026-12-04-5 — Repository cleanup 2026-12-04: guide documents follow the vNext line, indexes, WORKLOG frozen by month; B1-R kept

- **Source (user, 2026-12-04).** "results삭제해. 그리고 전체적인 지금 레포 정리 한번 하자. 너무 정신없는거같아."
  (delete the untracked results — [results prune record](cleanup/results_prune_2026-12-04/RESULT.md) — and tidy the
  whole repository; it feels chaotic). Old worktrees and branches:
  "어어 정리해. 워크트리부터 정리하자. 논문 인용 폴더는 남기자"
  (source `~/workspaces/aerial_gym_ws/worktree_preserved_20261204/REMOVAL_SOURCE.md`). After the read-only survey
  `~/motar_tmp/repo_cleanup_survey_20261204/PROPOSAL.md`: "맨 아래 권고대로 진행. B1-R기준선은 일단 지우지말자"
  (proceed as recommended at the bottom; do not delete the B1-R baseline for now).
- **Decision.**
  - Guide documents (AGENTS, CLAUDE, OPERATIONS, PROJECT_STATE, README, ROADMAP, HISTORY, the Cursor rule) follow the
    current line: research on `vnext/dev`, publication on request (D-2026-12-02-10), GPU runs per D-2026-12-03-1.
  - **D1:** the commit-rule line of `CLAUDE.md` says publish = `main`, research = the branch `docs/PROJECT_STATE.md`
    names. This edits a path-contract file; the line keeps `커밋/푸시 전` and `main`, so `tests/test_branch_policy.py`
    still passes, now reading `main` as the publishing branch rather than a shared working branch.
  - **D2:** `tools/daily_publish.sh` stays as the guarded publication tool; its cron mode is retired.
  - **D3 (option B):** July to November 2026 of `WORKLOG.md` are frozen byte for byte in `docs/worklog/`; `WORKLOG.md`
    keeps December onward. Together they are the append-only chronology. Applied as a separate step with every other
    session stopped.
  - **D5:** the dated vNext addenda move from the end of `EXPERIMENTS.md` to
    `evidence/vnext_2026-11-30/LINEAGE_NOTES.md`.
  - **D6:** the 2026-09 navrl skill is retired to `docs/archive/agents/claude-navrl/`. **D9:** the S2b part of
    `tests/test_camera_runtime_cams3w.py` now skips and is not repointed. **D10:** the stale
    `MOTAR-mt-p1-research.code-workspace` is deleted.
  - Indexes in place, no moves: `LINEAGES.md`, `tools/README.md`, the decision index at the top of this file.
  - **Not approved:** moving the ten movable top-level documents, branch operations, deleting B1-R
    (`results/b1r_classical_baseline_v1` and its evidence stay).
- **Reason.** The confusion came from stale guide text, not from the number of files; most records are bound by tests,
  receipts or path contracts, so they are indexed in place (D-2026-10-31-1).
- **Sources.** [`cleanup/repo_cleanup_2026-12-04.md`](cleanup/repo_cleanup_2026-12-04.md); plan
  `~/motar_tmp/repo_cleanup_20261204/PLAN.md` and its independent review (`review_r1/`).
- **Reversal.** A user decision; each step is its own commit, undone with `git revert`.

## D-2026-12-04-6 — All training runs on the GPU; evaluation may run on the CPU; the vNext bench/teacher gets a GPU-batched path

- **Source (user, 2026-12-04).** After being told that the vNext teacher bench runs on the CPU (8 environments per run,
  about 1.4 s per 10 Hz control step) and why (per-environment Python decision logic with 43 CPU synchronisation
  points; correctness-first bench; byte-exact CPU reproduction; the TF32 hazard):
  "아니 모든 것을 다 gpu에 맞춰. 평가하는거는 cpu로 하면되는데 학습 돌리는거는 무조건 gpu로 해야지"
  (fit everything to the GPU; evaluation can run on the CPU, but training must always run on the GPU).
- **Decision.**
  - Every training run uses the GPU: PPO, NMF/predictor training (all arms, including those previously given CPU
    lanes), behaviour cloning / DAgger student training, and the teacher rollouts that generate training data.
  - Evaluation (cohorts, gates, CPU replays) may stay on the CPU, where byte-exact reproduction is the reference.
  - The vNext bench and teacher (`motar_vnext/bench.py` and its teacher stack) get a GPU-batched path: all
    environments and rays as tensor operations, no per-step host synchronisation in the hot loop, many environments
    per run. The CPU path stays as the reference.
  - The GPU path is adopted only after an equivalence check against the CPU reference on identical scenes (TF32 off,
    exact difference norms for clearance; AGENTS "TF32 in distance checks"), with the decision-level agreement and any
    residual differences recorded. GPU and CPU cohorts are not paired episode by episode unless the scenes are made
    identical.
- **Unchanged.** One GPU job at a time unless a plan says otherwise; memory caps, `timeout -k`, kernel fault counts;
  run plan (DEV) or reviewed preregistration (judgement) before launch (D-2026-12-03-1).
- **Reversal.** A user decision.

### Note to D-2026-12-04-6 (appended 2026-12-04, same evening): evaluation also defaults to the GPU

- **Source (user, 2026-12-04).** After the cohort probe showed the unmodified bench at 205 bars running 7.9 env-steps/s
  on one CPU core, 31.0 on CUDA with N=8 and 154.7 on CUDA with N=64 (TF32 off, kernel faults 0;
  `~/motar_tmp/vnext_newrule_cohort_20261204/probe/PROBE_SUMMARY.json`): "어어 그러면 지금 다 당장 바꿔"
  (then switch everything now).
- **Amendment.** Evaluation runs (cohorts, NMF evaluation, gates) also default to the GPU with batched environments.
  The CPU stays the reference only for equivalence checks and byte-exact reproduction of earlier records; a CPU
  evaluation needs a stated reason in its plan. GPU and CPU cohorts are not paired episode by episode unless the scenes
  are made identical. The other conditions of D-2026-12-04-6 are unchanged.

## D-2026-12-04-7 — SAFE_MISS does not end an episode while the drone is still closing on the target

- **Source (user, 2026-12-04).** After the FINAL diagnosis (`imitation_engineering/FINAL_DIAG_2026-12-04.md`, branch
  `vnext/final-diag`) showed that all three normal-arm SAFE_MISS outcomes at 205 bars, seed 102, fired while the
  teacher was still closing (for example env 45: 0.85 → 0.71 m, closing command ≥ 0.09 m/s, relative speed ≤ 0.24 m/s),
  the agent recommended "다가가는 중에는 SAFE_MISS로 끝내지 않는다"; the user answered "권장" (take the recommendation).
- **Decision.** The SAFE_MISS hold, in (0.70, 0.85] m, counts a step only if the drone is not closing on the target:
  range rate ≥ −0.05 m/s (provisional threshold, to be checked against the recorded cases). A closing step restarts the
  SAFE_MISS hold and the episode continues, so it can still become SUCCESS. SUCCESS, TARGET_COLLISION, contact,
  CRASH and all other rules of D-2026-12-04-2/3/4 are unchanged.
- **Scope.** New runs only; recorded results keep the rule they were measured under. Comparisons across the change are
  labelled as such. Implemented as the default of `OutcomeConfig`, with a flag that replays the previous rule.
- **Reversal.** A user decision.
- **Scope (2026-12-07).** Applies to the follow rule only; watch_v1 has no SAFE_MISS (D-2026-12-07-2).

## D-2026-12-05-1 — GPU port adopted for training despite Level B LIMITED; breadcrumb variant deferred

- **Source (user, 2026-12-05).** The agent listed four pending decisions with recommendations: (1) opt-in safety-filter
  fixes, brake model matched to the plant (τ 0.35 s) and target escape over SOFT unknown, then a GPU A/B; (2) merge
  the five experiment branches into vnext/dev keeping both sides of the append-only log conflicts, then remove the
  branches and worktrees; (3) use the GPU port for training as is, despite the Level B LIMITED verdict; (4) defer the
  fixed look-ahead breadcrumb variant until after the filter fix. The user answered "권장대로" (as recommended).
- **Decision.** The batched GPU path (`motar_vnext/bench_batched.py`, `gpu_port.py`, `imitation/dagger_batched.py`,
  record `docs/evidence/vnext_2026-11-30/gpu_port/`) may be used for training (BC/DAgger rollouts). Level B stays
  LIMITED: CPU and GPU decisions diverge through sub-millimetre ray-cast differences amplified in closed loop, so a
  GPU run is not paired episode by episode with a CPU run, and an evaluation that must reproduce a CPU record uses
  the CPU reference. Review r2's open P2-A..D stay open. The breadcrumb variant (fixed look-ahead) is deferred until
  the safety-filter A/B has a result. Items (1) and (2) are carried out under this decision.
- **Reversal.** A user decision.

## D-2026-12-05-2 — Safety-filter fixes (a)+(b) merged opt-in; teacher default only after a preregistered confirmatory A/B

- **Source (user, 2026-12-05).** After the DEV A/B (`imitation_engineering/SAFETY_FIX_AB_2026-12-05.md`: OFF success
  346/512, CRASH 3, TARGET_COLLISION 3; (a)+(b) 368/512, 0, 1; (a) alone MIXED, (b) alone SUPPORTED) the agent
  recommended merging the branch (opt-in, OFF byte-identical) and running a preregistered confirmatory A/B on new seeds
  before making (a)+(b) the teacher default. The user answered "ㄱㄱ" (go).
- **Decision.** `vnext/safety-filter` is merged into vnext/dev (614b3df0) with `brake_model="const"` and
  `target_escape_priority=False` as defaults. A confirmatory A/B, OFF vs (a)+(b), on seeds not used before, is
  preregistered and reviewed before it runs. If it meets its preregistered rule, (a)+(b) becomes the teacher default
  for new runs (student data generation included); new teacher cohorts are then not compared with earlier ones without
  that label. If it does not, the defaults stay OFF and the result goes back to the user.
- **Limits carried.** (b) was measured on the teacher's GT-derived target state only; under the deployable track it is
  NOT_TESTED, so this decision covers the teacher, not the deployed filter.
- **Reversal.** A user decision.
- **Outcome (2026-12-05).** The preregistered confirmatory A/B read CONFIRMED (WORKLOG, 2026-12-05 entry "Confirmatory
  A/B of safety-filter fixes (a)+(b) as teacher default"): of 1,024 episodes per arm, OFF 701 successes, 2 CRASH and
  6 TARGET_COLLISION versus (a)+(b) 724, 0 and 4. (a)+(b) became the teacher default in `6fd6afe2`; the student filter
  is unchanged.


## D-2026-12-06-1 — Publish iterative-success-replay plan, then run separate student PPO DEV

- **Source (user).** After discussing repeated reuse of successful trajectories and learning from failures: “오케이 그러면 실험 계획은 다 세웠으니 실행하면 좋겠어. 하기전에 이 내용까지 커밋해서 main에 올려. 승인할게. 그다음에 학습 실험 진행해. 남은 사용량은 80%야. (5시간 사용량 제한) 생각하면서 진행해줘”.
- **Decision.** Commit and publish the current plan/current branch through guarded main publication before learning. Then implement, verify and run the bounded three-round DEV comparison: same initial student with fresh-success/failure PPO versus PPO plus bounded own-success replay. The exact machine plan is `student_imitation/PLAN_SUCCESS_REPLAY_2026-12-06.json`; its companion MD defines controls, safety/selection/stop rules, retention and interpretation. All three internal rounds and result evaluation/review/local records are inside this authorization.
- **Scope.** This is a separate learnability DEV on the existing GPU kinematic benchmark; it does not assert prior expert qualification, C1 admission, Isaac equivalence, flight safety or a passed student result. Existing student FAIL/T0 records and Frozen Policy F remain preserved. No change to the task's rewards, success/termination/target/schema or native D/F settings. A new trained student is a separate policy artifact; old checkpoints stay byte-identical. Success and failure enter fresh on-policy PPO, while replay is separately logged actor-only regression rather than arbitrary negative cloning or a claimed optimal70:30split.
- **Publication.** This request authorizes the guarded fast-forward publication of the plan/current work only. Later training/source/result changes are local until separately requested. A failed publication check is preserved and not manually bypassed. Cron remains retired.
- **Usage.** Explicit80%remaining is the current observation, not live telemetry; preserve final20%closeout. The five-hour account allowance is not an invented task deadline or proof of a quota reset. Helper's stale20% increase rejection stays recorded externally; actual explicit80% is authoritative.
- **Reversal.** A user decision; historical negative evidence is never rewritten.
- **Ended (2026-12-07)** by D-2026-12-07-1; the usage clause is superseded by D-2026-12-08-1 (no usage checks).


## D-2026-12-07-1 — Stop after eighth-batch assessment; redesign reward before further learning

- **Source (user).** “일단 8번째거 끝나고, 평가한다음에 이거를 지속해야될지 그만해야될지 한번 판단해보는게 중요할 것 같아. 리워드 설계도 아예 다시 시작해보고. 지금 너무 이산적으로만 수치가 들어가있는 것 같아서 디테일이 필요할 것 같아.”
- **Decision.** Reassess the current student PPO run after the eighth completed batch and its evaluation, then redesign the reward rather than automatically completing the remaining budget. The second evaluation was already complete and ninth collection had begun when acted on; the owned learner was stopped, preserving eight accepted updates, both candidate evaluations and all checkpoints. The partial ninth collection is not completed learning. No automatic restart of A8 or start of B. This narrows the continuation authorized by D-2026-12-06-1; its original evidence and plan remain immutable.
- **Assessment.** Both four-batch candidates were not promoted. The first failed safety; the second was safe but did not improve the original fixed-cohort success. This is descriptive, not a statistical proof of harm. The B replay comparison and final tests were NOT_RUN. Read `student_imitation/RESULT_SUCCESS_REPLAY_DENSE_A8_STOP_2026-12-07.md` and its bound JSON.
- **Next scope.** Draft a continuous joint distance/relative-speed and safe-hold progress reward, diagnose entry/hold failures, and expose reward components/returns/losses. Existing shaping already includes continuous terms; reward causality is not established. Formulas, coefficients, units, caps, anti-farming controls, new budget and criteria must be fixed in a new reviewed committed plan before any GPU. No task outcome, actor-observation/GT contract, Frozen Policy F, historical checkpoint or recorded failure changes.
- **Reversal.** A user decision for continuation/new scope; historical records are never rewritten.
- **Followed by** D-2026-12-07-2 (the redesign: watch_v1 and a simplified reward).


## D-2026-12-07-2 — New success rule watch_v1 and a simplified reward; the STOP-HOLD student line stops

- **Source (user, 2026-12-07).** After the L-vs-P reward contrast showed no gain over the initial student and the
  entry funnel showed that most losses came from the compounded STOP-HOLD success criteria, the user asked whether the
  one-second hold rule was the cause and how to make the reward simpler, then stopped the contrast run ("필요없을 것
  같아"). The user agreed to drop the relative-speed criterion, with one condition: "대신 카메라 fov에 정확히 들어오게
  해야되긴해." The agent proposed the wording below; the user answered "ㅇㅋ ㄱㄱ".
- **Decision.** New runs use the success rule `watch_v1`, judged on simulator GT only (never an actor or latch input):
  a step counts as *watching* when the vehicle is safe, the target centre distance is 0.40–0.80 m, the target's whole
  body (all corners of its oriented body box) projects inside the camera image with a pixel margin, and the line of
  sight is not blocked. SUCCESS = 1 s of watching steps, cumulative, not necessarily consecutive. There is no
  relative-speed criterion, no FINAL-mode, latch or detector-fraction requirement, and no SAFE_MISS outcome. CRASH,
  TARGET_COLLISION (centre ≤ 0.30 m), OUT_OF_BOUNDS and TIMEOUT are unchanged. The reward is simplified to a few terms
  (approach progress after first sight, first-sight bonus, per-step watching reward, terminal success/failure, small
  time cost); its formulas are fixed in the committed plan of the unit that implements it and are checked with
  scripted trajectories before any training. Whether the STOP-HOLD latch stays on during training is decided by the
  user after a paired evaluation of the same student with the latch on and off.
- **Effect on old records.** The L-vs-P contrast stopped at k20 (`student_imitation/RESULT_REWARD_CONTRAST_STOP_2026-12-07.md`,
  INCOMPLETE_DEV). The old-definition line is summarised in `student_imitation/POSTMORTEM_STOP_HOLD_TASK_2026-12-07.md`.
  Results under `watch_v1` are not compared with STOP-HOLD success rates; comparisons across the change use the same
  episodes re-judged under both rules, or definition-independent quantities (crash, target collision). Recorded runs
  keep their own rule. D-2026-12-04-2 (relative-speed hold) and D-2026-12-02-2 (1 s follow after rule-stop entry) no
  longer govern new runs; they stay valid for the records made under them.
- **Data.** The user asked to delete the old-definition raw data after the written post-mortem. Deletion follows
  "Plans for broad or destructive changes": a reviewed plan and per-item user approval; nothing is deleted under this
  decision alone.
- **Reversal.** A user decision.

## D-2026-12-07-3 — STOP-HOLD latch OFF for watch_v1 training

- **Source (user, 2026-12-07).** After the watch_v1 DEV evaluation, the user wrote "병합하고 푸시하고, latch 끄고 알려주고,
  학습 계획만 짜."
- **Evidence.** In the paired evaluation the student under watch_v1 succeeded in 404/1023 episodes with the latch ON
  and in 410/1023 with it OFF. Successes in only one condition were ON 5 and OFF 11 (exact McNemar p 0.21). Crash and
  TC counts were equal (2 / 12), and the latch step share was 0.8 %
  (`student_imitation/RESULT_WATCH_V1_EVAL_2026-12-07.md`). DEV, descriptive.
- **Decision.** New watch_v1 training and evaluation runs set `PlannerConfig(stop_hold_latch=False)`. The code
  default (`stop_hold_latch=True`) and the `VNEXT_STOP_HOLD_LATCH` default are not changed, so the recorded
  follow/legacy runs and their reproduction tests keep their meaning. With the latch off, the remaining overrides of
  the learned command are D's start-up SCAN, filter F (R6 plus target keep-out), the speed and yaw-rate caps, and
  ALT_HOLD.
- **Plan.** `student_imitation/PLAN_WATCH_V1_TRAIN_2026-12-07.md` (DEV, PLANNED_NOT_RUN; the driver is not
  implemented yet).
- **Reversal.** A user decision.



## D-2026-12-08-1 — User reports allowance voluntarily; proceed with watch_v1 training

- Source: user explicitly requests reward implementation and training, says to remove usage checks and that they
  will report allowance themselves. Read the named watch_v1 handoff and follow its committed training plan.
- Decision: no quota polling, repeated quota questions or blocking approved work on a stale allowance snapshot.
  Preserve honest process/validation handoff, resource limits and source freeze. AGENTS.md is updated accordingly.
- Scope: implement the existing watch_v1/simple_v1 plan, CPU controls, short CUDA smoke with resume, one independent
  pre-launch review including source92c71712, fixes and launch. No additional push or main merge is authorized.
- Cleanup: the user explicitly approves deleting only t1-student-pin through a fresh dry-run/execute record;
  the evidence-bound MOTAR-vnext-watch worktree must be retained and locked. Other held NMF data remain held.

## D-2026-12-08-2 — Publish vnext/dev to main; add a search reward and run one simple DEV experiment

- Source: user message of 2026-12-08 after search_v1 G0 ended G0_HOLD (Korean, translated): delete the temporary
  files, merge the branches as far as possible, then send to main; approved; add the search reward and try one simple
  experiment; a day's delay does not matter, but build it precisely.
- Decision, publication: the temporary vnext_lab check worktree is removed (archive ref
  `refs/archive/2026-12-08/vnext-lab-check` → `44a2cbed`); every branch is already merged into `vnext/dev`, and refs
  pinned by locked worktrees stay. `vnext/dev` at `7dcf34f2` goes to GitHub `main` through the guarded
  `daily_publish.sh` checks (operator copy, `MOTAR_PUBLISH_BRANCH=vnext/dev`) as a plain fast-forward. This approval
  covers that publication only.
- Decision, experiment: the search reward enters as the opt-in reward version `simple_search_v1` (`simple_v1` plus a
  capped pre-detection term, 5 × belief mass ruled out by the camera, start-up SCAN excluded, at most 5 per episode);
  `simple_v1` is unchanged. One DEV two-arm continuation from the k24 watch_v1 state, CTRL `simple_v1` vs SEARCH
  `simple_search_v1`, 12 updates each on the parent plan's scenes and seeds, final test on fresh seeds:
  `docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.md` (+ `.json`).
- Scope: DEV (D-2026-12-03-1): CPU tests, CUDA smoke with resume, one Opus 5.5 pre-launch review, launch; results
  labelled DEV and reviewed independently. Not a gate; rule set C stays off; no further push or main merge.

## D-2026-12-08-3 — TARGET_COLLISION bar raised from 2 % to 10 %, the hard last line

- **Source (user, 2026-12-08).** In reply to the agent's report that the k24 watch_v1 policy's target-collision rate
  (about 3.5–3.9 %) already exceeds the 2 % bar and that the search-reward experiment does not fix it:
  "충돌 괜찮아. 어쩔수 없다. 저거는 한계가 있는거 같아. 10% 로 늘리고 생각하자. 진짜 마지노선(이건 규칙 수정)"
  (the collisions are fine; it can't be helped, that seems to be a limit; let's raise it to 10 % and think from there;
  that is the real last line — this is a rule change).
- **Decision.**
  1. The target-collision bar of D-2026-12-04-4 item 2 is now **TARGET_COLLISION (centre distance ≤ 0.30 m) ≤ 10 %**,
     replacing ≤ 2 %. It applies to the teacher DEV gate and the student acceptance list of spec §23.3, and to any plan
     that gates on target collisions. 10 % is the hard upper limit: no plan may allow more.
  2. Unchanged:
     - the TARGET_COLLISION definition (≤ 0.30 m, D-2026-12-04-3);
     - the −15 terminal reward and the close-approach penalty (D-2026-12-04-4 items 3 and 4);
     - the (0.30, 0.40] m contact rate, which is reported only;
     - every obstacle bar: zero obstacle crashes in the teacher DEV gate; obstacle collision ≤ 5 %, filter-OFF
       collision ≤ 10 % and intervention ≤ 10 % in the student acceptance list; CRASH ≤ 2 % in the search-reward plan.

     The message concerned target collisions only; this reading was stated to the user for correction.
  3. Committed plans, preregistrations and results keep the bars they recorded; new plans use ≤ 10 %.
  4. The search-reward DEV run (D-2026-12-08-2) adopts the new bar before any production data, through its pre-data
     amendment A2 ([`PLAN_SEARCH_REWARD_A2_2026-12-08.md`](evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A2_2026-12-08.md)).
     `SEARCH_BETTER_DEV` needs SEARCH CRASH ≤ 2 % and TC ≤ 10 % at each density. Amendment A1's test relative to CTRL
     is reported only.
- **Reason.** The k24 watch_v1 policy already sits above 2 % (k24 validation TC 9/256 = 3.5 % at 170 bars and
  10/256 = 3.9 % at 205 bars), and the user judges this a limit of the current setup rather than a failure to gate on.
- **Supersedes** the 2 % value in D-2026-12-04-4 item 2; its definition stays. The design spec records it in an
  appended note (§28).
- **Reversal.** A user decision.
- **Reading corrected (2026-12-09)** by D-2026-12-09-1: the user meant obstacle and target collisions together. New
  vNext plans use CRASH plus TARGET_COLLISION ≤ 10 % at each density, split by what was hit; committed plans, the
  search-reward run's A2 label included, keep their recorded bars.

## D-2026-12-09-1 — Collision bar: obstacle and target collisions together ≤ 10 %, classified by what was hit

- Source (user, 2026-12-09, asked whether the 10 % TARGET_COLLISION bar of D-2026-12-08-3 applies beyond the
  search-reward run): "장애물 + 표적 10% 로 말한거였어. 왜냐면 어차피 다 충돌 아니야? 대신 분류는 해줘. 뭐가 뭐랑 부딪히는지는"
  (I meant obstacle + target 10 %. They are all collisions anyway, aren't they? But do classify them: what collides
  with what.)
- Decision: this corrects the recorded reading of D-2026-12-08-3, which kept the obstacle bar at 2 %. The hard last
  line for new vNext plans is the combined collision rate, CRASH plus TARGET_COLLISION, ≤ 10 % at each density; a rate
  equal to the bar passes. Every result reports collisions split by what was hit: the target, static obstacles, the
  floor or ceiling, and moving obstacles, as far as the records distinguish them. Each split gets counts and rates.
- Committed plans keep their recorded bars. The running search-reward DEV run keeps its A2 label (SEARCH CRASH ≤ 2 %
  and TC ≤ 10 % per density). Its results record also reports the combined-rate reading and the split.
- Code follow-up, before the next GPU run, with tests and review:
  - the shared helpers that hard-code 2 % (audit C-01, `~/motar_tmp/cleanup_audit_20261209/C_code.md`) take their
    caps from the plan;
  - the bench records which obstacle class gave the crash clearance. Today `crash = clr < vehicle_r_m` with `clr` the
    minimum over static surfaces and moving obstacles, so the class is lost.

## D-2026-12-09-2 — Real-vehicle gateway horizontal clamp 2.0 m/s, matching training

- Source: user, 2026-12-09, chose "게이트웨이 기본값 2.0 m/s". The question reported that cmd_gateway clamped |v_xy| at
  1.5 m/s while training and simulation use 2.0 m/s (D-2026-12-01-5), leaving no speed margin over a 1.0–1.5 m/s
  target.
- Decision: the cmd_gateway `vxy_max` default and ROS parameter default become 2.0 m/s. Slower flights lower it at
  launch with `~vxy_max`. The design record follows, and a test ties the gateway defaults to the simulation caps.

## D-2026-12-09-3 — Faster DEV-run process, short session start, aligned rule wording

- Source: user, 2026-12-09. In a question dialog the user selected:
  - all four process options: the plan is committed only after the review passes; one pre-launch review; one smoke;
    the session start reads three files;
  - three wording options: the commit-approval wording; the test criterion "no new failure"; relaxing the
    experiment-index test.
- Decision, process (DEV runs only; judgement runs unchanged):
  - (a) The run plan stays an uncommitted draft under ~/motar_tmp until the pre-launch review returns GO. It is then
    committed with the launch commit, so pre-launch changes are edits, not amendments.
  - (b) There is one pre-launch review. After a code change, only the diff is re-reviewed.
  - (c) There is one CUDA smoke with resume per code version. A change only to the decision rule is checked offline on
    the saved smoke records.
  - (d) The vnext family suite runs once, before the launch commit.
- Decision, session start: read the newest WORKLOG entry and the run handoff it names, then docs/PROJECT_STATE.md
  (≤ 140 lines). Read the rest on demand.
- Decision, wording:
  - The CLAUDE.md commit line follows the 2026-10-17 protocol. Local commits inside an approved scope need no extra
    approval; push and merges into main do.
  - PUBLIC_CPU passes when it adds no failure or error id to the recorded baseline.
  - The experiment-index test also counts untracked record files and lists them separately.

## D-2026-12-09-4 — Training environment: fixed bars + density only; the two moving obstacles are removed

- Source: user, 2026-12-09. Told that every watch_v1 and search-reward training scene contained two moving obstacles
  (`BenchConfig.moving_obstacles = 2`, `motar_vnext/realism.py` `MovingObstacles`, code default since `b643a89b`,
  2026-12-02), the user said they had asked only for fixed bars at a density: "없애줘. 고정기둥 + 밀도만 남아."
  (Remove them. Only fixed bars + density remain.)
- Provenance: D-2026-12-02-2 records the bundled option "하늘 가짜 depth + 동적 장애물" (false sky depth + dynamic
  obstacles) chosen in the 2026-12-02 gap-audit dialog. The count, shape and motion (two cylinders of radius 0.3 m and
  height 3 m, ±0.6 m sine along x at 0.25 rad/s, at most 0.15 m/s) were implementation priors (spec §23 table). No
  later run plan listed them.
- Decision: new training plans set `moving_obstacles = 0`. Every new run plan lists each environment element and its
  value; nothing enters from an unlisted code default. False sky depth is not part of this decision.
- The target route is planned around the moving obstacles, so `moving_obstacles = 0` alone also changes some target
  routes. Comparisons against records made with moving obstacles may use a draw-only mode that keeps those routes
  and every other scene element bit-identical; new training uses plain `moving_obstacles = 0`.
- Records made with moving obstacles keep them and are labelled as such. The need to retrain is measured, not
  assumed: a paired evaluation of the same policy and scenes with moving obstacles 2 vs 0 (N1 unit).
- Code follow-up, before the next training run, with tests: the plan loader refuses a plan without an explicit
  environment section.
- Reversal: a user decision.
