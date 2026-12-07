# Independent watch_v1 prelaunch review — 2026-12-08

**Verdict: PASS for the planned DEV training launch. No open critical findings.** This is an engineering prelaunch review, not a finding that the policy learns or meets a research gate.

Reviewer: independent Codex agent `/root/watch_prelaunch_review`, GPT-6 (exact backend identifier is not exposed). Read-only review of actual code and fixed criteria, including the previously unreviewed `92c71712` watch source, committed driver/tests at `8d086d147db2dd64dd89ac05d86259e0972cfbaf`, native helpers, fixed PLAN_WATCH_V1_TRAIN_2026-12-07 JSON/MD, CPU controls, CUDA pause/resume outputs and external launch wrapper. Reviewer writes only its own audit directory and used no GPU. File SHA-256 bindings, raw receipt paths and machine verdict are in PRELAUNCH.json; source detail is in SOURCE92.md and DRIVER_STATIC.md.

## Finding repaired

P1 in the original draft: event completion/checkpoint rotation preceded the after-event source/kernel check, allowing an invalid event to remain admitted for resume. Final source checks integrity before durable STATE admission/rotation and refuses resume after any INVALID_HOST/INVALID_SOURCE launch abort. The regression test asserts the prior durable STATE remains unchanged on an injected failure and invalid launches cannot resume. This finding is closed.

## Actual implementation and fixed criteria

The oriented post-step whole-body frame/corner-LOS watch predicate, cumulative safe watching count, outcome priority, simple_v1 arithmetic and actor/GT separation match the fixed source/plan. Driver enforces the canonical plan SHA-256 `c049cd1cef4ecec4a06ee59de43ef2aaa133a3a59f19d3e1f71df3731267ec88` and every effective field, applies watch_v1/corners + simple_v1 + latch OFF to prepared and executed configurations, and preserves the actor mask, fixed PPO, fresh critic, original checkpoint, no replay/teacher rows and continuous 48-update schedule. Validation never restores an incumbent. The first-batch audit precedes PPO; safety stops precede updates. Final selection and the final-vs-initial exact pooled two-sided McNemar directional rule plus <=2% CRASH/TC per density match the plan; best validation does not decide learning.

Resume restores full actor/critic/Adam/RNG state and preserves partial attempts. Initial/current/best checkpoints survive; superseded intermediate states are intentionally rotated after durable admission, with their hashes retained in event receipts. The absent k1 smoke state is such a planned rotation, not an unrecorded checkpoint loss. Test actors are deduplicated by loaded actor digest and paired by seed/density/offset/scene/exclusion signature.

## Verification inspected independently

- Reviewer-run source92 CPU checks: 18 watch_v1 + 6 watch-eval tests OK, CUDA hidden, cores16-17, bounded VM/time.
- Combined CPU receipt: 95 tests, zero failures/errors, one skip, kernel 0→0. Final committed-driver rerun: 9 tests, zero failures/errors/skips, kernel 0→0. Tests include actual PPO uninterrupted/resumed numerical equality, positive and negative audit controls, safety/latch rejection before PPO, exact-plan rejection, pairing rejection and fixed statistical labels. Global PUBLIC_CPU was not run and is not claimed.
- CUDA pause: outer rc0, 53.924 s, PAUSED_DEV after update_k01_W. Resume: outer rc0, 193.051 s, all five smoke events complete, inner COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW. Both retain clean source8d086d14 with identical tracked digest and kernel 0→0.
- k1 reward audit PASS, maximum sum error 1.14e-7; 960 rows, 668 actor/292 masked. Its 16 actor and 16 critic steps were executed then rejected: final KL0.043889 exceeded0.04, so the whole update correctly rolled back. k2 after resume accepted all16 actor/16 critic steps, final KL0.032641, and changed the actor digest. No reward/PPO tuning was made to achieve this.
- Read 26 native smoke RESULT records: all use watch_v1/corner LOS/simple_v1/latch OFF and kernel0→0. Independently matched all32 final smoke test episodes between initial and final, including exact scenes and exclusions. W_best correctly reused W_final evaluation when their actor digests matched. The smoke reports NO_LEARNING_DEV with zero successes; its shortened engineering population establishes no efficacy result.
- Observed whole-GPU peaks884/1043MiB, RSS1.664/1.686GiB, minimum available RAM23.56/23.88GiB and disk11.71/11.69GB stayed within caps. Initial DAgger checkpoint and retained copy both rehash to921e7fef…6710a; retained R0 reference rehashes to583c451a…67ac.

## Launch scope

External bounded_launch.py and actual commands enforce expected clean HEAD, tracked-byte before/after binding, PYTHONPATH/import isolation, one thread, nice10, main cores0-3/6-11, VM60GB and timeout-k30 (production64800s). Native watchdog, preparation/compute caps, source freeze and kernel checks remain active. The stricter64800s cap is explicitly documented against the inconsistent108000s resource entry. One-GPU exclusivity remains an operator preflight, which the root will repeat before launch. A subsequent records-only commit may supply the production HEAD if all execution/test/plan/wrapper hashes in this review remain identical. No execution change is approved by that qualification.

Known fixed limits remain: DEV, one initial checkpoint/seed lineage, PPO+reward joint intervention, unbounded-range approach magnitude expressly retained in the plan, and no learning/safety/flight claim from smoke or production startup. No remaining prelaunch correction or additional review round is required for the reviewed bytes.
