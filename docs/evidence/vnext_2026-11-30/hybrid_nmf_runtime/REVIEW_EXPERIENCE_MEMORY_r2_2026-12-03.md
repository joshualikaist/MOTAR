# Independent converter follow-up r2 — PASS (code preparation only)

Reviewer: fresh-context audit continuation `/root/memory_review`; exact model UNKNOWN. Date2026-12-03.
Usage USAGE_UNKNOWN; inherited Dec2 report is stale, not current quota. Read-only follow-up of the newly frozen
`../expmem_r2` derivative, compared with actual `../expmem_r1` source/test bytes and the independently recorded
r1 FAIL. No repository write, historical evidence mutation/receipt issuance, actual shard generation, raw-array
conversion, model/checkpoint load or inference, new cohort, GPU/training, commit/push or v5 work. All audit output
is in this new review directory. The r1 negative report remains intact; this verdict applies only to r2.

## Findings closed in this derivative

**R1-1 CLOSED for r2:** env_series now requires true terminal outcomes0..5; FINAL_REACHED6 remains parseable but
has mission_complete=false. weight_of independently returns None for6 even if supplied mission_complete=true,
and expansion rejects a None expected weight. Train/val conversion refuses a stage exit before sensing. Existing
new tests exercise parser acceptance, train refusal, eval-only non-training/no-weight behavior, direct weight and
expansion refusal. Independent controls accepted seven parser codes, accepted all six true terminal training
controls with nonempty episodes/expansion, and rejected6 for train. This preserves genuine early terminal crash,
contact, bounds, success/safe-miss outcomes while excluding an intermediate-stage stop. Short6s timeouts remain
non-training. Positive acceptance prevents a vacuous reject-everything fix.

**R1-2 CLOSED for r2:** convert_run now puts complete verified source and stable run_id into every info row,
including skipped episodes. collect_runs retains every distinct requested source independently of emitted eps.
build_manifest associates all rows with known sources, retains source-level counts and per-env path/bars/receipt,
mission_complete/t_end/converted/scored values, and checks source/row/emitted/frame coverage and duplicates.
Independent source-completeness control used three distinct requested source paths sharing seed106: one all-zero
2env source, one mixed2env source, and one nonempty1env source. Exact requested-path/receipt/run-id coverage was
3sources/5rows/2emitted, with attributed zero counts and nonzero positive scored frames. Separately the all-zero
2env source retained1source/2rows/0episodes. Removing all rows of a requested zero-output source, omitting its
source identity, duplicating a source row, or changing its receipt identity rejected against valid acceptance.
No shard files were written; collect_runs/build_manifest were called only in memory on synthetic fixtures.

## Independent validation

- Re-ran all24 synthetic tests: PASS, existing24.log. Actual source changes match the stated fixes; the copy of
  all previous20 tests remains in this suite. They use a sensing stub, never actual WM0/model computation.
- Separate independent_controls.py/json provides the multi-env/source and terminal controls above. Fixture
  receipt sealing is synthetic-only; none is an acceptance receipt for historical evidence.
- r1 source/test package9 files match the SHA bindings recorded by this reviewer before repair. The r2 package's
  parent manifest and full current package checks are recorded in BINDINGS.json; r1 FAIL is preserved.
- The inherited unchanged protections from r1 remain: inactive bars excluded; whitelisted split enforcement;
  exact externally receipt-bound PLAN/RESULT/START/trace/extra/kernel bytes and source/runner identity; gt_search
  refusal; index interpolation/current-pose versus next-target labels; privilege/native-detection cutoff;
  nonempty target-centre privacy controls; weighted expansion/cap; ModeL fail-closed helpers and M2 not produced.
  These are preparation controls, not proof of historical execution or live deployment independence.

## Limits and documentation

PASS means the two concrete r1 code-preparation findings are repaired with accepting and rejecting controls.
No actual source run has received a trusted acceptance receipt; no historical shard is newly valid. Actual
conversion, dataset acceptance, WM0/model integration, train loss, second training and learning benefit remain
NOT_RUN/NOT_TESTED. Receipt trust is external: controlling receipt and run can fabricate a local dataset, and
source/runner hash attestations do not recover unrecorded historical execution bytes. Original frozen evidence
must not be retroactively certified by synthetic fixture seal().

ModeR remains synthetic TRUE-pose/static-GT re-sensing from a privileged GT-map-assisted teacher. Target GT is used
for labels, simulated detections, truncation/censoring and weighting/selection. Native null selection and missing
moving obstacles prevent measured-online or distribution-fidelity claims. ModeL resampling/full conversion remain
unsupported pending frame transform; M2 has no production path. Mixture cap is episode-replica share, not measured
frame/gradient mass. Real training acceptance needs separate reviewed source/run receipts and scoped conversion.

The repository's corrected uncommitted EXPERIENCE_MEMORY_PLAN was reread after root's update: it links r2,
explicitly separates terminal outcomes0..5 from stage6, retains every requested zero-output source in census,
preserves r1 FAIL and this scoped follow-up, and leaves actual data blocked. Its privacy/unsupported/integration
wording correctly withdraws earlier overclaims. Current plan bytes are bound in BINDINGS.json. This report is a
source review, not authorization for scientific execution or evidence promotion.

CPU3, nice10, CUDA hidden, OMP/MKL1, PYTHONNOUSERSITE1, VM8GiB, timeout-k5/120s, aerialgym Python-B. All temporary
fixtures under this review directory. Kernel fault counts0→0; no wall-time/performance conclusion.
