# Repository cleanup record (2026-12-04)

Approval (user, 2026-12-04): "맨 아래 권고대로 진행. B1-R기준선은 일단 지우지말자" ("Proceed as the recommendations
at the bottom say. Do not delete the B1-R baseline for now"). The plan with exact commands, patches and checks is
outside the repository in `~/motar_tmp/repo_cleanup_20261204/PLAN.md`; the read-only survey behind it is in
`~/motar_tmp/repo_cleanup_survey_20261204/` (`PROPOSAL.md`, `APPENDIX.md`). Nothing under `results/` was moved or
edited; `results/b1r_classical_baseline_v1` and the B1-R evidence stay in place.

## 1. Worktrees and branches removed earlier on 2026-12-04

Source: `~/workspaces/aerial_gym_ws/worktree_preserved_20261204/REMOVAL_SOURCE.md`, written by the session that ran
the removal. After the agent proposed the groups (merged into `main`; contained in `vnext/dev`; unmerged, tag then
remove; two detached worktrees), the user approved (2026-12-04, verbatim):
"어어 정리해. 워크트리부터 정리하자. 논문 인용 폴더는 남기자". Commands, from the main checkout: `git tag -a archive/2026-12-04/<name>` for the four unmerged
branches; the ignored files of each worktree (except `__pycache__`/`*.pyc`), as listed by
`git status --porcelain --ignored`, moved with `mv` into the preserved folder; `git worktree remove` without
`--force`; then `git branch -D` (`camonly/s2b` after `git merge-base --is-ancestor camonly/s2b vnext/dev`).
Branches whose tip is not in GitHub `main` (`origin/main`) keep an annotated archive tag (tag object → commit).

| Worktree (removed) | Branch (deleted) | Tip | Kept as |
| --- | --- | --- | --- |
| `src/MOTAR-camonly` | `camonly/dev` | `335a1fa6` | contained in `origin/main` and `vnext/dev` |
| `src/MOTAR-camonly-s2b` | `camonly/s2b` | `7d3d2817` | contained in `origin/main` and `vnext/dev` |
| `src/MOTAR-camonly-t1` | `camonly/t1` | `4da43ab8` | tag `archive/2026-12-04/camonly-t1` |
| `src/MOTAR-cplanner` | `cplanner/dev` | `2837b184` | tag `archive/2026-12-04/cplanner-dev` |
| `src/MOTAR-gainrand` | `gainrand/dev` | `575b0266` | tag `archive/2026-12-04/gainrand-dev` |
| `src/MOTAR-mt-p1` | `codex/mt-p1` | `42415ff3` | tag `archive/2026-12-04/codex-mt-p1` |
| `~/motar_tmp/vnext_expmem_20261203/wt` | detached at `4474f02f` | | no unique commit |
| `~/motar_tmp/vnext_search_improve_20261203/wt` | detached at `4474f02f` | | no unique commit |

The four locked worktrees (`braking_route_v3`, `route_recovery_forensics`, `two_envelope_recovery_integration`,
`kroc2027-phase2`) were kept: `git worktree remove` refused them (locked "FROZEN 2026-10-31: path-bound evidence").
The ignored files of `braking_route_v3`, `kroc2027-phase2`, `two_envelope_recovery_integration`, already moved in the previous step, were moved back to their original paths by the
next command in the same session (minutes later) and checked: nothing left in the preserved folder under their
names, `git status --porcelain` empty in each. `MOVED.txt` lists all 74 moved entries, `MOVED_kept.txt` the
38 that stay in the preserved folder.

## 2. Old path → preserved path

The untracked and ignored runs and results of the removed worktrees moved to
`~/workspaces/aerial_gym_ws/worktree_preserved_20261204/`. Receipts, WORKLOG entries and evidence still cite the old
absolute paths under `~/workspaces/aerial_gym_ws/src/`; read them through this table. The paths below are relative
to `~/workspaces/aerial_gym_ws/`.

| Old path | Preserved path |
| --- | --- |
| `src/MOTAR-camonly/aerial_gym/rl_training/rl_games/runs` | `worktree_preserved_20261204/MOTAR-camonly/aerial_gym/rl_training/rl_games/runs` |
| `src/MOTAR-camonly/aerial_gym/rl_training/rl_games/train_session_logs` | `worktree_preserved_20261204/MOTAR-camonly/aerial_gym/rl_training/rl_games/train_session_logs` |
| `src/MOTAR-camonly/results/navrl_physical_target_braking_lower1p25_headingrest_seed827` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_physical_target_braking_lower1p25_headingrest_seed827` |
| `src/MOTAR-camonly/results/navrl_physical_target_recovery_v2_gate_lower1p25_seed827` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_physical_target_recovery_v2_gate_lower1p25_seed827` |
| `src/MOTAR-camonly/results/navrl_physical_target_recovery_v2_no_connector_forensics_seed827` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_physical_target_recovery_v2_no_connector_forensics_seed827` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/205bars.log` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/205bars.log` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/checkpoint_snapshot.pth` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/off/205bars.log` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/off/205bars.log` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/off/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/off/checkpoint_snapshot.pth` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/205bars.log` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/205bars.log` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/checkpoint_snapshot.pth` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/205bars.log` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/205bars.log` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/checkpoint_snapshot.pth` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/205bars.log` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/205bars.log` |
| `src/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-camonly/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/checkpoint_snapshot.pth` |
| `src/MOTAR-camonly-s2b/aerial_gym/rl_training/rl_games/runs` | `worktree_preserved_20261204/MOTAR-camonly-s2b/aerial_gym/rl_training/rl_games/runs` |
| `src/MOTAR-camonly-s2b/aerial_gym/rl_training/rl_games/train_session_logs` | `worktree_preserved_20261204/MOTAR-camonly-s2b/aerial_gym/rl_training/rl_games/train_session_logs` |
| `src/MOTAR-camonly-t1/aerial_gym/rl_training/rl_games/train_session_logs` | `worktree_preserved_20261204/MOTAR-camonly-t1/aerial_gym/rl_training/rl_games/train_session_logs` |
| `src/MOTAR-cplanner/aerial_gym/rl_training/rl_games/train_session_logs` | `worktree_preserved_20261204/MOTAR-cplanner/aerial_gym/rl_training/rl_games/train_session_logs` |
| `src/MOTAR-gainrand/aerial_gym/rl_training/rl_games/runs` | `worktree_preserved_20261204/MOTAR-gainrand/aerial_gym/rl_training/rl_games/runs` |
| `src/MOTAR-gainrand/aerial_gym/rl_training/rl_games/train_session_logs` | `worktree_preserved_20261204/MOTAR-gainrand/aerial_gym/rl_training/rl_games/train_session_logs` |
| `src/MOTAR-mt-p1/aerial_gym/rl_training/rl_games/runs` | `worktree_preserved_20261204/MOTAR-mt-p1/aerial_gym/rl_training/rl_games/runs` |
| `src/MOTAR-mt-p1/aerial_gym/rl_training/rl_games/train_session_logs` | `worktree_preserved_20261204/MOTAR-mt-p1/aerial_gym/rl_training/rl_games/train_session_logs` |
| `src/MOTAR-mt-p1/results/mt_p1_precision_v1` | `worktree_preserved_20261204/MOTAR-mt-p1/results/mt_p1_precision_v1` |
| `src/MOTAR-mt-p1/results/navrl_physical_target_braking_lower1p25_headingrest_seed827` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_physical_target_braking_lower1p25_headingrest_seed827` |
| `src/MOTAR-mt-p1/results/navrl_physical_target_recovery_v2_gate_lower1p25_seed827` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_physical_target_recovery_v2_gate_lower1p25_seed827` |
| `src/MOTAR-mt-p1/results/navrl_physical_target_recovery_v2_no_connector_forensics_seed827` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_physical_target_recovery_v2_no_connector_forensics_seed827` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/205bars.log` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/205bars.log` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/fixed2p0/checkpoint_snapshot.pth` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/off/205bars.log` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/off/205bars.log` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/off/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/off/checkpoint_snapshot.pth` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/205bars.log` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/205bars.log` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/riskcap/checkpoint_snapshot.pth` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/205bars.log` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/205bars.log` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/stopcap/checkpoint_snapshot.pth` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/205bars.log` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/205bars.log` |
| `src/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/checkpoint_snapshot.pth` | `worktree_preserved_20261204/MOTAR-mt-p1/results/navrl_v2_ep25000_stopcap_seed49_screen/ttc/checkpoint_snapshot.pth` |
| `src/MOTAR-mt-p1/results/occlusion_pilot_v1` | `worktree_preserved_20261204/MOTAR-mt-p1/results/occlusion_pilot_v1` |

`MOTAR-cplanner` kept only `train_session_logs`. Its source `cplanner/motar/replay.py`, which
`tools/sitl_bridge.py`, `tools/sitl_dev08_attempt.py` and `tools/sitl_s3b_formal.py` read from the removed
worktree, is in the archive tag: `git show archive/2026-12-04/cplanner-dev:cplanner/motar/replay.py`.

## 3. Known effects

- **D9, test skip (recorded, test not repointed).** `tests/test_camera_runtime_cams3w.py` looks for the S2b-FT
  checkpoint at `../MOTAR-camonly/aerial_gym/rl_training/rl_games/runs/ppo_261125_1344_navrl_v2-cams2b-ft-yaw60-camonly-s1/nn/last_gen_ppo_ep_15000_rew_51.018074.pth`
  (line 38). Since the removal, the classes `S2bContractUnchanged` and `S2bRuntimeYaw` skip with "local S2b-FT
  training record not available" (a SKIP, not a failure). The checkpoint is preserved at
  `worktree_preserved_20261204/MOTAR-camonly/aerial_gym/rl_training/rl_games/runs/…`. The test is not changed for
  the retired line; a user decision can repoint it later.
- **Historical runners** that hard-code the removed branches or worktrees (`tools/camref_*`, `tools/cams2b_*`,
  `tools/cams3_train.py`, `tools/camk2*_train.py`, `tools/camdx1_eval_run.py`, `tools/gr_run.py`,
  `tools/boia_shadow.py`, `tools/sitl_*` above) are not edited: their bytes are bound by receipts, and they are
  not to be re-run.
- **D2, publication script.** The cron daily publish was switched off on 2026-12-02 (D-2026-12-02-10).
  `tools/daily_publish.sh` stays as the guarded publication tool for a publication the user asks for; a comment
  header now says the cron mode is retired, that its defaults name the deleted `camonly/s2b`, and that its committed
  3,000 s PUBLIC_CPU timeout is too short for the vNext suite (a publication runs an operator copy with 7,200 s,
  D-2026-12-02-10). Its verdict is in `$MOTAR_PUBLISH_STATE/last.json`: the 2026-12-02 vNext publication of
  `c063d0b0` in `~/motar_tmp/vnext_20261202_claude/publish_state_c063d0b0/`; `origin/main` reached `c445453c` on
  2026-12-03. `~/motar_tmp/daily_publish/last.json` still holds the 2026-12-02 camonly cron result.
- **D6, navrl skill.** `.claude/skills/navrl/` moved to `docs/archive/agents/claude-navrl/` (reversible with
  `git mv`).
- **D3, WORKLOG split (option B).** July to November 2026 of `WORKLOG.md` were frozen byte for byte as
  `docs/worklog/WORKLOG_2026-MM.md`; `WORKLOG.md` keeps a header and December 2026 onward. The pre-split file of
  `01ef03fd` (sha256 `deda43960769d27a5cb2acc44c37107133868de010f5843c0e29dbb8e7176cb5`) is the start of the five frozen files followed by `WORKLOG.md` below its marker
  line. Per-month hashes are in the `WORKLOG.md` header.
- **D10, workspace file.** `~/workspaces/aerial_gym_ws/MOTAR-mt-p1-research.code-workspace` (outside Git) pointed at
  the removed `src/MOTAR-mt-p1` and was deleted (sha256 `9339f5743cfb980515aeba5f179149ba563392cba78f97e7fc4ebca04da25667`).
  Its full content follows; to restore it, remove the two-space indent of each line and end the file with one newline:

  ```
  {
    // Research window for the codex/mt-p1 worktree only (created 2026-10-21, G4-R7).
    // Opening this shows one repository in Source Control. Main-checkout work stays in a
    // separate window opened on src/aerial_gym_simulator. Delete this file to undo.
    "folders": [
      { "path": "src/MOTAR-mt-p1" }
    ],
    "settings": {
      // Do not add the repository of a file opened from elsewhere (e.g. through the two
      // results/ symlinks into the main checkout); scan only this folder.
      "git.autoRepositoryDetection": "subFolders",
      "git.openRepositoryInParentFolders": "never"
    }
  }
  ```
