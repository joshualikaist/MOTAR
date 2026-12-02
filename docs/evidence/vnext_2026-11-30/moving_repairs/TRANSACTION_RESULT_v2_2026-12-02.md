# Transactional target-route CPU result v2

Fixed CPU target-route gate: **PASS**. Fresh independent raw audit: **PASS**.

The committed amendment retains the full original matrix and criteria. Source `f4ee54a36427e01bc70408236d17d0415a9caa38` completes all 14 cells, 448 episodes (224 per density), 600 steps each. Maximum position-derived vector acceleration is 0.8571752094520654 m/s² and velocity-heading rate is 40.58962223387611 degrees/s. Contact, unsafe static/dynamic sweeps, stationary and endpoint-slow counts are all zero. Kernel crash counts remain 0→0.

The independent reviewer recomputed 268800 point/static/joint-moving checks, 537600 individual moving sweeps and 268352 acceleration/heading samples. Static accept/reject controls are 56/56, moving controls 14/14. All 32 source/plan bindings match the committed source. There are 4168 steps below 0.3 m/s; necessity is NOT_CLASSIFIED. Raw NPZ launch hashes are NOT_RECORDED; retained digests are explicitly post-execution/review hashes.

Read [machine result](TRANSACTION_RESULT_v2_2026-12-02.json), [independent review](REVIEW_transaction_results_r0.md) and [raw bindings](TRANSACTION_RAW_BINDINGS_v2_2026-12-02.json). Original v1 FAIL/INCOMPLETE and development failures remain unchanged and excluded.

This qualifies only the fixed CPU target route under initialized full benchmark geometry. It does not qualify the ego controller, expert, Isaac integration, C1′, learning, generalization or flight. Teacher remains NOT_QUALIFIED; C1′ NOT_READY/NOT_RUN.

Git Traceability: branch `vnext/dev`; measured source above; result commit recorded in Git history; new reports and appended indexes only; independent physics/hash/count controls PASS; no remote push/main merge; raw/checkpoints unchanged.
