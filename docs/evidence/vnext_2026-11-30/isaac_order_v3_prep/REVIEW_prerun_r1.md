# Pre-run review r1: Isaac reward-ordering v3 (fix-and-rerun after run2 ORDER_INVALID)

- **Reviewer:** Claude Opus 5.5 (`claude-opus-5-5`), fresh context, independent, read-only on every input.
  Wrote only to this folder. No GPU, no repository edit, no commit.
- **Date:** 2026-12-01
- **Under review:**
  - commit `e95ec73` on `vnext/dev` (diff vs `c341258`: `tools/vnext_order_run.py`, `tools/vnext_order_analyse.py`,
    `tests/test_vnext_order_tools.py`, `WORKLOG.md`);
  - the external draft `~/motar_tmp/vnext_20261201_codex/v3_prep/prereg_vnext_isaac_order_v3_DRAFT.md` and the files
    beside it.
- **Context read:** `AGENTS.md`; `docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md` (§§5–9, 12, 15, 17);
  `docs/evidence/vnext_2026-11-30/isaac_order_run2/RESULT.md` and `stage1_projection.json`; the raw run2 ledgers
  (`~/motar_tmp/vnext_20261201_codex/isaac_order_run2/{stage0,stage1}/batches.jsonl`).

## Verdict: **GO_WITH_FIXES**

- **Science:** sound. The draft follows v2 §9's fix-and-rerun path. Scientific criteria are unchanged apart from three
  disclosed changes, each fixed before any v3 measurement and each stricter or a definitional repair (C2, C3, C6). The new
  FINAL controls realise their outcomes with margin on every dynamics variant I tried. The known-bads stay non-vacuous.
- **Fixes before launch:**
  - one launch blocker (P1-1, disk), which the runner itself would catch fail-closed;
  - two P2s to fix before the v3 preregistration is committed: the compute projection, and the untested mixed-length
    Stage 0 analysis path.
- No open scientific P1.

## Checks I ran myself

| Check | Result |
|---|---|
| Ordering-tool tests: `tests/test_vnext_order_tools.py`, CPU, `CUDA_VISIBLE_DEVICES=""`, `ulimit -v 17825792`, cores 6–15, `timeout 1200` | **39 tests OK in 44.3 s** (log: `tests_run.log` in this folder). The draft's 351.5 s came from a loaded host; the result is the same. |
| Diff scope `c341258..e95ec73` | Only the 4 files named. No `motar_vnext/*`, `aerial_gym/*`, entry or launcher source changed. |
| v2 §15 pin table (38 rows: 35 sources + 3 B0 evidence files) vs bytes at `e95ec73` | 36 rows identical. Only `tools/vnext_order_run.py` (`ac9ef9c4…`) and `tools/vnext_order_analyse.py` (`0add5d49…`) differ. Both equal the hashes in draft §6. |
| Bench evidence pins | `bench_all12_2x40` and `bench_sf_full_16x600` `run_config.json`: runner `ac9ef9c4`, analysis `0add5d49` (the same bytes as committed). |
| Independent re-simulation of the hold law on the fitted Isaac model (my script `zone.py`, 400 episodes per cell) | See finding P3-5. Every cell realised 400/400 of the intended outcome. |
| KB4/KB7 on the model under slow and fast dynamics (`kb7.py`) | KB7 → I2a −4.46 to −4.93 (per-episode max −3.56). KB4 → I2b −1.84 to −4.59. Base I2a +22.1 to +22.5. |
| Disk | `df -B1 /` free **1,352,167,424 B**. `order_clone_v2` = 272,867,957 B. |

## 1. v2 §9 fix-and-rerun compliance

| §9 step | Status |
|---|---|
| (1) record as is | Run2 recorded as `ORDER_INVALID` (V4), never relabelled. |
| (2) diagnose from logs | Done (§0). The alignment check reproduces the logged commands to 1.9e-7. The plant fit is disclosed as development use of spent logs. |
| (3) v3 file stating every change with reason | C1–C9. I compared the runner/analysis diff line by line against C1–C9 and found **no undisclosed scientific change**. The removed `v2` stage key became `v3` with the same seeds (C8). Fresh Stage 0 seeds (C4). Stage caps (C3). Per-batch V2 (C7). `stop_step` semantics (C1, read by no item; I verified the analysis reads only `phase`, in `cycles_completed`). |
| (4) CPU bench + unit tests | Tests pass (I reran them). All-12 bench smoke 2×40 and S_F 16×600 smoke ran on the committed bytes. One changed path is not smoke-tested: P2-2. |
| (5) B0 | Stands; see §5. Wording nit: P3-1. |
| (6) independent review | This review. |
| (7) renewed approval | Required explicitly (header, §7, §8). |
| (8) seeds 63101–63103 / 63111 | `SEED_SETS["v3"]`. `--stage stage1` refused via `SPENT_STAGES` (`tools/vnext_order_run.py:149`, `:1495`), with a test. New output `isaac_order_run3`, new clone `order_clone_v3`. The pin table is filled at commit. |

**Changed criteria and whether each was fixed before measurement rather than tuned to pass:**

- **C2, V4 realised-distance margin:**
  - It only makes V4 harder: a control on a band edge now fails.
  - It is motivated by run2 review F3 and set before any v3 seed.
  - It is applied to the median of realised terminal distances only, with 0.03 m margin.
  - Accepted.
- **C6, I6 `max(0,·)`:**
  - This repairs a definition, not a threshold. The approach sum is ≥ 0 by construction (`max(d_best − dc, 0)` per
    step), so a negative B was violated whatever the reward did.
  - Its effect on KB1 is limited to the moving-away episodes (2/122 in run2). KB1 needs ≥ 90 % violations, so the
    change is immaterial to it.
  - Accepted.
- **C3, Stage 0 length and cap (30 → 40 min) and the V4 stop rule:**
  - These are operational. They add a stop condition and make no item easier.
  - Accepted.
- **Hold targets:**
  - The 0.10 m CONTACT target was chosen on the model to keep KB7 sensitive. That is a pre-measurement choice that
    makes the check *stricter*: the model's I2a falls from +25.9 to +22.3.
  - The 0.77 m target sits at the SAFE_MISS band centre.
  - Neither is tuned toward an item passing.
- **I4:** I4 is explicitly left unchanged despite run2's F10, which avoids a log-motivated criterion change. Correct.
- **Spent logs:** using run2's spent logs to fit the speed response is "the logs may motivate the fix" (v2 §9 step 2).
  - The fitted quantity is a plant property: commanded vs measured horizontal speed. No item outcome is used.
  - v3's interpreted seeds and Stage 0 seeds are fresh.
  - Acceptable, and disclosed as such (C4, §4).

## 2. New FINAL controls

- **Law:** `final_hold_speed` (`tools/vnext_order_run.py:566-586`).
  - The numpy and torch paths are equivalent (tested).
  - Signs: v_c = (v·rel)/d, positive when closing. It reduces e, which is correct.
  - `robot_linvel` is the world-frame state, the same source as the `speed_xy` the plant was fitted on.
- **Requester (`:661-669`):** stays closed-loop to the end; no latch.
- **FINAL_CYCLE GO:** effectively unchanged. With d > 1.6 m the command saturates at 0.5 m/s in both v2 and v3.
- **CONTACT control (hold 0.10 m):**
  - The steady crawl obeys v ≈ 0.75 (d − 0.10). It stays positive until d = 0.10, so CONTACT is guaranteed absent
    obstacles.
  - At d = 0.70 the crawl is ≈ 0.45 m/s, far above the 0.15 m/s stop speed, so no SUCCESS hold can complete on the way
    in.
- **SUCCESS and SAFE_MISS controls:**
  - Both are realised on every model variant (table in P3-5).
  - The success-zone majority in the last 1 s of the hold is 10/10 for FINAL_060 in every variant. The `zone_window`
    rule of `OutcomeTracker` is therefore not near flipping SUCCESS to SAFE_MISS.
  - Terminal FINAL_060 stays in 0.602–0.636, at least 0.034 m inside the C2 upper edge of 0.67. Terminal FINAL_075
    stays in 0.773–0.806, inside [0.73, 0.82].
- **Not modelled:**
  - D's FINAL caps on reverse commands, vertical offsets, yaw coupling, PhysX contact.
  - The bench test runs the law through the real `VNextRuntime`/D action path. Isaac realisation is decided by Stage 0
    V4 at 128 envs × 600 steps (C3), which is the right guard.
- **Stage 0 stop rule:**
  - Implemented in `qualification_problems` (`:1406-1410`). The runner refuses `v3` unless the Stage 0 summary has V4
    true and Stage 0's `batch_max_steps` map shows the FINAL controls at 600.
  - It would have caught run2's gross failure (FINAL_075 0/123 in Stage 0).
  - It does not guard against a marginal case, e.g. 91 % in Stage 0 and 89 % in Stage 1. See P3-3.
- **FINAL_060 redefinition:**
  - v2 already intended "stop at d* = 0.60 m", which charges no overshoot penalty. Run2's 0.42 m rest was the defect. So
    I2b (SUCCESS vs SAFE_MISS terminal ordering) and I6's paired term (FINAL_060 − FINAL_CYCLE) test what v2 intended.
  - What is lost is any incidental overshoot-penalty exposure in FINAL_060. §4 discloses this, and FINAL_030 still
    exercises the penalty on its way to contact.
  - No change to the claim.

## 3. Known-bads

- **KB4 → I2b** (model −1.84; slow dynamics −2.05 to −4.59) and **KB7 → I2a** (model −4.7; range across variants
  −4.46 to −4.93):
  - Both flip once the controls realise their outcomes. Run2 review F7 had found them vacuous.
  - The bench run on the real reward agrees: KB4 −1.84, KB7 −4.52.
  - Positive control: base I2a +22.3, I2b +6.16.
  - KB7's margin depends on FINAL_030's overshoot sum (−3.2 to −3.7 on the model). It would vanish only if the crawl
    below 0.60 m took about 2.5× longer than modelled.
- **KB1 → I6:** the cycle GO phase is unchanged and repeated approaches still violate the bound; the bench run fails I6.
- **KB2 → I5/I3:** FINAL_030 contacts under r_contact +5 stay non-negative.
- **KB3 → I4, KB5 → I1b:** S_H behaviours unchanged.
- **Coverage:** the synthetic suite has positive and negative controls for every gating known-bad, and a
  v3-realistic KB4/KB7 case.

## 4. Runner and analysis changes

- **Cool-down** (`wait_for_load`, `:1336-1357`; loop at `:1606-1610`):
  - It uses the monotonic stage deadline and stops with `UNIT_WALL_CAP` before the next poll would pass the deadline.
  - It runs before `run_one`, so the load ≤ 3.0 guard is unchanged. Ledger `cooldown` events are ignored by
    qualification and analysis, which only read `start`/`end`/status.
  - On `--resume` the original deadline is restored (`:1546-1553`), and `batch_max_steps`, `final_law` and
    `final_hold_m` are added to the keep list. A run2 folder therefore cannot be resumed with v3 code.
  - Unit-tested with an injected clock (wait, idle, deadline). The launch-loop branch is not exercised (P3-4).
- **Stage 0 full length:**
  - `batch_max_steps` sets 600 for the four FINAL controls. `run_one` passes it (`:1653`).
  - The worker refuses a mismatch for Isaac `stage0` (`:1134-1137`).
  - `run_config` records the map (`:1471`); the disk preflight sums per batch (`:1559`).
  - Analysis V2 is per batch via the worker meta's `max_steps` (`tools/vnext_order_analyse.py:514-522`). The logic is
    correct on reading, but **untested** (P2-2).
- **Qualification refusal on V1–V4:** correct. Its positive and negative controls use the real summary writer.
- **Analysis hashing:** `SHA256SUMS_analysis` is exclusive-create and part of `OUTPUTS`, so the overwrite refusal
  covers it. It chains `SHA256SUMS_<stage>`. Gap: the ledger `batches.jsonl` (with the new `cooldown`/`guard_after`
  records) is bound by no hash file (P3-2).
- **`guard_after`:** never fatal. A failed `nvidia_query` gives `None`.
- **Exclusive create:** unchanged.

## 5. B0

- The diff touches no source in B0's receipt keys: `PIN_KEYS_ENV` plus `motar_vnext/*`, checked by `pin_problems`
  (`:464-477`). The runner and analysis are not receipt keys.
- The 33 other pins and the 3 B0 evidence hashes are byte-identical.
- v2 §17.3 already decided, for a runner-only change, that B0's label and receipt remain. The same reasoning applies:
  **B0's receipt stands.**
- Stage 0 still requalifies memory: M is re-measured, now with the longer FINAL batches, which is if anything more
  conservative.
- Wording nit: P3-1.

## 6. Compute and disk

- **Compute:** see P2-1 for the estimate. The source-enforced Stage 1 cap is not at risk: run2 Stage 1 took 19.7 min of
  wall time, plus about 20 × 45 s of cool-down.
- **Disk:** see P1-1. It is the binding constraint.

## Findings

### P1 (must be resolved before launch)

**P1-1. The planned clean clone and the runner's disk preflight cannot both fit on the current free disk.**
`tools/vnext_order_run.py:1559-1565`; draft C8 and §7 step 2.

- The runner requires free space ≥ planned raw size + 1 GiB:
  - Stage 0: 43,868,160 + 1,073,741,824 = **1,117,609,984 B**;
  - Stage 1: 156,672,000 + 1,073,741,824 = **1,230,413,824 B**.
- Free now: **1,352,167,424 B**. A clean clone the size of `order_clone_v2` (272.9 MB, sparse, `results/**` excluded)
  leaves ≈ 1.079 GB. Both stages would then be refused.
- Without a clone, Stage 1 would pass with only about 100 MB of headroom after Stage 0's outputs (~20 MB). Other
  sessions' writes (journal, claude-mem, logs) eat into that.
- The refusal is fail-closed and comes before any batch, so no seed is burned. But the approved unit would end without
  a result, or end between Stage 0 and Stage 1.
- **Fix:**
  - add the disk arithmetic to §7/§8: clone size + Stage 0 + Stage 1 + analysis + 1 GiB;
  - get the user's decision on freeing space (deletions need approval each time), or on a narrower clone. A narrower
    sparse checkout that still contains every runtime source, resource, the prereg and the three B0 evidence files would
    need to be stated as in v2 §17.2;
  - re-verify `df -B1` immediately before each stage.

### P2 (fix before committing the v3 preregistration)

**P2-1. The amended compute rule (C5) is not worked out, is outlier-sensitive and is not implemented.** Draft C3/C5;
v2 §12 compute rule.

- The draft gives a Stage 0 projection (14.8 min plus waits) but no projected total against the 90-min launch rule.
- My estimate from run2's measured walls (`batches.jsonl`):
  - Stage 0 elapsed ≈ 8 × 28 s + 4 FINAL batches at full length (31/32/32/56 s in run2 Stage 1) + 12 cool-downs of
    ~40 s (run2's operator waits from ≥ 2.4 to ≤ 1.5 took 45–55 s) ≈ **14–16 min**;
  - Stage 1 projection: run2's basis gives 2,847 s, plus 20 × max wait (≈ 50–60 s) ≈ **64–68 min**;
  - total ≈ **80 min**, about 10 min below 90.
- A single long wait drives the 20× term, e.g. the wait before the first batch, which depends on external load rather
  than on the runner:
  - at a 90 s maximum, 63003 is dropped (I1b power 0.915 in the 4 % scenario);
  - above ≈ 110 s, Stage 1 is not launched at all.
- The run2 projection script (`~/motar_tmp/vnext_20261201_codex/resume_stage0_projection_v2.py`) has no cool-down term,
  so the amended rule exists only in prose.
- **Fix, before measurement:**
  - state exactly which waits count (e.g. inter-batch waits only, excluding the pre-first-batch wait) and which
    statistic is used;
  - write the expected total in §C3/§C5;
  - provide the projection script (or a runner function) that reads the ledger `cooldown` events, with a test.

**P2-2. The mixed-length Stage 0 path is not smoke-tested end to end.** `tools/vnext_order_analyse.py:514-522`;
`tools/vnext_order_run.py:1134-1137, 1471, 1653`.

- No bench launch and no synthetic analysis test covers a run whose `cfg.max_steps` is 120 while some batches' meta
  `max_steps` is 600.
  - Tests at lines 116-121 and 333-382 check `batch_max_steps` and `qualification_problems` only, and mock `analyse`.
  - Both bench smokes used uniform step counts (`bench_dev` 40 and 600).
- Which outcomes need checking:
  - V2 holding with unfinished envs in the 120-step batches (positive);
  - V2 failing with an unfinished env in a 600-step FINAL batch (negative);
  - V4 computed on the full-length FINAL batches inside a 120-step run.
- These decide whether Stage 0 qualifies. A defect would surface only on the GPU, after approval: at best a wasted
  Stage 0, at worst a wrongly qualified Stage 1. The gate checklist rule is "smoke every changed runner path before
  commit".
- **Fix:**
  - add a synthetic analysis test with mixed lengths, both the positive and the negative case;
  - optionally run a short bench `--stage stage0 --dev-no-prereg` launch to exercise `run_one`'s per-batch
    `--max-steps` and the recorded `batch_max_steps`. If it uses 69721/69731 on the bench, disclose it; the draft calls
    those seeds "never run before".

### P3 (should fix or note)

**P3-1. B0 wording (v2 §9 step 5).**

- Literally, step 5 says "otherwise a B0 amendment decides".
- Fix: state in C9 that this section *is* that decision (no B0 rerun, receipt unchanged). Cite the v2 §17.3 precedent
  and the empty diff over the receipt keys.
- Substantively, B0 stands (§5).

**P3-2. Provenance gaps.**

- `qualification_problems` (`tools/vnext_order_run.py:1395-1410`) reads `summary.json` without checking it against the
  new `SHA256SUMS_analysis`. This is cheap to add now that the hash exists.
- `batches.jsonl`, which now carries the `cooldown` and `guard_after` records, is bound by no hash file. Bind it in the
  record commit, as run2 did with `raw_SHA256SUMS.txt`, or in `SHA256SUMS_analysis`.

**P3-3. Stage 0 V4 uses the same 90 % floor as Stage 1.**

- Gross failures are caught. A marginal Stage 0 pass (90–93 %) can still yield `ORDER_INVALID` in Stage 1.
- Run2's S_F crash and miss rate (~3 %) puts the realistic ceiling near 96–97 %, so this is unlikely.
- Optional fix: a pre-measurement stricter Stage 0 floor (e.g. ≥ 95 %), or at least a sentence on the residual risk.

**P3-4. Cool-down stall and seed use.**

- If external load stays above 1.5 for about 70 min of Stage 1, the stage stops with `UNIT_WALL_CAP` part way through.
  Its interpreted seeds are then partly used, and same-seed retry is not authorized.
- Fix: in the preflight (v2 §12.3), record the idle baseline load and require no foreign compute jobs. Consider
  refusing to *start* Stage 1 unless the idle 1-min load is ≤ ~1.0.
- The launch-loop `break` on a failed wait (`:1606-1610`) has no test; the code is simple.

**P3-5. Realisation evidence I computed on the fitted model.** Recorded here for the record; development only, never
results.

- Setup: hold targets 0.10/0.60/0.77; 400 episodes per cell; `zone.py`, copied into this folder, which is the
  logic of `tune_hold.sim` plus a hold-start/zone count.
- Every cell realised 400/400 of the intended outcome.

| Variant | FINAL_060 terminal p0–p100 | FINAL_060 hold start p0 | FINAL_075 terminal | FINAL_075 min d p0 |
|---|---|---|---|---|
| nominal | 0.617–0.622 | 0.727 | 0.779–0.782 | 0.779 |
| ±30 % lag | 0.608–0.625 | 0.669 | 0.777–0.783 | 0.777 |
| −50 % lag, +1 dead step | 0.602–0.618 | 0.549 | 0.773–0.787 | 0.694 |
| −50…−30 % lag, +2 dead steps | 0.610–0.636 | 0.500 | 0.780–0.806 | 0.652 |
| measured v_c ×1.2 / ×0.8 | 0.616–0.635 / 0.603–0.617 | 0.716 / 0.622 | 0.780–0.786 / 0.773–0.780 | 0.780 / 0.765 |

- In the most extreme variant FINAL_075 dips briefly into the SUCCESS zone (min 0.652), but its hold completes as
  SAFE_MISS.

**P3-6. Cosmetic.**

- The runner docstring still shows `plan --stage stage1` (`tools/vnext_order_run.py:10`).
- A test fixture still names `HOVER_69701`.
- Draft C1's "stop_step … often stays −1" is accurate (bookkeeping only).

## Summary for the caller

- **GO_WITH_FIXES.** Science and §9 compliance are sound. Tests: 39 OK, rerun by me. 36 of 38 pins are unchanged, and
  only the runner and analysis differ, so B0 stands.
- The new hold controls realise CONTACT, SUCCESS and SAFE_MISS with margin under plausible dynamics. KB4 and KB7 now
  flip their items.
- **Before launch:**
  - P1-1 disk: with a ~273 MB clone, the runner's own preflight refuses both stages at today's 1.35 GB free;
  - P2-1: give the exact C5 compute rule and the total projection (~80 min estimated);
  - P2-2: add a test or smoke for the mixed-length Stage 0 V2/V4 path.
