# Documentation

## Where each question is answered

| Question | Canonical file |
| --- | --- |
| What is MOTAR? | [`README.md`](../README.md) |
| What are we researching? | [`PROJECT.md`](../PROJECT.md) |
| How does the system work? | [`ARCHITECTURE.md`](../ARCHITECTURE.md) |
| How should agents modify it? | [`AGENTS.md`](../AGENTS.md) |
| What results are established? | [`docs/EVIDENCE.md`](EVIDENCE.md) |
| Which experiments belong together, and which can be compared? | [`docs/EXPERIMENTS.md`](EXPERIMENTS.md) |
| How do I reproduce it? | [`docs/REPRODUCIBILITY.md`](REPRODUCIBILITY.md) |
| How do I operate it? | [`docs/OPERATIONS.md`](OPERATIONS.md) |
| What happened historically? | [`docs/HISTORY.md`](HISTORY.md) |
| What is the current state, and what is next? | [`docs/PROJECT_STATE.md`](PROJECT_STATE.md) (open work itself is in Beads: `bd ready`) |
| Where is the project going? | [`docs/ROADMAP.md`](ROADMAP.md) |
| Which decisions were made, and why? | [`docs/DECISIONS.md`](DECISIONS.md) |
| How should the site and figures look? | [`DESIGN_SYSTEM.md`](../DESIGN_SYSTEM.md) |

Each file has one job. If two files seem to disagree, the one named in this table is right. Report
the conflict rather than working around it.

## Current research line

MOTAR vNext (since 2026-11-30, D-2026-11-30-1): hidden-drone search and non-contact observation with an
explicit local 3D memory, OAK-D camera and VIO only. Design: [`plans/vnext_design_spec_2026-11-30.md`](plans/vnext_design_spec_2026-11-30.md);
evidence: [`evidence/vnext_2026-11-30/`](evidence/vnext_2026-11-30/); family `vnext` in [`EXPERIMENTS.md`](EXPERIMENTS.md).
No vNext result is established yet, so [`EVIDENCE.md`](EVIDENCE.md) does not list one. Research commits land on
`vnext/dev`; `main` is published on the user's request.

## Start here

- [Project](../PROJECT.md): purpose, questions, scope, phase.
- [Architecture](../ARCHITECTURE.md): the closed loop and the repository layout.
- [Evidence](EVIDENCE.md): the results, their intervals and their limits.
- [Reproducibility](REPRODUCIBILITY.md): what runs without a GPU, and which data cannot be shipped.
- [Operations](OPERATIONS.md): everyday commands, authority and run rules.
- [Project page](status/index.html) and its [full evidence page](status/evidence.html).
- [Lineage map](LINEAGES.md): every top-level file of `docs/` and every evidence folder by research line,
  with the reason it stays in place; the code is indexed in [`tools/README.md`](../tools/README.md) and the
  decisions in the index at the top of [`DECISIONS.md`](DECISIONS.md).

## Research evidence

Every experiment family, with the file to read first and which families can be compared, is in
[`EXPERIMENTS.md`](EXPERIMENTS.md). The table below lists only the tracks behind the headline results.

| Track | Result record | Preregistration |
| --- | --- | --- |
| Perception: measured range error | [E3-S](../results/eth_ds5_e3s_2026-09-10/README.md) | [E3-S](../results/eth_ds5_e3s_2026-09-10/PREREGISTRATION.md) |
| Perception → policy, readaptation | [P10 replication](../results/perception_p10_seed_replication_2026-09-10/README.md) | [P10](preregistration_p10_seed_replication_2026-09-10.md) |
| Safety geometry | [independent verification](../results/independent_verification_2026-09-07/README.md) | pre-specified [grid specs](specs/) under the [confirmation-phase plan](plans/confirmation_phase_plan_2026-09-06.md) |
| Target motion | [n=7 replication](../results/target_motion_replication_7seed/README.md) (current) · original [H/E0/E1/E2 result](results/target_motion_generalization_2026-09-19.md) and [visibility audit](results/target_motion_visibility_reacquisition_audit_2026-09-19.md) (historical) | [replication](prereg_2026-09-24_target_motion_replication_7seed.md) · [original TM E0/E1/E2](prereg_2026-09-17_target_motion_complexity_e0_e1_e2.md) |
| Observation contract | [D8b](../results/dynamic_mesh_policy_sensitivity_d8b_2026-09-13/README.md) | [D8b](preregistration_dynamic_mesh_policy_sensitivity_d8b_2026-09-13.md) |
| Renderer | [Contract v1 freeze](renderer_track_v1_freeze_2026-09-14.md) | [renderer follow-up](preregistration_renderer_followup_2026-09-14.md) |
| Published work | [relation to published systems](relation_to_published_systems_2026-09-16.md) · [quantitative positioning](literature_quantitative_positioning_2026-09-18.md) | — |
| External baseline | [Elastic Tracker B0](external_baselines/elastic_tracker_b0_upstream_reproduction_2026-09-20.md) · [selection](external_baseline_selection_2026-09-19.md) | [draft, not executed](preregistration_external_matched_baseline_draft_2026-09-19.md) |

Machine-readable status:
- [`quantitative_positioning_registry.json`](quantitative_positioning_registry.json): headline numbers.
- [`research_status_registry.json`](research_status_registry.json): component lifecycle.
- [`status_manifest.json`](status_manifest.json): Track D.
- [`results/MANIFEST.json`](../results/MANIFEST.json): every result directory.

Paper working documents:
- [paper draft](../paper/MOTAR_draft_2026-09-26.md) and its [checklist](../paper/PAPER_TODO_2026-09-26.md); the Word copy and the overview deck are kept locally, not published ([how to rebuild the deck](../presentations/README.md))
- [spine](paper_evidence_spine_2026-09-19.md)
- [outline](paper_outline_2026-09-19.md)
- [claim/evidence matrix](paper_claim_evidence_matrix_2026-09-19.md)
- [figure plan](paper_figure_plan_2026-09-19.md)

## Historical archive

- [Archive index](archive/README.md): superseded plans, handoffs, reviews and agent notes, with an
  old-to-new path table.
- Preregistrations stay in `docs/` under their original names (`prereg_*`, `preregistration_*`);
  they are immutable, and receipts cite their paths.
- [`WORKLOG.md`](../WORKLOG.md): the chronology from December 2026; July to November 2026 are frozen in
  [`worklog/`](worklog/). [`VERIFICATION.md`](../VERIFICATION.md) is
  the verification ledger (Korean).
- Maintenance record: [`cleanup/cleanup_record_2026-09-24.md`](cleanup/cleanup_record_2026-09-24.md) (the
  2026-09-24 reorganisation and claim audit), [`cleanup/new_file_budget.md`](cleanup/new_file_budget.md),
  [`cleanup/inventory_2026-09-24.json`](cleanup/inventory_2026-09-24.json) (every Markdown file classified)
  and [`cleanup/preserved_contract_paths.md`](cleanup/preserved_contract_paths.md) (paths that must never move).
