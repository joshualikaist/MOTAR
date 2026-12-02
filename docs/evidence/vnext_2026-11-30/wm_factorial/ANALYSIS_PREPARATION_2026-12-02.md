# Prospective M1 factorial analysis tool

Status: **ANALYSIS_TOOL_TESTS_PASS; FACTORIAL_NOT_RUN**. This is engineering preparation, not an
estimated information gain, development-value GO, WM-0A result or TM-v2 adoption.

`tools/vnext_wm0_factorial_analyse.py` consumes fixed-plan seeds/families and paired eight-arm JSONL.
It keeps failures and missing seeds visible, refuses duplicate/unexpected/mixed-lineage records,
and reports incomplete cohorts as INCOMPLETE. Complete-scene results remain descriptive.
Each opt/A baseline gets start/motion main effects and interaction, with whole-scene paired
bootstrap95% intervals (default2000 resamples), density/kind/2x2 strata and actual metric denominators.
Censored undetected M1 remains90s. Zero pre-detection samples have null scores rather than zero.
Pre-detection mass/logp must come from a common sensor/viewpoint replay, distinct from closed-loop
M1 endpoints. Historical orc_gen is not silently renamed as the new fixed-map rule oracle.
The CLI hashes raw/plan/analysis inputs and refuses to overwrite an existing output.

Six synthetic controls verify exact effects despite between-scene offsets, an interaction,
zero-effect/censoring controls, scene-order invariance, incomplete/error bookkeeping, missing
pre-detection metrics, invalid/mixed/duplicate inputs and unavailable small-sample confidence bounds.
See [ANALYSIS_TOOL_VALIDATION_2026-12-02.json](ANALYSIS_TOOL_VALIDATION_2026-12-02.json).

Next: implement and independently review the isolated source sampler and prospective plan,
including same own-map/LOS treatment and genuinely separate start/motion toggles. Only then may
new DEV data be collected. The old confounded WM-0 oracle difference is not a causal decomposition.
The full approved criteria still require400 scenes per behaviour, TM-v1/TM-v2 replication and
held-out retention before any information source is declared worth developing.
