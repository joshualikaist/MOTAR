# CLAUDE.md

Claude Code loads this file automatically. The canonical instructions for every coding and research
agent live in [`AGENTS.md`](AGENTS.md) and are imported here, so there is one source of rules:

@AGENTS.md

- 커밋/푸시 전 규칙은 AGENTS.md *Git rules*를 따른다: 승인된 범위의 검증된 작업은 diff를 직접 검토한 뒤 로컬 커밋한다(커밋마다 추가 승인 없음). push와 `main` 병합은 사용자 승인이 필요하다. 공개 브랜치는 `main`, 연구 커밋은 `docs/PROJECT_STATE.md`가 지정한 브랜치(현재 `vnext/dev`).
  Local commits of verified work inside an approved scope need no extra approval; push and any merge into `main`
  do. Publish = `main`; research = the branch `docs/PROJECT_STATE.md` names (now `vnext/dev`).
  `tests/test_branch_policy.py` reads this line together with root `OPERATIONS.md` §0.
- The observation contract that source comments call the "CLAUDE.md observation contract" is in
  `AGENTS.md` under *Research rules*.
- The previous contents of this file, including status notes through 2026-09-11, are in git history:
  `git show 7fb547d:CLAUDE.md`.
