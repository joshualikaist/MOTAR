# Isaac reward-ordering check v2 (run2): result

- **Label: `ORDER_INVALID`** (section 9 of `docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md`).
- **Review:** independent results review r1 (Claude Opus 5.5, fresh context, read-only) gave **PASS_WITH_LIMITS**: the label
  and its reading are correct (copy `REVIEW_results_r1.md`).
- **Approval:** single unit, Stage 0 then Stage 1 if Stage 0 qualified, user answer 2026-12-01 about 14:02 KST (`user_approval.json`).
- **Launch:** clean clone `01dc7f9` at `~/motar_tmp/vnext_20261201_codex/order_clone_v2`. Fresh preflight returned `problems: []`
  (`prelaunch_preflight.json`). Output went to `~/motar_tmp/vnext_20261201_codex/isaac_order_run2/`, bound by
  `raw_SHA256SUMS.txt`.

## Execution
- **Stage 0:** all 12 development batches COMPLETED, rc 0. Analysis: `DEV_NOT_INTERPRETED`, V1–V3 hold.
  - The runner's load guard (1-min load > 3.0, raised by the preceding batches) refused the next batch 4 times. Each
    refusal came before a worker started.
  - The operator then waited for load ≤ 1.5 and ran an exact-config `--resume` (`stage0_resume_loop.sh`/`.log`). The
    original stage deadline was kept and no failed batch was retried.
  - The review found this compliant with §12 items 3 and 6. Timing values come from a host at load 1.3–2.9 and are
    descriptive only.
- **Stage 1 qualification:**
  - Compute: `COMPUTE_QUALIFIED`, 56.5 min projected total, so 63003 was kept (`stage1_projection.json`).
  - Memory: the runner's b+M ≤ 7,444 MiB check passed.
- **Stage 1:** all 20 batches COMPLETED, rc 0, in one pass (`stage1_loop.log`).
- **Host:** kernel fault count 0 → 0 over every process (V7).

## Decision
V1, V2, V3, V7 and V8 hold. **V4 fails**:

| Scripted control | Required outcome | Realised |
|---|---|---|
| FINAL_030 | CONTACT | 118/122 |
| FINAL_060 | SUCCESS | 118/122 |
| FINAL_075 | SAFE_MISS | **0/122** (118 SUCCESS, 4 CRASH) |
| FINAL_CYCLE | ≥ 3 cycles | 117/122 |

Per section 9:
- No item is interpreted. The I1a–I6 statuses printed in `stage1/summary.txt` are not results.
- C1 is NO-GO with this reward until the fix-and-rerun path: a v3 preregistration, CPU checks, independent review and
  **new user approval**, then seeds 63101–63103/63111.
- Seeds 63001–63003/63011 are spent.

## Diagnosis (descriptive, review r1 finding 1–2; allowed by §9 step 2)
- **Cause: braking overshoot, not a distance-definition mismatch.** The approach law, OutcomeTracker, the reward and the
  logged `target_dist` all use the same 3D centre distance.
- **The overshoot:**
  - At the stop decision the vehicle moves at about 0.44 m/s (median). The law's latency term uses the commanded speed,
    about 0.15 m/s.
  - The vehicle therefore travels about 0.19 m further. Median minimum distance: FINAL_075 0.572 m, FINAL_060 0.422 m.
- **Effect on FINAL_075:** its stop point is only 0.05 m outside the 0.70 m SUCCESS boundary, so it lands in SUCCESS.
- **Effect on FINAL_060:** it holds 14 mm outside the 0.40 m CONTACT radius and pays the overshoot penalty on every hold
  step (approach term mean −19.6). This alone produces the uninterpretable I2b and I6 statuses.

## What v3 must address (review r1)
- **FINAL controls:**
  - realise the intended distance with margin: latency correction on measured speed, or closed-loop distance hold;
  - keep stop points away from the 0.40/0.70/0.85 m boundaries;
  - decide what FINAL_060 stands for.
- **Stage 0 rule:** check V4 at full episode length in Stage 0. Stage 0 already showed FINAL_075 0/123 SAFE_MISS before
  Stage 1 launched; this was compliant, but avoidable.
- **I6 bound:** `max(0, ·)` (two crash episodes gave a negative B).
- **Known-bads:** show KB4/KB7 can fail once the controls work.
- **Runner:** a cool-down between batches, in the runner or named in the preregistration.
- **Analysis outputs:** hash them.

## Wording limits
- Say "ORDER_INVALID (V4)". Do not say the reward ordering passed or failed, and do not quote item HOLDS/FAILS as results.
- Planner-A outcome shares in `stage1/summary.txt` are development references only, not X3 evidence.
