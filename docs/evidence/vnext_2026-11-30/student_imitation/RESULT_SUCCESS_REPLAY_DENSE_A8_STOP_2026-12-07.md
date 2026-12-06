# A8 stopped after eight accepted PPO batches and second-round evaluation

Verdict: **INCOMPLETE_DEV**. The user requested an assessment after the eighth batch before any continuation, then reward redesign. All owned learning and preparation processes ended. No further GPU training is scheduled.

| Candidate | 170-bar success | 205-bar success | Target collisions, 170 / 205 | Promotion |
|---|---:|---:|---:|---|
| Original student | 4/128 | 5/128 | 2 / 0 | Initial incumbent |
| First four-batch attempt | 3/128 | 2/128 | 0 / 4 | Rejected: unsafe |
| Second four-batch attempt | 3/128 | 4/128 | 1 / 0 | Rejected: no improvement |

Eight accepted updates were executed in total: two carried A4/A7 updates and six new A8 updates. They are **two four-batch attempts**, because the first round was not promoted and the second round restored the original incumbent. They are not eight cumulative updates of one selected policy. Optimizer acceptance proves that an update ran, not task improvement. With only 128 evaluation episodes per density, these differences are descriptive; no statistically proven degradation is claimed.

Recommendation: stop the current configuration and diagnose final-entry/hold reward and control before further GPU work. Arm B and final tests were NOT_RUN, so this attempt does not answer whether success replay helps. The original A/B comparison remains incomplete.

The second evaluation had already finished and ninth collection had begun when the stop was acted on. The root verified the owned learner identity and absence of a ninth UPDATE/post, then sent SIGTERM to PID149582. The reviewed outer runner ended descendants and recorded rc-15, kernel0→0, identical HEAD0554a1be and all tracked bytes, no closure errors, and CPU groups ended with active=[]. The partial ninth rollout is preserved and excluded from accepted work. Old negative evidence and checkpoints are unchanged. TensorBoard remains available to inspect the completed results.

Six actual A8 full600×656 updates completed without rollback. The execution repair therefore worked through these A cells: recorded process high-water RSS reached approximately12.643GiB, below the15GiB cap, and post-update RSS returned to around1.9GiB. This does not establish B-arm capacity. Phase trace files use pretty JSON objects despite their `.jsonl` suffix; parse them as a JSON stream, not one object per line.

## Reward redesign draft — not implemented, not preregistered, no GPU

The existing reward already contains continuous distance-progress, overshoot, clearance, filter-delta and smoothness terms. Its success/terminal events and mode gates are discrete. It has no explicit joint distance/relative-speed matching reward or incremental credit for completing the one-second hold. This is a candidate learning-signal problem, not an established causal diagnosis: filter authority, observation quality and incumbent reset can also matter.

1. Decompose failures before changing coefficients: final mode → admissible distance/speed/visibility/detection/latch/clipping entry → continuous hold → success. Log overlapping interruption reasons and command/filter deltas. The prior trace lacks some judgement fields; report missing data rather than infer it.
2. Design a bounded smooth final score combining standoff-distance quality and relative-velocity matching. Joint quality should reward controlled following rather than a fast close pass. Define units, widths, weights and dt scaling in a new plan.
3. Add bounded progress credit for visible, safe hold only with explicit reset/exit accounting. Test repeated approach, hold toggling, lingering and timeout so shaping cannot be farmed or outweigh successful completion. Keep collision and native success judgement unchanged.
4. Audit search/observe credits and discounted return against final completion, including SAFE_MISS, before deciding their scale. The old run recorded total reward only; term contributions are NOT_RECORDED. Do not invent a decomposition.
5. Log every reward component, episode total/discounted return, actor/critic losses and stage-funnel metrics; show successive evaluation rounds on one comparison curve while preserving historical records.
6. Fix a short controlled experiment, formulas, caps, anti-farming tests and go/no-go criteria in a separate dated plan, then independently review and commit before GPU. Coefficients, discount changes, seeds and the new budget remain unset. No automatic restart of the canceled24-cell unit.

The machine-readable companion binds actual outcomes, receipts, checkpoints, closure and source, and includes the proposed direction and its limits. Beads motar-5la.46 remains incomplete; reward-redesign follow-up is motar-5la.47. No push or main merge.
