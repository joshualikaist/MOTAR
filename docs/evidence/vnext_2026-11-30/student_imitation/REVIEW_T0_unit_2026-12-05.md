# Independent post-execution T0 source-unit review

2026-12-05. Reviewer `/root/t0_independent_contract_review`; model UNKNOWN; usage USAGE_UNKNOWN.

**PASS_WITH_LIMITS — the executed synthetic unit control confirms the identified latch/GT-use coupling.** This does not approve a teacher/filter/rule repair or validate a new T0/student rollout.

After root's explicit post-run GO, independently checked `t0_source_read/POSTRUN_UNIT_RESULT.json`, the executed script, stdout, current pinned source files and `POSTRUN_EXECUTION_R2.json`. The bounded stdlib-only verifier completed19/19 checks; details and SHA bindings are in `POST_UNIT_REVIEW.json`. No production re-import, simulation, checkpoint/NPZ loading or GPU operation was performed by this reviewer.

| Control | Known | Private/measured latch | Hold sequence | SUCCESS decisions |
|---|---|---|---|---|
| T, perfect confirmed FINAL | true | true | 1 through10 | 1 at step10 |
| T0, identical perfect state | false | false | ten zeros | 0 |
| T, no detection | true | false | ten zeros | 0 |
| Deployable ModeMachine, same measured state | n/a | true | 1 through10 | 1 at step10 |

T and T0 requested velocities are exactly equal (`[1,0,0]`) in this fixture. Their actual selected privilege flags are4 (GT target) versus8 (measured track), consistent with the fixed wrapper selecting `used_gt` as core confirmation. The positive T and measured-latch controls genuinely reach SUCCESS, so the negative result is not a reject-everything check. Outcome codes are nine NONE values followed by SUCCESS for the positives; all NONE for both negatives.

The four declared production source-file hashes match current pin bytes. Script SHA matches both result and execution receipt; stdout parses exactly to the result and its SHA matches the execution receipt. Root execution receipt records t0_unit exit0, timeout90s, CPU12/nice10 and address-space8GiB cap. Actual wrapper source sets CUDA hidden, PYTHONNOUSERSITE=1, PYTHONDONTWRITEBYTECODE=1 and one numerical thread, resolving the pre-review environment-isolation finding. Full saved before/after kernel journals match their hashes; independently recounted specified fault patterns0→0. Historical run_train.log contains exactly one TRAIN_EXIT0 line.

The static routing diagnosis from `REVIEW.md` remains: T0's empty GT-target allowed-mode tuple forces used_gt=false; teacher wrapper forwards this as core confirmed; core known=false disables its latch. Beta1 teacher execution excludes the deployable latch and uses the private false latch. Success judgement requires a true executed latch. This source-unit result directly exercises the first and last portions of that chain, while requester/bench/command routing remains statically audited rather than runtime-integrated here.

Limits retained: one teacher call followed by ten synthetic judgement steps with fixed latch, mode and state; no closed-loop1s trajectory, search/map construction, camera/perception or R6 intervention. The measured-latch positive proves a favorable synthetic predicate state can complete, not that real target-following can reach or sustain it. The four-module current-byte hashes do not independently bind every transitive module or prove a full before/after source/runtime import manifest. Earlier reports are preserved. No claim that GT state is necessary, no post-fix success estimate and no causal attribution of student failure is supported by this control.

No source delta was made to the reviewed probe between the pre-execution text inspection and executed version in the inspected code; its executed digest is c248f1c3ec68ade9b717ac76948dffcfb92f70a1063772d24260b0855cc51f3e. The missing environment setting was supplied by root's separate execution wrapper. Existing source/raw/checkpoint artifacts were not edited. No commit/push/merge by this reviewer.
