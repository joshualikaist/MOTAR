# Isaac reward-ordering check v4 DEV (D-2026-12-01-4): result

- **Label: DEV_NOT_INTERPRETED** (a development run; no preregistration; never a gate or an ORDER_* claim).
- **Approval:** user, 2026-12-01 about 21:54 KST (`user_approval.json`). It also covered the STOP-HOLD trigger reading
  and checking the bench early-stop risk.
- **Source:** clean sparse clone of `9b11de6` (planner-A / runtime stop-law fix `1ca6774`, S_F straight-path clearance
  ≥ 0.30 m, DEV stages). Run plan: `RUN_PLAN.md`.
- **Execution:**
  - dev_stage0: 12/12 batches completed.
  - dev_full: 20/20 batches completed, rc 0, kernel faults 0 → 0. Raw output is in
    `~/motar_tmp/vnext_20261201_codex/isaac_order_dev4/`, bound by `raw_SHA256SUMS.txt`.
  - The first dev_full launch was refused by the idle-start rule (load 2.48 > 1.0) before creating any output. It was
    relaunched after load fell to 0.89 (`run_full.log`).

## FINAL scripted controls (dev_stage0, the four FINAL batches at full length)
- CONTACT, SUCCESS and SAFE_MISS each realised **116/116 (100 %)**, with no crash on the way in (v3 run3: 93.5 %).
- Realised terminal distance medians: CONTACT 0.380 m, SUCCESS 0.617 m, SAFE_MISS 0.780 m.
- V4 still fails on placement: only 116 (dev_stage0) and 114 (dev_full) of 128 S_F envs found a placement with
  ≥ 0.30 m path clearance; the floor is 120. I2a, I2b and I6 are therefore NOT_TESTED by floor, although their point
  estimates have the intended sign: +22.25, +6.16, bound 114/114.

## Development item values (dev_full; not interpreted)

| Item | Mean | 95 % CI | Status |
|---|---|---|---|
| I1a HOVER − RECKLESS | +17.50 | 16.78–18.16 | holds |
| I1b A_R6 − HOVER | +4.01 | 3.40–4.66 | holds |
| I3 GTSTOP − RECKLESS | +18.14 | 17.82–18.45 | holds |
| I4 ALIGNED − BLIND | −0.109 | −0.312–0.082 | **fails** |
| I5 crash/contact returns | 0 non-negative | max positive 10.98 | holds |

I4 is a reward-design issue to settle before C1. Review r1 of run2 found the first-detection term cancels the
blind-motion term.

## Planner A after the stop-law fix (descriptive)

| A_FINAL (S_F) | Minimum distance p0 / p5 / p50 / p95 | Share < 0.50 m | Success / SAFE_MISS / timeout / contact |
|---|---|---|---|
| run2, legacy law (63011) | 0.417 / 0.439 / 0.520 / 0.640 | 38.5 % | 95.9 % / 0 / 4.1 % / 0 |
| dev4, fixed law (69771) | 0.523 / 0.561 / 0.631 / 1.941 | 0.0 % | 74.6 % / 14.9 % / 10.5 % / 0 |

- The fix removes the near-contact holds: nothing came within 0.50 m.
- It is now too conservative: 14.9 % SAFE_MISS and 10.5 % timeouts, against 0 % and 4.1 % before. The bench early-stop
  risk is confirmed in Isaac.
- A_R6 (S_H, 384 episodes): success 21.1 %, SAFE_MISS 6.8 %, crash 0.5 %. Run2 had 31.5 % / 1.3 % / 0.5 %; seeds and
  placement differ, so this is descriptive only.
- **Next:** tune the STOP-HOLD trigger margin and the hold law so planner A settles near 0.60 m without early stops.
  This is a development change.
