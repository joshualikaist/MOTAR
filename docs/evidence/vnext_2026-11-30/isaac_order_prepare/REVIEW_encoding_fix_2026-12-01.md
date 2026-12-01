# Independent encoding repair and ordering v2 preregistration review

Reviewer: fresh-context Codex `/root/encoding_repair_review`, Codex GPT-6; exact deployment variant is not exposed. Reviewed 2026-12-01. Read-only source/evidence audit; reviewer executed no tests, bench, GPU work or retry. Only this external audit folder was written. Live usage is USAGE_UNKNOWN; inherited user-reported 30% at 01:54:08Z is LAST_OBSERVED_NOT_LIVE, not a fresh allowance.

**Verdict: CONDITIONAL_PREPARATION_ACCEPT / HOLD_GPU. No open P1 or P2 finding in the reviewed repair and preregistration.** This accepts a concrete CPU-verified repair package for local recording/commit and renewed user approval. It is neither GPU launch permission nor a reward-ordering result. Commit binding, clean new clone, runtime resources/origin, live host/disk/kernel checks and new explicit approval remain release conditions.

## Reviewed source and actual failure

Reviewed worktree `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, base/HEAD `c919e66dcfa9ed56a4ba093713c518d6acde7b17`, with uncommitted runner/test changes and new v2 preregistration. `audit.json` binds the actual bytes, logs and evidence. The runner SHA-256 is `b21a3004ac1d494a13b2c80b230a4d011ca1c2515152c00cbf75ab6d16798237`.

The actual run1 ledger/log support one HOVER/69701 attempt only: EXITED_1, rc 1, 31.292119 s, host 0 -> 0, sampled whole-GPU peak 6,366 MiB. The traceback fails inside post-simulation `crash_count()` before NPZ/episode serialization, using implicit ASCII on byte 0xe2 at position 85,235. The retained raw kernel log and actual-journal CPU control agree with that offset. Which native component changed effective locale was not measured. No completed batch, all-behavior qualification, Stage1 result or interpreted gate exists. V2 states this without upgrading to ORDER_FAIL or VOID_HOST_FAULT.

## Repair and regression evidence

The production diff is confined to `crash_count` and `kernel_fault_lines`: explicit UTF-8 decoding with replacement, plus discarding diagnostic excerpts from failed journal commands. ASCII fault markers and counting remain unchanged. Invalid unrelated bytes cannot remove an intact ASCII marker. Nonzero command exit, OS failure and timeout still make the authoritative count unreadable; the Isaac parent/worker and analysis paths retain fail-closed handling. Resource supervision, output accounting, environment, source and qualification guards are unchanged.

The new regression invokes a real child process under C LC_CTYPE with UTF-8 mode disabled, proves that the old implicit decoder fails, then feeds actual non-ASCII/invalid bytes through the production readers and checks a positive fault count and excerpts. The other test pairs positive/zero readable controls with nonzero-exit, unavailable-command and timeout controls. This is non-vacuous. The supplied complete suite log records 31 tests in 37.220 s, OK; the actual byte-preserving journal comparison records old-reader ASCII failure at 85,235 and repaired-reader count 0 in the same C locale. These are inspected execution records, not reviewer reruns.

The current-source all12 bench smoke has 12 COMPLETED rc0 batches, 2 envs x 40 steps, 60 bars, development seeds 69701/69711; every batch records host 0 -> 0, complete receipts and matching NPZ hashes. All 35 batch/config source bindings agree with the v2 table and repaired runner. All 25 stage-manifest entries match actual files. Inspected summary/analysis and driver logs report V1/V2/V3 true and DEV_NOT_INTERPRETED; V4/V8/full-episode/known-bad coverage does not qualify an interpreted gate. No GPU memory/timing qualification follows from this CPU smoke.

## Preregistration, pins and release boundary

The complete v1-to-v2 diff preserves scientific criteria, rewards, outcome/controller/filter/sensor/observation/action/dynamics/analysis bytes and parameters. All 35 source pins plus all three B0 evidence-table hashes independently match current files. Only the runner hash changes. V2 explicitly records that this host-log repair changes no B0 simulation source or settings and requires complete new Stage0 timing/memory qualification rather than inheriting it from the failed prefix.

The new single unit uses `order_clone_v2` and `isaac_order_run2`, not resume/retry of run1. The disclosed reuse of development seeds 69701/69711 is an explicit infrastructure exception in the proposed new authorization. Stage1 remains `--stage stage1` on unmeasured 63001-63003/63011 only after all12 matching Stage0, V1-V3 and frozen compute/memory conditions. The `--stage v2` seed set 631xx remains reserved for a future interpreted-gate fix-and-rerun under the next filename v3. The exact commands and approval boundary are consistent. Stage0/Stage1 cap and optional 63003 removal rules remain unchanged.

Sparse checkout excludes only historical `results/**` in the new clone, preserves existing evidence and requires all runtime sources/config/resources, 35 pins and evidence-table files to exist and match. No runtime dependency was newly moved to excluded results by this repair. Clone creation and dynamic release checks are still pending; the written exception is not evidence they have passed. Full PUBLIC_CPU remains the recorded FAIL with classified failures and no all-green claim; C1 remains separately unready and unapproved.

V1's tracked preregistration is byte-identical to HEAD and the preserved launch clone. Launch clone remains clean at `2d844ee807cc588d1731b02e478a1e87f2e1b66c`. All seven attempt evidence paths bound by the prior independent audit still match their previous hashes. Reviewer made no tracked/raw/checkpoint edit.

## Operational closeout note

At review time `resume_progress_20261201.json` still contained the 02:49Z running-Stage0 snapshot and available-approval language; Beads motar-5la.11 likewise still said GPU NOT_RUN. Root has been notified to refresh these durable continuation records with the failed attempt and consumed approval before closeout. This is pending root record work, not a defect in the reviewed v2 launch contract. Do not use stale continuation text as launch authority.

Git Traceability: branch `vnext/dev`; base `c919e66dcfa9ed56a4ba093713c518d6acde7b17`; new reviewer commit NONE; reviewer changed only own external REPORT.md/audit.json/SHA256SUMS; tests by reviewer NONE (inspected 31-test OK and all12 CPU smoke); shared working tree has the named runner/test/v2 preparation changes; preserved run1 clone CLEAN; remote push NO; main merge NO; original preregistration/raw/checkpoints unchanged. Root owns WORKLOG/Beads and final commit/release binding.
