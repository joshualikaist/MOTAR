# Independent full-geometry CPU route results review r0

Reviewer: `/root/route_results_review`; model identifier: `UNKNOWN` (not exposed). Fresh context, read-only source/data inspection; writes confined to this review directory. Independent review verdict: **PASS for truthful failure recording and measured-prefix validation**. Preregistered route gate: **FAIL/INCOMPLETE**. This is not a GO or motion-lineage adoption.

## Actual fixed matrix

The frozen source is `74041a869cd161a23e8a0894d5fb047abcf17f05`, branch `vnext/dev`. PLAN SHA-256 is `d620cf28ae2e16bca0f6be10eddf54d4427df274851f8dd750e6cb8828a942f4`. No earlier/pilot cells enter this review.

| Density | Seeds | Actual state | Complete 60s episodes |
| --- | --- | --- | ---: |
| 205 | 101,102,103,104,202 | Five complete 600-step cells | 160 |
| 205 | 203 | FAIL_METRICS; 339 measured steps for all 32 environments | 0 |
| 205 | 301 | NOT_RUN_AFTER_FAILURE | 0 |
| 20 | 101,102,103,104,202,203,301 | All seven NOT_RUN_AFTER_FAILURE | 0 |

The intended denominator remains 448 episodes: 224 per density. Only 160/224 dense and 0/224 sparse episodes completed. The failed 32-environment prefix contributes no complete episodes. Eight queued cells (256 episodes) have receipts and no output JSON/NPZ or child PID. The exact 14-cell manifest is retained; no replacement/retry or passing-only cohort exists.

The actual failure is `RuntimeError: moving target route failure (env IDs [26]): env 26: route-end replan exhausted goal draws without a valid route (lookahead_attempts=64); stationary fallback forbidden`. The runner retained a paired 339-step prefix and explicit error. The driver correctly rejected incomplete counts/error and stopped every queued cell. This violates the frozen zero-route-failure and all-224-per-density criteria, independent of the clean metrics below. Root-cause repair was outside this read-only review.

## Independent raw recomputation

`analyze.py` imports numpy only and never imports the production planner, metric code or dynamics. Every actual JSON, every cell receipt and all six actual NPZ files were read. Results agree with the retained receipts and raw arrays with no audit discrepancy.

Across the five complete cells plus the failed prefix:

- 106,848 position-derived speed samples, reported-velocity acceleration samples, static full-planning swept certificates and moving-obstacle environment certificates were independently checked. Position acceleration and heading each contain 106,656 samples. Both real moving boxes were checked individually: 213,696 relative sweeps.
- Maximum actual vector acceleration: **0.8571752094520654 m/s²**. Maximum velocity-direction heading rate: **40.566961117293836 degrees/s**. Reported and position-derived maxima agree; initial reported velocity is zero and its first-motion transition is included. No threshold relaxation was used.
- Maximum absolute position-derived/reported velocity mismatch: **7.450580596923828e-8 m/s**, below 1e-5.
- Zero independently reconstructed point contacts, static/full-envelope unsafe sweeps, actual moving-box unsafe relative sweeps, stationary steps and slow endpoint steps with remainder <=1e-4 m.
- Minimum support clearance: **0.7366835254228556 m**. Minimum strict admissible-boundary slack: **0.21818539605143883 m**. Raw arena bounds independently agree with +/-20 m arena, 1.25 m boundary margin and retained target support.
- There are **2,201** measured speed samples below0.3 m/s. They are reported without classifying them as unnecessary; this gate does not establish unnecessary-stop feasibility.

Geometry uses every planning slot with both actual half extents positive, as `_set_geo` defines. There were123 inactive slots across the six32-environment cell geometries; zero-size slots were not converted into obstacles. Both actual dynamic centres match the final two retained planning centres; their planning half extents are0.95 m and real half extents0.3 m. No moving obstacle was deleted or ignored.

Actual dynamic motion was independently reconstructed from the retained centres and phases and source definition: `x=cx+0.6*sin(0.25*t+phase)`, `y=cy`. Every relative chord was tested with target support plus real box half extents plus the analytic sine/chord deviation bound `0.6*0.25^2*0.1^2/8 = 0.000046875 m`. Positive separation and endpoint-safe crossing rejection controls passed for static and moving certificates; all actual runner controls also have nonzero positive and negative counts. Independent certificates match every retained raw certificate boolean.

These are measured-prefix facts, not completion of failed/queued episodes or a guarantee beyond retained intervals.

## Integrity and limits

Every PLAN source entry was rehashed and matches SOURCE_SNAPSHOT, actual runner source_before/source_after manifests, and driver before/after bindings. PLAN, copied runner and copied driver match frozen hashes. Every actual output JSON matches its driver receipt SHA-256. Kernel logs match their hashes and independently recounted crash counters are0 before and0 after; telemetry is available and the host-fault criterion does not invalidate this attempt. No driver exception was recorded.

`ANALYSIS.json` binds64 captured inputs by SHA-256, checked again before writing the analysis. `SUPPLEMENT.json` also lists each of the six raw NPZ hashes and verifies exact derivative sample counts and arena bounds. NPZ launch-time hashes were not written by the driver: the review binds the retained bytes at review time, verifies stable bytes during its analysis and corroborates their metrics/certificates against launch JSON; it does not invent historical NPZ hash telemetry.

Analysis ran after the root's explicit cohort-ended signal, on CPU10, nice10, one numerical thread, CUDA hidden, VM cap8GiB and timeout120s. No source/raw/checkpoint bytes were edited and no research run was repeated. The inherited user-reported50% usage at2026-12-02T05:07:31.029642+00:00 is a past observation, not live telemetry.

No wall-clock performance, held-out generalization, Isaac execution, teacher qualification, C1 readiness, flight, full TM-v2 adoption, diversity or ETH-distribution conclusion follows.

## Git Traceability

Branch: `vnext/dev`. Reviewed source/base SHA: `74041a869cd161a23e8a0894d5fb047abcf17f05`. New commit: none (read-only delegated review). Changed repository files: none. Verification: independent full actual-data/prefix audit PASS, frozen gate FAIL/INCOMPLETE; analyzer and supplement found no discrepancies. Working tree: not changed by reviewer. Remote push: NO. Main merge: NO. Raw/checkpoint integrity: unchanged; hashes preserved in analysis bindings.
