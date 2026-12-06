# Dense A3 DEV stopped before the first learning update

Verdict: **INCOMPLETE_DEV**. Source `0f016a7178d1cddcc925907467724626fccc1a4f`. The reviewed dense plan was launched after the user's current 60% usage report. Initial safety validation passed. The first A training batch (203 bars, 656 environments, 600 steps) then exceeded its fixed 1,800-second budget during CPU target-route preparation. **No training rollout or optimizer update completed; no learned checkpoint or A/B efficacy result exists.** Full-600 training memory admission remains NOT_TESTED.

| Initial validation bars | Episodes | Success | Obstacle crash | Target collision | Contact episodes | Route exclusions |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 170 | 128 | 4 | 0 | 2 | 3 | 0 |
| 205 | 128 | 5 | 0 | 0 | 0 | 0 |

These are untrained-policy validation measurements, not learning gains or qualification. Contact episodes and terminal contact are separate counters; neither substitutes for target collision.

The coordinator split the 656 target tapes into four static chunks of 164 environments. Three workers became idle while one kept computing. The exact environment and expensive operation were not recorded; a single pathological route is a hypothesis, not an established root cause. This observation identifies preparation as the immediate bottleneck, not insufficient GPU memory. Subsequent one-batch prefetch cannot remove the cold first-batch wait.

The operator sent SIGTERM only to the actual driver after the fixed batch deadline had elapsed. The reviewed enclosing launcher cleaned its owned descendants and produced closure receipts: kernel 0→0, exact unchanged source/HEAD, no closure errors, rc −15. The hard-stop intervention was needed because `future.result(timeout=1800)` is followed by another wait and executor shutdown in cleanup; the preparation deadline alone does not reliably bound process lifetime. No source, seed, target, reward, outcome, filter or safety rule changed. Original actor checkpoint SHA is rechecked in the companion JSON. Previous attempts and pilot evidence remain in their own folders.

All owned learning/route workers ended. TensorBoard PID362987 and desktop RustDesk PID3039730 were retained. Inner CURRENT_STATUS and the ETA monitor's copied main status can still say RUNNING_DEV; enclosing `a3_unit_r1/UNIT_ABORT.json` and actual process inventory establish that the run ended. No completion ETA can be derived without a completed training cell. The prior short pilot's 91–92% GPU occupancy does not prove full-length memory admission or throughput.

Next: isolate preparation time by environment and fix bounded execution/cleanup while preserving exact deterministic scene/tape values, independently review the repair, then use a new amendment/output directory for another attempt. Do not replace slow seeds, freeze the target, shorten episodes, extend the fixed budget, or relabel this attempt. No retry or new GPU run was launched after the stop. Independent result audit is recorded alongside before the local record commit. Global PUBLIC_CPU remains historical FAIL; no push/main merge.

The companion JSON binds the initial results, launch/usage observation, deadline control, closure and original checkpoint by SHA-256. Persistent raw root: `/home/fair/motar_tmp/vnext_success_replay_20261206/`.

Closure limits: training.log includes a resource_tracker warning about 10 leaked semaphore objects. Empty closure_errors means the enclosing kernel/source checks succeeded, not that the child emitted no warnings. The metadata monitor watched inner completion paths and missed the enclosing abort; it was explicitly stopped afterward, with A3_ETA_STOP.json preserved. Its stale status file was not rewritten.

Independent raw-result audit: **PASS_WITH_LIMITS**, reviewer `/root/dense_a3_abort_review`, model UNKNOWN, 59 checks passed. This confirms the accuracy of the INCOMPLETE_DEV record, not readiness to retry or a learning GO. See [REVIEW_SUCCESS_REPLAY_DENSE_A3_ABORT_2026-12-06.md](REVIEW_SUCCESS_REPLAY_DENSE_A3_ABORT_2026-12-06.md).
