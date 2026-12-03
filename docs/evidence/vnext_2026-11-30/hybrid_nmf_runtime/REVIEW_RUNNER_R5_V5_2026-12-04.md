<!-- Verbatim copy of the independent runner review of runner_r5_v5.
Source: /home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5/REVIEW.md sha256 27f1227cefc5e454ad736cd72afd5e98627d93759591e2c09a81080d0040ee48
Log sums: /home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5/SHA256SUMS_logs sha256 f97ae0fed1f4a8d7866d44888cab22edc961703bd3676c2f0b3facadfe9731dd
Reviewer: Claude Code (Opus 5.5, claude-opus-5-5), fresh-context read-only subagent. Verdict PASS_WITH_LIMITS.
The two suite failures are accepted as KNOWN_STALE_TEST_ORACLE (they stay FAIL, not PASS).
P3-1: for runner_r5_v5, RUNNER_R5_V5_REBIND_2026-12-04.md and this review are authoritative over the stale manifest
fields (revision r5_r3, independent_review PENDING_FRESH_R3_REVIEW, test_command/test_evidence, derived_from, tests,
reviewer, reviews); the manifest is not edited. -->

# Independent review: runner_r5_v5 (NMF runner rebound to WM-0 v5), before the first DEV GPU run

Date: 2026-12-04. Reviewer: Claude Code (Opus 5.5, claude-opus-5-5), a fresh-context reviewer subagent working
read-only. I did not produce this generation. Usage: USAGE_UNKNOWN.

Subject: `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5`, manifest `RUNNER_FROZEN_r5.json` sha
`10cb562a4ebd0377212c0b162481c36c8da887ffd3b858550475b0963a5d9ca7`. Its parent is runner_r5_r3 (reviewed manifest
`c9896c53…`, review r3 PASS within bounded engineering scope).

## Verdict: PASS_WITH_LIMITS

There are no P0 or P1 findings. Phase 1 (data, then train) **may be launched** as a DEV run under RUN_PLAN_r1 +
A1–A5, once the record actions in "Required before launch" are done. No change to runner bytes is required. Both
suite failures are stale test assertions (written for the placeholder state or for the test process's environment).
Neither is a production defect: I checked the production child paths that each failure stands in for, and both
negative and positive controls behaved as required.

This PASS_WITH_LIMITS covers runner integrity and bindings for a DEV run. It is not a CUDA qualification, a
scientific GO, or a judgement-run review.

## What I ran (CPU only: cores 20/21, nice 10, VM cap, timeout -k, CUDA hidden, no GPU)

| id | check | result |
| --- | --- | --- |
| S1 | Documented suite rerun (`R5_TEST_CORES=20,21`, `taskset -c 20,21`, `nice 10`, `ulimit -v 8 GiB`, `timeout -k 5 120`, `TMPDIR` outside the generation) | **107 run: 104 PASS, 2 FAIL, 1 SKIP**, the same two failures. The producer's result reproduces (`suite_rerun1.log`) |
| R1 | `verify_frozen(require_runner_manifest=True)`, `generator_check()`, `env_binding_matches_generator()`, `amendment_a4_check`, `tools_check` | All pass. Manifest sha 10cb562a…, 22 source files, 14 runner files. Generator ACCEPT_WITH_LIMITS, 2052 seeds, binding 589e0e57… (sample_size kept as informational FALSE) |
| R2 | The assertions after the failing line of `test_tools_and_source_bindings`, which the suite never reached: `TT.SOURCE_TOOLS`, `BE.*`, `SC.SEED_BASE == P2.R_SEED_BASE`, evaluated in a `child_env(cpu)` subprocess | All equal the binding's H1 source root, manifest and sha. SEED_BASE is equal |
| R3 | The exact production `bind_check` argv (`source_exec.py -- bind_env.py --compare ENV_BINDING_r5.json`) under `child_env(cpu)` | rc 0, `{"status": "PASS", "drift": []}`. The real unmocked import provenance recomputes with no drift |
| R4 | Negative controls: `source_exec` + `nmf_timed_train.py` / `bind_env.py` with `NMF_ROOT` set to the original port source, and with it unset | 4/4 refused: "child source/generator environment differs from frozen binding" |
| R5 | Positive control: `source_exec` + `nmf_timed_train.py` under the production `child_env` | Passes the guard and reaches the CLI (usage exit 2, as expected with no args) |
| D | Producer's D1/D2 diagnostic, rerun | 2/2 OK. D2 runs the TM2_REJECT/TM3_REJECT refusals and the accepted-fixture positive control, which the failing test never reached |
| P | `P1.paired_check` on the real P22 result, plus a wrong-sha negative control | Accepted: hyb/hyb_mod/C PASS, LIMITED_VALIDITY, kernel 0/0, uncovered [hyb_unif, hyb_nores]. Wrong sha refused |
| Y | Phase-1 data/train and phase-2 prepare/execute dry runs (no `--execute`) | rc 0; nothing created. Every gen/eval/analyse tool path is under `source_h1_r1/tools` |
| I | Generation file hashes before and after all of the above; r5_r3 code files vs its own reviewed manifest; rebind's prior-generation inventories | Generation unchanged (16 files). 12/12 code files byte-equal to r5_r3 and to manifest c9896c53. Prior-generation before/after inventories identical |
| K | Kernel fault count (MCE/segfault/GP) | 0 → 0 |

## 1. The two suite FAILs: placeholder/test-environment artefacts, not production defects

**`test_tools_and_source_bindings` (line 1858).** The test compares the module-level fallbacks of `bind_env` and
`nmf_timed_train` (`os.environ.get("NMF_ROOT", <original port source>)`) with `runner_common`, which reads the
installed binding (`source_h1_r1`). The test process does not set `NMF_ROOT`, so the fallback path is compared.
Under r5_r3 both pointed at the original port by coincidence, because the placeholder binding named that source.

In production these modules are never imported in the runner parent; grep finds no import of `bind_env` or
`nmf_timed_train` outside the tests. Every child is launched with the fixed `R.child_env` (nothing inherited except
HOME), which sets `NMF_ROOT`, `NMF_SOURCE_MANIFEST` and `NMF_SOURCE_MANIFEST_SHA256` from the binding. Every child
also runs through `guarded_python_argv` → `source_exec.main` → `install_guard`, which refuses unless `NMF_ROOT` and
`WM0_ROOT` equal the binding.

So no production child can import the wrong NMF source:
- R4 shows the guard refuses both the old-source value and an unset value.
- R2 and R5 show the production environment resolves to H1.
- The real ENV_BINDING (and my R3 recompute) shows all 18 protected modules originate in `source_h1_r1` or
  `wm0_v4`, with data.py sha `834584…`, no mismatches and no outside imports.

The remaining assertions of this test were never executed in the suite. R1 and R2 cover them.

**`test_actual_rejected_generators_and_placeholder_refuse` (line 1352).** Its first line asserts that the
*installed* binding is a placeholder. That is false by construction for a rebound generation. The real negative
control, placeholder refusal, is still exercised with a fixture by `test_reject_placeholder_unknown_schema_and_missing_review`,
which passes. The positive counterpart (v5 accepted) and the test's remaining TM2/TM3 reject controls pass in D2
and R1.

Both remain recorded as FAIL. They are not relabelled PASS.

## 2. Code identity, bindings, stale manifest fields

- All 12 code files equal r5_r3 and the reviewed manifest c9896c53. The manifest's `files` map differs from r5_r3
  only in the two binding hashes.
- GENERATOR_BINDING:
  - non-placeholder; wm0_root is `wm0_v4` (v5 = v4 generator bytes + H1 data.py, as A5 states);
  - tree, scenes, scan, acceptance, review and adoption hashes all match the records, and the repo copies are
    byte-equal (acceptance 55562dd6…, adoption e39cf231…);
  - the generation source is H1. Only data.py differs from the 22-file baseline port; I checked this with a
    manifest diff and `sha256sum -c`, which shows no drift and no `__pycache__`.
- STAGING_CODE_BINDING binds the prior manifest and the code map. ENV_BINDING `wm0_tree` matches the binding.
- **Stale fields:** `revision` r5_r3, `independent_review` PENDING_FRESH_R3_REVIEW, `test_command`/`test_evidence`
  (r5_r3 log), `derived_from` (r5_r2 FAIL), `tests` NOT_RUN_FOR_NEW_GENERATION, `reviewer` null, `reviews` [].
  - No phase reads them. Grep shows only `rebind.py` writes `reviewer/reviews/tests`. `verify_frozen` uses only
    `files`, and `source_exec` uses only `code_files`/`files`.
  - They do not affect any gate. However, they travel inside receipts via `runner_manifest_sha256`. See P3-1.

## 3. ENV_BINDING (first real unmocked import provenance)

The binding is plausible and complete for its declared scope:
- interpreter `/home/fair/miniconda3/envs/aerialgym/bin/python` (3.8.20, sha recorded, matches expected);
- torch 2.4.1+cu121 (1 thread), numpy 1.23.0, scipy 1.10.1;
- fixed child env, with CUDA hidden;
- 18 import origins under source/wm0/snapshot, and 0 outside;
- 22 source hashes, 0 mismatches;
- WM-0 tree (5 files, abf736ac…) and snapshot tree (613 files);
- wrappers.

R3 recomputes it without drift.

TF32 and determinism are not in ENV_BINDING, by design: bind_env runs CPU-only and never touches CUDA. A4/A5 place
that guard in the device probe and the per-arm device provenance instead:
- `model.configure_device` sets TF32 off, deterministic algorithms, cuDNN deterministic, benchmark off and
  `CUBLAS_WORKSPACE_CONFIG`.
- `device_probe.py` and `nmf_timed_train.device_provenance` read these flags back.
- `check_cuda_provenance` gates them against `CUDA_FLAGS` in phase 1 (probe and every arm) and again in phase 2.

The guard is not vacuous: the probe records the state that the source's `configure_device` leaves, rather than
setting the flags itself. The CUDA-side import path has not yet been exercised (see item 5).

## 4. A5 consistency

A5 (sha 6eb83c37…, committed 0f2281c4, pinned 18:00:50Z, after the rebind at 17:51:58Z and before any v5 output)
is consistent with RUN_PLAN_r1 + A1–A4 and with the runner constants:
- the six learned arms and three lanes (gpu0/CPU12: hyb→hyb_mod→hyb_unif→hyb_nores; cpu_c/CPU14: C; cpu_conv/CPU10:
  hyb_conv);
- phase-1 and phase-2 seeds and flags; eval test_ho 300 / test_id 90 on CPU, workers 2 on 12+14, caps 18000/7200;
- the A4 budget formula with ceilings 16200 / 44100 / 86400;
- the A3 gate (gate sha 3ab38d9a equals commit 35698887, checked by the passing test) and analyzer 3107dc08
  (unchanged in H1);
- primary endpoints and claim test, which are unchanged;
- the P22 LIMITED_VALIDITY gate;
- the VM caps;
- fresh data: phase roots must not exist (`create_root`); the default phase-1 root is absent; train/val are
  regenerated and eval regenerates scenes on the fly from H1 data.py.

Labelling is correct: the amendment kind is "DEV_recovery_amendment_not_judgment_preregistration", the units are
labelled DEV_TIMING_ONLY_NO_CLAIM and DEV_NOT_INTERPRETED_AS_JUDGMENT, and the claim test (paired bootstrap, A3
SUPPORTED/NOT_SUPPORTED) is fixed before execution. A SUPPORTED outcome here remains DEV and cannot be cited as
judgement evidence without a separate committed, reviewed preregistration. A5 says this explicitly.

Some of A5 is procedural and not enforced by the runner (P3-2):
- the 5 GiB disk floor and the df recording;
- the "runner review before phase 1" precondition;
- citing A5 itself. Receipts record plan_amendments A1/A2/A4 only, because the runner pins A4. A5's substantive
  changes (generator and source) are enforced through the binding.

Free disk space at review time was 12 GiB on /.

## 5. Open items: none blocks a DEV run; all need disclosure

- **P2-4 (`check_hard` does not require the declared ids):** not exploitable for this binding, because the scan
  summary sha is pinned. The pinned summary has all 15 relied-on hard ids PASS true, `failed_hard` [], and H11
  intentionally absent (D-2026-12-04-1, disclosed as L-H11). Disclose; fix it in the next runner revision.
- **P22 LIMITED_VALIDITY:** the gate recomputes PASS for hyb, hyb_mod and C. P22 ran on the original port with the
  pre-H1 data.py, but the 21 model, training and evaluation files are byte-identical, so its device-numerics scope
  carries over. The primary contrasts (hyb−A, hyb−C) involve a covered arm. hyb_unif and hyb_nores have no paired
  check, and their results must carry that disclosure.
- **CUDA probe NOT_TESTED:** phase-1 train runs the GPU precheck and then the device probe as its first child, and
  fails closed on any provenance problem. Each arm's provenance is gated again. Phase 1 is where this gets tested.
  It is not a precondition for starting phase 1. Keep it NOT_TESTED until a phase-1 receipt shows the probe PASS.

## Findings

**P0:** none. **P1:** none.

**P2-1 (test suite cannot pass on any non-placeholder generation).** Two frozen tests hard-code the placeholder
state and the test process's environment fallback. As a result:
- the documented suite permanently reports FAIL for every rebound generation;
- the assertions after the failing lines (TT/SC equality; TM2/TM3 reject controls) silently stop running in the
  suite.

This review covered those assertions separately (R1, R2, D) and accepts the two FAILs for runner_r5_v5 as
KNOWN_STALE_TEST_ORACLE. In the next runner revision:
- evaluate the fallback equality under `child_env`;
- replace "installed binding is a placeholder" with "installed binding is either a refused placeholder or an
  accepted, adopted, non-placeholder binding";
- move the reject controls into their own test.

**P3-1 (stale manifest fields).** Readers of receipts could take `independent_review: PENDING_FRESH_R3_REVIEW`,
`revision: r5_r3` or `test_evidence` (106/0/1, r5_r3 log) as describing this generation. The authoritative records
for runner_r5_v5 are RUNNER_R5_V5_REBIND_2026-12-04.md (suite 104/2/1) and this review. State that in the WORKLOG
and the result record; do not edit the manifest.

**P3-2 (procedural A5 items).** The disk floor, the df records, the runner-review precondition and the A5 citation
are not enforced by code, and receipts name only A1/A2/A4. The launcher must:
- record `df /` before each phase;
- refuse a phase below 5 GiB free;
- cite A5 (6eb83c37…) and this review next to every receipt.

**P3-3 (latent fallback constants).** `bind_env.py` and `nmf_timed_train.py` fall back to the original port source,
and `generator_binding.SOURCE_ROOT` names it as the baseline. These are harmless under `source_exec` (R4), but
running `nmf_timed_train.py` directly without the wrapper would use the old tools. Never invoke runner entries
except through the phase scripts. In the next revision, drop the fallbacks or fail closed when `NMF_ROOT` is unset.

**P3-4 (test interpreter).** The documented suite runs under miniconda base Python 3.13, while production runs
aerialgym 3.8.20. This is unchanged from r3. The production-interpreter checks here are R1–R5 and Y.

**P3-5 (host state, not a defect).** At review time load1 was about 3.3, above the runner's preflight limit of 2.0.
The runner will refuse until the host is idle, which is the intended behaviour.

## Required before launch (records only; no runner change)

1. Record this review (reviewer: Claude Code Opus 5.5, fresh-context subagent; verdict PASS_WITH_LIMITS) together
   with the accepted KNOWN_STALE_TEST_ORACLE status of the two FAILs.
2. Before each phase: record `df /` (at least 5 GiB free), the kernel fault count, a non-existing output root, the
   launch PID and log (AGENTS.md), and the GPU idle state for the train stages.
3. In the WORKLOG and the result record: cite A5 6eb83c37… and this review; label every output DEV; carry the v5
   limits listed in A5, the P22 uncovered-arm disclosure and the mixed-device disclosure.
4. Keep CUDA qualification NOT_TESTED until the phase-1 receipt shows the device probe PASS and every arm's
   provenance accepted.

## Files in this directory

`suite_rerun1.log` (+rc), `review_diag.py`/`review_diag.log` (R1–R5), `producer_diag_copy.py`/`producer_diag_rerun.log`,
`p22_check.py`/`p22_check.log`, `phase1_dryrun.log`, `phase2_dryrun.log`, `gen_before.sha256`/`gen_after.sha256`,
`kernel_before.txt`/`kernel_after.txt`, `SHA256SUMS_logs`. `tmp/` holds the suite's synthetic fixtures (about
34 MB). It is not evidence and can be deleted by the user.
