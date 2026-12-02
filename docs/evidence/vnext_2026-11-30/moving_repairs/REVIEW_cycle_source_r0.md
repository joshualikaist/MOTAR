# Independent cycle-source review r0 — 2026-12-02

Verdict: PASS for the bounded cycle-key repair at source SHA-256
`985ca9d3e2bc4ee18549f779e97e3a083b5b9c70c18ae296187ce2d96b7f1315`.
No open P1/P2 findings remain in this review scope. The full route qualification remains
FAIL/INCOMPLETE; these controls do not establish arbitrary continuation or a new gate PASS.

Reviewer: `/root/cycle_source_review`, fresh delegated read-only context. Model: UNKNOWN
(no provider-visible exact model signal). Root usage observation inherited: user-reported50%
at2026-12-02T05:07:31.029642Z, LAST_OBSERVED_NOT_LIVE; closeout20%, stop3⅓% are policy thresholds.

## Scope and source

Read the actual worktree AGENTS.md, latest WORKLOG and Beads ready state, current source and diff,
and frozen `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md` (SHA-256
`a596aa86238ff0b1c0eeb55400cbae39b6284db3fc27bf686850d248de6ecff1`).
Worktree `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`,
base/HEAD `f9604d45d5b825ea4430efb8a6abd763fb78c168` at review assignment.
The reviewed uncommitted paths are `motar_vnext/moving_target.py` and
`tests/test_vnext_route_lookahead.py`; final test SHA-256
`fd48cd6ec0c56cf3573665fe55dd17bc7e4abacd01217a5180aa1f0969ce4321`.

The actual diff changes cycle bookkeeping only: full quantized path fingerprints replace
last-three-leg tuples, both growth/backtrack are checked against history, every accepted path
is remembered with a128-key bound, successful reset seeds the history, and successful completed-leg
trim rebases it. Signed zero is normalized before hashing. Same-current-point and current speed-cap
requirements remain; rejected candidates restore the original route buffers and route count.
No motion limit, geometry inflation, margin, minimum leg, swept execution check, stationary fallback,
checkpoint, or actor/sensor contract was relaxed. `final.diff` preserves the reviewed bytes.

## P2 identified and repaired

Pre-normalization source `79d6e653a15d6ab315e64eb99a91105ef27bd17e68238491298b840a5f550df1`
hashes rounded `-0.0` and `+0.0` differently. A complete-path cycle could therefore be accepted as
growth after a valid shorter backtrack even though its geometry is numerically identical to an earlier
accepted path. The previous tuple-float keys equated these zeros. This was a cycle-rejection defect,
not a changed physical-safety certificate.

Independent actual `_extend_once` control: accept long path, accept shorter replacement, offer the
earlier complete path with one zero's sign changed. Pre-normalization accepts `growth` and FAILS the
rejection assertion. Root's `rounded[rounded == 0.] = 0.` repair makes that exact control PASS,
with nonzero `tail_cycle` rejection and complete route-buffer rollback. The earlier failed result
is retained in `pre_normalization/`; it has not been overwritten or recast as a pass.

## Controls and resource envelope

CPU tests were held until root confirmed its DEV203 replay had ended and host was idle.
Sequential controls used CPU10, nice10, CUDA hidden, one Torch/BLAS/OMP/MKL thread,
PYTHONNOUSERSITE=1, bytecode writes disabled,8GiB VM cap,120s timeout,5s kill grace.
Interpreter: `/home/fair/miniconda3/envs/aerialgym/bin/python`.
An initial shell launch could not resolve bare `python` (exit127, no test executed);
its log is retained as `pre_normalization.log`. The explicit interpreter launch then ran normally.

| Source/control | Result |
| --- | --- |
| Frozen74041a86 source7298b592, supplied earlier-full-path regression | FAIL as expected: old code accepts repeated path as growth |
| Frozen74041a86, supplied legitimate repeated closed laps | PASS positive control |
| Candidate79d6e653, supplied2 tests |2PASS |
| Candidate79d6e653, independent7 controls |6PASS/1FAIL (signed zero) |
| Normalized985ca9d3, supplied2 tests |2PASS |
| Normalized985ca9d3, independent7 controls |7PASS,0failures,0errors;0.283s |

The independent controls exercise140 accepted closed-lap appends with strictly increasing future
length and128 distinct retained fingerprints; unchanged physical position/velocity/current carrot;
current-point rejection and insufficient-cap rejection with restoration of all Torch route buffers;
valid growth acceptance after the cap negative; subset reset seeding without altering another env;
failed reset clearing history and blocking step until successful recovery; actual successful trim
dropping one leg while retaining current point/cap/remainder; no-progress trim and failed-match trim
preserving all state and history. Negative checks therefore include accepted positive cases and
nonzero actual progress, rather than passing through universal rejection.

`controls.py`, logs, and per-attempt CONTROLS.json hold exact commands' inputs, paired test names,
failure details, model field, and source/test/plan/script SHA-256 bindings. Kernel logs before/after
are preserved and counted in `MANIFEST.json`. `git diff --check` PASS.

## Limits and continuation

Full route history is quantized to4 decimal places and bounded to128 accepted keys per rebased
prefix. It is not a proof against every possible longer-memory/geometrically equivalent cycle or
an unbounded route-viability guarantee. Reset/trim deliberately make previously traversed geometry
available after physical progress. Hash collision resistance is not a physical safety argument.

Read the preserved original339-step dense203 failure and diagnostic trace/probe summaries. Root reports
the pre-normalization DEV variant later failed at388 steps in env26 with the same64-lookahead exhaustion.
This review does not independently audit that new replay's raw metrics; no outcome from it is pooled
into qualification. In particular, the source repair must not be called a solution for arbitrary route
continuation. The normalized final variant has no full replay here. A full new source/plan freeze,
complete matrix and independent raw review remain necessary before a new route-gate PASS.

Git Traceability: branch vnext/dev; base f9604d45d5b825ea4430efb8a6abd763fb78c168;
new commit NONE (read-only reviewer); own changed files only this external audit directory;
tests as above; root-owned uncommitted production paths as listed; Remote Push NO; Main Merge NO;
raw/checkpoint integrity: existing evidence/source snapshots/checkpoints unchanged by reviewer.
