# Independent converter review r1 — FAIL (preparation contract only)

Reviewer: fresh delegated Codex `/root/memory_review`; exact model UNKNOWN (not exposed). Date 2026-12-03.
Usage: current USAGE_UNKNOWN. Shared helper's 90% report was observed Dec 2 and explicitly LAST_OBSERVED_NOT_LIVE;
it is not current quota evidence. Repository read at HEAD 0a374e336fd1da813b9586ff3299f359a1a323cc on vnext/dev;
base c445453c0a3811dce9e45bc1ad2e9d656e18e19a. Adapter dirty files were not changed. This audit writes only its
own external review directory. No historical receipt issued, historical shard promoted, actual conversion/shard
regeneration, checkpoint deserialization, model inference, new teacher cohort, GPU use, commit, push, or v5 work.

Audited actual derivative `../expmem_r1/src` and tests against original
`/home/fair/motar_tmp/vnext_expmem_20261203/src`, full Claude handoff, actual worktree AGENTS, latest WORKLOG,
Beads ready/prime, data.py/train.py format semantics, and outcome_reward.py terminal enumeration. Source and report
SHA bindings are in BINDINGS.json. Producer conclusions were not accepted as proof.

## Blocking findings

**R1-1 / P2 — partial FINAL_REACHED stage exit gets complete-mission training weight.**
`expmem_convert.py:324-326` permits outcomes 0 through 6. Actual `outcome_reward.py:23-26` defines outcome6 as
FINAL_REACHED, an optional end-at-final stage exit, rather than terminal mission success/failure/timeout.
Independent synthetic control sets normal arm, whitelisted seed5001, declared60s plan, outcome6, t_end3s.
`convert_run(...,'train')` accepts it: mission_complete=true, training_eligible=true, weight3. The paired ordinary
outcome5/full60s control accepts with weight3; existing short6s control rejects training. Thus the ordinary short
smoke guard works but complete-mission semantics are incomplete. Fix by allowing only true terminal outcomes0..5,
and add outcome6 positive-parser / negative-training / no-weight controls. Existing frozen runner defaults do not
request end_at_final; actual historical impact NOT_TESTED and not asserted.

**R1-2 / P2 — zero-output run provenance disappears from census.**
`make_shard.py:36` builds manifest.runs from emitted episodes only, while per_episode at37-39 has seed/env but
no run path, bars/density, receipt SHA, mission_complete or t_end. A requested run whose envs all stop before a
usable episode (e.g. detected_at_start / target0_out_of_window) contributes n_source_episodes and stop counts but
has no source/receipt lineage in manifest.runs. Seed/env alone cannot distinguish repeated seed/different-density
runs. This follows directly from the comprehensions; no actual shard was generated for this review. Preserve one
verified provenance record for every requested run independently of eps, attach stable run identity to every
source-episode census row, and retain mission validity/t_end and converted/scored counts. Test a synthetic
nonempty source producing zero episodes together with a source producing >0 episodes, and assert exact source,
row and receipt coverage. This is required before accepting a source-complete census.

## Confirmed controls and scope

- Existing20 synthetic tests passed independently (existing20.log). These tests use stub sensing and synthetic
  trust issuers; they are not WM0/model integration or historical data validity evidence.
- Own independent_controls.py checked8 next-frame txy/tcell labels against a moving linear target and current-pose
  pairing;4 exact privilege-action boundaries, including mutations only after the first GT action; yaw wrap
  midpoint; active/inactive bar occupancy; receipt-bound PLAN tamper rejection paired with acceptance;
  nonzero weight expansion and cap on31 base sizes. Results in independent_controls.json.
- Inactive radius0 bars are excluded while positive active bars survive. Direct map/pose inputs have no target
  parameter except labels/detection/censoring selection; target-dependent centre mutation is nonvacuously caught
  by the existing test. This does not establish online independence: modeR uses true pose and GT static geometry,
  privileged teacher trajectories and native-null selection. The source correctly discloses synthetic lineage.
- TeacherRun binds exact PLAN/RESULT/START/trace/extra/kernel bytes to an explicit external receipt and compares
  source/runner/analysis-plan identity against that receipt; editable PLAN alone cannot relabel gt_search.
  Existing tests accept a nonempty normal fixture and reject changes to all7 bound files, arm/source/seed,
  launch/result pairing, alignment and kernel fault evidence. Source/runner hashes remain reviewer attestations;
  parser does not independently establish historical execution bytes. Caller must trust the external receipt:
  controlling both receipt and run permits fabrication. No actual acceptance receipt exists from this audit.
- Split train5001..5899 / val5901..5999 whitelist rejects evaluation seeds; evaluation episodes cannot be weighted
  into training by existing controls. Training eligibility and weight are rechecked before expansion. Mix cap
  calculation is correct for checked sizes. This is episode-replica share, not gradient/frame mass equivalence.
- Pose at source step i precedes action i; first_gt_step >= ceil(tau*10) therefore correctly excludes affected
  interpolated observation poses. Target labels at tau+0.25 are label-only and may extend beyond that action.
  Native detection cutoff is conservative. Float32 timestamps are validated then canonical index time is used.
- ModeL helpers raise NotImplementedError. M2 has no production path; only convert_m1 is exposed/used.
- Static raster retains bar centre-cell approximation; moving obstacles absent; no sensor-fidelity, model
  consumption, loss-finiteness or learning-benefit claim was tested.

## Documentation

Original WIP claims needing withdrawal: ModeL helpers implemented/tested; distribution-fidelity wording;
measured/online GT-free interpretation; native detections used only as metadata; smoke timeout weights as valid
failure evidence; historical shards as accepted;17 legacy tests as certification. Root's current corrected
EXPERIENCE_MEMORY_PLAN was reread: these old claims are removed and missing actual conversion/receipts/integration
remain explicit. Its complete-mission paragraph states intended contract; R1-1 still prevents implementation
acceptance. Mention these findings as open until a new reviewed derivative fixes them; preserve this r1 FAIL.

## Execution and host

Independent synthetic commands: CUDA_VISIBLE_DEVICES='', PYTHONNOUSERSITE=1, OMP_NUM_THREADS=1,
MKL_NUM_THREADS=1; ulimit -v8388608; timeout -k5 120; nice -n10; taskset -c3;
/home/fair/miniconda3/envs/aerialgym/bin/python -B. No actual raw arrays loaded. The own controls used temporary
fixtures under this review directory. Existing20 test suite's temporary fixtures were automatically removed.
Kernel before/after evidence stored here; counts calculated in BINDINGS.json. No benchmark or wall-time claim.

Verdict **FAIL** for accepting the preparation patch until R1-1 and R1-2 are fixed and independently reviewed.
Actual data acceptance and training remain BLOCKED/NOT_RUN. This does not relabel any historical scientific result.
