# Confirmed-target trailing approach: CPU DEV

The matched exploratory eight-episode test changes from 1 success / 1 contact / 6 timeouts to 4 successes / 0 contacts / 4 timeouts. Both full-horizon runs use seed106,20bars,60s, the same target-motion/full moving geometry lineage, observed-map R6 and all original success/safety thresholds. This is not teacher qualification or a statistical improvement claim.

Read [machine record](TRAILING_DEV_2026-12-02.json), [independent raw audit](REVIEW_trailing_DEV_r0.md), [source review](REVIEW_trailing_source_r0.md) and [external byte bindings](TRAILING_DEV_BINDINGS_2026-12-02.json). The raw auditor verifies 1899 checks plus seven hold controls and independently confirms all four successful 1s holds. Acquisition is still 5/8: env0/2/4 never detect; env6 is acquired but times out. The original negative teacher64 remains unchanged and NOT_QUALIFIED.

Root's five saved-input replays reproduce F output exactly. Three blocked samples remain blocked with the target constraint disabled or target-velocity candidates added: the shared in-flight prefix violates unknown clearance; no sampled occupied HARD violation is present. This mechanism was not independently recomputed by the reviewers. Adding late velocity candidates was rejected as a remedy. All 52 fields of the first511 rows match the snapshot replay.

The integrated teacher adds bounded tangential motion toward the moving target's trailing side while keeping the existing OBSERVE standoff; in FINAL it uses the old hold law once rear alignment is sufficient. The private latch keeps the hold radius. GT remains confined to confirmed OBSERVE/FINAL, stationary/unconfirmed modes keep the exact fallback, and student observations/LocalMotionA/R6 thresholds are unchanged. TeacherConfig.trailing_approach=False retains radial-only replay. Orbit side selection and switching still require broader validation.

The external prototype is runner-bound, not the integrated canonical source. The integrated source has35 focused tests PASS plus fresh source review9 controls PASS; its canonical closed-loop replay is NOT_RUN at this commit. The latch-radius guard does not affect the330 latched prototype rows (all alignments>=.5), but this does not substitute for a new-source replay.

P2: integer episode_s makes historical t_end metadata truncate fractions. Trace event-step times are authoritative; old bytes stay unchanged. The successor reporting fix and new canonical replay are separate work. No GPU, training, main merge or push occurred.

Git Traceability: vnext/dev; measured base868237085ede8f38aa2197303509e92260e542f5; successor source commit inGit history; planner_a.py, imitation/teacher.py, new regression and evidence/index/log; focused35PASS, independent9sourcecontrols and1899+7rawchecksPASS; full PUBLIC_CPU NOT_RUN; raw/checkpoints unchanged.
