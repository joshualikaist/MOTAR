# Hybrid NMF recovery proposal and Claude transfer — 2026-12-03

**DRAFT_NOT_AUTHORIZED_NOT_RUN.** The user requested a written plan and transfer to Claude.
This authorizes preparation only. No scientific training/evaluation, GPU, push or main merge was
performed. This is a CPU DEV proposal, not a judgment preregistration or a scientific GO.
The unchanged first attempt remains INCOMPLETE_EXECUTION_FAILURE; see `RESULT_2026-12-02.md`.

The machine-readable specification is `RECOVERY_PLAN_2026-12-03.json`. Its resource caps and sample
sizes below are proposed settings, not measurements. `RECOVERY_BINDINGS_2026-12-03.json` binds the
external prompt, duplicate plan files and original scientific contract. Existing runtime review
does not independently approve this new runner, resource schedule or learning protocol.

## Transfer and preparation

The user can paste `/home/fair/motar_tmp/vnext_nmf_transfer_20261203/CLAUDE_PROMPT_20261203.md`
into Claude. No message was sent to a separate service. It identifies the active worktree,
failure state, repaired source, contracts and concrete preparation work. Account usage is unknown
now; the inherited December 2 user report of 90% is not live telemetry or a renewed allowance.

Claude should verify source/dependency/import bindings and investigate the one recorded training
data-generation error before proposing execution. Preserve all original data/logs/weights. If the
same scene fails, block the new full attempt; never drop or substitute that scene silently.

Prepare and independently review a separate runner/timing receipt outside the repository. The
reviewed runtime `source/tools/full_run.sh` still selects a hardcoded six-epoch, six-arm parallel
schedule; it does not implement this proposal. Do not launch it as a substitute. The new runner
must preserve fail-fast cleanup, fresh outputs, timeout/process identity recording and checkpoint
preflight. Freeze source, dependency trees, runner, exact arguments and plan before execution.

## Proposed stages

| Stage | Work | Completion / transition |
| --- | --- | --- |
| Preparation | Source/import/environment bindings; failed seed diagnosis; bounded runner and timing receipt | Ready commands and independent review; obtain concrete DEV calibration approval |
| Timing DEV | Fresh train 8 scenes and val 4 scenes outside the full-run seed ranges; six arms sequentially, each one epoch limited to 8 episodes | All arms complete optimization and scored validation; separate train/val and m1/m2 timing; no held-out evaluation |
| Full recovery DEV | Regenerate original train 1,500 / val 150 scenes; all six learned arms fresh, one complete epoch each | Exact seeds, zero data errors, all new validated-best checkpoint bindings; concrete budgets and approval required |
| Proposed DEV evaluation | All 10 original arms on identical test_ho 300 / test_id 90 scenes | Exact seed sets and empty errors; descriptive DEV result, no automatic scientific support claim |

Timing proposal: generation timeouts 120 s each; training budget 120 s and outer timeout 180 s per
arm; whole timing unit cap 1,800 s, kill grace 10 s. Learning settings remain lr0.003, accum4,
seed0, one epoch, no max_steps; checkpoint interval1 is used only for the calibration. Train uses
seeds101500–101507 and validation200150–200153. `--limit 8` limits episodes, not scenes.
Require nonzero m1 and m2 timing samples in both splits; missing coverage is insufficient calibration,
not invented feasibility. Measure phase/kind costs, usable validation, peak RSS and save overhead.

Proposed CPU resources: idle host for timing, cores14/15 (never4/5), CUDA hidden, nice10, one library
thread, 4GiB address-space cap inherited by each process, at most two scientific workers and
MemAvailable at least20GiB. Calibrate sequentially on CPU14; full training uses ordered pairs
hyb+hyb_mod, C+hyb_unif, hyb_conv+hyb_nores. Evaluation uses two workers. These limits have not
been demonstrated sufficient for the real workload; stop on resource failure and amend explicitly.

The full DEV schedule is a disclosed change from the incomplete six-epoch/time-cutoff attempt:
all six arms start fresh and finish one epoch, rather than mixing four old checkpoints with two
new ones. Latest checkpoints contain weights only, not optimizer/RNG/cursor resume state.

After calibration and complete fresh-data counts, propose each arm's train-plus-validation budget:
`B = ceil(1.5 * (N_train * max(t_train_m1,t_train_m2) + N_val * max(t_val_m1,t_val_m2)) + 600)` seconds.
Freeze exact values before approval. The per-arm proposed ceiling is14,400 s, external timeout B+300;
timing samples are estimates, not guarantees. Proposed generation caps are3,600/1,200 s;
evaluation caps18,000/7,200 s; record checks/analysis allowance1,800 s. The three training pair
ceilings total44,100 s. Their sum with all listed phase ceilings is75,900 s, below the proposed
whole-unit hard ceiling86,400 s (24h). This ceiling is not a measured duration, an account-usage
deadline or execution approval. Prefer measured smaller budgets; exceeding a cap blocks the run.
No automatic epoch/sample reduction, cap extension or GPU switch is allowed.

All six new best weights must have matching digests, finite strict state loading, completed status,
epochs_completed1, positive optimization steps and fully scored validation before evaluation.
No old-weight mixing or latest-for-best substitution. Stop the unit on any phase error, source drift,
timeout, incomplete validation, per-scene error or kernel fault; preserve partial evidence and
reap only identified owned processes. Do not extend learning or reselect weights after test inspection.

## Fixed scientific contract and unresolved collision rule

Preserve the original external README PLAN and D-2026-12-02-7. On test_ho, both hyb−A and hyb−C
must have the upper paired-bootstrap95% CI below0 for M2 NLL over0–10s and M2 RMST capped30s:
four required endpoint conditions. Bootstrap2,000, seed0; marginal intervals without adjustment.
M1 remains descriptive and cannot rescue or reject the primary claim.

Static inspection found an analysis limitation outside the previous runtime audit's scope:
`vnext_nmf_analyse.py` outputs collisions but sets `claim.verdict` using only the four endpoint
conditions. The original text also leaves numeric collision tolerance/comparator policy unspecified.
Do not treat that script's SUPPORTED as full support, or invent a collision threshold after viewing
results. Freeze the collision interpretation before held-out inspection; obtain a decision on the
quantitative rule before a judgment preregistration. This plan does not silently amend the rule.

If a later run is intended as claim evidence, first commit a new preregistration/amendment with the
complete training protocol, collision definition, sample eligibility and source/data/checkpoint
bindings, independently review it, and obtain that judgment run's approval. Expert qualification,
failure-memory conversion and Isaac C1prime training remain separate tasks.

## Current validation and traceability

This unit checks plan JSON, exact source/transfer hashes, argument names/defaults and seed arithmetic
by static AST inspection, plus repository index/public-document checks. No scientific episode or
checkpoint was loaded and no timing claim was measured. Independent review of this new proposal and
runner is NOT_RUN; it is deliberately a draft. Raw and checkpoints were not edited.

Git Traceability: `vnext/dev`, base `a37e71776d2af13bbc284f15550abbe5629a4480`; local plan/transfer
records plus WORKLOG and experiment-index update. No push/main merge; no owned scientific jobs launched.
