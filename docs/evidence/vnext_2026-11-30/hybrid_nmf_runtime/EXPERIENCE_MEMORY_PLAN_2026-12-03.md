# Experience-memory preparation — corrected after independent audit, 2026-12-03

Status: **DEV preparation only; historical shards NOT_ACCEPTED_FOR_TRAINING.**
This previously uncommitted Claude proposal is corrected from its source and a fresh independent review.
Original WIP text and all old converter/shard/smoke bytes remain outside Git, bound in the takeover record.
No new scientific conversion, teacher cohort, NMF learning or GPU run has been performed by this repair.

## Scope and actual data lineage

User idea: teach a hidden-target predictor from situations the teacher failed or detected late.
The target format remains 60x60, 0.5m, 0.25s, horizon40 NMF M1 episodes. M2 is NOT_PRODUCED.
Existing teacher evaluation seeds102–109 remain evaluation-only. They must never enter training.
Training whitelist5001–5899 and validation5901–5999 remain disjoint. Whitelisting alone is insufficient:
run identity, source, full mission, privilege and data-provenance checks are also required.

The stopped original converter/shards are at `/home/fair/motar_tmp/vnext_expmem_20261203/`.
The isolated repaired converter is at `/home/fair/motar_tmp/vnext_codex_takeover_20261203/expmem_r2/`.
Its full-source patch, synthetic test logs and review bindings are in the new takeover evidence record.
Old reported shard counts are historical declarations, not fresh verified training-ready data.

## Implemented preparation contract

Mode R constructs **synthetic re-observations** from simulator true drone pose/yaw and static GT bar
geometry through the WM-0 sensor model. It is not measured online depth/map replay. Inactive radius0
bars are excluded. Dynamic obstacles are absent. The teacher's GT-map-assisted motion remains a
privileged demonstration. GT target information supplies labels, simulated detections, censoring and
sampling selection/weights; it is never supplied as a learned online belief input.

Windows are fixed from the drone's start, clipped to fit within the arena; target information never
sets the window centre. Streams stop before privileged-target-action poses, at first native detection,
and at unsupported labels/window exits. These selection and sensor/cadence/domain mismatches must be
reported rather than called distribution fidelity. Float32 timestamp cadence is checked and index
coordinates align 0.1s source samples to 0.25s target samples.

Actual run conversion requires an externally trusted independent receipt binding PLAN, RESULT, START,
trace/extra, full kernel logs, source and runner identities. Tampered PLAN seed/arm/split cannot be
accepted merely because trace bytes match. This repair does not self-issue trusted receipts for old
runs. Missing provenance blocks conversion. Source hashes are audit bindings, not proof of unrecorded
historical execution bytes.

Only complete terminal missions (outcomes0–5; FINAL_REACHED6 is an incomplete stage) can receive weighting: failure3; success detected late/never2; otherwise1,
maximum3. Partial/short smoke missions are non-training and have no valid training weight. A later
mixture is capped at25percent experience replicas, with seed and eligibility checked before expansion.
No usefulness of these weights or experience training has been measured. Every requested run and every source episode stays in the census, including runs producing zero converted episodes, with stable run/density/receipt identity.

## Unsupported and blocked

Teacher-native Mode L full conversion and resampling helpers are explicitly unsupported until the
estimated/true coordinate-frame transform is recorded and reviewed. The old WIP's claim that Mode L
was implemented and tested is withdrawn. M2 is not produced because the available post-loss paths
can contain privileged-target motion. No automatic fallback to Mode R or relabelled training occurs.

The new tests use synthetic traces and stub sensing. They do not prove real WM-0/model integration,
actual shard validity or learning benefit. Historical six-second smoke and original tests remain
preserved; they do not certify complete-mission experience training. Actual new receipt issuance,
source-bound shard regeneration, training/validation data acceptance and second NMF training remain
NOT_RUN/BLOCKED. Independent r1 FAIL is preserved (partial-stage weighting and zero-output census lineage); corrected r2 is independently reviewed before this preparation patch is accepted. Actual data and training remain blocked.

Next: fix any independent-review findings, then obtain reviewed source/run receipts before a separately
planned actual conversion. Keep teacher qualification, online NMF adapter evaluation and C1prime separate.
