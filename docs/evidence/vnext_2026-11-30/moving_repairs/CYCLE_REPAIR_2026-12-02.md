# Dense203 diagnosis and bounded cycle repair — 2026-12-02

Route qualification remains **FAIL/INCOMPLETE** for v1. The current normalized source has **NOT_RUN** its new full cohort. The source review is PASS only for the cycle bookkeeping repair.

The exact original replay reproduces all32 target position traces through339steps with zero difference and the same25762 planner calls. At failure, all121 candidate replacements change the current executed point;10 also lower the current speed cap. Keeping those guards is necessary. Earlier25 accepted growth candidates had `seen=True`, because growth bypassed history rejection and only backtracks were stored. Last-three-leg identities can also alias legitimate longer closed laps. Read `DIAGNOSIS_dense203_2026-12-02.md` for the causal limits and frozen failed state.

The patch fingerprints full candidate paths, stores every accepted state with a128-key bound, rejects repeated states even after positive relative gain, seeds reset history, and rebases only on successful completed-leg trimming. SHA input canonicalizes signed zero: a fresh reviewer reproduced a prior-path cycle escaping rejection through -0/+0 before normalization. No geometry, motion limit, same-point/cap guard or explicit route-failure rule changes.

Focused19 tests PASS30.074s; fresh reviewer supplied2 plus independent7 controls PASS. Controls reject repeated full paths and accept140 genuinely appended closed laps, cover history bounds, signed-zero rejection, point/cap rollback, subset reset/recovery and successful/failed trimming. Old-source regression FAIL and pre-normalization signed-zero FAIL remain preserved. See `REVIEW_cycle_source_r0.md` and `CYCLE_REPAIR_VALIDATION_2026-12-02.json`.

The separate pre-normalization DEV32-target dense203 replay fails again after388/600steps inenv26. Its measured prefix has no contacts, static/dynamic unsafe sweeps or stationary steps; kernel0→0. These diagnostics are not qualification. Hypothesis that cycle exclusion alone solves route continuation is rejected for that DEV candidate. The normalized final variant was not replayed; no new official matrix is claimed.

Next work is continuation feasibility before a future-tail replacement becomes committed motion, with the current executed primitive preserved. Source/control correctness and indefinite route viability are different obligations. Any judged retry needs a new committed source, plan amendment, fresh output and the complete14-cell matrix; no older passing cells are pooled. Teacher, C1′, main publication, GPU/Isaac and TM-v2 remain open.
