# Runner r5_r1: prepared, blocked on a genuinely accepted generator

This derivative preserves `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5` and r4 byte-for-byte. It is producer work pending independent runner review. Its real `GENERATOR_BINDING.json` remains a placeholder, so scientific execution refuses. No generator v5, scientific scan, training, evaluation, or GPU work was performed in this unit. Usage is USAGE_UNKNOWN.

The runner retains one sequential CUDA lane for hyb, hyb_mod, hyb_unif and hyb_nores; C and hyb_conv use CPU lanes. Evaluation uses CPU. Host preflight checks physical-core layout, forbidden CPUs4/5, SMT siblings, foreign pinned threads, core idleness, load, memory and GPU occupancy. Child provenance requires TF32 off, deterministic algorithms, deterministic cuDNN, benchmark off and CUBLAS configuration. Per-process VM/time caps, process groups, timeout -k, peer cancellation, signal cleanup, peak RSS and kernel checks are retained. Synthetic controls do not qualify actual GPU execution or performance.

## Future one-step rebind

After the user decides v5, its source and generator scan are completed, and genuine acceptance/review/adoption artifacts exist, run the following from this frozen generation, replacing the uppercase evidence placeholders. This command is documentation only; it has not been executed against an accepted real generator:

```bash
/home/fair/miniconda3/envs/aerialgym/bin/python -B rebind.py install \
  --wm0-root /ABSOLUTE/ACCEPTED_GENERATOR \
  --scan /ABSOLUTE/NEW_SCAN_SUMMARY.json \
  --scan-format TM3_ACCEPTANCE_SCAN --scan-tag v5 \
  --nmf-source-root /home/fair/motar_tmp/vnext_codex_takeover_20261203/source_h1_r1 \
  --nmf-source-manifest /home/fair/motar_tmp/vnext_codex_takeover_20261203/H1_SOURCE_SHA256.txt \
  --source-review /ABSOLUTE/INDEPENDENT_DATA_ONLY_H1_REVIEW.json \
  --acceptance /ABSOLUTE/ACCEPTANCE.json \
  --review /ABSOLUTE/INDEPENDENT_GENERATOR_REVIEW.json \
  --adoption /ABSOLUTE/EXPLICIT_GENERATOR_ADOPTION.json \
  --generator 'future accepted generator v5' \
  --out-runner /ABSOLUTE/NEW_RUNNER_GENERATION --execute
```

Omit `--execute` for validation only. Source arguments default to the original reviewed GPU port when no data change is needed. `make --out NEW_BINDING.json` and `apply --binding NEW_BINDING.json --out-runner NEW` are also available. They never authorize adoption. A real install computes environment/import provenance; that actual import step was mocked in synthetic tests and remains NOT_TESTED under the current scope.

Known scan adapters: TM2_ACCEPTANCE_SCAN and TM3_ACCEPTANCE_SCAN accept a parameterized nonempty tag, including v5, provided the documented JSONL layout is identical. Unknown schemas (e.g. a new TM4 schema) refuse until an explicit code adapter and independent review are supplied. WM0_V2_SEED_SCAN is readable for historical context but cannot be newly adopted because its summary does not prove full source/JSONL coverage. This implementation does not claim compatibility with arbitrary future formats.

## Required evidence

`generator_binding.make_binding` computes only integrity bindings. It cannot create acceptance/review/adoption decisions. Use `check_tree`, `check_scan` and `evidence_context` to obtain the context that independently produced evidence must bind:

- scan_summary_sha256, scan_format, scan_tag;
- wm0_tree_sha256, scenes_sha256;
- generation_source_tree_sha256, generation_source_manifest_sha256, data_sha256, source_review_sha256;
- scan_files_sha256 (canonical digest over the full JSONL file hashes/ranges).

Acceptance JSON: a supported ACCEPT label, adopted_for_nmf exactly true, nonempty producer, and every context field. Conflicting REJECT/HOLD/FAIL/CONDITIONAL verdict fields refuse. The scan's own rejected/held verdict or hard failures cannot be overruled by success text. Review JSON: schema NMF_GENERATOR_REVIEW_v1, independent true, verdict PASS/PASS_WITH_LIMITS, distinct nonempty reviewer, acceptance_sha256, all context fields, report {path,sha256}. Adoption JSON: schema NMF_GENERATOR_ADOPTION_v1, adopted_for_nmf true, scope NMF_GENERATOR_ONLY, nonempty decision_source, acceptance_sha256, review_sha256, and all context fields. These are integrity/documentary checks; they do not authenticate a person's identity or replace independent review.

Full scan validation reads all records: exactly 2052 unique required seeds (train100000–101507, val200000–200153, test_id300000–300089, test_ho400000–400299), ordered within each header's exact range, ok true, no omissions/duplicates/extra seeds; summary and file headers bind generator root/scenes and actual generation data.py bytes. File hashes prevent an unchanged summary from hiding later record edits.

Source compatibility: the exact original 22-file GPU port is accepted as the reviewed baseline. A new root/manifest may change only motar_vnext/wm/nmf/data.py, with a separate NMF_SOURCE_COMPATIBILITY_REVIEW_v1 record: independent true, verdict PASS/PASS_WITH_LIMITS, scope DATA_ONLY_H1, distinct producer/reviewer, baseline_manifest_sha256, source_manifest_sha256, source_tree_sha256 (sorted *.py relpath/hash rule), changed_files, data_sha256, report {path,sha256}. All 22 paths and every unchanged file are checked against the original port manifest. Any GPU/model/other change refuses and requires a new explicit port adapter/review. A generator root cannot shadow the source's NMF implementation. Runtime source root/manifest are read from the installed frozen binding and propagated to environment collection and the timed wrapper. Source compatibility does not adopt the generator or its data.

## P22 scope

Only P22_RESULT.json sha b6adc6429324b28d98cf9f4d2a96a7420bf06188cc16754ba811493994fc4cb6 is allowed, with the exact plan and independent audit receipt/hash manifest. Numeric differences are recomputed, all scalar metrics must be finite, and both fixed numeric inequalities must pass for hyb, hyb_mod and C at step150. Caller-provided alternative success files refuse. hyb_unif and hyb_nores remain explicitly uncovered. H1-only source rebinding preserves the exact reviewed model/training/evaluation port bytes.

The audit verdict remains LIMITED_VALIDITY: current hashes do not prove historical launch-time bytes; status/kernel and checkpoint evidence have the limitations in the independent P22 report. The gate returns those limits and historical_launch_proof false. It provides no speed, full-training qualification, trajectory/bitwise/statistical equivalence claim.

## Immutable publication and crash behavior

Rebind validates prior code AND bindings against its manifest, builds new code/bindings/manifest in a sibling hidden staging directory, recomputes environment provenance, rechecks source/evidence/prior manifest, fsyncs every file/directory, and publishes using Linux renameat2(RENAME_NOREPLACE). The old directory is never written. Existing destinations, symlink aliases into the old runner, and races refuse. A crash before publication leaves the old generation and no new selected destination; a crash after publication leaves a complete new generation. Failed hidden staging directories are retained as evidence. No pointer is silently advanced. Run outputs are untouched.

Every newly installed generation is marked NOT_RUN_FOR_NEW_GENERATION, with no carried-forward independent runner review. Run its synthetic suite and obtain fresh independent runner review before scientific execution. Original r4/r5 manifests and results remain immutable.

## r2 correction after r1 independent FAIL

r1 remains immutable with its FAIL review. r2 does not claim independent approval. Its producer tests now include the actual independent counterexamples and paired accepted controls.

The NMF source boundary is the exact 22-file manifest inventory, rather than just a Python-file count. Extra `.so`, `.pyd`, legacy/sourceless `.pyc`, other unmanifested files and symlinks refuse. WM0 importable extensions and legacy bytecode refuse as well. Existing `__pycache__/*.pyc` files are tolerated only as inert files: `-B` does not disable reads, so all runner Python children now enter through `source_exec.py`. The protected NMF/WM0/snapshot finder verifies the selected origin is an approved `.py` file and compiles its hashed source bytes directly, bypassing bytecode cache reads. A synthetic valid-but-wrong cache demonstrates that the ordinary loader would read it while the exact source loader returns the approved source. Any selected protected extension/sourceless/unapproved file fails before its loader executes. NMF/tool import provenance in `bind_env.py` must match the exact single manifest file and hash, including `_boot` and `_paths`, rather than merely residing somewhere under the source root. Production environment/install imports and GPU execution remain NOT_TESTED under this scope; the protected loader was exercised with inert Python fixtures only. Third-party interpreter/package imports outside protected project roots retain their normal environment provenance contract.

All recognized scan verdict aliases (`verdict_final`, `verdict`, `verdict_plan_label`, `verdict_pre_review`, `verdict_reportable`) reject REJECT/HOLD/FAIL/CONDITIONAL and malformed labels. Acceptance applies the same normalization. Supported adapters inspect declared `hard` criteria: each substantive supported H criterion needs a boolean PASS, and nested PASS/failed flags must not contradict it. A failed H11 cannot disappear by omitting `failed_hard`. Malformed/unknown substantive hard criteria require an explicit adapter review. `sample_size` is explicitly informational for these schemas and remains disclosed even when false; it is not silently reclassified as a passing hard criterion. This validates recorded criteria and documentary consistency, without recomputing scientific trajectory metrics.

No original source, r4, r5, r1 or rejection evidence was changed. The H1 source compatibility review does not adopt a generator. The real production binding remains a placeholder. No actual v5 implementation, scientific scan, model training/evaluation or GPU use occurred.

## r3 correction after r2 independent FAIL — 2026-12-04 client date

r2 remains immutable with its FAIL review. The runner's own imported helpers now use the same exact-source contract as protected project modules. `source_exec.py` verifies the manifest's named code bytes and installs a HERE finder before importing `generator_binding`, `runner_common` or another runner helper. It uses the manifest's explicit code list, without recursively walking test/results trees. Unmanifested runner `.py`, extension and sourceless module files refuse before helper loading; unapproved package origins refuse through the finder. Cached helper bytecode is bypassed, including a recursive `import source_exec`.

Direct public CLI entrypoints phase1_calibration, phase2_full_dev and rebind now perform a stdlib-only exact-source bootstrap before normal helper imports. The directly callable bind_env, device_probe and timed wrapper use that bootstrap too. Runner-directory entries are temporarily removed from stdlib bootstrap lookup; the source_exec.py bytes must match the frozen manifest before they are compiled and registered in sys.modules. The helper then verifies every approved runner source hash and installs the exact-source finder before the original import path is restored. A valid-but-wrong helper cache cannot replace this bootstrap. As with all frozen source contracts here, the manifest itself remains an integrity record rather than an authenticated digital signature.

A sibling entry is executable through source_exec only when explicitly approved in its manifest; self-computing a new hash for an arbitrary sibling file is no longer permitted. The original reviewer's unmanifested inert entry therefore refuses both before and after adding a poisoned source_exec cache. A separately explicitly manifested inert entry prints SOURCE under the same cache poison. Existing manifest-approved device_probe `--help`, and direct phase1/phase2/rebind `--help`, all pass without importing the scientific model, evaluating a device or reading scientific data.

Before a new rebind manifest exists, STAGING_CODE_BINDING.json binds the staging code map to the unchanged prior manifest path/SHA, its exact code hashes, and the new generator binding SHA. Staged helper loading verifies that prior approval before any runner helper import. No unaudited self-hash fallback exists. The staging proof is retained as provenance when the complete new generation is atomically published. A real compute_env_binding/source_exec path was exercised with an explicitly synthetic prior-approved binder importing only stdlib and runner helpers; it is not a real environment/device qualification or generator adoption.

Final producer validation is synthetic-only; fresh independent r3 review is still required. No GPU, real scientific environment probe, v5 implementation, scientific scan/training/evaluation or accepted production binding was created. Current usage is USAGE_UNKNOWN after the user's renewal with no numeric percentage supplied.
