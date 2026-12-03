# CLAUDE.md

Claude Code loads this file automatically. The canonical instructions for every coding and research
agent live in [`AGENTS.md`](AGENTS.md) and are imported here, so there is one source of rules:

@AGENTS.md

- 커밋/푸시 전 사용자가 diff 검토·승인한다. 공개 브랜치는 `main`, 연구 커밋은 `docs/PROJECT_STATE.md`가 지정한 브랜치(현재 `vnext/dev`).
  Commit or push only after the user has reviewed and approved the diff; publish = `main`, research = the branch
  `docs/PROJECT_STATE.md` names (now `vnext/dev`).
  `tests/test_branch_policy.py` reads this line together with root `OPERATIONS.md` §0.
- The observation contract that source comments call the "CLAUDE.md observation contract" is in
  `AGENTS.md` under *Research rules*.
- The previous contents of this file, including status notes through 2026-09-11, are in git history:
  `git show 7fb547d:CLAUDE.md`.
