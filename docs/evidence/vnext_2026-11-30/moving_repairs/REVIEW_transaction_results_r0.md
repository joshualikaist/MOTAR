# Independent full-geometry CPU route results review r0

Reviewer: `/root/continuation_data_review`; model identifier: UNKNOWN (not exposed).

Verdict: **PASS** for the fixed CPU target-route gate; independent audit **PASS**.
Actual frozen inputs were read and independently checked without production imports or a supplied root verdict. The independent slab intersection implementation, exact sine moving-centre reconstruction and sine/chord bound re-derived every retained geometry certificate. All inputs were hashed before analysis and rechecked afterwards; committed-source byte bindings were checked separately.

- Completion: 14 cells, 448 episodes, 224 at each density, all 600 steps at 0.1s; zero route/reset errors.
- Point/static-full-envelope/joint-moving checks: 268800/268800/268800; 537600 individual moving-obstacle sweeps.
- Position acceleration/heading samples: 268352 each; reported-velocity acceleration samples: 268800.
- All contact, unsafe-sweep, stationary and endpoint-slow counts are zero. Every cell has nonzero static and moving accept/reject controls.
- Max position acceleration: 0.857175209452 m/s²; position velocity-heading rate: 40.5896222339 degrees/s. Max reported acceleration: 0.857175209452; reported heading: 40.5896222339. Max P-derived vs reported V error: 7.45058059692e-08 m/s.
- Cohort kernel count 0→0; independent review window 0→0. Required telemetry available.
- 32 source/plan manifest files match committed source `f4ee54a36427e01bc70408236d17d0415a9caa38`; PLAN `5c63d589f722d65905ead1410e8d037f63b04a15ae4baf6e68a6034299a945f9`; original plan and amendment binding retained. Runner/driver unchanged and bound before/after.
- 4168 steps below 0.3 m/s; necessity remains NOT_CLASSIFIED. No inference that those slow steps were unnecessary.
- Raw NPZ launch hashes: NOT_RECORDED. Recorded NPZ hashes are post-execution/review digests; all raw was re-derived and stable during review.

Machine-readable detail: `ANALYSIS.json`, `SUMMARY.json`; per-input hashes in ANALYSIS bindings. Preparation: `PRELAUNCH_BINDINGS.json`. No existing evidence or repository file was changed.

Scope: Fixed CPU target-route qualification under full initialized benchmark geometry only. No ego/expert/Isaac/teacher/C1/training/flight/generalization/ETH-match/diversity/TM-v2 adoption claim.

Git Traceability: branch `vnext/dev`; source/base reviewed `f4ee54a36427e01bc70408236d17d0415a9caa38`; no reviewer commit; changed repository files none; tests: independent raw physics/count/hash audit and committed-source verification; working tree observed clean; remote push NO; main merge NO; raw/checkpoint integrity unchanged.
