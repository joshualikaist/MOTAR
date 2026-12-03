## 2026-10-14 — KROC2027 P1(v2) 구현 시작: worktree `kroc2027-phase1` (GPU·PPO·push·merge 없음)

사용자 승인(2026-10-14, P1(v2): P1a + B1 코드 기본 OFF, AGENTS.md 한시 예외, 범위 내 local commit)에 따른 작업이다.
worktree `/home/fair/workspaces/aerial_gym_ws/.codex_worktrees/kroc2027-phase1`, 기준 `e55d57c`. main 작업 트리의
미커밋 변경(`.gitignore`, `WORKLOG.md`, `presentations/README.md`, `presentations/professor_2026-10-01/`,
`tests/test_professor_presentation.py`)은 건드리지 않는다. import 경로 확인: worktree 밖에서 `PYTHONPATH` 없이 실행하면
`aerial_gym`이 main checkout으로 해석되고(editable finder), `PYTHONPATH=<worktree>`이면 worktree로 해석된다.

- commit 1 — `AGENTS.md`에 "Temporary exception: KROC2027 Phase 1" 하위절, `docs/OPERATIONS.md`에 안내 1줄.
  CPU: `test_canonical_docs` 25/25, `test_branch_policy` 4/4, `tools/check_public_docs.py` PASS.
- commit 2 — 평가 core `motar_eval/`: `contracts`(G1 생성기 상태 상대 1e-4, G2 write-back ulp 공식 k=2:
  속도 +5.39e-5 m/s, 가속 +1.08e-3 m/s², 위치 5.39e-6 m, 선회 0.20 m/s 이상에서만), `geometry`(3D slab LOS, 수평
  yaw-only 카메라 frustum, 정확한 선분-사각형 거리), `initial_view`(A 초기조건: 10 m·같은 고도·LOS, 수락은 arm과 무관,
  yaw 0/180°), `events`(측정·track·GT 기하 분리, 미획득은 None, 열린 loss는 censored), `scene_record`(episode key·
  hash, replay 없음). Tests `test_kroc2027_core.py`, `test_kroc2027_geometry.py`: CPU 46/46 OK. 실제 float32 limiter로
  만든 무결함 운동(32–40 m)에서 G1·G2 위반 0이고, v1 절대 허용오차는 같은 운동에서 위반을 보고함(회귀로 고정).
- commit 3 — 통합: `motar_eval/protocol.py`(cells·quota join·seed 수준 paired t·Holm·판정 라벨·B arm 규칙·B gate·
  pilot, BCa/sign-flip은 `tools/target_motion_replication.py` 무수정 재사용), `docs/plans/kroc2027_protocol_v1.json`
  (DRAFT; launcher·player·helper SHA-256 고정), `docs/plans/kroc2027_pilot_v1.json`(RAW_MANIFEST로 112개 result.json
  해시 검증 후 재집계; E0 13.79 / E1 10.21 / E2 6.03 / H 7.84 % never-acquired), `tools/kroc2027_eval.py`
  (pilot·plan·validate·run·analyse; run은 승인 commit·prereg·GPU·import 원점 확인 전 거부, dry-run은 실행 안 함),
  `aerial_gym/task/navrl_task/kroc_eval_adapter.py`(A 초기조건 bridge + recorder, 기본 OFF), `navrl_task.py` +40/−1
  (guard된 hook 7개와 A 분기). `navrl_perception.py`는 수정 불필요(`perception.tracker.active` 직접 읽음).
  CPU: `test_kroc2027_*` 82개 OK(1 skip: raw cell은 git-ignore라 worktree에 없음), `validate`는 worktree에 checkpoint가
  없다는 1건 외 PASS(E2 CPU 감사 PASS, import 원점 worktree 안). PUBLIC_CPU 전체: 2165개 중 실패 2·오류 2 —
  3건은 worktree에 없는 git-ignore 결과 파일 때문(main checkout에서 같은 테스트 9/9 OK), 1건은 실제 충돌:
  `test_target_motion_replication...test_source_gate_allows_only_the_ledger_and_its_hook`가 replication 기준선 대비
  `aerial_gym/` 변경을 ledger hook만 허용(navrl_task.py (16,0) 고정). 승인 범위 밖 파일이라 수정하지 않고 보고 대상.
- commit 4 — recorder 관측 계수를 task의 first-acquisition 규약(행동을 낳은 관측만 1-based로 계수)과 맞춤:
  `after_perception`은 캐시만, 새 hook `before_action`이 계수(guard된 hook 8개). episode마다 task의
  `_fa_ep_first_fused/_camera`를 함께 기록하고 CLI 셀 검사가 불일치를 문제로 보고(canary에서 episode 단위 교차검증).
  A sampler의 LOS를 후보 16개 단위로 나눠 GPU 메모리 상한을 둠(결과·난수 소비 불변, chunk 1/7/16/64 동일 테스트).
  CPU: `test_kroc2027_*` 85개 OK(1 skip).
- commit 5 — B1(기본 OFF, 승인 범위 P3-impl을 A 전에 구현): `motar_eval/search_supervisor.py`(1.0 s 무측정이면 초기 탐색
  최대 10.5 s, track 만료 시 재탐색 최대 4.5 s, episode 누적 15 s, 탐색 중 XY 0·yaw ±0.6 rad/s, LiDAR 여유 ≤ hard margin
  또는 무효면 정지, 획득한 step부터 policy 복귀, 방향은 (env, episode) 홀짝 — GT 입력 없음), adapter glue와 navrl_task.py
  guard hook 2개(`NAVRL_KROC2027_SEARCH=b1`일 때만), recorder의 episode별 탐색 기록·불변식(탐색 중 수평 명령 0,
  yaw ≤ 0.6 rad/s). CLI: canary에 B1 무결성 subrun 2개(hidden static, 115/205 bars; 결과는 미사용, `b1_ready`),
  `b-gate`(A 분석 + 남은 GPU 시간 → 5개 기준과 밀도 규칙), `run --stage b_main`(GO·B prereg·승인 전 거부).
  A와 B가 같은 source SHA를 쓰도록 B 실행 코드를 지금 넣음. CPU: `test_kroc2027_*` 101 tests in 2.455s OK(1 skip).
- commit 6 — 사전등록 `docs/plans/prereg_kroc2027_A_v1.md` 작성·commit(이후 byte 불변, 변경은 날짜 붙은 amendment),
  `kroc2027_protocol_v1.json` status를 FROZEN으로 바꾼 뒤 SHA-256 `ad706d71…`를 prereg에 기록, pilot `6d463c17…`.
  prereg §12에 계획 문구에 없던 구현 결정 7개를 명시. 새 테스트가 prereg의 해시 인용과 pilot 표 수치를 JSON과 대조.
  CPU: `test_kroc2027_*` 104개 OK(1 skip). PUBLIC_CPU 2223개: 실패 2·오류 2 — 이전과 동일한 4건(worktree에 없는
  git-ignore 결과 파일 3건 + replication source-gate 1건), KROC 작업으로 새로 생긴 실패 없음. `check_public_docs` PASS.
  다음: 사용자에게 P1a 완료 보고, canary GPU 승인 요청(GPU·push·merge 미실행). `PPO_TRAINING_STARTED = false`.
- commit 7 — 사전등록 §5와 코드 일치화(실험 전 수정): canary의 recorder 셀에 `NAVRL_KROC2027_ON_VIOLATION=record`를 설정해
  이동 모델의 gate 위반이 셀을 중단시키지 않고 기록되게 함(선택 규칙이 모델을 기각할 수 있도록). main/B 셀은 기본값
  `stop` 유지. prereg·protocol 변경 없음. CPU: `test_kroc2027_*` OK.
- commit 8 — (2026-10-15, 사용자 명시 승인 "결정 1": 예외 범위 밖 파일) `tests/test_target_motion_replication.py`의
  source-gate 테스트가 작업 트리 대신 replication 실행 commit(`RAW_MANIFEST.json`의 `source_commit` =
  `b1c0bc6`)을 기준선과 비교하도록 고정. 보호하는 사실(replication 코드는 ledger와 hook만 다름)은 그대로이고,
  인용된 `tools/target_motion_replication.py`는 수정하지 않음. CPU: 해당 파일 15/15 OK.

## 2026-10-15 — KROC2027 merge, canary KROC27-A-C01, amendment 1 (A static-only)

- `kroc2027-phase1`를 main에 fast-forward merge(`06427e4`, 사용자 승인). 사용자 미커밋 변경은 stash 후 canary 종료 뒤
  복원(WORKLOG 충돌은 양쪽 항목을 날짜순으로 보존). main PUBLIC_CPU: 사용자 미추적 `test_professor_presentation` 1건 외 통과.
- Canary KROC27-A-C01(RTX 3070, 0.68 h, 29 subrun 모두 exit 0, `results/kroc2027_A_canary_v1/`): OFF 경로가 replication
  셀을 byte 재현(`rows_sha256` `0a1bf878…`), recorder on/off 결과·digest·ledger·관측 1,024개 동일, recorder–task 첫 획득
  불일치 0, 정지 표적 gate PASS, B1 무결성 PASS(탐색 1,790 episode, 불변식 위반 0). 결과 수치(capture 등)는 미사용.
- 가설 기각 성격의 발견: E2·E1 모두 160 bars에서만 swept clearance 실패(A3·A4 공통, episode의 2–4 %, footprint 도달
  5–32건/셀, 11–57개 장면). bounded executor fallback이 이미 위험한 step을 실행하는 것으로 보임. 사전등록 규칙상 이동
  모델 없음 → A3/A4 미실행, H-A2 `NOT_TESTED`.
- 보고서는 CLI 결함으로 `CANARY_FAIL`(충돌 위반을 계측 실패로도 집계). 수정: 충돌·벽 검사는 motion gate에만 속함.
  같은 데이터에 수정 규칙을 메모리에서 적용하면 `CANARY_PASS`. `motar_eval.protocol.analyse_a_static` 추가(A1−A2 단일
  검정). Amendment `docs/plans/prereg_kroc2027_A_v1_amendment_2026-10-15.md`. CPU: `test_kroc2027_*` 105개 OK.
- 다음: 이 commit에서 canary 재실행 → A static 본 실행(56셀, 예상 ~4.6 h) → 분석.
- 추가: canary 출력 폴더는 `results/**` 불변 규칙 때문에 덮어쓸 수 없어 `--canary-root` 옵션 추가(기본값은 protocol 경로).
  재실행은 `results/kroc2027_A_canary_v1_rerun1/`에 쓰고 본 실행·분석은 같은 폴더를 읽음. Amendment가 말한 "이 파일을
  추가한 commit"이 아니라 경로 옵션만 다른 다음 commit에서 재실행함(코드 동작 차이는 출력 경로뿐). CPU: KROC 테스트 OK.

## 2026-10-15 — KROC2027 canary 재실행 PASS, Experiment A static 본 실행(KROC27-A-M01) 완료: H-A SUPPORTED

- Canary 재실행(`bbf530b`, 0.66 h, `results/kroc2027_A_canary_v1_rerun1/`): `CANARY_PASS`, 무결성 전부 통과, E1·E2는 160 bars
  swept clearance에서 다시 탈락(결정론적 재현) → 이동 모델 없음, H-A2 `NOT_TESTED`(amendment 1).
- 본 실행(`bbf530b`, 56셀 = A1/A2 × 70/115/160/205 bars × seed 4201–4207, env당 16, 2.43 h, `results/kroc2027_A_v1/`):
  모든 셀 receipt OK·ledger COMPLETE·recorder 검사 통과, 분석 integrity 문제 0건.

| 지표(seed 평균, 밀도 동일가중) | A1 visible | A2 hidden |
|---|---|---|
| capture | 98.16 % | 95.31 % |
| crash | 1.84 % | 4.36 % |
| timeout | 0.00 % | 0.33 % |
| never acquired | 0.00 % | 2.84 % |
| never acquired ∧ 실패 | 0.00 % | 2.78 % |

- 확증(amendment 1): A1 − A2 capture = **+2.84 pp**(seed별 2.50–3.39), paired t 95 % CI [2.56, 3.12], t = 24.8, p = 2.9e-7,
  7/7 seed 같은 방향 → **SUPPORTED**. 실용 기준 3 pp는 CI 하한 미달이라 `PRACTICALLY_SUPPORTED` 아님(1 pp는 통과, 5 pp 미달).
  민감도: BCa95 [2.67, 3.09], exact sign-flip p = 0.0156(최소값).
- 해석 한계: hidden = FOV 밖(가림 아님), yaw 조작은 초기 heading도 바꿈, 표적은 정지, 10 m 시작. capture 차이(2.84 pp)와
  ever-acquired 차이(2.84 pp)가 같고 미획득 episode는 거의 모두 실패 → 손실은 획득 실패로 설명됨(인과 매개 주장은 아님).
- B gate 입력: 선택 arm A2(static), 미획득 실패 비율 59.3 %(>50 %), capture·ever-acquired 차이 양수. 남은 조건은 B
  사전등록 commit과 B 실행 승인. GPU 사용 누계 약 3.8 h(30 h 중).

## 2026-10-15 — 정정: Experiment A 결과 표기와 해석 (위 항목은 그대로 두고 정정만 추가, 독립 검토 반영)

- **A2 capture는 95.32 %**(seed 수준 평균·pooled 모두 95.3177 %). 위 항목의 95.31 %는 반올림한 값끼리 뺀 오기.
  A1은 98.16 %(98.1585 %), 차이 +2.84 pp는 변경 없음.
- **판정 구분.** H-A는 `SUPPORTED`(사전등록 통계 기준 충족). 실용 기준 3 pp는 **입증되지 않음**(95 % CI 하한 2.56 pp).
  "3 pp 효과가 있다"고 쓰지 않는다.
- **획득 여부 × 결과 교차표**(56셀 quota episode 전체, 셀당 2,048, arm당 57,344; 비율은 arm 전체 대비):

| arm | 획득 | capture | crash | timeout |
|---|---|---|---|---|
| A1 | 예 | 56,288 (98.16 %) | 1,056 (1.84 %) | 0 |
| A1 | 아니오 | 0 | 0 | 0 |
| A2 | 예 | 54,625 (95.26 %) | 1,081 (1.89 %) | 11 (0.02 %) |
| A2 | 아니오 | 34 (0.06 %) | 1,417 (2.47 %) | 176 (0.31 %) |

- **인과 해석 정정.** 위 항목의 "손실은 획득 실패로 설명됨"은 철회한다. 관찰된 사실은 A2의 추가 실패가 미획득 episode에
  몰려 있다는 연관뿐이다. 미획득 crash(2.47 %)는 crash가 획득 기회를 먼저 끝낸 경우를 포함할 수 있고(검열), hidden 시작은
  초기 heading·장애물 시야도 바꾸므로, 획득 실패가 crash를 일으켰다고 말할 수 없다. 획득한 episode의 crash율은 A1 1.84 %,
  A2 1.89 %로 비슷하다. 미획득인데 capture된 34건은 탐지 없이 경로상 포획된 경우로 기록만 한다.
- 보존: 원본 raw(`results/kroc2027_A_v1/`), 실패 판정 canary(`results/kroc2027_A_canary_v1/`), 재실행 canary
  (`results/kroc2027_A_canary_v1_rerun1/`), source `bbf530b`, protocol `ad706d71…`은 수정·이동하지 않음.
- 재현: 교차표는 `motar_eval.protocol.quota_rows` + `join_episode_records`로 56셀을 다시 읽어 계산(코드 변경 없음).

## 2026-10-15 — KROC2027 commit 3: E1/E2 충돌 반례 violation packet (recorder 전용, 기본 OFF)

- `NAVRL_KROC2027_PACKETS=1`일 때만, recorder가 이전 step 끝의 executor 입력(위치·속도·기준 속도·waypoint·회피 부호)을
  snapshot하고, swept clearance/벽 위반 step마다(셀당 최대 200개) `kroc2027_violations.jsonl`에 기록: 이전·이후 상태,
  task 자신의 `_tm_last_step_feasible`, 결정론적 replay(`bounded_drone_target_step`, certificate 포함)와 실행 step 일치
  여부, 후보 전체의 첫 step 안전 여부 개수, 3 m 이내 bar(중심·half extent), 최근 위치 20개. H/E1/E2와 `navrl_task.py`는
  수정하지 않음. CLI `run --stage packets`(KROC27-MT-P01: A3/A4 × E1/E2, 160 bars, seed 4190, env당 4)와 요약.
  CPU: KROC 테스트 119개 OK(실제 함정 상황에서 flag False·안전 후보 0·replay 일치 확인).

## 2026-10-16 — KROC2027 Experiment B(KROC27-B-M01) 완료: H-B `INCONCLUSIVE`, B1 채택 안 함

- 승인·연결: 사용자 승인(2026-10-15, "1234 다 진행")으로 `2f8e698`에서 실행(phase2 worktree, `PYTHONPATH`=worktree,
  launcher 디렉터리 기준 import origin 검사 통과). B 사전등록 `docs/plans/prereg_kroc2027_B_v1.md`(SHA-256 `3fe1c03a…`,
  commit `726b14d`), A 분석 `1d79b21f…`. 셀마다 HEAD·tracked tree·gate 연결·RTX 3070 재확인.
- Smoke KROC27-B-S01(B1만, seed 4300, 115·205 bars, env당 4): `SMOKE_PASS`. 탐색 episode 790 + 1,122, B1 task-path
  불변식(trigger·feedback·suppression·return) 위반 0. 결과 수치는 사용하지 않음.
- Gate: `GO`(기준 1–5 모두 true, 선택 arm A2 static, 미획득 실패 비율 59.3 %, 남은 GPU 26.08 h).
- 본 실행: 56셀 = B0/B1 × 70/115/160/205 bars × seed 4301–4307, env당 16, timeout 600. 2026-10-15 21:21 – 10-16 01:11
  KST, receipt `duration_s` 합 B0 1.69 h + B1 2.14 h = 3.83 h(예상 4.2 h, 상한 5.0 h). 모든 셀 receipt OK·raw SHA-256
  재계산 일치·계약 일치·recorder 검사 통과, `integrity_problems` 0.

| 지표(seed 평균, 밀도 동일가중) | B0 Policy F | B1 + supervisor |
|---|---|---|
| capture | 95.58 % | 95.79 % |
| crash | 4.10 % | 3.97 % |
| timeout | 0.32 % | 0.24 % |
| never acquired | 2.74 % | 2.67 % |
| never acquired ∧ 실패 | 2.69 % | 2.64 % |

- 주 검정: B1 − B0 capture = **+0.21 pp**, paired t 95 % CI [−0.09, +0.50], p = 0.134, seed별 +0.85, −0.04, −0.05, +0.16,
  +0.21, 0.00, +0.32 pp → **`INCONCLUSIVE`**. 민감도: BCa95 [+0.05, +0.53], exact sign-flip p = 0.125. CI 상한 0.50 pp가
  실용 기준 1 pp보다 작으므로 1 pp 이상의 효과는 이 구간과 맞지 않는다(0.5/1/2/3 pp 모두 미입증).
- 안전: crash −0.13 pp [−0.41, +0.15], timeout −0.08 pp [−0.14, −0.01]. 비열등 margin 0.5 pp 충족, 더 엄격한 0 pp 기준은
  crash 상한 +0.15 pp로 미충족. 채택에는 capture `SUPPORTED`가 필요하므로 **B1은 채택하지 않음**.
- 탐색적 관찰: B1은 기록된 B1 episode의 97.9 %(81,054/82,792, quota 밖 포함)에서 탐색을 썼지만 never acquired는
  2.74 → 2.67 %로 거의 그대로다. A2의 hidden 시작 결손(2.84 pp)은 이 wrapper로 거의 회복되지 않았다(인과 주장 아님).
  정지 표적·FOV 밖 시작·시뮬레이션에 한정.
- 미계산(사전등록 §4 secondary): 첫 획득 지연, 회복 비율, 탐색 사용량 세부, 종료 시 탐색 활성 crash/timeout —
  `analyse-b`가 아직 쓰지 않으므로 `NOT_RECORDED`. 다음 CPU 작업으로 recorder 파일에서 계산.
- 기록: `results/kroc2027_B_v1/{analysis.json,b_gate.json,smoke/smoke_report.json,RAW_MANIFEST.json}`. RAW_MANIFEST가
  raw 409개 파일(56셀 + smoke 2셀)의 SHA-256을 묶음. raw 셀은 git 무시(디스크에만), 압축 사본 `../kroc2027_raw_backup/`.
  GPU 사용 누계 약 7.75 h / 30 h. 새 PPO·push 없음. `PPO_TRAINING_STARTED = false`.
- 다음: secondary 지표 계산, 논문에는 H-A(`SUPPORTED`, 3 pp 미입증)와 H-B(`INCONCLUSIVE`, B1 미채택)를 함께 보고.

## 2026-10-16 — KROC2027 E1/E2 160-bar 충돌 반례의 원인: TF32 matmul로 계산된 `torch.cdist` (H-MT1 기각)

- Packet run KROC27-MT-P01(`2f8e698`, A3/A4 × E1/E2, 160 bars, seed 4190, env당 4, receipt 합 0.10 h,
  `results/kroc2027_moving_target_packets_v1/`): 위반 step packet 606개(셀별 66/140/200/200, 상한 200이라 A4 두 셀은 잘림).
- 관찰: 606개 모두 시작 위치가 이미 bar 중심 0.77 m 안이었는데, task 자신의 `_tm_last_step_feasible`은 604/606 True였다.
  첫 위반 직전 위치 이력은 0.77 m 밖에서 bar 안으로 곧게 들어간다. executor가 그 bar를 보지 못한 모양이다.
- **가설 H-MT1 기각**(위반 = fallback 실행, flag False 예측): flag False 2/606.
- **가설 "GPU 전용 cdist 오차(비연속 slice)" 기각**: TF32를 끈 CUDA replay가 CPU와 같다(첫 step 안전 0/606, 불일치 0).
- 원인: rl_games `Runner.__init__`(`rl_games/torch_runner.py`, SHA-256 `b5229684…`)가 프로세스 전체에 `allow_tf32 = True`,
  `set_float32_matmul_precision('high')`를 건다. `torch.cdist`는 한쪽이 25점을 넘으면 ‖x‖²+‖y‖²−2x·y를 matmul로 계산한다.
  RTX 3070·torch 2.4.1+cu121에서는 batch ≥ 2이고 bar 수가 4의 배수일 때 TF32 kernel이 선택되어 거리 오차가 약 2 m에
  이른다(좌표 0–40 m). 70/115/205는 4의 배수가 아니어서 fp32 kernel(오차 ≤ 1.3 cm)이 쓰인다 → 160 bars에서만 나온
  반례와 맞는다.
- 재현(`tools/kroc2027_packet_replay.py` → `tf32_replay.json`):

| packet 606개 replay | 첫 step 안전 | 실행 step과 같음 | task flag와 같음 |
|---|---|---|---|
| CPU fp32 | 0 | 62 | 2 |
| CUDA TF32 off (batch 1·2) | 0 | 62 | 2 |
| CUDA TF32 on, batch 1 | 0 | 62 | 2 |
| CUDA TF32 on, batch 2 | 604 | 598 | 606 |

  cdist 최대 오차(73 후보, batch 128, TF32 on): 70 bars 0.0125 m, 115 bars 0.003 m, 160 bars 1.89 m, 205 bars 0.0067 m.
  72/116/156/164 bars는 1.9–2.1 m. spawn 규칙(1점)은 TF32에서도 ≤ 1 mm. recorder의 in-sim replay가 41–63 %만 일치한
  것도 같은 이유다(위반 env가 1개면 fp32, 2개 이상이면 TF32). 실행 step과 다른 8/606의 원인은 확인하지 못했다
  (packet에 3 m 밖 bar 없음).
- 영향:
  - **Experiment A/B는 영향 없음.** 정지 표적이라 executor가 돌지 않고, spawn 규칙은 1점 질의다. 실측 표적 최소
    장애물 clearance가 A1/A2/B0/B1 전 episode에서 ≥ 0.724 m이고, 3 action 이내 crash는 0이다.
  - E1/E2 bounded executor의 bar 검사(`target_motion.py` `bounded_drone_target_step`)는 GPU 평가에서 bar 수가 4의
    배수면 믿을 수 없다. 같은 cdist가 `target_motion.py` 721, `navrl_task.py` 2726·4776·4790에도 있다. 과거 이동 표적
    결과 중 4의 배수 밀도 셀은 감사가 필요하다(이번에는 재해석·수정하지 않음).
  - 정책 신경망도 TF32로 돌지만 학습도 같은 Runner였으므로 평가 계약 변화는 아니다.
- 바꾸지 않은 것: H, E1, E2, `navrl_task.py`, `target_motion.py`, 과거 결과. GPU는 replay 텐서 계산에 몇 초만 썼고
  시뮬레이터는 돌리지 않았다. `docs/plans/kroc2027_moving_target_cause_plan.md` §6에 같은 결과를 덧붙였다.
- 새 파일: `tools/kroc2027_packet_replay.py`(읽기 전용 진단), `results/kroc2027_moving_target_packets_v1/{packets_report.json,
  tf32_replay.json,RAW_MANIFEST.json}`(raw 34개 파일 SHA-256; raw 셀은 git 무시). PUBLIC_CPU 2,243개 중 실패 1:
  사용자의 미추적 `tests/test_professor_presentation.py`가 KROC 병합 전 `navrl_task.py`(b1c0bc6) hash를 고정해서다.
  추적 중인 테스트는 모두 통과했다.
- 다음(각각 별도 승인): (1) TF32를 끄고 같은 4셀을 재실행해 원인 확인(약 0.15 GPU h). (2) 거리를 차의 norm으로 직접 계산하는
  E1/E2 변형을 새 이름으로 만들고, amendment 2와 4밀도 canary로 H-A2 복원(계획 §5 E3보다 작음). (3) 과거 4의 배수 밀도
  이동 표적 셀 감사.

## 2026-10-16 — KROC2027 B secondary 분석 명령 추가(`analyse-b-secondary`, CPU)

- 사전등록 B §4 secondary(획득률·획득 episode의 첫 획득 지연, 회복 비율, B1 탐색 사용량, 종료 시 탐색 활성 crash/timeout)를
  `motar_eval.protocol.b_secondary_cell`·`analyse_b_secondary`와 CLI `analyse-b-secondary`로 계산. 확증 결과
  `analysis.json`은 건드리지 않고 `analysis_secondary.json`에 따로 씀. 모든 셀에 `check_cell` 무결성 검사를 다시 적용하고,
  확증 분석 SHA-256·source commit·tracked tree 상태를 기록. 값이 없거나(None) 탐색 필드가 일부 episode에만 있으면 실패.
- 파일: `motar_eval/protocol.py`, `tools/kroc2027_eval.py`, `tests/test_kroc2027_protocol.py`. CPU: `test_kroc2027_*` 121개 OK.
- 추가: B1 탐색이 시간 한도에 닿은 episode 비율(`search_limit_reached`)을 secondary에 포함(같은 파일들). CPU: 121개 OK.

## 2026-10-16 — KROC2027 B secondary 결과: B1은 첫 획득을 평균 4.19 s 늦춤 (기술 통계, 확증 아님)

- `analyse-b-secondary`(`29ba693`, phase2 worktree에서 실행: recorder import origin 검사가 실행 tree 기준이기 때문.
  main에서 돌리면 셀마다 origin 불일치 2건이 나옴) → `results/kroc2027_B_v1/analysis_secondary.json`. 무결성 문제 0, tracked
  tree clean, 확증 `analysis.json` SHA-256 `2754fbfc…` 연결. 이 파일은 git으로 직접 추적(RAW_MANIFEST는 `e2f9fe8` 시점의 raw만
  묶고 다시 만들지 않음).

| 지표(seed 평균, 밀도 동일가중, quota episode) | B0 | B1 | B1 − B0 (paired t 95 % CI) |
|---|---|---|---|
| 획득(ever fused) | 97.26 % | 97.33 % | +0.07 pp [−0.06, +0.20] |
| 첫 획득 지연(획득 episode) | 2.30 s | 6.50 s | +4.19 s [+4.13, +4.25] |

- 회복 비율(탐색적): capture 이득 0.21 pp / A hidden 결손 2.84 pp = 7.3 %.
- B1 탐색 사용: quota episode의 97.97 %에서 탐색, episode당 평균 47.4 step(4.7 s), 시간 한도 도달 20.41 %, 억제 2.79
  step/episode, 재탐색 0, 탐색 중 종료한 crash 1.22 %(episode 대비; B1 crash 3.97 %의 약 3분의 1), 탐색 중 timeout 0.
- 해석(탐색적, 검정 안 함): Policy F 단독(B0)은 hidden 시작에서도 평균 2.30 s에 획득한다. 즉 정책이 스스로 빠르게 돌아본다.
  B1은 1.0 s에 끼어들어 수평을 멈추고 0.6 rad/s로 돌기 때문에 획득이 늦어지고, 20 %는 10.5 s 한도까지 찾지 못했다.
  plan v2의 고정 파라미터는 정책이 스스로 찾지 않는다고 가정했는데, 이 정책에는 맞지 않았다. "탐색 방향이 정책의 회전과
  반대여서 먼 쪽으로 돈다"는 설명은 가설이며 검정하지 않았다. 사후 파라미터 조정은 새 사전등록 없이 하지 않는다.
- 다음: 논문에는 B를 `INCONCLUSIVE` + 위 기술 통계(첫 획득 지연 증가)로 보고. B1 재설계는 범위 밖(별도 결정).

## 2026-10-16 — MT-P1 opt-in direct target distances and CPU audit

User authorized MT-P1 implementation and CPU verification only. Work is isolated in `../MOTAR-mt-p1` on `codex/mt-p1`, based on `cb644bbe46456b1900020177617a13040a3f1552`. No GPU evaluation, PPO training, Recovery implementation, commit, merge or push was performed. The original main worktree, its three WIP files and stash remain unchanged.

Changed files: `aerial_gym/task/navrl_task/target_motion.py`, `aerial_gym/config/task_config/navrl_task_config.py`, `aerial_gym/task/navrl_task/navrl_task.py`, `aerial_gym/task/navrl_task/kroc_eval_adapter.py`; new `tools/kroc2027_motion_verify.py`, four `tests/test_kroc2027_motion_{precision,packets,task_contract,verify}.py` files, `docs/plans/mt_p1_precision_v1.{md,json}`, `docs/plans/mt_p1_cpu_validation_v1.json` and `docs/plans/mt_p1_asset_preflight_v1.json`; this append-only WORKLOG entry.

`NAVRL_TARGET_DISTANCE_BACKEND` defaults to `legacy_cdist`. `direct_l2_v1` is a separately named bounded E1/E2-only evaluation lineage: subtract coordinates before taking a norm; process-wide TF32/matmul precision, candidate set/ranking, bounds, fallback, actor 898-D input, rewards, controller and checkpoint bytes are unchanged. Physical/AABB and historical/static direct opt-ins fail closed. Pre-key checkpoints are explicitly assumed legacy, never attested as having trained with direct distances. New identities are `E1_direct_l2_v1` and `E2_direct_l2_v1`, model `bounded_planar_drone_v1_rollout_direct_l2_v1`.

Opt-in `NAVRL_KROC2027_PACKET_SCHEMA=full_v2` under the existing packet switch captures the actual complete executor batch at the call boundary, original obstacle order/slots, turn signs, tensor shape/stride/storage offset/dtype/device, actual runner precision flags and outputs/selected certificate. Content-addressed bundles are shared by row references. The recorder does not rerun a reduced-batch executor. Stale/incomplete capture is refused. G1/G2-only failures keep a complete batch context without inventing row-level blame; matching nonfinite outputs remain recordable. Legacy packet mode remains the default.

CPU evidence: `docs/plans/mt_p1_cpu_validation_v1.json` (generated by `tools/kroc2027_motion_verify.py --device cpu --suite all`, with the immutable packet directory in the primary worktree).

| bars | CPU environment-steps | violations (all checked gates) | min swept surface clearance (m) |
| ---: | ---: | ---: | ---: |

| 0 | 160 | 0 | no obstacles |

| 40 | 160 | 0 | 0.411621129944923 |

| 70 | 160 | 0 | 0.411621129944923 |

| 80 | 160 | 0 | 0.411621129944923 |

| 115 | 160 | 0 | 0.411621129944923 |

| 120 | 160 | 0 | 0.411621129944923 |

| 160 | 160 | 0 | 0.411621129944923 |

| 205 | 160 | 0 | 0.411621129944923 |


These are two deterministic safe-start fixtures per density, 80 steps each: 1,280 environment-steps total, not production scene coverage or simulator/GPU rollouts. Continuous segment-to-closed-AABB clearance is independently checked, together with G1/G2, walls and nonfinite state. Candidate ranking and selected position agree with the float64 subtraction oracle on the tested fixtures.

All 606 historical packets hash-match the frozen evidence. All recorded violating steps start inside the configured center clearance, all executed sweeps violate the proxy envelope, and the recorded task first-step-feasible flag is true in 604. CPU direct reconstruction under both turn-sign assumptions finds zero feasible first steps; all 1,212 candidate selections agree with the float64 oracle. Kinematic violations in these recorded transitions: 0. This does not require or demonstrate safe escape from an already unsafe state. Hypothesis H-MT1 (every failure is an honestly flagged fallback) remains rejected by 604 true flags.

The historical CUDA-TF32 batch-2 598/606 matches are imported, NOT_RECOMPUTED. Eight remain `UNRESOLVED_INPUTS`; even their row identities are `NOT_RECORDED` in that aggregate replay. Old local-bar packets omit full ordered bars, actual sign, original batch/layout and candidate scores. Neither a sign hypothesis nor filler obstacles reconstructs those missing inputs. New full packets cannot retrospectively repair the old evidence.

CPU checks: new MT-P1 tests 28/28 PASS; all KROC tests 149 run, 2 skipped, zero failures/errors (includes the new 28); existing target-motion tests 29/29 PASS. Frozen `cb644bb` executor versus default/explicit legacy: all tensor outputs and certificate fields bitwise equal on 16 normal/trapped density fixtures. ASTs of historical steer, planar limiter and braking-v3 functions are unchanged. Public docs and diff whitespace checks PASS. Logs: `/tmp/mt_p1_targeted_cpu_final.log`, `/tmp/mt_p1_kroc_regression_cpu.log`, `/tmp/mt_p1_legacy_motion_cpu.log`, `/tmp/mt_p1_frozen_compatibility.json`, `/tmp/mt_p1_public_docs.log`.

Final PUBLIC_CPU PASS: 2,268 tests, 0 failures, 0 errors, 10 skipped, 5 explicitly GPU-required exclusions (92.395 s). Exact command: `MPLCONFIGDIR=/tmp/mt_p1_mpl_cache PYTHONHASHSEED=0 SOURCE_DATE_EPOCH=0 PYTHONNOUSERSITE=1 CUDA_VISIBLE_DEVICES='' /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/run_tests.py`; log `/tmp/mt_p1_public_cpu_pass.log`. This covers the isolated worktree's tracked baseline tests plus the new tests; the primary worktree's untracked user presentation/test files were preserved, not copied or executed.

Initial full runs exposed missing ignored evidence (restored byte-exactly) and a test cleanup timing error (fixed before final verification). PDF byte reproduction then failed because this sandbox could not use the host Matplotlib cache: a fresh font scan selected `/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf` SHA `9a2f432ebcc7618b6388a4d64ebf46d0bbf652270cc48f1e67ac8e8088ecb2e8`, producing a different embedded PDF font. The recorded host cache selects `/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf` SHA `36efda825bcd7d1de846204c3adad51ced9d9b5cb7df571fb33edc21207e324a`. Copied host `fontlist-v330.json` (SHA `0c77c752ed7be5488d299a3564074a1552b6aef0ed9807aaffd352aa4c1f49c9`) unchanged into writable `/tmp/mt_p1_mpl_cache`; the standalone PDF assertion and final unmodified full runner then passed. No figure, generator, manifest or assertion was changed. Timestamp/hash-seed hypotheses alone were not supported. A clean detached `cb644bb` baseline with the same historical assets and host font cache also passed 2,240 tests; log `/tmp/mt_p1_baseline_public_cpu.log`.

Worktree-only setup restored missing ignored historical evidence/checkpoint bytes from the primary checkout, verifying source and destination SHA against existing manifests/receipts; no original result was modified and no new measurement was written under historical results. Missing stopcap/manifest and P1c-preflight tests passed after restoration. The final canary Policy F copy is 8,869,844 bytes and matches frozen SHA `f702213936601860995cf61dcc570247e72543b1976e3716055cd8ec5593ad40`. Static asset inventory records 45 matching files and module origins using PathFinder without importing the simulator. Original HEAD, stash object IDs, WIP hashes, four packet files and `tf32_replay.json` were rechecked unchanged.

Remaining limits: corrected distance arithmetic is not a general collision-safety guarantee; the existing longest-safe-prefix fallback can still execute an unsafe step from a trapped state. Actual GPU motion validity and H-A2 remain NOT_TESTED. R-P1a/b/c and Recovery Planner remain deferred.

Next review: the complete diff and new plan; local commit requires user diff approval under AGENTS.md. Future GPU canary `MT-P2-C01` requires separate explicit approval and this preregistration committed before execution: E1/E2 direct × A3/A4 × 70/115/160/205 bars, seed 4190, 128 environments × first 4 episodes = 8,192 primary episodes across 16 cells. Predicted 0.75–1.5 RTX 3070 hours; hard cap 2.0 hours; stop first failed/incomplete cell or motion/swept violation and retain full inputs. Seed 4190 is reused diagnostic evidence. Bind the reviewed source commit, source manifest and plan SHA in an external launch receipt; do not edit a committed plan to insert its own hash. No passing-canary or further-experiment authorization is inferred.

## 2026-10-16 — MT-P2-C01 자동 실행 단계(`run --stage mt_canary`)와 runner 정밀도 기록 추가 (Claude, GPU 없음)

- 사용자 검토 요구(2시간 상한 자동 강제, 최초 위반 시 중단, 중단 시 기록 보존, backend 신원 확인)에 맞춰 계획서의
  "operator"를 기존 `tools/kroc2027_eval.py run` 기계(프로세스 그룹 kill·`GpuBudget`·`check_cell`·import origin 검사)를
  재사용한 단계로 구현. 계획서 `docs/plans/mt_p1_precision_v1.{md,json}`은 수정하지 않음(셀 행렬·상한·출력 경로는 JSON에서 읽음).
- 실행 전 거부 조건: run id ≠ `MT-P2-C01`, `--approved-commit` ≠ HEAD, tracked tree 수정, 계획서 미commit,
  `--max-gpu-hours` ∉ (0, 2.0], launcher/checkpoint SHA 불일치, RTX 3070 1장 아님, import origin이 이 tree 밖, 출력 폴더 존재.
- 실행 중: 셀마다 시작 전 예산·HEAD·tracked tree 재확인, 실행 중 셀은 상한에서 kill(부분 기록 보존), 셀마다 `check_cell`
  (ledger·quota·recorder·G1/G2·swept·wall·receipt·raw SHA·계약) + 신원 검사(receipt의 backend=`direct_l2_v1`·packet
  `full_v2`·`stop`, result의 model=`bounded_planar_drone_v1_rollout_direct_l2_v1`, recorder의 backend·model, runner의
  `allow_tf32=True`·`float32_matmul_precision='high'` 그대로). 첫 실패 셀에서 중단. `launch_receipt.json`(commit·tree·계획
  SHA·checkpoint·launcher·GPU·origin·출력 경로)과 `mt_canary_report.json`(셀마다 갱신, 실패 셀은 첫 위반·packet·bundle 목록)을 씀.
- recorder: `full_v2`일 때만 summary에 셀 종료 시점의 matmul 정밀도(TF32 플래그, precision, torch 버전)를 읽어 기록(설정하지 않음).
- 상속 환경의 `NAVRL_TARGET_DISTANCE_BACKEND`는 모든 단계에서 제거(기존 KROC 단계에 새 backend가 새어 들어가지 않게).
- 검증: legacy 기본 경로를 `cb644bb` executor와 CPU에서 비교 — 무작위 40 batch(128 env, 70/115/160/205 bars) 출력 160/160
  tensor bitwise 동일. 추가된 TF32 쓰기·RNG 호출 없음(diff 검사). direct 경로 추가 메모리는 205 bars에서 lookahead step당 약
  23 MB 일시 사용(차 tensor 15.3 MB + norm 7.7 MB, 8 GB 중). 파일: `tools/kroc2027_eval.py`,
  `aerial_gym/task/navrl_task/kroc_eval_adapter.py`, 새 `tests/test_kroc2027_mt_canary.py`. CPU: KROC 테스트 156개 OK(skip 2), PUBLIC_CPU 2,275개 실패 0·오류 0(skip 10).
- 다음: GPU canary는 사용자 별도 승인 후에만. 출력은 `results/mt_p1_precision_v1/MT-P2-C01/`(물리적으로는 main checkout의
  같은 경로, worktree 삭제 후에도 raw 보존).

## 2026-10-16 — MT-P2-C01 `CANARY_PASS` (16/16): direct_l2_v1 E1/E2에서 운동·충돌 위반 0; A 사전등록 amendment 2

- 실행: 사용자 승인 1회(`4bba883`, 2026-10-16 14:48–15:10 KST), `run --stage mt_canary`, 상한 2.0 h. Preflight 전부 통과:
  HEAD/clean, checkpoint `f7022139…`(사본·원본 동일), 계획서·launcher SHA, import origin(worktree 내부), launcher 설정에서 task가
  `direct_l2_v1`로 해석됨(CPU), 출력 신규, 디스크 3.8 GB·VRAM 여유, stub launcher로 첫 실패 중단·상한 kill·예산 소진 중단 확인,
  stop 모드에서 full_v2 packet·bundle·summary 보존 확인(G1/G2 단독 트리거와 기하 위반 모두).
- 결과(`results/mt_p1_precision_v1/MT-P2-C01/`, `run_summary.json` = `tools/kroc2027_mt_summary.py`):

| lineage | arm | 70 | 115 | 160 | 205 | G1/G2 · swept · wall 위반 |
|---|---|---|---|---|---|---|
| E1_direct_l2_v1 | A3 visible | PASS | PASS | PASS | PASS | 0 · 0 · 0 |
| E1_direct_l2_v1 | A4 hidden | PASS | PASS | PASS | PASS | 0 · 0 · 0 |
| E2_direct_l2_v1 | A3 visible | PASS | PASS | PASS | PASS | 0 · 0 · 0 |
| E2_direct_l2_v1 | A4 hidden | PASS | PASS | PASS | PASS | 0 · 0 · 0 |

  최소 swept clearance 0.225 m(proxy 0.15 m), 최대 표적 step 속도 1.49998 m/s, G1/G2 최대 초과는 모두 음수(한도 안), packet 0,
  모든 셀 receipt backend `direct_l2_v1`·model `bounded_planar_drone_v1_rollout_direct_l2_v1`·TF32 `True`/`high` 그대로.
  GPU 0.349 h(receipt 합 1,256.9 s), VRAM 최대 5,852/8,192 MiB(5 s 표본), 저장 48 MB. 이전 lineage가 실패하던 160 bars도 통과.
  RAW_MANIFEST 131개 파일(SHA-256 `9b28af16…`), report `e0e4598a…`, 백업 `../kroc2027_raw_backup/mt_p2_c01_2026-10-16.tar.gz`.
- 판정: 이 canary는 정밀도 lineage의 운동·충돌 계약 통과를 보일 뿐, H-A2나 일반 충돌 안전을 주장하지 않음.
- Amendment 2(`docs/plans/prereg_kroc2027_A_v1_amendment2_2026-10-16.md` + `kroc2027_A_amendment2_v1.json`): 사용자가
  canary 이후 남은 단계를 권장안대로 진행하도록 위임(2026-10-16). §5 선택 규칙을 새 lineage에 같은 순서로 적용 → **E2_direct_l2_v1**.
  KROC27-A-M02 = A3/A4 × 4밀도 × seed 4201–4207 = 56셀, env당 16, full_v2, 위반 시 정지, 상한 7.5 h(투영 4.92 h × 약 1.5).
  시뮬레이션 소스(`aerial_gym/`, `motar_eval/`)는 canary commit과 동일해야 함(runner 검사). A1/A2는 KROC27-A-M01(`bbf530b`)
  재사용 — RAW_MANIFEST로 파일마다 재검증(CPU 사전 점검: 56셀 문제 0, A1 98.16 %·A2 95.32 % 재현). 분석은 사전등록 §7 그대로
  (Delta_A·I_A, Holm). A1−A2는 이미 관측됨을 명시, amendment 1 결과는 그대로 둠.
- 코드: `run --stage mt_main`(canary 보고서 SHA·판정·lineage 규칙·소스 동일성·상한·첫 실패 중단), `analyse-a-moving`,
  `check_cell(root=…)`(기본값 불변), 새 `tools/kroc2027_mt_summary.py`, `tests/test_kroc2027_mt_main.py`.
  CPU: KROC 162개 OK, PUBLIC_CPU 2,281개 실패 0·오류 0(skip 10), 공개 문서 검사 오류 0.
- GPU 사용 누계 약 8.10 h / 30 h. 다음: KROC27-A-M02 실행 → `analyse-a-moving`.

## 2026-10-16 — KROC27-A-M02 완료(56/56, 위반 0) + amendment 2 분석: Delta_A `SUPPORTED`, I_A(H-A2) `INCONCLUSIVE`

- 실행: `ea67728`, `run --stage mt_main`, 2026-10-16 15:14–18:04 KST, 상한 7.5 h. lineage **E2_direct_l2_v1**(§5 규칙,
  MT-P2-C01 보고서 SHA 고정). A3/A4 × 70/115/160/205 × seed 4201–4207, env당 16. 판정 `COMPLETE`, 56셀 모두 통과
  (`check_cell` + backend·model·full_v2·stop·TF32 신원 검사). 시뮬레이션 소스는 canary commit과 동일(runner 검사).
- 운동·충돌: G1/G2·swept·wall 위반 0, packet 0, 최소 swept clearance 0.223 m(proxy 0.15 m), 최대 표적 step 속도
  1.5000036 m/s(G2 float32 허용 +5.39e-5 안; G2 speed 최대 초과 −5.0e-5), TF32 `True`/`high` 그대로(56셀).
  GPU 2.83 h(receipt 합 10,178 s), VRAM 최대 6,099/8,192 MiB(10 s 표본), 저장 472 MB.
- 분석(`analyse-a-moving`, 무결성 문제 0; A1/A2는 KROC27-A-M01 `bbf530b` 셀을 RAW_MANIFEST로 파일마다 재검증·`check_cell`):

| seed 평균(밀도 동일가중) | A1 static·visible | A2 static·hidden | A3 moving·visible | A4 moving·hidden |
|---|---|---|---|---|
| capture | 98.16 % | 95.32 % | 95.38 % | 92.80 % |
| crash | 1.84 % | 4.36 % | 4.60 % | 7.12 % |
| timeout | 0.00 % | 0.33 % | 0.02 % | 0.08 % |
| never acquired | 0.00 % | 2.84 % | 0.00 % | 2.75 % |
| never acquired ∧ 실패 | 0.00 % | 2.78 % | 0.00 % | 2.63 % |

| 확증(§7, Holm) | 평균 | 95 % CI | Holm p | 97.5 % 실용 구간 | 판정 |
|---|---|---|---|---|---|
| Delta_A | +2.71 pp | [+2.45, +2.97] | 4.5e-7 | [+2.40, +3.02] | **SUPPORTED** (1 pp 통과, 3·5 pp 미입증) |
| I_A | −0.26 pp | [−0.80, +0.28] | 0.28 | [−0.92, +0.39] | **INCONCLUSIVE** |

  민감도: Delta_A BCa [+2.47, +2.86], sign-flip p 0.0156(최소값, 7/7 seed 같은 방향). I_A BCa [−0.74, +0.07],
  sign-flip p 0.33, 예측 방향(음수) seed 4/7. Secondary: moving A3−A4 +2.58 pp [+2.13, +3.03], static A1−A2 +2.84 pp(기록 그대로).
- 해석: 초기 시야 효과(Delta_A)는 정지·이동 표적 모두에서 약 2.6–2.8 pp로 확인. 상호작용 I_A는 검출되지 않았고, 95 % CI가
  예측 방향 0.80 pp보다 큰 상호작용과 반대 방향 0.28 pp보다 큰 상호작용을 배제함(동등성 주장은 아님). "이동 표적은 스스로
  시야에 들어오므로 hidden 손실이 작다"는 사전 예측(§1)은 지지되지 않음: never acquired가 A2 2.84 %, A4 2.75 %로 비슷함.
  이동 표적은 capture를 약 2.8 pp 낮추는데 주로 crash 증가(A1→A3 +2.76 pp) 때문(기술 통계, 인과 아님). A1−A2는 amendment 2
  이전에 관측되었으므로 Delta_A는 완전 blind가 아님. amendment 1의 정지 결과는 그대로 유지.
- 기록(`results/mt_p1_precision_v1/KROC27-A-M02/`, 물리적으로 main checkout): `analysis.json` `af7ad5b5…`, `RAW_MANIFEST.json`
  `bc90b5b0…`(452개 파일; 분석 후 다시 생성, 분석 전 버전은 미커밋 중간본이라 대체), `run_report.json` `5dbb2f47…`,
  `run_summary.json` `fb335d7b…`, `launch_receipt.json` `1892ccf7…`. 백업 `../kroc2027_raw_backup/kroc27_a_m02_2026-10-16.tar.gz`
  (67 MB). 이 결과 파일들은 symlink 아래라 이 branch에서 추적하지 않음 — main 병합 때 함께 commit 필요.
- 변경 없음: main(`cb644bb`)·사용자 WIP 3개·stash, Policy F(SHA `f7022139…`), 기존 결과(A1/A2 manifest 재검증 통과), H/E1/E2
  계보. PPO·push 없음. GPU 사용 누계 약 10.93 h / 30 h. 디스크 3.4 GB 남음(98 %).
- 다음(사용자 결정): `codex/mt-p1` → main 병합과 결과 기록 commit(WIP 처리 필요), 외부 백업 위치, 과거 이동 표적 결과 중 bar 수가
  4의 배수인 셀 감사(CPU, 읽기 전용).


## 2026-10-16 — Preserve MT precision evidence, audit historical TF32 exposure, propose R-P1a (CPU/read-only)

- Scope authorized by the user: preserve all raw/manifests/WIP/stash, prepare compact evidence separately from raw, read-only CPU audit of historical moving-target results, and an R-P1a implementation proposal. No R-P1a runtime implementation, GPU query/evaluation, simulator rollout, PPO, commit, merge, push, stash operation or deletion was performed. `main` remains `cb644bb`; this branch remains `c038ba5`. Git reports four commits ahead of main, not the five in the preceding narrative.
- New review files only: `docs/evidence/mt_precision_review_2026-10-16/` (13 files, 202,169 bytes), `docs/audits/moving_target_tf32_readonly_2026-10-16.{md,json}`, `docs/audits/mt_precision_governance_addendum_2026-10-16.md`, and `docs/plans/r_p1a_observability_v1.{md,json,draft.diff}`. This WORKLOG change is append-only. No existing source/test, historical result, checkpoint or preregistration was edited.

### Preservation and numerical check

- Actual raw path: `/home/fair/workspaces/aerial_gym_ws/src/aerial_gym_simulator/results/mt_p1_precision_v1/`. The worktree has an untracked symlink to it. Merge alone cannot stage or commit that target or any untracked raw file. Compact evidence is prepared as ordinary small files under `docs/evidence/`; no Git staging or commit was done.
- Actual archive path: `/home/fair/workspaces/aerial_gym_ws/kroc2027_raw_backup/`. Archives and raw share a filesystem device: these are verified local copies, NOT external backups. External destination is pending the user's choice. Preserve every raw file, archive, manifest, WIP and stash until a separately verified external copy exists; no cleanup was undertaken. Disk remains about 98% used with 3.4 GB available.

| run | raw manifest hash matches | streamed archive regular files | unexpected/missing payload |
| --- | ---: | ---: | ---: |
| MT-P2-C01 | 131/131 | 132 (payload + manifest) | 0 |
| KROC27-A-M02 | 452/452 | 453 (payload + manifest) | 0 |

- Archived manifest bytes match current manifests. Archives were streamed and hashed without extraction. Canary archive SHA `2c2c3dd5005150a38cb4480e3f73af48177842da3ea6f3f860800d2d550d32f4`; main archive SHA `3460335ff70612099a006b9c7c6ff19e5fb6b0dfce372d69e271c32196e44e79`. Compact index SHA `049d4d1f47683068a30554fc39456bd144a95a3ee5c186c7d2a0369d1b036e16` binds all source/copy hashes and local audit reports.
- Independent CPU re-derivation from the raw ledgers: canary 16 cells/8,192 primary episodes; combined A1–A4 112 cells/229,376 primary episodes; all per-environment quotas valid. The reused static manifest's 393 files also hash-match. Mean estimates, t intervals, Holm, BCa and exact sign flips reproduce the stored analysis.

| contrast | mean pp | 95% CI pp | Holm p | recorded decision |
| --- | ---: | --- | ---: | --- |
| Delta_A | +2.70996094 | [2.45272434, 2.96719754] | 4.49359198447e-7 | SUPPORTED; 3 pp practical threshold not established |
| I_A | -0.26157924 | [-0.80107892, 0.27792044] | 0.280308941982 | INCONCLUSIVE, not equivalence |

- The amendment commit timestamp precedes the first main-cell receipt by approximately 15.36 seconds. This confirms recorded temporal order, not separate user authorization or full blinding. A1/A2 and their contrast were already observed; their reuse must accompany the Delta_A claim. H-B remains INCONCLUSIVE. A/B initial-view/search findings are not evidence of long-occlusion recovery after acquisition.
- Motion gates passed their declared numerical tolerances, not with substantial physical headroom: maximum acceleration is approximately 4.000001254 m/s² against the tolerance-inclusive 4.00041 bound, and turn rate reaches about 150.000142 degrees/s within tolerance. Preserve all original reports, but qualify the earlier "margin to spare" wording in subsequent analysis.
- Procedural addendum records `SEPARATE_RUN_APPROVAL_CONFIRMATION_MISSING` for KROC27-A-M02, as identified by the user. The amendment's delegation/authority text is preserved unchanged. Neither an agent-authored receipt nor later acceptance retroactively documents a missing run-specific confirmation. The observations and their approval provenance remain separate axes.

### Historical moving-target audit

- Scope: 881 receipt-linked metadata records across 104 families, 2,006 metadata files hashed, 35 receipt-named motion-source Git blobs inspected. All 881 result/receipt hashes agree. These counts include repeated canaries, diagnostics and VOID families; they are not independent experiments. Forty-nine receipt candidates lacked a sibling result and are explicitly outside this inventory.

| TF32/motion classification | receipt-linked records |
| --- | ---: |
| TF32_EXPOSED_VALIDITY_UNVERIFIED | 372 |
| OBSERVED_INVALID | 12 |
| NOT_EXPOSED_THIS_DEFECT | 187 (181 static + 6 source-verified physical/AABB) |
| DIRECT_LINEAGE_VALIDATED | 72 (16 new canary + 56 new main) |
| INSUFFICIENT_PROVENANCE | 238 |

- Three-seed main campaign: 48 cells, H/E1/E2 exposed/unverified in 36; seven-seed main campaign: 112 cells, H/E1/E2 exposed/unverified in 84. Their total 120 moving cells cannot be promoted to validated bounded/collision-free UAV motion. E0 bypasses the moving executor, but E0−H contrasts inherit H exposure. Actual old runtime TF32/dtype/layout are often NOT_RECORDED; source matmul eligibility is not measured failure.
- Multiples of four are not an exemption rule: bounded candidate count 73 itself exceeds `cdist`'s 25-point matmul threshold, and H's legacy steering also uses `cdist` at these bar counts. The shape pattern observed on one GPU/library is not a safe-density whitelist. CPU metadata cannot determine every historical CUDA trajectory; no new GPU inference/replay was run.
- The 12 observed-invalid records repeat four 160-bar counterexample conditions in three campaigns, not 12 independent discoveries. The old 606 packet diagnosis and eight UNRESOLVED_INPUTS are preserved. New direct gate passes do not repair old H/E1/E2 records or prove arbitrary fallback states safe.
- Preserve historical numeric outcomes as conditional records of the recorded executor. Do not pool old and direct lineages or use them interchangeably for physical motion claims. The exposure class does not replace old verdicts: VOID/withdrawn/failed exclusions remain, and NOT_EXPOSED is not a paper-reuse whitelist. Canonical papers/site/README/results were not silently rewritten.

### R-P1a approval proposal, not implementation

- Whole proposed package: new `motar_eval/recovery_events.py`; default-OFF changes only to `aerial_gym/task/navrl_task/kroc_eval_adapter.py`; new `tools/recovery_observability.py`; new evaluator-only `aerial_gym/task/navrl_task/recovery_visibility_probe.py`; three new CPU test files listed in `docs/plans/r_p1a_observability_v1.md`; WORKLOG append after implementation. No task/perception/detector/tracker/actor/controller changes are proposed.
- Milestone 1: prior-camera-acquisition gate, independent camera/fused/track/FOV/range/centre-LOS intervals, immutable timestamped packets, physical terminal censoring and original capture/crash/timeout joins. A real active→inactive transition with expiry-age support is distinguished from UNKNOWN deactivation; reset is not expiry. Dropout/rejection causes, missing capture stamps and safe abort remain NOT_RECORDED where no source exists. Estimated engineering/CPU verification 10–15 hours.
- Milestone 2: an actual-camera/scene-mesh centre-ray evaluator with separate output buffers, plus CPU analytic scene/transform checks; another estimated 8–12 hours. Existing AABB proxy is not renamed actual LOS. A zero visible-target mask does not prove full occlusion. Full/partial silhouette support remains NOT_RECORDED without a target-alone support contract.
- The `.draft.diff` is an unapplied event-core design only, NOT READY TO APPLY: runtime integration, probe, trace tool and tests are absent. No new R-P1a test has run, and no runtime/test file was created in the repository. Planned tests cover prefix reproducibility, duplicate/reset timestamps, 5.0/5.1-second and float32 expiry boundaries, mixed/unknown geometry, shutdown censoring, RNG/input invariance, OFF identity and no GT/control readback.
- Frozen Policy F, actor 898-D, tracker 5-second contract and GT-evaluation-only boundary remain fixed. Current A/B seed labels do not prove identical scenes or pre-loss actor/action prefixes; reserve explicit scene/prefix provenance for R-P1b. CPU mock durations do not prove natural 2/5/10/15-second occlusion feasibility. Real mesh parity and full trajectory noninterference need a later separately approved GPU canary. R-P1b/R-P1c, Planner, PPO, further GPU, merge and push remain deferred.
- Next action requiring user approval: implement and CPU-verify the stated R-P1a package only. External backup awaits a destination. No new GPU or merge/push approval is requested or inferred.

- Follow-up verification: all 19 new document files passed whitespace checks and every new JSON parsed; nine compact source copies and three local report hashes match the evidence index. Audit classifications sum to 881 across 104 families. The proposed draft was AST-parsed only, not executed. Public document checks report zero errors. Runtime/test files are unchanged. Main/branch HEAD, stash object IDs, user WIP hashes, raw manifests/analysis and committed amendment bytes match the before-review snapshot. No new software-test run or R-P1a PASS is claimed.

## 2026-10-16 — R-P1a(복구 관측, 기본 OFF) 구현 완료 기록과 최종 CPU 검증(중단된 세션 마무리)

- 사용자 승인 범위: R-P1a 구현과 CPU 검증만. GPU·PPO·R-P1b/c·Recovery Planner·commit·merge·push 없음.
  기준 `c038ba5`(branch `codex/mt-p1`), 모두 미커밋.
- 구현 파일: `aerial_gym/task/navrl_task/kroc_eval_adapter.py`(수정, `NAVRL_KROC2027_RECOVERY_EVENTS=1`일 때만 동작),
  새 파일 `aerial_gym/task/navrl_task/recovery_visibility_probe.py`, `motar_eval/recovery_events.py`,
  `tools/recovery_observability.py`, `tests/test_recovery_{events,observability_contract,visibility_geometry}.py`, 보고서
  `docs/audits/r_p1a_implementation_2026-10-16.md`, 증거 `docs/evidence/r_p1a_cpu_2026-10-16/`.
- 최종 CPU(마지막 소스 변경 20:34:31 이후): scoped 38/38 OK. PUBLIC_CPU 2,319개 실행, 실패 0·오류 0·skip 10, GPU 전용
  5개 제외. 기록된 두 명령을 그대로 다시 실행해 같은 수·같은 scoped 목록을 확인(`*_reverify.log`).
- 정정·이력: `validation.json`(20:33:59)은 마지막 test 변경 이전 기록이라 test 파일 SHA(`2a933c13…` → `f1c81b2f…`)와
  수(37/2,318)가 오래됨. 원본은 그대로 두고 `validation_final.json`이 대체. 보고서가 가리키던 `implementation.diff`와
  WORKLOG 구현 기록은 중단으로 빠져 있어 이번에 추가.
- 비간섭 점검(코드): OFF면 새 모듈을 import하지 않고 모든 hook이 `self._recovery is None`으로 건너뜀. 평가 도구가
  `NAVRL_KROC2027_*`를 상속 환경에서 지우므로 기본 OFF. ON에서도 입력은 detach 후 복사하고, task 버퍼에 쓰지 않으며
  RNG를 쓰지 않음. probe는 자기 Warp 버퍼에만 씀. GT 기하는 별도 sidecar(`recovery_events.jsonl`)로만 감.
  카메라 측정과 현재 mesh LOS는 따로 기록되며, 결합 후보는 지연 0이 확인될 때만 계산되고 아니면 `alignment_unknown`.
  CPU fixture에서 OFF/ON의 기존 KROC 출력 byte 동일, RNG·actor·tracker 입력 보존(테스트). GPU 비간섭은 `NOT_TESTED`.
- 보존: raw 583개(MT-P2-C01 131 + KROC27-A-M02 452) SHA 전부 일치, Policy F `f7022139…` 불변. main `cb644bb`, 사용자 WIP
  3개, stash `23ddb33f`, branch HEAD `c038ba5` 모두 작업 전 snapshot과 같음. 외부 백업 미완료(백업이 같은 디스크),
  디스크 3.3 GB 남음(98 %).
- 다음: 로컬 commit은 사용자 승인 후. GPU 검증(카메라/mesh 일치, ON/OFF 궤적 동일성)은 별도 사전등록과 승인 필요.

## 2026-10-16 — R-P1a-v2: 가림 측정용 compact telemetry·offline 3D LOS·검열 분석·geometry-only sweep (CPU만, 미커밋)

- 승인 범위: R-P1a-v2 코드 구현과 CPU 검증만. GPU·PPO·R-P1b/c·Planner·commit·merge·push·삭제 없음. 기준 `3fcc64f`.
- 새 계측(기본 OFF, recorder 필요): `NAVRL_KROC2027_OCCLUSION_TRACE=1` → `occlusion_frames.bin`(94 B/frame-env: 두 UAV의
  위치·속도·자세(전체·yaw-only)와 camera/fused/track/geo/LiDAR/획득 flag, R-P1a probe 값), `occlusion_layouts.npz`(reset마다
  장애물 box·자세, scene hash로 중복 제거), `occlusion_trace_summary.json`(SHA, 카메라·시간 계약). `NAVRL_KROC2027_RECOVERY_TRACE=compact`
  는 R-P1a의 frame별 JSON(약 2.2 KB/frame-env)을 빼고 episode 기록만 남김. 센서 촬영 시각은 `NOT_RECORDED`, zero-latency 전달이
  확인될 때만 카메라와 기하를 frame 단위로 비교.
- 분석: `motar_eval/occlusion_geometry.py`(numpy 3D LOS: 중심 ray, 8개 rim ray의 기하학적 full proxy, frustum/range),
  `occlusion_events.py`(획득 이후 구간, 종료 시 outcome으로 검열, Kaplan–Meier와 Aalen–Johansen, cluster bootstrap),
  `occlusion_sweep.py`(밀도만 바꾸는 scripted 운동 3종), `tools/occlusion_analysis.py`(cell/pilot/sweep). 지표 fused loss·중심 LOS
  가림·기하 full·시야 밖·렌더 full을 분리.
- 발견(CPU 기하 성질): 정지 표적을 직선 추적하면 한 번 열린 시선이 다시 가려지지 않음 → pilot의 정지 표적 획득 후 가림은 우회·횡이동에서만 생김.
- 파일: 수정 `kroc_eval_adapter.py`(+159), `tools/kroc2027_eval.py`(+198, `run --stage occlusion_pilot`, G0 비교); 새
  `motar_eval/occlusion_{trace,geometry,events,sweep}.py`, `tools/occlusion_analysis.py`, `tests/test_occlusion_{trace,geometry,events,analysis,pilot_stage}.py`,
  `docs/plans/occlusion_pilot_v1.{json,md}`(DRAFT), 증거 `docs/evidence/r_p1a_v2_cpu_2026-10-16/`(18 KB).
- CPU: occlusion 27/27, KROC 162(skip 2), recovery 38, PUBLIC_CPU 2,346 실패 0·오류 0·skip 10·제외 5, 공개 문서 오류 0. OFF/ON에서
  기존 KROC 출력 byte 동일·task tensor·RNG 불변(stand-in), numpy LOS = torch recorder geometry(무작위 400 frame×60 box).
- 저장 예상(quota 4 셀): frame ≤4.7 MB + layout ~2 MB + R-P1a compact 3–5 MB + 기존 2–3 MB ≈ 11–15 MB, 16셀 0.18–0.24 GB
  (R-P1a full JSON이면 셀당 ~110 MB).
- 보존: frozen 소스 8개 HEAD와 동일, raw 583개 SHA 일치, Policy F·main `cb644bb`·WIP·stash `23ddb33` 불변. 외부 백업 미완료, 디스크 3.3 GB.
- 다음: diff 검토·commit 승인 → 외부 백업 → OCC-P1 계획 승인(DRAFT 해제) → G0/renderer parity/Pilot GPU 승인.

## 2026-10-17 — OCC 계획 v2 확정(7 seed, 예산 제약 폐지), OCC-G0 단계 추가 (CPU만)

- 사용자 결정(2026-10-17): GPU 총예산 30 h 제한 폐지, 설계는 계측·통계 신뢰성·재현성 중심. G0 강화, OCC-P1을 seed 4201–4207
  (56셀, 28,672 episode)로 확대. G0 통과 시 OCC-P1 연속 진행 승인. OCC-P2·Planner는 별도 사전등록.
- `docs/plans/occlusion_pilot_v2.{json,md}`(APPROVED_2026-10-17; v1 draft는 기록으로 유지):
  - G0(OCC-G0): seed 4201 × static/moving × 4밀도 = 8쌍. 같은 commit에서 OFF(recorder+trajectory digest+actor obs dump)와
    ON(+telemetry)을 각각 실행. 비간섭 = result(nonce 제외)·digest sha/steps·ledger rows_sha256·actor 관측 bitwise
    (`observation_gate`, 복제 도구 그대로)·recorder 기록·역사적 셀(첫 4 episode) 6개 검사 모두 통과. renderer parity와 장면 확인
    (visible/partial/full)은 별도 판정. 정렬 미확인이면 UNKNOWN/NOT_TESTED.
  - 안전: wall-clock 상한 G0 2.0 h(예상 0.35–0.6), P1 5.0 h(예상 1.3–1.8); 셀이 2×180 s 넘으면 비율·상태 기록; 여유 디스크
    8 GB 미만이면 시작 거부·다음 셀 전 중단; Policy F SHA 전후 확인; 셀별 GPU 초·출력 바이트 기록. 외부 백업 미완료는 기록만.
- 코드: `tools/kroc2027_eval.py` `run --stage occlusion_g0|occlusion_pilot`(v2 기반, P1은 같은 commit의 G0_PASS 필요),
  `pair_noninterference`; `tools/occlusion_analysis.py` `g0`(parity·장면 집계, 셀 분석에 장면 범주 추가);
  `tests/test_occlusion_pilot_stage.py` 갱신. CPU: occlusion 29/29, KROC 162(skip 2), PUBLIC_CPU 2,348 실패 0·오류 0(skip 10), 공개 문서 오류 0.
- 결과 위치: `results/occlusion_pilot_v1/`(main checkout, worktree symlink). 다음: commit → preflight → G0 → (PASS면) OCC-P1.

## 2026-10-17 — OCC-G0 첫 시도 중단(runner 결함: obs dump 경로 공유) → 수정 후 재실행

- `6dd79e3`에서 OCC-G0 실행(01:57–02:00 KST). 처음 2쌍(static·moving, 70 bars)은 비간섭 5검사 모두 PASS, 역사적 셀 MATCH,
  renderer parity PASS(probe-offline 불일치 0/18,442 frame), 장면 visible/partial/full 모두 존재. 3번째 셀(OFF static 115 bars)에서
  task가 `obs_dump.npz` 덮어쓰기를 거부하고 종료: runner가 dump를 group/arm 폴더에 두어 밀도 간에 경로가 겹쳤다(canary는 셀당
  폴더 하나라 드러나지 않음). 시뮬레이션·계측 결함 아님. 중단된 시도는 `results/occlusion_pilot_v1/OCC-G0/`에 그대로 보존.
- 수정: dump를 셀 폴더 안으로; 재실행용 `--run-root`/`--g0-root`/`--rerun-note`(results/** 불변). CPU: occlusion 29, KROC 162 OK.
- 재실행 폴더: `results/occlusion_pilot_v1/OCC-G0_rerun1/`(같은 run id OCC-G0, 새 commit).

## 2026-10-17 — OCC-G0 재실행 `G0_PASS`: 계측 비간섭·renderer parity·장면 확인 모두 통과

- `6441c1f`, `results/occlusion_pilot_v1/OCC-G0_rerun1/`, 02:02–02:17 KST, GPU 0.247 h, 출력 125 MB, Policy F 전후 SHA 동일.
  seed 4201 × static A1 / moving A3(E2_direct_l2_v1) × 70/115/160/205 = 8쌍, 쌍마다 같은 commit에서 OFF(recorder+digest+obs dump)와
  ON(+telemetry) 실행. 셀 시간 OFF 평균 44 s, ON 65 s(+48 %). 초과(2×180 s) 0건.
- **비간섭 PASS(8/8)**: result(nonce 제외)·trajectory digest(sha·steps)·ledger rows_sha256·actor 관측 bitwise(쌍당 1,280–1,536 row)·
  recorder 기록 512/512 모두 동일, 역사적 A1/A3 셀(KROC27-A-M01 `bbf530b`, KROC27-A-M02 `ea67728`)과 첫 4 episode MATCH 8/8.
  같은 seed에서 궤적·행동·관측·결과가 같으므로 RNG 소비도 없음.
- **Renderer parity PASS**: probe frame 165,277개에서 Warp mesh probe와 offline 중심 ray 불일치 0(일치 100 %); 기하학적으로
  clear·시야 안인데 렌더 픽셀 0인 frame 3/111,909(0.003 %); 기하 full proxy인데 픽셀 >0인 frame 5/8,666(0.06 %); 기준 각 1 %.
  정렬 `ZERO_LATENCY_RENDER_DELIVERY` 확인됨. online box 검사와 offline 불일치 0.
- **장면 PRESENT**: visible 111,906 · partial 3,063 · full(기하) 8,666 · full(렌더 픽셀 0) 9,275 frame; 예시 episode key 보고서에 기록.
- 첫 시도(`6dd79e3`, `OCC-G0/`, 2쌍 통과 후 runner 결함으로 중단)는 RAW_MANIFEST와 함께 보존. GPU 중 RustDesk 화면공유
  프로세스(190 MiB, 연산 없음)가 함께 있었음을 기록. 외부 백업 미완료.
- 결론: OCC-P1 진행 조건 충족(승인 범위 내). 다음: OCC-P1 56셀.

## 2026-10-17 — OCC-P1 완료(56/56): 자연 가림은 밀도와 함께 늘지만 짧다; 5 s 가림은 관측되지 않음 (탐색적)

- 실행: `6441c1f`, `results/occlusion_pilot_v1/OCC-P1_rerun1/`, 02:20–03:25 KST, GPU 1.09 h, 출력 575 MB(RAW_MANIFEST 704개 파일),
  VRAM 최대 6,082 MiB, 셀 초과 0, 문제 0, 역사적 셀과 첫 4 episode MATCH 56/56, Policy F 전후 동일, 기존 raw 976개 재해시 불일치 0.
  첫 시도 `OCC-P1/`은 실행 중 WORKLOG 수정으로 tracked tree가 dirty해져 셀 1개 후 자체 중단(내 실수, 보존). 같은 commit으로 재실행.
- Renderer parity(전 셀): Warp probe와 offline 중심 ray 불일치 0/1,157,513 frame; 기하 clear인데 렌더 0픽셀 43/782,040; 기하 full인데
  픽셀 >0 32/60,924. 시간 정렬 확인됨(zero-latency).
- 결과(획득 이후, quota 3,584 episode/군, seed 평균 아님 pooled; 괄호는 episode-cluster bootstrap 95 %):

| 군 | 밀도 | 관측 h | 중심 가림 있는 episode | 가림 횟수/관측 분 | KM ≥0.5/1/2/3 s | 렌더 full 있는 episode | fused loss/분 |
|---|---|---|---|---|---|---|---|
| static | 70 | 3.48 | 5.3 % | 1.05 (0.91–1.21) | .63/.26/.00/.00 | 3.9 % | 9.5 |
| static | 115 | 3.54 | 10.8 % | 2.04 (1.84–2.25) | .62/.25/.02/.00 | 8.0 % | 15.4 |
| static | 160 | 3.60 | 14.2 % | 2.80 (2.55–3.03) | .66/.25/.02/.00 | 10.8 % | 21.2 |
| static | 205 | 3.69 | 19.9 % | 4.02 (3.73–4.31) | .62/.26/.02/.00 | 15.0 % | 25.7 |
| moving | 70 | 3.91 | 20.7 % | 3.77 (3.52–4.01) | .80/.35/.04/.01 | 19.0 % | 11.2 |
| moving | 115 | 4.10 | 32.0 % | 6.00 (5.70–6.30) | .78/.37/.05/.01 | 29.9 % | 17.8 |
| moving | 160 | 4.39 | 42.7 % | 7.93 (7.63–8.24) | .75/.37/.06/.01 | 39.9 % | 23.2 |
| moving | 205 | 4.63 | 51.7 % | 9.56 (9.24–9.91) | .72/.40/.08/.01 | 47.9 % | 26.8 |

  - 관측 지속시간(중심 가림): 중앙값 static 0.7 s, moving 0.9 s; p95 1.5–2.2 s. 5 s 이상 가림 0건(5 s 위험집합 0) → 5 s는 이 조건에서 관측 불가.
  - 종료 원인(Aalen–Johansen, 5 s): 복구 95–98 %, 가림 중 crash 2–5 %, 가림 중 capture 0 %. 검열 구간 9–103개/군.
  - 복구 후 재획득 99.2–100 %; 0.5 s 안에 재획득하지 못할 확률 5–14 %(밀도와 함께 증가).
  - Seed 간 SD(가림/분) 0.15–0.70로 작음. 7 seed지만 탐색적(확증 아님).
  - Fused loss는 중심 가림보다 3–9배 잦고 대부분 짧음(KM ≥0.5 s: static 0.06–0.11, moving 0.26–0.29) — 가림이 아님.
- Geometry-only(같은 실제 layout, seed 4201 static 셀, 경로 2개/layout, 충돌 무시): 정적 표적 직선 추적 0건(5,738 경로) — 기하 성질 확인;
  측면 횡단 19.9–25.3회/분(밀도 효과 약함, 지속은 밀도와 함께 길어짐, KM ≥2 s 0.18→0.33); 이동 표적 추적 6.6→15.3회/분.
  → 정적 표적의 실제 가림은 Policy F의 우회 경로에서만 생김(전체 시스템 효과).
- 해석(탐색적, 인과 아님): 밀도가 높을수록 가림 발생 빈도는 단조 증가(RQ1 방향 지지 예비 증거), 개별 가림 지속시간은 거의 불변 —
  중앙값·KM이 밀도에 따라 크게 변하지 않음(RQ2 약한 증가 또는 없음). 이동 표적은 static보다 가림이 3–4배 잦고 약간 김(RQ3).
  자연 가림의 대부분은 1 s 미만, 2 s 이상은 0–8 %, 3 s 이상 ≈1 %. 2 s가 현실적 관측 상한 근처, 5 s는 강제 시나리오 없이는 불가.
- 분석 결함 수정: pooled 분석에서 episode 키에 seed가 빠져 "가림 있는 episode 비율"이 1/7로 눌림(다른 지표 영향 없음). seed 접두어로
  수정, 회귀 테스트 추가, 재분석. 결함 판 `analysis_with_share_bug.json`은 scratch에 보관.
- 기록: `analysis.json` `5e37c152…`, `geometry_sweep.json` `f3d56920…`, `pilot_report.json` `986a34ad…`, RAW_MANIFEST `6e12d9ac…`
  (+ OCC-P1 첫 시도 `b0f071e8…`, OCC-G0 첫 시도 `2e051977…`). 외부 백업 미완료, 디스크 여유 약 20.7 GB.
- 다음(별도 승인): OCC-P2 확증 사전등록 — 새 seed, 가설 RQ1(가림/분이 밀도와 함께 증가), RQ2(지속시간), RQ3; 1–2 s 임계 중심.
  5 s는 자연 조건 한계로 보고하고, 필요하면 고정 장애물·사전 설계 운동의 별도 진단 계보로.

## 2026-10-17 — OCC-P2 independent confirmation preregistered and CPU-verified (before GPU execution)

- Authorization: the user explicitly approves this local preregistration/analysis commit and the exact OCC-P2 GPU main run after its preconditions pass, without another approval request. No PPO, Planner, merge, push, deletion, or overwrite.
- Frozen design: Static A1 / Moving A3 E2_direct_l2_v1, densities 70/115/160/205, seeds 4301–4314, 128 environments × quota 4: 112 cells / 57,344 primary episodes. The seed list is disjoint from OCC-P1 4201–4207; 4301–4307 were previously used for hidden-start B, disclosed rather than described as globally unused.
- `docs/plans/prereg_occlusion_confirmatory_v1.{md,json}`: preserve the P1 centre-LOS-in-view interval entry and exposure definition. Primary: seed-equal 205−70 rate differences, separately Static/Moving; secondary: Moving−Static at each density. Six one-sided paired t tests, 14 seed blocks/df13, one Holm family; nominal and simultaneous CIs, sign-flip and fixed seed-block bootstrap sensitivities. Zero-variance t inference fails closed as NOT_ESTIMABLE. RQ2 has no justified equivalence margin and remains estimation only.
- Duration analysis separates actual geometry restoration from FOV/range exits and capture/crash/timeout competitors, residual versus incident-only intervals, censor-aware threshold bounds, risk-set support, and true measurement-loss-before-restoration reacquisition. No nonsignificance-to-equivalence claim or 5-second impossibility claim.
- New files: `tools/occlusion_confirmatory.py`, `tools/occlusion_confirmatory_analysis.py`, `tests/test_occlusion_confirmatory.py`, preregistration pair, and `docs/evidence/occ_p2_pre_execution_2026-10-17/` compact evidence. Existing simulation/LOS/motion/actor/checkpoint source is unchanged from G0 `6441c1f`; no historical runner/preregistration/result was edited.
- CPU: PUBLIC_CPU 2,364 run, 0 failures/errors, 10 skipped and 5 GPU-only exclusions; OCC-P2 tests 16/16; two actual P1 cells replayed on CPU (512 episodes each, original interval counts preserved). Real CPU process-group tests include a TERM-ignoring grandchild. Logs and source SHA index are in the compact evidence directory.
- Safety: 6-hour GPU wall cap, 600 seconds/cell; actual output disk and tracked-tree/HEAD checked every 2 seconds, terminate the owned process group below 8 GB, at a cap or on a source change. Stop first failed cell, no automatic retry. The old shared-dump-path problem is avoided by unique cell directories and no actor dump; all tracked edits, including this entry, finish before launch. No code or WORKLOG edits during execution.
- Preservation: 1,941 historical manifest members verified unchanged, including all 965 files of the four OCC folders (stopped attempts retained). Pilot baseline has 42,120 unique scene hashes; each new cell must have no overlap. Existing raw remains untracked in main checkout; raw symlinks are not Git inclusion. Compact G0/P1 reports and manifests are copied separately. Main WIP/stash hashes are saved. External backup remains incomplete; disk is approximately 20.6 GB free.
- Next: create the explicitly authorized local commit, run committed-source preflight, then OCC-P2 if PASS. Record outputs only under the new `results/occlusion_confirmatory_v1/OCC-P2` folder and scratch while the tracked tree is frozen. Research results are NOT_TESTED at this pre-execution entry.

## 2026-10-17 — OCC-P2 preflight entrypoint path normalization (before any GPU cell)

- The first real CPU preflight caught a Python 3.8 relative `__file__` path in the committed-file check before any GPU launch. Normalize that one path with `.resolve()`; no hypothesis, analysis, preregistration, frozen runtime or old record changes.
- OCC-P2 focused CPU tests remain 16/16 PASS (`/tmp/occ_p2_cpu_entrypoint_fix.log`); the preceding full PUBLIC_CPU run was 2,364 with zero failures/errors. The follow-up local commit is within the user-authorized pre-execution implementation scope. Next: repeat committed-source preflight and launch only after PASS.

## 2026-10-17 — OCC-P2 independent confirmation completed; RQ1/RQ3 supported, duration equivalence not tested

- Execution: source `5ff285ad053f181c5a1c86dddb2462bb44e6327b`, completed 17:49:13 KST, 2.492696 h wall. All 112 cells / 57,344 primary quota episodes passed; 29,042 batch-tail episodes retained but excluded. No cell issues, motion/swept/wall violations, or OCC-P1 scene overlaps. No OCC-P2 GPU evaluator remains. Code and WORKLOG were frozen during execution; Policy F SHA `f702213936601860995cf61dcc570247e72543b1976e3716055cd8ec5593ad40` and runtime contracts unchanged.
- Results below are OCC-P2 independent confirmation relative to exploratory OCC-P1. Seed numbers 4301–4307 previously used in B remain transparently disclosed. Rates are equal-weight means of 14 seed rates, per post-first-fused-acquisition observation minute.

| Group | Bars | Exposure h | Intervals/min | Observed median / P95 s | Capture / crash / timeout n |
|---|---:|---:|---:|---|---|
| static | 70 | 6.982 | 1.041 | 0.8 / 1.7 | 7143 / 25 / 0 |
| static | 115 | 7.093 | 1.933 | 0.7 / 1.6 | 7092 / 76 / 0 |
| static | 160 | 7.226 | 3.116 | 0.7 / 1.6 | 7001 / 167 / 0 |
| static | 205 | 7.389 | 4.167 | 0.7 / 1.5 | 6862 / 304 / 2 |
| moving | 70 | 7.831 | 3.539 | 0.9 / 2.0 | 7064 / 104 / 0 |
| moving | 115 | 8.392 | 5.886 | 0.9 / 2.0 | 6987 / 180 / 1 |
| moving | 160 | 8.697 | 7.826 | 0.9 / 2.1 | 6774 / 393 / 1 |
| moving | 205 | 9.213 | 9.616 | 0.9 / 2.1 | 6518 / 649 / 1 |

- RQ1 SUPPORTED: 205−70 Static +3.126/min (nominal 95% CI [2.893, 3.359], Holm p=5.03e-13); Moving +6.078/min ([5.790, 6.366], p=2.98e-15). RQ3 SUPPORTED: Moving−Static at 70/115/160/205 is +2.498/+3.953/+4.711/+5.449/min; all four Holm tests pass. All six contrasts have 14/14 positive seed differences. Independent recomputation matched all t/CIs/Holm/sign-flip values. This is a whole-system lineage effect, not isolated speed causality; endpoint inference is not a monotonicity proof.
- RQ2 INCONCLUSIVE_EQUIVALENCE_NOT_TESTED, as preregistered: no justified margin. Observed duration quantiles are censor-selected; FOV exit is not geometry restoration. Five-second risk sets are empty in all eight groups, hence NOT_ESTIMABLE, not evidence of impossibility. Censor-aware 1/2 s bounds, cause-specific competitors, incident-only summaries and actual-geometry-restoration reacquisition are preserved in analysis.json and the report. Eventual fused resumption is 100% conditional on geometry restoration, including the preceding-frame-loss subset, not unconditional recovery or persistent physical identity. Safe abort as an independent endpoint is NOT_RECORDED.
- Raw root: `../aerial_gym_simulator/results/occlusion_confirmatory_v1/OCC-P2`. Manifest 1,406/1,406 members verified, SHA `c5cd1dbc160122d444119af255fee450405c7d3373025cad6f866d5c0a0cfc68`; analysis SHA `bc4570abb7e757a046a4628b94db006c8356f83ac44d001cccde0d0d48560465`. All 1,941 historical manifest members and seven manifests reverified unchanged. Main HEAD, three WIP files and stash exactly match the pre-execution record. All stopped attempts remain preserved. External backup NOT_COMPLETED; raw remains untracked and will not be added automatically by merge/symlink.
- Post-run free space 19.2266 decimal GB, above the 8 GB guard. Compact evidence and generated full tables: `docs/evidence/occ_p2_confirmatory_2026-10-17/REPORT.md`, `summary.csv`, copied analysis/manifest/receipts and SHA index. These completion records and this appended entry remain uncommitted for review; no merge or push. No further runtime/source changes or new tests were needed after the completed measurement.
- Proposed next package, not executed: external backup once destination is supplied; then CPU-only matched-scene / same-pre-loss-prefix feasibility for acquired targets, 1–2 s natural occlusions and separately constructed 5 s geometric stress scenes. Review candidate `motar_eval/recovery_scenarios.py`, `tools/recovery_scenario_audit.py`, `tests/test_recovery_scenarios.py` and a new dated plan before implementation. Gates: deterministic prefixes, physical LOS/time checks, no-occlusion noninterference, sensor-only online inputs, unchanged tracker 5 s expiry/898-D actor, and capture/crash/timeout/safe-abort design. No additional GPU, PPO, Belief/Planner implementation, merge, push, or deletion.
- Additional recorded diagnostics (not cell-integrity failures): offline/online centre-box 4 disagreements and offline/mesh probe 3 among 2,320,985 quota frames; rendered-positive/geometric-full-proxy 109/122,185 and rendered-zero/clear-in-view 86/1,568,239. Primary offline LOS analysis is unchanged. Preserve discrepancies and inspect boundary/tolerance on CPU before any next experiment; no zero-error renderer equivalence claim.
- Bounded CPU follow-up resolved diagnostic disagreements across five unique frames: four grazing LOS boundaries and one FOV boundary. Alternate recorded labels changed three duration boundaries by one 0.1 s frame, with no interval-count/exposure changes; all six frequency contrasts unchanged. Original raw and analysis retained unchanged.

## 2026-10-17 — OCC-P2 completed evidence committed under the user Git traceability protocol

- The user now requires local commits after approved work is complete and verified. This supersedes the previous per-commit confirmation requirement for approved local work; push and main merge still require separate approval. The preceding temporary uncommitted status is closed by the commit containing this entry.
- Scope: this worktree's appended `WORKLOG.md` and exactly nine compact text files in `docs/evidence/occ_p2_confirmatory_2026-10-17/`: `REPORT.md`, `summary.csv`, `index.json`, `analysis.json`, `RAW_MANIFEST.json`, `launch_receipt.json`, `run_report.json`, `preservation_after.json`, `post_run_cpu_audit.json`. Source/measurement commit stays `5ff285ad053f181c5a1c86dddb2462bb44e6327b`. Historical raw/manifests and Policy F are untouched; raw is not staged.
- Verification before staging: compact SHA index and copied original reports; 1,406 new / 1,941 historical raw members, policy checkpoint, main WIP/stash; eight summary rows and frozen six-contrast/RQ decisions; OCC-P2 focused CPU tests; actual staged diff/paths and whitespace. CPU logs are retained in scratch. No further GPU run or scientific endpoint change.
- Next: persist the shared local-commit and session-handoff policy in the canonical agent instructions. External backup still needs a destination; Recovery scenario implementation remains proposed and unapproved.
- Commit-time verification result: PASS for all 3,347 raw members (1,406 current + 1,941 historical), eight compact SHA bindings, five byte-identical copies, main WIP/stash and Policy F. Focused CPU tests 16/16 PASS (`/tmp/occ_p2_result_commit_cpu.log`).

## 2026-10-17 — Shared Git traceability and session deadline protocol adopted

- User directive: completed verified authorized research units must be locally committed after actual diff review and explicit-path staging. This applies to approved read-only audit reports too. New GPU work, PPO, main merge and remote push are not authorized by this directive.
- Files: `AGENTS.md`, `docs/OPERATIONS.md`, new `docs/research_git_traceability_protocol.md`, and this appended worktree `WORKLOG.md`. Frozen `CLAUDE.md` and root `OPERATIONS.md` remain byte-identical; the canonical AGENTS instructions explicitly supersede their older per-local-commit approval wording. No runtime, preregistration or historical raw edits.
- Persistent rules: scope-specific commits; no broad staging, user WIP/stash or checkpoint inclusion; pre-run source/preregistration commit, all tracked files/HEAD frozen during GPU work, separate post-run result commit; mandatory final Git Traceability block; local-versus-remote visibility stated accurately. Skill suggestions for push/revert/concurrent tracked edits are overridden by the user protocol.
- Validation: existing branch policy tests 4/4 PASS, canonical docs 25/25 PASS, public docs link/path checker PASS, staged diff/explicit paths and whitespace reviewed. No new mirrored tests or GPU execution. Base for this policy unit: `ceedc52dd9d057a5e5958594076c1bcdcf8efb69`; completed OCC-P2 result commit: `ceedc52dd9d057a5e5958594076c1bcdcf8efb69` (its parent/source base `5ff285ad053f181c5a1c86dddb2462bb44e6327b`).
- Session closeout: for a known five-hour session reserve roughly its final hour; check time between units and complete verified commits plus an explicit handoff before the limit. The actual service quota deadline is not exposed here, so no exact remaining-time claim is made. No owned GPU/evaluation process remains and no further long work is started. No completed authorized work is intentionally left uncommitted.
- Resume here: first open `docs/evidence/occ_p2_confirmatory_2026-10-17/REPORT.md`, section "Proposed next package". The next research decision is approval of the CPU-only matched-scene/pre-loss-prefix scenario package; implementation and extra GPU remain unapproved. External backup is still NOT_COMPLETED pending a user-supplied destination. Preserve all raw, WIP and stash.
- Local scope: this policy is committed on `codex/mt-p1`; main and other worktrees are not silently modified. It becomes visible in GitHub only after an explicitly authorized push. Worktree tracked files will be clean after this commit; two pre-existing untracked raw symlinks remain intentionally preserved.

## 2026-10-17 — EQ-0 independent environment audit completed; no environment change

- Authorization: read-only audit of the actual OCC-P2 environment, new evidence/analysis/WORKLOG and local commit. No EQ-1 experiment, simulator/GPU, Recovery Scenario/Belief/Planner, PPO, push, main merge, overwrite or deletion. Base `7cea3c52d8c8d7ab6dbeef5fae6e929acfe279a2`; preceding `ceedc52`/`7cea3c5` retained. Measurement source `5ff285ad053f181c5a1c86dddb2462bb44e6327b` remains authoritative; 45 source/config/asset/protocol files match its Git blobs exactly.
- Files: new `docs/evidence/eq0_environment_audit_2026-10-17/` (35 small text files: four required audit/issue/matrix/EQ1-plan documents, provisional hypothesis clarification, source/SHA/validation records and independent CPU readers) and this appended worktree WORKLOG. Exact 36-path list is `CHANGED_FILES.txt`; audit bytes are bound by `index.json`. No existing runtime, preregistration, raw/manifest or checkpoint edit.

| Domain | EQ-0 verdict | Main boundary |
|---|---|---|
| EQ-G1 geometry/physics/UAV dynamics | LIMITED_VALIDITY | PhysX pursuer, XY/yaw policy plus altitude PI; virtual planar target; active motor RK4 algebra FAIL; global passability/convergence NOT_TESTED |
| EQ-G2 rendering/camera/LiDAR/occlusion | LIMITED_VALIDITY | Calibrated camera-depth→LiDAR registration FAIL; ideal yaw-only RGB-D, inactive perturbations, full silhouette/hardware NOT_TESTED |
| EQ-G3 perception/tracker/GT/control | LIMITED_VALIDITY | Recorded flag algebra/width/expiry and bounded G0 PASS; realistic redetection/identity, dynamic GT/RMS proof and safe abort unqualified |
| EQ-G4 experimental validity/reproducibility/safety | LIMITED_VALIDITY | Precommitted frozen-loop quota inference preserved; complete runtime/state replay, collision-free capture and new H-R effects NOT_TESTED |

- Independent counterexamples: linear angle→pixel versus pinhole mapping gives 3.4109° / 5.8164 px error at a 20° fixture; camera-origin reuse adds −0.10 m range error. Motor plus-error stages fail classical RK4, but actual dt=.01/tau=.04 composite gain .2214 is close to nominal exact lag .2211992, limiting current severity. Riskcap's 2 m/s cap floor does not enforce stopping clearance; capture wins same-step crash. All are scoped findings, not retrospective relabeling of OCC.
- Actual control/sensing: 100 Hz PhysX/Lee versus 10 Hz policy/altitude loop/consumed sensors, actor Z overwritten but retained in auxiliary previous-action history; no actual hard 45° or 2.5 m/s speed bound. Camera160×90 RGB-D, analytic target, LiDAR72×4/12 m; configured noise/dropout magnitudes inactive. Raw camera validity equals ≥2 rendered pixels on all 2,320,985 quota frames. LiDAR-only validity187,114 frames; 41 Moving track expiries follow51misses (all-cause, not5sprimarygeometricspells). Source structural actor/critic separation is not a full dynamic GT-leak or normalization-invariance test.
- Population audit: 57,344 quota episodes =55,441capture/1,898crash/5timeout; retained tails29,042. Earlier raw result.json legacy snapshots total57,475 =55,478/1,997/0 and differ in96cells; their cause/governor diagnostics must not be combined with quota denominators. OCC-P2 analysis correctly uses joined quota ledgers. RQ1/RQ3 remain SUPPORTED; RQ2 INCONCLUSIVE_EQUIVALENCE_NOT_TESTED.
- User clarification recorded during audit: H-R1 Target Tracking Continuity, H-R2 Safe Target Approach, H-R3 Contribution of Active Visibility Control are PROVISIONAL — NOT PREREGISTERED — EFFECT NOT_TESTED. Each issue is mapped conditionally. OCC-P2 may inform design, never independent confirmation of the new algorithms. Current F uses LiDAR+synthetic RGB-D; long-term camera-only is a separate candidate contract, not achieved by keeping F unchanged.
- Verification: four standalone NumPy/stdlib readers import no simulator/production math; six replay outputs match preserved computations exactly. Independent closed-form counterexamples reproduced. Package validator PASS: 45 source blobs,560 bound metadata files,112cells/57,344episodes/2,320,985frames,50 local document links; 3,347 current+historical raw SHA members verified in the full preservation pass. Policy F hashed without loading; main HEAD/WIP/stash match baseline. Public docs checker and staged whitespace/path checks PASS. No full PUBLIC_CPU rerun needed for this documentation/read-only evidence unit.
- EQ-1 is PROPOSAL ONLY: CPU independent projection/motor/KF/dataflow/connectivity oracles; then separately approved instrumented GPU qualification capped at a proposed1GPUh total, no algorithm experiment. Compute/engineering estimates are explicitly unmeasured. Review the actual EQ-0 findings and intended sensor/plant assumptions before deciding any EQ-1 work or correction diff.
- Session handoff: completed in this bounded audit unit; no owned GPU/simulator process remains. Next action: review `docs/evidence/eq0_environment_audit_2026-10-17/EQ1_VALIDATION_PLAN.md` to choose an approved CPU qualification package. No implementation or new GPU follows automatically. External backup remains NOT_COMPLETED pending destination; all local raw, failed attempts, main WIP and stash retained. Local commit only, GitHub not updated.

## 2026-10-18 — EQ-1A/B/C CPU independent validation completed; frozen environment unchanged

- Authorization: user approval "MOTAR — EQ-0 검토 완료 및 EQ-1 CPU 독립 검증 승인" (validation only; independent CPU oracles and tests allowed; no sensor/physics/controller/Policy F/OCC source edits; FAILs and counterexamples preserved; no threshold relaxation; corrections only as separate opt-in lineage proposals; local commit; no push/merge; EQ-1D contract reported but not run). Base `197b79414dddbd3bd3fcecb51f46ddc7677873ce`; EQ-0 commit `197b794` and earlier history retained. Every exercised production path equals measurement source `5ff285ad053f181c5a1c86dddb2462bb44e6327b`. Session start 2026-10-17 23:51 KST; quota deadline not exposed; closed about 00:50 KST.
- Files: new `tools/audits/eq1_{common,geometry_reference,motor_reference,scene_feasibility,flight_envelope,tracking_reference,information_flow,build_index}.py`, new `tests/test_eq1_{geometry_reference,plant_reference,tracking_reference,information_flow}.py`, new `docs/evidence/eq1_validation_2026-10-18/` (REPORT, SENSOR_CANDIDATES, EVALUATION_CONTRACT, EQ1D_GPU_CONTRACT, seven JSON/CSV records, index.json), and this entry. Production code runs unmodified by path inside a context that restores `sys.modules` and `os.environ`; references never import it.

| Package | Current implementation (production executed) | Proposed correction (reference code only) |
|---|---|---|
| A1 column→bearing | FAIL 5.8164 px / 3.4109° at 20° (pinhole 48.8164 vs column 43); worst 6.1891 px at 25° | PASS ≤ 0.49999 px |
| A2 common origin | FAIL −0.0998 m on axis, −0.0998…+0.0614 m off axis | PASS 2.1e-7 m (SE(3) + chord) |
| A3 vertical | conservative envelope PASS; per-elevation FAIL | — |
| A4/A7 radius, camera range | FAIL LiDAR −0.050 m; camera centre range +0.0445…+0.0585 m; camera direction PASS ≤ 0.10 px | LiDAR term PASS |
| A5 occlusion labels | FAIL 3/11 fixtures; scale loss possible from 12.75 m, certain from 23.0 m | design only |
| A6/T3 identity | FAIL: target-absent bar accepted, age reset; 100/100 accepts keep a track alive 10 s | NOT_TESTED |
| M1–M3 motor | RK4 algebra FAIL (0.2214 vs 0.1812667); order 2.84/2.91/2.95 (< 3.5) FAIL; fixed-step τ_eff 0.039959 s | ZOH τ=0.04 PASS (−0.091 %); naive sign flip FAIL (−18.1 %, 0.050 s motor) |
| B2 speed/tilt (2,302,287 normal frames) | tilt > 45° in 951 frames, max 91.0°; last pre-crash frame median 1.96–1.98 m/s with 97.4 % negative stopping margin | — |
| B3 URDF | 3-D FAIL (visual sphere +0.010 m vertical), XY PASS; rotors NOT_TESTED; 40/40 bars visual = collision | — |
| B4 passability | 57,344/57,344 quota scenes certified kinematically connected (body); reserve tier 4 UNRESOLVED; dynamic NOT_TESTED | — |
| B5 riskcap | FAIL −0.8755 m at 0.1 m / 2 m/s (1.3255 m needed); fidelity PASS | existing `stopcap` PASS (untrained with F) |
| C1/C2 firewall, RMS | static PASS; module-level dynamic PASS (bitwise, 898-D); checkpoint `f7022139…`, RMS digest `642fc9f7…` eval-invariant PASS | task-level → EQ-1D |
| T1/T2/T4 tracker | KF PASS (5.4e-7); 5 s expiry on 51st miss PASS; range-only covariance FAIL (tangential 1.0→0.022) | opt-in `NAVRL_LIDAR_RANGE_ONLY_UPDATE` PASS |
| C4/C5 | camera loss 19.4 %: FOV 69.6 %, geometric 30.4 %, LiDAR-only fused 42.7 % of losses; quota vs legacy membership differs 112/112, counts 96/112 | — |

- Refuted: "NAVRL_MAX_TILT_DEG = 45° bounds the state" rejected: 951 normal frames above 45°, max 91.0°. "The centre-in-FOV flag marks camera availability" rejected: 279,596 camera-valid frames with the centre outside the frustum (edge views). "Quota and legacy populations differ only in counts" rejected: membership differs in all 112 cells. "The motor composite is low-order" rejected: global order 3 by cancellation, though not RK4.
- Verification: EQ-1 tests 29/29 PASS; final PUBLIC_CPU 2,393 run / 0 failures / 0 errors / 10 skipped / 5 excluded (log `/tmp/claude-1000/.../scratchpad/public_cpu_final.log`). The first full run had 10 failures / 21 errors caused by this package's helper leaking stub `aerial_gym` modules and receipt variables into later tests; fixed by the restoring context and a leak test, then 2,392 and 2,393 PASS. Public docs checker PASS. All seven records regenerated twice: byte-identical. OCC-P2 raw manifest 1,406/1,406 members unchanged (`c5cd1dbc…`); Policy F `f7022139…` unchanged; main HEAD `cb644bb`, its three WIP files and stash `23ddb33` untouched; main-checkout `__pycache__` folders predate this session. Free disk 18 GB.
- Decision: overall EQ-1 verdict stays LIMITED_VALIDITY. Historical OCC/KROC results stand as whole-system results; calibrated fusion, identity, silhouette occlusion, hard safety bounds and plant convergence are not qualified. Proposed opt-in lineages (not implemented): E-L0 evaluation telemetry, P-L1 motor ZOH, S-L1 calibrated fusion, G-L1 stopping-safe governor.
- Next: user review of `docs/evidence/eq1_validation_2026-10-18/REPORT.md` and the EQ-1D contract (`EQ1D_GPU_CONTRACT.md`: 8 processes, per-process caps 20–30 min, expected 0.5–1.0 GPU-h NOT_MEASURED, stop below 8 GB). No EQ-1D, Recovery Planner, PPO, lineage implementation, push or merge follows automatically. External backup still NOT_COMPLETED.

## 2026-10-18 — EQ-1D implementation committed before the official GPU run

- Authorization: user approval "MOTAR — EQ-1D GPU Qualification 승인 및 후속 환경 수정 우선순위" (environment qualification only; no Recovery Planner, PPO or H-R confirmation; known EQ-1A/B/C FAILs not fixed; integrity failures stop the run, qualification FAILs do not; no total GPU budget, per-process watchdogs; GPU memory cap from measured free memory; stop below 8 GB disk; tracked tree frozen during the run; separate result commit; no push/merge). Session start 2026-10-18 01:00 KST.
- Preregistration committed first: `0a92e76` (`docs/plans/eq1d_qualification_v1.{json,md}`): D1 24 fixtures × dt 10/5/2.5 ms, D2 32 scenes × 3 attitudes × with/without bars, D3 task-level firewall N = 4/1/2/128, gates and stop rules.
- Implementation (this commit): `motar_eval/eq1d_telemetry.py` (substep recorder for `env_manager.set_physics_step_callback`, call-through motor-reference tap, perception snapshot/restore), `tools/eq1d_fixture_launcher.py` (D1 scripted controller commands through `sim_env.step`; D2 root-state placement, Warp refit, production camera/LiDAR/perception on the rendered frames; D3 the rl_games player as runner.py builds it, branches with replayed sensors), `tools/eq1d_run.py` (preflight, per-process watchdog, launch-time GPU memory cap, disk/output limits, manifest), `tools/eq1d_analysis.py` (CPU gates against independent references), `tests/test_eq1d_qualification.py`.
- Development smoke runs (scratch only, never evidence): fixed mechanics only — the orchestrator's PATH lacked the env's ninja (gymtorch build), RMS lookup by buffers, `player.get_batch_size` as in `BasePlayer.run`. One fixture-implementation bug was found and fixed: the "corner" contact placement put the travel line 0.39 m clear of the bar; it now passes through the bar's near corner as the plan states. The smoke also showed open-loop yaw drift under combined lateral commands, so fixture 22 may still not touch the bar; it stays as preregistered (no further placement change). D1-K1's geometric contact is SAT separation <= 0.004 m (2 × PhysX contact_offset 0.002 m, the plan's own tolerance), documented in the analysis docstring. No gate or fixture changed. Full 8-process smoke: 165 s GPU, peak 5,446 MiB (N = 128), 13 MB.
- CPU verification: EQ-1D tests 12/12; PUBLIC_CPU 2,405 run / 0 failures / 0 errors / 10 skipped / 5 excluded; pyflakes clean except the intentional `isaacgym` import. Next: official run `EQ1D-R1` with `tools/eq1d_run.py run --approved-commit <this commit>`; tracked tree frozen until it ends.

## 2026-10-18 — EQ-1D GPU qualification EQ1D-R1 completed; environment unchanged

- Run `EQ1D-R1` on approved source `d5877703038737fc0878b7487369d0ab46dfaab0` (prereg `0a92e76`), 01:36:07–01:38:52 KST, tracked tree frozen during the run. 8/8 processes completed with no integrity stop. Raw `../aerial_gym_simulator/results/eq1d_qualification_v1/EQ1D-R1`, 33 manifest members, `RAW_MANIFEST.json` `e28dfc68531b559161bbbc217e541917e696b0960837c3418e71f6115efb4b22`. Measured: 164.9 s GPU wall (0.046 GPU-h), 12.97 MB, peak 5,446 MiB (N = 128) under the launch-time cap 7,250 MiB (8,192 − 430 in use − 512 reserve), disk 19.27 → 19.26 GB. Development smoke total 231.3 s / 15 MB (scratch). All raw outputs byte-identical to the full smoke run: the simulator is bitwise deterministic run to run.

| Batch | PASS | FAIL | Not tested |
|---|---|---|---|
| D1 dynamics | T1 periods, M1 motor fidelity, M2 gain within 0.1 % of exact lag, H1 hover 1.7e-6, B1 braking within riskcap model, K1 contact onset (one substep after SAT ≤ 0.004 m) | C1 dt convergence (first order, 5v2.5 0.0098–0.0265 m, 2/20 pass), V1 diagonal direction −18° (yaw drift), A1 tilt 90.8° after oblique contact | K1 fixture 22 (yaw drift, no contact) |
| D2 sensors | R2 native 40×24 depth (4.7e-5 m), S1 scale counts exact, N1 9/9 camera negatives, T1, Y1 yaw-only mount, A1 direction ≤ 0.13 px | R1 precision (0 mask mismatches; depth 3.3e-4 m float32), R3 delivered depth (2.3 % > 5 cm, max 7.3 m, bilinear 40×24 upsampling), L1 precision (1/9,216 at 1.25e-4 m), F1 fusion (−0.1 m bias, phantom −4.6/−7.2 m, carve-out false clear 2.8 m), A1 range +0.045–0.051 m, O1 3/23 (range-vs-FOV, centre-visible partial, rim gap), N2 7/7 false association | hardware camera realism |
| D3 firewall | F1–F4 bitwise actor rows and deterministic actions (all, permuted, subset, reset), P1 positive control, R1 RMS `642fc9f7…`, T1 zero-step delivery, B1 N = 1/2/4/128, S1 | — | historical-state replay |

- New problems (not fixed): delivered depth is a 40×24 render bilinearly upsampled (phantom obstacles at bar edges); the target-like carve-out deletes a real bar 0.53 m in front of the target (2.8 m false clear); open-loop yaw drift under combined lateral commands (−17.8° … −131°); first-order dt dependence with altitude drift −0.039 m / 6 s at 10 ms; range exit conflated with FOV exit; float32 kernel precision 1e-4–3e-4 m.
- Refuted: "the 0.01 m dt-convergence gate holds for the current plant" — rejected, 18/20 fixtures 0.0103–0.0265 m. "Fused scan never reports an obstacle farther than LiDAR measured" — rejected, S14 +2.8 m.
- Correction: EQ-1's note that stopcap was "never evaluated with Policy F" is wrong (2026-09-02 preregistered ep25000 stopcap screen); recorded in the EQ-1D REPORT, EQ-1 record left as committed.
- Evidence: `docs/evidence/eq1d_qualification_2026-10-18/` (REPORT, LINEAGE_DIFFS, eq1d_analysis.json byte-reproducible, run_records copies, preservation_after.json, index.json). Preservation after the run: EQ1D-R1 33/33 and OCC-P2 1,406/1,406 members verified; Policy F unchanged in both checkouts; main HEAD `cb644bb`, its three WIP files and stash `23ddb33` identical to the pre-run record.
- Decision: overall environment suitability stays LIMITED_VALIDITY for dynamics and sensors; the declared GT firewall/RMS and run-to-run determinism now PASS at task level. Next: the user's re-judgement, then E-L0 → S-L1 → P-L1 → G-L1 → camera lineage proposals (`LINEAGE_DIFFS.md`), each separately approved. No Recovery Planner, PPO, H-R confirmation, push or merge.

## 2026-10-18 — E-L0 evaluation-only lineage implemented (pre-run commit)

- Authorization: user approval "MOTAR — EQ-1D 결과 검토 및 E-L0 평가 계보 개발 승인" (E-L0 code, evaluation contract, independent CPU tests, small GPU non-interference validation, local commits; no S-L1/P-L1/G-L1 production change, no Recovery Planner, PPO or H-R confirmation; push/merge not approved). The environment problems found by EQ-1A/B/C/EQ-1D are registered as the core environment issues (fusion/origin, target-absent false association, 160×90 depth interpolation, carve-out deleting real obstacles, range-only covariance, motor maths and dt convergence, yaw drift and attitude response, collision detection vs evaluation end time, centre LOS vs silhouette). Session start 01:54 KST.
- Preregistration `37e6b19` (`docs/plans/e_l0_evaluation_lineage_v1.{json,md}`), plus amendment 1 in this commit (`..._amendment1.md`). The pre-commit CPU suite showed that hooking E-L0 into `kroc_eval_adapter.py` breaks the frozen OCC-P2 contract test `test_preexisting_cpu_event_contract_is_unchanged`, which requires the adapter to stay byte-identical to the OCC G0 commit. Those uncommitted edits were reverted and the test was left unchanged. E-L0 now attaches at runtime to the adapter instance (`motar_eval.e_l0.attach`), with the same hooks, switch, records, fixtures and gates. No simulator/task/perception/adapter/controller source is modified (adapter byte-identical to `5ff285a`).
- Files: `motar_eval/e_l0.py` (recorder, pure label functions, contact chain, call-through association capture, runtime attach), `motar_eval/e_l0_kernels.py` (Warp centre-ray query), `tools/e_l0_launcher.py` (V1 label scenes, V2 contact fixtures, V3 P0/P1/P2 closed-loop digests), `tools/e_l0_run.py` (watchdogged orchestrator with an in-run non-interference stop), `tools/e_l0_analysis.py` (independent oracles), `tests/test_e_l0.py`, `docs/plans/correction_lineages_plan_v1.md` (S-L1/P-L1/G-L1 minimal change plans, not approved), this entry.
- Development smoke (scratch only, not evidence): mechanical fixes were a quaternion broadcast and a module-scope Warp kernel. Static N = 8 P0/P1/P2 had identical digests on all 14 keys over 600 steps. E-L0 frames are byte-identical between adapter-hook and runtime-attach versions. V1 labels/provenance matched the oracles (7 bar-only accepts FALSE, A1 CORRECT, A2 FALSE, A3/A4 NONE). V2 contacts equal the independent recorder and lie in the SAT window. A natural closed-loop false association appeared (1 of 451 accepts in the smoke).
- CPU verification: E-L0 tests 13/13; PUBLIC_CPU 2,419 run / 0 failures / 0 errors / 10 skipped / 5 excluded; docs checker PASS. Next: official `EL0-R1` with `tools/e_l0_run.py run --approved-commit <this commit>`; tracked tree frozen during the run.

## 2026-10-18 — E-L0 GPU validation EL0-R1 completed; all 14 gates PASS; environment unchanged

- Run `EL0-R1` on approved source `79d65b6fa51b4de1d09ece7cf60b6c1941f02005` (prereg `37e6b19` + amendment 1), 02:24:03–02:32:21 KST, tracked tree frozen. 11/11 processes, no integrity stop. Raw `../aerial_gym_simulator/results/e_l0_evaluation_v1/EL0-R1`, 99 members, manifest `bbc7365e2bf6b638c71e6aaa26518143a7bac22849b99cd3bfa86461ed45f723`. Measured 497.9 s GPU (0.138 GPU-h), peak 5,440 MiB under the launch-time cap 7,011 MiB, 35.05 MB, disk 19.23 → 19.20 GB.

| Gate group | Result |
|---|---|
| E0-N1…N6 non-interference (P2/P1/P0, static N8 600, moving N8 600, static N128 320 steps) | PASS, 0 differing steps on observations, actions, trajectories, outcomes/resets, RMS, sensors, tracker; bulk result.json identical (N128); OCC trace identical P1/P2 |
| E0-L1…L3 labels vs independent oracles (V1, 36 scenes) | PASS: 27/27 silhouette classes and counts; 9 accepts provenance-correct (7 bar-only FALSE, A1 CORRECT, A2 FALSE); camera provenance exact |
| E0-C1 contact chronology (V2) | PASS: equals the independent substep recorder; SAT window |
| E0-C2/C3 episodes and centre ray (V3 P2) | PASS: outcomes equal the launcher; collision-free consistency; causes; safe_abort NOT_IMPLEMENTED; 36,189 frames 100 % vs offline LOS |
| E0-T1/T2 timing, tracker | PASS |

- Validation-run counts (not population rates): captures all collision-free (123 / 93 / 1,011); capture-with-contact 0; crashes 1 / 9 / 27 (contact, plus 1 below height); LiDAR accepts correct/false 450/1, 287/73 (moving), 3,987/17; camera false detections 0. The EQ-1D 7/7 bar-only accepts remain a known fixture failure, not a rate. E-L0 resolves EQ-1D's S08/S12/S14 classification gaps (RANGE_EXIT/PARTIAL/CENTRE_ONLY).
- Preservation: EL0-R1 99/99, EQ1D-R1 33/33, OCC-P2 1,406/1,406 verified; Policy F unchanged; adapter byte-identical to `5ff285a`; main HEAD `cb644bb`, three WIP files and stash `23ddb33` identical to the pre-run record.
- Push readiness (not pushed): 40 commits not on any remote ref; no secret-like content; no checkpoint or raw binaries tracked (largest tracked evidence 3.7 MB OCC-P2 analysis.json; compact `results/*` JSON records from earlier packages are tracked); the branch's `.gitignore`/`WORKLOG.md`/`presentations/README.md` are committed branch content, not the main-checkout WIP (hashes differ); new evidence files contain local absolute paths. Push of `codex/mt-p1` needs separate approval.
- Next: user decision on S-L1 sensor fixes (`docs/plans/correction_lineages_plan_v1.md`) and on the push. No S-L1/P-L1/G-L1 production change, Recovery Planner, PPO, H-R confirmation, push or merge was done.

## 2026-10-18 — Correct the official sensor contract to RGB-D Camera + LiDAR; historical evidence preserved

- Authority: the user's explicit official correction. Camera-only / LiDAR-free final goals and a
  pending single-RGB versus RGB-D choice were unsupported assistant interpretations, not user
  requirements. They are withdrawn for current and future work. Frozen Policy F's 898-D actor,
  RGB-D measurements, LiDAR and fusion remain the baseline; no production code changed here.
- The new dated amendment explicitly supersedes the mistaken roadmap clauses in EQ-0, EQ-1,
  EQ-1D, correction plan v1 and the old WORKLOG entries (parent lines 20632 and 20686). All original
  evidence/preregistration bytes and earlier log entries are preserved. Current AGENTS, PROJECT
  and ARCHITECTURE link the authoritative sensor contract rather than requiring historical rewrites.
- S-L1 improves fusion correctness/reliability. Per the user, only S-L1A obstacle depth / target-like
  carve-out production modification is approved. B pinhole/SE(3), C false association/identity/
  covariance and D silhouette/measurement validity remain planned and require separate approval.
  This documentation unit implements none of them; it starts no GPU, PPO or Recovery Planner.
- H-R1/H-R2/H-R3 remain PROVISIONAL — NOT PREREGISTERED under RGB-D + LiDAR. H-R3 shares sensor
  capabilities/information access, predictor and pre-intervention state/history across arms;
  observations may diverge after viewpoint interventions. OCC RQs are distinct; existing OCC data
  are design evidence, not confirmatory algorithm tests. Existing qualification PASS/FAIL scopes
  and numerical outcomes are unchanged. Evaluation-only geometry/provenance stay outside online
  tracking/control; legitimate RGB-D depth is retained, not replaced by an oracle.
- Changed files: `AGENTS.md`, `PROJECT.md`, `ARCHITECTURE.md`, `docs/SENSOR_CONTRACT.md`,
  `docs/plans/correction_lineages_plan_v2.md`,
  `docs/plans/sensor_contract_amendment_2026-10-18.md`,
  `docs/plans/sensor_contract_amendment_2026-10-18.validation.json`, `WORKLOG.md` (append only).
- Verification: canonical docs 25/25, branch policy 4/4, public-doc checker PASS; changed-document
  local links, parent-bound historical references and diff whitespace checked before commit.
  Independent read-only SHA rechecks: 2,054 runtime/test files, 101 historical evidence files,
  10 raw manifests and 3,479 manifest members; zero mismatch. Both Policy F copies retain
  `f702213936601860995cf61dcc570247e72543b1976e3716055cd8ec5593ad40`. Main HEAD `cb644bb`,
  three user WIP files and stash `23ddb33` remain unchanged. Compact checks and exact bindings
  are in the validation JSON; no checkpoint was loaded or raw modified.
- Git: local documentation unit on `codex/mt-p1`, parent
  `183a333bd01c0124a95ae379dba0a8509aebc999`. Existing conditional research-branch push permission
  is preserved subject to its previously approved history/security checks; no fresh push clearance
  is claimed from the old WORKLOG scan. No push or main merge is performed. Existing untracked
  `results/mt_p1_precision_v1` and `results/occlusion_pilot_v1` raw symlinks remain untracked;
  merge does not add their contents. No external backup was established by this task.
- Next: continue only the approved S-L1A technical scope under the fusion contract. Before any
  later authorized publication, verify the applicable branch/history/security prerequisites against
  its intended HEAD. This documentation unit leaves no owned process running or incomplete work.

## 2026-10-18 — Preregister S-L1A obstacle-depth/carve-out correction before oracle and implementation

- User authorizes S-L1A implementation, CPU validation and bounded GPU canary, then a result commit;
  conditional ordinary push of `codex/mt-p1` follows a fresh full-unpublished-history inspection.
  No B/C/D, plant/governor correction, PPO, Recovery Planner, main push/merge or history rewrite.
- Audit `183a333..289fd807`: exactly eight documentation paths, +523/−5; no runtime Python, URDF,
  controller, detector, perception, adapter or E-L0 function changed. The new preflight audit lists
  every path. Existing superseded camera-only roadmap wording stays historical; no active sensor
  preregistration requires that goal. New-lineage measurement does not amend old OCC/EQ designs.
- Files: `docs/plans/s_l1a_v1.md`, `docs/plans/s_l1a_v1.json`,
  `docs/evidence/s_l1a_2026-10-18/PREFLIGHT_AUDIT.md`, `WORKLOG.md` (append only).
  Gates fixed before implementation: independent first-hit pixel depth, foreground retention in
  S14, conservative uncertainty handling, exact OFF/historical digest equality, E-L0 ON-path
  non-interference; ON behavior is environment robustness, not an algorithm improvement.
- Preservation baseline: Policy F SHA unchanged; 2,054 runtime/test sources, 101 historical
  evidence files, 10 raw manifests / 3,479 members verified; main WIP3/stash unchanged. Scratch
  `/tmp/motar_s_l1a_20261018/preservation_before.json`, SHA
  `1a477204762289eb8d2e8dc0ccd4df051dc02e6810f71c46853cb5cb84d13659`.
- Validation: JSON parse, local links, diff and approval scope reviewed before commit. No S-L1A
  code or GPU measurement exists yet. Next is the independent float64 CPU oracle, committed before
  production implementation. Start around 03:20 KST; quota timer is unavailable; conservative
  wrap-up by 07:20 KST with time reserved for verification, commits and handoff.

## 2026-10-18 — S-L1A independent float64 CPU oracle verified before production implementation

- Preregistration `d1c3f10` remains unchanged. Files: `tools/audits/s_l1a_reference.py`,
  `tests/test_s_l1a_reference.py`, `WORKLOG.md` (append only). No production sensor import or edit.
- Independent normalized pinhole rays, slab box intersections, stable quadratic sphere roots and
  first-hit labels use NumPy float64. Eight ±0.01 px neighboring object-label checks identify
  robust pixels. The carve oracle uses current camera-pixel minimum depth, zero inward tolerance,
  narrow modeled angular support and the fixed 0.55 m upper window; no tracker/semantic GT input.
- CPU tests 17/17 PASS and four exact self-checks PASS. Hand cases include oblique slant range,
  parallel/inside/negative rays, two-depth interpolated phantom surfaces and false-clear,
  no-hit false-positive, a thin obstacle missed on 40×24 rays, foreground retention, angular/range
  boundaries, invalid/no-camera/no-return abstention, input immutability and RNG non-interference.
  `CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 .../aerialgym/bin/python -B tests/test_s_l1a_reference.py`;
  the same interpreter runs `tools/audits/s_l1a_reference.py --self-test`. Diff reviewed/check PASS.
- No GPU, PPO or runtime correction yet. Next: S-L1A-only detector/perception helper and CPU
  regression against this committed independent oracle, then a separate code commit before canary.

## 2026-10-18 — S-L1A amendment 1 repairs historical comparison seeds before GPU measurement

- During launcher preparation, the preserved E-L0 plan/metadata showed static seed 4501 and moving
  seed 4502, rather than the shared 4401 assumed in S-L1A v1. Exact historical digest comparison
  requires matching configurations. No S-L1A GPU process or measurement has occurred.
- New `docs/plans/s_l1a_v1_amendment1.md` and `.json` override only closed-loop seeds by config;
  sensor fixtures retain 4401. Original preregistration bytes, gates, N8/600 steps/160 bars,
  runtime correction rules, watchdogs and verdicts remain unchanged. No performance-based choice.
- Files: those two amendment files and this appended WORKLOG entry. JSON parse and local links
  checked; exact historical process seeds verified against the committed E-L0 plan. Next: finish
  implementation/CPU validation, then commit all source before the GPU canary.

## 2026-10-18 — S-L1A recovered runtime, tests and runner committed after CPU validation

- Session resumed 04:12 KST after the usage limit at HEAD `41cc044`. All uncommitted S-L1A paths
  were backed up to session scratch with SHA-256 before any edit. Runtime source (detector,
  perception, new `navrl_sensor_lineage.py`), launcher, runner, analysis and their run/analysis
  tests are committed unchanged from recovery. Inventory and reasons:
  `docs/evidence/s_l1a_2026-10-18/RECOVERY_CPU_VALIDATION.md`.
- EQ-1A test change: the recovered in-place rewrite of `test_source_is_the_measured_source` is
  preserved as `eq1_test_change_recovered.patch`. The live "HEAD equals 5ff285a" assertion becomes
  false by construction once approved S-L1A edits are committed. It moved to the new
  `tests/test_s_l1a_eq1_provenance.py`, which checks frozen record ↔ immutable blobs, unchanged
  through base `289fd80`, and unchanged live LiDAR config/occlusion geometry. EQ-1 criteria,
  oracles and counterexample FAILs are unchanged; the EQ-1 file differs only by that method.
- Runtime test harness: stub packages plus the path-loaded helper inside `eq1_common.production()`
  (ON import no longer loads Isaac Gym). New CPU test on the detector's own ray tables:

  | Fixture | S-L1A max err / false-clear / false-obstacle | Legacy 40×24 max err / FC / FO |
  | --- | --- | --- |
  | two-depth | 8.4e−7 m / 0 / 0 | 1.746 m / 180 / 0 |
  | edge | 4.2e−7 m / 0 / 0 | 2.626 m / 180 / 180 |
  | thin bar | 4.7e−7 m / 0 / 0 | 2.000 m / 20 / 0 |

- CPU: S-L1A reference 17, runtime 13, run 14, analysis 12, EQ-1 provenance 3, EQ-1A 8 and the frozen
  adapter contract: 81 OK. ON guard constructs all 11 process configs (latency 0, no backfill, fix
  off). PUBLIC_CPU before commit: 2,477 run, 1 failure = working-tree-vs-HEAD byte check that holds
  only after commit; re-run after commit follows in the result entry.
- Next: preflight and GPU canary `SL1A-C01` at this commit (no tracked edits while it runs), then
  manifest/preservation/analysis in a separate result commit. Wrap-up target 08:12 KST.

## 2026-10-18 — S-L1A runner preflight resolves a relative script path before the GPU canary

- Official `preflight` at `d7bdca6` crashed before any GPU work: Python 3.8 leaves `__file__`
  relative for `python tools/s_l1a_run.py`, so `relative_to(ROOT)` raised. CPU tests imported the
  module by absolute path and missed it. Fix: `Path(__file__).resolve()` (one line); new regression
  `test_relative_script_path_is_resolved_for_preflight` fails before and passes after.
- Dry preflight with the fix: only problems were the uncommitted fix itself. Policy F SHA, RMS
  digest, in-worktree import origins, disk 19.2 GB, GPU 7,182 MiB free, receipts and historical
  E-L0 bindings pass. PUBLIC_CPU after `d7bdca6`: 2,478 run, 0 failures, 0 errors, 10 skipped.

## 2026-10-18 — S-L1A GPU qualification SL1A-C01: S-L1A_QUALIFIED (6/6 verdict gates PASS)

- Run at fixed source `139184b`. 11/11 processes rc=0, no retry, 421.4 s wall, peak 4,164/4,662 MiB
  under measured launch caps of 7,008–7,026 MiB, disk 19.2 GB free. Raw stays outside Git at
  `../aerial_gym_simulator/results/s_l1a_v1/SL1A-C01`: manifest `cee40f01…`, 138 members, 0
  mismatches. Tracked tree frozen during the run. Policy F `f7022139…` unchanged.
- Gates: A-DEPTH, A-BOUNDARY, A-CARVE, A-OFF, A-EL0 and A-INTEGRITY PASS; A-RESOURCE is
  characterisation only. The analysis is byte-reproducible from raw.

  | Measure | Legacy | S-L1A |
  | --- | --- | --- |
  | Robust non-target depth max error (3,106,404 px) | 7.30 m | 4.1e−5 m |
  | Pixels > 1e−4 m / false-clear / no-hit false-positive | 134,280 / 23,394 / 18,978 | 0 / 0 / 0 |
  | Bar returns carved (693 bar beams) / bar false-clear | 156 / 12 | 0 / 0 |
  | S14 / A_FOREGROUND foreground bar beams carved (per attitude) | 24/24, 20/20 | 0, 0 |
  | Target returns kept as obstacle (102) | 6 | 18 (conservative trade-off) |
  | Render median | 0.292 ms | 0.318 ms (+2.06 MB) |

- OFF non-interference: unset = OFF = historical EL0-R1 P2 is bitwise identical over 14 digest keys
  for 600/600 steps, static seed 4501 and moving seed 4502. The ON E-L0 P1 and P2 runs are
  identical. The 898-D actor input is unchanged. ON changes the input distribution: static
  captures 123→117 and crashes 1→2; moving captures 93→95 and crashes 9→5. These are single-seed,
  N=8 counts, so no claim is made.
- Preservation PASS: 2,064 runtime/test files with exactly 13 allowed S-L1A paths, 101 evidence
  files, 10 raw manifests with 3,479 members, both Policy F copies, and main `cb644bb` with its
  WIP3 and stash `23ddb33`.
- Known FAILs unchanged: S-L1B pinhole/SE(3); S-L1C identity/range-only covariance; S-L1D
  silhouette/validity; camera–LiDAR origin/radius; target renderer residual (max 3.3e−4 m);
  dynamics.
- Evidence: `docs/evidence/s_l1a_2026-10-18/`, containing REPORT, `s_l1a_analysis.json`,
  `run_records/`, `preservation_after.json` and `index.json`. Next: history audit before the
  conditionally authorized `codex/mt-p1` push. S-L1B/C/D remain unstarted and unapproved.

## 2026-10-18 — Pre-push audit of all unpublished `codex/mt-p1` history: PASS

- Range `HEAD --not --remotes` at `1e26d08`: 48 commits, 783 objects (453 blobs), all authored and
  committed by the account owner. Remote `main` is `2da5b12`; `codex/mt-p1` is absent remotely.
- Findings: 0 checkpoints, 0 raw cells, 0 secret-pattern hits, 0 sensitive filenames, 0 symlinks
  or submodules. Main WIP3 blobs and stash `23ddb33` are not in the push. The protected untracked
  `results/` paths are absent. Raw-like matches are only compact tracked `results/kroc2027_*`
  JSON and a 175 KB evidence `.csv.gz`. The largest blob is the 3.7 MB OCC-P2 analysis JSON.
- Local paths: `/home/fair` and `/tmp` scratch paths in 105 provenance or log files. This matches
  published `origin/main`, which has 1,899 files with the same prefix plus agent scratch paths, so
  it adds no new host, user or credential information.
- Record: `docs/evidence/s_l1a_2026-10-18/PUSH_AUDIT.md` and `push_audit/`. The script is re-run on
  the final HEAD before a normal `codex/mt-p1`-only push. No main merge, no main push, no force.

## 2026-10-18 — S-L1B v1 preregistered: camera–LiDAR pinhole/SE(3) calibration (before code)

- Authority: the user's unattended S-L1B/C/D approval, with each lineage gated. Base `2d65f1d`.
  Files: `docs/plans/s_l1b_v1.md` and `.json`. No runtime code or measurement exists yet.
- Scope: `s_l1b_v1` is cumulative over S-L1A. It adds pinhole per-pixel rays, SE(3) camera→LiDAR
  reprojection (t = (0.10, 0, 0.03), R = I nominal, general R/t supported) and LiDAR-frame
  (ρ, az, el) binning. Strict per-elevation bins are kept separate from the clamped conservative
  envelope used by the actor. Every bin is min-fused. The carve-out window moves to the common
  frame: s_L = body-range anchor − (0.20 − 0.15).
- Radius/range conventions are explicit; the A4/A7 centre-range biases stay Known FAILs for S-L1C.
- Gates: B-POINT (1e−4 m and 1e−5 rad per pixel), B-A1A2, B-ENVELOPE (1e−4 m on boundary-robust
  bins), B-VERTICAL, B-CARVE (S14, A_FOREGROUND, CPU B_TIGHT), B-DEPTH, B-REGRESSION (off =
  EL0-R1, s_l1a = SL1A-C01; CPU bitwise vs `139184b`), B-EL0, B-FIREWALL and B-INTEGRITY.
  Canary `SL1B-C01`: 3 sensor processes (43 envs) and 8 closed-loop processes.
- Next: independent float64 oracle commit, then runtime and tests. Session resumed 04:12 KST; the
  conservative wrap-up is 08:12 KST.

## 2026-10-18 — S-L1B independent float64 oracle verified before runtime code

- Files: `tools/audits/s_l1b_reference.py`, `tests/test_s_l1b_reference.py`, WORKLOG. The oracle
  is NumPy only and imports no production code; ray first hits reuse the committed S-L1A oracle.
- It provides SE(3) reprojection (general R/t), the decreasing-azimuth and +20° row-0 bin
  conventions, strict versus clamped bins, ±1e−5 rad boundary-robust bins, analytic surface points
  with grazing (> 80°) flags, and the common-frame carve.
- CPU tests 12/12 OK; self-test 5/5. Hand checks:
  - wall points stay at x = 5 to 1e−12 under a rotated and translated mount;
  - a single-pixel point is reprojected exactly;
  - validity covers far −1e−3, ≤ 0, non-finite and blanked pixels;
  - B_TIGHT at 2.77 m is retained in the common frame but inside S-L1A's window;
  - returns are carved at 2.805 m but never at 2.79 m;
  - the pinhole column at 20° is 48.8164.

## 2026-10-18 — S-L1B runtime (opt-in `s_l1b_v1`) and CPU gates; amendment 1 before measurement

- Runtime: `navrl_sensor_lineage.py` gains cumulative levels (off 0, `s_l1a_v1` 1, `s_l1b_v1` 2;
  unknown values fail closed). It adds declared calibration constants bound by tests to
  `navrl_lidar_config` (rows +20…−10°, proxy radius 0.20 m, yaw-only), pinhole unit rays, SE(3)
  reprojection, strict and clamped LiDAR bins (`scatter_reduce` amin) and the common-frame carve.
  `navrl_perception.py` calls them only when `sensor_lineage_s_l1b`; the legacy and S-L1A code
  runs verbatim in the `else` branches. The S-L1A `conservative_carve_masks` is byte-identical to
  `139184b` (tested). The detector is unchanged.
- Amendment 1: CPU fixture B_TIGHT showed the azimuth-only carve erasing a tall bar's ±10°/+20°
  returns (2.813/2.948 m) that cannot hide the target. A row is now carve-eligible only inside
  the elevation span of the camera's valid candidate pixels. The change is stricter, no gate
  moves, and it is recorded in `s_l1b_v1_amendment1.md/.json`. The same limitation in frozen
  S-L1A is recorded.
- CPU results: `test_s_l1b_reference` 13 OK; `test_s_l1b_runtime` 15 OK.
  - B-POINT: ρ ≤ 1e−4 m and az/el ≤ 1e−5 rad on F1–F3 plus the rotated/translated F4.
  - B-ENVELOPE: robust bins ≤ 1e−4 m.
  - B-A1A2: legacy on-axis −0.0998 m and a mis-binned 20° bar, against exact S-L1B.
  - B-VERTICAL: out-of-band points appear only in the clamped edge rows.
  - B-CARVE: S14, A_FOREGROUND and B_TIGHT masks equal the oracle with no bar carved.
  - Unset/off and `s_l1a_v1` fusion and `observe` are bitwise equal to `139184b`.
  - Firewall signature/AST test passes.
- PUBLIC_CPU (pre-commit): 2,507 run, 1 failure = the working-tree-vs-HEAD byte check that passes
  after commit. Running some perception test modules together with S-L1A tests in one ad-hoc
  process fails on a pre-existing non-package stub (`test_navrl_perception`); this does not occur
  in PUBLIC_CPU ordering. Next: GPU launcher/runner/analysis, then canary SL1B-C01.

## 2026-10-18 — S-L1B canary launcher, runner and independent analysis (pre-run)

- Files: `tools/s_l1b_launcher.py`, `tools/s_l1b_run.py`, `tools/s_l1b_analysis.py`,
  `tests/test_s_l1b_run.py` (9 OK) and WORKLOG. The runner reuses the qualified S-L1A
  supervision functions read-only. Comparisons: off against EL0-R1 P2, `s_l1a_v1` against
  SL1A-C01 on_p2, and s_l1b P1 against P2. A process whose lineage flags differ from its spec is
  an integrity failure.
- The analysis imports no production code. From the recorded inputs it recomputes the S-L1B
  carve, validity, reprojection and strict/clamped bins in float64. B-POINT compares against
  analytic surface points; B-DEPTH reuses the S-L1A oracle.
- Mechanics smoke (scratch only, not evidence): `sensors_s_l1b` and `static_s_l1b_p2`, rc=0,
  15.3 s and 51.9 s, peak 4,668 MiB.
  - The smoke probe exercised every analysis path.
  - On the beam-centred D2 targets, the centre LiDAR return (D − 0.20) lies 1–8 mm below
    s_L = anchor_L − 0.05. Under the preregistered zero tolerance it is retained as an obstacle,
    where S-L1A carved it through its frame mismatch.
  - This is a reported conservative trade-off. The design is not changed after seeing it.
- Next: commit, run PUBLIC_CPU, then official preflight and SL1B-C01.

## 2026-10-18 — S-L1B GPU qualification SL1B-C01: S-L1B_QUALIFIED (10/10 verdict gates PASS)

- Run at fixed source `a1f97e9`: 11/11 processes rc=0, no retry, 432.1 s. Peak memory was
  4,162 MiB (sensors) and 4,668 MiB (closed loop), under measured caps of 7,277–7,279 MiB; disk
  19.1 GB free. Raw `../aerial_gym_simulator/results/s_l1b_v1/SL1B-C01` (manifest `11aab182…`,
  138 members, 0 mismatches). Policy F unchanged; SL1A-C01 still 138/138.
- Calibration:
  - B-POINT: 137,862 pixels; ρ ≤ 6.9e−6 m and angles ≤ 1.7e−7 rad.
  - B-ENVELOPE: 148,608 robust bins, 0 mismatches. The fused scan has 0 mismatches.
  - Bearing scenes: S-L1B bins are exact in 21/21 passes; legacy misses bins in 18/21.
- Carve:

  | Mode | Bars carved (of 843) | Bar false-clear | Target retained (of 102) |
  | --- | --- | --- | --- |
  | legacy | 156 | 12 | 6 |
  | S-L1A | 0 | 0 | 18 |
  | S-L1B | 0 | 0 | 84 |

  S-L1B's higher target retention is the conservative zero-tolerance trade-off; it is reported
  and was not tuned.
- Depth equals s_l1a bitwise; A-DEPTH holds (max 4.1e−5 m).
- Regression: off = EL0-R1 P2 and s_l1a = SL1A-C01 on_p2 (bitwise, 14 keys, 600 steps, static and
  moving); s_l1b E-L0 P1 = P2; actor 898.
- ON (no claim): captures 120/89 against s_l1a 117/95; crashes 2/3 against 2/5.
- Fusion cost: 17.2 ms against 4.4 ms for 43 envs; peak allocation 97.4 MB against 84.6 MB.
- Preservation PASS: 2,071 runtime/test files with 20 allowed paths, 101 evidence files, 10/3,479
  raw, Policy F, and main `cb644bb` with WIP3 and stash `23ddb33`.
- Evidence: `docs/evidence/s_l1b_2026-10-18/`. Next: an independent review, then the GO/NO-GO
  decision for S-L1C.

## 2026-10-18 — S-L1B independent review (Fable 5.1): GO-WITH-NOTES; decision S-L1B GO

- Reviewer: a read-only `claude-fable-5-1` subagent. It found no blocker, re-ran the CPU tests,
  recomputed from raw and checked the following:
  - LiDAR row order against delivered beams: 74,298/74,304;
  - its own carve recomputation: 0 mismatches;
  - step-log SHA-256 equal to EL0-R1, SL1A-C01 and P1/P2;
  - a byte-identical analysis re-run.
- Corrections, recorded in `docs/evidence/s_l1b_2026-10-18/REVIEW_ADDENDUM.md` (REPORT.md is
  unchanged because it is hashed):
  - Target retention on official frames: 78/96 supported target returns fall 0.41–24.3 mm
    (median 1.89 mm) below s_L. The smoke "1–8 mm" figure is withdrawn. The cause is structural
    (the pixel-sampled anchor is biased high), so this is an inherited limitation.
  - "Legacy misses bins" is mostly definitional; the decisive A1/A2 evidence is the CPU fixtures.
  - The three attitude passes are identical inputs, so unique counts are ⅓.
  - GPU B-VERTICAL and amendment 1 are CPU-evidenced only.
- One reviewer item was not confirmed: the carve bearing is the body-origin
  `atan2(measurement_vehicle)` at line 1733, not the profiling `atan(−(u−cx)/fx)`.
- Decision: **S-L1B GO**. S-L1C may start; its preregistration names the inherited limitations.

## 2026-10-18 — S-L1C v1 preregistered: identity-free range-only LiDAR association (before code)

- Base `2389a41`, after the S-L1B GO. Files: `docs/plans/s_l1c_v1.md` and `.json`. No runtime or
  measurement exists yet.
- Cumulative `s_l1c_v1` makes these changes:
  - C1: LiDAR proxy radius 0.20 m in association (A4);
  - C2: row eligibility within asin(0.20/D) of the predicted elevation;
  - C3: vertical-extent shape test (adjacent-row horizontal range within 0.10 m), with refusal
    below 1.152 m;
  - C4: exact range-only EKF, R = 0.08²uuᵀ + 50²(I − uuᵀ);
  - C5: evaluator-only `identity_age` and `update_source`; the fused 5 s expiry is unchanged.
- Gates: C-NEG (0/7 D2-N2 bar negatives; legacy 7/7), C-POS (100% recall on LiDAR-truth-eligible
  positives), C-COV (orthogonal variance ≥ 0.99), C-PROV, C-RADIUS (≤ 1e−4 m CPU, ≤ 1e−3 m GPU),
  C-REGRESSION (off/s_l1a/s_l1b against EL0-R1/SL1A-C01/SL1B-C01, and CPU against `a1f97e9`),
  C-EL0, C-FIREWALL and C-INTEGRITY.
- The inherited S-L1B limitations are named. Declared residual band: a bar whose front face is
  beyond about 11.35 m returns one row. Canary SL1C-C01: 3 sensor and 10 closed-loop processes.

## 2026-10-18 — S-L1C independent float64 oracle verified before runtime code

- Files: `tools/audits/s_l1c_reference.py`, `tests/test_s_l1c_reference.py`, WORKLOG. NumPy only,
  with no production import; scans come from the committed S-L1A first-hit oracle.
- CPU 9/9 OK; self-test 5/5.
  - Negatives: nine tall-bar cases at 2.3–10.3 m and bearings 0/20/90/180° are accepted by
    legacy and rejected as vertically extended.
  - Residual band: a bar with its front face at 11.5 m is not rejected, as declared.
  - Positives: clear targets at 1.5–11.5 m and bearings 0/20/−45° are accepted with exact centres;
    so are a target in front of a bar and a target between bars.
  - Refusals: below 1.152 m, with no eligible row, with the camera visible, or with an inactive
    track.
  - Covariance: the range-only update keeps orthogonal variance ≥ 0.99 at 0/45/90° and 0/8°;
    legacy's diagonal update shrinks the tangential variance below 0.03 (EQ-1C T4).

## 2026-10-18 — S-L1C runtime (opt-in `s_l1c_v1`) and CPU gates

- Runtime: `navrl_sensor_lineage.py` adds level 3, `range_only_lidar_association` and
  `range_only_covariance`. `navrl_perception.py` uses them only when `sensor_lineage_s_l1c`:
  - the association branch (identity-free, row-eligible, shape test, proxy radius 0.20,
    R = 0.08²uuᵀ + 50²(I − uuᵀ));
  - the evaluator-only `s_l1c_identity_age` and `s_l1c_update_source` diagnostics, with reset.
  The legacy/S-L1A/S-L1B association code runs verbatim after the branch. The fused-age expiry
  is unchanged.
- CPU: `test_s_l1c_runtime` 8 OK.
  - The helper equals the oracle on 7 negatives and 45 positive trials.
  - Production association rejects the 7 bar layouts.
  - It accepts 15 target positions with a centre error ≤ 1e−4 m and orthogonal variance ratio
    ≥ 0.99.
  - Identity clock: camera, LiDAR, LiDAR, camera, LiDAR gives sources [1, 2, 2, 1, 2], ages
    [0, dt, 2dt, 0, dt], and the fused track age stays 0.
  - Off/s_l1a/s_l1b association and `observe` are bitwise equal to `a1f97e9`; firewall OK.
- One minimal edit to the S-L1B switch test: it listed `s_l1c_v1` among the unknown values, which
  became false by construction once S-L1C was preregistered. The literal is replaced by
  `s_l1z_v1`, and a new assertion checks that `s_l1c_v1` ranks above S-L1B. The fail-closed intent
  is unchanged.
- PUBLIC_CPU (pre-commit): 2,533 run, 1 failure = the working-tree-vs-HEAD byte check.

## 2026-10-18 — S-L1C canary launcher, runner and independent analysis (pre-run)

- Files: `tools/s_l1c_launcher.py`, `tools/s_l1c_run.py`, `tools/s_l1c_analysis.py` and
  `tests/test_s_l1c_run.py` (7 OK).
- Launcher: it keeps the EQ-1D D2-N2 negative priming and adds positive and covariance probes
  primed at the true target centre (±0.15 m, camera lost; fixture input only). In closed loop it
  records an evaluator-only read-only diagnostics trace.
- Runner: it reuses the S-L1A/S-L1B supervision and compares off against EL0-R1, s_l1a against
  SL1A-C01, s_l1b against SL1B-C01, and s_l1c P1 against P2.
- Analysis: positive eligibility comes only from analytic LiDAR truth.
- Mechanics smoke (scratch only, not evidence): `sensors_s_l1c` and `static_s_l1c_p2` rc=0.
  The probe exercised every path:
  - negatives 0/21 with 0 oracle mismatches;
  - positives 117/117;
  - beam-centred radius 2.5e−5 m;
  - orthogonal variance ratio ≥ 0.9996;
  - closed-loop sources 3,886 camera, 421 LiDAR and 501 none, with all invariants holding.

## 2026-10-18 — S-L1C GPU qualification SL1C-C01: S-L1C_QUALIFIED (9/9 verdict gates PASS)

- Run at fixed source `4d5911d`: 13/13 processes rc=0, no retry, 541.0 s. Peak 4,668 MiB under
  measured caps of 7,278–7,283 MiB; disk 19.1 GB free. Raw
  `../aerial_gym_simulator/results/s_l1c_v1/SL1C-C01` (manifest `29448df8…`, 176 members, 0
  mismatches). Policy F unchanged; SL1A/SL1B-C01 still 138/138.

  | Measure | legacy / S-L1B | S-L1C |
  | --- | --- | --- |
  | D2-N2 bar-only negatives accepted (7 × 3 passes) | 21/21 | **0/21** (0 oracle mismatches) |
  | LiDAR-truth-eligible positives accepted | 114/117 | **117/117** |
  | Ineligible target-scene trials accepted (99) | 18 (S14 / A_FOREGROUND foreground bars) | **0** |
  | Minimum orthogonal variance ratio after a range update | 0.0128 | **0.9996** |
  | Beam-centred centre-range error (33) | — | **2.5e−5 m** |

- C-PROV: closed-loop camera updates reset `identity_age`; LiDAR updates never reset it and
  increment exactly. Fused `track_age` resets on every LiDAR accept (contract unchanged). Static
  sources: 3,886 camera, 421 LiDAR, 501 none; moving: 3,551, 362 and 895.
- C-REGRESSION and C-EL0: off = EL0-R1, s_l1a = SL1A-C01 and s_l1b = SL1B-C01 (bitwise, 14 keys,
  600 steps, static and moving); s_l1c P1 = P2; actor 898.
- ON (no claim): captures and crashes static 116/5 and moving 96/4, against s_l1b 120/2 and 89/3.
- Preservation PASS: 2,078 files with 27 allowed paths, 101 evidence files, 10/3,479 raw, Policy F,
  and main with WIP3 and stash.
- Evidence: `docs/evidence/s_l1c_2026-10-18/`. Next: independent review, then the GO/NO-GO for
  S-L1D.

## 2026-10-18 — S-L1C independent review (Fable 5.1): GO-WITH-NOTES; decision S-L1C GO

- First Fable 5.1 attempt: stopped on an API safeguard false positive (`general_harms`) with no
  verdict, so it is not counted. Second attempt with neutral wording: **GO-WITH-NOTES, no
  blocker**. The reviewer re-ran the CPU tests, the whole-file SHA-256 regressions, the manifests
  and the byte-identical analysis, and confirmed the formulas, the GT isolation and that the trace
  wrapper is inert.
- Corrected limit (addendum `docs/evidence/s_l1c_2026-10-18/REVIEW_ADDENDUM.md`): the shape test
  also rejects genuine sphere returns whose centre lies between rows, up to 0.20/sin 5° = 2.295 m.

  | Centre range | Rejected (of 53 genuine-hit elevations) |
  | --- | --- |
  | 1.16 m | 47 |
  | 1.5 m | 23 |
  | 2.0 m | 8 |
  | 2.28 m | 2 |
  | 2.30 m | 0 |

  No preregistered fixture lay in the band; about 2–3% of closed-loop steps do. The fix (an
  elevation-aware shape test) needs a new `s_l1c_v2` preregistration.
- Decision: **S-L1C GO**. S-L1D may start; its preregistration carries this inherited limitation.

## 2026-10-18 — S-L1D v1 preregistered: online measurement validity, diagnostic only (before code)

- Base `ffbbaf3`, after the S-L1C GO. Files: `docs/plans/s_l1d_v1.md` and `.json`. Nothing of
  S-L1D is implemented or measured yet.
- Cumulative `s_l1d_v1` adds a sensor-inferable online validity state as evaluator-facing
  diagnostics. Closed loop must be bitwise equal to s_l1c_v1; the actor and tracker are unchanged.
  - Classes: NO_TRACK, DETECTED, PRED_RANGE/FOV/SCALE, OCCLUSION_FULL/CENTRE/PARTIAL_EVIDENCE,
    UNEXPLAINED_LOSS.
  - Predicted support: E-L0 rule on the track prediction.
  - Occlusion evidence: depth nearer than the predicted surface by more than
    τ = 0.05 + 2σ_los (the track's own uncertainty).
  - Identity layers come from S-L1C.
- Gates:
  - D-ORACLE: support equals the oracle and E-L0 `alone_px`, up to boundary-ambiguous pixels.
  - D-FIXTURES: the preregistered evaluator→online mapping holds 100% with the true centre primed
    and the camera not detecting. Occluders within τ are reported, not gated.
  - D-SEPARATION, D-REACQ.
  - D-REGRESSION: off = EL0-R1, s_l1c = SL1C-C01, and s_l1d = s_l1c bitwise.
  - D-EL0, D-FIREWALL, D-INTEGRITY.
- Inherited limitations named (S-L1C recall band, S-L1B carve, identical attitude passes).
  Canary SL1D-C01: 2 sensor and 8 closed-loop processes.

## 2026-10-18 — S-L1D independent float64 oracle verified before runtime code

- Files: `tools/audits/s_l1d_reference.py`, `tests/test_s_l1d_reference.py`, WORKLOG. NumPy only,
  with no production import; first hits come from the S-L1A oracle.
- The oracle provides:
  - predicted support, evaluator classes on analytic geometry (E-L0 rule, exact centre ray, centre
    robustness) and delivered-depth composition;
  - online classes with τ = 0.05 + 2σ_los;
  - a count of boundary-ambiguous pixels.
- CPU: 8 OK; self-test 6/6.
  - Clear, full, centre-only, partial, FOV-exit (50°) and range-exit (24 m) cases each map to their
    preregistered online class.
  - The scale-loss band holds: support below the minimum gives PRED_SCALE_LOSS even when occluded.
  - DETECTED and NO_TRACK take precedence.
  - τ follows the covariance: 0.052 m detects a 0.2 m occluder gap; 0.45 m does not.
  - Alone passes never produce occlusion evidence, and a wrong prediction changes the support.
  - Ambiguous-pixel count verified.
- Two fixture geometries were corrected before commit, with the expected classes unchanged.

## 2026-10-18 — S-L1D runtime (opt-in `s_l1d_v1`, diagnostic only) and CPU gates

- Runtime: `navrl_sensor_lineage.py` adds level 4, the online-class constants and
  `measurement_validity` (ray-sphere support on the S-L1B ray table, τ from the track's
  line-of-sight covariance, nearest-pixel centre test, preregistered precedence).
  `navrl_perception.py` adds `_s_l1d_validity`, which uses the track posterior in the vehicle
  frame and is called only when `sensor_lineage_s_l1d`. It adds diagnostics `s_l1d_*`; the actor
  and tracker are untouched.
- CPU: `test_s_l1d_runtime` 6 OK.
  - The helper equals the oracle in class, support, occluded count and τ on 10 cases × 2
    covariances.
  - DETECTED and NO_TRACK take precedence.
  - The s_l1d observation, tracker state and covariance are bitwise equal to s_l1c, and the
    diagnostics read OCCLUSION_FULL_EVIDENCE.
  - Off/s_l1a/s_l1b/s_l1c `observe` is bitwise equal to `4d5911d`.
  - Firewall OK.
- Minimal edit to the S-L1C switch test: the literal `s_l1d_v1` became a declared lineage, so it
  is replaced by `s_l1z_v1`, plus an ordering assertion, matching the S-L1B precedent. All
  S-L1A/B/C/D suites are OK.

## 2026-10-18 — S-L1D canary launcher, runner and independent analysis (pre-run)

- Files: `tools/s_l1d_launcher.py`, `tools/s_l1d_run.py`, `tools/s_l1d_analysis.py`,
  `tests/test_s_l1d_run.py` (6 OK).
- Launcher: per pass it records the delivered depth, the camera result and the E-L0 classes. It
  then probes with the track primed at the true centre (covariance 1e−6·I; fixture input only).
  The closed-loop trace is evaluator-only, read-only, and present only for s_l1d.
- Runner: off is compared with EL0-R1, s_l1c with SL1C-C01, s_l1d P2 with s_l1c in the same run
  (diagnostic only), and P1 with P2. It inherits the EQ-1D/E-L0 plan paths from the referenced
  S-L1C plan.
- Mechanics smoke (scratch only, not evidence): `sensors_s_l1d` and `static_s_l1d_p2` rc=0.
  - The comparison with s_l1c was absent in the smoke subset, so it is now guarded by existence,
    as the P1 comparison already was.
  - Sensor probe: 30 gated cases with 30/30 agreement; support equals E-L0 and the oracle (0
    mismatches); 0 occlusion classes in alone passes.
  - Every GPU CENTRE_ONLY/PARTIAL pass was detected, so those online classes are evidenced on CPU
    only.

## 2026-10-18 — S-L1D GPU qualification SL1D-C01: S-L1D_QUALIFIED (8/8 verdict gates PASS)

- Run at fixed source `76f0f4c`: 10/10 processes rc=0, no retry, 432.0 s, peak 4,670 MiB under
  measured caps of 7,277–7,283 MiB, disk 19.0 GB free. Raw
  `../aerial_gym_simulator/results/s_l1d_v1/SL1D-C01` (manifest `2b5fd37e…`, 131 members, 0
  mismatches). Policy F unchanged; SL1A/B/C-C01 still verify.
- D-ORACLE: the online predicted support equals E-L0 `alone_px` and the float64 oracle (0/0
  mismatches).
- D-FIXTURES: 30/30 gated cases (RANGE_EXIT 6, FOV_EXIT 12, FULL 12; 10 unique). No alone-pass
  occlusion evidence, no zero-support FULL. GPU CENTRE_ONLY/PARTIAL passes were all detected, so
  those classes are CPU-evidenced only.
- Closed loop (reported): static FULL → full/centre/partial evidence 128/22/4; FOV_EXIT →
  PRED_FOV_EXIT 491 and UNEXPLAINED 244 (prediction drift). Identity-confirmed reacquisitions:
  38 static and 76 moving, with GT error at reacquisition median 0.069/0.079 m. Fused-valid
  returns: 73/72.
- D-REGRESSION and D-EL0: off = EL0-R1, s_l1c = SL1C-C01, s_l1d = s_l1c (diagnostic only),
  P1 = P2; actor 898.
- Preservation PASS: 2,085 files with 34 allowed paths, 101 evidence files, 10/3,479 raw, Policy F,
  and main with WIP3 and stash.
- Evidence: `docs/evidence/s_l1d_2026-10-18/`. Next: independent review, then push.

## 2026-10-18 — S-L1D independent review (Fable 5.1): GO-WITH-NOTES; decision S-L1D INCOMPLETE

- Reviewer (read-only `claude-fable-5-1`, neutral wording): no blocker. It confirmed the rule
  equals E-L0 target-alone plus the preregistered precedence, a sensor-only data flow, GT used
  only in fixture probes, and an inert trace (s_l1d = s_l1c bitwise). It reproduced the analysis
  byte for byte and checked manifests 131/131. 18 extra probes matched production to the oracle.
- Corrections (addendum `docs/evidence/s_l1d_2026-10-18/REVIEW_ADDENDUM.md`):
  - The committed scale-loss test was vacuous, and the preregistered CPU cases FOV 40/44°, S14-like
    rim gap and 0.2 m offset were missing. All are now asserted in `tests/test_s_l1d_fixtures.py`
    (5 OK; production `76f0f4c` unchanged; no gate change). This includes a one-pixel target at
    13.5 m and the same target occluded (E-L0 FULL, alone 1), both giving PRED_SCALE_LOSS, and an
    on-axis 20.05 m SCALE_LOSS giving PRED_SCALE_LOSS.
  - The "predicted centre" is the current-step posterior.
  - The GPU-informative set is the 4 FULL scenes.
- Decision: **S-L1D INCOMPLETE**. In SL1D-C01, GPU partial, centre-only and scale states never
  occurred undetected: all 12 CENTRE_ONLY/PARTIAL passes were detected and there was no SCALE_LOSS
  fixture. The required GPU comparison for those classes is therefore missing.
- Resume: amendment 1 with far one/zero-pixel and edge-occluded far-target GPU scenes, then
  sensor-only canary SL1D-C02, review and push. P-L1, G-L1, PPO and the Recovery Planner stay
  unstarted.

## 2026-10-18 — S-L1D amendment 1: SL1D-C02 GPU fixtures for undetected partial/centre-only/scale (before run)

- Authority: the user's SL1D-C02 approval, limited to fixtures, runner, analysis, tests and
  evidence. Base `bd65d55`; the remote matches it.
- Files: `docs/plans/s_l1d_v1_amendment1.md/.json`, `tools/audits/s_l1d_c02_scene_search.py` and
  `tests/test_s_l1d_c02_design.py` (2 OK).
- Unchanged: the S-L1D production algorithm, the online rules and mapping, and all v1 gates.
- Scene design: an independent float64 oracle grid search found 2,154 support-0, 1,378 support-1
  and 2,848 two-to-four-pixel candidates. From these, 13 robust scenes were chosen, each stable
  across bar hx 0.20/0.30/0.40 × hy 0.20/0.40, ±4 mm edges and ±1.5 mm target shifts:
  - SCALE_LOSS at 19.8 and 20.0 m (0 px);
  - VISIBLE 1 px at 15 and 18 m;
  - FULL with alone 1 at 18 m;
  - PARTIAL ×4 and CENTRE_ONLY ×4 at 12/13 m (2 alone / 1 visible, centre-robust).
- C02 gates: UNIQUE (level pass only), ORACLE (production online equal to the oracle on the
  delivered GPU depth), MAPPING (no exclusion), SCALE/PARTIAL/CENTRE realisation,
  SENSOR-NONINTERFERENCE and INTEGRITY, with the GO/FAIL/INCOMPLETE rule as the user specified.

## 2026-10-18 — SL1D-C02 launcher, runner and independent analysis (pre-run)

- Files: `tools/s_l1d_c02_launcher.py` (reuses the committed S-L1D sensor launcher; only the
  scene list is replaced by the 13 amendment scenes), `tools/s_l1d_c02_run.py`,
  `tools/s_l1d_c02_analysis.py` and `tests/test_s_l1d_c02_run.py` (4 OK).
  - The runner is sensor-only (s_l1c and s_l1d). Preflight refuses if production differs from
    `76f0f4c` or if inputs are uncommitted.
  - The analysis imports no production code. It recomputes the oracle online class on the
    delivered GPU depth, counts only level passes, and keeps every scene.
- Mechanics smoke (scratch, not evidence): 2/2 rc=0, 10.2 s each. It exposed one analysis bug,
  fixed before commit: a NaN-unaware equality made `sensors_s_l1c` and `sensors_s_l1d` renders look
  different. With NaN-aware comparison all 105 render keys are equal. No scene was changed after
  the smoke.

## 2026-10-18 — SL1D-C02 (sensor-only): undetected PARTIAL / CENTRE_ONLY / SCALE_LOSS realised on GPU; C02 gates 8/8 PASS

- Run at fixed source `7d0bb37`, with production identical to `76f0f4c`: 2/2 sensor processes rc=0,
  20.7 s, peak 4,042 MiB under caps of 7,015–7,020 MiB, disk 19.0 GB free. Raw
  `../aerial_gym_simulator/results/s_l1d_v1/SL1D-C02` (manifest `b131bc25…`, 23 members, 0
  mismatches). Policy F unchanged; SL1A/B/C/D-C01 manifests still verify.
- 13 unique level passes (attitude duplicates bitwise identical, not counted), all undetected by
  the camera:

  | Scenes | E-L0 GPU class | Online class |
  | --- | --- | --- |
  | SC0 ×2 | SCALE_LOSS (alone 0) | PRED_SCALE_LOSS |
  | SC1 ×2 | VISIBLE (1 px) | PRED_SCALE_LOSS |
  | SC1_FULL | FULL (alone 1) | PRED_SCALE_LOSS |
  | PA ×4 | PARTIAL (2/1, centre open) | OCCLUSION_PARTIAL_EVIDENCE |
  | CO ×4 | CENTRE_ONLY (2/1, centre blocked, centre-robust) | OCCLUSION_CENTRE_EVIDENCE |

  The production online class equals the independent oracle recomputed on the delivered GPU depth
  in 13/13 scenes. Support equals E-L0 and the oracle; 0 mapping violations; no alone-pass
  occlusion. s_l1c and s_l1d renders and detection are identical.
- Preservation PASS: 2,092 files with 41 allowed paths, 101 evidence files, 10/3,479 raw, Policy F,
  and main `cb644bb` with WIP3 and stash `23ddb33`.
- Evidence: `docs/evidence/s_l1d_2026-10-18/c02/`. The S-L1D decision follows the independent review.

## 2026-10-18 — SL1D-C02 independent review (Fable 5.1): GO; decision S-L1D GO; S-L1C v2 and S-L1B carve plans

- Reviewer (read-only `claude-fable-5-1`): **GO, no blocker**. It reproduced the analysis byte for
  byte and checked raw manifests 23/23 and the report rows (0 mismatches).
  - Non-vacuity: the same 2-pixel targets are detected in the alone passes; occluder gaps
    6.1–6.7 m ≫ τ.
  - Exact and proxy centre verdicts agree in all 8 PA/CO scenes.
  - Production identical to `76f0f4c`.
- Notes, recorded in `docs/evidence/s_l1d_2026-10-18/c02/REVIEW.md`:
  - Attitude passes are identical except the unused roll/pitch quaternion.
  - The scale constraint for VISIBLE with alone < min is a pre-run tightening of the analysis
    gate.
  - Scope: results use a primed exact belief, so robustness to belief error is not shown.
- **Decision: S-L1D GO (under amendment 1).** With S-L1B GO and S-L1C GO, the sensor-correction
  lineages S-L1A/B/C/D are complete within their stated scope.
- Plan only (no implementation): `docs/plans/s_l1c_v2_and_s_l1b_carve_plan.md`.
  - S-L1C v2: off-row recall in the 1.152–2.295 m band via a sphere-vs-vertical-surface hypothesis
    test, azimuth support or camera confirmation, matched against v1 with bar-only false
    association gates.
  - S-L1B carve: an analytic pixel-sampling bound or a per-beam sphere range, aiming to reduce
    84/102 retention without carving any foreground bar.

## 2026-10-18 — Preregister S-L1C v2 candidate comparison before implementation

- User accepts A/B/C/D scope-limited GO at `aed6aff` and authorizes independent C-v2 CPU/GPU
  qualification, result commit and Fable 5.1 read-only review; only research-branch fast-forward
  push. No B/D production, P/G, PPO, Planner or H-R experiment.
- Files: `docs/plans/s_l1c_v2.md`, `.json`, this appended WORKLOG. V2-0/A/B/C, exact positive and
  negative grids, bounded noise/abstention, strict paired recall/false-association/range gates and
  deterministic candidate selection are fixed before comparison. C is not selectable without
  separate clock/expiry proof. No passing A/B => NO-GO before runtime or GPU implementation.
- CPU grids: 8,784 positive and 2,928 negative prediction cases, nine noise patterns = 105,408
  matched cases; 1,152 angular-error diagnostics. GPU matrix is preregistered conditionally on CPU
  selection, with 144 positives and 31 negatives plus static/moving regression arms.
- Actual HEAD and remote research branch both `aed6affbd2567feee79e658fbe5f07510b039f36` at start;
  tracked tree clean, existing two raw symlinks untracked. No live qualification process observed.
  Preservation baseline captures all tracked blobs, original raw manifests, Policy F, main WIP3
  and stash before edits. No historical result or preregistration is changed.
- JSON/matrix arithmetic and local links reviewed before commit. Next: NumPy-only oracle and
  candidate comparison, without production sensor imports. Session 14:52 KST; hidden reset timer
  unavailable, conservative wrap-up 18:52 KST with time reserved for verified commits/handoff.

## 2026-10-18 — Independent S-L1C v2 oracle and fixed CPU candidate comparison ready

- Preregistration `51a9015` remains unchanged. New files: `tools/audits/s_l1c_v2_reference.py`,
  `tools/s_l1c_v2_cpu.py`, `tests/test_s_l1c_v2_reference.py`; append-only WORKLOG.
  NumPy geometry/labels and hypothesis fitting are separate from production; only scan/prediction
  enter candidate decisions. A/B keep v1 accepted row/range. Sphere centre inversion is checked
  against the independent first-hit quadratic, including ±0.15m radial prediction error.
- CPU hand tests 10/10 PASS: off-row two-row spheres at 1.16/1.5/2/2.28m, vertical negatives,
  noise-driven abstention, azimuth-premise abstention, old acceptance preservation, C's contract
  ineligibility, no-return/invalid evidence, immutable perturbations and all-gates selection.
- The full matched sweep is not run yet. The runner refuses an existing output and dirty tracked
  source, preserves per-case compressed ledger, stratified counts and SHA manifest, and stops at
  NO-GO before production/GPU if no eligible candidate passes. CPU selection is not qualification.
- Preservation baseline: 5,887 tracked entries and 15 raw manifests / 4,085 members match; Policy F
  SHA unchanged; main WIP3/stash preserved. Snapshot `/tmp/motar_s_l1c_v2_20261018/baseline.json`,
  SHA `4094dd3ef800ddb93ebcef3f3b86cbb57dab732b4d799ab063df9f08cf4b1eb2`.
- Diff checked before local commit. Next: execute the frozen CPU matrix and record candidate
  selection; no runtime edit, GPU process or clock change has been made.

## 2026-10-18 — S-L1C v2 CPU candidate selection: V2-A alone passes; no runtime/GPU claim yet

- Source `396ca61`, prereg `51a9015`; 105,408 matrix cases and 1,152 angular diagnostics completed
  in 27.2s. Raw `../aerial_gym_simulator/results/s_l1c_v2_cpu/SL1CV2-CPU01`, compressed per-case
  ledger, full strata and SHA manifest preserved. Compact records under `docs/evidence/s_l1c_v2_2026-10-18/`.
- V2-A selected by all fixed CPU gates. Zero-noise near recall 2,860/4,383 → 3,966/4,383
  (65.252% → 90.486%); ±0.1mm 5,720/8,766 → 7,932/8,766. No paired true loss or additional false
  association across the full declared noise/negative matrix. Existing 135 false accepts retained
  as false. Original EQ-1D negatives zero at primary bounds. New primary correct accepts 3,318;
  mean centre error 3.213e-6m. Deterministic fixture counts are not population estimates.
- V2-B adds no primary recall; V2-C adds 18,054 false accepts versus 135 baseline, fails range
  limits and remains clock-contract ineligible. No C implementation. At 1cm A adds little recall;
  at 3cm A adds none. Noise/abstention limits remain explicit, no hardware conclusion.
- Files: `CPU_SELECTION.md`, `cpu_selection_summary.json`, `cpu_distance_elevation.csv`,
  `CPU_RAW_MANIFEST.json` in that new evidence directory and this appended log. Matrix counts,
  selection gates and actual ledger/manifest hashes checked before commit.
- Next: only selected A opt-in implementation/CPU regression. Preserve old modes, covariance,
  identity clock/5s expiry; do not automatically inherit S-L1D qualification.

## 2026-10-18 — C-v2 execution clarification: exact original EQ-1D negative packets

- New `docs/plans/s_l1c_v2_amendment1.md` distinguishes seven SHA-bound original GPU sensor
  replays from 24 newly rendered hard negatives. Reconstructing the old layout with newly
  randomized asset dimensions would not be the same fixture. Replay preserves the actual original
  measurement and its independently checked first-hit geometry; labels never enter association.
- Before any C-v2 GPU run; no GPU results inspected. No count, gate, margin, candidate or error
  limit changes, original preregistration unchanged. The seven replays will be reported separately
  from live-rendered cases. This is an execution clarification, not a relaxed acceptance rule.

## 2026-10-18 — Implement selected C-v2 sphere hypothesis behind a separate opt-in switch

- CPU selection `483e0c2` chooses A. Runtime files: new `navrl_lidar_association_v2.py`, switch
  mapping in `navrl_sensor_lineage.py`, opt-in dispatch in `navrl_perception.py` (all under
  `aerial_gym/task/navrl_task/`). New `tests/test_s_l1c_v2_runtime.py`; appended WORKLOG.
  The v1 association/covariance and D diagnostic function ASTs are unchanged. New C-v2 has A/B/C
  level3 and explicitly does not enable D. Frozen F, 898-D schema and clock update code unchanged.
- Six focused real-production CPU tests PASS, including 504 matched sphere/prediction cases,
  negative examples, float32 recovery, camera/active guards, noise abstention, old five-mode
  observation/state/covariance equality versus `aed6aff`, tangential covariance, identity age and
  the 51st-miss expiry. C-v2 adds only sensor/track-based recoveries; no GT/semantic input.
- Initial PUBLIC_CPU: 2,587 run, 1 failure, 0 errors, 10 skipped, 5 excluded. The sole failure is
  `test_no_new_runtime_readback_or_frozen_source_edits`: it requires current runtime bytes equal
  HEAD, and correctly rejects this uncommitted implementation. No test was relaxed. Commit the
  verified source, then rerun that guard and PUBLIC_CPU on the clean tree before GPU.
- No GPU process has run. Next: fixed canary tooling, clean-source CPU regression and a source
  commit containing all launch/analysis code before the registered GPU matrix.

## 2026-10-18 — Clean C-v2 CPU regression PASS; add task-level actor firewall before GPU

- After source commit `5b57021`, unchanged PUBLIC_CPU completes 2,587 tests, 0 failures/errors,
  10 skipped, 5 excluded (136.5s). The earlier dirty-HEAD guard failure is resolved by committing
  the source, without weakening a test. Subsequent targeted tests: C-v2 runtime 7/7 and fixed
  canary design/covariance/reference-path tests 5/5 PASS. D API shape/non-mutation checked only;
  no D-v2 validity accuracy qualification is inferred.
- New `docs/plans/s_l1c_v2_amendment2.md` registers an extra n4/320-step EQ-1D D3 actor packet-replay
  firewall on v2, including positive and reset controls. Matrix 23 processes; original scene counts,
  thresholds and watchdogs unchanged. No C-v2 GPU execution or result inspected yet.
- Next: commit all canary source and run preflight; freeze the tracked tree and HEAD throughout
  the GPU canary. Original source/evidence remain preserved.

## 2026-10-18 — C-v2 fixed GPU canary tooling and independent analysis ready before launch

- New `tools/s_l1c_v2_launcher.py`, `tools/s_l1c_v2_run.py`, `tools/s_l1c_v2_analysis.py`,
  `tests/test_s_l1c_v2_canary.py`; additional D-API non-mutation case in
  `tests/test_s_l1c_v2_runtime.py`, this appended log. No further production change.
- Fixed matrix: 144 clear-sphere positives in three n48 groups, 31 negatives (seven exact frozen
  EQ-1D sensor replays and 24 new Warp AABB sensor fixtures), v1/v2 matched radial probes, fourteen
  closed-loop regression/EL0 processes, one n4 actor firewall: 23 processes total. Narrow fixture
  meshes are scaled in the sensor-only process; no dynamics or physical-contact claim.
- Independent analysis uses first-hit box/sphere geometry, actual returned row, saved covariance,
  full identity/expiry traces, GT-replay arrays, raw actor firewall branches and independent
  re-reading of all 14-key digest pairs. Actual lineage flags and matched sensor packets are checked.
- CPU: new canary tests 5/5 and runtime tests 7/7 PASS; PUBLIC_CPU on committed runtime source
  remains 2,587/0 failures/0 errors/10 skipped/5 excluded. All launch/analysis syntax and diff checks
  PASS. Inherited watchdog/OOM/disk/source guards run before, during and after every process.
- Next: preflight at this source SHA, then the user-authorized bounded canary on a clean tracked
  tree. No tracked edits or commits during execution. Qualification does not auto-approve D-v2,
  hardware realism, Recovery, retraining or main changes.

## 2026-10-18 — C-v2 fixed-source GPU qualification completed; pending independent review

- SL1CV2-C01 at source `e45794e876b15f71b5f38c65702fefadc368f93a`: 23/23 processes
  COMPLETED, 863.892 process-wall seconds, 865.556 runner-wall seconds, peak device 4,670MiB;
  18.911→18.808GB free, 30,891,408 output bytes. No tracked/source/WORKLOG change during GPU.
- Independent first-hit NumPy analysis: all nine gates PASS; near recall 140/288→264/288,
  124 new genuine hits, no paired true loss, no additional false association. Seven original
  EQ-1D replays 0/21, twelve new bars 0/36, twelve new foreground scenes 0/36 per lineage.
  New accepted centre error MAE 1.619e-6m/max 1.291e-5m. Inherited 0.168693m maximum and CPU
  full-matrix 135 residual false accepts remain documented failures; no relabelling.
- Covariance orthogonal ratio ≥0.999600; identity age camera-only and fused 5s/51-miss expiry
  preserved. Historical OFF/A/B/C/D static/moving 600-step 14-key digests and v2 E-L0 P1/P2
  all identical (12 pairs). Sensor GT/semantic replay plus actor898 firewall five branches
  and five measurement-positive controls PASS; RMS/checkpoint/import/flags unchanged.
- CPU: PUBLIC_CPU 2,587/0 failures/0 errors/10 skipped/5 excluded on committed runtime source;
  post-run combined C-v2 reference/runtime/canary suite 22/22 PASS using aerialgym Python.
  Base-Python retry lacked torch and was corrected by selecting the documented interpreter.
  New CPU-only reporting script reproduces GPU metrics and distance/elevation CSVs from raw.
- New compact evidence under `docs/evidence/s_l1c_v2_2026-10-18/`: GPU manifest/report, independent
  analysis, metrics/tables, CPU validation, preservation and RESULTS. Raw remains external to Git;
  GPU manifest `fce6b844146a6e2869f6e619bb7c57aef8d049c662855d9a05c3034c0cb7443b` (284 files).
  Existing 15 manifests/4,085 members, Policy F both copies, main HEAD/WIP three hashes/stash,
  historical records and WORKLOG prefix preserved. External backup not established in this task.
- Updated mutable `docs/SENSOR_CONTRACT.md` approval table to reflect the user's A/B/C/D-v1
  acceptance and C-v2 authorization; original dated amendment/preregistrations unchanged.
  Added `docs/plans/post_s_l1c_v2_validation_design.md`: D empirical belief-error stress, B carve
  retention and camera centre-range bias, design only. No B/D production change or extra GPU.
- Decision now GPU_QUALIFIED_PENDING_REVIEW, not final GO. Next: result commit, independent
  Fable 5.1 read-only review, then record final decision; branch-only fast-forward push after
  refreshed full-unpublished-history/security/WIP/raw/symlink/path/remote checks. No main merge.

## 2026-10-18 — C-v2 independent Fable review and final scoped GO

- Fable CLI 2.1.247 initially returned API400 (model requires ≥2.1.251), so no review occurred on
  that attempt. Its updater installed2.1.302; retry canonical model `claude-fable-5-1` completed
  read-only review of source `e45794e`/result `d063e7d`: SUBSTANTIATED_GO, no blocker.
- Review reports its own sphere-intersection truth, complete CPU ledger recount, covariance/
  clocks/firewall/raw hashes, 22 targeted tests and full PUBLIC_CPU2,593/0 failures/0 errors/
  10 skipped/5 excluded. Its reanalysis matches the committed analysis byte-for-byte.
- Resolved the medium disclosure finding with an append-only RESULTS addendum: ±1° prediction
  diagnostic v1 312/864→v2 504/864, 648/1,152 v2 abstentions, no false accept, new max centre error
  5.159mm. GPU91.67% requires angularly exact predictions; angular-error robustness is diagnostic,
  not qualified. Ground/top/non-vertical/multiple-object returns remain NOT_TESTED. Reason-label
  split is explicitly independent-reference reconstruction; production reason codes NOT_RECORDED.
- Post-review descriptive E-L0 recount: all saved LiDAR associations labelled correct, static
  419/419 both, moving362/362→431/431; semantic evaluator scoring, not independent per-frame ray
  truth. Completed moving capture96/crash4→capture89/crash5 at fixed600steps; differing episodes/
  trajectories prevent a matched cohort or performance-gain claim. Original raw/gates unchanged.
- Final GO is limited to the preregistered precision-limited simulator: improved genuine near
  recall with no additional matched false association, covariance/identity5s/legacy modes/firewall
  and preservation PASS. S-L1D remains disabled on C-v2. No hardware, Recovery or PPO claim.
- Added FABLE_REVIEW.md, metadata and review-manifest copy, QUALIFICATION.md, final preservation,
  closed-loop diagnostic, PUBLICATION_CHECKS.md and full CHANGED_FILES.txt in the evidence package.
  Review raw retained in `../aerial_gym_simulator/results/s_l1c_v2_review/SL1CV2-R01` (six files,
  manifest `c43477a27416410ac436100e273c9b1c62ce4914efab8955567465215e8b2e8d`). Existing records,
  Policy F, main three WIP files and stash unchanged. No tracked runtime change after GPU source.
- Publication at this commit is pending the refreshed exact-HEAD full-unpublished-history audit.
  The preliminary eight-commit audit found no secret/payload/new-link/WIP candidate. Only the
  user-authorized ordinary `codex/mt-p1` refspec will be pushed after final checks; main prohibited.
  Final audit/push receipts retained in `/tmp/motar_s_l1c_v2_20261018/`, actual remote SHA reported
  to the user. No source change, additional GPU, B/D production implementation or cleanup planned.

## 2026-10-18 — H-R3 pilot v1 preregistered (exploratory, before code)

- Base `b9c5839`; local and remote HEAD match. Files: `docs/plans/h_r3_pilot_v1.md` and `.json`.
- Arms:
  - B0: Frozen Policy F.
  - B1: scripted pursuit toward the online tracker belief.
  - B2: B1 plus yaw toward the belief.
  - B3: B2 plus lateral movement toward the nearest viewpoint with a raw-LiDAR-clear line of sight.

  B1/B2/B3 share inputs, pursuit speed, candidate evaluation (computed in all three), the safety
  filter and the task's governor. None uses GT.
- Matching: deterministic replay in separate processes with the same seed. Snapshots are not
  used, because `get_env_state` restores only the curriculum. A matched event requires per-env
  prefix digests identical across all four arms. One event per env: its first camera drop after
  acquisition.
- Primary metric: identity-correct camera reobservation within 2.0 s on matched
  geometric-occlusion events (E-L0 FULL/CENTRE_ONLY/PARTIAL at t0). FOV/range/scale events are
  analysed separately.
- Run: moving E2, density 160, N128, 600 steps, seed 4502; seed 4503 only if fewer than 20 events.
  Smoke safety gate: more than 30% in-window collisions means shadow mode only.

## 2026-10-18 — H-R3 pilot source, CPU tests and N16 smoke (safety gate passed)

- New source:
  - `motar_eval/h_r3_arms.py`: scripted B1/B2/B3. Imports only torch/math. Inputs are own pose,
    tracker belief and raw LiDAR.
  - `tools/h_r3_launcher.py`: the per-arm process. Policy F/RMS/898-D checks, per-env prefix
    digests, an evaluator-only E-L0 trace, and the shadow B3 evaluation run in every arm.
  - `tools/h_r3_run.py`: S-L1 supervision. Watchdog, GPU cap, disk stop, frozen tree, no retry.
  - `tools/h_r3_analysis.py`: NumPy only.
  - Tests: `tests/test_h_r3_arms.py` (6 OK) and `tests/test_h_r3_analysis.py` (6 OK).
- First smoke stopped closed with "missing completion identity": the launcher's process id did
  not match the runner's spec id. Fixed by passing `--process-id`. Smoke 2 (N16, 300 steps, seed
  4502, scratch only): 4/4 arms rc=0, about 31 s each, peak 4,754 MiB.
- Smoke, diagnostic only (not pilot evidence):
  - 16 triggers. 15 matched, 1 unmatched (env 15, t0=18: prefix digest differs).
  - Matched classes: FOV_EXIT 10, FULL 3, CENTRE_ONLY 2.
  - Collisions in the 2 s window: B0/B2/B3 1/15, B1 0/15. The 30% safety gate passes, so the
    intervention runs.
  - No target-trajectory difference before termination.
  - Controller time: B0 (shadow only) 0.91 ms mean; B1/B2/B3 about 1.6–1.7 ms, P99 up to 1.94 ms.
- Coupling finding: env 15's tracker belief differs by 1.4 mm at step 14. That is the step at
  which env 3, which branched at t0=6, crashed and reset in B0 but not in B1. Its target is
  unchanged. This is consistent with a shared random stream advanced by arm-dependent resets.
  - Pre-branch matching therefore holds only for events with t0 at or before the first such
    reset ("coupling onset").
  - Post-branch noise realisations are not shared across arms once the onset passes; all 5 smoke
    primary windows overlap it.
  - The preregistered digest rule already excludes the affected events. This is reported as a
    limit, not as a design change; the analysis records the onset step.
- Next: PUBLIC_CPU once, commit, official preflight, then the N128 pilot (seed 4502).

## 2026-10-18 — H-R3 pilot HR3-P01 (seed 4502): exploratory result, translation adds reobservation over yaw-only

- **Run.** Source `5c8afde`, preflight clean. Moving E2, density 160, N128, 600 steps, seed 4502.
  4/4 arms rc=0 at about 104 s each; peak 5,414 MiB under a 7,020 MiB cap. GPU total 416.5 s.
  Raw: `../aerial_gym_simulator/results/h_r3_pilot_v1/HR3-P01_seed4502`, 21 files, 17 MB.
  `RAW_MANIFEST.json` sha256 `ae2633a2…`, 21/21 verified.
- **Seed 4503 not run.** There were 22 matched geometric events, at least the preregistered 20.
- **Matching.**
  - 125 triggers: 107 matched, 18 unmatched (9 differ in t0, 9 in prefix digest), reported and not
    analysed.
  - Cross-env coupling onset at step 10, so no primary window shares noise realisations.
  - Targets are identical before termination, with a maximum difference of 0.0 m.
- **Primary result** (identity-correct reobservation within 2 s, n = 22, FULL 18 / CENTRE_ONLY 4):

  | Arm | Reobserved | Censored mean time (s) | Δ distance (m) | Capture by 5 s | Collision under control |
  |---|---|---|---|---|---|
  | B0 | 18/22 | 1.18 | −4.25 | 11 | 0 |
  | B1 | 7/22 | 1.67 | −2.02 | 6 | 0 |
  | B2 | 9/22 | 1.55 | −2.11 | 4 | 0 |
  | B3 | 17/22 | 1.29 | −2.32 | 6 | 0 |

  - B3−B2: +36.4 pp, bootstrap [+13.6, +59.1]. 9 / 1 discordant, McNemar p = 0.021. Censored
    time −0.27 s.
  - B3−B1: +45.5 pp, p = 0.006. B2−B1: +9.1 pp, p = 0.5. B3−B0: −4.5 pp, p = 1.0.
  - Patterns (B1B2B3): `111` 6 (natural unocclusion), `011` 2, `001` 9, `110` 1, `000` 4.
- **FOV_EXIT, separate (n = 83).** Yaw is what matters: B2 82/83 against B1 33/83. Translation adds
  nothing: B3 81/83.
- **Post-hoc** (`tools/h_r3_posthoc.py`, new; labelled post hoc):
  - In all 10 B2/B3-discordant events the divergence starts with B3's lateral command, not the
    noise stream.
  - On same-state steps under control, B3's action equals B2's in 140/140 steps with offset 0 and
    in 0/55 with a nonzero offset.
  - **Confound not separated:** B3's median maximum commanded speed is 1.80 m/s against 1.00 for B2
    (+0.39 m translation). No sham-lateral or speed-matched arm was run.
- **Trade-off.** Scripted arms approach and capture less than Policy F. No collisions under
  scripted control on primary events. No physical-safety claim.
- **Compute.** B1/B2/B3 mean 1.64–1.67 ms, P99 1.83–1.90 ms. B0 (shadow only) 0.88 ms.
- **Decision.** H-R3 stays PROVISIONAL; the exploratory signal favours translation over yaw-only
  for geometric occlusion.
- **Hypothesis rejected:** "translation adds benefit for FOV exit" — measured B3−B2 −1.2 pp.
- **Recommended confirmatory design (not run):**
  - B3 vs B2 needs 32 events at the pilot effect and 141 at half the effect. Use about 8 new seeds,
    with B3-sham and speed-matched B2 arms and Holm correction.
  - Preregister before running. No confirmatory run is started.
- **Evidence and tests.** Evidence: `docs/evidence/h_r3_pilot_2026-10-18/`. Tests:
  `test_h_r3_analysis.py` 7 OK and `test_h_r3_arms.py` 6 OK.
- **Preservation.** Policy F, RMS and earlier raw records are unchanged. The three main-checkout WIP
  files and stash `23ddb33` are unchanged.
- **Next.** Independent Fable 5.1 read-only review, then a branch-only push.

## 2026-10-18 — H-R3 independent Fable 5.1 review: ACCEPT_WITH_CORRECTIONS, corrections recorded

- **Review.** A read-only `claude-fable-5-1` subagent reviewed `b6aba18` and completed on the first
  attempt. It recomputed the results from raw with its own NumPy script, archived in
  `docs/evidence/h_r3_pilot_2026-10-18/review/`.
  - PASS: matching, GT leakage, primary denominator. All primary numbers reproduced.
  - CONCERN: confounding, and a hidden mis-attribution outside the primary population.
- **Defect.** `tools/h_r3_analysis.py` counted a camera detection on a terminal (post-reset) step
  as a reobservation. Corrected FOV_EXIT B1 is 32/83 (not 33); B2−B1 is 50/0 and +60.2 pp. The
  primary result is unchanged. The v1 tool and JSON are kept; there is a new
  `tools/h_r3_review_corrections.py` plus 3 tests (`test_h_r3_analysis.py` 10 OK).
- **Under arm control only:**
  - translation B2 1.65 / B3 1.66 m; in the `001` events, 1.81 / 1.60 m;
  - commanded speed 0.83 / 1.22 m/s;
  - B2 stalled by the safety filter in envs 73, 76 and 84.

  The "+0.39 m" in REPORT was window translation including Policy F, and is superseded. The
  viewpoint-versus-stall confound stays open, which is why the confirmatory design keeps the
  speed-matched B2 and sham-lateral arms.
- **Selection.** Matched = branched by onset step 10 (B0 env 79 reset). The primary events are
  spawn-pose occlusions: first detection at step 0, t0 between 2 and 9.
- **Preservation and binding.**
  - Smoke runs preserved as new raw at `../aerial_gym_simulator/results/h_r3_pilot_v1/smoke/`
    (5/5 and 17/17 verified). Smoke coupling recomputed: 0.00136 m.
  - Analysis tool SHA `42338457…` equals the `5c8afde` blob; the re-run is byte-identical.
- **Records.** REPORT has an append-only addendum. Files: REVIEW.md, `h_r3_review_corrections.json`
  and the smoke run records. The corrections have not had a second independent review.
- **Decision unchanged.** Exploratory; H-R3 PROVISIONAL. No confirmatory run. Next: branch-only
  push after the audit.

## 2026-10-18 — H-R3 P02 exploratory comparison preregistered before implementation

- User accepts P01 only as exploratory and authorizes P02 fair-comparison preparation plus at
  most two new exploratory seeds. Base fbee900b; H-R3 remains PROVISIONAL. Existing26 raw
  manifests/5,835 members and5,955 tracked-file hashes verified; main WIP3/stash preserved.
- New docs/plans/h_r3_p02.json/.md fix B4 sham SIDE and B5 same-state nominal-budget pursuit,
  fixed20-step interventions, spatial detector/silhouette association primary plus old metrics,
  runner-only fixed-N RNG isolation, full prefix/sensor equality and forced-other-reset proof.
  Achieved effort need not match; >10% diagnostic imbalance prevents a pure viewpoint claim.
- Focused CPU then N16/180step seed4601 smoke (six arms+forced-reset+evaluator-off controls),
  necessary focused regression, then ONLY4601/4602 N128/600step (12processes). No expansion for
  low event counts. Exact guards/metrics and per-class/seed-cluster analysis fixed before code.
- All old production/P01 files remain frozen; new P02-only modules/tools/tests, no new sensor
  correction/PPO/Planner/P-L1/G-L1/main operations. Session start17:42KST, conservative wrap-up
  21:42KST; actual quota deadline unavailable. Next implement and focused-test these units.

## 2026-10-18 — H-R3 P02 isolated runner source, before GPU measurement

Authorized exploratory scope only: frozen P01/base fbee900b remains untouched; H-R3 remains PROVISIONAL.
Preregistration 4083c6c fixes seeds 4601/4602, six arms and the mechanics smoke. Amendment1 documents
selected-row reset-cache isolation discovered before GPU measurement; no production file changes.
New P02-only files: tools/h_r3_p02_{rng,launcher,run,analysis,planning}.py,
motar_eval/h_r3_p02_{arms,identity}.py and tests/test_h_r3_p02_{rng,runner,analysis,planning,arms,identity}.py.
CPU validation: 66 focused H-R3 tests, 14 E-L0 tests and 13 EQ-1D tests passed (93 total).
Reviewed explicit source scope, independent mask/oracle fixtures, reset token/cache isolation,
fixed-window controls, terminal-first scoring, nominal-budget shadows and two-cluster limitations.
The 30% own-trigger collision stop applies to smoke only, as preregistered; main safety remains reported.
GPU runtime, forced-reset physical noninterference and actual detector-evaluator noninterference are
NOT_TESTED at this commit. Next: committed-source eight-process smoke, then only on PASS the two-seed pilot.
No production/sensor correction, checkpoint, P01 raw or historical results edited; two pre-existing
untracked raw symlinks remain excluded. No GPU, PPO, main merge or push occurred in this unit.
Session resumed after account quota interruption; actual quota deadline unavailable. Original
17:42 KST start and conservative 21:42 KST wrap-up retained, with verified commits/handoff reserved.

## 2026-10-18 — P02 preflight compatibility correction before first GPU launch

First read-only preflight rejected the preregistered smoke path under results/: inherited EQ-1D
smoke mode only permits temporary output and relaxes HEAD/tree checks. P02 now invokes EQ-1D's
strict committed-run preflight for both mechanics and main, preserving its preregistered path and
strengthening exact-HEAD/clean-tree enforcement. No GPU process was started; no analysis gate,
seed, output identifier or preregistration changed. Focused runner contracts: 5 PASS.

## 2026-10-18 — H-R3 P02 SMOKE01 FAIL, fail-closed stop

Source 125690c3c02c619575ec2ed868d2a126734811fc; B0 and forced B0 completed in 51.94 GPU wall-seconds.
Unaffected env8 state/raw-sensor hash diverges at99 (action100), when normal env15 resets but
forced env15 does not. Synthetic probes and unaffected target trajectories match. Main did not start.
FAIL is preserved in docs/evidence/h_r3_p02_2026-10-18/smoke01_failed/ with original run report and
manifest; raw remains ../aerial_gym_simulator/results/h_r3_p02_v1/HR3-P02-SMOKE01, immutable.
Suspected full PhysX root setter cross-env effect is under runner-only investigation. No effect
estimate or confirmation claim; equality gates are not relaxed. Next: committed instance-only
indexed/batched reset write repair and fresh SMOKE02 before any main pilot.

## 2026-10-18 — P02 amendment2, batched selected-environment reset writes

Following SMOKE01 FAIL, P02-only RNG wrapper queues manager/task reset writes and submits one
indexed actor-root union after all task-reset tokens are consumed. Other environments are not
submitted to PhysX. No-DOF/layout/API success guards fail closed. Production code is untouched.
The forced env15 reset at40 now joins the ordinary reset transaction before selection, after
physical telemetry capture, avoiding a second setter between physics steps. Amendment2 retains
all gates and records fresh immutable HR3-P02-SMOKE02. P01 and SMOKE01 remain unchanged.
Focused CPU H-R3 suite: 69 PASS, including three new indexed setter/layout/failure tests;
previous E-L0 14 and EQ-1D 13 PASS remain applicable (96 distinct focused tests total).
GPU proof is still NOT_TESTED for this repair. Next: exact-source SMOKE02; main only after PASS.
Files: docs/plans/h_r3_p02_amendment2.md, tools/h_r3_p02_{rng,launcher,run}.py,
tests/test_h_r3_p02_rng.py and this append-only log.

## 2026-10-18 — H-R3 P02 SMOKE02 PASS, committed mechanics evidence

Source 1ca0c8a; all eight processes completed, 208.14 GPU wall-seconds, peak4754MiB.
Independent stored-trace analysis: integrity PASS, zero prebranch mismatches, 16 matched triggers;
FULL2/CENTRE_ONLY0/PARTIAL0/FOV_EXIT14. This is mechanics only, not effect evidence.
Forced env15 reset40 leaves other15 envs' full state/raw RGB-D/LiDAR/action/probes bitwise identical
through180 steps. Evaluator OFF/ON all16 envs likewise identical. All six own-trigger safety
fractions0/16; B3/B4 active lateral samples135/140; nominal norm error2.3841858e-7m/s <1e-6.
Manifest member hashes/sizes verified. Compact smoke analysis/report/manifest committed under
docs/evidence/h_r3_p02_2026-10-18; raw stays outside Git at HR3-P02-SMOKE02. SMOKE01 FAIL retained.
Next authorized unit: exactly seeds4601/4602, six arms,128envs,600steps; no adaptive expansion.
Runtime files and all preregistration/code/test hashes remain unchanged from this passing smoke.
No production/checkpoint/P01 edits, main merge or push.

## 2026-10-18 — H-R3 P02 main completed, INTEGRITY FAIL / confirmation NO-GO

All12 processes (seeds4601/4602, B0–B5,128envs,600steps) finished at source
 d64cf84185018ab720040f266a4a481929cfa62b,2359.00 GPU process wall-seconds,peak5402MiB.
Frozen analysis FAIL:246 reference triggers,203 all-arm matched,53 integrity reasons including
non-trigger rows; geometric candidates56(FULL44,CENTRE_ONLY12,PARTIAL0),14 with bad prefixes.
FOV_EXIT181 and VISIBLE9 remain separate. No event is dropped to salvage causal inference.
INVALID nominal equal-seed differences only: B3−B2+5.61pp,B3−B4−10.45pp,B3−B5+8.84pp.
B2/B3/B4/B5 spatial successes34/37/43/32 of56; these are not valid matched causal effects.
All56 B0 immediate pre-loss spatial identities are confirmed, but matching failure is unresolved.
Nominal budget parity does not ensure realized effort parity; prereg10% diagnostic not jointly met.
N16 SMOKE02 PASS did not establish N128 independence. No additional GPU/seed/retry/confirmation starts.
Read-only onset audit: seed4602 step7 env2 and seed4601 step11 env1 differ in state/raw-sensor
hashes at first differing other-env reset sets, with recorded numeric state/actions/probes equal.
WarpEnv.reset_idx globally recomputes vertices despite selected env_ids; this is a source-consistent
candidate, not a proven numerical cause (mesh vertices/per-modality raw NOT_RECORDED).
Full report, original FAIL analysis, manifest, CPU logs and conditional planning grid are recorded
under docs/evidence/h_r3_p02_2026-10-18. Planning is HOLD, not a recommendation to launch32seeds.
Preservation PASS:5954 original tracked files unchanged except append-only WORKLOG;26 historical
manifests/5835 raw members plus new manifests verified; main cb644bbe,WIP3,stash,FrozenF unchanged.
Raw payload remains outside Git; external backup NOT_ESTABLISHED. Production/P01 untouched.
Next: result commit then independent Fable5.1 read-only review. H-R3 stays PROVISIONAL; no PPO,
production sensor correction/Planner, main merge/push, force-push/history rewrite or data deletion.

## 2026-10-18 — P02 independent Fable5.1 review and qualified NO-GO record

Result b98b400 reviewed by actual canonical claude-fable-5-1. First broad review timed out900s,
no verdict; its transcript retained outside Git. Focused same-model follow-up completed235.86s,
source/arithmetic review only (no independent CPU/GPU tests or raw NPZ verification), verdictNO-GO.
Review accepts common-prefix failure, target-spatial scoring/firewall, terminal-first logic and
report arithmetic; warns about unqualified postbranch sensors, weak synthetic probes, smoke40
blindspot, realized effort imbalance and planning assumptions. Full review retained verbatim.
Root source-check response corrects item7: cited task root writes are inside reset_idx and queued
by the selected-row wrapper; not a proven outside-reset bypass. Sham-side agreement does not imply
exact50% episode-effect dilution. Target mask is occlusion-aware in analytic kernel; all12 existing
bulk-eval receipts haveD8OFF. Integer pixel centers match renderer/scorer. Numerical geometry
fidelity and exact Warp cause remain NOT_PROVEN/NOT_RECORDED; no code repair or GPU follows.
New evidence includes decision.json, CONFIRMATION_HOLD.json, review/response/receipt/manifest,
source checks, complete changed-file index, and NEXT_VALIDATION_PLAN.md (plan only). CPU1–2h then
separately reviewed N128 mechanics10–20min are estimates for future work, not started. H-R3 remains
PROVISIONAL; invalid56-candidate outcomes are not matched causal effects or power estimates.
Preliminary full unpublished-history audit throughb98b400 scanned7commits/48blobs/18,090,000bytes,
no secret/payload/new symlink/gitlink or WIP-block hits. Project/provenance local paths were reviewed.
Final HEAD requires a refreshed full scan and remote recheck before an ordinary branch-only push.
Main/WIP/stash/FrozenF/historicalRaw preserved; external backup NOT_ESTABLISHED. No main merge,
force/history rewrite, data deletion, new sensor/controller correction, PPO or Planner work.
Session wrap-up: GPU ended, both review processes ended, verified work committed; remaining research
is actual-N128 isolation qualification and a fresh fair-comparison design after user review.

## 2026-10-18 — Environment Isolation Qualification preregistration

User authorizes only CPU geometry/rootcause reproduction and a bounded actual-N128 diagnostic,
not P03. Base e6814a675a7b0d645d24e36b48bbeb2d6681f706, branch codex/mt-p1, protected raw symlinks2.
New plan docs/plans/h_r3_env_isolation_v1.{json,md}: five B0 processes,seed4602,N128,40steps,
legacy normal/forced and fixed normal/forced/evaluatorOFF; force127 atstep2 with natural-reset
absence required. Original production/P01/P02/frozen policy/actor898/RGB-D+LiDAR preserved.
CPU implementation is new opt-in module/tests only; actual Warp CPU independent oracle evidence
will be committed with the amendment/source before GPU. No GPU launched at this commit.
Session start21:56KST; actual quota deadline unknown; conservative wrap-up01:56KST Oct19 reserves
verification/commit/handoff before any presumed five-hour window. No deletion, main merge/push,
force/history rewrite, retraining, Planner, extra exploratory seed or confirmation.


## 2026-10-18 — Environment isolation CPU qualification and diagnostic source

User-authorized minimal isolation qualification only. Independent float64 SE(3)/ray oracle and actual Warp CPU BVH tests reproduce global-write/selected-refit cross-environment mutation, including tiny quaternion normalization. Selected-only evaluation wrapper preserves untouched geometry and updates selected mesh correctly. 24 focused tests PASS; production/P01/P02 source unchanged. Amendment1 and new bounded five-process N128 B0 runner are frozen before ISO-Q01 GPU diagnostics. H-R3 remains PROVISIONAL / CONFIRMATION HOLD; no historical P02 cause proof or P03 authorization. CPU evidence: docs/evidence/h_r3_env_isolation_2026-10-18/.

ISO-Q01 preserved: normal B0 completed40 steps, then nested-output completion validation failed closed before second launch. Amendment2 fixes only new supervisor path validation, adds regression, and preregisters fresh ISO-Q02 with identical scientific gates. No source edits occurred while GPU process was running.

## 2026-10-18 — ISO-Q02 Mechanics GO, H-R3 confirmation remains HOLD

Source9dabd3c, seed4602/N128/moving160bars/40steps: legacy force127 at2 changes126 untouched environments RGB/depth/LiDAR and154832 vertices while roots remain equal; selected-only intervention preserves all127 untouched full numeric states/sensors for initial+40steps. Evaluator ON/OFF all128 exact; selected reset parity exact. CPU independent oracle PASS;25 distinct focused tests. Five GPU processes282.644s plus failed bookkeeping attempt52.020s; both raw/manifests retained. Original6006 tracked paths/31 raw manifests5950 members, mainWIP/stash/PolicyF preserved. Qualified only this profile; not retrospective proof of14 historical P02 failures, no P03 or confirmation. Compact evidence/manifests under docs/evidence/h_r3_env_isolation_2026-10-18/. External backup NOT_ESTABLISHED. Next B4/B5 changes are design only.

Focused Fable5.1 review completed on resultbe4514b: scoped Mechanics GO supported, noBLOCKER/HIGH; source/report only, not independent raw/test execution. Accepted LOW metadata/digest limitations. Post-review read-only saved-root check measures19364 mapped actors with translation drift up to1.52587890625e-5m and zero quaternion changes; GPU quaternion-normalization attribution is NOT_PROVEN. Global unrelated vertex refresh remains directly reproduced/removed; internal numerical stage and old14 P02 causes remain unproven. Review/raw receipt and minimal B4/B5 design recorded; no further GPU or P03.

## 2026-10-19 — P03 preparation qualification preregistration

User approves implementation/focusedCPU/boundedGPU qualification only. Preregister newseed4801/N128/160bars,2short16stepB0resetchecks then9long600step qualificationprocesses, aggregate3600s cap, disk8GB/OOM512MiB. New selected-only audit/runtime source, shared preloss budgets forB3/B4/B5, separate sensors/state/prefix and realizedeffort diagnostics. No largeP03/confirmation/push/mainmerge/PPO/planner. Historicaldata/source/WIP/stash protected. Baseline recorded in /tmp/motar_p03prep_20261019/baseline.json; currentremote andlocalce3d10a agree. Actualquota deadlineUNKNOWN; knownsession01:03KST, conservativewrapup05:03KST.

## 2026-10-19 — P03 preparation source and independent review closed

Newopt-in files: tools/h_r3_p03_{isolation,launcher,analysis,run}.py; motar_eval/h_r3_p03_arms.py; four focusedtestmodules. Audit/runtime shareselected-only math/refit; runtime exactGPUbitguards removefullvertexhostcopies. B3/B4/B5 shareprefixfeasiblemagnitude20steps, B4hash episode/event/decision; B5nominalbudgetonly withrealizeddiagnostics.

| CPU stage | Tests | Result |
|---|---:|---|
| Initialfocused |51|PASS|
| Postreviewfocused |52|PASS|

OneFable5.1 review completedCONDITIONAL/noBLOCKER/HIGH. ClosedMEDIUM smallpositiveinvaliddistance horizontalabstention withregression+independent8casecheck; actualpreflight/envbuilder fields andN128CPUfakeinitialcounter probesPASS. Reviewresponsehashes bindpostfixsource. Originalsource/WIP/stash/manifeststat preservationPASS; historicalrawfullrehashnotrepeatedperuser. GPU remainsNOT_TESTED, expected next action frozenfullsourcecommit then registeredHR3-P03-Q01 qualification only. No push/mainmerge/largepilot/confirmation.

## 2026-10-19 — P03 preparation qualification GO, viewpoint attribution INCONCLUSIVE

Source `0e8790109a26abdb6d432b50cb7a6b31e9273e9c`, RunID HR3-P03-Q01, seed4801/N128/moving160bars:
11/11 registered processes PASS (two16step, nine600step). Selected-only reset preserves127 untouched
envs; evaluatorOFF/ON and audit/runtime all128 exact through600steps plus initial. Split RGB/depth/
LiDAR, state/history/actions and registered numeric windows agree. Baseline step2 naturalreset empty,
forcedonly127, chronology/refit/indexedroots PASS. All121 firstloss triggers match across B0–B5;
FULL21/CENTRE_ONLY5/PARTIAL0, FOV_EXIT95 separate. Twozero-lateral events retained among26primary.

| Arm | Spatial identity-correct reobservation by2s | Rate |
| --- | --- | --- |
| B0 | 21/26 | 80.77% |
| B1 | 13/26 | 50.00% |
| B2 | 14/26 | 53.85% |
| B3 | 22/26 | 84.62% |
| B4 | 18/26 | 69.23% |
| B5 | 13/26 | 50.00% |

Descriptive B3−B2/B4/B5 +30.77/+15.38/+34.62pp, no populationp/CI with onequalificationseed.
Sharedprefix nominalbudget/sham PASS, but scene-level XYpath imbalance29.51/20.25/20.59% and
actualspeed imbalance30.96/20.89/21.34% exceed registered10% engineeringdiagnostic. Pureviewpoint
INCONCLUSIVE. Groupmean proximity does not establish scene-level matching. P01/P02 outcomes are
not reused. Primaryidentity differs from trackerfreshness; PARTIAL unobserved, no effectclaim.
Additional saved-trace originalepisode followup is posthocdescriptive: B0/B1/B2/B3/B4/B5 capture
21/22/21/24/25/24 of26, crash5/4/5/2/1/2, timeout0/censor0. After2s FrozenF resumes; reobservation
alone is not tasksuccess. NearestLiDAR includes targetreturns; trueobstacleclearance, mechanical
energy andsafeabort NOT_RECORDED. No sensorrealism/generalcausalclaim.

GPUprocesswall 2086.125s (34.77min), supervisor2119.587s under3600s;
peakwholedevice5398/8192MiB, raw1,735,489,055bytes, diskafter13.900GB.
MatchedB0 runtime wall20.41% andoutputbytes25.65% lower than audit, singlepairdescriptive only.
CPU52PASS; oneFable5.1 conditional source review closed beforeGPU, no claim of FableGPU execution.
FullnewrawSHA inventory221members PASS, manifest50401c0bbf0211758d4cf466f3465fa00e977f10ce19b220c59017e655bb2099.
Historicalpreservation6035originalpaths,12manifestSHA/463memberstatchecks, mainWIP3/stash/FrozenF/RMS
unchanged; no historicalpayloadfullrehash repeated. Userdeclinedbackup/bundle, no deletion.

Resultdocs/compactJSON/RAW_MANIFEST andCPU-only summarize_results.py are in
`docs/evidence/h_r3_p03_preparation_2026-10-19/`; exactfilelist CHANGED_FILES.md.
Next: userreview NEXT_P03_PLAN.md estimand/controlproposal first; optionalseeds4802/4803 B0/B2/B3/B4/B5
10processpilot is PLANNED/NOT_EXECUTED, requiresapproval. ConfirmationHOLD with assumptiononly
Holm/seedcluster/samplesize sensitivity plan. No ownedGPU/reviewprocess remains; no push/merge,
PPO/planner/newlineage/largepilot. Verifiedauthorizedunit complete; results localcommit only.
ActualquotadeadlineUNKNOWN, conservativewrapup05:03KST; nextsession mustreview, notautoexecute.

## 2026-10-19 — Beads + Claude-Mem operating system set up; open work migrated to Beads; state docs added

- **Environment:**
  - Ubuntu 20.04 (glibc 2.31), Claude Code 2.1.302.
  - System Node is v10.19.0 and is left unchanged.
  - Node 20.20.2 and Go 1.27.2 are in a separate conda env, `devtools`; `aerialgym` and the system
    packages are untouched.
- **Beads 1.3.1:**
  - The official release binary needs glibc 2.34, so `bd` was built from source with
    `go install … @v1.3.1` (CGO, `gms_pure_go`) and installed to `~/.local/bin/bd`. Go caches were
    removed afterwards.
  - `bd init --skip-agents --skip-hooks -p motar` put the database in the main checkout's `.beads/`,
    which all worktrees share. It is untracked via `.git/info/exclude`; no Beads git hooks.
  - init auto-added a Dolt remote pointing at the GitHub origin; it was removed before any write.
    `git ls-remote` shows no Dolt refs. Metrics are off.
  - `bd setup claude` added a SessionStart `bd prime` hook in `.claude/settings.json` and a managed
    block in AGENTS.md. CLAUDE.md is byte-unchanged.
  - Checks: `bd setup claude --check` OK, and embedded `bd doctor` checks (artifacts, conventions,
    pollution) pass.
- **Claude-Mem 14.0.1:**
  - Installed with `npx claude-mem install --ide claude-code --provider claude`, with
    `DO_NOT_TRACK=1` and npm legacy-peer-deps to work around an npm 10.8.2 bug.
  - Plugin registered in the user settings (`enabledPlugins`). Cloud sync is off and native
    auto-memory is left enabled. The installer added Bun to `~/.bashrc`.
  - Telemetry opted out in `~/.claude-mem/telemetry.json`. The installer did contact cmem.ai once,
    to create a sign-in link, which was not opened.
  - Worker healthy on 127.0.0.1:37700. Doctor: all required checks OK except the npx PATH artifact
    for the launcher; the real launcher reports protocol 1.
  - Known limits:
    - tree-sitter CLI needs glibc 2.35, so `smart_search`/`smart_outline` are off;
    - the SessionStart `ensure-launcher.cjs` hook fails under system Node v10 (non-blocking).
- **Migration (sources: subagent inventory of plans, evidence, the WORKLOG tail and memory):** 29
  Beads issues.
  - 6 epics (one per ROADMAP milestone) and 23 tasks/decisions/bugs. Items already done or declined
    were not migrated.
  - New `docs/PROJECT_STATE.md`, `docs/ROADMAP.md` and `docs/DECISIONS.md`, registered in the
    `docs/README.md` table.
  - New sections: `docs/OPERATIONS.md` §9 and an AGENTS.md precedence section placed outside the
    managed block. No `docs/HISTORY/` directory, because `docs/HISTORY.md` already holds that role.
- **Tests:**
  - `test_canonical_docs` and `test_branch_policy` OK; `check_public_docs` PASS; `git diff --check` OK.
  - PUBLIC_CPU **FAIL: 2,739 ran, 0 failures, 4 errors**, reproduced twice. All 4 are in
    `test_navrl_detect_resolution`, which passes alone. They are caused by `test_h_r3_p03_isolation`
    (from `0e87901`) running in the same process, so they predate this docs-only change. Filed as
    `motar-6nn.5`.
- **Next:** `bd ready` (`motar-d43.1`, `motar-6nn.1`, `motar-lp5.1`). No push. User decisions are
  pending: Node 20 as the default `node`, and claude-mem sign-in, which is declined by default.

## 2026-10-19 — Occlusion-handling algorithm v1: G0–G3 research design (25-paper basis); BOIA recommended; G4 awaits approval

- **Scope.** Approved: G0–G3 only (state/PDF check, reading and source audit, MOTAR audit, design).
  Nothing was implemented or run on a GPU, and no production file was edited. Beads epic `motar-3p3`:
  G0/G1/G2/G3 closed; G1b (`.6`) and G4 (`.5`, needs approval) open.
- **G0 papers.** The user's inventory came from another machine.
  - 5 PDFs were found locally with the same SHA-256, and 14 more were downloaded (arXiv/CVF) with
    identical SHA-256: **19 identical** in total.
  - 4 are different versions: EGO-Planner v2, ORTrack v1, Star-Convex v1, Lee SE(3) arXiv v1.
  - 2 are NOT_AVAILABLE (YOPO, IEEE only; OCTrack, not found) and are not summarised.
  - PDFs are in `reference/papers_occlusion_v1/` (outside Git), with a manifest.
- **G1.** 23 papers read: 18 FULL_READ, 5 METHOD_REVIEWED, with page/equation refs. 11 official
  repos audited by no-checkout clones (commit, licence, file:line), none run, so CODE_VERIFIED = 0.
  The clones were deleted afterwards.
  - Licence gate: UAST, YOPO and YOPO-Tracker are MIT; Eva-Tracker is AGPL; Elastic and EGO are GPL.
- **G2 MOTAR facts (file:line in `notes/M1`, `notes/M2`; spot-checked):**
  - **Oracle-grade detector.** The renderer paints the GT silhouette red and a fixed 1×1 conv
    recovers it.
  - **The riskcap governor is not a brake.** Its 2.0 m/s floor holds at any clearance.
  - The camera has no innovation gate, and its R is diagonal in world axes (a new finding).
  - The terminal observation is post-reset.
  - Planner actions enter Policy F's `prev_action`.
- **G2 failure data (`notes/M3`, associations only).** The KROC arm capture totals reproduce exactly.
  - Policy F re-observes FOV exits 96–99 % of the time and geometric losses 77–82 % within 2 s;
    fused resumption is 100 %.
  - Visible-start failures are crashes: 25–34 % happened with an in-view occlusion open, against a
    1.4–15 % time share.
  - Crash within 2 s after an incident geometric-occlusion onset: 3.23 % (160 bars), 3.82 % (205).
  - Hidden-start never-acquired failures are 32–62 %, a separate problem.
- **Hypothesis rejected for the MVP target:** "re-observation is Policy F's main headroom". Measured:
  re-observation is already 96–99 % for FOV exits and 100 % after restoration.
- **G3 design.** BOIA, belief-conditioned occlusion/interception arbitration over the frozen
  Policy F:
  - joint Monte Carlo detection forecast and BPOD expected covariance;
  - a governor-aware rollout of 20 candidates, Policy F's own command included;
  - a two-tier hard screen (fixed after finding 0.47–0.59 m gaps) plus FASTER-style stopping
    feasibility;
  - capture-aware cost, calibrated-advantage hysteresis, terminal-first handling.
  - Candidate A (reactive) is the baseline and C (learned scorer) the extension; the scores were
    A 17, B 24, C 15.
- **Novelty.** Elements (a), (b) and (d) are prior art (BPOD, UAST/YOPO, FASTER). Element (c) is
  unverified outside the 25 papers (G1b).
- **Experiment plan.** Arms F0–F5; primary endpoint is the Aalen–Johansen crash CIF within 2 s of
  onset, with capture/crash guards and a detector-realism factor; gates V0–V8.
- **Files.** `docs/research/occlusion_algorithm_v1/` (00–12, `paper_manifest.json`, `notes/` with
  10 working notes and the M3 scripts); `docs/ROADMAP.md` M7.
- **Next.** The user's decision on G4-U1, the CPU geometry and visibility kernel
  (`12_next_approval.md`). No push.

## 2026-10-19 — G1-R supplied originals read; CPU U1–U7 authority recorded

Base a4472d81; user G1-R/G4 CPU-only approval in D-2026-10-19-3. Startup7.975GB was stopped
under the attachment8GB floor; user freedspace and amended the stop to3GB; resume9.548GB.
No agent data deletion, backup/bundle, simulator/GPU, PPO, productionedit or remoteaction.

| Paper population | Unique papers | Pages | CumulativeFULL_READ | Scope now |
| --- | ---: | ---: | ---: | --- |
| Original25 |25|319|25|11newfulloriginalreads +14identicalpriorFULLspotchecks|
| Extra4 |4|33|4|4newfullreads|
| Files |30|360|29unique|EGOduplicate8pages retained, sameSHA|

Manifestv2: original19samebytes/6nowread;24inventorymatches, YOPOinventorySHAnull; no mismatch.
Bothv1manifests preserved, bothv2copies identical; PDF30/30SHAunchanged. CODE_VERIFIED0/REPRODUCED0.
YOPOoriginal -J/highscore differs from auditedYOPO-Simple +J/argmin. OCTrackCADB meanslayerdepth,
notmetricdepth; no calibratedpdet. PRIMER pp2–3 establishes learnedplanreject/priorfallback, so
broadarbitrationnovelty NOT_NOVEL_ENOUGH. Narrowexpectedadvantage/hysteresis FrozenF remains
CANDIDATE_CONTRIBUTION_UNVERIFIED; G1bopen. PPTrackeronlineGTinitialboxes mustnotenterBOIA.
BPODindependence explicit, biasnotuniversallyoptimistic; UASTEq13product/Rnormalizationconfirmed.
LeeCDCmap corrected; ORmaskcomplement remainsinternalinconsistency; suspectunusedsourceformulas
notported. Conclusion13 MINOR_ADJUSTMENTS_PROPOSED,07–09equations/defaultsunmodified.
Defaulttau_v.4 scalarbraking3.52m/s error12.56%:10%targetNOT_MET,25%hardfailureNOT_TRIGGERED;
retainprior andreportlimitation, no calibration/tuning. Barpool40distinctURDFs needsdeclaredprior.

PublicdocsPASS, researchlinksPASS, canonical25/25 +branch4/4PASS, JSON/count/copy/PDFchecksPASS.
G1-R evidence: docs/research/occlusion_algorithm_v1/{paper_manifest,reading_receipts,g1r_validation}.json,
notesP1–P6,13_design_deltas.md. Fiveproposalissues recordedin13; G1-Rmotar-3p3.7 closesaftercommit.
Next: approvedCPUU1–U7 sequentialunits (motar-3p3.5.1–.7), testsbeforeeachlocalcommit; U3/U5/U7
PUBLIC_CPU compareexisting4errors. G5rawcalibration/simulator/GPU remainunapproved; nopush/merge.
Sessionstart13:38KST, actualquotadeadlineUNKNOWN, conservativewrapup17:38KST; preservehandoff.

## 2026-10-19 — BOIA U1 CPU implementation

Files: motar_eval/boia/__init__.py, motar_eval/boia/types.py, motar_eval/boia/geometry.py, motar_eval/boia/visibility.py, tests/test_boia_geometry_visibility.py.
FocusedCPU 21 tests PASS, failures0/errors0, 0.051s. 368source lines; exact sector-crossing free model, explicit-prior pointdiscs, MC1024 antithetic singlebar and positive-correlated independent-product bias checks. Root near-boundary falseclear and NaN stress bugs fixed before commit; independent read-only geometry/analytic review found no remaining HIGH. Model validity/foreground self-exclusion remain unqualified. No global RNG or TF32 distance-matrix expansion.
Receipts g4_u1_validation.json and g4_u1_tests.txt in docs/research/occlusion_algorithm_v1/.
NewCPUoptin only; no simulator/GPU/production/rawcalibration/PPO/push/merge. Next: diffreview/localcommit thennextunitgate.

## 2026-10-19 — BOIA U2 CPU implementation

Files: motar_eval/boia/access.py, tests/test_boia_access.py.
FocusedCPU 14 tests PASS, failures0/errors0, 0.031s. Whitelist-only detached sensor copies; nested forbidden-value mutations, single LiDAR read, calibration and yaw checks PASS. User U4 target clarification and resumed session recorded without changing frozen design.
Receipts g4_u2_validation.json and g4_u2_tests.txt in docs/research/occlusion_algorithm_v1/.
NewCPUoptin only; no simulator/GPU/production/rawcalibration/PPO/push/merge. Next: diffreview/localcommit thennextunitgate.

## 2026-10-19 — BOIA U3 CPU implementation

Files: motar_eval/boia/belief.py, tests/test_boia_belief.py.
FocusedCPU 14 tests PASS, failures0/errors0, 0.036s. Independent scalar CV and Joseph checks, exact zero-probability preservation, PSD, explicit-generator sampling and retry diagnostics PASS. PUBLIC_CPU retains only the four documented detect-resolution errors (motar-6nn.5); no new BOIA error. No raw calibration.
PUBLIC_CPU 2788 run, failures0/errors4 (existingmotar-6nn.5 detect-resolution pollution), skipped10; newBOIAfailures/errors0.
Receipts g4_u3_validation.json and g4_u3_tests.txt in docs/research/occlusion_algorithm_v1/.
NewCPUoptin only; no simulator/GPU/production/rawcalibration/PPO/push/merge. Next: diffreview/localcommit thennextunitgate.

## 2026-10-19 — BOIA U4 CPU implementation

Files: motar_eval/boia/dynamics.py, tests/test_boia_dynamics.py.
FocusedCPU 11 tests PASS, failures0/errors0, 3.070s. Focused11PASS; original raw-scan/riskcap arithmetic and diagnostics bitwise match in isolated CPU children. Prior braking errors4.878%,7.143%,12.5605%:10% target missed at3.52m/s,25% hard gate passed; user explicitly permits later CPU units. Fixed tau_v=.4, no raw fit.
Receipts g4_u4_validation.json and g4_u4_tests.txt in docs/research/occlusion_algorithm_v1/.
NewCPUoptin only; no simulator/GPU/production/rawcalibration/PPO/push/merge. Next: diffreview/localcommit thennextunitgate.

## 2026-10-19 — BOIA U5 CPU implementation

Files: motar_eval/boia/candidates.py, motar_eval/boia/safety.py, tests/test_boia_candidates_safety.py.
FocusedCPU 16 tests PASS, failures0/errors0, 0.021s. K20 exact F, inactive fallback and minimum-clear arcs PASS. Swept-segment hard/unknown and reaction-inclusive stopping checks PASS;0.55m gap .6m/s accepted and2m/s rejected;2m/s0.8m stop rejected. Soft.398m diagnostic kept separate from1m cost. PUBLIC_CPU retains four existing errors only.
PUBLIC_CPU 2815 run, failures0/errors4 (existingmotar-6nn.5 detect-resolution pollution), skipped10; newBOIAfailures/errors0.
Receipts g4_u5_validation.json and g4_u5_tests.txt in docs/research/occlusion_algorithm_v1/.
NewCPUoptin only; no simulator/GPU/production/rawcalibration/PPO/push/merge. Next: diffreview/localcommit thennextunitgate.

## 2026-10-19 — BOIA U6 CPU implementation

Files: motar_eval/boia/cost.py, motar_eval/boia/arbitration.py, motar_eval/boia/fallback.py, motar_eval/boia/terminal.py, tests/test_boia_arbitration.py.
FocusedCPU 17 tests PASS, failures0/errors0, 0.035s. Focused17PASS; independent cost oracle, exact engaged-step dwell, safety/terminal/mode handling PASS. Independent review MEDIUM advantage direct-call bug fixed with regression. Separate specification-conforming target-return known-free counterexample is NOT_CORRECTED (motar-3p3.13); G5 calibrated visibility/supervisor qualification blocked, not a CPU software gate failure.
Receipts g4_u6_validation.json and g4_u6_tests.txt in docs/research/occlusion_algorithm_v1/.
NewCPUoptin only; no simulator/GPU/production/rawcalibration/PPO/push/merge. Next: diffreview/localcommit thennextunitgate.

## 2026-10-19 — BOIA U7 CPU implementation, synthetic orchestration and raw schema inventory

Files: motar_eval/boia/planner.py, motar_eval/boia/trace.py, motar_eval/boia/types.py (two optional Decision fields),
tests/test_boia_planner.py, tools/boia_replay.py, tools/boia_raw_inventory.py, docs/research/occlusion_algorithm_v1/{raw_inventory,g4_cpu_timing,g4_u7_validation}.json, g4_u7_tests.txt.
Focused CPU 16 tests PASS, failures 0/errors 0, 8.6 s. All seven BOIA test files pass standalone (109 tests).
PUBLIC_CPU 2848 run, failures 0/errors 4 (existing motar-6nn.5 detect-resolution pollution), skipped 10; new BOIA failures/errors 0.
One cold CPU decision (N128, K20, M32, H10, single thread) took 12.9 s: NOT_A_GPU_MEASUREMENT, the 5 ms GPU target is NOT_TESTED.
Raw inventory is representative headers only (payload integrity not verified, field time alignment NOT_TESTED); no calibration conclusion.
Unresolved and blocking G5: target-return known-free counterexample (motar-3p3.13) and the 3.52 m/s braking-prior miss (12.56 percent against a 10 percent sanity target; the 25 percent hard gate passed). 07-09 unchanged.
New CPU opt-in only; no simulator/GPU/production/raw calibration/PPO/main merge. Authorised push of codex/mt-p1 follows in a separate step.

## 2026-10-20 — BOIA G4 P0-A/B CPU geometry correction

Authority: precise source audit/confirmed P0 fixes, base13d5f195399bf1a7f1cdf9ddeccd3338d8e34c0f; CPU only.
Changed opt-in geometry.exclude_target to ABSTAIN/preserve valid first hits; known_free projects each elevation before minimum; visibility.forecast/bpod_analytic use optical XY origin. Invalid free contexts fail closed. No production path/actor/tracker/simulator change.
Independent CPU regression: geometry23/23 PASS. Isolated base proof17 methods:13 failing assertion entries and5 missing-new-API errors; defensive-context proof2 methods/22 failing subtest entries. Proofs bind base/source/test SHA. Root initial joint BOIA156/156 PASS; four later helper checks pass in geometry23 and are included in frozen-tree follow-up verification.
Two original U1 expectations corrected explicitly: uncertain target-like points are retained, and known-free expected radii use scalar cos(elevation). Historical tests/receipts remain in base history; no threshold relaxation.
Evidence: docs/evidence/boia_g4_p0_2026-10-20/geometry_*.{md,json,txt}. B03 sparse physical coverage and B04 target-self-hit visibility remain BLOCKED. No ray filling, GT classification, Raw/checkpoint writes, GPU, PPO, push or merge. Protected results symlinks, main WIP and stash preserved. G5 HOLD.

## 2026-10-20 — BOIA G4 P0-C/D physical-radius and internal-stop CPU correction

Parent9aaf4b5; approved audit base13d5f195. types.VERIFIED_COLLISION_RADIUS_M/r_hard now use .28×.28×.08 m collision-box full half-diagonal .201990099 m; safety.screen prevents caller shrinking and uses this floor for swept and stopping checks. safety._stopping_envelope takes max(empirical total, own surrogate continuous bound + one reaction); .6/1.2 m/s tails grow .1338/.4152→.30/.60 m. No empirical-table or production-governor/controller edit.
Independent base FAIL proof: C01 accepted15 tests/19 failing assertions or subtests; D01 pre-tail19 tests/10 failures. Final P0 safety19 + unchanged U516 + U411 =46 PASS. Independent XML/SE(3), six-speed, geometric-series/saturation and reaction-once oracles; detailed source bindings in safety_audit.{md,json}.
C02 whole-body unknown-space containment remains BLOCKED. C03 uncertainty budgets NOT_RECORDED; actual low-speed/state-dependent Lee response NOT_TESTED; high-speed prior -12.56% remains LIMITED_VALIDITY under the user's <=25% CPU-continuation permission. Zero command is not actual stop; all sampled candidates failing is not physical inevitability. G5 HOLD.
No production/simulator/Raw/checkpoint/actor898/PPO changes, GPU run, push or merge. M2 receives a separately tracked explicit wording amendment, preserving historical text.

## 2026-10-20 — BOIA G4 complete source audit, CPU receipts and explicit model amendment

Source commits9aaf4b512c2a72d7cd78a208e6bfd891a30a548a and5094af97cf8add10c37abe58eb63c19a154e34bf. All15 BOIA modules/60 base functions individually source-read; corrected tree63 functions joined to explicit contracts. Canonical register8P0/16P1/2P2:5 P0 corrected at CPU level;3 remain BLOCKED (sparse free-space, target/foreground first-hit ambiguity, full-body containment). Several P1 findings are explicitly prescribed scope/uncalibrated assumptions, not proven production incidents. Read-only online audit adds9 independent characterization tests, no online source changes.
Frozen-tree BOIA160/160 PASS,13.082s. PUBLIC_CPU2899,failures0/errors4/skipped10/excluded5,155.117s: overall FAIL with same pre-existing motar-6nn.5 DetectReduction errors. No regression is silently waived. New51 methods include limitation characterizations. CPU-only coldN128/K20/M32/H10/S10 single-thread timing13.2449s total: core10.7210,trace2.5239,SHA2.4942; NOT_A_GPU_MEASUREMENT, no5ms/VRAM claim. Source SHA map matches both timing and source commit.
New audit dir docs/evidence/boia_g4_p0_2026-10-20 contains full requested issue tables, before/after counterexamples, function contracts, four braking models, six-speed radii, future validation design and handoff. Dated amendment14 and banners explicitly correct riskcap cap-floor wording without deleting old research prose or changing07–09/raw/prereg receipts. One new CPU transcript's trailing whitespace normalized only; assertions unchanged and original preserved in geometry commit.
Public docs and new audit relative-link checks PASS; all JSON parses and bound source hashes verified. Main HEAD/WIP3 hashes, stash, checkpointSHA f7022139… and protected symlinks preserved. Raw payloads not rewritten/full-rehashed; external backup remains absent. Disk~9.33GB, stop3GB. No GPU/simulator experiment, production/PPO/Recovery change, push or merge.
G5 HOLD. Follow-up plan only: motar-3p3.13 (B04) and newmotar-3p3.15 (B03/C02); user approval needed for separate CPU resolution design. No owned evaluation process left running. Current audit taskmotar-3p3.14 complete; see HANDOFF.md for next-session entry.

## 2026-10-20 — BOIA G4-R nominal C02 and evidence-aware mission-arbitration design

Authority: user's G4-R instruction at basecdfaffd28534cd37693a6cd678de9766bef4bd25 explicitly forbids even local commit. Approved changes therefore remain UNCOMMITTED for review; no staging/push/merge. Only additive types/geometry/safety opt-in CPU APIs and two new test files; existing planner/arbitration/default behavior, all old BOIA functions/classes and ten existing test files preserved. New capsule containment uses analytic circular-arc/radial-step boundary distances, not a corner-only check. Next-cycle checker retains horizon-end screen, tests actual first.1s segments, then reaction/zero-input backup with64 samples plus complete analytical remainder. Missing error bounds stay explicit; physical qualification always unavailable. Independent review added a first-prefix assumed-time-grid kinematic consistency guard; actual timestamps/plant qualification remain NOT_TESTED.

Final BOIA189/189 PASS (old160+new29),13.384s. Required orthogonal-velocity counterexample: legacy hard/stop True/True; new prefix True,backup False,MODEL_UNSAFE. Before the timing guard, BOIA188 PASS and PUBLIC_CPU2927 run,failures0/errors4/skipped10/excluded5,156.488s; overall FAIL with the identical pre-existing DetectReduction IDs (motar-6nn.5), not a waiver. Broad receipt is bound to pre-guard source; final189 suite binds final source. Independent finite falsification:96capsules,44MODEL_SAFE,92928 sampled boundary witnesses,0 false-safe witnesses; not a sampling proof. New one-shot CPU standalone C02 with zero sensed points,H10/S10/72bins/64backup samples: N1K1=.007870s,N16K20=.461017s,N128K20=3.863113s. Not full planner/GPU/P95/WCET; no real-time claim.

Evidence docs/evidence/boia_g4r_2026-10-20/; design-only proposal/15-row novelty comparison/F0-F5 mechanism draft under docs/research/occlusion_algorithm_v1/g4r_2026-10-20/. New decision design separates safety from utility evidence, retains ambiguous scene hypotheses, calibrates paired one-step-then-F benefit and refuses unsupported forecasts; supported wait options define a prospective intervention window. Robust baseline-regret formula is prior art (Petrik et al.2016), not new. No new arbitrator, sensor whitelist, learned critic, raw calibration or mission effect is implemented. Literal F0 differs from F plus a new mandatory gate; unsafe backup-OFF arms stay offline.

B03/B04 remain BLOCKED; C02 PASS_CPU_MODEL only, not full resolution. Actual3-D free volume, rotor/plant/latency bounds, new evidence calibration and runtime are unresolved; G5 HOLD. High-speed U4/empirical difference12.56% remains LIMITED_VALIDITY, not retuned. Main HEAD/WIP/stash/Policy F hash/protected symlinks/old evidence preserved; Raw payload full rehash NOT_RUN, external backup absent. No GPU/Isaac/PPO/production edit or data deletion. Final manifest, exact changed paths and handoff record current uncommitted state and next approval scope.

## 2026-10-20 — BOIA G4-R3 C02 candidate isolation and final conditional-commit gate

New user authority supersedes the previous no-local-commit restriction for C02 only. Pre-fix candidate-local NaN/time/vertical state poisoned an entire env: A healthy0/19, B[20,0,0] vs[20,19,18]; healthy singleton SAFE became INVALID in mixed batch. Archived exact uncommitted pre-fix source0041a40d and SHA-guarded replay in docs/evidence/boia_g4r3_c02_2026-10-20 preserve the negative control. Pure permutation itself was already invariant; no permutation-only bug is invented.

Only screen_next_cycle changed from G4-R: per-candidate(N,K) finite/step/time/planar validation, distinct common scan validation, pack eligible(env,candidate) pairs with correctly gathered scans, then scatter statuses/metrics/full backup traces. All helper equations and prior29 C02 tests unchanged. New13 independent tests include A-F, common/schema faults, used-field Inf, asymmetric yaw/notch mapping, float32, RNG/input preservation. Final full BOIA202 PASS,0failures/0errors,15.089s. Independent read-only review found no blocking defect; all-invalid and mixed scopes checked.

Final-source PUBLIC_CPU2941 run,0assertion failures/4errors/10skipped/5excluded,160.451s,exit1: aggregate FAIL retained. Result-only observer records every method without changing discovery/order/assertions; all4 DetectReduction IDs, exception chains and terminal frames exactly match prior receipt. No new error/failure; conditional C02 local-commit gate PASS. Source safety SHA b2638ca46324be01858de38144b4a259b425c33970cfb22dc8c58283d3363b1c. Protected assets/source/old artifacts verified before explicit-path staging. Commit includes C02 source/tests and selected old/new compact C02 evidence; prior algorithm-only proposals and mixed G4-R summaries/manifests remain unchanged/untracked. This is not a blanket commit of all WIP.

No GPU/Isaac/PPO/production/governor/controller/online integration/push/merge. B03/B04 and physicalC02 unresolved; G5 HOLD. PART C may begin only after the successful C02 local commit and its new CPU research module must remain uncommitted. Main WIP/stash/PolicyF/checkpoint/protected symlinks preserved; no Raw payload rehash or external backup. Exact scope/hash/commands and final report are in the new C02 evidence directory.

## 2026-10-20 — BOIA G4-R3 independent evidence/timing CPU research, intentionally uncommitted

PART A/B completed first: local C02 commit8689efcd066d64e7b49cecf011e3bd8675380cdb,39 exact approved paths. Its final BOIA202 PASS and PUBLIC_CPU2941/0failures/4identicalexistingerrors FAIL remain distinct; no whole-PUBLIC run is claimed for new PART C. New user instruction explicitly forbids automatic PART C commit, so this append and research source/tests/evidence remain UNCOMMITTED and unstaged.

Pure-stdlib motar_eval/boia_research/ has5 modules/484 lines: immutable measured support and nonexclusive hypotheses, declaration-conditional paired robust loss bound with separate5 error allowances, finite safe waiting-prefix option rule, five outcomes and reason codes, domain binding, candidate-local overflow/refusal, monotonic IDs and owner-to-F hysteresis. No old BOIA/runtime source import or online caller/action. No sensor-to-loss/empirical calibration/continuation estimator is implemented; declaration tags do not prove actual evidence. Focused30/30 PASS; full BOIA232/232 PASS,15.435s. Root separate17 arithmetic/decision checks PASS: paired1 vs wrong cross-world-8; adverse world-2; gain.4-cost.5=-.1; safe future.9 vs now.4 chooses WAIT while immediate-only intervenes; unsafe wait disallows later option. Current-observation pre-loss intervention differs from a loss-reactive trigger only under declared exact synthetic forecasts. No mission improvement inferred.

Independent read-only reviewer30/30 PASS plus stale/gap/local-failure probes; no blocker within typed CPU declaration scope. Source hashes match review/root receipts. Finite argmax timing is a CANDIDATE mechanism; closing flag diagnostic only, no verified novelty/independent closing contribution. Generic safety, paired robust regret and MPC are known. Prebuilt tiny2-option3-wait selector1000 calls median9.536us/P95=10.354/P99=14.232/max47.021; excludes sensing/forecast/safety/plant/trace/SHA, not WCET/full-planner latency.

Evidence: docs/evidence/boia_g4r3_research_2026-10-20/RESEARCH_REPORT.md, CPU_MODULE_SPEC.md, NOVELTY_AND_EVALUATION.md, independent_oracle.json, final validation/integrity/manifest and HANDOFF. Existing evidence/main WIP3/stash/frozenPolicyF/checkpoint/protected symlinks preserved. Full Raw rehash NOT_RUN, external backup NOT_CREATED. No GPU/Isaac/PPO/online/production/controller/governor modification, push/merge or deletion. B03/B04/physicalC02, actual sensor/plant/likelihood/continuation/mission/deadline qualification unresolved; G5 HOLD. Beads.18 A/B and.17 CPU research complete; newmotar-3p3.19 next measured-evidence/F-continuation CPU qualification design requires approval. Current request start08:00:36UTC; hidden quota deadline unavailable, conservative wrapup21:00KST, handoff prepared without leaving an owned test process.

## 2026-10-21 — G4-R4 R1 nominal safety evidence separated from utility

User G4-R4 supersedes prior PART C no-auto-commit: scoped research-module/P1 local commit now approved after R0 controlled ownership and integrated Master direction. R0 source gate established before R1: target29=1WORKLOG+28untracked, main3725=3WIP+3474Raw+169verifiedcache+78presentations+1usertest. Allindexes0staged/nooverlap. Root common info/exclude added only anchored aerial_gym/tools __pycache__/*.pyc rules;169reconstructablebytecode excluded, no Raw/WIP deletion or hiding. MasterPlan initial8sections integrated before code correction.

New independent SafetyContext/SafetyEvidence/SafetyProvenance/SafetyValidity + safety.validate_safety bind env/episode/decision/candidate/wait/sensor+boundary versions/timestamps/model, age/expiry, complete waiting+execution prefix and full backup refs. Current safety is independent of benefit/key/calibration or utility availability; booleans only veto, never mint proof. BaselineF receives same checks beforeKEEP/ABSTAIN/endgame/WAIT. Current proof+stale/missingutility overrides; stale/missingproof+currentutility refuses/no selectedID. Nominal declaration scope only; no actual C02/sensor/plant certifier or online caller added.

Original30testmethod ASTs/assertions preserved, fixturehelpers explicitly migrated to enumerated synthetic proof/context; original bytes/SHA archived. New20tests include all12mandatorycounterexamples plus time/version/provenance/prefix/backup/baseline/AST isolation. Focused50PASS(.015s), finalfullBOIA252PASS(15.123s),0fail/errors. Exact archived pre-R1selector run against same20newtests:14failures/2utilityNoneAttributeErrors, explicit negativecontrol. Independentread-only review50PASS +poisonutility/noaccess,expiryboundary,expiredFendgame,invalidsibling probes; no blocker within typednominalCPU scope. PUBLIC_CPU NOT_RERUN; prior8689efcd receipt2941/4exactknownerrors overallFAIL remains motar-6nn.5.

CommitGroup1 exactfiles in docs/evidence/boia_g4r4_2026-10-20/GROUP1_SCOPE.json:6researchmodules,2tests,unchangedR3evidence14, R1sourcepreimages/negativecontrols/receipts/spec/review andthisWORKLOG. All20R3manifestentries resolvevia6archives +Git8689WORKLOG/R3append, withouteditingoldreceipts. ExistingC02/PolicyF/mainWIP3/stash/symlinks/Raw preserved; noGPU/Isaac/PPO/production/controller/governor edits,push/merge/data deletion. B03/B04/physicalC02/actualevidence/Fcontinuation/missionbenefit/deadline remain unresolved; G5HOLD. R0/Git/masterdocs commit follows separately; R2+ approvalrequired.

## 2026-10-21 — G4-R4 R0 Git hygiene and BOIA Master Plan integration

Original8689efcd preserved; Group1 research/P1 commit82ef02c340fba0baec18162ad33fc03dca7301d5(parent8689efcd),44exactpaths. Group2 here is Git/ownership/research-docs only, exactfiles in docs/evidence/boia_g4r4_2026-10-20/GROUP2_SCOPE.json. Target before0staged/1unstaged/28untracked,29unique; siblingmain before0staged/3WIP/3722untracked,3725unique. No staged/unstagedduplicates. Main3474Raw+169CP38cache+78userpresentations+1usertest+3WIP explains thousands; currentVSCodeGitlog opensbothroots, exactoldGUIbadge NOT_RECORDED.9MOTARworktrees+urdfpy inventoried NUL-safe with lstatlogical/allocatedsizes,top20/extensions,symlinks/nestedGit; otherworktree5owneditems preserved.

Only common info/exclude anchored aerial_gym/tools __pycache__/*.pyc rules added, exact169verified regenerableCP38bytecode paths. Main after3556=3WIP+3553untracked:3474Raw+78presentation+1test. No Rawhidden, staging/reset/stash/deletion/blanketignore. Ignoredtotal46367→46537=169cache+oneBeadsoperationalbackup underold/.beads/rule, notRawbackup. Target207alreadyignoredcache unchanged. IndependentGitreview validated Raw3474 before=after,visible removed169cache/added0, no unexplainedlargechange set. Main .gitignore/WIP3/stash/checkpoint/symlinks/historicalevidence hashes preserved. FullRawrehashNOT_RUN, noRawreplay/calibration or externalbackup.

BOIA_RESEARCH_MASTER_PLAN.md is current entry,8requiredsections/R0–R9conditions, source/module/math/novelty/experiments linked to actual evidence. Existingdocs/PROJECT_STATE,ROADMAP,DECISIONS pointthere; historicalproposals/reports/receipts/prereg untouched. Actual baseline executes RGB-D+LiDAR→FrozenF898→riskcap/controller→PhysX; oldBOIA syntheticreplay,C02 standalone API,newresearch IDs remain disconnected. Actual capture uses sweptrelative distance<.5m and clears same-stepcrash; thus existing capture/crash counts alone cannot establish collision-freecapture. No historicalmetric/code/result redefinition; futurepremask telemetry/endgame qualification is planned.

R1 focused50/fullBOIA252PASS; independentCPUreview no blocker in nominaltyped scope; PUBLIC_CPU NOT_RERUN, prior4knownerrors remainsFAIL. Git/docs verification includes source/protectedassetSHA, originalR3manifestreconstruction20entries, strictJSON, Markdownrelative links, sourceAST/importisolation, explicitstagedscope/security patterns, artifact-only unifiedpatch whitespace recorded separately. CurrentBeads .20 complete;existing .13/.15 blockers and .19futuredesign updated,no duplicateissues/tools. G5HOLD. Next3 priorities are R2measured-evidencecontract, R3B03/B04identifiability and R4actualFcontinuation; no implementation/online/GPU/PPO/push/merge authorized. Finaltargetexpectedindex0/unstaged0/twoprotecteduntrackedsymlinks is checked afterGroup2commit and reported withSHA; no ownedtestprocess remains. Resourcefloor3GB, actualquota deadlineUNKNOWN; currentrequeststart23:49KST, conservativewrapup03:49KST, preparedhandoffbeforethatpoint.

## 2026-10-21 — G4-R5 actual sensor/continuation audit and minimal Shadow specification

User-approved static/CPU readiness unit at base45a7b6839e9b3855cf0a847b362d18dac29af315. One new evidence folder docs/evidence/boia_g4r5_2026-10-21/: SHADOW_READINESS.md, shadow_readiness_probe.py, validation.json and HANDOFF.md; only existing MasterPlan and this append also change. No common BOIA, production, controller, governor, actor/checkpoint or historical evidence edits. Detailed inventory records camera/LiDAR/tracker/UAV producers, shape/unit/frame, clock, permission, access and missing contracts.

Actual RGB-D depth is Euclidean unit-ray surface range, camera yaw-level offset(.10,0,.03)m/radius.15m; Frozen perception exports no fresh bbox or modality capture/arrival clocks. Configured dropout/noise apply only if enable_perturbations is true. Actual F LiDAR4x72/12m zero-width rays uses sphere proxy radius.20m; getter collapses no-hit/far/some invalid values. B03 at6m/5deg has .52343m inter-ray chord: gaps stayUNKNOWN, not certified physical free volume. B04 on-axis6m sphere gives5.8m, matching a foreground scalar return; not a proof of whole RGB-D/beam packet equivalence. Preserve occupied hits/hypotheses; no GT identity, physical safety or calibrated mission-gain claim.

Existing P03 fresh-process matched-prefix machinery is reusable, not complete arbitrary snapshot restore. Missing qualification spans controller/motor/governor feedback, target intent, perception/delay/history/private RNG, PhysX/mesh/cache and terminal/reset state. Same seed is insufficient. Capture masks same-step crash; post-compute obs_dict crashes aliases resolved termination, so future collision-free capture needs pre-compute/substep contact plus height/OOB, raw capture and immutable episode joins. E-L0 contact-based collision-free label alone does not exclude height/OOB. Missing historical causes remainNOT_RECORDED; outcomes unchanged.

New standalone CPU schema/access/ambiguity probes14PASS,0fail/errors; initial tests passed but first receipt writer exited1 due to relative-path serialization, fixed locally and final complete execution exited0. Independent read-only review reran14PASS plus7 narrow controls before final source-Git40/config-SHA256-64 format correction. Root reran14PASS after that delta; independent follow-up stopped at usage limit, so final delta is NOT_INDEPENDENTLY_REREVIEWED. Declarations/phase guards do not prove runtime binding/reset/parity. Combined BOIA CPU run once before commit:252PASS,0fail/errors,15.095s; includes related access/research regressions. PUBLIC_CPU NOT_RERUN; four existing errors remain motar-6nn.5. Source bindings and preservation checks in validation.json; no actual sensor packet, OFF/ON parity, capture improvement or real-time guarantee established.

Shadow remainsHOLD_PENDING_EVALUATOR_IMPLEMENTATION. Next single approval unit motar-3p3.21: evaluator-only observer/header/logger reusing exactly-once perception.observe, access.read_online and Kroc/E-L0/ContactChain; CPU whitelist/copy/F-command/reset/time/domain checks. No branch simulator. Only after that source/prereg freeze request separate GPU approval. Proposed designBOIA-SHADOW-Q01:N1,seed4901,moving70bars,off lineage,20-action smoke and OFF/ON max200actions each,12min wall reservation,3GB stop/256MB logs; no execution now. Seed4701–4732 remains reserved historical H-R3 confirmation planning. Unsupported utility staysABSTAIN; physicalB03/B04/calibration/F-continuation may follow passive availability Shadow, while online C02/backup/plant/ownership/deadline/endgame remain mandatory. Novelty candidate remains unverified; G5HOLD.

Explicit local commit only, no push/merge/reset/amend/deletion/GPU/Isaac/PPO/Raw replay/calibration. MainWIP3/stash/Raw3474/checkpoint/protected links preserved; Raw full rehashNOT_RUN/externalbackupNOT_CREATED. Beads .19 design completed with this local unit, existing .13/.15 blockers updated without duplication. Requeststart03:04:37KST; hidden session deadlineUNKNOWN, earlier conservativewrapup04:04KST. On user continuation the clock was06:08KST: finalize the existing unit and handoff, no new research or owned long-running process left. Disk remains above3GB; exact bytes and final Git verification reported with commit SHA.

## 2026-10-21 — G4-R6 passive evaluator Shadow implemented and CPU qualified

Approved implementation/CPU work at basea9300660fbf1917c8431f060ddda9253f523ead1, codex/mt-p1. Two new evaluator-only sources: motar_eval/boia_shadow.py (TensorBytes/strict packet and scalar metadata, Recorder/EventLogger/EvaluatorTap, existing research hypothesis refusal); tools/boia_shadow.py (CPU preflight, fixed env/source/config/checkpoint guards, actual lazy-GPU worker, bounded supervisor, exact parity). New tests/test_boia_shadow.py and test_boia_shadow_runner.py. New docs/plans/boia_shadow_q01_v1.json/.md preregister Q01 before GPU measurements. Existing MasterPlan and one evidence folder boia_g4r6_shadow_preflight_2026-10-21/ updated; exact13-file commit scope in validation.json.

| Check | Actual CPU result |
| --- | --- |
| New focused |54 PASS,0fail/errors/skips,0.297s |
| Combined BOIA |306 PASS,0fail/errors/skips,15.090s; related regressions included once |
| Final PUBLIC_CPU |3045tests,0failures/4errors,10skips/5profile exclusions; aggregateFAIL,exit1 |
| Known-error comparison |exact4 DetectReduction IDs,exception type/message chains and terminal frames equal committed C02 receipt; no newfail/errors |
| Independent read-only review |54 PASS,0.293s, exact source/launcher/test hashes match; second focused lifecycle/resource review no remaining blocker |

Observer calls original observe/render/transform/compute/post exactly once and returns original results; no extra inference, tracker/history update, RNG draw, normalization change or action writer. Packet uses immutable bytes and strict whitelisted scalar metadata, current returned camera diagnostics (task flag is stale inside observe), and joins later actualF action at task.step entry. Existing read_online verifies current measured state/track/camera. ContactChain preserves existing callback; pre-mask contact/height/OOB precede aliased crash overwrite; original capture/crash/timeout unchanged. Parity covers actor/action/command/RNG/consumed sensors/history/outcomes plus final returned/reset packet/state, including terminal-final boundary; first mismatch stops. Logging/diagnostic stride5 never changes bookkeeping/native history stride.

Fixed development defects with retained/asserted regressions: nestedJoinKey JSON serialization (initial30tests/19errors), mutable GT-bearing clock metadata, omitted deterministic clock/frame digest members, integer clock overflow, missing terminal-final reset sensor comparison, uninitializedrecorder hiding reference-load failure, InitialViewSpec object-vs-string guard. Also corrected test-authoring syntax, complete preflight stand-in schema and exact source method name. No old test assertions weakened/deleted/skipped, no production fix outside scope. Full PUBLIC knownerrors remain motar-6nn.5; unrelated detector/production unchanged.

Q01 package is ready for separately approved N1/seed4901/movingE2_direct_l2_v1/70bars/visible10m/OFF lineage: S0<=20actions/120s; fresh S1_OFF/ON<=200actions/300s each, first endedepisode stops,720s cumulative. Preflight3.3GB/stop3GB, total256MB,8sensor snapshots, VRAM min6656MiB,total-768MiB; no retries/expansion. Actual F owns commands, utilityABSTAIN/safetyINPUT_CERTIFICATE_UNAVAILABLE/physicalNOT_ASSESSED; no synthetic mission loss. DECLARED_SIM_SCHEDULE is not hardware time. Qualified collision-free proxy requires originalcapture+zeroepisodecontacts>.05N+no action-boundary height/OOB; subthreshold/transient failures not certified. Copy/schema/diagnostic/SHA/log and full-step timing separated, no5ms/10Hz claim.

GPU/Isaac/PPO/online intervention/push/merge/deletion NOT_RUN. Existing runtime/BOIA/research/C02/controller/governor/checkpoint/Raw/prereg/evidence untouched; mainWIP3/stash/protected links and visibleRaw3474 unchanged by SHA/count checks. Raw full rehashNOT_RUN, externalbackupNOT_CREATED; disk>3GB. Runtime device/build/parity/VRAM/latency pending; B03/B04/actualutility/Fcontinuation/physicalC02/backup/plant/deadline/endgame unresolved; G5HOLD. Evidence contains report, validationJSON, compact CPU results, exact runbook and short handoff. Beads .21 completed at local commit; .22 requires separate Q01 GPUapproval. Final cleanHEAD CPU preflight is executed after this containing commit and reported without self-referential amendment. Requeststart06:28:47KST, quota deadlineUNKNOWN, conservativewrapup09:28KST; no owned test/GPU process remains at handoff.

## 2026-10-21 — G4-R7 source: S1_NATIVE baseline, replay control and Q01-V2 preregistration

Fixes for the Fable 5.1 read-only audit of `6bd986e` (G4-R6, `PASS_WITH_EXPLICIT_LIMITATIONS`).
Its P1 finding F1: S1_OFF and S1_ON both install EvaluatorTap + ContactChain, so exact OFF/ON
parity cannot show that the observer leaves Frozen F unchanged (cx1: a 6 mm/action plant nudge
passed v1's gate 6/6). Hypothesis "OFF/ON parity establishes observer noninterference" rejected:
the cx1 fixture passes OFF/ON while failing NATIVE/OFF.

Changes. `motar_eval/boia_shadow.py`: hook marker and `hook_audit`; `HostTrace`; `drive`, the
single player loop of every stage (actor hashed before the policy call because the returned
observation aliases the task buffer); `host_state`; `runtime_attestation` (records torch/CUDA/
cuDNN and `cudnn.benchmark`/TF32/precision, never changes them); diagnostic rows labelled
`DIAGNOSTIC_ONLY_NOT_INFORMATIVE_FOR_FULL_PLANNER`. `tools/boia_shadow.py`: Q01-V2 plan,
stage order S0 → S1_NATIVE → S1_OFF → S1_ON, NATIVE worker path with no tap/ContactChain/
diagnostic, CPU `verify` (NATIVE/OFF, OFF/ON, S0/ON prefix, runtime profile; exact, unattributed
`REPLAY_INSTABILITY_OR_PROFILE_MISMATCH`), resource poll 2 s / source guard 10 s, SIGTERM →
`failure.json`, supervisor receipt embeds the worker's first cause. New
`docs/plans/boia_shadow_q01_v2.{json,md}` and `boia_shadow_q01_v1_amendment_2026-10-21.md`
(v1 `WITHDRAWN_BEFORE_EXECUTION_NOT_RUN`, files unchanged); runbook in
`docs/evidence/boia_g4r7_shadow_v2_preflight_2026-10-21/`. Test-only `sys.path` bootstrap in the
two research tests (F6). Production, controller, governor, checkpoint, RMS and v1 files untouched.

| Check (CPU, pre-commit) | Result |
| --- | --- |
| `tests/test_boia_shadow.py` | 48 ran, OK (35 before) |
| `tests/test_boia_shadow_runner.py` | 23 ran, OK (19 before) |
| research tests standalone | both OK (previously ModuleNotFoundError) |
| combined `tests/test_boia_*.py`, one process | 323 ran, 0 failures, 0 errors (306 before) |
| PUBLIC_CPU | 3062 ran, 0 failures, 4 errors, 10 skipped; aggregate FAIL (exit 1) |

The 4 errors are the same `DetectReduction` IDs and `target_half_extents` ValueError as G4-R6
(`motar-6nn.5`); no new failure or error. Q01-V2 caps: 20/200/200/200 actions, 180/300/300/300 s,
1080 s cumulative (+300 s NATIVE, +60 s S0 versus v1), other limits unchanged. GPU NOT_RUN,
no push/merge, G5 HOLD. Next: post-commit preflight, worktree-local display exclusion of the two
protected symlinks, evidence commit, Fable re-review. Beads `motar-3p3.23`.

## 2026-10-21 — G4-R7 follow-up to the Fable re-review of 1efbcf8

A fresh Fable 5.1 read-only re-review of `1efbcf8` returned PASS_WITH_LIMITATIONS, no P0/P1.
Its P2 (R1) said the preregistered seed 4901 is not the executed seed (yaml 42). Checked and
rejected as stated: rl_games seeds the globals with the yaml's 42 at runner load, then the player
builds the env without a seed argument, so `NavRLTask` keeps `task_config.seed = NAVRL_SEED =
4901` (`navrl_task_config.py:108`) and `BaseTask.seed` reseeds numpy/torch/CUDA/`random` with it.
The real gap was attestation, so `runtime_profile` now requires `task_config.seed == 4901` and the
v2 prereg explains the two-step seeding. NOTE fixes: replay-control limits stated (R2);
`claims.terminal_reset_compared` (R3); `sim_steps` hashed in the host trace (R4); receipts must
match trace row counts (R5); only explicit online-mismatch tags count as parity evidence, schema
failures stay INCOMPLETE (R6); a real SIGTERM inside the worker is tested (R7).

The v2 config/prereg were revised in this commit before any approval or measurement; nothing
has run under v2. History keeps the `1efbcf8` versions.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_boia_shadow.py` / `test_boia_shadow_runner.py` | 49 OK / 23 OK |
| combined `tests/test_boia_*.py` | 324 ran, 0 failures, 0 errors |
| PUBLIC_CPU | 3063 ran, 0 failures, same 4 `DetectReduction` errors, 10 skipped; aggregate FAIL |

GPU NOT_RUN, no push/merge, G5 HOLD. Next: preflight on this commit, a Fable delta review,
then the evidence commit.

## 2026-10-21 — G4-R7 Fable delta review of e6db0f1 and its NOTE fixes

Fable 5.1 read-only delta review of `1efbcf8..e6db0f1`: PASS, no P0/P1/P2. It confirmed the
effective seed chain independently (rl_games seeds yaml 42, `BasePlayer` pops and discards it,
`make_task` passes `seed=None`, `BaseTask.seed(task_config.seed)` reseeds from `NAVRL_SEED=4901`,
nothing reseeds afterwards), so the earlier R1 claim is rejected. Four NOTEs fixed here:
`_line_count` closes its file (N1); the stand-in PASS campaign asserts
`terminal_reset_compared = {native_vs_off: True, off_vs_on: True, replay_s0_vs_on: False}` (N2);
the v2 prereg/config say "own action cap (20 for S0, 200 otherwise)" (N3, before any approval or
measurement); the online-mismatch tuple is documented as an allow-list (N4).

| Check (CPU) | Result |
| --- | --- |
| shadow fixture / supervisor tests (ResourceWarning as error) | 49 OK / 23 OK |
| combined `tests/test_boia_*.py` | 324 ran, 0 failures, 0 errors |
| PUBLIC_CPU | 3063 ran, 0 failures, same 4 `DetectReduction` errors, 10 skipped; aggregate FAIL |

GPU NOT_RUN, no push/merge, G5 HOLD. Next: preflight, a short Fable check of this delta, evidence commit.

## 2026-10-21 — G4-R7 evidence: Q01-V2 ready for separate GPU approval

Evidence folder `docs/evidence/boia_g4r7_shadow_v2_preflight_2026-10-21/`: `validation.json`
(generated from the actual result files and preflight outputs), `IMPLEMENTATION_REPORT.md`,
`GPU_SHADOW_RUNBOOK.md` (committed with the source), `GIT_CLEANUP_REPORT.md`, `HANDOFF.md`. Master
Plan and `docs/PROJECT_STATE.md` updated to Q01-V2. Source commits `1efbcf8`, `e6db0f1`, `a0840c2`
(final); this commit changes no code.

| Gate | Result |
| --- | --- |
| Fable 5.1 re-review | `1efbcf8` PASS_WITH_LIMITATIONS (no P0/P1); delta to `e6db0f1` PASS; micro-review to `a0840c2` PASS |
| Focused / combined BOIA (final) | 49 + 23 OK / 324 ran, 0 failures, 0 errors |
| PUBLIC_CPU (final) | 3063 ran, 0 failures, 4 pre-existing errors (`motar-6nn.5`), aggregate FAIL |
| Preflight | PASS_CPU_PREFLIGHT on `1efbcf8`, `e6db0f1`, `a0840c2` (12/12 checks) |
| Research worktree | 0 staged / 0 unstaged / 0 untracked shown; two protected symlinks kept, hidden by a worktree-local `core.excludesFile` |
| Main | 3 WIP + 3553 untracked (3474 raw) unchanged; Raw stat fingerprint, WIP diff and stash `23ddb33` unchanged |

Verdict `READY_FOR_REVISED_GPU_SHADOW_APPROVAL`. Q01-V2: N1, seed 4901, 20/200/200/200 actions,
180/300/300/300 s, 1080 s total, ≤ 256 MB output, stop below 3 GB. GPU NOT_RUN; runtime parity
GPU_PENDING; G5 HOLD. Next: user decision on the Q01-V2 GPU run (`motar-3p3.22`).

## 2026-10-21 — G4-R7 P1 fix: verify ignored the supervisor receipt

User-reported P1, reproduced on `8bde1ee` before the fix: with every worker `process_done.json`
COMPLETED and `S1_ON_supervisor.json` STOPPED_INTEGRITY (`DEVICE_VRAM_CEILING`), `verify()` returned
`PASS_EXACT_NATIVE_OFF_ON_PARITY_WITH_REPLAY_CONTROL` with observer noninterference SUPPORTED,
because `stage_record()` never read the supervisor receipt. Hypothesis "a COMPLETED worker
receipt implies a valid stage" rejected.

Fix (`tools/boia_shadow.py`): new `supervisor_record()` requires the receipt to exist, parse, and
show stage, COMPLETED, no reason/first_cause/worker_failure, worker return code 0, and matching
source/config/post-run checkpoint. `stage_record()` combines worker and supervisor; any
contradiction is `SUPERVISOR_WORKER_CONTRADICTION`. New verdict `STOPPED_INTEGRITY_NOT_EVALUATED`
overrides all others, and no claim is SUPPORTED while any integrity failure exists. Trace
comparisons stay exact. Q01-V2 config verdict list and prereg updated with a dated correction
(before any execution). `run_stage` and the stage/limit contract are unchanged. The worker
stand-in campaign now goes through the real `run_stage`, so its supervisor receipts are genuine.

| Check (CPU) | Result |
| --- | --- |
| counterexample before / after | PASS (wrong) / STOPPED_INTEGRITY_NOT_EVALUATED, NOT_SUPPORTED |
| new cases | worker COMPLETED + supervisor VRAM / CHECKPOINT_CHANGED / reason / source / config / stage / returncode / missing / corrupt; killed worker; all INTEGRITY; normal campaign stays PASS; `verify` CLI exit 0 only on PASS |
| shadow fixture / supervisor tests | 50 OK / 24 OK |
| combined `tests/test_boia_*.py` | 326 ran, 0 failures, 0 errors |
| PUBLIC_CPU | 3065 ran, 0 failures, same 4 `DetectReduction` errors, 10 skipped; aggregate FAIL |

GPU NOT_RUN, no push/merge, G5 HOLD. Next: preflight, Fable delta review, evidence addendum.

## 2026-10-21 — G4-R7 supervisor-fix hardening after Fable delta review

Fable 5.1 read-only delta review of `8bde1ee..6c9bc81`: PASS_WITH_LIMITATIONS, no P0/P1. It
confirmed no false refusal of a real `run_stage` success receipt and byte-identical trace
comparison code. Its P2s, all fixed here: a receipt that parses but is not an object crashed
`verify` instead of giving an integrity verdict (F1); `replay_reproducibility` was not gated by
integrity (F2); a SUPPORTED claim could coexist with a stopped stage whose cause was an online
mismatch tag, if later stages were planted (F3; now every claim needs all four stages COMPLETED by
worker and supervisor); the supervisor's own stop reason was dropped when a worker failure existed
(F4; `reason` and `first_cause` both kept); the runbook lacked `STOPPED_INTEGRITY_NOT_EVALUATED`
(F5). Also `worker_returncode` must be an int 0 (N1).

| Check (CPU) | Result |
| --- | --- |
| new cases | `[]`/`null`/`"COMPLETED"` receipts, float return code, S1_NATIVE supervisor stop → INTEGRITY; S1_NATIVE online-tag stop → MISMATCH with no SUPPORTED claim |
| original counterexample | STOPPED_INTEGRITY_NOT_EVALUATED, NOT_SUPPORTED |
| shadow fixture / supervisor tests | 50 OK / 24 OK |
| combined `tests/test_boia_*.py` | 326 ran, 0 failures, 0 errors |
| PUBLIC_CPU | 3065 ran, 0 failures, same 4 `DetectReduction` errors, 10 skipped; aggregate FAIL |

GPU NOT_RUN, no push/merge, G5 HOLD.

## 2026-10-21 — G4-R7 supervisor-fix evidence: Q01-V2 ready for GPU approval again

New receipt `docs/evidence/boia_g4r7_shadow_v2_preflight_2026-10-21/validation_supervisor_fix.json`,
generated from the actual result files; it binds final source `453bd12` (after `6c9bc81`) and
marks the earlier `validation.json` superseded for the verifier. HANDOFF and Master Plan updated.
Fable micro-review of `6c9bc81..453bd12`: PASS_WITH_LIMITATIONS, no P0/P1/P2; open P3 notes: no
dedicated test for the replay claim with a non-replay stage incomplete (behaviour verified by the
reviewer), MISSING/UNREADABLE supervisor records lack `reason`/`first_cause` keys, `tests/` has no
`__init__.py` (pre-existing). Preflight PASS at `453bd12`; main WIP/Raw/stash unchanged.
Verdict READY_FOR_BOUNDED_GPU_SHADOW_APPROVAL. GPU NOT_RUN, G5 HOLD; docs only in this commit.

## 2026-10-21 — BOIA-SHADOW-Q01-V2 GPU run: exact NATIVE/OFF/ON parity PASS

User-approved single bounded run at `f6a0ce6` (source `453bd12`), 16:58:37–16:59:14 KST, RTX 3070.
Verdict `PASS_EXACT_NATIVE_OFF_ON_PARITY_WITH_REPLAY_CONTROL`; all worker and supervisor receipts
COMPLETED, return code 0, bindings and checkpoint unchanged.

| Stage | Wall s | Actions | End | Observer P50/P95/P99 ms |
| --- | --- | --- | --- | --- |
| S0 | 8.2 | 20 | censored (cap) | 3.82/7.07/8.31 |
| S1_NATIVE | 12.3 | 30 | episode end | — |
| S1_OFF | 8.2 | 30 | capture | 3.61/5.18/5.51 |
| S1_ON | 8.2 | 30 | capture | 3.73/5.27/5.78 |

NATIVE/OFF host 31/31 exact; OFF/ON parity 30/30 and host 31/31 exact; S0/ON prefix 20/21
exact; numerics identical (cudnn.benchmark/TF32 on). Sampled device memory ≤ 5,332 MiB (cap
6,656); torch peak 15 MiB; campaign 37.0 s of 1,080 s. Collision-free capture proxy True in
OFF/ON (zero thresholded contact, no boundary height/OOB), with its stated limits. Raw:
`/home/fair/workspaces/aerial_gym_ws/boia_shadow_runs/BOIA-SHADOW-Q01-V2/` (48 files, 1.0 MB),
bound in `docs/evidence/boia_shadow_q01_v2_run_2026-10-21/result.json`. No BOIA computation,
mission-benefit, physical-safety or real-time claim; one episode per stage. G5 HOLD; no further
experiment authorized.

## 2026-10-21 — Q02-A: code audit, evidence contracts and CPU-only Module A

Start of evidence-aware reacquisition (unknown environment; intervention B = switch to a
reacquisition/avoidance trajectory; Frozen F unchanged). Audit at `8d286cd` (production unchanged
since `45a7b68`, so the G4-R5 inventory holds): Frozen F is reactive and map-free — obstacle
features come from LiDAR fused with camera depth (P:1835–1925), layouts re-sampled each reset
(EM:321–326), actor 898 = robot 50 + tracker target 80 + obstacle tokens 480 + fused scan 288.
Ground truth does not enter the tracker as state, but the camera detector is oracle-grade (true-pose
rasterization in a unique colour), so detection realism is not testable in this profile. Tracker:
CV Kalman, Q = diag(0.025dt², 0.25dt), 5 s memory, one prediction per observe. Action = vehicle
velocity ×2.5 m/s and yaw rate ×3.0 rad/s through riskcap and altitude PI to a Lee velocity
controller; no trajectory follower exists.

New `motar_eval/q02/` (numpy-only): contracts, geometry, validation, evidence record with a
deterministic geometric hypothesis (TARGET_VISIBLE / OCCLUDED / OUT_OF_FOV / DETECTION_MISS /
IDENTITY_AMBIGUOUS / UNKNOWN), thresholds as declared priors, utility ABSTAIN. Spec and handoff in
`docs/research/q02_evidence_aware_reacquisition/`; receipt and Q01 frame replay in
`docs/evidence/q02a_cpu_2026-10-21/`.

| Check | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 16 OK (synthetic ray-cast scenes) |
| PUBLIC_CPU | 3081 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL |
| Q01 replay (3 unique frames, read-only) | all TARGET_VISIBLE; with the camera flag cleared all IDENTITY_AMBIGUOUS (target surface at expected range); 0.14–0.16 ms per call with a detection, 0.33–0.70 ms on the tracker-evidence branch |

No labels exist, so no accuracy claim. Modules B–E are design only. GPU NOT_RUN, G5 HOLD. Next:
Q02-B (evaluator-side label design, Module C v0 local map, D v0 candidate features).

## 2026-10-21 — Q02-B Phase 0: Fable review of Q02-A → HOLD (P0/P1 in the evidence rule)

Independent Fable 5.1 read-only review of `93fbabf`: HOLD_P0_P1_FIX_REQUIRED, re-checked here
against source and the Q01-V2 frames. P0 F1: production camera depth is a 40×24 obstacle render
upsampled and filled at a 10 m far plane (97.2–98.4 % of real-frame pixels sit at the fill), but
Q02-A treated it as 20 m measured range, so the fill became a surface. Hypothesis "the Q01 replay's
IDENTITY_AMBIGUOUS reflected the target surface" rejected: it is the 10 m fill. P1 F2: padded LiDAR
beam window counts side beams as foreground (side bar beside a clear LOS → OCCLUDED). P1 F3:
zero depth/LiDAR (production near-clip writes 0.0) passes validation and counts as foreground.
Plus P2 F4–F7 and NOTEs F8–F10; full table and minimal fixes in
`docs/evidence/q02a_fable_review_2026-10-21/REVIEW.md`.

Decision: Q02-B stopped at Phase 0 as instructed; no Q02-B code committed. Staged Q02-B modules,
tests (25 passing against the unfixed rule) and design/plan drafts preserved outside Git at
`/home/fair/workspaces/aerial_gym_ws/q02b_staged_wip_2026-10-21/`. Next: fix F1–F3 (and F4–F7) in
Q02-A with 10 m-clamped and zero-value tests, re-review, then resume Q02-B. GPU NOT_RUN, G5 HOLD.

## 2026-10-21 — Q02-A v2: sensor-semantics repair of the evidence rule (Fable F1–F7)

Production contract re-derived from source: camera depth = 40×24 obstacle render (environment
only, never the target) with a finite 10 m no-return, bilinear (align_corners=False) to 160×90,
target/distractor pixels pasted at full resolution; LiDAR 0.0 = nearer than 0.2 m, 12 m = no return.
Hypothesis "depth < 10 m at a pixel is a measured surface on that pixel's ray" rejected: bilinear
blends of hits with the 10 m fill create phantom depths beside obstacles.

Repair (contract `Q02A-v2`): exact recovery of the native grid (Woodbury masked least squares,
local linearity test for pasted pixels, pasted blobs and hidden cells excluded); per-sample
VALID_HIT / NO_RETURN / NEAR_CLIPPED / INVALID; one ray-envelope test for camera-native and LiDAR
rays from their own origins (R_sensor + 2σ⊥, capped at +0.8 m); near-clipped rays make the line
of sight UNKNOWN and raise a separate warning; whole-zero frames INVALID; LiDAR foreground must be
wider than the target proxy to count as an obstacle; camera flag cross-checked against the track
footprint (identity status); confidence relabelled. Interface: record fields versioned.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 30 OK (16 kept, 3 updated for renamed fields/F7 label; 14 new) |
| PUBLIC_CPU | 3095 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL |
| v1 → v2 on identical inputs | empty 12 m: OCCLUDED → UNKNOWN; empty 10 m: IDENTITY_AMBIGUOUS → UNKNOWN; blend beside LOS and Fable side bar: IDENTITY_AMBIGUOUS → DETECTION_MISS; zero depth/LiDAR: OCCLUDED → UNKNOWN/DETECTION_MISS; real bars on the LOS stay OCCLUDED |
| Q01 frames (read-only) | flag set: TARGET_VISIBLE, footprint supported; flag cleared: IDENTITY_AMBIGUOUS now from pasted target pixels (v1's fill-based result withdrawn) |

Records: `docs/evidence/q02a_v2_repair_2026-10-21/` (REPAIR.md, compare_v1_v2.py/.json). No
accuracy claim (no labels). Q02-B WIP not modified; its required interface changes are listed
in REPAIR.md. GPU NOT_RUN, G5 HOLD. Next: Fable re-review of this commit; Q02-B stays blocked.

## 2026-10-21 — Q02-A v2 re-review (Fable 5.1, 87cced6): PASS_WITH_DOCUMENTED_LIMITATIONS

Read-only CPU re-review of the v2 sensor-semantics repair. No P0/P1 remains: F1 (10 m fill), F2
(LOS window) and F3 (0 m values) are fixed against the production source; F4 and F7 are fixed; F5 and F6 are partial.

| ID | Sev | Finding |
| --- | --- | --- |
| R1 | P2 | Paste exclusion not closed: a jump on a segment boundary is invisible to the local test, so a constant disc r40 leaves 209 native cells read as 2.0 m with residual 1.2e-14; border-spanning pastes cannot be fixed by box growth |
| R2 | P2 | LiDAR extent test uses every hit in the 360° scan: an unrelated bar at the same range turns UNKNOWN into OCCLUDED |
| R3 | P2 | `SUPPORTED_BY_FOOTPRINT` bearing-only: pasted depth not range-checked; LiDAR/camera surface hits count as identity support |
| R4 | P2 | Close-range non-monotonic: pasted fraction > 0.5 makes a flagged 0.35–0.45 m target UNKNOWN |
| R5–R9 | NOTE | Dead Woodbury code / `observed` before drop; native spacing misstated (2.2°×2.4°); one invalid LiDAR sample invalidates the scan; 0.05 m camera near clip declared and bar-height citation; tests lack adversarial recovery and an exact F4 assertion |

Hypothesis "the bounding box of each flagged 4-connected blob covers every pasted pixel" rejected:
measured 2616 kept pixels for a constant r40 disc. Production-faithful sphere pastes did not flip a
hypothesis (0 OCCLUDED in 550 frames). Conditions: Q02-B must not read `depth_native` until R1 is
fixed; ≤ 0.5 m is out of scope; thin occluders stay UNKNOWN. Record:
`docs/evidence/q02a_v2_fable_rereview_2026-10-21/` (REVIEW.md, probes/). GPU NOT_RUN, G5 HOLD.
Next: repair R1–R4 (+R5/R6/R8/R9) as contract Q02A-v2.1 and request a delta review.

## 2026-10-22 — Q02-A v2.1: closed paste exclusion, neighbour-only extent, range-checked identity (re-review R1–R4)

Repairs the four P2 findings of the v2 re-review plus notes R5/R6/R8/R9 (contract `Q02A-v2.1`; only
`motar_eval/q02/*` and `tests/test_q02_evidence.py`). Paste detection is now a two-segment window
projection along every row and column. The test is complete for the separable bilinear operator and sees
jumps on segment boundaries. Flags are grouped 8-connected on a dilated mask. A border-spanning
paste, a dominating paste (> 0.5) or an ill-conditioned grid makes a new `obstacle_depth` check
UNAVAILABLE without touching the camera flag, and `depth_native` is then withheld. The LiDAR/camera
extent test only looks at neighbouring rays. Identity support needs pasted depth inside the track's
interval (new `RANGE_CONTRADICTED`). Dead Woodbury code was removed and conditioning is checked.

Hypothesis "8-connected labelling of the v2 local-test flags closes every paste outline" rejected:
measured 4/40 silent leaks (edges on segment boundaries) before the window test; 0/4000 after.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 37 OK (30 kept: 2 API/version adapted, F4 strengthened; 7 new R1–R4) |
| PUBLIC_CPU | 3102 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL (pre-existing) |
| Recovery fuzz (seeds 7 ×1000, 101 ×3000) | 0 silent leaks; OK 3377, dominates 539, spans borders 75, ill-conditioned 9; median 30 ms, max 99 ms (1 BLAS thread) |
| Sphere sweep across the border, 0.5–2.0 m | 0/400 usable frames with a kept paste pixel, 0 OCCLUDED |
| v2 → v2.1 on identical inputs | 13 earlier counterexamples unchanged; R2 unrelated bar OCCLUDED → UNKNOWN (real bar stays OCCLUDED); R3 three SUPPORTED → RANGE_CONTRADICTED / CONTRADICTED / NOT_TESTABLE; R4 flagged 0.35–0.45 m UNKNOWN → TARGET_VISIBLE |
| Q01-V2 frames (read-only) | residual ≤ 1.2e-6, status OK; flag set: SUPPORTED with 36/65/14 pasted pixels at track range; flag cleared: IDENTITY_AMBIGUOUS |

Records: `docs/evidence/q02a_v21_repair_2026-10-22/` (REPAIR.md, compare_v2_v21.py/.json,
fuzz_recovery.py, fuzz_results.json). Q02-B WIP unchanged (11/11 hashes); its v2.1 interface
deltas are listed in REPAIR.md. GPU NOT_RUN, G5 HOLD. Next: Fable delta review of this commit;
Q02-B stays blocked until it reports.

## 2026-10-22 — Q02-A v2.1 delta review (Fable 5.1, aab9b31): HOLD_P0_P1_REMAINS (D1, D2)

Read-only CPU delta review of v2.1. No P0. Production-shaped frames (sphere paste ≥ 0.305 m) are
exact in every sweep, and the F1–F7 outcomes and the comparison JSON reproduce byte for byte.

| ID | Sev | Finding |
| --- | --- | --- |
| D1 | P1 | Contact range 0.265–0.30 m: the sphere fills the image as a sub-tolerance bowl, so `obstacle_depth` is OK while `depth_native` is the target surface (16/310 frames, native min 0.019–0.051 m) |
| D2 | P1 | `foreign` contains 10 m fill pixels next to a paste; with a track 0.5 m beside a 10 m target the result is SUPPORTED from fill pixels alone |
| D3 | P2 | Window test accepts piecewise-bilinear smooth content (bump up to ~1 m, offset 2.8e-3, hole topology): v2.1 completeness wording false; adversarial reach only |
| D4 | P2 | Flagged frame at 0.31–0.33 m UNKNOWN (all pixels excluded → FRAME_MISMATCH), fail-safe |
| D5 | P2 | Extent test not range-aware: bar 0.9/1.8 m beside the LOS at 10.3 m → OCCLUDED |
| D6–D8 | NOTE | Infinite-cylinder test bars; no belief gates on the flag path; depth INVALID up to 0.275 m |

Hypothesis "an image that passes the complete window test with obstacle_depth OK has an exact obstacle
grid" rejected for contact range: measured 956 phantom cells at 0.28 m. Record:
`docs/evidence/q02a_v21_fable_delta_review_2026-10-22/` (REVIEW.md, probes/). GPU NOT_RUN, G5 HOLD.
Next: minimal fix of D1/D2 (+D7) as contract Q02A-v2.2 and a confirmation review.

## 2026-10-22 — Q02-A v2.2: contact-range guard and fill-free paste mask (delta review D1, D2, D7)

Minimal fixes of the two P1 findings (contract `Q02A-v2.2`; only `motar_eval/q02/*` and the Q02 tests).
- **D1:** a declared contact range of 0.10 m. Any observed native cell nearer than it makes `obstacle_depth`
  UNAVAILABLE (`CONTACT_RANGE`), withholds `depth_native` and raises `near_obstacle_warning`; the camera flag keeps working.
- **D2:** pixels at the 10 m fill value are never "pasted" (`recover_native_depth(fill_value=)`).
- **D7:** a stale or diffuse belief makes the flag's footprint NOT_TESTABLE.

Not changed:
- D4: the proposed residual-0 fix would accept pure-noise frames and undo the F3 test.
- D5: at ≥ ~9 m the 5° beam spacing exceeds the 0.8 m bar width, so adjacency cannot separate objects.

Both are documented limits.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 40 OK (37 kept, version string updated; 3 new D1/D2/D7) |
| PUBLIC_CPU | 3105 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL (pre-existing) |
| Close-range map, 310 flagged frames | obstacle OK with phantom cells 16 → 0; 289 SUPPORTED with obstacle depth UNAVAILABLE; 13 depth INVALID (≤ 0.275 m); 8 FRAME_MISMATCH (D4) |
| v2.1 → v2.2 on identical inputs | only D2 (SUPPORTED/RANGE_CONTRADICTED from fill → NOT_TESTABLE/CONTRADICTED) and D7 (SUPPORTED → NOT_TESTABLE) change; all earlier cases and Q01 frames unchanged |
| Q01-V2 frames | SUPPORTED; pasted at range 36/65/14 → 4/12/14 (fill pixels removed) |
| Recovery fuzz (7 ×1000, 101 ×3000, 2024 ×1500) | 0 silent leaks; sphere sweep 0/400 |

Records: `docs/evidence/q02a_v22_repair_2026-10-22/` (REPAIR.md, compare_v21_v22.py/.json,
fuzz_recovery.py, fuzz_results.json). Q02-B WIP unchanged. GPU NOT_RUN, G5 HOLD. Next: Fable
confirmation review of this commit; Q02-B stays blocked until it reports.

## 2026-10-22 — Q02-A v2.2 confirmation review (Fable 5.1, 94acd1a): HOLD_P0_P1_REMAINS (C1)

Read-only CPU confirmation review. No P0. D1, D2 (fill pixels) and D7 are fixed as claimed, and every re-run
numeric claim reproduces (compare JSON byte-identical, 40 OK, fuzz 0 leaks, close map 289/13/8).

| ID | Sev | Finding |
| --- | --- | --- |
| C1 | P1 | Obstacle-blend pixels beside a paste (window-flagged, cells unobserved, not fill) still count as pasted depth at track range: sphere beside a bar with a track 0.5–0.8 m off → SUPPORTED with 0 target pixels, 162/504 production-shaped cases |
| C2 | P2 | Contact threshold 0.10 m has no margin for interpenetrating bodies (6/2768 frames, sphere inside a bar) |
| C3–C8 | NOTE | Contact warning only at status OK; close-range bands at 1 mm steps; D5 reasoning; timing claim; unreachable camera near-clip term; PUBLIC_CPU not re-run by the reviewer |

Hypothesis "excluding fill-valued pixels removes every non-target pixel from identity support"
rejected: measured 162/504 false SUPPORTED from blend pixels. Hypothesis outputs were correct in all
sweeps. Record: `docs/evidence/q02a_v22_fable_confirmation_review_2026-10-22/` (REVIEW.md, probes/).
GPU NOT_RUN, G5 HOLD. Next: fix C1 with the both-direction rule (+C3, C7) as Q02A-v2.3 and request a final confirmation.

## 2026-10-22 — Q02-A v2.3: both-direction paste core (confirmation review C1)

Minimal fix of the one P1 (contract `Q02A-v2.3`; only `motar_eval/q02/*` and the Q02 tests). A pixel is a paste
candidate (`foreign`) only if the window test flags it along both its row and its column, or the
residual test flags it. The window test flags whole windows, so a blend pixel beside a paste usually
deviates along one direction only. The union of the flags still drives the exclusion, so recovery is unchanged.
C3: the contact check runs before the dominate/span checks, so the warning appears at every status.
C7: the unreachable camera near-clip term is commented. C2 (no margin at 0.10 m for interpenetrating bodies) is
documented as an assumption. The test assertion "every blob pixel is foreign" (v2.1) was replaced by
exclusion + non-empty + locality, because `foreign` is intentionally no longer a segmentation.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 41 OK (40 kept: version string, 1 assertion re-scoped; 1 new C1) |
| PUBLIC_CPU | 3106 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL (pre-existing) |
| Reviewer family A (sphere beside bar, wrong track, 504) | false SUPPORTED 162 → 0; family B correct tracks 64/64 SUPPORTED |
| Correct-track sweep with slivers/bars/z/yaw (252) | SUPPORTED 180 = cases with true paste at range 180; 0 lost, 0 false |
| v2.2 → v2.3 comparison (55 cases) | 4 changed (C1 wrong tracks → NOT_TESTABLE ×3 / CONTRADICTED ×1); Q01 frames identical (at range 4/12/14) |
| Close-range map / recovery fuzz | unchanged: 0 leaks, 289/13/8; 0/5500 silent leaks |

Records: `docs/evidence/q02a_v23_repair_2026-10-22/` (REPAIR.md, compare_v22_v23.py/.json,
identity_support_sweep.py/.json, blend_support_v23.txt, fuzz_results.json). Q02-B WIP unchanged.
GPU NOT_RUN, G5 HOLD. Next: final Fable confirmation of this commit; Q02-B stays blocked until it reports.

## 2026-10-22 — Q02-A v2.3 final review (Fable 5.1, 17cf5e9): HOLD_P0_P1_REMAINS (E1)

Read-only CPU final confirmation. No P0. C1 (as filed), C3 and C7 are fixed, and every re-run claim reproduces
(41 OK, compare JSON identical, fuzz seed 77 0 leaks, PUBLIC_CPU 3106/0/4).

| ID | Sev | Finding |
| --- | --- | --- |
| E1 | P1 | Obstacle pixels in the corners of the paste's tight box (obstacle behind the target) give SUPPORTED to a track 0.8 m or more too far: 2,154/9,482 production-shaped cases (box bars 2/3 m, slivers, yaw, borders); 0/3,498 at range error ≤ 0.7 m; correct tracks 0 lost in 1,436; pre-existing at v2.2 |
| E2–E4 | NOTE | Re-scoped test assertion weak; box-corner content unquantified; a PUBLIC_CPU test creates a git-ignored 0-byte flock file `train_session_logs/.navrl_training.lock` |

Hypothesis "the both-direction rule removes every non-target pixel that can decide identity" rejected:
measured 2,154 false SUPPORTED with range errors toward an obstacle behind. The consumer of
`depth_native` (obstacle_depth OK) was judged usable under the stated conditions. Record:
`docs/evidence/q02a_v23_fable_final_review_2026-10-22/` (REVIEW.md, probes/). GPU NOT_RUN, G5 HOLD.
Next: rule C (at > near) as Q02A-v2.4 and a further confirmation.

## 2026-10-22 — Q02-A v2.4: identity support needs more pasted pixels at range than nearer (final review E1)

Minimal fix of the one P1 (contract `Q02A-v2.4`; only `evidence.py`, `contracts.py` and the Q02 tests; geometry and
validation unchanged). `_pasted_in_footprint` also counts pasted pixels in the envelope that lie nearer than the
track interval. SUPPORTED_BY_FOOTPRINT needs `at > near`; otherwise the result is RANGE_CONTRADICTED
(+ `PASTED_DEPTH_MOSTLY_NEARER_THAN_TRACK`). The target is pasted only where it is the nearest surface, so mostly-nearer
pasted content means the detection is nearer than the track. The E2 test now requires foreign pixels inside the paste's tight
box and ≥ 50 % coverage. E4 (lock file) is reported, not changed: it is out of scope, and an advisory flock target does not block a run.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 42 OK (41 kept: version, E2 assertion strengthened; 1 new E1) |
| PUBLIC_CPU | 3107 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL (pre-existing) |
| Reviewer identity attack, 10 families, 9,482 cases | false SUPPORTED 2,154 → 0; correct tracks (1,436) 0 lost; 355 wrong tracks with range error 0.5–1.0 m → RANGE_CONTRADICTED (fail-safe) |
| v2.3 → v2.4 comparison (64 cases) | 3 changed (E1 tracks 1.0 m too far → RANGE_CONTRADICTED); Q01 frames identical |
| Close-range map / C1 families / 252-case correct-track sweep | unchanged: 0 leaks 289/13/8; 0 false; 0 lost |

Records: `docs/evidence/q02a_v24_repair_2026-10-22/` (REPAIR.md, compare_v23_v24.py/.json,
identity_attack.py, summarize_attack.py, identity_attack_summary.json). Q02-B WIP unchanged. GPU
NOT_RUN, G5 HOLD. Next: Fable confirmation of this commit; Q02-B stays blocked until it reports.

## 2026-10-22 — Q02-A v2.4 confirmation review (Fable 5.1, 8eea494): HOLD_P0_P1_REMAINS (F1)

Read-only CPU confirmation (stopped once on the API session limit, resumed after the reset). No P0. E1 is fixed and
every re-run v2.4 number reproduces (10-family summary byte-identical, 42 OK, compare JSON identical).

| ID | Sev | Finding |
| --- | --- | --- |
| F1 | P1 | Pasted pixels farther than the track are ignored: a front bar's top corner inside the target silhouette puts bar pixels (cells unobserved) in `foreign`. A track at the bar face is then SUPPORTED with 0 target pixels at range: M1 121/1,836, `bars_h3` corner 146/492, far targets 89/384 |
| F2 | P2 | Diagonal track error: box-corner pixels alone in the envelope: M4 48/630, random scenes 3/1,881 |
| N1–N3 | NOTE | E1 test covers far tracks only; "24 pixels" is the test path (production 20); lock file present |

Hypothesis "counting nearer pasted pixels against at-range pixels closes the box-pixel class" rejected: measured
356/2,712 false in near-track corner geometries. Reviewer's S1 (`at > near and at > far`): 46 false and 10 lost on 17,803.
Record: `docs/evidence/q02a_v24_fable_confirmation_review_2026-10-22/` (REVIEW.md, probes/). GPU NOT_RUN, G5 HOLD.
Next: replace the pixel-count rules with the root fix (declared target sphere), as Q02A-v2.5. From now on, reviews
use Opus 5.5 (user instruction).

## 2026-10-22 — Q02-A v2.5: identity evidence from the declared target sphere (v2.4 review F1, F2)

Root fix of the box-pixel class (C1, E1, F1, F2) instead of a fifth pixel-count rule (contract `Q02A-v2.5`; `geometry.py`
gains `fit_target_sphere`, `evidence.py` uses it, recovery and validation unchanged). The production target is an analytic
0.15 m sphere pasted with exact depth where it is nearest. On the Q01 frames, its pixels lie on such a sphere with residual
≤ 1e-4 m. The single declared-radius sphere is fitted to the non-upsample pixels. It is scored by inliers minus pasted
content farther than it inside its disc. SUPPORTED_BY_FOOTPRINT needs ≥ 1 sphere pixel at track range in the envelope.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02_evidence.py` | 43 OK (42 kept: version, 2 reason names; 1 new F1 with a box-bar scene, which reproduces v2.4 SUPPORTED) |
| PUBLIC_CPU | 3108 ran, 0 failures, same 4 `DetectReduction` errors; aggregate FAIL (pre-existing) |
| 22 identity attack families (18,258 cases, real module) | false SUPPORTED 0 (v2.4 on the same flagged rows: 261; S1 46); correct tracks lost 24 (corner-occluded, fail-safe); wrong-track fail-safe 61 |
| 3 m bar-corner probe (`m1_z3.py`, 492) | false 146 → 2 (interval-boundary coincidences: blend pixel within 5 mm of the sphere, track 0.9 m off) |
| Rejected: 1 mm tolerance | same 2 corner cases, correct-track losses 24 → 57 |
| v2.4 → v2.5 comparison (68 cases) | 3 changed (F1 tracks at the bar face → RANGE_CONTRADICTED); Q01 frames SUPPORTED with 4/12/14 sphere pixels |
| Close-range map | unchanged: 0 leaks, 289/13/8 |

Hypothesis "a pixel-count rule over the non-upsample mask can separate target from box pixels" rejected: four rounds
(C1, E1, F1, F2), each with a new route. Records: `docs/evidence/q02a_v25_repair_2026-10-22/` (REPAIR.md, compare_v24_v25.py/.json,
identity_attack_v24_families.py, summarize_families.py, identity_families_summary.json, bars_h3_corner_v25.json,
rejected_eps1mm_*.json). Q02-B WIP unchanged. GPU NOT_RUN, G5 HOLD. Next: Opus 5.5 confirmation review. This is the final
round: on PASS lift the Q02-B HOLD, on P1 report HOLD without further iteration.

## 2026-10-22 — Q02-A v2.5 final review (Opus 5.5, 5fc64a3): HOLD_P0_P1_REMAINS (G1, G2); series stopped

Read-only CPU final review, the first on Opus 5.5 (user instruction). No P0. All re-runnable v2.5 numbers reproduce
(43 OK, compare JSON byte-identical, Q01 4/12/14 at range, family re-runs match).

| ID | Sev | Finding |
| --- | --- | --- |
| G1 | P1 | Obstacle blend pixels in the paste box read farther than the true sphere and veto it; a 2-inlier sphere on blend pixels wins. Author reproduction (L5 example): fitted sphere 4.45 m from the target, correct track RANGE_CONTRADICTED, wrong tracks at 6.3/6.6 m SUPPORTED with 0 target pixels. Reviewer: 26/636 (2 m bar) and 24/607 (3 m bar) corner scenes, errors −2.1…+5.5 m; 1/9,000 random scenes |
| G2 | P1 | Record claim false: a box-shaped (physical-dynamics) target is fitted as a sphere and SUPPORTED (author reproduction; reviewer 1,052/155,844 false swept tracks with bars) |
| G3, G4 | P2 | Limb slivers missed by seeding (~0.8 % of scenes, fail-safe NOT_TESTABLE); near-miss false SUPPORTED 7.4e-5 of tracker-like decisions |
| G5–G7 | NOTE | Docstring reason wrong; degenerate fit at ≥ ~12 m; runtime fine |

Hypothesis "a declared-radius sphere fit with a farther-content veto separates target from box pixels" rejected: measured
a spurious 2-pixel winner in ~4 % of bar-corner-in-silhouette scenes. Per the stop rule declared before this round, there is
no further iteration in this run.

Final status of the Q02-A repair series: **HOLD_P0_P1_REMAINS**. The original P0/P1 (10 m fill, LOS window, 0 m values) are
fixed, hypothesis outputs are correct in every sweep, and `depth_native` is usable under the stated conditions. Still open:
the identity status SUPPORTED_BY_FOOTPRINT on the flag path (G1, G2). Proposed v2.6 (separate approval): abstain when the
veto decides, ≥ 3 inliers, better seeds, declared target shape → UNVERIFIABLE otherwise, a candidate inlier at range,
and corrected record text. Q02-B stays blocked (motar-3p3.26). The reviewer judged lifting the CPU-only design hold
reasonable under conditions; that decision is left to the user. Record:
`docs/evidence/q02a_v25_opus_final_review_2026-10-22/` (REVIEW.md, probes/, g1_g2_reproduction.py/.txt). GPU NOT_RUN, G5 HOLD.

## 2026-10-22 — Q02-A v2.6: identity semantics repair (Opus review G1, G2)

User decision: repair G1/G2 first, keep the Q02-B HOLD. Contract `Q02A-v2.6`, record schema `Q02A-RECORD-3`; only
`motar_eval/q02/{contracts,geometry,evidence}.py` and the Q02 tests changed (validation and depth recovery unchanged).
- **G1:** ranking and contradiction separated. Spheres are ranked by inliers only. The most consistent sphere is vetoed
  only by a farther pixel lying on a distinct target-like sphere (≥ 3 inliers); obstacle blends are recorded and do not veto.
  A vetoed or rivalled best sphere → AMBIGUOUS, never replaced by a lower-ranked one. < 3 inliers → not supported.
  Support needs a candidate inlier at range.
- **G2:** `SensorProfile.target_geometry` is declared from static renderer config (Q01-V2: `NAVRL_TARGET_DYNAMICS=bounded` → sphere).
  A non-sphere or unknown shape → NOT_TESTABLE. A misdeclared box is mostly caught by `SHAPE_INCONSISTENT` / contradiction.
- **Contract:** the record separates `detection_support`, `geometry_support`, `tracker_association` and `identity_verdict`
  (never confirmed). `identity_status` stays as a footprint-geometry alias.

| Family (separate) | False support v2.5 → v2.6 (material) | Correct-track rejection v2.5 → v2.6 |
| --- | --- | --- |
| Bar corner 2 m (636 scenes, adversarial) | 1,298 (1,199) → 88 (74) | 1.8 % → 13.3 % |
| Bar corner 3 m (607, adversarial) | 993 (854) → 75 (15) | 1.3 % → 9.0 % |
| Random seed 4 / 5 (1,500 each) | 7 (0) / 116 (99) → 0 / 0 | 0.8 / 0.7 % → 3.5 / 3.5 % |
| Box target, SPHERE declared (225) | 943 (882) → 0 | by design |
| 22 committed families (18,258) | 0 → 0 | 24 → 337 lost (far 1–2 px 120, corner 183) |

Other checks:
- The residual corner false support comes from 8 / 1,243 scenes, each with only 2–8 visible target pixels (an information limit).
- Rejected: a small-paste abstention, which flips 48–124 true-winner corner scenes to catch 9–19 spurious fits.
- 49 tests OK; PUBLIC_CPU 3114 ran, 0 failures, same 4 `DetectReduction` errors; 10,371 harness cross-checks against `estimate`, 0 mismatches.
- v2.5 → v2.6: 6/74 cases changed, all G1/G2. Q01 frames: FOOTPRINT_CONSISTENT, CONSISTENT_NOT_CONFIRMED, 4/12/14.

Hypothesis "a farther pixel inside the best sphere's disc contradicts it" rejected for obstacle blends: measured 403/636
corner scenes vetoed with the true sphere winning. WIP risk paths noted (`history.py:112`, `shadow.py:177`).

Records: `docs/evidence/q02a_v26_repair_2026-10-22/`. GPU NOT_RUN, G5 HOLD. Next: independent read-only review (Opus 5.5, fresh context).

## 2026-10-22 — Q02-A v2.6 independent review (Opus 5.5, 3fb9050): PASS_WITH_EXPLICIT_IDENTITY_LIMITATIONS

No P0/P1. All committed numbers reproduce (corner/random/box sweeps, cross-checks, compare JSON byte-identical).
The reviewer's own families found 0 material false support in 22,500 production-shaped scenes: random seeds 1-3 and 6-8,
far 9–19 m, gap, and clutter. F1–F3 are intact; the declared geometry was checked against the renderer and the Q01 config.

| ID | Sev | Finding |
| --- | --- | --- |
| H1 | P2 | Equal-inlier ties broken by farther-pixel count, and rivals within (R, 2R] never COMPETING: 2 of the 8 residual corner scenes; rival-test fix gives corner Z2 74 → 41 at +0.3 pp rejection |
| H2 | P2 | Seeding/convergence misses: the main cause of correct-track rejection (56/57 weak scenes in random seed 4 had ≥ 3 exact pixels) and 1 residual |
| H3–H4 | NOTE | Accepted-sphere field names; geometry not tied to `runtime_env` / mesh key |

Record corrections are stated in the review: only 3 of 8 residual scenes are information-limited, and the loss attribution is mostly H2.
The permitted Q02-B scope is defined: non-control CPU development; footprint support is necessary, never sufficient; never a same-target claim.
Record: `docs/evidence/q02a_v26_opus_review_2026-10-22/`. Beads motar-3p3.27 closed (acceptance: P0/P1 resolved, independent pass).
Q02-B (motar-3p3.26) is eligible to resume in a separate step under the stated scope; it is not started. GPU NOT_RUN, G5 HOLD.
Next (separate approval): H1/H2/H4 minimal follow-up, then Q02-B WIP fixes at `history.py:112` and `shadow.py:177`.

## 2026-10-22 — Q02-B Phase 1: WIP integrated against the Q02A-v2.6 identity contract (CPU)

The 11 staged WIP files were copied into the worktree; the originals are untouched (hashes checked at the end of the package).
Copied: `motar_eval/q02/{history,belief,localmap,candidates,timing,shadow,pipeline}.py` and `tests/test_q02b_timing.py`.
Adaptations:
- (Re)acquisition counts only a camera flag with geometry FOOTPRINT_CONSISTENT, identity verdict CONSISTENT_NOT_CONFIRMED,
  and the tracker continuity gate. Acquisition is labelled PROVISIONAL_FOOTPRINT_CONSISTENT_NOT_IDENTITY_CONFIRMED.
- An AMBIGUOUS / CONTRADICTED verdict is identity-suspect. A flagged NOT_TESTABLE detection abstains as IDENTITY_UNVERIFIED.
- The caller lineage must match the record's `detector_provenance` (ORACLE_PROXY ↔ ORACLE_TRUE_POSE_RASTER); other lineages are refused.
- Shadow records carry identity_verdict, geometry_support, detector_provenance and runtime. Timing features read the v2.6
  `SensorRays` plus a new `identity_evidence` feature.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q02b_timing.py` | 29 OK (25 WIP tests: 24 unchanged, test_12 adapted from the v1 reason; 4 new identity-contract tests) |
| `tests/test_q02_evidence.py` | 49 OK (unchanged module) |
| H1-class residual fixture (corner, wrong track on the blend sphere) | reaches the history as a PROVISIONAL hit: known P2, pinned by test |
| H2 fixture (15 m target, TOO_FEW_INLIERS) | not a hit, never acquired (fail-safe) |

No P0/P1 found in the Phase 1 scope. GPU NOT_RUN, G5 HOLD. Next: Phase 2, the Q03 local obstacle map.

## 2026-10-22 — Q03 Phase 2: sensor-only local obstacle map v0 (CPU)

`motar_eval/q02/obstacle_map.py`.
- **Structure:** a world-anchored rolling 2-D grid (0.2 m cells, 120 × 120 = 24 m square) as a slice of ±0.5 m around the held
  flight altitude. Ego-motion is an exact pose transform; the grid re-anchors by whole cells; an altitude change > 0.3 m resets it.
- **Cell evidence:** separate free / occupied / cross-sensor-conflict timestamps. State is derived at query time:
  occupied (5 s) or conflict (2 s) blocks; free needs recent (1 s) uncontradicted evidence; everything else is UNKNOWN.
- **Inputs:** only Q02-A-validated data:
  - LiDAR categories (hit / 12 m no-return / near-clipped warning);
  - the 40 × 24 native obstacle depth when `obstacle_depth` is OK. A 10 m no-return carves free space up to 10 m, never beyond;
    the target paste is not in the native grid.
- **Refusals:** out-of-order frames, invalid pose and calibration mismatch.
- **Queries:** state_at, segment_status (SAFE / BLOCKED / UNCERTIFIED with an unknown fraction), line_of_sight, clearance, validity.
- **Cost:** memory ≈ 0.35 MB; integration 22.6 ms per frame on this host (1 BLAS thread, one measurement).

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q03_local_map.py` | 12 OK |
| Scenarios covered | empty space, single bar, bar edge, narrow passage, unobserved space behind, near-clipped, stale evidence, camera/LiDAR conflict, ego translation and rotation (no ghosts), partial FOV (camera only), late-observed obstacle, frame order and altitude, GT/import firewall |

Two first-draft test expectations were wrong and the map was right: LiDAR no-return frees space to 12 m, not 10 m; the cell
between native camera rays (2.72°) at 9.5 m is unobserved. Known limits:
- a single altitude slice, with no 3-D certificate;
- target proxy returns are kept as occupancy;
- the ttl values are declared priors, not calibrated.

GPU NOT_RUN, G5 HOLD. Next: Phase 3, the candidate planner.

## 2026-10-22 — Q03 Phase 3: reacquisition candidate planner v0 + pipeline integration (CPU)

`motar_eval/q02/reacq_planner.py`.
- **Candidates:** rotate in place, left and right detours (0.75 / 1.5 m), advance, retreat. Each ends facing the belief mean,
  with a rate-limited trapezoidal trajectory.
- **Score:** sigma-point view shares (clear / unknown / blocked) through the map, kept apart from hard feasibility.
- **Feasibility levels:** L1 observed direction open; L2 kinematic check (path in observed-free space for the body radius;
  speed, yaw, velocity-cancel and travel-time caps; stopping distance inside known-free space); L3 dynamics and L4
  closed-loop safety are always NOT_VALIDATED (no qualified plant model, no trajectory follower).
- **Plan status:** NO_FEASIBLE_PLAN unless a candidate passes L2 with a view gain.
- **Reuse from `motar_eval/boia` (torch):** `fov_mask` and `braking_distance` are numpy ports, equality-tested against the
  originals (the first `fov_mask` port was wrong, az/el instead of the pinhole frustum, and the equality test caught it).
  `known_free` was already ported in Phase 1. `boia.candidates` (F-command arcs) and `boia.dynamics.rollout` (unqualified)
  are not used.
- **Map addition:** free space between adjacent rays is filled only where no obstacle of the declared minimum width (0.40 m)
  can hide (LiDAR ≤ 4.6 m, native camera ≤ 8.4 m). This is a declared-geometry assumption.
- **Pipeline:** the Q02-B pipeline now uses this map (per episode) and planner. Records carry `local_map_status` and a
  `candidate_summary` (L1 / L2 / L2-with-gain counts, L3 / L4 NOT_VALIDATED); timing features read them.

| Check (CPU) | Result |
| --- | --- |
| `tests/test_q03_planner.py` | 13 OK (10 required scenarios, port equality, score vs feasibility, determinism, pipeline record) |
| `tests/test_q03_local_map.py` / `test_q02b_timing.py` / `test_q02_evidence.py` | 12 / 29 / 49 OK |
| Cost (single measurements, 1 BLAS thread) | map integrate ~70–85 ms per frame with wedge fill; plan ~20–70 ms |

Known limits:
- straight-line viewpoints only, no search;
- the visibility score is uncalibrated;
- the per-decision cost is near the 0.1 s decision period on CPU, an optimisation item (duplicate validate, wedge sampling).

GPU NOT_RUN, G5 HOLD.

## 2026-10-22 — Q02-B Phase 4: CPU shadow scenario benchmark (declared synthetic labels)

The benchmark has 10 deterministic scripted scenarios (`docs/evidence/q02b_q03_cpu_package_2026-10-22/shadow_benchmark.py`):
brief occlusion, long occlusion with a detour, occlusion with no plan, physical FOV exit, teleport (negative case), detector
miss with a clear line of sight, sensor dropout, never acquired, ambiguous reappearance, and occlusion with growing covariance.
The five policies are F0 / H1 (1 s timeout) / H2 (σ ≥ 1 m) / H3 (OCCLUDED) / BOIA (utility NOT_ESTIMATED → ABSTAIN).
Labels are fixture declarations ("warranted 0.5 s after the loss onset where a detour or rotation exists"), not simulator
outcomes. The metrics come from `motar_eval/q02/benchmark_metrics.py`.

| Policy | Triggers | Unnecessary | Missed (warranted scenarios) | First-trigger latency | Loss decisions with an L2 candidate |
| --- | --- | --- | --- | --- | --- |
| F0 | 0 | 0 | S2, S4, S8, S9 | — | 93 / 132 |
| H1 | 22 | 0 | S8, S9 | 0.4, 0.4 s | 93 / 132 |
| H2 | 0 | 0 | S2, S4, S8, S9 | — | 93 / 132 |
| H3 | 21 | 0 | S4, S9 | 0.1, 0.1 s | 93 / 132 |
| BOIA | 0 | 0 | S2, S4, S8, S9 (abstains by design) | — | 93 / 132 |

Other results:
- 8 INPUT_INVALID rejections per policy (sensor dropout).
- Runtime per decision: median 78 ms, p95 113 ms, max 175 ms (CPU, 1 BLAS thread). p95 exceeds the 0.1 s decision period
  (P2 performance limit).
- Q01-V2 packets replayed read-only as single-decision episodes: all NOT_PREVIOUSLY_ACQUIRED; the raw is unchanged.

Fixes made while building the benchmark, all recorded:
- map cell marking moved from `np.unique(axis=0)` to boolean masks (≈58 → <10 ms, identical states, tests unchanged);
- the S4 draft teleported the target; it was kept as S4b (identity suspect, correct), and S4 became a 3 m/s lateral exit;
- the S8 label had omitted its own occlusion phase; it now follows the S2 rule;
- **planner:** FOV recovery (a sigma point re-entering the FOV with a non-blocked line of sight) now counts as view gain.
  Before this fix, H1 missed S4 with NO_FEASIBLE_PLAN. A new test covers it.

Not changed: S9's label stays and is reported as missed (a diffuse belief makes the evidence UNKNOWN, so every rule abstains).
None of these metrics is a capture rate or a causal effect. GPU NOT_RUN, G5 HOLD.

## 2026-10-22 — Q03 planner v0: stopping screen fixed (L2 was too lenient by twice the body radius)

Found while writing the interface document. The L2 stopping check in `reacq_planner.plan` accepted a candidate when
`braking_distance ≤ clearance + body_radius`. The correct condition subtracts the radius, so the old rule was lenient by
0.9 m. It now applies the `boia.safety` stop screen: the overshoot segment from the endpoint, of the braking distance at
the peak speed along the path, must be SAFE in observed FREE for the 0.45 m body radius.

| Case | Old rule | New rule |
| --- | --- | --- |
| ADVANCE 1 m toward a bar with its surface at 1.9 m (braking 0.55 m) | L2 PASS | L2 FAIL, `STOPPING_DISTANCE_EXCEEDS_KNOWN_FREE` |

- New test: `test_stopping_overshoot_must_stay_in_observed_free`. It fails on the old code (checked by loading the HEAD
  copy of the module) and passes now.
- Tests: Q03 planner 15/15, Q02-B timing 29/29, benchmark metrics 2/2.
- The Phase 4 benchmark was rerun. Every metric and the example records are identical apart from runtime. The old
  leniency had only accepted candidates that also had `NO_VISIBILITY_GAIN`. The committed benchmark evidence is unchanged.

Severity P2: it overstated an L2 CPU check in shadow only, with no executor connected. GPU NOT_RUN, G5 HOLD.

## 2026-10-22 — Q02-B/Q03 interfaces and Q04 timing-learning readiness (Phase 5, DESIGN_ONLY)

New documents in `docs/research/q02_evidence_aware_reacquisition/`:
- `Q02B_Q03_INTERFACES.md`: pipeline, eligibility and provisional acquisition, map v0 structure and cost, planner
  levels L1–L4, the 19 features, and the `ShadowDecision` schema with ABSTAIN codes.
- `Q04_READINESS.md`, sections A–D:
  - A: timing utility with hard constraints before any weighted sum; ΔU NOT_ESTIMATED.
  - B: snapshot inventory (full snapshot NOT available), the fresh-process common-prefix replay contract and its
    integrity checks, and the D0 data contract.
  - C: statistical design. Seed is the unit; eligibility is decided on the common prefix only; post-intervention
    conditioning is forbidden; four Holm-corrected seed-cluster contrasts.
  - D: model-selection criteria for logistic regression, GBT, MLP, GRU and an abstaining threshold. No model is chosen.
- `Q04_PREREG_DRAFT.md`: a draft at a non-preregistration path.

The staged WIP plans are adapted by copy; the originals are untouched.

**Readiness verdict:**

| Stage | Status | Reason |
| --- | --- | --- |
| Q04-D0 (CONTINUE-only shadow data) | READY_FOR_PREREG | still needs GPU approval, the observer tap and evaluator labels |
| D1 (paired REACQUIRE branches) | BLOCKED | no executor; L3/L4 NOT_VALIDATED |
| L (learning E[ΔU \| h]) | BLOCKED | waits for D1 |
| C (closed-loop comparison) | BLOCKED | waits for an executor, L3/L4 and a learned or abstaining BOIA rule |

Nothing was trained or run. GPU NOT_RUN, G5 HOLD.

## 2026-10-22 — Q02-B/Q03 Phase 6 verification and Opus 5.5 independent review: FAIL (2 P1) → package HOLD

**Verification**

| Check | Result |
| --- | --- |
| Package suites | Q02-A 49, Q02-B 29, Q03 map 12, Q03 planner 15, benchmark metrics 2, new non-interference 5: all OK (`docs/evidence/q02b_q03_cpu_package_2026-10-22/suite_receipt.txt`) |
| PUBLIC_CPU | 3177 ran, 0 failures, 10 skipped, 4 errors (`test_navrl_detect_resolution.DetectReduction`, known, `motar-6nn.5`). Not a full PASS (`public_cpu_receipt.txt`) |
| Non-interference (`tests/test_q02b_q03_noninterference.py`) | no production reference to the package; no simulator, learning or RNG import; inputs immutable and byte-identical; GT-free signatures and sources; identical record digests across fresh processes with different hash and numpy seeds. Frozen F parity on the simulator NOT_RUN |
| CPU cost (`cpu_cost.json`, 1 BLAS thread) | observe median 82 ms, p95 122 ms, max 186 ms; plan 68 ms; map integrate 10 ms; validate 0.2 ms; tracemalloc peak 16.4 MB; max RSS 74 MB |
| Q01-V2 raw | 109 of 109 files match their four RAW_MANIFESTs |
| WIP originals | all 11 staged files unchanged (SHA-256 prefixes) |

The planner takes most of the decision time. The duplicate validate is negligible at 0.2 ms, so the earlier P2
attribution of the runtime to the duplicate validate is refuted.

**Review: Opus 5.5, fresh context, read-only (`docs/evidence/q02b_q03_opus_review_2026-10-22/REVIEW.md`, probes copied)**

Verdict FAIL as a stage gate, with no P0. I reproduced both P1s:
- **P1-1.** A flagged NOT_TESTABLE decision counts as a miss in `history.loss_state`. In the reproduction, H1 proposes
  at the first occluded decision, with no debounce and no dwell.
- **P1-2.** L2 ignores the current velocity: there is no cancel-displacement or current-speed braking screen, and
  ROTATE has no stopping screen. In the reproduction, a vehicle moving at +2 m/s toward a bar 1.3 m ahead gets
  L2 PASS candidates.

Nine P2s are recorded. Of these:
- P2-2 (trigger-met flag) is needed before D0.
- Q04 §C was corrected for P2-7 (time-to-event over all eligible episodes with censoring, and the seed-count power
  note).
- The INTERFACES L1 wording now matches the code (P2-1).

The committed Phase 4 benchmark is not invalidated: no scenario produces NOT_TESTABLE, and none has a moving
vehicle.

**Decision.** The package stop rule applies ("new P0/P1 → stop"), so no fix was applied. Q02-B and the Q03 planner
are on HOLD, and Q04-D0 changes from READY_FOR_PREREG to HOLD.

**Next.** With user approval, fix P1-1, P1-2 and P2-2 with regression tests, rerun the benchmark, and get an Opus
delta review.

GPU NOT_RUN, PPO NOT_RUN, G5 HOLD.

## 2026-10-24 — B1-R exact preregistration and explicit execution authorization

User approved local preregistration commit, implementation, CPU validation and GPU
Stage A → B → C-PN → C-PP, proceeding only after the specified gates pass.
The user explicitly removed the obligation to finish before the 2026-10-28 Freeze;
all stage wall-clock limits remain. This authorization resolves the separate-approval
wording and O5 question without changing the frozen candidate bytes. It supersedes
the older AGENTS no-current-GPU-authorization statement for these gated stages only.
Push, merge, PPO, preregistration amendments and retries remain unauthorized.

Copied `docs/plans/prereg_b1r_classical_baseline_v1.md` byte-for-byte from the handoff.
SHA-256: `e4607aa21c638f8498676f00e4a5c6b868df3b1aff083874f1ce07e9570636e3`.
Base HEAD: `fde21cdf969a7df380aa1c4deddc1824cb524506`.
The protected untracked draft is not part of this commit. No runtime changes or GPU runs.
Before implementation, reproduce the known PUBLIC_CPU blocker (`motar-6nn.5`)
on this source: the required zero-error gate is not waived for pre-existing errors.
Changed files: this WORKLOG and the exact preregistration only. Validation: source/destination
SHA equality and diff review; execution and controller validation remain NOT_TESTED.

## 2026-10-24 — B1-R blocked at existing PUBLIC_CPU gate

On source `2acc2d5`, PUBLIC_CPU ran 3,177 tests in 252.701 s: 0 failures, 4 errors,
10 skipped and 5 profile exclusions; exit 1. All errors are DetectReduction real-Warp
argument conversion errors, consistent with existing issue `motar-6nn.5`.
Fresh-process detect-resolution alone: 34 PASS. This is not a B1-R controller result.
Evidence: `docs/evidence/b1r_cpu_gate_2026-10-24/` (report, two receipts, JSON SHA bindings).
Decision: BLOCKED before implementation/GPU; no gate exemption. B1-R issue `motar-3ka`.
Next: request scope for existing test-only isolation repair, then rerun full CPU and
resume approved B1-R implementation/stages. No GPU processes remain; G5 HOLD.
Main status/WIP hashes, stash and protected draft unchanged; Policy F pinned SHA PASS.
Historical raw was not rehashed. Changed files: this appended WORKLOG and four new
evidence files only; no source/test/production change, push or merge.

## 2026-10-24 — motar-6nn.5 minimal Warp test isolation repair: PASS

Scoped `_DET.wp` mock only during DetectReduction render; original Warp state is
restored. Existing 34 test bodies/assertions unchanged (AST comparison). Real Warp
first: 4 errors before, 34 PASS after; standalone 34 PASS. PUBLIC_CPU 3,177 tests,
0 failures / 0 errors, 10 skipped, 5 existing profile exclusions.
Evidence and exact diff: `docs/evidence/b1r_warp_isolation_fix_2026-10-24/`.
Changed source: `tests/test_navrl_detect_resolution.py` only; other changes are this
WORKLOG and new verification evidence. Prior failure records preserved. No production,
policy, raw, GPU, push or merge changes. Resume approved B1-R implementation; G5 HOLD.

## 2026-10-24 — B1-R implementation completed and CPU-validated; ready for Stage A

Resumed from `8633dce`. The six untracked B1-R files were kept and extended, not regenerated.
Audit against the frozen prereg (`2acc2d5`, SHA `e4607aa2…`):
`docs/evidence/b1r_v1/IMPLEMENTATION_AUDIT.md`. All items are COMPLETE except the ones below.

Repairs made before any GPU run:
1. **Sidecar write time.** The sidecar is now written when `player.run` exits (the quota
   SystemExit). Before, it was written only at `atexit`, which reads GPU counters after possible
   simulator teardown.
2. **Scene-hash count.** The rule is now ≥ num_envs. The old rule required == num_envs, but a cell
   holds one hash per reset (1,156 in OCC-P2), so the old rule would always have stopped after
   Stage B.
3. **Census.** Dangling symlinks are recorded separately and still checked by name and target text.
   All 26 census "errors" were dangling VOID or foreign links; the census itself found 0 hits in
   10,419 files in 31 s.
4. **New commands.** `record-cpu` (accepts a relative path) and `bind-selection` were added.

R01: R01_SOURCE_UNCOMMITTED. The method exists only in session 35a63340's scratch code, and a copy is
kept outside the repo. The endpoint is Exploratory, so it is not computed and not invented. It is
reported as NOT_ANALYSED until an amendment freezes it, and it is not a GPU blocker.

CPU results:
- B1-R tests: 42 PASS.
- PUBLIC_CPU: 3,219 ran, 0 failures, 0 errors, 10 skipped, 5 excluded.
- Receipt and source-SHA binding: `docs/evidence/b1r_v1/{public_cpu_receipt.txt,cpu_validation.json}`.
- Dry Stage A preflight: only the commit and evidence items were missing; everything else passed.

Next: Stage A preflight at this commit, then run Stage A (G0, F_SHADOW, 28 cells, cap 2 h).

Changed files: the six new B1-R source and test files, four new evidence files, and this WORKLOG
entry. No production, raw, checkpoint or prereg change. No push or merge. G5 HOLD.

## 2026-10-24 — B1-R Stage A (G0) PASS: F_SHADOW reproduces OCC-P2 exactly, 28/28 cells

Stage A ran at `61a3c59`: Policy F, with the B-PN N=5 v=2.5 baseline computed in shadow through the
opt-in player hook.

| Check | Result |
| --- | --- |
| Cells | 28 of 28 COMPLETE, 0 issues |
| `historical_match` against the same OCC-P2 cell | MATCH in 28 of 28 (512 ledger rows and 512 recorder records each; no missing or extra recorder keys) |
| Ledger `rows_sha256` equal to OCC-P2 | 28 of 28 |
| Quota counts | equal in every cell |
| Resources | 0.70 wall-h, 0.38 GB |
| Policy F checkpoint SHA | unchanged |

**Meaning.** At HEAD and through the hook, the task path reproduces OCC-P2 bit for bit, so the
shadow computation does not interfere with the run. Every sidecar was written at `player_run_exit`.

**Record and raw.**
- Record: `docs/evidence/b1r_v1/stage_A_g0.json`.
- Raw: `../aerial_gym_simulator/results/b1r_classical_baseline_v1/A` (RAW_MANIFEST.json SHA in the
  record).

**Next:** Stage B preflight (seed census) → tuning, 32 cells.
Changed: this WORKLOG entry and one evidence JSON (docs only). No push or merge. G5 HOLD.

## 2026-10-24 — B1-R Stage B tuning COMPLETE; selection frozen; G1 PASS

Stage B ran at `6460fff`: 32 tuning cells at seed 4390, densities 115 and 205, quota 2. It took
1.95 wall-h and wrote 0.85 GB. There were 0 cell issues, and the checkpoint is unchanged. The seed
census in the preflight found 0 hits in 10,421 files (26 dangling links recorded).

Selection, by maximum total capture with the tie-breaks of §5 (counts out of 512 over two cells):

| Controller | Selected | Capture | Crash | Timeout | Capture at 115 bars |
| --- | --- | --- | --- | --- | --- |
| B-PN | N=8, v_nom=1.5 | 312 | 115 | 85 | 0.695 |
| B-PP | v_nom=2.5 | 425 | 82 | 5 | 0.930 |

**G1.** No defect signature was found (D0–D3). The maximum in-view stand-off share was 0.070, at
B-PN 115 bars, against a limit of 0.10. The maximum no-belief share was 0.188, against a limit of
0.50.

**Scene disjointness.** The tuning scenes do not overlap the OCC-P2 scenes for seeds 4301–4307
(26,628 vs 27,804 scenes, 0 shared). The selection is therefore PASS.

**Observations (descriptive, tuning seed only):**
- B-PN capture rises monotonically with N: N=3 is the worst setting and N=8 the best. The selected
  N=8 lies on the edge of the grid, so a larger N might do better. That is a limitation to report;
  no re-tuning is allowed.
- B-PP beats every B-PN configuration on the tuning seed.

**Records:**
- `docs/evidence/b1r_v1/selection_binding.json` (the SHA binding for the Stage C preflights)
- `docs/evidence/b1r_v1/stage_B_selection.json`
- Raw: `../aerial_gym_simulator/results/b1r_classical_baseline_v1/{B,selection.json}`

**Next:** Stage C-PN (28 cells), then C-PP.
Changed: this WORKLOG entry and two evidence JSON files (docs only). No push or merge. G5 HOLD.

## 2026-10-24 — B1-R Stage C-PN COMPLETE (integrity only)

C-PN ran at `386d95e`: B-PN with N=8 and v_nom=1.5, 28 evaluation cells over seeds 4301–4307 and four
densities.
- Cells: 28 of 28 COMPLETE, 0 issues.
- Resources: 3.07 wall-h, 1.31 GB.
- The checkpoint is unchanged.

No outcomes are inspected or recorded here; the analysis runs once after C-PP (§8).
Record: `docs/evidence/b1r_v1/stage_C-PN.json`.

**Next:** C-PP.
Changed: this WORKLOG entry and one evidence JSON file (docs only).

## 2026-10-24 — B1-R complete: F beats both classical sensor-based baselines (C1, C2 SUPERIOR)

C-PP ran at `96aa55a`: B-PP with v_nom=2.5, 28 cells, all COMPLETE with 0 issues. It took 1.78
wall-h and wrote 0.67 GB, and the checkpoint is unchanged. The preregistered analysis then ran once,
over stages A, B, C-PN and C-PP, all qualified. Its output is `analysis.json` (SHA in the summary
record).

Primary endpoint: the mean quota capture rate over the four densities, per seed (n = 7).

| Arm | Seed-level mean | Range over seeds |
| --- | --- | --- |
| F (F_SHADOW) | 0.9533 | 0.949–0.957 |
| B-PN (N=8, v=1.5) | 0.6496 | 0.642–0.660 |
| B-PP (v=2.5) | 0.8646 | 0.861–0.873 |

| Contrast | Mean | Exact sign-flip p | Holm p | BCa 95 % CI | Reading |
| --- | --- | --- | --- | --- | --- |
| C1 F − B-PN | +0.3038 | 0.0156 | 0.0312 | [0.2995, 0.3084] | SUPERIOR |
| C2 F − B-PP | +0.0887 | 0.0156 | 0.0312 | [0.0854, 0.0923] | SUPERIOR |
| C3 B-PN − B-PP | −0.2151 | 0.0156 (unadjusted) | — | [−0.2187, −0.2121] | descriptive |

Every seed difference has the same sign, so the pre-declared statement holds: "F outperforms both
classical sensor-based baselines under this contract".

Per-density pooled results (capture / crash / timeout):

| Arm | 70 bars | 115 bars | 160 bars | 205 bars |
| --- | --- | --- | --- | --- |
| F | .985 / .015 / 0 | .976 / .024 / 0 | .947 / .053 / 0 | .905 / .095 / 0 |
| B-PP | .975 / .023 / .002 | .933 / .062 / .004 | .837 / .157 / .007 | .713 / .277 / .010 |
| B-PN | .828 / .093 / .079 | .711 / .152 / .136 | .584 / .272 / .144 | .475 / .361 / .164 |

**Pattern.** F's margin over B-PP is driven by crashes, and it grows with density: from about 0 at
70 bars to +0.19 in capture at 205 bars.

Secondary endpoints (means over cells):

| Arm | Time to capture | RMTC60 | Requested / executed / actual speed | Camera detection fraction |
| --- | --- | --- | --- | --- |
| F | 4.4 s | 7.0 s | 3.23 / 2.96 / 2.59 m/s | 0.784 |
| B-PP | 8.5 s | 15.4 s | 2.08 / 2.02 / 1.83 m/s | 0.774 |
| B-PN | 15.5 s | 31.0 s | 1.30 / 1.30 / 1.24 m/s | 0.611 |

**Limits that must travel with the result:**
- The B arms fly the line of sight at ≤ 2.5 m/s, while F requests 3.2 m/s (the disclosed
  asymmetry).
- The selected B-PN (N=8) lies on the edge of the grid.
- Tuning used a single seed.
- This is simulation only, and "capture" is the simulator's swept < 0.5 m test.
- The R01 exploratory endpoint is NOT_ANALYSED (R01_SOURCE_UNCOMMITTED).

**Prereg compliance.** No deviation: all gates passed, the evaluation seeds were never used for
tuning, the analysis ran once, and nothing was retried or re-tuned.

**Records:** `docs/evidence/b1r_v1/{stage_C-PP.json,analysis_summary.json}`; raw in
`../aerial_gym_simulator/results/b1r_classical_baseline_v1/`.

Total GPU time: A 0.70 + B 1.95 + C-PN 3.07 + C-PP 1.78 = 7.50 wall-h. Total output: 3.2 GB.

Changed: this WORKLOG entry and two evidence JSON files (docs only). README, site and EVIDENCE were
not updated. No push or merge. G5 HOLD.

## 2026-10-24 — B1-R publication audit: result verified; B-PN arena exits found; public-doc patches proposed (not applied)

This audit was read-only and ran on the CPU (`tools/b1r_publication_audit.py` → `docs/evidence/b1r_v1_audit/audit.json`).
There was no GPU work and no re-tuning. Raw data, the prereg and the existing evidence were not
changed. Opus 5.5 reviewed it: PASS_WITH_CHANGES, and every finding was adopted.

**Verification.**
- The four stage raw manifests verify, and analysis.json and selection.json match their bindings.
- The primary values recomputed from ledger rows equal analysis.json (maximum difference 0).
- C1/C2 means, exact p and Holm p are reproduced exactly.
- An independent scipy BCa matches, and changes by about 1e-4 under a different bootstrap seed.

**Finding (review P1).** Most of B-PN's crashes are arena exits, not bar contacts:

| Density (bars) | Out-of-arena crashes, B-PN | Share |
| --- | ---: | ---: |
| 70 | 253/301 | 0.84 |
| 115 | 367/563 | 0.65 |
| 160 | 507/1012 | 0.50 |
| 205 | 474/1380 | 0.34 |

These counts are from the LEGACY_STEP_WINDOW crash causes. For comparison, B-PP's out-of-arena share
is ≤ 0.04 and F's ≤ 0.01. Neither B arm has an arena-boundary input, so C1 partly reflects arena
exits. C2 (F − B-PP) is the obstacle-relevant contrast.

**Exploratory (descriptive, not causal).**
- *F − B-PP capture gap by density* (bars):

  | 70 | 115 | 160 | 205 |
  | ---: | ---: | ---: | ---: |
  | +1.00 pp | +4.27 pp | +11.05 pp | +19.17 pp |

  The gap is carried by crashes: F 9.54 % vs B-PP 27.68 % at 205 bars.
- *Speed.* F requests 3.23 m/s and flies at 2.71–2.45 m/s. B-PP flies at 2.02–1.65 m/s.
- *Pre-crash speed* (last recorded frame): F 1.94–1.98 m/s vs B-PP 1.29–1.32 m/s, so B-PP's excess
  crashes are not explained by speed.
- *RMTC60:* F 4.84 → 10.05 s and B-PP 8.33 → 24.01 s, so F is lower on both time and crash.
- *Camera-loss frames before crashes* are enriched in all arms (F 1.8–4.9×, B-PP 2.8–7.1×). This is
  post hoc and **not** the R01 analysis, which stays NOT_ANALYSED; any R01 amendment is no longer
  blind.
- *Tuning limits:* B-PN capture rises monotonically with N, so the selected N = 8 is on the grid
  edge. The B-PP pick was a near-tie (425 vs 422).

**TF32.**
- B1-R placement uses `navrl_task.py:133`, which has one query point per batch row (the low-error
  shape). The general-target site `:2745` is bypassed under the KROC initial view.
- Exact start clearance: minimum 0.7245–0.7394 m for every arm and density, quantiles agree across
  arms, and 160 bars shows no anomaly.
- Excluding 160 bars (a partial sensitivity) gives C1 +0.2839 and C2 +0.0815, 7/7 seeds the same
  sign, Holm p 0.03125. The preregistered reading is unchanged.

**Public docs.** Two patches are proposed. **Neither is applied**; both need the user's decision.
- `proposed_public_docs_core.patch`: EVIDENCE row, exploratory paragraph and not-established
  bullets; a site row and a limitation bullet; number binding in check_public_docs; a numeric test.
- `proposed_readme_optional.patch`: a README row. It needs a trim of the target-motion caveat to
  stay under the 1,500-word limit (README is at 1,498 now).

Both patches apply cleanly, and in a scratch mirror the doc, site and figure checks pass. The real
repo's PUBLIC_CPU gives 3,219 PASS, 0 failures, 0 errors (`docs/evidence/b1r_v1_audit/public_cpu_receipt.txt`).

Changed: new files only — the tool, audit.json, AUDIT_REPORT.md, two patch files and the receipt —
plus this WORKLOG entry. No push or merge. G5 HOLD.

## 2026-10-24 — B1-R public docs: core patch applied (EVIDENCE + site); README unchanged

The user approved the core patch from the `a2b13f0` audit and declined the optional README patch,
which would have trimmed the target-motion caveat. README.md is unchanged.

**Changed files** (core patch, refined to meet the approval conditions):
- `docs/EVIDENCE.md`:
  - **B1-R row.** C2 F − B-PP **+8.87 pp** [+8.54, +9.23] is the obstacle-relevant classical
    comparison. C1 F − B-PN **+30.38 pp** [+29.95, +30.84] is kept, with its limit: B-PN's gap is
    partly arena exits, 34–84 % of its crashes, from the `LEGACY_STEP_WINDOW` crash causes. Also
    stated: n = 7, 7/7 same sign, exact p 0.015625, Holm p 0.03125, and seed-level means
    95.33 / 86.46 / 64.96 %.
  - **Explicitly stated in the row:** inputs differ although the simulator and evaluation contract
    are the same; the baselines are reactive controllers, not a strong trajectory planner; the
    0.5 m swept close approach is not a physical capture and not collision-free; R01 is
    NOT_ANALYSED.
  - **Separate exploratory density paragraph:** associations only.
  - **TF32 paragraph:** the historical caveat is kept.
  - **Sources row, registry relation and not-established bullets:** planner, new algorithm, R01.
- `docs/status/index.html`: a B1-R findings row and a limitation bullet.
- `tools/check_public_docs.py`: B1-R values bound to `analysis_summary.json`, and the 2.5 m/s bound
  bound to the prereg §12 `controller.max_velocity`. Before this, the site's 2.5 matched only by
  coincidence.
- `tests/test_canonical_docs.py`: `test_classical_baseline_b1r`, with numeric checks against
  `analysis_summary.json` and `audit.json` and phrase checks on EVIDENCE and the site.

**Refinements beyond the patch file**, within the approved scope:
- the LEGACY_STEP_WINDOW source label;
- the statement that inputs are not identical;
- the not-physical / not-collision-free wording;
- the TF32 paragraph;
- "mirrors the crash difference" in place of "carried by";
- the explicit 2.5 m/s binding.

**Validation:**

| Check | Result |
| --- | --- |
| `check_public_docs` | PASS |
| Doc, site and figure tests | 97 OK (1 pre-existing raw-archive skip) |
| Site contract and interception JS | PASS |
| `build_paper_figures --check` | no problems |
| PUBLIC_CPU | 3,220 ran, 0 failures, 0 errors, 10 skipped |

**Integrity:**
- The four B1-R raw manifests verify.
- The `analysis.json` and `selection.json` SHAs match their bindings.
- The Policy F checkpoint and the prereg SHA are unchanged.
- The untracked draft is unchanged (`3886be89`).
- `docs/evidence`, `docs/plans`, `results` and the runtime code are unchanged against HEAD.

No GPU work, push or merge. G5 HOLD.

## 2026-10-31 — Repository cleanup (PLAN_v4): VS Code changes 1,494 → 0, branches 19 → 6, worktrees 11 → 6; AGENTS.md cleanup bans removed

The user asked for the uncommitted backlog and the branch list to be cleaned up, with a plan and
three audits before any deletion. Opus audited it three times (`audit_r1`–`audit_r3`). The user then
approved PLAN_v4 (D1, D2, D3, D5), the worktree removals, and the deletion of the cleanup bans from
`AGENTS.md`. D4 (remote branches, push) is out of scope. Record:
`/home/fair/motar_tmp/cleanup_20261031/` (PLAN_v4.md, audits, `run/`).

**`AGENTS.md`** (user instruction). Four clauses removed:
- "do not merge or delete a worktree as automatic session cleanup";
- "Do not reset, stash, or incorporate another person's WIP; if it conflicts, stop and report";
- "do not clean it up by deleting or resetting work" (Git Traceability);
- "no deletion/reset of WIP" in the session-handoff precedence.

Kept: stage only your own approved files; no `git add .` or `-A`; merge to `main` and push only with
approval. `docs/research_git_traceability_protocol.md` is not edited.

**Main checkout** (`main` f74390a; HEAD unchanged):
- B1-R raw (1,406 untracked paths): one line, `/results/b1r_classical_baseline_v1/`, added to the
  main-only display exclude `.git/motar_main_display_exclude`. The files are unchanged.
- User WIP (82 paths: the 2026-10-01 professor deck with its tests, plus 3 modified files):
  - archived as commit `refs/archive/2026-10-31/main-wip` (0613942);
  - deck copied to `aerial_gym_ws/archives/presentations/professor_2026-10-01/`, 78 sha256 verified;
  - then the 3 files were restored and the 79 untracked originals removed.
- `stash@{0}` 23ddb33: kept as `refs/archive/2026-10-31/stash-20261015`, then dropped.

**Branches 19 → 6.** Kept: `main`, `codex/mt-p1` and the 4 frozen branches. 13 deleted:
- merged, deleted with `-d`: `kroc2027-phase1`, `codex/distractor-envelope`,
  `paper/quantitative-positioning-20260918`, `codex/motar-docs-pages-20261022`;
- unique commits, each kept as a ref under `refs/archive/2026-10-31/`:
  - `codex/motar-figure-redesign-20261022` → `published-site`;
  - `codex/motar-docs-q02-progress` → `docs-q02-progress`;
  - `ablation/yaw-off`, `codex/global-target-route-planner`, `codex/recovery-braking-probe`,
    `codex/recovery-v2-evaluator`, `codex/route-safety-blockers`, `codex/status-target-motion`,
    `codex/two-envelope-recovery` → refs under their own names.

There are 11 archive refs. They are local only: not listed by VS Code and not pushed.

**Worktrees 11 → 6:**
- Removed after an exact status check: `kroc2027-phase1`, `distractor_envelope`,
  `MOTAR-docs-pages-20261022`, `MOTAR-docs-q02-progress`, `MOTAR-paper-positioning-20260918`.
  `distractor_envelope`'s one untracked prereg is byte-identical to its blob in b0b11ef.
- Locked with `git worktree lock`, branches kept: `braking_route_v3`, `route_recovery_forensics`,
  `two_envelope_recovery_integration`, `kroc2027-phase2`. Their raw evidence is bound to these paths.
  `kroc2027-phase2` got a worktree-only display exclude for its untracked B0/B1 raw and `runs`.

**Workspace root:** 3 loose files moved to `aerial_gym_ws/archives/ws_root_loose_2026-10-31/`.

**Checks** (part A step 6):
- refs: 6 heads, 3 tags, 11 archive refs, stash empty;
- the removed heads are exactly the 13 above, with no other ref changes;
- `main` and the 4 frozen worktrees have empty status;
- only the 3 known broken symlinks remain;
- disk: 89 → 87 GB used.

Step 6 attempt 1 failed on an assertion bug: blank head names were read from worktree and config
lines. The filter was fixed and the step rerun; the records are in `run/step6_attempt1/`.

**This commit:**
- `AGENTS.md`;
- this entry;
- `docs/plans/b1r_classical_baseline_prereg_DRAFT_2026-10-23.md`: line 9 of
  `prereg_b1r_classical_baseline_v1.md` cites it at SHA-256 3886be89…f50d; content unchanged.

**Validation:**
- `tests.test_canonical_docs` + `tests.test_branch_policy`: 30 OK.
- PUBLIC_CPU not run: the host is on hardware hold (machine-check errors under all-core load).

No GPU, PPO, push or merge. `results/`, raw and checkpoints are untouched.

## 2026-10-31 — AGENTS.md brought up to current practice; the remaining cleanup bans removed from the traceability protocol

The user asked for two things after the repository cleanup above:

> "2번 규칙도 삭제해도 될거같아. 이제 이 연구에 알맞은 agents.md를 현재 우리가 해온 과정을 보면서
> 최신 내용으로 맞춰줄 수 있을까? 우리가 너무 오래된 규칙이 많았던 것같아."

In English: also delete rule 2 (the protocol's "do not delete, reset or hide work to produce a
clean status"), and bring `AGENTS.md` up to date with how this research is actually done now,
because too many rules were old.

This supersedes the line "`docs/research_git_traceability_protocol.md` is not edited" in the
cleanup entry above.

**`docs/research_git_traceability_protocol.md`.** The protocol now carries a dated amendment note.
Removed, matching the `AGENTS.md` clauses the user removed earlier today:
- "Do not delete, reset or hide work to produce a clean status." (the user's rule 2);
- "user WIP, an existing stash" from the do-not-modify list, and "modify" for another agent's
  unfinished work. "Do not stage or commit another agent's unfinished work" is kept;
- "On conflict with existing user changes, stop and report. Do not force-reset, stash or overwrite
  the conflicting work.";
- "branch/worktree deletion" from the things not implied by completing a unit;
- "no destruction of WIP" and "revert" in the session-handoff override.

**`AGENTS.md` rewritten** (the Beads block and the path-contract table are byte-identical).

Removed as expired:
- the KROC2027 Phase 1 temporary exception, which ended at the 2026-10-28 freeze (its text is in
  `git show 5f5a768:AGENTS.md`);
- "`main` is the only long-lived branch". Research commits are on `codex/mt-p1`, which has 142
  commits that are not in `main`;
- the sensor-contract sentence attached to the spent conditional push authorization;
- the archived Cursor skill note.

Added:
- a "What needs the user" section. Reserved: GPU, new PPO (excluded by D-2026-10-14-0), Policy F
  and checkpoints, the next gate, push and merge. Committed preregistrations, results, raw and
  failure evidence are never edited, even with approval. The section also states the
  carry-through-and-report-at-the-end preference (2026-10-16);
- Policy F as the only learned policy; correction layers default to OFF, with OFF = native shown
  first;
- gates report the verdict their preregistration fixes, and are CONDITIONAL at most until the
  independent review finishes;
- independent fresh-context review before GO (Opus 5.5 in Claude Code);
- non-vacuous checks: a guard that rejects every valid input is a FAIL;
- runs during a rising kernel crash count are void;
- the branch facts and the known conflict with the frozen `CLAUDE.md` / root `OPERATIONS.md` §0;
- the worktree lifecycle: check unique content and path bindings, then remove or lock, with archive
  refs under `refs/archive/<date>/`. The four locked worktrees are named, and `MOTAR-mt-p1`, whose
  two `results/` symlinks are protected, is not removed without the user;
- keep Source Control at zero (main-only display exclude, per-worktree excludes, no untracked decks);
- the freeze also applies to guarded CPU runners; worktree runs fail closed on `PYTHONPATH`; every
  long run is bounded (`timeout -k`, crash count, the `multiprocessing.Pool` hang);
- persistent evidence outside the repo, because `/tmp` was wiped on 2026-10-28;
- a backup is never a precondition (D-2026-10-19-1);
- plans with independent review and approval for broad or destructive changes;
- pitfalls: host machine-check faults since 2026-10-28; TF32 in `torch.cdist`, stated as not a
  safe-density whitelist; PUBLIC_CPU single-process pollution; git 2.25 porcelain without `locked`;
  `LC_ALL=C`; the shared stash stack;
- talk to the user in Korean; the navrl skill is limited to read-only diagnosis.

**Companion edits:**
- `docs/OPERATIONS.md` §1–2: GPU authority wording, and the branch facts in place of "deletion is
  not automatic session cleanup".
- `docs/PROJECT_STATE.md`:
  - the stale-docs bullet;
  - the work branch as the current research branch;
  - the three `origin/main` publication commits (`7689664`, `f9c1772`, `a32932f`) that the merge
    must integrate.
- `docs/DECISIONS.md`:
  - new D-2026-10-31-0;
  - WIP/stash clauses of D-2026-10-19-1, D-2026-10-19-3 and D-2026-10-21-0 marked superseded;
  - D-2026-10-14-0's source re-pointed.
- `docs/ROADMAP.md`: the M1 precondition re-pointed.

**Review.** Opus 5.5, fresh context, read-only, report in
`~/motar_tmp/agents_rewrite_20261031/audit/REVIEW.md`: READY_WITH_FIXES (0 P0, 8 P1, 19 P2).
- All eight P1s fixed.
- P2-1–6, 8–10, 11 (in part), 12–15 and 17–19 applied. P2-7 is reported to the user, and P2-16
  (auto-memory) updated.
- Delta re-review (`audit/DELTA_REVIEW.md`): READY_WITH_FIXES.
  - All P1s are resolved.
  - The WORKLOG draft wrongly said P1-4's symlink clause had no record. The record is the G4-R7
    entry of 2026-10-21 and D-2026-10-21-0, so the clause is now in `AGENTS.md`.
  - The workstation scoping of the display-exclude bullet and the actor-replacement citation were
    corrected.

**Validation:**
- `tests.test_canonical_docs`, `test_branch_policy`, `test_repository_claims` and
  `test_checkpoint_reference_audit`: 49 OK.
- `check_public_docs`: PASS.
- PUBLIC_CPU not run: the host is on hardware hold.

Beads: `motar-lp5.4` claimed. It stays open, because `PROJECT.md`'s phase line (dated 2026-09-26) is
still stale. No GPU, push or merge; results, raw and checkpoints untouched.

## 2026-10-31 — Experiment index: every record in one family; growth rules for new records

The user asked whether the Markdown files could be reduced, and said that similar experiments should
be checked together:

> "md파일 같은게 엄청나게 지금 많잖아. 줄일 필요가 있어. 그런 부분들 줄이고, 비슷한 실험같은 경우는
> 연결성 있게 확인해보는게 중요하지 않겠어?"

In English: there are far too many Markdown files and they need reducing; similar experiments should
be checked in a connected way.

**Inventory (read-only).** Script and output: `~/motar_tmp/docs_consolidation_20261031/inventory.py`,
`inventory.csv` and `summary.txt`. There are 574 tracked Markdown files, 86,313 lines.

| Class | Files | Moving or deleting them |
| --- | ---: | --- |
| Immutable evidence, preregistrations and their amendments, path-bound files | 277 | forbidden by the path contracts |
| Canonical documents | 13 | kept; they are the entry points |
| Cited by a test or code file | 78 | breaks a test or a run |
| Cited only by results, JSON records or other machine-readable files | 169 | breaks the record's path or hash |
| Linked from other Markdown only | 35 | possible, with link fixes |
| Not referenced | 2 | possible |

The rows sum to 574.

- Markdown files grew by 193 in October alone.
- Q02-A's seven repair rounds and eight reviews took 15 evidence folders.

The user chose the recommended option: connect, do not delete. No committed record was moved,
renamed or deleted.

**Added:**
- `docs/EXPERIMENTS.md`:
  - 24 families from July to October, each with Period, Question, Policy, Status, Read first,
    Lineage, Compare with and Members;
  - the Policy lines come from the checkpoint SHA-256 values in each family's records
    (`~/motar_tmp/docs_consolidation_20261031/family_facts.py` for JSON receipts, and a plain
    prefix search for the rest);
  - seven comparable groups, each stating what is shared and what to check before comparing:
    Policy F frozen evaluations, Policy R versus F, the speed-filter chain, injected versus
    measured perception error, the occlusion line, the sensor-fusion lineages, and physical target
    versus the geometry correction;
  - the four `origin/main` publication paths the pending merge must add to a family.
- `tests/test_experiment_index.py`:
  - every record in scope (472 units: result, evidence and research folders and their loose files,
    plans, specs, audits, generated results, external baselines, and top-level preregistrations,
    result notes and tables) is in exactly one family;
  - a record first committed on or after 2026-10-31 must be named literally, not only through a
    wildcard;
  - every family has all eight fields, and its Read first file is its own or outside the scope;
  - every member pattern matches something;
  - every Read first and Lineage path exists;
  - Compare with is `none` or backticked ids of known families;
  - a result and its manifest preregistration share a family (13 comparisons, asserted non-zero);
  - the links resolve.
- `.github/workflows/cpu-validation.yml` runs the new test.
- `tests/test_canonical_docs.py`: `docs/EXPERIMENTS.md` joins `CURRENT_SURFACES`, so the claim-audit
  wording guards apply to it.

**Rules (`AGENTS.md`, "Recording work"; D-2026-10-31-1):**
- connect each new record in the same commit, by name;
- one evidence folder per unit, with numbered review and repair rounds inside it;
- no separate `HANDOFF.md`;
- prefer extending a file to creating one;
- committed records stay in place.

The read list gains `docs/EXPERIMENTS.md`. `docs/README.md` (source-of-truth table and evidence
section) and `docs/PROJECT_STATE.md` point to it.

**Correction found by the review:** `docs/HISTORY.md` said all five 09-05→06 safety-filter VOIDs were
drift. One is a search-state restore defect
(`results/VOID_20260905_a8_eval_search_state_restore_bug/VOID.md`, "코드 결함": code defect). The row
now says four drift and one defect; the VOID count is unchanged.

**Review.** Opus 5.5, fresh context, read-only (`~/motar_tmp/docs_consolidation_20261031/audit/REVIEW.md`):
NOT_READY, with 1 P0, 10 P1 and about 30 P2.
- **P0:** the "Policy F" comparable group was wrong. Receipts show that A3–A8 (except the 205-bar
  A7 cell, seed 49), the contact-geometry and arc seeds 491/509, the D1/D4/R0 grids and R-C ran on
  Policy R or its retrained descendants.
  So the C3 withdrawal is a Policy R result. Each family now has a Policy line.
- **P1, all fixed:**
  - the coverage claim was overstated;
  - the test would fail on the `origin/main` merge, which is now recorded;
  - four records were misplaced: S1 shadow and depth-noise order (moved to perception),
    `air2air_zeroshot` (moved to perception), v5a smoke (moved to `policy-f`: a legacy-vehicle run
    that the 2026-08-13 record keeps out of the ref5in lineage);
  - the VOID reason;
  - the S-L1A review claim;
  - the task-diagnostics and public-release verdict words;
  - the BOIA Read-first conflict, recorded with `motar-lp5.4`;
  - an unscoped "the frozen policy";
  - the AGENTS overstatement;
  - the DECISIONS denominator, the upper bound and this missing entry.
- **P2:**
  - most applied: Lineage order, Read-first choices, Status limits, periods, cross-references,
    test hardening and the AGENTS wording.
  - `navrl_v2_geometry_*.csv` moved to `policy-f`, because they were committed on 2026-08-05 with
    the ep24000 audit.
  - Not applied: the optional `fnmatch` segment rule (P2-T6) and a PROJECT_STATE freshness test
    (P2-X3).
- **Delta review:** Opus 5.5, fresh context (`audit/DELTA_REVIEW.md`): READY_WITH_FIXES, with three
  P1s and 14 P2s, all fixed.
  - The P1s: P10's adapted arms are a retrained descendant of F, not F; the v5a lineage; this
    entry's inventory table.
  - It confirmed both deviations from the first review: the geometry CSVs and the D8c citation.
  - The test now also requires records first committed on 2026-10-31 to be named, and rejects an
    unbackticked Compare with.

**Validation:**
- `test_experiment_index` 9, `test_canonical_docs` 26, `test_branch_policy` 4,
  `test_repository_claims` 12, `test_checkpoint_reference_audit` 7, `test_public_docs_consistency` 7:
  all OK under Python 3.8.
- `check_public_docs`: PASS.
- In-memory mutations (an unlisted record, a late wildcard-only record, a missing field, a bad
  heading, a foreign Read first, an empty Lineage, a merge-added loose file, an unknown or
  unbackticked Compare with) each fail the test.
- PUBLIC_CPU not run: the host is on hardware hold. The kernel crash count stayed at 79.

No GPU, push or merge. Results, raw data and checkpoints are untouched.

