# Hold diagnostic A1: native hash timing scope — 2026-12-06

Original plan/source ff377a87, run_r1 retained ABORTED_NATIVE_DIGEST_MISMATCH. T0OFF andON both ended at each
density with identical observations/labels/per-env/tables/cohort/requester summaries, readable internal/enclosing
journals0→0 and unchanged source. Full result_digest differs; T_ON NOT_RUN, no UNIT_DONE and no native equivalence
PASS or interpreted diagnostic. The aggregate digest included target_records.plan_wall_s, accumulated by perf_counter.
Root/reviewer missed this in the initial harness. It is a definite source comparison bug and plausible explanation;
R1 timing/perfield values were NOT_RECORDED, so it is not proven the sole native difference. Old attempt is never
silently relabelled or overwritten. Independent aborted-attempt review is preserved externally.

A1 changes only the dedicated diagnostic tool's comparison/recording. Exclude exactly root wall_s and nested
(target_records,plan_wall_s) from the semantic result hash. Retain every native result top-level field's semantic
hash, full/raw hash (including both wall times), full-result hash and both explicit wall-time values. Similarly named
keys at other paths remain included. No bench/controller/outcome predicate/F/reward/target/observation/checkpoint
change. CPU controls must accept independently prepared identical scenes with different wall times and reject a
changed native tensor/plan count or unrelated similarly named field. Existing actual hold positives remain required.

Before new GPU launch: actual source/test/A1/launcher independent review, relevant CPU checks, local commit and clean
HEAD. Fresh exclusive output run_r2, new external gpu_unit_r2.py and analyze_run_r2.py. Reuse fixed7301/7302,N128,
600steps only as disclosed DEV diagnostic-repair replay, not fresh held-out evidence or model/seed selection. The R1
T0 outcomes are already seen; no controller or cohort is tuned to them. T0OFF/T0ON/TON all run again under new source;
per-field semantic hashes plus original observation/label/per-env/cohort equality must pass. Never reuse partial R1
receipt as R2 admission. All original caps, full journals, idle host/source freeze, masking, analysis and limits apply.

Interpretation remains logging-only DEV, no qualification, training, impossibility, essentialGT or F-only claim.
All raw stays outside Git under /home/fair/motar_tmp/vnext_hold_diagnosis_20261206/. Old run_r1/source/receipt bytes
remain preserved. Finish independent raw audit, records and local commit within this approved diagnostic unit.
