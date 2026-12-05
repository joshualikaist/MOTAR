# T0 confirmation repair and paired DEV evaluation — 2026-12-06

User instruction: “고쳐”. Scope: motar-5la.41; code repair, CPU verification, independent review, and new GPU DEV
measurement. No training, student-filter change, reward/termination/target-motion change, checkpoint replacement,
push or main merge. Base: vnext/dev `5427935dd0be62b5545e51704955021d9f2caa6a`. Usage: USAGE_UNKNOWN.
The external UNIT_PLAN.json was written before CPU checks. This plan and source must be committed before GPU use.

## Repair and CPU acceptance

`PrivilegedTeacher` separates measured track confirmation from actual GT use. Its private approach/latch can use a
confirmed measured track, while `TeacherOutput.known` continues to mean actual GT use for F's target/sigma selection.
The direct CPU and batched teacher entry points forward configured GT modes. Existing `latched_steps` telemetry is
retained in evaluation JSON. Planner, deployed latch, F configuration and outcome hold rule are unchanged.

Before launch: positive measured T0 latch and ten executed steps reaching real OutcomeTracker SUCCESS; paired fresh
no-confirmation/no-detection/clipped/dead rejection controls; confirmation-loss release; GT p/v/acc twins with a
responsive positive T control; T0 measured covariance and GT-only zero covariance at both pipeline F inputs; direct
entry-point mode forwarding; pre-latch measured trailing approach; exact canonical default-T old/new wrapper replay
across modes and state transitions; executed old-wrapper/baseline checks that detect the original defect; relevant
regressions and PUBLIC_CPU with actual outcomes recorded. Independent actual-source reviewer must resolve source
findings before launch. A pre-existing unrelated full-suite failure is reported with a frozen-source reproduction,
never called suite PASS; an unresolved failure attributable to this repair blocks launch.

## Fixed new cohort and execution

Descriptive **DEV**, not qualification, D2 reselection, a next-gate admission or an A/B efficacy claim. One run only:

| Arm | Policy | Seed / obstacles | Environments | Horizon | Filter |
| --- | --- | --- | --- | --- | --- |
| T | default privileged teacher | 7201 / 20; 7202 / 205 | 128 each | 600 × 0.1 s | R6, teacher F fixes ON |
| T0 | same teacher, gt_target_modes=() | same paired cohort | 128 each | same | same |

No inspection-based stopping, reseeding, replacement, D2 decision or model selection. Reserved seeds 9001–9016 and
old 7001/7002 records remain untouched. No formal success-rate threshold is introduced for these descriptive results.
Both densities must have exact gid/scene/ROUTE_FAIL pairing; exclude only recorded ROUTE_FAIL, and refuse >2% per arm.
Report denominator and exclusions. Require complete receipts, finite required outcome/control values (optional teacher on-policy MSE is NOT_APPLICABLE), configured
horizon or all-env termination, clean unchanged source and valid internal and enclosing host receipts. Any kernel
fault increase makes the attempt VOID; stop before the next stage. Other incomplete/invalid attempts are preserved
as FAIL/ABORTED, never overwritten or silently repeated. A fresh reviewed amendment is needed to repeat/expand.

External root: `/home/fair/motar_tmp/vnext_t0_repair_20261206/`; raw `run_r1/`; TensorBoard `tb/`.
Source pin is the clean committed repository at `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`; bind its full
HEAD and an ordered path/SHA-256 manifest before launch, then compare HEAD and the aggregate tracked-byte digest
after every stage. All tracked source, tests, docs and WORKLOG stay
frozen until the complete owned job ends. New writes are external only.

Launch `python3 /home/fair/motar_tmp/vnext_t0_repair_20261206/gpu_unit.py <committed-full-HEAD>` after review and CPU
completion, on an otherwise idle research host. The launcher records its own hash, PID/commands, imports inside the
source pin, full kernel journals before/after every stage and source snapshots. Ordered stages: driver preflight,
`eval --policy teacher`, then `eval --policy teacher0`, both with `--seeds 7201:20,7202:205 --n 128 --steps 600`.
There is one GPU research process; inherited RustDesk GPU desktop process and TensorBoard6006 are retained. Refuse
other compute processes. CPU affinity 0–3,6–11 (never 4–5), nice10, one Torch/BLAS thread, PYTHONNOUSERSITE1, pinned
PYTHONPATH, TF32 OFF, timeout -k30 10800 per stage, virtual memory 60 GB. The evaluation driver's watchdog stops for
whole-GPU >7000 MB, RSS >15 GiB, available RAM <3 GiB or disk <2 GB. Preflight checks GPU memory ≤5200 MB, available
RAM ≥14 GiB and disk ≥2 GB. No CPU-heavy review or analysis during the GPU job.

## Analysis fixed before measurement

Report per arm/density: all outcome counts and success fraction with Wilson95% interval, TARGET_COLLISION, CRASH,
intervened/share_steps and intervened/alive_steps ratios (distinct denominators), ever-FINAL count
(finite nonnegative `t_first_final`; missing/nonfinite timestamps do not count), executed-latch positive episode count and total
latched steps, and conditional success among ever-FINAL / ever-latched episodes. Pair by gid and exact scene digest;
report discordant success counts and paired difference descriptively. Validate source/teacher identities, config,
seeds, N, horizon, exclusions and host/resource receipts before interpreting results. Require nonzero target-GT
labelled steps in T, and zero target-GT plus nonzero measured-track labelled steps in T0, at both densities; report
these provenance counts. Per-step hold reset causes are
NOT_RECORDED, and latch counts do not prove an unbroken one-second hold outside SUCCESS itself. Raw and scripts are
bound by SHA-256 in the new result; old student evidence, D2 and raw are immutable.

T0 still has GT obstacle-map privilege; a success would not establish fully camera-only deployability. A failure
would not establish task impossibility or prove that GT target state is necessary. This unit diagnoses a broken
ablation and measures its repaired behavior. Student-filter diagnosis (motar-5la.42), kernel-query robustness (.43),
new training and formal teacher qualification remain separate. Independent result review precedes the final local
record commit. Reviewer identity/model is recorded truthfully; unavailable model identity is UNKNOWN.
