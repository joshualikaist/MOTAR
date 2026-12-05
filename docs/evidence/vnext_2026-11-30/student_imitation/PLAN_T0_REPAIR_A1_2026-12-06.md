# T0 repair DEV A1 — launcher compatibility, before measurement

Amends [the original DEV plan](PLAN_T0_REPAIR_2026-12-06.md), source/plan commit `4b04e4d6`.
The first launcher attempt stopped **ABORTED_BEFORE_DRIVER**: its import guard used `Path.is_relative_to`, unavailable
in the aerialgym Python3.8 interpreter. No preflight/eval subprocess was launched, no GPU evaluation data were
created, and the original `run_r1/` plus `GPU_UNIT.log` remain unchanged. This is a producer launcher error, missed by
static review. It is not a teacher outcome or a host-fault observation. External receipt: `ATTEMPT_R1_ABORT.json`.

Before any measurement, replace that guard with `root in resolved_module_path.parents` and explicitly execute its
positive project-import and negative stdlib-import controls under the actual Python3.8 interpreter. Root's
`IMPORT_GUARD_R2.json` records both project modules accepted and stdlib json rejected. Independent review must inspect
and run this guard before the next attempt. The teacher/source/test implementation is unchanged.

Use new external `gpu_unit_r2.py`, `analyze_r2.py`, raw `run_r2/`, launcher log `GPU_UNIT_R2.log` and analysis output
`ANALYSIS_R2.json` under `/home/fair/motar_tmp/vnext_t0_repair_20261206/`. This amendment and its review are committed
before the next launch, which binds that new clean full HEAD. Every original cohort, arm, seed (7201/7202), size128,
horizon600, filter, metric, exclusion/completion/finite/provenance criterion, resource cap, kernel/source gate,
source-freeze rule and interpretation limit stays fixed. No data-dependent selection or additional cohort is allowed.

A failed repeat remains preserved and stops the unit. No training, student-filter change, qualification, D2 reselection,
push or main merge. Literal reviewer model identity remains UNKNOWN when not exposed. The global PUBLIC_CPU FAIL and
its bounded CPU audit limitations remain as recorded; the launcher correction does not relabel them.
