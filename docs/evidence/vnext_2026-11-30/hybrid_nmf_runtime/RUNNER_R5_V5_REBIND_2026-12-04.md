# Runner r5 rebound to generator WM-0 v5 (adoption Phase B) — 2026-12-04

Producer record. It is not a runner review and not a training result. Usage USAGE_UNKNOWN.

## What happened

1. **Adoption record written.** The user adopted generator v5 for NMF training in D-2026-12-04-2 (commit
   `cc729aad`, quote: "실제 표적 드론의 비행 방식은 정해진 경로를 부드럽게 나는게 일단. 나중 추후에 곡예비행은
   생각해놓는걸로."). The producer wrote the adoption JSON the runner requires
   (`NMF_GENERATOR_ADOPTION_v1`, `adopted_for_nmf` true, scope `NMF_GENERATOR_ONLY`). It binds the acceptance JSON
   (sha `55562dd6…`) and the independent review JSON (sha `9538c525…`) and repeats the 10 context fields. Byte copy:
   `TMV4_WM0V5_ADOPTION_2026-12-04.json`.
2. **Full acceptance check now accepts.** The runner's own `check_acceptance` (r5_r3 `generator_binding.py`, sha
   `53f9d287…`, imported read-only) returns ACCEPTED, label ACCEPT_WITH_LIMITS, 10/10 context fields. Earlier
   (Phase A) it stopped at "independent review missing", as expected.
3. **Review r1 "ordering gap" closed in practice.** The runner compares the review's context fields only in its last
   loop, after it loads the adoption record. With the adoption record present, that loop runs. Five controls that
   change one review context field (scan files, data, tag, source review, a missing tree field) are all refused with
   "review/adoption … differs". Eight adoption-side controls are also refused (wrong scope, adopted false, blank
   decision source, wrong schema, wrong acceptance or review sha, wrong context field, missing record): 13 of 13
   refused, and the real files and a byte copy are accepted.
4. **Rebind run as documented.** The "Future one-step rebind" command in `RUNNER_R5_REBIND_2026-12-04.md` ran from
   the frozen r5_r3 generation. Validation (no `--execute`) reported DRY_RUN. With `--execute` it reported
   REBOUND_NEW_GENERATION. This created the new generation
   `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5`. Its generator binding is not a placeholder. It is
   marked `NOT_RUN_FOR_NEW_GENERATION`, with no reviewer.
5. **Earlier generations unchanged.** r5_r3, r5_r2, r5_r1 and the original r5 were hashed before and after
   (20,602 files), and the hashes are identical. All 12 code files of the new generation are byte-identical to r5_r3.
   Only the two binding files, the manifest and the staging proof are new.
6. **Synthetic suite on the new generation: 104 PASS, 2 FAIL, 1 SKIP (107 tests).** The documented command was used:
   CPU2, nice 10, 8 GiB, `timeout -k 5 120`, CUDA hidden. Both failures come from tests that assume the old
   placeholder state. They are recorded as FAIL and not relabelled:
   - `test_tools_and_source_bindings` checks that `bind_env`'s module defaults equal the installed binding's source.
     When the test process does not set `NMF_ROOT`, those defaults still name the original GPU-port source, while the
     binding names the H1 source (`source_h1_r1`). Diagnostic D1 runs the same imports in the runner's real child
     environment (`child_env`). There, `bind_env` and `nmf_timed_train` resolve to the H1 root, manifest, manifest
     sha and tools path, so they match the binding. The real install's environment binding also used the H1 source:
     data.py sha `834584…`, no source mismatches, no imports outside the roots.
   - `test_actual_rejected_generators_and_placeholder_refuse` expects the installed binding to be a placeholder.
     Diagnostic D2 checks the positive counterpart instead: `generator_check()` accepts v5 (ACCEPT_WITH_LIMITS,
     2052 seeds). It then runs the test's remaining lines verbatim, and they pass (TM2_REJECT and TM3_REJECT refused,
     accepted fixture passes).
   The diagnostics explain the failures. They do not replace the suite, and the runner reviewer decides whether the
   two failures are acceptable.
7. Kernel fault count 0 → 0 for each step. CPU only, ≤ 2 cores (2, 7, 14; never 4/5), nice 10, no GPU.

## Bindings

| item | path | sha256 |
| --- | --- | --- |
| adoption JSON | `~/motar_tmp/vnext_tmv4_20261204/adoption/ADOPTION.json` | `e39cf231fc6fc6df65f69e4a697c2e542d81f7614e6678b5d970e2da0faedfe7` |
| acceptance JSON | `~/motar_tmp/vnext_tmv4_20261204/adoption/ACCEPTANCE.json` | `55562dd625111d9de04df7ede959e962f9cdfd83a61a4a7758e412dc43353a9b` |
| review JSON | `~/motar_tmp/vnext_tmv4_20261204/adoption/REVIEW.json` | `9538c52584457923e65962ea72aeeae241655fe023f7b81d633df510a640f3b2` |
| full check output | `~/motar_tmp/vnext_tmv4_20261204/adoption/check_acceptance_full.out` | `8dbcd2139df0eaaff92a7c04d3df9bdaf4f5fa91c9536a694ee53776e47fe4d5` |
| Phase B adoption sums | `~/motar_tmp/vnext_tmv4_20261204/adoption/SHA256SUMS_phaseB` | `e6c967bf81be951d5f3f5a5086711f40e855ef5a085b04918c1b501cd94766ed` |
| rebind command | `~/motar_tmp/vnext_tmv4_20261204/rebind/rebind_cmd.sh` | `6c4843e2545738c7b1ee9a108c6924172bcd3ab870975063bc2bc4da6acc53c3` |
| validate output | `~/motar_tmp/vnext_tmv4_20261204/rebind/validate.out` | `ff33ced0da9e1c11c6015ed74849beec75a7edbc9d2b7cc4720d45e80290591a` |
| execute output | `~/motar_tmp/vnext_tmv4_20261204/rebind/execute.out` | `8088b047df0f2957b28fb3930132b1eb760742465ee4927afc0c6ba814bdcb95` |
| rebind evidence sums | `~/motar_tmp/vnext_tmv4_20261204/rebind/SHA256SUMS` | `802179851ecf53c4a5beaa81536869a81515d25ba809e7268011b32702cd113a` |
| new manifest | `runner_r5_v5/RUNNER_FROZEN_r5.json` | `10cb562a4ebd0377212c0b162481c36c8da887ffd3b858550475b0963a5d9ca7` |
| new generator binding | `runner_r5_v5/GENERATOR_BINDING.json` | `589e0e57b40526532eb22f81e671a2f1f04a6b1b432fda810e7eaf0439b3ef2b` |
| new environment binding | `runner_r5_v5/ENV_BINDING_r5.json` | `62f0d43e8f926452ffaf15eab8f9eae19d18eab09e54f6fb3ad332dd84d503fe` |
| staging proof | `runner_r5_v5/STAGING_CODE_BINDING.json` | `fcfd41fb4711c9a41e270406a0ae3108d85966bad90d53dabd2afc87aa3273b5` |
| parent manifest (r5_r3) | `~/motar_tmp/vnext_codex_takeover_20261203/runner_r5_r3/RUNNER_FROZEN_r5.json` | `c9896c535dfe5a33f2c154a8a1fae46757b8d37602d8580f468336e43ec5c81b` |
| suite log | `~/motar_tmp/vnext_tmv4_20261204/rebind/tests/v5_full1.log` | `4ab2c8fe2fd7886e679557cf80cff76bf50aaaf55fa6275947f94a07be75255a` |
| diagnostic log | `~/motar_tmp/vnext_tmv4_20261204/rebind/tests/diag_v5.log` | `0655ad58c4abf25941be8bc39cf3fdee72a32125677341e6c86268e455444e89` |

## Open before any training

- **A fresh independent runner review of `runner_r5_v5` is required.** The new generation has no review and its
  synthetic suite does not fully pass.
- The manifest carries some fields unchanged from r5_r3: `revision` r5_r3, `independent_review`
  PENDING_FRESH_R3_REVIEW, and `test_command`/`test_evidence` pointing at the r5_r3 log. The fields that apply to
  this generation are `tests` (NOT_RUN_FOR_NEW_GENERATION), `reviews` (empty), `generation_parent` and `rebinds`.
- Still open from earlier: review r1 P2-4 (`check_hard` does not require declared hard ids; mitigated only by the
  acceptance JSON listing H1..H10c), P22 LIMITED_VALIDITY (hyb_unif and hyb_nores not covered), and the real CUDA
  device probe and GPU execution, which are NOT_TESTED.
- The frozen NMF source does not import `outcome_reward`, so the D-2026-12-04-2 success-hold change does not alter
  the NMF runner's bytes.
