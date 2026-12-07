# watch_v1 diagnostic arithmetic and explicit continuation, 2026-12-08

This DEV engineering amendment precedes recovery execution. The user requests the sixth-update assessment
and continuation of the authorized training. It changes diagnostic arithmetic and owned-file rotation only.
The [scientific plan](PLAN_WATCH_V1_TRAIN_2026-12-07.md) and its JSON remain byte-identical
(JSON SHA-256 `c049cd1cef4ecec4a06ee59de43ef2aaa133a3a59f19d3e1f71df3731267ec88`). No reward,
outcome, observation, model, optimizer, learning rate, population, seed, schedule or resource cap changes.

## Preserved failure

Production `~/motar_tmp/vnext_watch_train_20261208/run_r1` stopped during the pre-optimizer audit of k5,
after four admitted updates under source `d4d16dc300bab438dc2b97e067dedd987a62dd37`.
Its outer receipt reports rc1, kernel0→0 and unchanged clean source. It remains INCOMPLETE_DEV.
Episode350 has native return -18.485462188720703 versus diagnostic -18.485782419331372,
an absolute difference 0.0003202306106686592, beyond the original tolerance 0.00028485782419331376.
The step-term audit and the other episode-term comparisons pass. Native counters add float32 step values
sequentially; diagnostics summed them in float64. This is consistent with rounding drift, but the missing
saved step tape prevents exact reconstruction of that failing cell. No accepted k5 or post-update evaluation exists.

Parent bindings (all files remain unchanged):

| File relative to the external unit | SHA-256 |
| --- | --- |
| `run_r1/STATE.json` | `dd44ecebd3b36ccabe6584dcbfa72846856095ee8d53b905e61154c75b7d3eb8` |
| `run_r1/W/update_k04_W_state.pth` | `0da9fedc68127b268776b9524ac2d454ace5027b99c553ecfb8c270e7f284fba` |
| `run_r1/W/update_k05_W/RESULT.json` | `de7e25df875f08f83c866583a420b6f8bb7920eb6fc118eda46a1b322e637343` |

## Diagnostic repair and checks

While the native step tape is in memory, diagnostics independently replay float32 additions in native step
order for the total and every reward term. The audit requires exact native/replay agreement. Existing finite,
shape, term-key, per-step term consistency and float64 term-total checks stay in place. Historical records
without replay totals retain their original strict comparison. No tolerance is increased. The returned high
precision rewards, training returns and PPO rollout are unchanged; the added replay totals are observers only.

Tests must accept a 600-step rounding-drift example independently accumulated with torch and reject corruption
of native totals, native terms, telemetry and nonfinite replay. Existing synthetic full PPO resume equality and
source mismatch tests remain. Rotation may remove superseded checkpoints only inside its own output directory;
a positive owned deletion and a negative borrowed-file control cover this restriction.

Before production continuation: focused CPU suite, clean source commit, independent concrete-diff review,
fresh-seed bounded CUDA smoke under the canonical declared smoke mode, and kernel/source closure checks.
The existing smoke is engineering only. Any host/source fault blocks continuation. Review is by Codex
`/root/watch_audit_repair_review`, GPT-6 (backend identifier not exposed), read-only repository access.
Evidence is external under `review_r2/` and `repair_r2/`; final review and smoke receipts follow in WORKLOG.

## Explicit child run

Do not relax the driver's exact-source resume guard. Instead, the reviewed one-shot operator script creates
`run_r2`, a derived continuation whose source transition explicitly binds the original source, parent STATE,
unchanged scientific plan and new source. It verifies the exact deterministic prefix k0 validation plus k1–k4,
the non-host/non-source abort, and the parent checkpoint hashes. An AST check permits only the reviewed diagnostic
functions and owned rotation to differ in execution code. It copies retained checkpoint bytes into child-owned
paths and records missing rotated files without recreating them. All checkpoint references in the child STATE
are rebound; historical prefix receipts still refer to their original source and files. Original raw is never
written or deleted. Restore the full k4 actor, critic, Adam and RNG states; repeat unfinished k5 with the original
scene/action/event seeds. Resume the unchanged 48-update schedule, with first post-update validation at k6.

Operator script: `~/motar_tmp/vnext_watch_train_20261208/repair_r2/fork_prefix.py`,
SHA-256 `1b72c27448375f601d6e5cf7b3746317a1a596b53a6520a6aca6ae65c55d0ed6`.
Written execution plan: `repair_r2/PLAN.json`,
SHA-256 `0178dd4dfa26574bfc5f31068f0e984414e99a2d38944f0e5b72c42971dd6c15`.
Run a dry preview against the final clean reviewed commit, then execute with its exact preview SHA.
The resulting `FORK_DONE.json` binds the new source and child state before the original bounded launcher resumes it.
No push or main merge is authorized by this amendment.

## Interpretation

The k6 fixed assessment compares the same policy lineage on the same validation population; it is descriptive,
not the plan's final fresh-test verdict. This one-arm experiment tests whether PPO plus simple_v1 improves the
DAgger-best initialization. It cannot identify reward-only benefit or prove teacher/student initialization is
better than random initialization. A future matched initialization comparison needs its own written plan;
neither a new arm nor a post-hoc stopping threshold is introduced here.
