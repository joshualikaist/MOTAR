# Isaac reward-ordering check v3 (run3): Stage 0 refused the interpreted stage

- **Outcome: STAGE0_STOP_RULE_REFUSED.** The interpreted stage `v3` was **NOT_RUN**. Seeds 63101–63103/63111 are unspent.
  This is the v3 §C3/C3a stop rule acting as designed. It is not an ORDER_* label, because no interpreted stage ran.
- **Approval:** single v3 unit, user answer 2026-12-01 (`user_approval.json`). The approval is consumed: v3 §C3a says a
  Stage 0 refusal costs a new dated file and a renewed approval.
- **Launch:** clean sparse clone of `670e7ae` (`~/motar_tmp/vnext_20261201_codex/order_clone_v3`). Runner guard, pins and
  git all returned no problems. Raw output: `~/motar_tmp/vnext_20261201_codex/isaac_order_run3/stage0/`, bound by
  `raw_SHA256SUMS.txt`.

## Stage 0
- 12/12 batches COMPLETED rc 0; kernel faults 0 → 0. The development analysis (`stage0/summary.txt`) gives
  DEV_NOT_INTERPRETED with V1–V4, V7 and V8 ok. Development item values are not interpreted.
- The runner's qualification check refused `v3`: FINAL_030/060/075 each realised 115/123 = 93.5 % < 95 % (C3a);
  FINAL_CYCLE realised 96.7 %.

## Diagnosis (descriptive, Stage 0 development logs)
- The 8 non-realised episodes are the same envs in all three controls: 2, 9, 35, 40, 73, 101, 109, 117. All 8 are
  CRASH, at end steps 21–32.
- Their straight start-to-target segment passes 0.021–0.204 m from a bar (`segment_clear_m`). The other 115 envs have
  at least 0.253 m (median 0.877 m). The scripted controls fly the straight path with the filter OFF, so these crash
  before the hold law acts.
- Every non-crash episode realised its intended outcome (115/115). Realised terminal distance, median (p5–p95):
  - CONTACT: 0.384 m (0.368–0.398)
  - SUCCESS: 0.617 m (0.602–0.622)
  - SAFE_MISS: 0.780 m
  The v3 closed-loop hold therefore works; the S_F placement admits obstructed straight paths.

## Next
A v4 preregistration (new dated file, independent review, renewed user approval):
- S_F placement requires straight-segment clearance ≥ 0.30 m: the crash radius 0.18 m plus a 0.12 m margin, a
  geometric rule, resampled rather than excluded so the floors hold.
- The user-approved planner-A / runtime FINAL stop-law correction, so that the reward check runs on the corrected runtime.
