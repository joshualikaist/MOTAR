# results/ prune plan (2026-12-04)

User approval (2026-12-04, verbatim): "results삭제해" after being shown that untracked raw data and checkpoints
(~10 GB) are not in git and would be lost permanently, and choosing "논문 인용 폴더는 남기자".

## Scope
- Target tree: `/home/fair/workspaces/aerial_gym_ws/src/aerial_gym_simulator/results` (main checkout, branch main).
- Delete ONLY files that are (a) untracked by git (`git ls-files results` excluded), (b) not under one of the 18 keep
  directories in `keep_dirs.txt` (every results dir whose name appears in the paper draft
  `docs/paper_draft_camonly_sim2real_2026-11-23.md` @38ab630f or `docs/SIMULATION_EXPERIMENT_MAP.md` @ff0ed1a1),
  (c) single-link regular files (st_nlink == 1; hard-linked files are kept because deleting one link frees nothing).
- Candidate list: `candidates.txt` (35,252 files, 10.25 GB). Manifest with sha256/bytes/mtime/path for every
  candidate: `RESULTS_PRUNE_MANIFEST_2026-12-04.tsv.gz` (committed to MOTAR-vnext under docs/cleanup/ before deletion).
- Not touched: tracked files (2,982, incl. results/MANIFEST.json, summaries), the 20 staged files of the main checkout,
  keep dirs, hard-linked files, symlinks, directories outside results/, the locked .codex_worktrees.
- Path contract note: AGENTS.md lists `results/**` as immutable evidence. Receipts that bind deleted raw files by
  sha256 become unverifiable on this host; the manifest keeps the hashes. This is the user-accepted consequence.

## Exact commands
```bash
cd /home/fair/workspaces/aerial_gym_ws/src/aerial_gym_simulator
P=/home/fair/motar_tmp/results_prune_20261204
git diff --cached --name-only > $P/staged_before.txt; git status --porcelain > $P/status_before.txt; df -B1 / > $P/df_before.txt
# re-verify each candidate right before deletion: still untracked, single-link, regular, sha256 equal to manifest
/home/fair/miniconda3/envs/aerialgym/bin/python $P/prune.py --manifest $P/RESULTS_PRUNE_MANIFEST_2026-12-04.tsv.gz \
   --keep $P/keep_dirs.txt --root . --log $P/deleted.log --execute
find results -type d -empty -delete   # only empty dirs left behind by the prune
git diff --cached --name-only > $P/staged_after.txt; git status --porcelain > $P/status_after.txt; df -B1 / > $P/df_after.txt
cmp $P/staged_before.txt $P/staged_after.txt   # staged set must be identical
git ls-files -d results | wc -l               # must be 0 (no tracked file deleted)
```
`prune.py` refuses (and deletes nothing more) if a file is tracked, under a keep dir, a symlink, has nlink > 1, is
missing, or its sha256 differs from the manifest; it logs each deletion and is resumable (skips already-deleted
paths listed in the log).

## r1 (after independent review PASS_WITH_CHANGES, 2026-12-04)
- Keep list +7: gain_randomization_gr0/gr1/gr1b_v1 (map cites `gain_randomization_gr{0,1,1b}_v1`), tload_v1,
  actionhold_g7_v1, sitl_ref_v1_r2 (source-table / current vnext SITL reference), b1r_classical_baseline_v1 (read by
  cited mechanism/sensor scripts; kept pending the user's call). keep_dirs.txt = 25 dirs (r0 copy kept).
- Manifest r1 = deletable files only: 32,097 files, 5.543 GB (r0 unfiltered kept as manifest_r0_unfiltered.tsv.gz).
- prune.py r1: abort on any refusal, fsync per log line, realpath check, index+HEAD tracked protection.
- Staged-set premise was stale: the main checkout index has no staged files now; the before/after cmp still runs.
- Dry run r1: "would delete 32097 files, 5.543 GB; refused 0" (dryrun_r1.out).
- Empty dirs: only dirs that become empty because of this prune are removed (pre-existing empty dirs and keep dirs untouched).
- Post-check: before/after `find results \( -type f -o -type l \)` listings; removed set must equal the DELETED set.
