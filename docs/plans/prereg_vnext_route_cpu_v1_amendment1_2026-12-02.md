# Full-geometry route CPU v1 — amendment 1, 2026-12-02

Status at commitment: NOT_RUN for this amended full cohort. Amends
`docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`; its bytes and failed v1 results remain unchanged.
This remains the user-approved CPU route-repair unit, not a new training/GPU gate.

## Why a new source and attempt

The first full cohort failed at dense203/env26 after339 steps, with160 complete dense episodes and eight
unlaunched cells. The cycle bookkeeping candidate still failed a DEV replay after388 steps. Neither becomes
passing evidence. Diagnosis found intermediate shorter future-tail replacements could become committed motion,
leaving later search unable to change the current executed fillet.

The new candidate searches replacement tails transactionally. Bounded depth-first search uses up to12 goal
searches per replaced suffix (last1..3 legs), at most1+12*min(3,number of legs) searches per extension call.
It compiles candidates and restores the installed route before each later planner call. A replacement is committed
only after at least two searched legs restore and extend the prior actual fillet length by the existing growth
threshold. Appends also require that growth. Every committed path retains source history/current-point/speed-cap
checks; completed primitives and current origin/tangent/curvature remain locked. An initial reset at s=0 with zero
physical/path velocity has no executed heading and may choose its first direction, while retaining its start point.
Known candidate reversal/buffer-limit rejections restore the route and continue bounded search; unexpected errors
restore state then propagate. Angles are compared modulo2pi. No speed, acceleration, heading, obstacle, margin,
minimum-leg, teleport or stationary-fallback constraint is relaxed. The changed goal selection is a new repaired
motion lineage, not a transfer of historical TM-v1/teacher/WM results.

Preparation evidence: `docs/evidence/vnext_2026-11-30/moving_repairs/TRANSACTION_PREPARATION_2026-12-02.json`
and numbered transaction source reviews. Final DEV dense20332x600 completes under full initialized geometry;
this is a development control and never pooled into the judged cohort. The over-restrictive intermediate guard's
180s timeout and all failed instrumentation attempts remain external.

## Unchanged full matrix and acceptance

Repeat ALL original14 cells in a fresh output: densities205 then20, seeds101,102,103,104,202,203,301,
32 environments/cell,600 steps at0.1s.224 episodes/density,448 total. No seed substitution or passing-only reuse.
All original criteria remain: complete every cell, zero reset/route/contact/static/dynamic swept errors, zero
stationary/endpoint-slow steps, reported and position-derived total acceleration<=1m/s2 and velocity-heading
rate<=45degrees/s, P-derived V versus reported V<=1e-5m/s, nonzero positive/negative controls, required sample
counts, frozen bindings and unchanged available kernel telemetry. A successful driver receipt is only
COMPLETE_PENDING_REVIEW; independent raw-position/full-geometry review is mandatory before PASS.

Execution order and caps remain sequentialCPU0/2, nice10, one thread,CUDA hidden,16GiB VM,600s/cell and2400s
overall timeout with kill grace. Stop at the first failure, retain all14 receipts including not-run cells; no quiet
retry. Freeze committed source, original plan+amendment, external PLAN, unchanged reviewed driver/runner and all
imported-source hashes before launch. Independent reviewer re-derives physical/contact metrics from raw NPZ,
including both actual moving obstacles. NPZ hashes recorded after runner completion are post-execution digests,
not invented launch hashes; immutable snapshots, before/after review bindings and raw recomputation are required.

Scope limits stay unchanged: no ego/expert/Isaac/GPU/C1 qualification, unlimited viability guarantee,
unnecessary-stop classification, actual straight-duration/ETH match, diversity or TM-v2 adoption claim.
