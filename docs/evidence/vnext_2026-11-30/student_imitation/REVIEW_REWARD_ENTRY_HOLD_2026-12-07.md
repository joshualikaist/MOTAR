# Independent review of the entry/hold reward redesign, 2026-12-07

Committed verbatim copy of the independent reviewer's two files (reviewer `/root/reward_fresh_review`, model
UNKNOWN as recorded by the reviewer). Verdict PASS_WITH_LIMITS for the CPU stage; no training GO; efficacy NOT_TESTED.
Copied by the root closeout (Claude Code, Opus 5.5) without edits. Sources:

- `/home/fair/motar_tmp/vnext_reward_redesign_20261207/review/REVIEW.md` sha256 `e65f3e683186fcb6ebb3cb6b678f12e2f8299d97fb6e4048e2eb109e4b49a400`
- `/home/fair/motar_tmp/vnext_reward_redesign_20261207/review/REVIEW_FINAL.md` sha256 `66b115cefe5a322b3f4c898a5ea35d33c85f2210c030eadf040589f537fd6929`
- `/home/fair/motar_tmp/vnext_reward_redesign_20261207/review/CHECK_FINAL.json` sha256 `abb6ff67906fca95c50bb0fbbcfbfa7999107820f620eb8dcfce2c3e584da7f7`

---

## REVIEW.md (verbatim)

# Independent reward redesign source audit — 2026-12-07

Reviewer: /root/reward_fresh_review. Model identity: UNKNOWN (no explicit runtime model identifier). Fresh-context, read-only repository audit against 34ec345d439f3d33978f47ee2c89cf4b6ed86930. Writes confined to this review directory. Last observed root usage: 75%, explicit user report via agent_session status; not live telemetry.

Verdict: PASS_WITH_LIMITS for the inspected default-OFF reward implementation and telemetry schema. No material source blocker identified. This is NOT training GO, a complete acceptance of motar-5la.47, or evidence of policy efficacy. No GPU, training, repository edit or commit was performed.

Evidence: CHECK.log and CHECK.json. Own CPU execution used CUDA hidden, core8, OMP/MKL1, 16GiB virtual-memory cap and timeout60s. 13 candidate/diagnostic tests passed, zero failures/errors; additional 200 sequential transitions across four environments were bitwise equal to the original reward module loaded directly from git34ec345d, including selective resets and terminal inputs. CHECK.json binds seven source/test paths by SHA256. No long run or host-kernel health claim from this subsecond test.

Findings:

- RewardConfig defaults to legacy. Its step arithmetic and term keys match the baseline; new inputs are optional outside potential_v1. band_v1 changes only the overshoot boundary from d_star_m to close_band_m[1]; it retains close/contact/collision penalties and all terminal rewards.
- Potential is bounded [0,3], nonnegative, and eligibility requires FINAL, target visibility, safety, distance above contact band, and outcome NONE. Every non-NONE native terminal (including timeout and FINAL_REACHED) therefore sets next potential to zero. With reset potential zero and matching gamma, signed discounted shaping telescopes to zero over a complete episode. Synthetic loops, visibility loss, hold reset and all terminal-reward codes passed. RewardComputer resets selected environments independently. Nonfinite/missing/wrong-shape shaping inputs fail before episode-state mutation; boolean gate dtype and nonnegative distance/speed are checked.
- bench/bench_batched pass privileged quantities only to reward and detached telemetry. Actor observation construction and native termination code are unchanged. Native hold fractions come from OutcomeTracker, not an independently computed hold duration. Inactive rows are masked from episode sums and diagnostics.
- reward_diagnostics checks live components against total reward, finite live values and array shapes, excludes prior-invalid routes from population means, and discounts from step zero. Episode sums are undiscounted per-term; only the total has an additional discounted return. This distinction must remain explicit in reporting.
- TensorBoard scalar schema matches actual success_replay optimizer receipts: epoch, actor_loss, critic_loss, mean_kl. Four-epoch global_index*4+epoch steps are compatible with the existing fixed updater. Reward charts contain component episode means, raw total return and discounted total return. Round validation charts contain per-density success rate, entry count and success conditional on entry; entry is a count, not a rate.
- Added tests/test_vnext_student_batched_hooks.py assertions were separately inspected: they compare each recorded reward term with the native sum, verify per-step summation and judge-field shape. These assertions were not executed by this reviewer; root integration validation is required.

Limitations / remaining work (not defects in the reviewed narrow scope):

1. tools/vnext_success_replay.py:534 and outcome_reward.py:401-403 use matching default gamma .99 today; no cross-component guard prevents future externally configured shaping_gamma from differing from PPO's fixed .99. Any future training plan must explicitly bind and validate equality.
2. tools/vnext_success_replay.py:1018-1023 adds only candidate-round entry/success curves. It does not implement a complete failure-stage funnel, baseline-round curve, or discount each individual reward term. Do not claim the full Beads dashboard criterion is satisfied by these additions alone.
3. Potential-v1 does not satisfy an episode-length-independent positive-only-sum bound; code intentionally rejects that legacy analytic check. Signed discounted cancellation is not a proof that all individual terminal transition rewards dominate all shaping. Global optimal-policy learning benefit, partial-rollout shaping behavior and actual GPU execution are NOT_TESTED.
4. No new repository design/preregistration document was available at audit time. New training authorization, seeds/budget/gates and scientific interpretation require their own reviewed committed plan. This source audit does not authorize resuming the old A/B run.

---

## REVIEW_FINAL.md (verbatim)

# Final independent reward source/design review — 2026-12-07

Reviewer: /root/reward_fresh_review; model identity UNKNOWN. Verdict: **PASS_WITH_LIMITS**, no open material finding for this CPU implementation/design stage. No training GO; efficacy NOT_TESTED; motar-5la.47 remains unfinished. This final addendum preserves REVIEW.md/CHECK.json and supersedes their statement that the design record was unavailable.

Reviewed the final DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md, all changed reward/bench/PPO source, all three changed/new test files and experiment-index addition. CHECK_FINAL.json binds these ten repository files plus external receipts. The original seven source/test bindings are unchanged since my own 13 passing tests and 200-transition/four-environment baseline parity check. Root's separate CPU_R2_RECEIPT.json and log report 14 tests, zero failures/errors/skips and kernel counts 0→0; this includes the actual hook accounting test. These are observed root artifacts, not an independently repeated integration execution. Original 76-test run's three Python3.8 errors and one skip remain preserved; final success does not erase that failure.

The design exactly describes the implemented default potential: qd=exp(-abs(d-.55)/1), qn=exp(-((d-.55)/.5)^2), qv=exp(-(v/.30)^2), Phi=qd+qn*qv+clamp(native hold fraction,0,1), with three unit coefficients and bound [0,3]. This is deliberately distinct from the separate concept review's [0,4] proposal. Visible/FINAL/safe/distance gating, non-NONE terminal zero, initial/reset zero and default .99 discount match code. The displayed .40 distance is the default configurable close-band upper boundary. Full-episode telescoping follows algebraically; initialization is explicitly an episode-start convention. Camping/reentry do not increase signed discounted shaping, while positive-only reward accumulation and truncated episodes are explicitly excluded from that claim.

The band contrast preserves native outcome logic and changes only overshoot boundary. The design acknowledges that reducing below-.40 overshoot also changes unsafe-region incentives, so preserved collision penalties alone are not proof of safety. Terminal reward coefficients, including SAFE_MISS+4, are unchanged. Its terminal-only discount comparison is numerically consistent: log(.4)/log(.99)*.1 ≈9.12s. It correctly refuses to infer learning benefit from that calculation.

Design evidence counts match the external diagnosis SUMMARY.json: eighth batch437 FINAL/55 entry/11 success; round2 validation90/14/3 and76/17/4. This check establishes consistency with that derived record, not a new independent raw-trace reproduction. The design appropriately calls resets overlapping/descriptive, missing historical reward components unrecorded, and reward causality untested. It explicitly separates entry credit from the latched controller's action replacement and proposes collecting predicates before training. No old raw data, checkpoints, controller, native outcomes or measured preregistration changes appear in this diff.

Telemetry timing, actor/GT separation, live/exclusion masking and scalar schema are consistent with source. Per-term charts are undiscounted episode sums; discounted total is separately named. Round entry is a count. Full failure-stage decomposition and baseline-round curves are future work, not prerequisites claimed satisfied here. The next experiment's seeds, budget, sample size, confidence criteria and gates remain intentionally NOT_SET.

Remaining conditions: shaping_gamma/PPO gamma equality remains a caller contract, with both current defaults .99; future candidate learning must validate that equality explicitly. No GPU execution, learned-checkpoint validation, efficacy, complete terminal-dominance theorem, or full Beads acceptance was performed or granted. Future GPU learning requires the separate reviewed committed preregistration described in the design. Companion result JSON/review publication and routine repository docs validation are root closeout work; this audit binds the inspected files rather than pre-approving later edits.
