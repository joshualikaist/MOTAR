# results/ prune — result (2026-12-04)

User approval: "results삭제해" (2026-12-04), keeping folders cited by the paper ("논문 인용 폴더는 남기자").
Plan r1 and independent review (PASS_WITH_CHANGES, all required changes applied): `PLAN.md`.

- Deleted **32,097 untracked single-link files, 5.543 GB** from the main checkout's `results/` (list with sha256, bytes,
  mtime: `RESULTS_PRUNE_MANIFEST_2026-12-04.tsv.gz`; deletion log: `deleted.log.gz`). Refused 0.
- Kept: 25 dirs in `keep_dirs.txt` (paper/map citations, GR-0/1/1b, T-LOAD, G7, SITL reference, B1-R baseline pending
  the user's call), every tracked file (summaries, `MANIFEST.json`), hard-linked files, symlinks, top-level files.
- Post-checks: staged set identical before/after; 0 tracked files deleted; removed set == DELETED set (32,097);
  0 new files; 4,092 directories that the prune emptied were removed, none inside a keep dir; the 2 pre-existing
  empty dirs untouched. Free disk 6.4 GB → 12 GB.
- Consequence (accepted by the user): receipts that bind the deleted raw files by sha256 can no longer be re-verified
  on this host; the manifest keeps their hashes. Historical tools that read these raw paths lose their inputs.
