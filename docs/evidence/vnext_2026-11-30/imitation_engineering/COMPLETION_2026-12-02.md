# Completion of the original 64-episode teacher DEV cohort

Status: **NOT_QUALIFIED; C1′ NOT_READY / NOT_RUN**. This dated follow-up completes the original
planned cohort; it does not replace or change the earlier partial record in [RESULT.md](RESULT.md).
Machine-readable counts, criteria, original source/plan bindings and all eight raw-file hashes are in
[COMPLETION_2026-12-02.json](COMPLETION_2026-12-02.json).

| Outcome | Count / 64 | Rate |
| --- | ---: | ---: |
| Success | 13 | 20.3125% |
| Target contact | 3 | 4.6875% |
| Obstacle crash | 1 | 1.5625% |
| Timeout | 47 | 73.4375% |

Success two-sided Wilson 95% lower bound: 12.2734%. The fixed qualification criteria require success
≥80%, lower bound ≥70%, target contact ≤2% and zero obstacle crashes. Every criterion fails.
All planned seeds102–109 completed eight episodes each; no running outcomes remain. Raw bytes and
source-manifest entries were checked before aggregation. Kernel count was0 in the original plan and0
at takeover; the original first failed recorder's unrecorded pre-count remains NOT_RECORDED.

These are20-bar, old-motion, observed-map R6 teacher DEV results, collected under concurrent CPU
load. They provide no latency evidence. The canceled scan-off control did not run, so this is not
a paired handoff improvement estimate. The historical oracle17/32 used a different teacher contract.
Neither205-bar qualification nor performance with the new route source was measured here.
No GPU execution, training or checkpoint change occurred. Next: qualify a separately frozen repaired
motion source and diagnose the remaining teacher failures before C1′ can be considered ready.
