# Independent DEV plan / launcher review — 2026-12-06

Reviewer `/root/t0_repair_review`; model UNKNOWN; usage USAGE_UNKNOWN. Read-only review of actual PLAN_T0_REPAIR_2026-12-06.md, external gpu_unit.py and the relevant driver implementations/argument parser. No GPU operation or CPU-heavy execution performed. PUBLIC_CPU remains the root's in-flight work and is not claimed PASS here.

**GO for the reviewed DEV plan, launcher and static analysis design; no blocking source or launcher defect identified.** Actual launch remains conditional on recording CPU outcomes under the plan's rule, locally committing the intended plan/source with a clean tree, and matching the launcher's expected full HEAD to that commit. This is a DEV evaluation only, not teacher qualification or training admission.

## Executable and resource review

- Commands correctly target driver preflight followed by teacher and teacher0 eval, N128, seeds7201/7202 with20/205 bars, horizon600, default R6. Teacher_cfg selects default modes for T and empty modes for T0. No student checkpoint, D2 selector or training command is invoked.
- RUN run_r1 is created exclusively; logs, PID records, kernel snapshots and JSON receipts also use exclusive creation. Existing attempts cannot be silently overwritten. Eval output paths match the driver's out_dir creation and receipt locations; preflight may share RUN as its parent. A failed/invalid attempt stops the loop before the next stage.
- The launcher's compute-app query permits inherited RustDesk only and refuses other GPU compute processes. It does not kill desktop processes or TensorBoard6006. Ordered synchronous subprocess waits ensure one owned GPU research stage at a time. An otherwise idle research host and completion of CPU checks remain prelaunch operational requirements.
- Actual child command uses timeout -k30 10800, nice10, taskset0-3,6-11, the aerialgym interpreter, PYTHONNOUSERSITE1, pinned PYTHONPATH and one OMP/MKL/OpenBLAS thread. Cores4/5 are excluded. RLIMIT_AS60,000,000,000 bytes is set before launch and inherited by child processes. Driver defaults one Torch thread and its determinism setup disables TF32 before evaluation. Its preflight verifies schema, teacher binding, GPU availability/memory, RAM/disk minima, imports and TF32 state.
- Existing driver's watchdog applies whole-GPU7000MB, RSS15GiB, availableRAM3GiB and disk2GB limits. Preflight's memory5200MB/RAM14GiB/disk2GB checks match the plan. Both are existing driver behavior; no watchdog source is changed here.
- Initial clean/expected HEAD is required. Snapshot equality is checked before/after each stage. Launcher hash, command/PID, source snapshots, return code, wall duration and full enclosing before/after kernel journals are recorded. Enclosing journal reads use check=True; a journal command error prevents acceptance. Stage continuation requires rc0, unchanged source and equal kernel counts, plus internal PASS/DONE and host_valid=true. This preserves the old internal-receipt concern as fail-closed for this new attempt rather than editing old evidence.

## Analysis and wording review

Required pairing, completion, numeric validity, exact configured seeds/N/horizon, route exclusions and source/host validity precede interpretation. The plan rejects >2% ROUTE_FAIL, forbids reseeding/replacement/inspection-based stopping and preserves invalid attempts. Outcomes are descriptive with no efficacy threshold or next-gate promotion. GT-map privilege and the limits of latch aggregates are stated.

Root has corrected the intervention denominators to report both intervened/share_steps and intervened/alive_steps, and ever-FINAL to require a finite nonnegative timestamp. This matches the actual driver's non-SCAN intervention summary and serialized nulls for never-FINAL times. The two wording/binding findings below were resolved before measurement:

1. The final plan now restricts finite checks to required outcome/control metrics and explicitly labels optional teacher on-policy MSE NOT_APPLICABLE. The analyzer records that label and checks required rates for finiteness.
2. The launcher now writes TRACKED_MANIFEST.json containing ordered tracked path-to-SHA bindings once before launch. The final plan accurately specifies this manifest followed by HEAD/aggregate tracked-byte digest comparisons after each stage.

The added per_env helper regression is sensible: it preserves a nonzero executed latch count and gid order, preserves scene identity and accepts historical results without the optional key. Static inspection found no new source finding. Actual full-suite outcomes and any frozen-baseline failure reproduction remain the root's required evidence and are not inferred from earlier related PASS results.

No repository changes, raw/checkpoint writes, commit, push or main merge by this reviewer. Source-review GO remains scoped to the already reviewed repair and CPU controls. Final plan/launcher/analyzer/helper-test byte bindings are recorded in PLAN_BINDINGS.json; Python AST parsing passed without importing or executing the scripts.

## Premeasurement analyzer static review

The final analyze.py uses stdlib only and matches the actual driver's outcome-name order, OBSERVE/FINAL codes, teacher identity schema, per-env vector schema and receipt paths. It checks UNIT_DONE COMPLETE/DEV, preflight PASS/all checks/host validity, both eval DONE/DEV and source bindings, exact policy/seeds/N/steps/filter, configured GT modes and teacher IDs, and recorded watchdog resource bounds. For each density it requires ordered128 gids, all required vector lengths, nonempty scene digest, paired ROUTE_FAIL flags with at most2 exclusions, no running/invalid outcomes, configured batch metadata, bounded step count1..600, finite end times0..60s and full horizon or early terminal outcomes. It recomputes all outcome counts and success/crash/TC rates, validates denominator and intervention sums, verifies ever-FINAL counts and success's executed-latch membership, and bounds latch counts by alive counts. It then requires exact cross-arm gid/scene/exclusion pairing and valid enclosing source/kernel/return-code receipts.

Wilson intervals, conditional success and discordant paired success differences are descriptive and computed from the checked vectors. Both intervention denominators remain distinct; empty conditional denominators return null. Missing/nonfinite FINAL timestamps do not count. Analysis output is exclusive-create and binds every new RUN file plus its own script SHA.

Initial static findings were resolved before launch: explicit finite/bounded end-time checks, bounded bench step counts, derived outcome-rate comparisons, preflight/UNIT_DONE acceptance and resource peak checks are now present. No runtime execution of the analyzer or claim of its measured PASS is made in this premeasurement review. Actual GPU results and root's full PUBLIC_CPU/baseline outcomes remain NOT_TESTED by this plan reviewer.

## Premeasurement provenance check addition

Reviewed the final added plan/analyzer check before measurement. BatchedImitationRequester.after_command accumulates priv_counts from every alive labelled step, independently of probe record_stride. summary() converts each bitset to exact flag names joined by '+', including 'gt_target' and 'measured_track'. The analyzer splits each compound key by '+' before selecting those exact names and sums the corresponding nonnegative integer counts. This handles compound flags correctly rather than relying on substring or singleton-key matches.

At each density, T must contain a nonzero target-GT labelled-step count. T0 must contain zero target-GT labelled steps and a nonzero measured-track labelled-step count. Both counts are reported in the analysis. Thus absence of all tracking samples cannot vacuously satisfy the T0 isolation check, while the T arm supplies a responsive actual-GT positive control. This check audits the existing privilege flags and does not claim a full dataflow proof beyond the separately reviewed source/CPU GT-twin controls.

No cohort, run size, seeds, controller, outcome rule or GPU execution scope changed. The plan and analyzer hashes in PLAN_BINDINGS.json were refreshed; launcher/helper hashes are unchanged. Syntax was rechecked with AST parsing only. Plan/design GO remains limited by the same outstanding prelaunch CPU-record and committed-clean-source conditions. No measured provenance PASS is claimed before execution.
