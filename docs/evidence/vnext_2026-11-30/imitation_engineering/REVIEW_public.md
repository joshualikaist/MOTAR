# PUBLIC_CPU early failure diagnosis — 2026-12-02

Read-only Codex delegated follow-up. No repository edits, GPU use, full-suite rerun, or commits. Root's usage observation remains the earlier user-reported95%; no live usage meter is available. Root's original PUBLIC_CPU log was still incomplete when this report was written; this audit cannot give a full-suite verdict.

## Confirmed failures

1. `test_cams2a_eval.ReceiptChecks.test_faithful_cells_pass_plain_yawclip_and_nodiag`
   - Reproduced in `targeted.log` (traceback starts line297). The supposedly faithful fixture carries absolute `entry`/`script` paths under `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly/`, while the checker runs in MOTAR-vnext and rejects both paths as outside its tree.
   - Evidence:129 surrounding tests were run; one FAIL (this test), one SKIP,127 PASS. No other failure occurred in camref, camref_stage2, cams2, cams2_contactcode, cams2a_eval, cams2b_eval during that targeted run. In particular the initial candidate `test_cams2b_eval.Rules.test_a60_bindings` **passed**.
   - Classification: legacy receipt/worktree-path binding failure reproduced in the current worktree. Both the test and checking tool are byte-identical to pre-engineering commit0b1eee1. No behavioral defect in this task's teacher/imitation code is established by this failure.

2. `test_cams3_eval.Stage3Install.test_allowlist_admits_the_stage3_paths_and_nothing_else`
   - Reproduced alone in `cams3_allowlist.log` (one FAIL,0.115s). It sees226 committed paths outside the old stage3 allowlist rooted at335a1fa.
   - `camref_eval_run.changed_since()` explicitly runs `git diff --name-only 335a1fa HEAD`; unstaged engineering changes do not enter this check.
   - `baseline_binding.json` proves the same allowlist rejects225 paths at15935f1 and226 paths at pre-engineering0b1eee1; current HEAD is still0b1eee1 and rejects226. All five relevant legacy test/tool source files are unchanged from0b1eee1, with SHA bindings recorded there.
   - Classification: pre-existing committed branch-lineage mismatch with a frozen stage3 source allowlist. Committing the present engineering changes cannot make that old guard pass. Do not broaden or rewrite the historical guard just to obtain a green PUBLIC_CPU run.

## Method and limitations

`run_tests.py --profile PUBLIC_CPU --list` collected the current test order without running the full suite. A global progress-dot mapping was unreliable because suite errors/setup behavior and buffered test output can offset it; `progress_mapping.json` contains preliminary candidates and **is not an authoritative failure list**. Local telemetry anchors yielded candidates; the two failures above were accepted only after targeted verbose reruns produced actual tracebacks.

All audit compute was CUDA hidden, `PYTHONNOUSERSITE=1`, CPU14, nice10,16GiB VM, one numerical-library thread, `timeout -k10` (60–180s). Current kernel fault count is0. No audit-owned process remains running. `manifest.json` binds the compact logs and baseline comparison; the root's original PUBLIC_CPU log remains outside this report and may still grow.

Other E/F markers exist in the root PUBLIC_CPU log, including earlier BOIA and later NavRL groups. They were not assigned causes by this audit; only the two concrete failures above have been diagnosed. This report neither erases the suite's failure nor promotes the incomplete suite to PASS.
