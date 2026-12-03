## 2026-09-02 — distractor envelope: 구현·게이트 통과, 측정만 대기

빨간 물체가 나오면 어떻게 되느냐는 질문에서 시작했다. 코드를 읽어보니 기본 검출기
`AppearanceTargetSegmenter`(`navrl_perception.py:591`)는 파라미터 5개짜리 1×1 conv로
`3.0·R − 2.0·G − 2.0·B − 0.9`를 계산한다 — 문자 그대로 "빨간가?"다. 렌더러가 표적을 평평한
`[0.88, 0.08, 0.045]`로 칠하고 다른 어떤 물체도 빨갛지 않으므로 **"빨간 픽셀 = 표적"이 학습이 아니라
정의상 참**이다.

v7 offline gate는 8/8 PASS(frame precision **0.99766**, far 14–20 m recall 0.99688, bearing MAE
0.0244°)인데 **그 요약 JSON에 distractor 키가 0개**다. 즉 그 숫자는 "표적과 닮은 것이 하나도 없는
세계"에서 잰 값이다. `docs/archive/development_directions_2026-08.md:107`이 이 축을
"D9 (보너스, eval-only)"로 이미 제안했으나 구현되지 않았다.

더 근본적으로, `_detect_rgbd`는 임계를 넘은 **이미지 전체** 양성 픽셀을 무게중심 하나로 축약한다
(`navrl_perception.py:1428`, `:1480`). 연결 성분 분석이 없다. 따라서 표적과 distractor가 동시에
보이면 무게중심은 둘 사이 허공을, range는 두 거리의 평균을 가리키고, count는 합이므로
**confidence가 오히려 올라간다.**

### 구현 (branch `codex/distractor-envelope`, `3711f87`)

물리적 실체가 있는 distractor 3종(구 r=0.15 — 표적과 **동일 크기**, 박스, 기둥)을 막대와 같은
`footprint_clearance` 파이프라인으로 배치하고 표적과 **같은 색**으로 칠한다. 최악 조건부터 재는 것이
목적이다. `NAVRL_DISTRACTOR_COUNT` 기본 0.

**기본값 off가 구조적으로 보장된다** — `select_and_order_assets`의 `if num_assets > 0` 가드가 폴더
나열과 RNG 추첨 **이전에** 걸려서 자산 집합·순서·배치 스트림이 불변이고 렌더러는 버퍼조차 할당하지
않는다. 단언이 아니라 AST로 변경 전 슬라이스를 복원해 동일 시드로 `torch.equal` 비교했다.

**fail-closed 가드**(`navrl_detector.py:614`): distractor > 0이면 decoupled 검출 해상도를 거부한다.
그 항등성("perception 분할기가 발화하는 픽셀 = detect 광선추적이 만든 픽셀")은 **표적만 칠해진
세계에서만** 성립하는데, 같은 색 distractor는 분할기를 발화시키되 detect 마스크에는 없어서 둘이
**조용히** 어긋난다. 그러면 detect 경로는 깨끗한 표적을 보고하는데 정책이 보는 이미지는 미끼로
가득한 상태가 된다. 측정은 카메라 해상도 경로로 한다.

**`_bar_offset` 확장의 부작용 7곳** 중 1차 지표를 오염시키는 **2곳만** 고쳤다 — 드론 스폰
clearance(안 고치면 드론이 distractor 안에서 스폰)와 표적 경로 planner(안 고치면 경로가 관통해
가림 통계가 틀어짐). `_solid_obstacle_offset = _bar_offset − num_distractors`로 연속 슬라이스
`[distractors][active bars]`를 만들어 넘긴다. 나머지 5곳(정적 goal, recovery clearance,
bar-contact probe)은 사전등록 L5로 기록했고 전부 crash가 아니라 모델링 격차임을 확인했다.

**정렬 테스트가 핵심이다**: 중심 배열과 half-extents 배열의 j행이 distractor→bar 경계를 넘어서도
같은 물체를 가리키는지 태그로 검사한다. off-by-one이 나면 distractor 중심에 막대 footprint가
짝지어지는데, 이는 지난주 flat-clearance 결함과 **정확히 같은 형태**다. 뮤테이션 5종을 전부 잡았고,
그중 하나가 `assertIn` 부분문자열 매칭을 통과하는 것을 발견해 정확한 줄 매칭 + AST 검사로 강화했다.

테스트 59개 신규, 857 → **916**. 실패 집합 불변(트레이너 호출 8건은 실행 중 학습의 duplicate 락,
error 8건은 worktree에 gitignore된 `results/`가 없어서 나는 아티팩트 — 둘 다 회귀 아님).

### Gate 0 통과 (직접 검증)

기본값 off bit-identical · decoupled+distractor 거부 · 신규 테스트 59/59. 세 조건 모두 확인했다.

### 측정을 미룬 이유

GPU를 다른 worktree(`braking_route_v3`)의 PPO가 쓰고 있다 — PID 12683, 10시간째, 9,846 epoch,
6.8/8.2 GB. 여유 1.4 GB로 128-env 평가를 겹치면 OOM이다. **A4 측정(GPU 약 30분)은 그 학습 종료 후.**

그 학습은 `NAVRL_REQUIRE_SOURCE_ROOT`와 `PYTHONPATH`가 모두 자기 worktree를 가리켜 격리돼 있음을
확인했다(8-27에 만든 import-origin 가드가 실제로 작동 중). 이번 작업은 전부 별도 worktree에서
했고 primary의 런타임 경로는 건드리지 않았다.

### 다음

학습 종료 후 A4: seed 479, distractor 0/1/3/5, 셀당 2,049 ep, FTLR 측정. 판정 규칙은
`docs/prereg_2026-09-01_distractor_envelope.md`에 동결돼 있다. `COLOR_SHORTCUT_CONFIRMED`
(FTLR ≥ 50%)는 **예상된 결과이며 실험 실패가 아니다** — 이 실험의 값어치는 개선이 아니라 결함의
정량화다.

## 2026-09-02 — safety filter 문헌조사: riskcap의 2.0 m/s 하한이 충돌의 구조적 원인

`docs/safety_filter_survey_2026-09-02.md` 작성. **조사·진단만이며 코드 변경 없음.** GPU 미사용,
신규 평가 실행 없음 — 모든 수치는 기존 receipt 재인용.

### 핵심 발견 — 세 갈래 독립 수렴

기존 `results/navrl_v2_ep24000_riskcap_seed44_screen/summary.json`에 이미 기록돼 있었으나
지금까지 해석되지 않은 두 지표를 읽었다. riskcap은 정지여유 위반율을 요청 13.69% → 실행 **9.87%**로
3.82 pp만 줄이고, **접촉 직전 실행 속도가 2.029 m/s** — 하한 2.0과 사실상 같다. 충돌은 하한에서 난다.

거버너 자신의 파라미터(brake 2.9609 실측, reaction 0.1, margin 0.45)로 풀면
**clearance < 1.33 m에서 2.0 m/s 하한은 정지를 물리적으로 불가능하게 만든다.**
`stopping_margin`은 `speed_governor.py:229`에서 계산되지만 진단 전용이고 아무것도 gate 하지 않는다.

이론적으로도 정지 장애물의 velocity obstacle은 양의 원뿔이라 `λv ∈ VO ⟺ v ∈ VO`이다. 즉
**양수 하한을 가진 magnitude-only 필터는 forward invariance를 원리적으로 가질 수 없고 충돌을 지연시킬 뿐이다.**
crash 17.62%는 튜닝 부족이 아니라 구조적 귀결이며, λ→0을 허용한 TTC mode만 6.83%를 달성했던 이유다.

### 문헌조사 진단의 정정

조사는 `cap ∝ clearance`가 접근·측면 운동을 동일 처벌해 deadlock이 났다고 보나 우리 구현에는 해당하지 않는다.
`directional_lidar_clearance`는 명령 방향 회랑 안 ray만 고르므로 이미 closing-rate 선택적이다.
실제 원인은 **거버너가 방향을 고르지 않고 정책이 고른다**는 것 — 정책이 벽을 향해 계속 명령하면 정지 상태가
지속된다. 이는 위 VO 논증의 직접 귀결이다. 명명된 현상: freezing robot problem (Trautman & Krause 2010).

### 부수 발견

- **제동 여유 3.3배**: T/W 3.26, 45° 틸트 이론 한계 9.81 m/s²인데 실측 유효 감속 2.9609 m/s².
  병목은 추력이 아니라 속도명령→자세 루프. 캡을 낮추지 않고 안전을 얻는 경로가 있다.
- **riskcap이 상수 2.0 캡을 이긴다는 증거가 없다.** fixed 2.0은 seed42에서 78.53/16.06/5.42,
  riskcap은 seed44에서 79.55/17.62/2.83 — 시드가 달라 비교 불가. 개입률 97% vs 28.74%로 완전히 다른데
  결과 차이는 노이즈 수준. riskcap 핵심 기구의 값어치가 미검증이다.
- **현 ref5in 계보는 거버너를 끄고 학습해 켜고 평가한다** (`train_navrl_v2_search.sh:115`이 off 강제,
  `eval_navrl_v2_density_speed_map.sh:45`가 riskcap). 우리 seed45 데이터는 필터와 함께 학습하면
  +3.74 pp를 더 준다고 말하는데(off 70.03 → source+riskcap 78.20 → trained+riskcap 81.94) 지금 그걸 버리고 있다.
- `near_stop_rate ≤ 5%` 사전등록 게이트는 riskcap에서 0.0%였다 — 하한 때문에 **실패할 수 없는 게이트**로
  판별력이 없었다. 향후 게이트 설계 시 주의.
- 수직(z) 명령 무규제(`navrl_task.py:4577`이 command_xy만 전달), 무반사 LiDAR ray를 free로 취급.

### 다음

계획 수립은 사용자가 fable로 진행한다. 조사 결과는 문서에 동결했고 **본 항목 시점에서 코드·설정 변경 없음.**

## 2026-09-02 — stopcap 스크린: 사전등록 → 구현 → 실행 (진행 중)

조사 문서의 진단(하한이 충돌 원인)을 검증하는 사전등록 스크린을 구축하고 실행에 들어갔다.

### 사전등록 (결과 이전 동결)

`docs/prereg_2026-09-02_speed_governor_stopcap_screen.md`. frozen ep25000
(SHA `f7022139…ad40`), **미사용 seed 49**, 205 bars, deterministic, 2,049 ep/cell, RTX 3070.
governor 파라미터는 seed42/44 스크린과 바이트 동일(brake 2.9608856678 실측값 포함) — **튜닝 없음**.

5 arms: off(Q3 필터 의존성) / fixed2p0(Q1 동일-seed 비교 최초) / riskcap(기준) /
**stopcap(신규, Q2 채택 심사)** / ttc(참조 전용, 게이트 없음).

판정 규칙 4개 동결: M1 기계 무결성(stopcap `negative_stopping_margin_executed_rate ≤ 1%`,
위반 시 IMPLEMENTATION_VOID), Q1(riskcap−fixed2p0 capture CI 부호), Q2(crash ≤ −3pp & CI<0,
timeout ≤ 5%, capture ≥ −2pp 동시 충족 시 GO), Q3(off−riskcap crash ≥ +5pp 시 FILTER_DEPENDENT —
사실 기록이지 실패 아님). `near_stop_rate` 게이트는 의도적으로 제외 — seed44에서 하한 때문에
실패 불가능했던 무판별력 게이트임이 확인됐기 때문.

### 구현

- `speed_governor.py`: `stopcap` mode 추가 — `cap = √((a·t_r)² + 2a·usable) − a·t_r`
  (DWA admissibility = a_accel=0·정지 장애물 RSS). 하한 없음(λ→0 허용), 방향 불변 원칙 유지,
  `hard_margin_m`이 `usable`을 통해 부활. fail-closed: stopcap에서 brake ≤ 0이면 ValueError.
- `tests/test_navrl_speed_governor.py`: 3개 추가(폐형식 일치·단조성·usable=0에서 cap=0,
  임의 입력 256개에서 `stopping_margin_executed ≥ 0` 구성적 보장, env 계약 fail-closed).
  **13/13 PASS.**
- `eval_navrl_v2_density_sweep.sh:331` 모드 화이트리스트에 stopcap 추가
  (train_source_receipts 동결 스냅샷은 불변).
- 신규 런처 `eval_navrl_v2_ep25000_stopcap_screen.sh`(SHA 게이트·덮어쓰기 거부·preflight,
  5셀 preflight PASS 확인) + 요약기 `tools/summarize_navrl_v2_stopcap_screen.py`
  (기존 receipt 검증 11종 승계, 단수 `verdict` 키 없음 — `verdict_m1/q1/q2/q3` 분리).

### 실행

GPU 확인: braking_route_v3 PPO(PID 12683) 종료, 3070 여유 확인 후 스크린 시작.
결과는 `results/navrl_v2_ep25000_stopcap_seed49_screen/`. 판정은 완료 후 별도 항목으로.

### 명시적 범위 밖 (사전등록 §4)

천장 ablation, 지각한계 항(t_react 실측 선행), stopcap 동반 재학습(Q2 GO 후), 방향 개입.

## 2026-09-02 — stopcap 스크린 완료: 구현 무결성 실패, 채택 금지

5개 GPU 셀은 모두 끝났고 새 실행 없이 raw JSON/receipt/log/checkpoint SHA를 요약기로
검증했다. 최초 finalize는 요약기가 canonical evaluator의 receipt schema 2를 과거 schema 1로
오인해 멈췄다. 사전등록에는 schema 1 제한이 없고 raw receipt는 전부 schema 2이므로 요약기만
수정했다. 결과 원본은 건드리지 않았다.

| arm | n | capture | crash | timeout | intervention | unsafe-after |
|---|---:|---:|---:|---:|---:|---:|
| off | 2049 | 73.16% | 25.18% | 1.66% | 0.00% | 11.06% |
| fixed2p0 | 2049 | 81.31% | 14.06% | 4.64% | 95.67% | 8.34% |
| riskcap | 2050 | 81.71% | 15.95% | 2.34% | 25.66% | 8.74% |
| stopcap | 2051 | 69.19% | 21.31% | 9.51% | 36.85% | **2.62%** |
| ttc | 2051 | 74.70% | 4.24% | 21.06% | 55.94% | 0.00% |

사전등록 판정:

- M1 `IMPLEMENTATION_VOID`: stopcap unsafe-after 2.62% > 1%.
- Q1 `MECHANISM_UNSUPPORTED`: riskcap−fixed2p0 capture +0.40pp, CI95
  [−1.98,+2.78]pp. release 기구의 이득은 입증되지 않았다.
- Q2 `NOT_JUDGED_M1_VOID`: 무결성 실패에 더해 stopcap−riskcap crash +5.36pp,
  timeout 9.51%, capture −12.52pp로 세 게이트 모두 실패했다. **stopcap 채택 및 동반 재학습 금지.**
- Q3 `FILTER_DEPENDENT`: off−riskcap crash +9.23pp. 이 ep25000 계보를 배포한다면 필터를
  제거할 수 없다.
- TTC는 crash 4.24%로 가장 낮지만 timeout 21.06%라 liveness 비용이 크며 사전등록상 참조 전용이다.

M1 해석 주의: `negative_stopping_margin_executed_rate`는 실제 기체 속도가 아니라 필터가 낸
command를 float32로 다시 대입해 `< 0`만 센 값이고, 음수의 크기는 export하지 않았다. 단위테스트는
수치오차 `−1e-5`까지 허용하므로 2.62%가 round-off일 가능성을 배제할 수 없다. 그러나 사전등록이
크기 tolerance 없이 `≤1%`를 고정했으므로 결과를 본 뒤 게이트를 바꾸지 않고 M1 VOID를 유지한다.
설령 M1을 무시해도 Q2의 crash/liveness/capture 세 게이트가 모두 실패하므로 채택 결론은 동일하다.

중요한 해석: 한 스텝의 scalar clearance에서 계산한 폐형식 command cap만으로는 이 스크린에서
안전성과 liveness를 함께 얻지 못했다. 더 이상 stopcap 식이나 파라미터를 사후 튜닝하지 않는다.
다음 후보는 (1) fixed2p0의 독립 seed 복제 또는 (2) 방향 변경이 가능한 swept-volume/CBF·predictive
filter이며, 둘 다 새 사전등록 전에는 GPU를 열지 않는다.

결과: `results/navrl_v2_ep25000_stopcap_seed49_screen/summary.{json,md}`.
## 2026-09-01 — 외관 distractor 축(D9) 구축: 자산·배치·페인팅·fail-closed 가드

detector v7의 frame precision ~99.77%는 **표적을 닮은 물체가 0개인 세계**에서 측정된 값이다.
기본 detector는 `AppearanceTargetSegmenter`(navrl_perception.py:591), 즉 1×1 conv
`3.0·R − 2.0·G − 2.0·B − 0.9` — 문자 그대로 red detector다. 렌더러는 표적만 평탄한
`[0.88, 0.08, 0.045]`로 칠하고(navrl_detector.py:466) 씬의 다른 무엇도 붉지 않으므로
"red pixel ⇒ target"은 구성상 참이다. `docs/archive/development_directions_2026-08.md:107`이
"D9 (bonus, eval-only) add a distractor axis to the envelope"로 이미 제안했으나 구현된 적이 없다.
이번 작업은 **그 실패를 측정 가능하게** 만든 것이고, detector를 고친 것이 아니다.

### 만든 것

`resources/models/environment_assets/objects/`에 정적·충돌 가능 URDF 3종.
visual 프리미티브와 collision 프리미티브가 동일하므로 LiDAR가 보고 드론이 부딪힌다.

| 파일 | 형상 | 치수 | 질량 | 의도 |
|---|---|---|---|---|
| `navrl_distractor_sphere.urdf` | sphere | r = 0.15 m | 0.5 kg | `camera_target_radius`(0.15)와 **동일** — 크기-거리 일관성으로 분리 불가 |
| `navrl_distractor_box.urdf` | box | 0.30³ m | 1.0 kg | 표적 스케일(0.28×0.28×0.12), 다른 종횡비 |
| `navrl_distractor_pole.urdf` | cylinder | r = 0.06, h = 1.60 m | 1.5 kg | 더 높고 더 가늚 |

관성은 각 프리미티브의 해석해다(구 2/5mr², 정육면체 m(a²+b²)/12, 실린더 m(3r²+h²)/12 · mr²/2).

### 노브 (기본 OFF는 절대 조건)

- `NAVRL_DISTRACTOR_COUNT` (기본 **0**) — env당 총 distractor 수.
- `NAVRL_DISTRACTOR_SHAPES` (기본 `"sphere,box,pole"`) — 형상 배합. 적힌 순서로 round-robin 분배.
  알 수 없는 형상은 `ValueError`로 fail-closed.

count=0이면 세 param 클래스 모두 `num_assets == 0`이고, `AssetLoader.select_and_order_assets`의
`if num_assets > 0` 가드가 폴더 listing·RNG 추출 이전에 해당 asset type을 건너뛴다 → 자산 목록,
정렬 순서, 배치 스트림이 모두 historical과 동일하다. 렌더러도 버퍼를 할당하지 않고 커널을
launch하지 않는다.

### 배치 — 막대와 같은 footprint_clearance 경로

distractor는 `keep_in_env = True`로 **표적 바로 뒤·막대 앞**에 놓인다
(`[target?] [distractors...] [bars...]`). 막대 뒤에 두면 밀도 커리큘럼이 build-time 상한보다 낮을 때
AssetManager가 `num_obstacles_in_env` 밖의 자산을 -1000으로 주차해버려 distractor가 사라진다.
`navrl_bars_env.py`의 `asset_type_to_dict_map`에서 distractor를 `physical_target`보다 **먼저**
선언한 것은 AssetLoader가 keep_in_env 자산을 `appendleft`하기 때문이다 — 마지막에 적재된
keep_in_env 자산이 index 0이 되고, index 0은 표적이어야 한다(`obstacle_position[:, 0]`).
`navrl_task.py`의 `_bar_offset`을 `(1 if physical else 0) + num_distractors`로 넓혀
모든 막대 slice가 계속 막대만 가리키게 했다.

`asset_loader.py`의 collision half-extent 추출이 box만 이해했으므로 sphere/cylinder를 추가했다
(`_urdf_collision_half_extents`). box 조회는 기존과 동일하게 전체 트리에서 **먼저** 수행되므로
기존 자산의 수치는 한 개도 바뀌지 않는다. 파싱 실패는 여전히 `[0,0,0]` → 배치기가 명시적으로 거부.

### 렌더러 — 같은 색으로 칠하고, 정체성이 깨지면 raise

`_render_distractor_camera_kernel`(navrl_detector.py:134)이 카메라 해상도에서 첫 씬 히트의
per-vertex segmentation id(warp_env_manager가 velocity 채널에 심는 값)를 읽어
`DISTRACTOR_SEMANTIC_ID = 51`인 픽셀만 마스크한다. 첫 히트만 쓰므로 가림은 자동으로 옳다.
페인팅은 표적 페인트 **직전**에 같은 per-env `target_color`와 자기 자신의 정확한 카메라-해상도
depth로 이뤄진다 — 최악의 경우를 먼저 재려는 의도적 선택이다.

**핵심 가드**: `_assert_detect_decoupling_is_equivalent`(navrl_detector.py:614)에 기존 appearance
offender 목록 **앞에** 전용 raise를 넣었다. decoupling은 "고해상도 RGB 렌더 + 분할"을
"고해상도 **표적** 마스크 읽기"로 치환하는데, 이는 렌더러가 칠하는 물체가 표적뿐일 때만 항등이다.
distractor를 같은 색으로 칠하면 perception의 segmenter가 detect-해상도 표적 ray-cast가 만든 적 없는
픽셀에서 발화하고, 둘은 **조용히** 어긋난다. 그래서 `NAVRL_DISTRACTOR_COUNT > 0`이면서 detect
해상도가 카메라 해상도와 다르면 즉시 raise한다. 측정은 카메라-해상도 경로에서 한다.

### "칠해짐 ⇒ 표적"을 가정하는 다른 지점 (기록)

- **obstacle map carve-out** (`_fuse_static_and_extract_obstacles`, `_reconstruct_target_pixels`):
  bearing+range 일치만 쓰고 semantic id를 보지 않는다. distractor 오검출은 실제 고체 장애물을
  LiDAR scan과 융합 depth에서 지워버릴 수 있다 — 이는 detector 오차의 **정당한 전파**이며
  측정 대상이지 오염이 아니다. 손대지 않았다.
- **LiDAR 연관** (`_associate_lidar_target`): 순수 기하. 위와 동일 판단.
- **profiling head** (`_record_detector_profile`): 두 head가 같은 프레임을 채점하는 **쌍대 비교**라
  distractor가 있어도 비교는 유효하다. 단 `ref_*` 필드는 ground truth가 아니다.
- **미처리(범위 밖, 명시 flag)**: 드론 spawn clearance(navrl_task.py:1912), 정적 goal
  배치(:4102), target route planner(:5858), recovery clearance(:6058), bar-contact
  probe(:3081, :3127)는 모두 `[_bar_offset : _bar_offset + n_bars_active]`만 읽으므로
  **distractor를 자유공간으로 취급**한다. distractor 배치 자체는 막대·서로와 0.45 m surface
  clearance를 지키지만, 스폰/목표/경로가 distractor를 통과하거나 그 안에 놓일 수 있다.
  eval에서 distractor를 켜기 전에 이 7개 slice를 처리해야 한다.

### 검증

- `python -m unittest discover -s tests`: **857 → 898** (신규 `tests/test_navrl_distractors.py` 41개).
  실패 집합은 분기점 `b5850a2`의 기존 16건(failures 8 / errors 8, skipped 2)과 **완전히 동일**하다.
  즉 신규 41개 전부 PASS, 기존 회귀 0건.
- GPU 측정은 하지 않았다. Warp distractor 커널이 페인트가 기대하는 값을 쓰는지, distractor가 있는
  씬의 end-to-end 픽셀 거동은 GPU에서 별도 확인이 필요하다.

다음 단계는 카메라-해상도 경로에서 `NAVRL_DISTRACTOR_COUNT`를 올려가며 detector v7의 frame
precision이 어떻게 무너지는지 재는 것이다. `_detect_rgbd`가 연결요소 분리 없이 모든 양성 픽셀을
하나의 centroid로 뭉개므로(navrl_perception.py:1428, :1480), 두 붉은 blob은 그 사이 빈 공간의
centroid와 어느 쪽에도 속하지 않는 평균 depth를 만든다 — 그것이 다음 측정의 1차 가설이다.

## 2026-09-01 — distractor를 고체로 취급: spawn clearance와 target route planner 2곳만 확장

앞 항목이 flag한 7개 slice 중 **사전등록 측정을 직접 오염시키는 2곳**만 고쳤다.
나머지 5곳은 preregistration limitation으로 남긴다(아래 감사 결과 참조).

### 인덱스 산술

에셋 축 layout은 `[target?] [distractors...] [bars...]`이고
`_bar_offset = (1 if physical else 0) + num_distractors`이다. 따라서 distractor 블록은
`_bar_offset` **직전**의 `num_distractors`행이다. 새 앵커를 하나 도입했다
(`navrl_task.py:859`):

```
self._solid_obstacle_offset = self._bar_offset - self._num_distractors
solid slice = [_solid_obstacle_offset : _bar_offset + n_bars_active]
```

이 slice는 연속이며 `[distractors...][active bars...]`만 담는다 — index 0의 target actor도,
active window 밖의 parked bar도 포함하지 않는다. `NAVRL_DISTRACTOR_COUNT` 미설정이면
`_num_distractors == 0`이므로 `_solid_obstacle_offset == _bar_offset`이고 slice는 기존과 동일하다.

layout은 추정이 아니라 확인했다. `env_manager.py:238-246`이 `asset_collision_half_extents`를
actor를 만드는 **같은 loop iteration**에서 vstack한 뒤 `[num_envs, -1, 3]`으로 view하고,
`IGE_env_manager.py:476`의 `obstacle_position`은 `env_asset_state_tensor[:, :, 0:3]`으로 같은
에셋 축이다. 즉 두 배열의 행 j는 같은 에셋이다. 순서는 `navrl_bars_env.py:131-147`의
`keep_in_env` 선언 순서와 `asset_loader.select_and_order_assets`의 `appendleft`가 정한다.

### 변경 2곳

| 위치 | 함수 | 변경 |
|---|---|---|
| `navrl_task.py:1929,1935` | `_randomize_general_drone_spawn` | 중심·XY half-extent 두 slice를 solid slice로 확장. `_spawn_footprint_clearance_accepted`의 per-obstacle circumradius 규칙은 그대로 — distractor가 자기 크기로 inflate된다 |
| `navrl_task.py:5890,5893` | `_plan_target_routes` | `plan_idx`에 넘기는 중심·half-extent를 solid slice로 확장. `plan_idx`/`RoutePlanner.plan`은 장애물 개수에 대해 generic(`reshape(-1,2)` + 두 배열 shape 일치 요구)이므로 계약 변경이 아니라 장애물 추가다 |

`_bar_offset` 자체와 bar 전용 slice의 의미는 건드리지 않았다. detector·segmenter·
`robot_config/**`·`resources/robots/**`도 무변경이다.

### default-off 동일성 — 주장이 아니라 측정

`tests/test_navrl_distractors.py`에 AST로 메서드를 lift하면서 `self._solid_obstacle_offset`을
`self._bar_offset`으로 되돌린 **변경 전 사본**을 만들고(`_lift_task_method(historical=True)`),
같은 입력·같은 `torch.manual_seed`로 실제 메서드와 나란히 돌려 텐서를 `torch.equal`로 비교했다.
`bar_offset` 0(legacy)/1(physical) 양쪽에서 spawn의 `robot_position/orientation/linvel/angvel`,
route planner가 `plan_idx`로 넘긴 중심·half-extent 모두 bit-identical이다. rename이 no-op이면
헬퍼가 raise하므로 비교가 공허해질 수 없다.

### 신규 테스트 18개 (41 → 59)

- `SolidObstacleOffsetArithmetic` — 산술 pin(**exact-line**; `+ 1` off-by-one이 `assertIn`을
  통과하는 걸 발견해 강화했다), 대입이 단 1회임을 AST로 확인, 확장된 곳이 정확히 2곳이고
  나머지 5곳은 bars-only로 남아 있음.
- `SolidObstacleSliceAlignment` — 행 k에 자기 인덱스를 tag로 심은 합성 월드로, 중심 배열 행 j와
  half-extent 배열 행 j가 **distractor→bar 경계를 넘어서도** 같은 에셋임을 확인. 절대 앵커
  (첫 행 == `_solid_obstacle_offset`, 마지막 행 == `_bar_offset + n_bars_active - 1`)를 함께 걸어
  두 slice가 같이 밀리는 경우도 잡는다. legacy(physical target 없음) 계보도 포함.
- `DefaultOffIsBitIdentical` — 위의 historical 비교 4건.
- `SpawnTreatsDistractorsAsSolid` — 실제 URDF footprint 3종(sphere/box XY 0.15, pole XY 0.06)
  24개 + 막대 16개가 있는 24 m 아레나에서 256 env spawn. 모든 spawn이 모든 장애물의
  **정확한 직사각형 표면**을 0.649802 m 이상 확보. 변경 전 코드로 같은 seed를 돌리면 distractor
  안쪽에 spawn이 생긴다(guard the guard). 수용 경계가 shape별 `|half| + margin`임을 직접 확인 —
  sphere 반경을 pole에 쓰면 거부, pole 반경을 sphere에 쓰면 수용되는 지점을 명시했다.
- `RouteTreatsDistractorsAsSolid` — 실제 `DeterministicAStarRoutePlanner`로 계획. 변경 전에는
  planner가 장애물을 **0개** 받아 start→goal 직선 2-waypoint를 반환하고 그 직선은 distractor를
  관통한다(`segment_is_safe` False). 변경 후에는 우회 경로가 나오고 모든 구간이 safe다. 3종 모두.

**mutation test 5건 전부 검출됨**: 두 slice 동시 되돌림, spawn half-extent만 되돌림(정렬 붕괴),
route half-extent 1행 shift, offset 정의 off-by-one, 그리고 no-op rewrite.

### 남긴 5곳 — crash가 아니라 modelling gap임을 확인

정적 goal 배치(`:4122/:4125`), recovery clearance(`:6091/:6094`),
bar-contact probe(`:3104`, `:3150`), `_target_spawn_center_clearance`(`:5943`),
그리고 `:6322/:6327`·`:6591`·`:6633`은 모두 중심과 half-extent를 **같은 offset**에서 읽으므로
shape 불일치가 발생할 수 없다. `bar_probe.associate_surface_tokens_to_bars`도 `B >= 1`만 요구하며
token 수와 bar 수의 일치를 요구하지 않는다. 따라서 outright crash는 없고 순수한 modelling gap이다.
사전등록 한계로 기록한다.

### 검증

- `python -m unittest discover -s tests`: **898 → 916**(신규 18). 실패 집합은
  failures 8 / errors 8 / skipped 2로 **변경 전과 완전히 동일**(16건 이름 단위 diff 0).
  이 실패들은 학습 중복 실행 lock(`refusing duplicate NavRL training; active PID(s): 12683`)과
  없는 run 폴더·receipt를 읽는 기존 건이며 이번 변경과 무관하다. baseline은 내 편집을 되돌린
  사본으로 실제 재측정했다(Ran 898, 동일 16건).
- GPU 측정은 없다.

다음 단계는 앞 항목대로 카메라-해상도 경로에서 `NAVRL_DISTRACTOR_COUNT`를 올려가며 detector v7의
frame precision 붕괴를 재는 것이다.

## 2026-09-02 — distractor envelope 측정 런처와 FTLR 계측을 구현했다 (GPU 미실행)

`docs/prereg_2026-09-01_distractor_envelope.md`(동결)의 측정 장치를 만들었다. 아직 아무것도
측정하지 않았다 — GPU는 다른 worktree의 PPO run이 쓰고 있다.

### FTLR 분류를 어디에 두었나

`navrl_task._record_distractor_lock_frame`. 검출기가 낸 3D 측정 위치와 GT 표적·distractor 중심이
동시에 존재하는 유일한 지점이며, GT를 metric에만 쓰는 기존 소비자(first_acquisition telemetry,
OOB exit forensics)가 이미 사는 곳이다. `navrl_perception.observe`의 diagnostics에
`camera_measurement_world`(= tracker에 넣는 관측, 필터 이전)와 `camera_confidence`를 노출했다 —
둘 다 이미 계산된 텐서라 참조만 추가한다. 가시 판정은 `camera_visible`(융합 아님): LiDAR가 잡고
있는 프레임에는 분류할 카메라 측정이 없다.

- 분류: `|meas − target| ≤ 0.5` → TARGET, 아니고 `|meas − 최근접 distractor| ≤ 0.5` → DISTRACTOR,
  둘 다 아니면 GHOST. 사전등록 표 순서대로 TARGET 우선이며, 양쪽 반경에 동시에 드는
  `ambiguous` 프레임 수를 따로 세어 내보낸다(우선순위가 숫자를 바꿨는지 독자가 볼 수 있게).
- 누산은 device 위 int64/float64 총계 2개뿐이고 export 때 한 번만 `.tolist()` 한다 —
  step마다 `.item()`으로 host sync를 걸어 재는 대상의 타이밍을 바꾸지 않는다.

### 기본값에서 진짜 no-op인가

`self._distractor_metric_enabled = bool(self._bulk_eval_mode and self._num_distractors > 0)`.
파생값이며 새 env-var가 아니다. False면 누산기가 **할당되지 않고** recorder가 **호출되지 않으며**
export 블록도 없다. `_num_distractors`는 실제로 build된 env config에서 읽는다(작업이 knob을 직접
읽지 않는다 — 장면과 계측이 어긋날 수 없다). N=0 회귀 셀이 손대지 않은 계보를 재는 것이 Gate 0.1의
요구사항이므로, 그 대가로 **N=0 셀에는 FTLR도 count/confidence 평균도 없다**(사전등록 §8의
"셀당 FTLR"을 문자 그대로는 만족하지 못한다). count/confidence의 N 의존성은 N=1·3·5로 읽는다.

### export guard

`_validate_distractor_lock_export` — `_validate_obs_dump_export` 스타일의 순수 함수(torch·self
없음). 핵심은 **분할 검사**: `visible_frames`는 검출기 가시 마스크에서, 세 범주는 별도로 만든 세
마스크에서 누산되므로, 이중 계수나 누락이 있으면 두 총계가 어긋나 export가 죽는다. 그 외 음수,
`visible > total`, 프레임 0, `ambiguous > target_lock`, 반경 불일치를 잡는다. 7개 음성 케이스를
테스트로 확인했다.

### N=0 회귀 허용오차

**±3.75 pp** (`N0_REGRESSION_TOLERANCE_PP`). 계보 참조는 sensor-fidelity `baseline` arm
(seed 421, capture/crash/timeout **70.52/19.81/9.66%**, sha256 `57d0bbef819ad0f7…`)이며 seed가
다른 독립 표본이므로 동치 비교가 불가능하다. n1=n2=2049, 최악 p=0.5에서 차이의 SE는
`sqrt(0.25/2049+0.25/2049)=1.5620 pp`, outcome 3개에 대한 Bonferroni z(0.05/3)=2.39398 →
3.739 pp를 올림했다. 오탐 VOID는 4셀분 GPU를 버리는 반면 이 게이트가 잡아야 할 실제 회귀는
크다(flat spawn-clearance 결함이 27.45 pp였다). never-acquired는 함께 보고하되 게이트하지 않는다.

### 셀별 env 차이 (실측)

`NAVRL_DISTRACTOR_COUNT: {n0:'0', n1:'1', n3:'3', n5:'5'}` — 네 환경의 **모든 쌍**을 비교해 실제
대칭차가 이것과 `NAVRL_V2_RESULT_DIR`뿐임을 확인한다. 실행 후에는 결과 문서의 `condition` 사전을
셀 간 대칭차로 비교해 `distractor_count`만 움직였음을 확인하고, evaluator contract는 전 키가
동일해야 한다(그 문서에는 distractor 필드가 없다).

### Gate 0을 런처가 강제한다

- 0.1/0.2는 `tests/test_navrl_distractors.py`의 `DefaultOffIsUnchanged`,
  `DefaultOffIsBitIdentical`, `FailsClosedOnDistractorsPlusDecoupling`를 런처가 subprocess로
  돌리고(테스트 모듈 sha256을 함께 기록) + 계측 게이팅·거부문·전 셀 카메라 해상도 경로 정적
  검사를 더한다. 실패하면 셀을 만들지 않고 `FAIL_CLOSED_IMPLEMENTATION` 요약을 낸다.
- 0.3은 위 허용오차로 판정한다.
- 카메라 해상도 경로는 런타임 거부에 기대지 않고 `evaluation_env()`가 전 셀에서
  `DETECT == CAMERA`를 assert한다 — N=0 셀은 그 거부를 그냥 통과해 버리기 때문이다.

### 검증

- `preflight` 실행(CPU만, GPU 점유 6900→6895 MiB 무변화): Gate 0.1 PASS(10 tests),
  0.2 PASS(5 tests), **네 셀 모두 evaluator preflight를 force 없이 통과**. 마지막에 dirty
  runtime으로 정상 FAIL(내 런타임 편집이 미커밋).
- `python -m unittest discover -s tests`: **916 → 933**(신규 17). failures 8 / errors 8 /
  skipped 2로 실패 집합은 **이름 단위까지 동일**. 학습 중복 lock(PID 12683)과 이 worktree에 없는
  gitignored `results/` 건이다.
- `test_navrl_distractors.SolidObstacleOffsetArithmetic.test_both_widened_sites_...`를 갱신했다.
  telemetry가 `[_solid_obstacle_offset : _bar_offset]`(distractor 전용, 막대 미포함)을 읽는 세
  번째 소비자라서다. 넓힌 슬라이스(4회)와 distractor 전용 슬라이스(1회, recorder 안)를 구분해
  각각 고정했다 — 후자가 실수로 막대까지 읽으면 검출기 측정을 막대 중심과 비교하게 된다.
- GPU 측정은 없다. 판정도 없다.

다음 단계는 GPU가 비는 대로 `evaluate n0 → n1 → n3 → n5` 후 `finalize`다.

## 2026-09-02 — distractor envelope를 2×4 요인설계로 확장했다 (검출기 축 추가, GPU 미실행)

앞 항목의 런처는 기본 검출기만 쟀다. 사전등록 §3이 "현행 기본값과 학습형 v7 **둘 다**"를 명시하므로
검출기를 **두 번째 요인**으로 올렸다. 기본값만 재는 것은 5-파라미터 색 규칙이 색 구별에 실패하는
것을 재는 것이라 거의 항진명제다. 열린 질문은 **학습된 v7이 색 shortcut을 벗어났는가**이고,
0.99766 frame precision 주장을 지고 있는 것도 v7이다.

### 셀 격자

`검출기 {default, v7} × distractor {0,1,3,5}` = **8 셀**
(`default_n0`…`default_n5`, `v7_n0`…`v7_n5`). 손으로 나열하지 않고 두 요인에서 유도한 뒤
완전 요인설계인지(8개, 중복 없음) 즉시 assert한다.

### v7 아티팩트 — 무엇을 고정했나

- `artifacts/navrl_target_detector_v7_confirmatory.pth`
- sha256 `85c7974bcd85c627170c5bd63030144d1c5dc2a11e5d64829cad38f615c5d5d7`
- **동작점 threshold 0.700**

`artifacts/`에는 검출기 체크포인트가 7개 있으므로 "v7 파일"은 이름이 아니라 **v7 게이트가 채점한
바이트**로 정의해야 한다. 런처는 `results/navrl_detector_offline_gate_v7_confirmatory/summary.json`의
`artifact_sha256`·`selected_threshold`·`gate_passed`와 교차검증한다(실측: frame precision
0.99765625 @ thr 0.7 — 게이트 요약과 일치).

**동작점이 0.55가 아니라 0.700인 이유**: 0.99766은
`tools/train_navrl_target_detector_v2.py`가 held-out test를 `selected_threshold`에서 채점한 값이다.
0.55에서 재면 그 주장이 속한 동작점이 아닌 다른 동작점을 재게 된다. 기존 유일한 v7 실행
(`results/navrl_detector_domain_shift_v7/`)은 205막대·thr **0.55**의 오프라인 프레임 스크리닝이라
비교 대상이 아니다. 따라서 **검출기 = 아티팩트 + 동작점**을 하나의 요인 수준으로 묶었다.

### 좁은 override (담요식 force 아님)

동결 정책은 thr 0.55에서 학습됐으므로 evaluator의 v2 provenance gate가 v7 셀에서 반드시 한 필드를
문제 삼는다. `NAVRL_V2_FORCE`(전 필드 무력화) 대신 목적 전용
`NAVRL_V2_ALLOW_DETECTOR_THRESHOLD_MISMATCH`를 쓴다 — sensor-fidelity가 만든 좁은 override 패턴이며
담요식보다 **더 엄격하다**. force 없는 실행이 정확히
`cfg_detector_threshold: checkpoint=0.55 expected=0.7` **한 줄로만** 거부되는 것을 실행 시점에
증명한 뒤에야 적용하고, override 실행에서 evaluator가 **그 필드를 허용했다고 announce한 것**까지
확인한다. 두 줄이거나 다른 필드면 중단한다.

**실측으로 버그 하나를 잡았다.** evaluator는 허용한 필드를 거부 라인과 **같은 모양**으로 출력한다
(`[eval_v2] ALLOWED mismatch: ... checkpoint=... expected=...`). `checkpoint=`/`expected=`만 보고
거르던 파서가 override의 성공 announce를 잔여 거부로 읽어 v7 preflight를 실패시켰다. 정반대 사실이라
`mismatch_lines`(거부)와 `allowed_mismatch_lines`(허용)로 분리했다.

### 두 방향 단일축 검증

한 번에 뭉뚱그리면 검출기를 따라 움직인 엉뚱한 변수가 "검출기 축의 일부"로 변명될 수 있으므로
**따로** 검사한다.

| 고정 | 허용된 차이 | 검사 |
|---|---|---|
| 검출기 | `NAVRL_DISTRACTOR_COUNT` | 각 검출기 4환경의 모든 쌍 |
| distractor 수 | `NAVRL_DETECTOR_CHECKPOINT`·`NAVRL_DETECTOR_THRESHOLD`·`NAVRL_V2_ALLOW_DETECTOR_THRESHOLD_MISMATCH` | 각 N에서 2환경 |

실행 후에는 결과 문서로 같은 두 방향을 다시 본다: 검출기 안에서는 `condition.distractor_count`만,
N 안에서는 contract의 `detector_threshold`/`detector_checkpoint_sha256`만 움직여야 한다. 후자는
`navrl_perception`이 로드한 바이트에서 재도출해 raise하는 값이라 "요청한 경로"가 아니라
"실제 로드된 가중치"에 대한 진술이다.

### 판정은 검출기마다 따로

Gate F는 각 검출기의 N=5 셀에서 내려 **판정이 2개**다. `summary.json`에는 `verdicts`(복수)만 있고
단수 `verdict` 키는 **없다** — 통합 판정으로 오독할 여지를 키 이름 수준에서 없앴다. 각
`verdict_basis`는 `applies_only_to`를 달고 있고, `summary.md`는 두 판정이 서로에 대한 근거가
아님을 명시한다.

### Gate 0.3 범위

`default_n0`에만 적용한다(±3.75 pp, 계보 = sensor-fidelity baseline seed 421).
**`v7_n0`에는 계보 기준점이 없다** — 이 체크포인트의 기존 70막대 항법 셀은 전부 내장 segmenter였고
유일한 v7 실행은 조건·동작점이 다른 오프라인 스크리닝이다. 따라서 기술적(descriptive) 셀로 두고
v7 자신의 FTLR 추이 기준으로만 쓰며 **아무것도 게이트하지 않는다**. v7 셀의 outcome은 계보와 비교할
수 없다: 동결 정책이 학습한 적 없는 검출기로 날고 있으므로 궤적 자체가 다르다.

### 비용 추정 (GPU 확보 전 사전 통지)

기존 영수증 기준 2,049 에피소드 1셀 wall-clock: **카메라 해상도 경로 5.11분**
(`sensor_fidelity/cells/baseline`, 본 실험과 동일한 센서 조건), 참고로 1920×1200 detect는 10.77분.
distractor 렌더는 카메라 해상도 Warp 커널 1회 추가(+수%), FTLR 계측은 per-step host sync 없음(무시).
v7은 1×1 conv가 아니라 spatial CNN이라 step time이 늘어난다.

| | 셀 | 셀당 | 소계 |
|---|---:|---:|---:|
| default | 4 | ~5.1–5.5분 | ~21분 |
| v7 | 4 | ~6–7분 | ~26분 |
| **합계** | **8** | | **~50분** |

**보수적 상한 ~1시간 20분**(v7이 예상의 2배로 느릴 경우). 요청받은 ~1시간 예산 안이다.
VRAM 추가분은 distractor mask/depth 128×90×160×8 B ≈ 15 MB로 무시할 수준이지만, 평가는 학습이
점유한 6.9 GB와 **동시 실행 불가**다(기존 평가 셀도 단독 실행이었다).

### 검증

- `preflight`(CPU만, GPU 6902→6906 MiB 무변화, PID 12683 무영향): **8셀 전부 통과**.
  default 4셀은 force 없이 PASS, v7 4셀은 좁은 override를 실행 시점에 검증한 뒤 PASS.
  Gate 0.1 PASS(10 tests), 0.2 PASS(5 tests), v7 게이트 교차검증 통과. 마지막에 dirty runtime으로
  정상 FAIL(런타임 편집 미커밋).
- `python -m unittest discover -s tests`: **916 → 938**(신규 22). failures 8 / errors 8 /
  skipped 2로 실패 집합은 **이름 단위까지 동일**.
- GPU 측정은 없다. 판정도 없다.

다음 단계는 GPU가 비는 대로 `evaluate` 8셀 후 `finalize`다.

## 2026-09-02 — L6(검출기 간 FTLR 비교 금지)을 코드로 강제했다

사전등록 §3-c가 추가됐다. 앞 항목에서 나는 "동결 정책이 v7을 학습한 적 없는 검출기로 날린다"를
**주석에만** 적었다. 결과는 그보다 무겁다: 궤적이 다르면 프레임이 다르고, 프레임이 다르면
시야 기하 분포(거리·베어링·가림, 특히 **표적과 distractor가 동시에 보이는 빈도**)가 다르다.
FTLR은 그 분포 **위에서** 정의되므로 `FTLR_v7 − FTLR_default`는 검출기 강건성과 궤적 분포를
뒤섞은 값이고 이 셀들로는 분리할 수 없다. 각 검출기의 FTLR은 그 검출기가 실제로 만든 프레임
위에서 계산되므로 **검출기 안에서 N에 따른 비교는 그대로 유효**하다.

- `LIMITATIONS`에 **L6** 추가(L1–L5와 같은 한국어 서술). outcome 3종에도 적용됨을 명시했다 —
  v7 셀 값은 계보와도, default 셀과도 비교하지 않는다.
- `summary.json`에 `comparability` 필드(`between_detectors: false`,
  `cross_detector_difference_computed: false`)를 넣었다.
- `summary.md`는 **두 줄짜리 판정표 바로 밑**에 인용 블록으로 경고를 놓는다. 한계 절은
  독자의 눈이 닿는 곳이 아니다.
- 교차 검출기 차이는 **어디에도 계산하지 않는다.** 원래도 없었음을 확인했고(유일한 뺄셈은
  Gate 0.3의 계보 회귀로, 검출기 안이며 FTLR이 아니다), 앞으로도 못 생기게 테스트를 걸었다.

### 테스트가 실제로 잡는지 확인

이름 기반 검사(published key에 delta/difference/gap 류 토큰 금지)와 **AST 검사**(다중 셀 FTLR
컨테이너 — `ftlr_by_cell`/`measurements`/`verdict_basis`/`cells_payload` — 를 건드리는 뺄셈 금지,
그리고 `build_summary`/`write_summary` 안에서는 FTLR 뺄셈 자체 금지) 두 겹이다.
`"ftlr_v7_minus_default_pp": 100.0 * (ftlr_by_cell["v7_n5"] - ftlr_by_cell["default_n5"])`를
일부러 주입해 테스트가 **실패하는 것을 확인**한 뒤 되돌렸다. `verify_lock_block`의 셀 내부
자기일관성 검사(같은 셀의 재계산 FTLR vs 내보낸 값)는 걸리지 않는다 — 다중 셀 컨테이너를
건드리지 않기 때문이며, 걸렸다면 그 검사는 고쳐지는 대신 삭제됐을 것이다.
이름 검사는 `preregistration`에 `ratio`가 들어 있어 부분문자열 매칭이 오탐을 냈다 — 밑줄 토큰
단위 비교로 바꿨다.

### v7 forward 비용 — CPU 전용 상한 (GPU 미사용)

앞 항목의 "+10–40%"는 CNN 크기를 추측한 값이었다. 실제로 재고 세었다.

- 아키텍처 `SpatialTargetSegmenterWide/cnn9x9x24-RGBD`: `Conv(4→24,3×3)` → `Conv(24→24,3×3,d=2)`
  → `Conv(24→24,3×3)` → `Conv(24→1,1×1)`, **11,329 파라미터**(부트스트랩은 5개).
- CPU forward(128×90×160, 4스레드): 부트스트랩 15.8 ms, v7 248 ms → **15.8배**.
  다만 이 비율은 **CPU 아티팩트**다. 24채널 3×3 스택은 GPU가 잘하고 4스레드 CPU가 못하는
  워크로드이며, 1×1 conv는 양쪽 다 메모리 바운드다.
- 기계적 상한(스레딩 무관): **20.75 GMAC = 41.5 GFLOP/step**(부트스트랩 0.007 GMAC, 2,814배).
  RTX 3070 fp32 peak ~20.3 TFLOP/s, 이 shape의 현실적 효율 15–35% → **6–14 ms/step**.
  baseline 셀의 step time은 306 s / 대략 4,000–6,400 sim step ≈ **50–80 ms**이므로 **+10–30%**.

수정 추정: default 4셀 ~21분, v7 4셀 ~22–39분, **합계 ~45–60분**. 상한 ~1시간 20분은 유지하되
**여유롭지 않다** — GPU가 이 shape에서 유효 1 TFLOP/s밖에 못 내면 41 ms/step이 되어 step time이
거의 두 배가 되고 정확히 상한에 닿는다.

### verify_detector_artifacts()는 항진명제가 아니다

파일 바이트의 digest를 **모듈 상수**(`DETECTORS`의 하드코딩 리터럴)와 비교하고, **별도로**
게이트 요약의 `artifact_sha256`을 같은 상수와 비교한다. 파일을 자기 자신과 비교하는 지점은 없다.
실증: v7 경로에 v6 체크포인트를 끼워 넣으면 첫 비교에서 잡히고, 게이트 요약의 sha를 위조하면
둘째 비교에서 잡힌다. 둘 다 확인했다.

### 검증

- `python -m unittest discover -s tests`: **916 → 941**(신규 25). failures 8 / errors 8 /
  skipped 2로 실패 집합 **이름 단위까지 동일**.
- GPU 실행 없음(위 timing은 CPU 전용). PID 12683 무영향.

## 2026-09-02 — distractor envelope (seed 479) 1650 Ti 측정 완료: default·v7 둘 다 COLOR_SHORTCUT_CONFIRMED

`tools/run_navrl_distractor_envelope.py` preflight→evaluate→finalize→verify를 **1650 Ti(평가 공장)**에서
완주. 동결 정책 ref5in D1 ep1900(`197ea269…`), seed 479, 셀당 2049 에피소드, 카메라 해상도 160×90,
70막대. 프로파일 = GPU4GB=1(64 env · `base_sim_4gb` · `base_sim_4gb_dt0.01_buffers`).

**결과 (2×4 요인, 1차지표 FTLR — 검출기가 무엇을 표적이라 락온하는가):**

| 검출기 | N=1 | N=3 | **N=5 FTLR** | 판정(N=5) |
|---|---|---|---|---|
| `default` (thr 0.55) | 52.7% | 79.7% | **88.53%** | `COLOR_SHORTCUT_CONFIRMED` |
| `v7` (thr 0.70) | 60.7% | 83.1% | **90.27%** | `COLOR_SHORTCUT_CONFIRMED` |

- N=0은 회귀 셀(FTLR 미정의). §3-c대로 **`FTLR_v7 − FTLR_default`는 계산·게재하지 않음.**
- distractor↑ → FTLR 단조 증가, target_lock 급감(default 0.473→0.115), capture 하락(0.726→0.132).
- **판정 검출기별 2개, 둘 다 COLOR_SHORTCUT_CONFIRMED** (FTLR ≥ 50%) — 사전등록이 예측한 결과.
  학습형 v7도 색 지름길 미탈출(v7 FTLR이 오히려 높으나 §3-c로 직접 비교 안 함).

**게이트:** 0.1 default-off bit-identity PASS · 0.2 decoupling refusal PASS · **0.3 N=0 계보 회귀 PASS**
(`default_n0` vs 계보 seed421, timeout 차 +0.34pp, ±3.75pp band 이내).

**반증:** "1650 Ti 프로파일(64env·base_sim_4gb)이라 Gate 0.3이 머신-프로파일 불일치로 실패할 것"이라는
사전 예측을 **기각** — N=0 outcome이 3070 계보(128env·base_sim) ±3.75pp 안에 들어와 실제 PASS.
사전등록 §3-d(머신 프로파일 편차 서술적 강등)는 **불필요**했음. 이 머신 측정이 예상보다 더 신뢰됨.

**경로:** `results/navrl_detector_distractor_envelope_seed479/summary.{json,md}` +
`cells/*/70bars.json`. 계보 참조 `results/navrl_ref5in_sensor_fidelity_seed421/cells/baseline/70bars.json`.

**머신 이식 편차(기록·정리됨):** 1650 Ti 실행 위해 `tools/`를 임시 편집했다 — (a) canonical python
경로 `/home/fair`→`/home/joshuali` 2곳, (b) `canonical_env` GPU4GB `0`→`1`(프로파일 셀렉터). 이 셋은
**머신 로컬이라 커밋 전 원복**(3070은 /home/fair·GPU4GB=0). (c) `condition_differences`에서 랜덤
`evaluation_nonce` 제외 — **사전존재 버그 수정**(랜덤 토큰을 조작축 차이로 오판해 모든 머신에서
finalize가 실패하던 게이트; `evaluation_env_diff`가 `NAVRL_V2_RESULT_DIR`를 제외하는 것과 동일 패턴).
이 버그 수정만 커밋한다. **측정 로직·FTLR 정의·셀 조건·seed·에피소드 수는 무변경.**

**다음:** 원하면 3070에서 canonical 128env·base_sim 프로파일로 재확인(옵션 ②) — 단 Gate 0.3이 이미
1650 Ti에서 통과했으므로 우선순위 낮음. PID 12683 학습 무영향.

## 2026-09-02 — 병합 노트: distractor envelope를 main에 통합, 3070에서 재검증

`codex/distractor-envelope`(`09356c2`)를 main에 병합했다. WORKLOG는 양쪽이 파일 끝에 **추가만**
했으므로 손실 없이 둘 다 보존했다. 두 갈래(1650 Ti의 distractor 측정과 3070의 safety-filter 작업)가
서로 다른 기계에서 동시 진행돼 날짜가 교차하므로 **갈래별로 묶여 있고 엄밀한 시간순이 아니다.**

### 3070 재검증: PASS

```
[distractor] VERIFY PASS | {'default': 'COLOR_SHORTCUT_CONFIRMED', 'v7': 'COLOR_SHORTCUT_CONFIRMED'}
```

1650 Ti가 만든 gitignore 아티팩트(셀별 `70bars.log`·`checkpoint_snapshot.pth`·`source_bundle`,
61 MB)를 전송해 8셀 전부 검증했다. 판정·수치는 1650 Ti와 동일하다.

### 재검증이 드러낸 이식성 결함 2건 (수치 무변경)

1. **셀별 심링크가 `/home/joshuali/MOTAR/...` 절대경로로 커밋돼 있었다** — 생성 기계 밖에서는
   구조적으로 깨져 `source_manifest.json`·`source_snapshot`·`python_environment.txt` 24개가
   모두 dangling이었다. `../../source_bundle/...` 상대경로로 repoint했다.
2. **`gate0`의 `artifact_path`에 host 절대경로가 기록돼 `SUMMARY_VERIFY_KEYS` 비교에 들어갔다** —
   내용이 동일해도 다른 기계에서는 verify가 실패한다. 런처 자신의 `_resolve_shared_path` docstring이
   "the path is a lookup, never a trust boundary"라고 명시하는데 그 계약과 모순이었다. 신뢰 경계는
   `source_sha256`이고 이는 별도 `require`로 하드 검증된다(무변경).

**두 수정 모두 게이트·임계값·판정을 건드리지 않는다.** 수정 전 recorded-vs-recomputed 전수 비교에서
차이는 `gate0/zero_cell_reproduces_lineage/lineage_reference/artifact_path` **한 필드뿐**이었음을
확인한 뒤 적용했다.

### 출처

`artifact_path` 수정(`_VERIFY_IGNORE_KEYS` + 상대경로 기록)은 **Cursor 세션이 동시에** 작성한
것을 검토 후 채택했다. 심링크 repoint는 이 세션이 했다.

## 2026-09-02 — stopcap 판정 보론: M1은 측정된 round-off, 충돌은 종방향이 아니다

앞 항목(`b4639ec`, Cursor 세션이 커밋)의 판정에 세 가지를 확정해 덧붙인다. 판정·게이트·수치는
일절 바꾸지 않는다. 새 GPU 실행 없음.

### 1. M1의 "round-off 가능성"을 측정으로 확정했다

앞 항목은 단위테스트 tolerance가 `−1e-5`라 2.62 %가 round-off일 가능성을 **배제할 수 없다**고
적었다. float32로 200,000 표본을 재현해 확정한다:

- 음수 margin의 **100 %가 cap-binding 경우**(`executed == cap < free_cap`)
- **최악 −4.77e-07 m, 중앙값 −1.19e-07 m** (0.5 µm 이하)

stopcap 법칙은 `usable`에서 여유를 **정확히 0**으로 만드는데 게이트를 strict `< 0`로 걸었으므로
float32 반올림이 부호를 양쪽으로 나눈다. 즉 안전 결함이 아니라 **사전등록 명세 오류**다.
**게이트는 사후 완화하지 않는다** — M1 VOID를 그대로 유지하고, Q2가 독립적으로 세 게이트 모두
실패하므로 채택 결론도 그대로다. 교훈: 등호를 달성하는 법칙에 strict 부등호 게이트를 걸면 안 된다.

### 2. 충돌은 종방향 정지 실패가 아니다 (조사 문서 §1 진단의 부분 반증)

기구는 **설계대로 작동했다**: 하한 제거로 접촉 직전 실행 속도 2.024 → **0.302 m/s**,
`unsafe_after` 8.74 → **2.62 %**, 접촉 시 정지여유 −0.026 → **+0.395 m(양수)**.
그런데 crash는 15.95 → **21.31 %로 올랐다**.

→ 접촉 순간 거버너 자신의 안전 모델이 "정지 가능"이라고 말한다. 즉 회랑(반폭 0.45 m, 명령 방향
직선)이 **실제로 부딪히는 장애물을 담고 있지 않다**. `docs/safety_filter_survey_2026-09-02.md` §1의
"2.0 m/s 하한이 충돌 원인"은 기구적으로는 맞았으나 **지배적 원인이 아니었다**. 문서 §1을 이 결과로
읽어야 한다(문서 자체는 조사 시점 기록이므로 수정하지 않는다).

악화 기제는 **노출 시간**이다: `mean_clearance` 7.18 → 5.21 m, 접촉 step 97 → 121,
near-stop 30.12 %. clearance가 낮을 때 정확히 감속하므로 **통과해야 할 틈에서 가장 오래 머문다**.
평균 실행 속도가 사실상 같은(1.963 vs 1.978) fixed2p0가 crash·timeout 양쪽에서 stopcap을
지배하는 것이 이를 뒷받침한다 — 두 arm의 차이는 감속의 **상태 의존성**뿐이다.

### 3. 귀속 한계: stopcap·ttc는 이 정책에 out-of-distribution

ep25000은 마지막 1,000 epoch을 **riskcap과 함께** 학습했다. riskcap·fixed2p0는 clutter에서 모두
≈2.0 m/s이므로 in-distribution이지만 stopcap·ttc는 아니다. Q3가 이 정책이 FILTER_DEPENDENT
(+9.23 pp)임을 이미 보였으므로, **stopcap의 부진이 법칙 탓인지 필터 불일치 탓인지는 분리되지
않았다.** 앞 항목의 "stopcap 동반 재학습 금지"는 이 스크린 근거로는 과한 결론이며, 정확히는
**새 사전등록 없이는 진행 금지**다.

### 세션 출처 기록

`b4639ec`는 이 세션이 만든 산출물을 **Cursor 세션이 커밋**한 것이다(사용자 diff 검토 전 커밋).
본 항목은 그 위에 얹는 보론이다.

## 2026-09-03 — 인지·안전필터 문서화: 두 축 모두 문서가 없었다

사용자 요청은 "safety filter 구조도와 카메라 탐지 자료가 잘 되어 있을 테니 바뀐 부분을 고쳐달라"였다.
**감사 결과 전제가 사실과 달랐다 — 두 축 모두 사실상 문서가 없었다.**

| 대상 | 감사 전 실제 상태 |
|---|---|
| README safety filter | 한 줄 (`canonical baseline의 safety governor는 꺼져 있습니다`) |
| `motar-control-stack.svg` | 텍스트 한 줄 `speed governor: OFF in baseline`. 구조도 아님 |
| README 인지/탐지 | 표 한 칸 (`RGB-D target track + 4×72 LiDAR`). 탐지 방식 설명 0 |
| 사이트 `index.html` | detector·governor·riskcap·segmenter 언급 **0건** |
| `status.json` | 인지·필터 구조화 데이터 없음 |

따라서 "수정"이 아니라 **신규 작성**이다. 지금이 정확한 시점인 이유는 이번 주에 두 축 모두
판정이 나왔기 때문이다(distractor envelope, stopcap screen).

### 신규 자산 2개

- `docs/assets/motar-perception-detection.svg` — RGB-D → 1×1 conv 색 분류기 → **단일 중심점 붕괴**
  (connected components 없음) → LiDAR 연관. **동색 디코이가 분류기에서 들어와 걸러지지 않는 경로**를
  붉은 점선 화살표로 표시했고, FTLR 표(default 88.5% / v7 90.3% at N=5)와 confidence
  N=1/3/5 실측(0.826→0.896→0.892)을 함께 실었다. N에 따른 단조 증가 주장은 하지 않는다.
- `docs/assets/motar-safety-filter.svg` — LiDAR → 방향 회랑(반폭 0.45 m 직선) → cap 법칙 →
  **크기만 스케일(방향 불변)**. 핵심은 **회랑의 맹점 4개**(측방·수직 z 무규제·미지 공간
  무반사=자유·직선 가정)를 전면에 낸 것이다. seed49 5-arm 측정표와 두 확정 판정을 함께 실었다.

두 SVG 모두 XML 파싱 검증 통과. 기존 `motar-control-stack.svg`는
`baseline governor: OFF`로 유지했다. canonical evaluator의 기본값도 `off`이며, 필터 arm은
ep25000 stopcap screen처럼 명시적으로 켠 별도 실험이다.

### README

- `## Perception — how the target is detected` 신설: 탐지기가 YOLO가 아님을 명시,
  FTLR 표, confidence 역설, "개선이 아니라 결함의 정량화", detector 간 비교 금지(L6).
- `## Safety filter — the speed governor` 신설: 5-arm 측정표 + 두 확정
  (① 충돌은 종방향 정지 실패가 아니다 ② riskcap 해제 기구 무실증). `+9.23 pp`는 이
  ep25000 screen의 off−riskcap 비교로만 한정했다.
- Current evidence 표에 두 캠페인 행 추가.
- Method 절의 낡은 governor 한 줄을 정정하고 신설 절로 링크.

### 사이트 (기존 껍데기 유지, 현재 상태로 갱신)

기존 8개 섹션을 모두 유지한 채 낡은 서술만 고치고 패널 2개를 신설했다.

- `04 · PERCEPTION`, `05 · SAFETY FILTER` 신설(기존 overview/control-stack과 동일한 `<img>` 패턴).
- 하위 섹션 번호 재정렬(EVIDENCE 04→06, CONTRACT 05→07, NEXT 06→08). 중복 번호 없음을 확인.
- `Structured perception` 카드: "탐지기는 YOLO가 아니라 1×1 conv 색 분류기이며 동색 디코이를
  구분하지 못합니다" 추가.
- 상단 탐색에 Perception/Filter anchor를 추가했다.
- **"현재 주장할 수 없는 것"에 두 항목 추가** — 표적 식별을 주장할 수 없음(색 외 단서 없이는
  "표적 인식"이 아니라 "빨간 것 찾기"), riskcap 해제 기구 무실증.
- Evidence는 20개 혼합 카드에서 핵심 9개로 줄였다. route-off fresh smoke(500 epochs),
  seed-911 curriculum 중지(epoch 21,973, 145 bars), seed-313 held-out(70 bars 83.70%,
  145 bars 65.54%)을 현재 상태로 올리고, perception/filter 수치는 각 전용 절에만 남겼다.
- hero의 낡은 0-epoch·smoke 미실행 문구를 제거했다. route-off 학습·평가와
  routed mechanism FAIL을 별도 계보로 표시한다.
- perception SVG의 “안전층은 탐지기를 소비하면 안 된다”는 미래 제안으로 표기하고, 현재 governor가
  `camera_lidar_association`으로 표적 return을 제외하는 detector-dependent 구현임을 함께 적었다.

검증: SVG 3개 XML 파싱, HTML anchor/asset 감사, Chrome headless 렌더, `test_status_site.js`,
`test_status_arena_route.js`, `test_status_arena_motion.js`, `test_status_webgl_headless.js` PASS.
## 2026-09-01 — braking-aware route v3 MECHANISM_GATE 구현 (GPU 미실행)

corrected non-overlap r2 `FAIL_ROUTE_MECHANISM` 이후, 사전등록된 fresh-only 모드
`global_astar_braking_v3`를 구현했다. 사전등록
`docs/preregistration_braking_aware_route_v3_2026-09-01.md`의 SHA-256
`cceecb9ad4a538e7bc2bc9171436e823ef18652e9c971e0d6fa8174279df6056`는 결과를 보기 전에
고정됐고, 이 작업에서 바이트를 수정하지 않았다.

구현 범위: spawn/A*/local/watchdog가 공유하는 exact closed-AABB soft envelope, full-horizon
수락(longest-safe-prefix 실행 금지), canonical 1.5 m/s monotone p95 ceiling lookup,
terminal zero-command 정지 증명, tangent/cross-track + stop-turn-go, unsafe_start에서 A* 반복
금지, reset/goal-completion/runtime-replan 분리 계측. `global_astar_v1`과
`global_astar_recovery_v2`의 동작·diagnostics shape는 유지했다. reward/obs/termination/PPO/
물리 동역학은 변경하지 않았다. `CRASH_TUNING_LOG.md`는 archival-in-place로 새 기록을 넣지
않았다.

navrl skill은 stage router(`ENVIRONMENT_CONTRACT` → `MECHANISM_GATE` → `PPO_SMOKE` →
`PPO_CURRICULUM` → `HELD_OUT_EVAL` → `SIM_TO_REAL`)로 개정했고, 과거 25/50/75/110/130/150과
`NAVRL_DENSITY_THRESHOLD=0.6`는 historical recipe로 내렸다. 현재 계보는 70/115/160/205,
300 bars는 disconnected stress다.

GPU/PPO/simulator 평가는 실행하지 않았다. 포커스 CPU 테스트는
`test_navrl_braking_route_v3*` 24, planner 13, target_motion 25, two-envelope 23,
environment contract 13, recovery evaluator 8, corrected-gate 4, braking-contract 8로
전부 PASS였고 `git diff --check`는 깨끗하다. 커밋/푸시는 사용자 diff 승인 전 금지.

다음: CPU 통과를 확인한 뒤, 사용자가 지시하면 seed 829 / 70 bars / 8-cell pilot만 실행한다.
pilot 실패 시 confirmatory(seed 839, 32 cell)는 금지다.

## 2026-09-01 — v3 셀 어댑터 완성, GPU pilot 직전 준비 (GPU 미실행)

사용자가 diff를 승인해 braking-v3 구현을 `6b13441`로 커밋했고, 이어 pilot 진행을 지시했다.
게이트가 요구하는 tracked 실행 파일 `tools/run_navrl_braking_route_v3_cell.py`를 추가했다.
어댑터는 `NAVRL_V3_*` 셀 계약을 fail-closed로 파싱하고, corrected-r2 평가기의
`frozen_environment`/neutral-pursuer 인터벌 헬퍼를 바이트 그대로 재사용해 셀 하나를 돌린 뒤,
v3 verifier의 `validate_cell`을 자기 payload에 먼저 적용하고 나서야 JSON을 원자적으로 쓴다.
identity의 cell-runner/braking-receipt/사전등록 SHA 자기검증, `MOTAR_V3_*` passthrough로
training source manifest 전달(게이트가 `NAVRL_*`를 제거하므로), off arm의 manager 부재 확인을
포함한다. v1/v2/기존 verifier는 수정하지 않았다.

CPU 검증: 새 `test_navrl_braking_route_v3_cell_runner` 9/9, `test_navrl_braking_route_v3*`
합계 33/33, planner 13/13, target_motion 25/25, braking-contract 8/8 PASS.

GPU 직전 상태에서 남은 실제 선행물은 **canonical 1.5 m/s braking receipt**다. receipt는 현재
커밋의 core 바이트에 바인딩되므로 재측정이 필수인데, 2026-08-26 기록상 1.5 m/s warmup 수렴이
1.4426 m/s로 0.05 m/s 게이트를 못 넘겨 NO-GO였고 controller는 변경 금지다. 재측정이 다시
NO-GO면 pilot은 열리지 않으며, threshold 완화 없이 중단·보고한다. 실행 시퀀스(probe →
training source bundle → pilot)는 `OPERATIONS.md`에 고정했다. GPU/PPO는 이 엔트리 시점까지
실행하지 않았다.

## 2026-09-01 — canonical 1.5 braking probe 재측정 NO-GO 재현, pilot 차단

사용자 지시로 커밋 `fb9fa50`에서 canonical_1p5 braking probe를 RTX 3070에서 실행했다.
0.6/0.9/1.2 m/s 세 셀은 warmup/raw 게이트를 통과했으나 1.5 m/s 셀이 5 s warmup 수렴 게이트에서
실패했다: final speed `min=1.441824 / mean=1.442577 / max=1.443260 m/s`, 절대 오차
`min=0.056740 / mean=0.057423 / max=0.058176 m/s` (게이트 0.05 m/s). 이 수치는 2026-08-26
진단 측정과 소수 6자리까지 동일하므로 controller의 결정론적 정상상태 추적 한계이지 노이즈가
아니다. launcher가 fail-closed로 partial stage를 삭제해 receipt는 발급되지 않았다
(`results/`에 산출물 없음, 트리 clean 유지). 사전등록 규칙대로 threshold·controller·속도 grid는
변경하지 않았다.

같은 날 training source bundle은 저장소 밖
`/home/fair/workspaces/aerial_gym_ws/navrl_v3_receipts/training_source_2026-09-01/`에 생성했다
(`manifest_sha256=0fb6dbb4551cd1a2d8ab6bd341447de3a1f5ae5e69e57c95947d71ed51cc25fd`,
git_commit `fb9fa50`, 328 files, verify PASS). pilot 단계 3의 나머지 입력은 준비돼 있다.

결정 지점: v3 사전등록은 canonical_1p5 receipt를 요구하고 controller retune을 금지하므로,
**1.5 m/s warmup 게이트가 서 있는 한 v3 pilot은 열리지 않는다.** 다음 선택지는 사용자 결정
사항이다 — (a) 이 한계를 근거로 v3 계보를 lower-contract(예: 1.25 상한) 방향으로 새로
사전등록, (b) warmup 수렴 게이트 자체를 재검토하는 새 사전등록(측정 후 완화가 아니라 독립
근거 필요), (c) 중단. 본 세션은 어느 것도 자동 선택하지 않는다.

## 2026-09-01 — lower-contract v3 사전등록 고정, canonical 1.5/PID/0.05는 유지

canonical 1.5 warmup NO-GO 이후 사용자는 규약을 지키는 방향으로 진행하되, 규약을 깨는 편이
나은지만 판단하라고 했다. 판단: **지금은 깨지 않는 편이 맞다.** 0.05를 0.06으로 올리면
1.5 receipt는 숫자상 통과하지만 lookup이 실제 1.443 m/s 정지 거리를 1.5 칸으로 위장한다.
PID는 정상상태 오차를 없앨 수 있으나 stage 1–2가 이미 게인/damping으로 1.5를 살리지 못했고,
표적 동역학을 바꾸면 기존 receipt·r2·v3 정지 증명이 다른 물리가 된다. 둘 다 “게이트를 통과시키기
위한 사후 변경”이 된다.

따라서 별도 사전등록
`docs/preregistration_braking_aware_route_v3_lower1p25_2026-09-01.md`(SHA-256
`cd1347121c24ecd10273189360bed9ca76ffa80673aa89addf3ff0eaebc16252`)를 결과 전에 고정했다.
속도 grid는 0.6/0.9/1.2/1.25이고 기본값은 여전히 `canonical_1p5`다. task는 명시적
`baseline_1p25` variant만 추가로 받고, 게이트/셀 어댑터는 동일 구현 바이트에 그 receipt만
묶는다. record id는 lossless decimal이라 1.25가 1.2로 alias되지 않는다. 0.05 게이트와
controller/PID는 변경하지 않았다. 08-26 lower receipt는 재사용하지 않는다.

다음 GPU는 현재 커밋에서 새로 뜰 `baseline_1p25` raw braking receipt다. 이 엔트리 시점까지
lower receipt와 lower pilot는 실행하지 않았다.

## 2026-09-01 — lower-1.25 braking receipt 검증, 8-cell pilot 미실행

커밋 `dd8b4a4`에서 `NAVRL_TARGET_BRAKING_CONTRACT_VARIANT=baseline_1p25`로 새 raw probe를
RTX 3070에서 실행했다. standalone verifier PASS.
`results/navrl_physical_target_braking_lower1p25_seed827_2026-09-01/receipt.json`
SHA-256 `6d71b0be34ffb166d23aff9f6897cf41b5bb82a4a488d24403d735cf97852485`.
속도 0.6/0.9/1.2/1.25, decel p05 0.5052572863 m/s², stop-time p95 0.89 s, certified lateral
tube p95 0.00041199 m, 정지거리 p95 0.32814/0.49835/0.67084/0.69944 m. 0.05 warmup 게이트와
P-only 게인 2.5는 그대로다. 이 숫자는 08-26 lower receipt와 같은 컨트롤러 천장과 일치하지만
바이트 바인딩이 현재 커밋이므로 옛 receipt를 재사용하지 않는다.

training source bundle은 저장소 밖
`/home/fair/workspaces/aerial_gym_ws/navrl_v3_receipts/training_source_lower1p25_2026-09-01/`
(`manifest_sha256=5de7fdbfa56811b71284d454195239d8490e8a5db0b54a22d3e8b9c58263964c`,
git_commit `dd8b4a4`, 328 files, git_dirty false).

8-cell lower pilot는 아직 실행하지 않았다. PPO는 여전히 0 epoch다.

## 2026-09-01 — lower v3 8-cell pilot VOID (matched-arm target pose)

seed 829, 70 bars, 0.6/0.9/1.2/1.25, arms `off`/`global_astar_braking_v3`를 RTX 3070에서
실행했다. 8개 셀 JSON은 모두 쓰였으나 parent verifier가
`matched-arm identity drift: initial_target_pose_sha256`으로 `VOID_EXECUTION` /
`NOT_INTERPRETED`다. 원자료
`/home/fair/workspaces/aerial_gym_ws/navrl_v3_runs/pilot_lower1p25_seed829_2026-09-01/summary.json`.

레이아웃 SHA와 로봇 자세 SHA는 8셀·두 arm이 모두 같다. 표적 초기 자세만 arm 사이에서
갈라지고, 같은 arm 안에서는 속도 4개가 동일하다. 원인: v3 `_sample_waypoints`가
wall+boundary에 target support를 더 inset해서 off와 다른 균일 상자에서 샘플한다. 게이트
threshold·controller·사전등록 바이트는 바꾸지 않았다. confirmatory는 열리지 않는다.

VOID라 공식 메커니즘 판정은 없다. 셀 파일을 진단으로만 보면(권한 아님) routed 70-bar는
runtime `unsafe_start` 0, plan success 38/38–54/54, 0.6 goals/env 7/32=0.21875,
fallback 277/9600≈2.89%, soft-envelope exit 569, speed ratio 0.80 미만
(0.7955/0.7475/0.6551/0.6535). 이 숫자는 VOID를 FAIL로 바꾸지 않는다.

## 2026-09-01 — matched-spawn 사전등록·CPU 계약, GPU 미실행

VOID 이후 선택지는 (1) off와 같은 상자로 샘플 (2) pose 매칭을 사후에 끄기 (3) 중단이다.
평가: (2)는 VOID를 본 뒤 무결성 검사를 빼는 것이라 기각. (1)이 맞다. envelope는
A*/rollout/watchdog에 남기고 spawn RNG 상자만 off와 같게 한다.

사전등록
`docs/preregistration_braking_aware_route_v3_lower1p25_matched_spawn_2026-09-01.md`
SHA-256 `17e7f35e350087bf2733aca70dfca7210efe667ad1845dd053f7334ddf1645b4`를 구현 전에
고정했다. 옛 lower-1.25 사전등록 바이트는 그대로다. `_sample_general_target`과
`_sample_waypoints`의 v3-only inset/AABB 필터를 제거했다. pose 해시 검사는 유지한다.

계산 예측: identity는 통과하고 메커니즘은 실패한다. VOID 셀의 비공식 숫자는 더 보수적인
envelope-inset spawn에서도 speed ratio·soft-exit·fallback·0.6 goals/env가 이미 게이트를
밑돈다. spawn을 넓히면 in-flight 지표가 나아지지 않고 reset `unsafe_start`만 늘 수 있다.
이 예측은 공식 판정이 아니다. spawn 바이트가 바뀌므로 `dd8b4a4` receipt는 다음 GPU를
무장하지 못한다. PPO는 0 epoch, confirmatory는 닫혀 있다.

## 2026-09-01 — matched-spawn CPU forensic 통과와 제한 GPU authority

사용자가 CPU forensic부터 새 receipt·8-cell pilot까지 끊지 않고 진행하도록 명시적으로
지시했다. 기존 matched-spawn 구현을 먼저 감사했다. spawn 상자만 `off`와 같고 soft envelope는
A*/rollout/watchdog에 남아 있으며 pose 해시 검사는 유지된다.

기존 120개 계약을 정확한 unittest discovery 방식으로 재현했고 모두 PASS했다. 이어 세 가지
forensic 계약을 추가했다: (1) seeds 1/59/367/827/829/839/65521에서 off/v3 general-target 및
waypoint RNG identity, (2) obstacle-rich 512-row 이상적 controller 모델에서 accepted first step의
다음 주기 terminal-stop certificate 보존, (3) randomized 256-row에서 certificate와 physical
substep watchdog의 exact closed-AABB 판정 일치. 총계는 **123 tests PASS**
(v3 40 + planner 13 + motion 25 + recovery 24 + lower 4 + spawn 17)다.

첫 VOID 원자료의 routed 셀은 accepted command와 accepted terminal certificate가 각 셀에서
완전히 같았다(9030/9030, 8438/8438, 7273/7273, 7112/7112). certificate failure와 다음
soft-envelope exit는 570/569, 1162/1159, 2327/2305, 2488/2473으로 거의 일대일이다. CPU의
재귀 인증과 watchdog 기하는 일치하므로 현재 가장 강한 가설은 sampler/좌표/endpoint 버그가 아니라
**PhysX 추종 오차가 다음 제어 주기의 stopping certificate를 소실시키는 것**이다. 공식 첫 pilot은
여전히 `VOID_EXECUTION / NOT_INTERPRETED`이고 이 진단 숫자로 FAIL을 소급하지 않는다.

옛 `dd8b4a4` receipt 폴더는 삭제하지 않고 저장소 밖
`/home/fair/workspaces/aerial_gym_ws/navrl_v3_receipts/archive_braking_lower1p25_dd8b4a4_2026-09-01/`
로 보존했다(receipt SHA-256 `6d71b0be34ffb166d23aff9f6897cf41b5bb82a4a488d24403d735cf97852485`).
worktree에서 빠졌던 frozen evidence 두 개는 primary 사본의 계약 SHA
`a85e9576...` / `bc5d05a3...`를 확인해 복구했고 `check_research_authority.py --json`이 PASS했다.

방법·grid·threshold를 바꾸지 않는 execution-only addendum
`docs/preregistration_braking_aware_route_v3_lower1p25_matched_spawn_gpu_authority_2026-09-01.md`
(SHA-256 `70b8a08f0c95040a86c43e1be5ac11d0b688b9a6874f3cfc4548f914882f085f`)를 고정했다.
허용 범위는 현재 clean commit의 fresh `baseline_1p25` receipt 1회와 seed-829/70 bars/8-cell
pilot 1회뿐이다. FAIL이면 confirmatory와 PPO를 닫고, PASS일 때만 frozen seed-839
confirmatory가 열린다. 어느 경우에도 이 addendum가 PPO나 장기학습 권한을 만들지 않는다.

새 commit `2769f5d`에서 fresh `baseline_1p25` braking receipt를 실행해 standalone verification
PASS했다. 경로는
`results/navrl_physical_target_braking_lower1p25_matched_spawn_seed827_2026-09-01/receipt.json`,
SHA-256 `18425bfc9cb618834b37435b8d83a07dc1af69e56aa02459f00a94c544e075cc`다.
receipt의 `git_head=2769f5d692ff124802a8e11b83393c31585bae7b`, `source_clean=true`다.
decel p05 0.5052572863 m/s², stop-time p95 0.89 s, 정지거리 p95는
0.328143/0.498352/0.670841/0.699436 m로 이전 결정론적 lower receipt와 일치한다.

pilot 직전 verifier가 무결성-clean `FAIL_BLOCKS_CONFIRMATORY`까지 예외로 던져 stderr에
`VOID_EXECUTION`이라고 표시하는 판정 표시 버그를 발견했다. threshold나 verdict 계산은 맞고
프로세스 종료 의미만 틀렸다. `verify_summary`가 integrity-valid FAIL을 정상 검증하도록 고치고,
`PASS_8_CELL_INTEGRITY + FAIL_BLOCKS_CONFIRMATORY` fixture가 VOID가 되지 않는 회귀 테스트를
추가했다. 이 수정은 simulator·controller·grid·threshold·receipt runtime source를 바꾸지 않는다.

## 2026-09-01 — matched-spawn lower-v3 8-cell 공식 FAIL, GPU authority 폐쇄

verifier 표시 수정 후 commit `b054f07`에서 runtime source bundle을 다시 고정했다:
`/home/fair/workspaces/aerial_gym_ws/navrl_v3_receipts/training_source_lower1p25_matched_spawn_b054f07_2026-09-01/`,
manifest SHA-256 `a34618e91a12d6a94f4a48f9b145cf72531c2ce54aa6f40eeec71db002c39840`,
runtime 328 files, `git_dirty=false`. 새 receipt
`18425bfc9cb618834b37435b8d83a07dc1af69e56aa02459f00a94c544e075cc`를 사용해
seed 829 / 70 bars / 32 envs / 300 measured steps / 20 warmup / 4 speeds × 2 arms를 실행했다.

원자료:
`/home/fair/workspaces/aerial_gym_ws/navrl_v3_runs/pilot_lower1p25_matched_spawn_seed829_2026-09-01/summary.json`,
SHA-256 `8e4b71bc9095f64065140f2838904bab8b7be868c7d97025953fb451041a49fc`.
공식 verdict는 **`PASS_8_CELL_INTEGRITY / FAIL_BLOCKS_CONFIRMATORY`**다. 각 속도의 off/v3
layout·robot pose·target pose SHA가 모두 한 종류로 일치해 이전 VOID 원인은 해소됐다.

| speed | off ratio | v3 ratio | v3 tracking RMSE | v3 soft exit | v3 cert fail | fallback | goals |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.60 | 0.9475 | 0.7872 | 0.1400 | 573 | 573 | 0 | 7 |
| 0.90 | 0.9458 | 0.7681 | 0.1867 | 1,387 | 1,395 | 634 | 10 |
| 1.20 | 0.9352 | 0.5984 | 0.2495 | 2,583 | 2,597 | 1,547 | 14 |
| 1.25 | 0.9458 | 0.6297 | 0.2652 | 2,282 | 2,296 | 1,242 | 15 |

모든 routed 셀은 contact/motor/tilt/state/tracking/local-feasibility를 통과하고 speed ratio ≥0.80만
실패했다. mechanism pooled 값은 unsafe start 0(PASS), soft exits 6,825(FAIL, gate 0), terminal
certificate fraction 1.0(PASS), plan success 99.468%(PASS), fallback 8.914%(FAIL, gate ≤1%),
0.6 m/s goals/env 0.21875(FAIL, gate ≥0.5)다. matched spawn은 identity를 고쳤지만 in-flight
mechanism을 고치지 않았고, 계산-first FAIL 예측이 확인됐다.

one-shot GPU authority는 소비·폐쇄했다. seed-839 confirmatory, PPO smoke, 장기학습,
gain/margin/threshold 사후 탐색은 실행하지 않는다. 새 시도는 physical tracking uncertainty를
명시적으로 포함하는 controller의 **새 방법**이어야 하며 별도 사전등록 전에는 구현·GPU를 열지
않는다. 공식 요약은
`docs/braking_aware_route_v3_lower1p25_matched_spawn_result_2026-09-01.md`에 보존했다.

## 2026-09-01 — 막대 비중첩 fresh PPO 우선순위 분리 및 500-epoch route-off smoke 준비

사용자가 막대 겹침 수정의 fresh PPO를 우선 진행하도록 명시했다. routed-v3 FAIL을 무시해 같은
실패 메커니즘으로 장기학습하지 않고, 이미 동일-layout 70-bar에서 physical PASS한 route-off
0.6/0.9/1.2/1.25 m/s envelope만 사용하는 **고정 70-bar learning-viability baseline**으로 분리했다.
500 epoch PASS도 routed target이나 205-bar 성능을 뜻하지 않으며, 장기 70→205는 별도 사전등록한다.

실행 전 런처 chain을 재감사해 두 개의 은닉 결함을 발견·수정했다.

1. `train_navrl_physical_fresh.sh`가 `footprint_clearance`를 넘겨도 하위
   `train_navrl_v2_search.sh`가 child marker를 배치 선택 전에 unset해 실제로는 옛
   `navrl_band`를 다시 설정했다. marker를 shell-local에 보존해 실제 task까지 비중첩 계약이
   유지되도록 했다.
2. 하위 런처가 `NAVRL_TARGET_SPEED_FINAL=1.5`를 무조건 덮어써 1.25라고 출력한 child 실험도
   실제로는 1.5가 될 수 있었다. canonical default 1.5는 유지하되 명시적 closed child override를
   보존하도록 바꿨다.

preflight는 이제 최종 `placement=footprint_clearance`, `surface_clearance=0.45`,
`density=70->70`, `fixed_bars=70`, `speed_final=1.25`, `ramp=1`을 한 줄에서 증명한다. 새 launcher
`train_navrl_corrected_nonoverlap_physical_smoke.sh`는 checkpoint/CLI/dirty runtime을 거부하고,
exact import root와 clean source receipt를 강제한다. 사전등록은
`docs/preregistration_corrected_nonoverlap_physical_off_smoke_2026-09-01.md`
(SHA-256 `23181001d29e9d34295f63f153791e6ee4492a00431b209edc7454db885974d1`)다.

검증: launcher/target environment 14/14, 신규 smoke contract 3/3, non-overlap placement 4/4,
v2 launcher 5/5, physical-target 관련 30/30 PASS. `test_navrl_ref5in_run_contract.py` 101개 중
100개 PASS, 1개는 이 worktree에 historical P1c checkpoint 폴더가 없어 실패했으며 변경 코드와
무관하다. bash syntax/preflight와 `git diff --check`도 PASS했다. GPU 학습은 clean commit 뒤
source receipt를 만든 다음 1회 시작한다.

### 공식 smoke 실행 시작

clean commit `1ce6a6f`에서 공식 1회를 시작했다. run은
`ppo_260901_1220_navrl_corrected-nonoverlap-physical-off-smoke-s907`, trainer PID는 launch 확인
시점 `1445290`, session log는
`aerial_gym/rl_training/rl_games/train_session_logs/corrected_nonoverlap_physical_off_smoke_260901_122019.log`다.
source receipt는 runtime 329 files, `git_dirty=false`, commit
`1ce6a6faf395826498885b5aa550f357303468d9`, manifest SHA-256
`f7708cf210584af27b9c84101e163c489ac13f38b3c6a85c5a686cb436a11a22`다. runner import-origin
guard는 이 worktree의 `aerial_gym/__init__.py`를 enforced PASS했다.

실제 runtime 시작 로그도 `placement=footprint_clearance`, `surface_clearance=0.45`,
`curriculum=False`, `initial_bars=70`, `final=70`, physical mixed target,
`speed_final=1.25`, fresh weights, 128 env, max 500 epoch를 확인했다. epoch 12까지 finite하게
진행됐고 GPU 사용량은 약 6.16 GiB였다. 초기 crash 100%는 fresh PPO의 예상 cold start이며
사전등록상 epoch 500의 early-vs-late window로만 판정한다.

### 공식 smoke 종료·판정 PASS

run은 max epoch 500에서 exit 0으로 정상 종료했고 terminal checkpoint는
`last_gen_ppo_ep_500_rew_91.16469.pth`다. 전용 fail-closed analyzer
`tools/analyze_navrl_corrected_nonoverlap_physical_smoke.py`가 source original/snapshot 329개,
checkpoint/TensorBoard finite, robot/environment 계약과 outcome accounting을 재검증했다. 결과는
`results/navrl_corrected_nonoverlap_physical_off_smoke_seed907/summary.json`, SHA-256
`85758ba6b6bef7b0097afe6e14c6dbcf6f127d1d80595a70da2fcbf699ec1a89`다.

| window | capture | crash | timeout | mean reward |
|---|---:|---:|---:|---:|
| epoch 2–101 | 11.01% | 73.94% | 15.05% | −131.00 |
| epoch 401–500 | 60.39% | 39.22% | 0.39% | +93.08 |

capture 개선은 +49.38pp, reward 개선은 +224.08이다. PPO KL max 0.01119,
behavior-KL max 0.01568, rollback/skipped minibatch 0, 모든 60개 TB scalar finite, checkpoint tensor
finite, density 70 고정이다. 사전등록 gate 전부 PASS해 verdict는
**`PASS_LEARNING_VIABILITY`**다. 이는 route-off curriculum 사전등록만 허용하고 routed-v3/1.5 m/s/
hardware 주장은 허용하지 않는다.

결과를 본 뒤 별도 장기 사전등록
`docs/preregistration_corrected_nonoverlap_physical_off_curriculum_2026-09-01.md`
(SHA-256 `d10a19fe570aa2a73e88cc8e1a301618738fee55ee592f24675ba84117ae5ec8`)를 고정했다. 다음 run은
smoke checkpoint를 쓰지 않는 fresh seed 911, 30,000 epochs, route-off 1.25 m/s, density
70→205/step15/dwell1000/evidence16384 한 번이다.

### seed 911 curriculum 시작 확인 (Codex 중단 이후)

사용량 제한으로 Codex가 launcher 시작 직후 끊겼다. 재확인 결과 이미 정상 기동됐다. 두 번째
run은 시작하지 않았다.

- run `ppo_260901_1259_navrl_corrected-nonoverlap-physical-off-curriculum-s911`
- bash PID 1496735, trainer PID 1496818, GPU ~6160 MiB
- session `train_session_logs/corrected_nonoverlap_physical_off_curriculum_260901_125953.log`
- source receipt `train_source_receipts/corrected_nonoverlap_curriculum_s911_260901_125953_1496735`,
  manifest SHA-256 `ade7098ccb16cb0e3847c5b77f9d68cf651255d9cb57c60c498e67f641f1e6c8`
- 계약: seed 911, fresh weights, 128 env, 30,000 epoch, route-off, physical mixed,
  `U[0.3,1.25]`, `footprint_clearance`/0.45 m, density 70→205/step15,
  schedule `70:0.82,85:0.77,100:0.72,115:0.70`, dwell 1000, evidence 16384, LR 1.5e-5
- import-origin은 이 worktree `aerial_gym/__init__.py` enforced
- 13:13 확인 시점 epoch 208/30000, 단일 epoch capture 54–65%, pooled n≈2049 capture 59.3%

종료 전에는 공식 판정을 하지 않는다. 끝나면 분석만 하고 routed PPO는 열지 않는다.

### seed 911 curriculum 세션 단절 후 fresh 재시작

`1259` 런은 epoch 1374/30000, 70 bars에서 로그가 대시보드 중간에 끊겼다. same-density
guard/NaN/OOM 표식은 없다. 마지막 주기 체크포인트는 `last_gen_ppo_ep_1250`. 사용자는
재실행을 요청했고, 계약이 fresh-only라 그 체크포인트는 쓰지 않았다.

재시작: `setsid nohup`으로
`ppo_260901_1431_navrl_corrected-nonoverlap-physical-off-curriculum-s911`,
trainer PID 12683, session
`train_session_logs/corrected_nonoverlap_physical_off_curriculum_260901_143136.log`,
receipt SHA-256 `42ee349201ae5220d13fdee3dd9e756502cabb70ba7ece0faab9836dcd2b03a3`.
첫 epoch는 fresh weights, seed 911, 70 bars를 다시 확인했다.

### seed 911 curriculum 감시 재개 (Cursor, 17:51)

세션 단절 후 프로세스는 살아 있었다. 두 번째 curriculum은 시작하지 않았다.

- trainer PID 12683, bash SID 12602, TTY 없음(세션 죽어도 유지), GPU 6162 MiB / 61% / 56°C
- 확인 시점 epoch 3278/30000, bars 70 고정, 최신 주기 체크포인트 `last_gen_ppo_ep_3250`
- 초기 100 epoch capture ~11% / reward ~−129 → 최근 100 epoch capture 76.5% / reward +133
- 승급 창(최근 455 epoch, 약 16k episode 규모) capture 75.6% — 70-bar gate 0.82 미달, 밀도는 아직 70
- same-density guard 미발화(현재 50-epoch 평균 대비 peak drop ~0.02, 한도 0.25)
- 거리 커리큘럼만 k_max 7→28 m로 승급됨. NaN/OOM/rollback 표식 없음
- 기존 TensorBoard :6007은 `src/aerial_gym_simulator/.../runs`를 보고 있어 이 런이 안 보인다. 이 런 전용 TB는 :6008

종료 전 공식 판정 금지. 끝나면 분석만 하고 routed PPO는 열지 않는다.

### seed 911 감시 계속 — TensorBoard 경로 수정과 완료 분석기

사용자가 기존 :6007 화면으로 진행을 요청했다. 학습 PID 12683은 그대로 두고 TensorBoard :6007 logdir만
worktree `.../rl_games/runs`로 바꿨다. :6008도 같은 경로를 가리킨다.

완료 즉시 판정용 `tools/analyze_navrl_corrected_nonoverlap_physical_curriculum.py`를 추가했다.
`--live`는 판정 없이 스냅샷만 내고, 공식 analyze는 종료 표식이 있을 때만 연다. routed PPO 권한은
어느 경로에서도 false다. 17:55 live 스냅샷: epoch 3359/30000, bars 70, 최근 100 epoch capture 77.4%,
reward +135, 밀도 승급 0회.

### seed 911 밀도 70→85 승급 (20:53)

공식 로그: `bars 70 -> 85 after 16385 eps, capture=0.829 (threshold=0.820) dwell=6327 epochs`.
trainer PID 12683 유지, 두 번째 run 없음. 확인 시점 epoch 6331/30000, bars 85, 최근 20 epoch
capture 84.1% / reward +154. 다음 게이트는 85:0.77, dwell 1,000, evidence 16,384. 가드·NaN·OOM 없음.
routed PPO는 열지 않는다.

### seed 911 밀도 85→100 승급 (22:16)

공식 로그: `bars 85 -> 100 after 16386 eps, capture=0.792 (threshold=0.770) dwell=1248 epochs`.
trainer PID 12683 유지. 확인 시점 epoch 7687/30000, bars 100(이 밀도 112 epoch). 다음 게이트는
100:0.72. 가드 없음. routed PPO는 열지 않는다.

### seed 911 밀도 100→115 승급 (23:38)

공식 로그: `bars 100 -> 115 after 16385 eps, capture=0.746 (threshold=0.720) dwell=1232 epochs`.
trainer PID 12683 유지. 확인 시점 epoch 8977/30000, bars 115(이 밀도 171 epoch). 다음 게이트는
115:0.70. 가드 없음. routed PPO는 열지 않는다.

### seed 911 밀도 115→130 승급 (00:59)

공식 로그: 115-bar hold `capture=0.696` then `0.700`, then `bars 115 -> 130 after 16384 eps, capture=0.701 (threshold=0.700) dwell=1224 epochs`.
trainer PID 12683 유지. 확인 시점 epoch 10211/30000, bars 130(이 밀도 181 epoch). 다음 게이트는
130:0.70. 가드 없음. routed PPO는 열지 않는다.

### seed 911 밀도 130→145 승급 (08:09)

공식 로그: 130-bar holds 후 `bars 130 -> 145 after 16384 eps, capture=0.715 (threshold=0.700) dwell=6196 epochs`.
trainer PID 12683 유지. 확인 시점 epoch 16416/30000, bars 145(이 밀도 190 epoch). 130 말기 last100 capture 71.9% → 145 진입 first100 65.2% (−6.7pp). 다음 게이트는 145:0.70. 가드 없음. routed PPO는 열지 않는다.

### seed 911 curriculum 운영자 중지 (14:48)

사용자가 145-bar stall에서 중단을 요청했다. trainer PID 12683 / bash SID 12602를 종료했다.
가드·OOM·max_epochs가 아니다. fresh-only라 이 런은 재개하지 않는다. 두 번째 curriculum과
routed PPO는 열지 않는다. GPU one-shot 권한은 이미 소모된 상태다.

- run `ppo_260901_1431_navrl_corrected-nonoverlap-physical-off-curriculum-s911`
- 중지 시점 epoch 21973/30000, bars 145 (~5739 epoch at 145), last100 capture 64.3%
- 최신 주기 체크포인트 `last_gen_ppo_ep_21750_rew_83.1572.pth`
  SHA-256 `541b36bdcabacf8bb14c6fbb0ad07054dd9735ad24777a3222655ba8ca9c8132`
- 마지막 공식 145 hold capture=0.647 / gate 0.70
- 승급 경로: 70→85→100→115→130→145. 160 이상은 도달하지 않음
- GPU 학습 프로세스 없음 (잔여 ~736 MiB, rustdesk만)

다음 단계는 이 런을 205 성공으로 읽거나 재개하는 것이 아니다. held-out 평가 사전등록
(체크포인트 `last_gen_ppo_ep_21750`, 학습 밀도 70/85/100/115/130/145, seed≠911,
`gen_ppo.pth` 금지) 후에만 평가 GPU를 연다.

### seed 911 last_gen_21750 held-out 평가 사전등록 (2026-09-02)

결과 보기 전에 계약을 고정했다.
[`docs/preregistration_corrected_nonoverlap_physical_off_heldout_eval_2026-09-02.md`](docs/preregistration_corrected_nonoverlap_physical_off_heldout_eval_2026-09-02.md)
SHA-256 `072060a82421ea67c6b1abfbb541d67ca89b7a26dd091a849f893edc520708c5`.
셀 70/85/100/115/130/145, seed 313, n=2049, route-off, `U[0.3,1.25]`,
`footprint_clearance` 0.45 m. 205는 학습하지 않은 OOD라 넣지 않았다. `gen_ppo.pth` 금지.
이 숫자는 145-terminal 정책의 held-out capture/crash일 뿐이며, 다음 학습을 열지는
결과가 나온 뒤에 새 사전등록으로만 정한다.

### seed 911 last_gen_21750 held-out 평가 시작 (2026-09-02)

GPU는 rustdesk만 점유 중이었고 메인 트리 체크아웃은 하지 않았다. braking_route_v3 worktree에서
`eval_navrl_corrected_nonoverlap_physical_off_heldout.sh`를 한 번 띄웠다. 결과 루트는
`results/navrl_corrected_nonoverlap_physical_off_heldout_seed313`이다. 205 없음. 재실행 금지.
첫 시도는 evaluator가 `navrl_ref5in_v2_quad`를 거부해서 즉시 종료됐다. 두 번째는
`cfg_target_motion_model`이 역사적 analytic 문자열과 달라 거부됐다. v2 로봇 계보,
physical motion model, `NAVRL_PHYSICAL_GEOMETRY_VERSION=v2` / box 0.283을 계약 분기에
넣은 뒤 다시 한 번만 띄운다. 세 번째 시도는 provenance OK로 70-bar 셀에 진입했다.
- PID 3618494 (eval wrapper/sweep), python 3618744
- log `train_session_logs/corrected_nonoverlap_physical_off_heldout_260902_180023.log`
- seed 313, densities 70 85 100 115 130 145, `U[0.3,1.25]`, `footprint_clearance`, robot `navrl_ref5in_v2_quad`
- 학습 seed 911 vs 평가 seed 313 mismatch 경고는 의도된 것이다 (density evidence reset)

### seed 313 held-out 완료·봉인 (2026-09-02 18:20 KST)

6셀은 모두 끝났고 GPU 프로세스는 없다. 체크포인트 SHA, 셀별 result/receipt/log SHA,
서로 다른 nonce, source manifest 330개 파일, evaluator hash, outcome 분모와 CSV를 재검증했다.
판정은 `COMPLETE_VALID_WITH_METADATA_ERRATUM`; raw artifact는 수정하지 않았다.

| bars | n | capture (Wilson 95%) | crash | timeout | bar contact |
|---:|---:|---:|---:|---:|---:|
| 70 | 2049 | 83.70% [82.04, 85.24] | 15.91% | 0.39% | 15.67% |
| 85 | 2051 | 80.94% [79.18, 82.58] | 18.82% | 0.24% | 18.43% |
| 100 | 2049 | 77.75% [75.89, 79.49] | 21.86% | 0.39% | 21.67% |
| 115 | 2049 | 73.45% [71.50, 75.32] | 26.35% | 0.20% | 26.06% |
| 130 | 2050 | 69.17% [67.14, 71.13] | 30.44% | 0.39% | 30.24% |
| 145 | 2049 | 65.54% [63.46, 67.57] | 34.16% | 0.29% | 34.16% |

70→145 capture는 −18.16 pp, 평균 −3.63 pp/15 bars다. crash는 +18.25 pp이고 timeout은
전 셀 0.4% 이하여서 병목은 탐색시간이 아니라 막대 접촉이다. lateral action의 양의 방향
비율도 모든 셀에서 98.58–99.20%, mean |y| 0.921–0.938로 남아 있어 고밀도 충돌과 함께
다음 offline 원인분석의 1순위다. 이 결과만으로 205 mastery, routed, hardware/sim-to-real을
주장하지 않는다.

메타데이터 정정: raw `v2_evaluation_contract.target_speed_max_mps`만 과거 상수 1.5를
기록했다. 실제 `condition.target_speed_max_mps`, 시작 로그, 결과 저장 전 validator와 speed
strata 상단은 모두 1.25다. outcome 비영향 직렬화 결함으로 판정하고 raw는 보존했으며,
향후 evaluator는 `NAVRL_TARGET_SPEED_FINAL`을 기록하도록 수정·회귀 테스트했다.

- 결과: `results/navrl_corrected_nonoverlap_physical_off_heldout_seed313/summary.{json,md}`
- summary SHA-256: `fd52ad6c4d4a9ba564510fd556cfd561b48ab9771a22799ecdc9956f84249559`
- 다음: offline 병목 분석과 새 사전등록 전에는 GPU 없음. 1431 재개/두 번째 curriculum/205
  mastery 평가/routed PPO 모두 금지.

검증: corrected-nonoverlap/authority 관련 24 tests PASS, authority freeze PASS, clean-clone식
source 검증(ignored source snapshot을 잠시 제외하고 tracked bytes + archived evaluator 사용) PASS.
전체 suite는 917 tests 중 913 PASS / 2 skipped / 4 historical-artifact failures였다. 실패 4개는
이 변경의 assertion이 아니라 이 worktree에 없는 과거 P1c checkpoint·P2 log·P1c source manifest
3건과 frozen heading-rest braking receipt provenance 1건이다. held-out 결과/런처/요약 테스트에는
실패가 없다.

## 2026-09-03 — S1 explicit blind-search state 구현 (GPU 미실행)

사용자가 Claude의 구현 계획을 승인해
`docs/preregistration_s1_blind_search_state_2026-09-03.md`로 저장하고 S1 actor-state 축을
구현했다. 문서 SHA-256은
`4a78ec94cf6813c5bfe6261bb9145c05371f79f9b9b32f4b849fec80d2ad3294`이다. GPU authority는
열지 않았고 PPO/simulator 학습·평가는 실행하지 않았다.

- 신규 `navrl_search_state.py`: 40×40 m / 2 m actor-safe coverage·belief grid, 12 body
  sector, `never_acquired → tracked → stale` mode, blind time, camera-depth occlusion,
  p_det=0.9 negative update, 1.25 m/s×0.1 s isotropic diffusion, KF active override와
  active→inactive 재주입. 공개 `update`에는 target/semantic/GT 인자가 없다.
- schema: canonical 72-beam/8-obstacle 기준 off/geofence/coverage/belief가 각각
  898/906/934/959-D, Transformer 17/18/19/19 token이다. non-off인데 geofence가 꺼졌거나
  arm 값이 잘못되면 import에서 fail-closed한다. search token projector는 128→64이다.
- masked ablation: geofence range=1/valid=0, mode·coverage=0, belief sector mass=1/12,
  radial moment=0, entropy=1. checkpoint `env_state`, generic evaluator condition/receipt,
  bulk JSON에 arm/mask provenance를 추가했다.
- 평가 telemetry: blind-phase 속도·actor-safe LiDAR clearance, first-acquisition p10/p50/p90,
  first-visible coverage/entropy를 추가했다. 기존 actor/critic·reward·termination에는 넣지 않았다.
- fresh launcher는 arm 인자 하나만 받고 seed 919 / 3000 epochs / fixed 70 bars /
  U[0.3,1.25] / governor off / save 250을 고정하며 checkpoint와 dirty runtime을 거부한다.
  held-out wrapper는 각 arm의 raw ep3000 terminal checkpoint만 받아 seed 331, 70/145 bars,
  2049 episodes를 고정하고 checkpoint arm/geofence/mask provenance를 먼저 검사한다.
  summarizer는 primary·guard·masked mechanism 판정과 summary JSON/Markdown/SHA를 만든다.

구현 전에 계획서의 내부 모순을 보정했다. 표와 schema test는 belief 25-D를 요구했지만
본문은 `12 sector mass + entropy` 13-D만 정의했다. 남은 12-D를 동일 belief의 sector별
정규화 거리 1차 모멘트로 명시했고 문서 끝에 GPU 실행 전 amendment를 남겼다. GT나 새 센서
입력은 추가되지 않았다.

CPU 검증: 신규 S1 tests 18/18 PASS. 기존 perception/obs-dump/training-semantics/LiDAR
bearing/latency/TTC/detect-resolution/checkpoint-preflight 포커스 210/210 PASS. 전체 suite는
1025 tests 중 1021 PASS / 2 skipped / 2 historical-artifact failures였다. 두 실패는 저장소에
없는 seed-911 ep21750 checkpoint와 frozen source snapshot의 과거
`env_object_config.py` digest drift이며 S1 assertion 실패가 아니다. `py_compile`, `bash -n`,
`git diff --check`도 PASS. 사용자 승인 후 `research/navrl-env`에서 커밋 준비했다.

## 2026-09-03 — 오프라인 instance adapter CPU 계약 (SAM 미설치, GPU 미실행)

사이트 표적 탐지 구조도를 보면서 SAM 3 후보를 검토한 뒤, 검증된 CURRENT 그림 4장은
그대로 두고 제어루프에 SAM을 넣지 않기로 했다. 기존 SVG 4장은 XML 파싱이 정상이라
교체하지 않았다.

- 신규 `docs/assets/motar-perception-candidate.svg`: `CANDIDATE · not in the control loop ·
  not a measured result`. 저주기 SAM 재탐색 / 고주기 경량 추적 / K개 instance /
  AMBIGUOUS(불명확하면 선택하지 않음) / 원시 LiDAR 안전층. README Perception 절과
  `docs/status/index.html` `#perception` 아래 현재 그림 다음에 붙였다. 문구는 설계 후보·
  미채택·성능 주장 아님.
- `tests/test_status_site.js`가 5번째 asset을 등록하고, CURRENT 그림은 `단일 중심점`을
  유지하며 후보 그림만 `not in the control loop`를 갖게 가드한다.
- 사전등록
  `docs/preregistration_sam_instance_adapter_offline_2026-09-03.md` (SHA-256
  `5348a3dae3ada2098a90a36fc6d2bc992ecf56d5b8099a5147bda21c190eff6d`). SAM FTLR/Hz/PPO를
  묻지 않는다. 게이트는 CPU 세 개: stub가 blob 2개 유지, union centroid는 ghost, 점수 차가
  작으면 AMBIGUOUS이고 lock id 없음.
- 신규 `navrl_instance_adapter.py`: 색 임계+CC stub, 합집합 금지 가드, SAM 백엔드는 별도
  프로세스 스펙만 두고 in-process 로드는 fail-closed. `NAVRL_INSTANCE_ADAPTER` 기본 0.
  `navrl_perception.py`는 import하지 않는다. 오프라인 툴
  `tools/run_navrl_instance_adapter_offline.py`.
- 2-blob fixture에서 stub `n=2`, union range `6.0`(4 m와 8 m의 평균, 양쪽 bbox 밖),
  기본 마진에서 `AMBIGUOUS`.

CPU 검증: `tests.test_navrl_instance_adapter` 9/9 PASS. `test_status_site.js` PASS.
aerialgym에서 `test_navrl_perception` 31 (1 skip) / `test_navrl_detect_resolution` 34 PASS.
Isaac/SAM/PPO는 실행하지 않았다. VERIFICATION 기준일을 2026-09-03으로 올리고 다음
software 작업만 이 계약으로 적었으며 기존 FAIL 판정은 바꾸지 않았다.

## 2026-09-03 — SAM 후보 구조도 정정과 전체 검증 계획

README와 연구 사이트를 실제 구현 경계에 맞춰 다시 감사했다. 기존 탐지 실패 그림은 측정 결과와
일치해 유지하고, system overview에는 `CURRENT SOFTWARE PATH`와 `1 detector → 1 KF track`을
명시했다. 후보 그림은 capture-time sensor packet, 비동기 discovery/propagation, 구현된 CPU
instance boundary, 미구현 3-D association/track bank, fail-closed decision, 독립 safety path로
다시 그렸다. 초록색 한 블록 외에는 미구현이며 성능 측정이 아니라는 표시를 그림 내부에도 넣었다.

전체 계획은 `docs/SAM3_PERCEPTION_VERIFICATION_PLAN_2026-09-03.md`에 저장했다. 코드 감사에서
실제 SAM worker/transport, timestamp/pose, 3-D lifting, track bank와 safety 구현이 없고,
`predicted_uv` 정렬 점수와 ambiguity margin 점수가 일치하지 않으며 depth validity 계약이
불완전함을 확인했다. 따라서 순서는 instance boundary 보완 → 해상도/가시성 → worker/transport →
paired open-loop → latency/SWaP → shadow parity → active A/B → 경량화 → 실기다.

검증: instance adapter 9/9 PASS, perception 31 PASS/1 skip, detect-resolution 34/34 PASS,
static site contract PASS, offline stub CLI PASS, `git diff --check` PASS. Chrome headless로 README가
가리키는 CURRENT/후보 SVG와 전체 status page를 렌더해 겹침·잘림이 없음을 확인했다. SAM, Isaac,
PPO, 실제 센서는 실행하지 않았다.

## 2026-09-03 — perception 재설계 계획: 형상+시간 재정의, 단 구조-수정 단계를 먼저

사용자의 40개 절 제안(색 detector 개선 → UAV 형상 인식 + 시간 연관으로 문제 재정의,
CNN=공간/GRU·Transformer=시간 역할 분리)을 받아
`docs/plans/perception_shape_temporal_redesign_2026-09-03.md`를 작성했다. **계획 문서만이며
코드·판정 변경 없음.**

핵심 판단 세 가지:

1. **S1 단계 추가** — CNN+FPN 직행 전에 connected-component 후보 + KF gating만으로 기존
   detector를 재평가한다. FTLR 90.27 %에는 인식 실패(색 특징)와 자료구조 실패(단일 중심점
   붕괴)가 합쳐져 있어(SAM 계획 §1과 동일 구분), 구조만 먼저 고쳐야 귀속이 선다.
   RQ0 판정 경계(<30 % 구조 지배 / >60 % 인식 지배)를 사전등록 대상으로 명시.
2. **"해상도 먼저"를 두 게이트로 재정의** — (a) 렌더 비용 곡선 실측(8 GB에서 closed-loop
   성립 경계), (b) **협시야 대안**: 같은 160×90 픽셀 예산의 HFOV 20° 카메라가 453 px/rad로
   640×360 전면 인상(337 px/rad)보다 각해상도가 높다(@20 m 6.8 px vs 5.1 px). 광각 SEARCH →
   협시야 TRACK 상태기계와 맞물림.
3. **SAM 트랙과 연관 계층 공유** — 후보 packet 계약(bbox/score/uv/depth, K후보,
   AMBIGUOUS/REJECT)을 SAM adapter 인터페이스로 통일해 연관 스택을 한 벌만 만든다.

채택: GRU(T=8) 먼저·Transformer(T=16)는 가림-재획득 근거로 비교군(에피소드당 visible↔hidden
7.7회 실재), LSTM 제외, full-image Transformer 금지(candidate token 80개만), episode-level
split + unseen-mesh 홀드아웃, frozen perception → PPO(기존 −2 pp 비열등 게이트 재사용).
연기: 30 Hz 멀티레이트(sim 편익 없음), 관측 토큰 확장(898-D 계약 파괴 = 새 계보, S6에서만).

사다리: S0 비용게이트 → S1 구조수정 → S2 데이터셋(최대 비용 항목: UAV mesh 다양화;
frozen 디렉터리 밖에서, D9 선례) → S3 소형 CNN+FPN(SAM=오프라인 상한 baseline) → S4 시간
연관(KF/GRU/Transformer, T 스윕) → S5 hard-distractor 벤치마크(5조건 = 논문 메인 테이블) →
S6 closed-loop. 각 단계 별도 사전등록.

## 2026-09-03 — S0-a 렌더 비용 곡선: 640×360 전면 인상 불성립, 협시야 경로 채택

`tools/benchmark_navrl_camera_cost.py` + `tools/run_navrl_camera_cost_sweep.sh` (신규, 엔지니어링
측정 — 사전등록 불요). 205 bars, vision on/off × {160×90, 320×180, 640×360} × {32, 64, 128} envs,
셀당 별도 프로세스, warmup 50 제외 250 step 계시. RTX 3070.
원자료 `results/navrl_camera_cost/cells.jsonl` (12 cells).

| vision | res | envs | ms/step | smi VRAM |
|---|---|---:|---:|---:|
| off | 160×90 | 128 | 88.2 | 5,487 MiB |
| on | 160×90 (현재) | 128 | 109.2 | 5,677 MiB |
| on | **320×180** | 128 | **117.3** | **6,294 MiB** |
| on | 640×360 | 128 | **OOM FAIL** | — |
| on | 640×360 | 64 | 100.8 | 6,931 MiB |

관찰: torch peak은 수백 MiB뿐이고 **VRAM의 주인은 Isaac Gym 자체 버퍼**(torch 밖) — smi 차이가
진짜 지표다. OOM 셀 teardown에서 Warp error 700 스팸(1,026줄)은 실패 셀 정리 과정이며 성공 셀
데이터와 무관.

### 판정 (계획 §3 결정 규칙 적용)

- **640×360 × 128 envs 불성립** → 전면 인상 경로 폐기.
- 320×180 × 128 envs는 성립(+7.4 % step, +617 MiB)하나 각해상도 2.5 px@20 m로 **탐지 문턱
  (2–2.5 px)은 넘지만 형상 신뢰(8–10 px)에는 미달**.
- **협시야 이중 스트림을 기본 경로로 채택**: 광각 320×180@87°(탐지) + 협시야 @20°(형상/식별,
  160×90이면 6.8 px, 320×180이면 13.6 px@20 m). 두 번째 소형 스트림 비용은 vision-on 증분
  (128 envs에서 +21 ms/+190 MiB)과 동급으로 추정 — S3 설계 시 실측.

### 사용자 결정 2건 (질의 완료)

- **S1 shadow-mode 승인** (판정 경계 30/60 % 포함) → `docs/prereg_2026-09-03_s1_structure_fix_shadow.md`
  초안 작성 완료, 구현 착수.
- **S2 표적 visual은 우리 quad mesh 재사용** — 현재 표적 visual이 반지름 0.05 m 구체(RGB에 드론
  형상 없음)라는 확인에 따른 결정. 디코이 UAV도 동일 mesh + 다른 색으로 시작.

## 2026-09-03 — S1 shadow-mode 구축: M1 PASS, 4셀 측정 시작

사용자 승인(shadow-mode 설계 + 판정 경계 30/60 %, S2 표적 mesh는 quad 재사용)에 따라 S1을
구현하고 측정에 들어갔다. 사전등록 `docs/prereg_2026-09-03_s1_structure_fix_shadow.md`.

### 구현

- `shadow_association.py` (신규): GPU 4-연결 CC(반복 max-전파, fixpoint 조기종료) +
  희소 후보 통계(top-K=5, count/u/v/depth) + `ShadowAssociator`(별도
  `BatchedConstantVelocityTracker` 인스턴스, 대각근사 Mahalanobis χ²(3)=11.345 게이트,
  init=argmax count). 단위테스트 6개(분리 blob·L자·대각 분리·순위·top-K 절단·입력 불변) PASS.
- `navrl_perception.py`: `NAVRL_S1_SHADOW=1` 시 4개 훅 — init(fail-closed:
  detect_decoupled·latency≠0 거부), raw mask 스냅(라이브 in-place gating 이전 clone),
  tracker.step 직후 shadow step(동일 pose lift), diagnostics 4키. 라이브 경로 무변경.
- `navrl_task.py`: `_record_s1_shadow_frame`(라이브 lock recorder와 동일 GT·반경, N=0이면
  distractor 거리 +inf) + `_s1_shadow_payload`(init/tracking 분해 포함) + export.
- `tests/test_navrl_distractors.py`의 `_solid_obstacle_offset` 사용처 meta-test가 신규 reader를
  잡았다 — 테스트가 요구하는 "명시적 결정"으로 합법 reader 2개(distractor-only 슬라이스 콤마
  패턴 동일)로 갱신. 953개 중 951 PASS.
- pre-existing 실패 2건 확인(클린 HEAD 재현): corrected-nonoverlap heldout 계약 테스트 —
  braking_route_v3 스레드의 미수확 체크포인트/env_object_config 핀 드리프트. 그 스레드 병합
  과제 소관, 본 작업에서 불수정.

### 실행 기반: envelope closed-env 재사용에서 드러난 것 2건

- `tools/run_navrl_s1_shadow.py`: envelope의 `evaluation_env()`를 임포트 재사용, 오버라이드
  4필드(seed 481, result dir, `NAVRL_S1_SHADOW`, shared source bundle). **seed479 공유 번들의
  `repository_root=/home/joshuali/MOTAR`(1650 Ti 절대경로)** 때문에 이 기계에서 manifest 검증이
  구조적으로 불가 → S1 전용 신선한 번들을 스윕이 생성하게 함(사전등록 §2에 명시).
- M1 첫 판정 FAIL은 **비교기 결함**이었다: npz 파일 해시에 덤프 자기참조 필드
  (`run_obs_dump_path`, `run_pid`)가 포함돼 구조적 불일치. 배열 단위 비교로 **obs 9,728×898
  전 프레임 비트 동일** 확인 후 canonical digest(자기참조 2필드 제외)로 정정(사전등록 §5에
  측정 전 정정으로 기록). 재판정 **M1 PASS** (off/on digest 동일).

### 스모크 미리보기 (50 ep, 게이트 아님 — 본 측정은 2,049 ep×4셀 진행 중)

online FTLR 93.55 % / shadow 95.04 %, shadow init-false 92.99 %·tracking-false 95.15 %.
기제 관찰: **init=argmax count가 픽셀 큰 디코이(147–181 px vs 표적 2–5 px)를 사실상 항상
선택하고, 게이트는 그 잘못된 track을 충실히 유지한다.** 정적 디코이는 항상 보이므로 track이
만료되지 않는다. 사전등록 예측 2("초기화 오선택은 남는다")의 극단형이며, 규칙은 등록대로
유지한다. 본 측정 결과는 별도 항목으로.

## 2026-09-03 — S1 판정: RECOGNITION_DOMINANT (shadow FTLR@n5 = 92.05 %)

사전등록 `docs/prereg_2026-09-03_s1_structure_fix_shadow.md`의 본 측정 완료 (seed 481, 3070,
2,049 ep/cell, 70 bars, v7). `results/navrl_s1_shadow_seed481/summary.{md,json}`.

| cell | online FTLR | shadow FTLR | shadow init-false | shadow tracking-false | shadow visible |
|---|---:|---:|---:|---:|---:|
| v7_n0 | (기록 없음, 설계상) | 10.58 % | 30.26 % | 9.93 % | 56,130 |
| v7_n1 | 60.63 % | 58.16 % | 65.45 % | 57.89 % | 61,820 |
| v7_n3 | 83.68 % | 84.64 % | 85.48 % | 84.61 % | 79,038 |
| v7_n5 | 90.71 % | 92.05 % | 92.29 % | 92.04 % | 73,258 |

**verdict_rq0 = RECOGNITION_DOMINANT** (등록 경계: <30 % STRUCTURE / >60 % RECOGNITION).
shadow 92.05 % ≥ online 90.71 % — connected-component 다중 후보 + χ² 게이팅이라는 자료구조
수정은 FTLR을 **1픽셀도 줄이지 못했다**(오히려 +1.3 pp). RQ0의 답: 90 %대 오추적의 주인은
단일-중심점 붕괴가 아니라 **색-단독 특징의 인식 실패**다.

### 사전등록 예측 대조

1. "정적 디코이라 추적 프레임 오류는 크게 감소" — **기각.** tracking-false 92.04 % ≈
   init-false 92.29 %. 기제: init=argmax count가 픽셀 큰 디코이를 선택하면 게이트는 그 track을
   충실히 유지하고, 정적 디코이는 항상 보이므로 track이 만료되지 않는다. 게이팅은 잘못된
   초기 선택을 **고착**시킨다(스모크에서 관찰한 기제가 본 측정에서 확인됨).
2. "초기화 오선택은 남는다" — 확인 (n5 init-false 92.29 %).
3. "N=0 shadow ghost ≈ online ghost" — **비교 불능(설계 확인만).** envelope 라이브 recorder는
   N=0에서 distractor_lock 블록 자체를 기록하지 않아 동일-프레임 online 비교치가 없다.
   shadow 단독 수치(FTLR 10.58 %, tracking 9.93 %)는 낮은 수준으로 무해 방향과 부합하나
   sanity 판정으로 채택하지 않는다.

부수 관찰(게이트 아님): shadow visible_frames(73,258) < online visible(131,378) at n5 —
분모 정의가 다르다(shadow는 자체 연관 성공 프레임). 셀 간 비교는 shadow 열 안에서만 유효.

### 함의

- S3(형상 detector)가 주 서사로 확정 — "구조를 고쳐도 색으로는 안 된다"의 정량 근거 확보.
- S4의 시간 모델도 **초기 선택이 틀리면 시간 누적이 오류를 고착시킨다**는 본 측정의 기제를
  직접 겨냥해야 함(색-단독에서는 게이팅·smoothing이 무력).
- 다음 행동은 사용자 diff 검토 후 커밋 → S2(데이터셋: quad-mesh 표적 visual 교체 등) 착수 여부
  사용자 확인.
## 2026-09-04 — Phase 1 구축: 깊이 잡음 모델 차수, M1 PASS, 3셀 측정 시작

사전등록 `docs/prereg_2026-09-04_depth_noise_model_order.md`. 문헌 조사(아래 별도 항목)에서
나온 결론 — 실데이터 detector + 오차모델 동정으로의 재편 — 이 정당한가를 가장 싸게 판정하는
게이트. 학습 없음, 기존 체크포인트(ref5in ep1900, sha `197ea269...`)를 다른 오차모델 아래에서
평가만 한다.

### 발견: 우리 sigma_r은 실제 스테레오 물리와 차수가 다르다

현재 `sigma_r = 0.04 + 0.012*r + 0.15/sqrt(px)` — 거리에 **1차**.
Intel 공식 `RMS = D^2 * subpixel / (fx * baseline)` — 거리에 **2차**.

두 팔은 하한과 산탄잡음 항을 공유하므로 유일한 차이는 거리 항이고, 교차점은 `0.012/c`:
**D455 6.37 m, D435 3.35 m**. detector 사거리 20 m이므로 **6.4 m 이상 전 구간에서 현재 모델이
낙관적**이다. 20 m에서 sigma_r은 linear 0.386 m vs stereo-D455 0.900 m vs stereo-D435 1.578 m.

sigma_lat(`0.03 + r/detect_fx`)은 **건드리지 않았다** — 방위오차 x 거리이므로 1차가 구조적으로
옳고, detect_fx를 쓰는 것도 옳다. 틀린 항만 고친다.

**모델링 결정(사전등록에 고정)**: 스테레오 항의 초점거리는 **센서의 정합 해상도**(848x480,
fx=447)를 쓰고 detect_fx(160x90에서 84.3)를 쓰지 않는다. 실기에서 깊이는 카메라 내부에서 센서
해상도로 계산되며 우리가 검출용으로 다운샘플하는 것과 무관하다. detect_fx를 쓰면 20 m 오차가
5배 부풀고, 우리 다운샘플링이 센서의 깊이 추정을 열화시키는 것처럼 모델링하게 된다.

### 구현과 M1

- `navrl_task_config.py`(class perception): `NAVRL_DEPTH_NOISE_MODEL`(기본 `linear`) +
  베이스라인/서브픽셀/fx 노브. **기본값이 현행이므로 기존 결과·체크포인트·영수증은 불변.**
- `navrl_perception.py`: 거리 항만 분기. 알 수 없는 모드는 `ValueError`(조용한 무시 금지).
- `tests/test_navrl_depth_noise_model.py` 10개 PASS. **M1**: 노브 미설정 시 sigma_r이 변경 전
  공식과 `torch.equal` 비트 동일((r, px) 격자 401x7). M2: sigma_lat 무변경, 스테레오 계수가
  detect_fx로 만들어지지 않음을 소스에서 확인.

### 초안 정정 (측정 전)

초안은 교차점을 "약 12 m"로 적었다. 그 값은 우리 **전체** sigma_r을 Intel의 **맨** 공식과
비교한 것으로, 구현된 두 팔의 차이가 아니다. 공유 항을 소거한 올바른 교차점은 6.37 m이며
**낙관 구간은 초안이 적은 것보다 넓다**. M1 단위테스트가 이 오류를 잡았다. 판정 경계·측정
조건 무변경.

### 측정 분해능을 판정 규칙에 반영

capture ~0.669, n=2,049에서 두 팔 차이의 95 % CI 반폭이 **약 2.9 pp**. 그래서 애초 구상한
"2 pp 미만이면 둔감"은 잡음 바닥보다 작아 성립하지 않는다. 판정을 CI 기반으로 세우고
`INCONCLUSIVE` 칸을 명시적으로 두어, CI가 넓게 나온 결과가 다른 칸에 억지로 들어가지 않게 했다.

`VARIANCE_INSENSITIVE`의 해석 문구도 사전등록에 못박았다: **"오차모델이 무의미"가 아니라
"PEM의 값어치가 분산이 아닌 성분(누락검출·오검출·편향)에 있다"**. 우리는 오검출의 효과를
이미 안다(디코이 실험 -55.5 pp). 이 문구가 없으면 이후 오검출 성분에서 큰 효과가 나왔을 때
결과를 사후 재해석하게 된다.

셀: linear(대조) / stereo_d455(주) / stereo_d435(스트레스), N=0 distractors(분산 효과를
오표적 lock과 분리), 70 bars, 2,049 ep, seed 487, 3070. 결과는 별도 항목으로.

## 2026-09-04 — Phase 1 판정: VARIANCE_INSENSITIVE, 예측 1 기각

`results/navrl_depth_noise_order_seed487/summary.{md,json}`. seed 487, 3070, N=0, 70 bars,
2,049 ep/cell, 체크포인트 ref5in ep1900.

| cell | 20 m sigma_r | capture | crash | timeout |
|---|---:|---:|---:|---:|
| linear (대조) | 0.386 | 68.23 % | 21.91 % | 9.86 % |
| stereo_d455 (주) | 0.900 | 68.57 % | 21.23 % | 10.20 % |
| stereo_d435 (스트레스) | 1.578 | 70.77 % | 20.06 % | 9.18 % |

**verdict_rq = VARIANCE_INSENSITIVE.** 주지표 `linear - stereo_d455` = **-0.34 pp**,
95 % CI [-3.19, +2.51] — 상한이 등록 경계 5 pp 미만이므로 큰 효과를 배제할 수 있다.

**사전등록 예측 1(단조 감소) 기각.** 20 m 잡음을 2.3배(D455), 4.1배(D435)로 키웠는데 capture는
오히려 **상승**했다(68.23 -> 68.57 -> 70.77). 예측 2(주저 -> timeout 상승)도 성립하지 않는다
(9.86 -> 10.20 -> 9.18).

부지표는 모두 CI가 0을 포함해 개별로는 유의하지 않다(`linear - stereo_d435`: capture
-2.54 pp CI[-5.36,+0.28], crash +1.85 pp CI[-0.64,+4.35], timeout +0.68 pp CI[-1.11,+2.48]).
다만 세 셀에 걸쳐 capture 단조 상승 + crash 단조 하락이라는 **방향의 일관성**은 있다.
과대 해석하지 않되 기제 가설로는 기록한다: 가정 R이 작아 KF가 측정을 과신하고 있었고,
R을 키우자 트랙이 평활해졌다. 즉 우리 필터는 **과신 쪽으로 잘못 맞춰져 있었다.**

### 이 결과가 허용하는 해석과 허용하지 않는 해석

사전등록 4절에 결과 이전에 못박은 문구를 그대로 적용한다: VARIANCE_INSENSITIVE는
"오차 모델이 무의미하다"가 **아니라** "PEM의 값어치가 분산이 아닌 성분에 있다"는 뜻이다.

- **기각된 것**: "현재 정책이 낙관적 오차 모델 위에 서 있다"는 내 서사. sigma_r의 차수가
  틀렸다는 것은 여전히 모델에 대한 사실이지만, **이 정책은 그것에 무관하다.**
- **기각되지 않은 것**: 인지 오차 일반의 중요성. 이미 측정되어 있다(디코이 envelope,
  capture 68.1 % -> 12.6 %, -55.5 pp).

### 세 실험이 같은 결론으로 수렴한다

| 무엇을 바꿨나 | capture 효과 |
|---|---:|
| 자료구조 (다중 후보 + chi^2 게이팅) — S1 | 없음 (FTLR +1.3 pp) |
| 거리 측정 분산 (2.3배, 물리적으로 옳은 차수) — Phase 1 | 없음 (-0.34 pp, CI 상한 2.51) |
| **어느 물체를 lock 하는가 — distractor envelope** | **-55.5 pp** |

**구속 조건은 측정 품질이 아니라 물체 동일성(identity)이다.** 측정을 더 정밀하게 해도,
후보를 더 잘 관리해도 달라지지 않는다. 무엇을 표적으로 볼 것인가만이 문제다.

이는 사용자가 처음 제기한 직관("드론 형상 인식 문제로 재정의해야 한다")을 세 갈래 측정으로
뒷받침한다. 다만 그 인식기를 **우리 시뮬 이미지로 학습할 수는 없다**(문헌: 일반 시뮬 학습
detector는 실제 저조도에서 mAP 37.2 %; 우리 렌더러는 그보다 열악하다 — 상수색 해석적 구,
40x24 배경, 텍스처/조명 없음).

### 다음 게이트 수정

분산 항은 끝났다. 다음에 검증할 성분은 **누락검출의 시간상관 dropout과 오검출률**이며,
분산과 달리 이들은 우리가 이미 큰 효과를 관측한 축이다. 별도 사전등록으로 다룬다.

## 2026-09-04 — Phase 2 착수: 실데이터 확보, 라이선스 감사, 계획 문서 무효화

### 계획 문서 무효화 기록 (CLAUDE.md "기각된 가설도 반드시 기록")

`docs/plans/perception_shape_temporal_redesign_2026-09-03.md`와
`docs/SAM3_PERCEPTION_VERIFICATION_PLAN_2026-09-03.md` 상단에 SUPERSEDED 고지를 넣었다.

**확증된 것**: 문제 재정의("빨간 픽셀 찾기"가 아니라 물체 동일성). 세 갈래 측정이 수렴 —
자료구조 +1.3 pp, 거리 분산 -0.34 pp, 오표적 lock -55.5 pp.

**폐기된 것**: 그 인식기를 **우리 시뮬 이미지로 학습**한다는 실행 경로(S2~S6). 사유 둘:
① 표적에 형상 정보가 물리적으로 없다 — 반지름 0.15 m 해석적 구에 상수색, 디코이 3종 중 하나는
같은 반지름 구, 배경은 40x24 depth 업샘플(텍스처·조명 없음), 저장소에 쿼드로터 메쉬 부재
(우리 기체 visual도 `sphere radius="0.05"`). **S2의 "quad-mesh 재사용"은 애초에 실행 불가능한
선택지였다.** ② 일반 시뮬 학습 detector는 실제 저조도에서 mAP 37.2 %(실사진 기반 96.4 %,
Ning et al. *Unmanned Systems* 2024)이고 우리 렌더러는 그보다 열악하다.

살아남은 것: KF/신경망 역할 분리, episode-level split, hard negative 설계. 폐기된 것은
**데이터를 어디서 얻는가**이지 **무엇을 배워야 하는가**가 아니다.

### 라이선스 감사 — 이것이 설계 제약이다

라이선스가 불명확한 데이터로 학습하면 게재 단계에서 무효가 될 수 있으므로 전수 확인했다
(2026-09-04, 링크 직접 probe). 전문은 `README.md` *External data* 절과
`docs/status/index.html` `05 · EXTERNAL DATA`.

- 안전: NPS-Drones **BSD-3**, Det-Fly **MIT**, DUT Anti-UAV **Apache-2.0**, AOT **CDLA-Permissive**
- 차단: Drone-vs-Bird(공개 링크 없음 + DUA 서명), **FL-Drones(라이선스 모순 — EPFL은 공개
  링크를 두는데 후속 논문 저자는 "저자 허락 필요"라고 명시; 문구 부재 = 기본 저작권)**
- 규모 초과: ARD-MAV 14.6 GB zip, ARD100 Baidu 전용, AOT 13.4 TB
- **전염 위험**: ARD100 코드 GPL-3.0, `ultralytics/yolov5` **AGPL-3.0** — 그 위에 만든 코드를
  공개하면 우리 코드도 AGPL. 아키텍처 선택 시의 실제 제약이다.

### 확보 현황

- **GLAD 사전학습 가중치 확보**: `yolov5s_GLAD.pt`, 로드 검증 완료 — YOLOv5s, **7,022,326
  파라미터**, 단일 클래스 `Drone`, stride [8,16,32], ARD-MAV 학습. TensorRT `.engine`은 하드웨어
  종속이라 사용 불가. 레포에 **LICENSE 파일이 실제로 없다**(README 배지만) — 측정에는 쓰되
  재배포·인용은 위험.
- **NPS-Drones**: BSD-3 원문 확인, 2.04 GB 다운로드 중. 어노테이션(v2) 먼저 받아 분석 완료 —
  50클립 / 박스 72,131 / 고유 프레임 52,566 / 트랙 246. 등가 한 변 `sqrt(area)` 중앙값 **18.1 px**,
  p5 9.5 px, **13.6 %가 12x12 px 미만**. 우리 협시야 320x180 구성의 20 m 표적(11.3 px)과 같은 영역.

### 환경 격리 — aerialgym conda 환경은 건드리지 않았다

yolov5는 pandas/ultralytics를 요구하는데, 영수증에 `python_environment_manifest`가 기록되고
gate-0가 검사하므로 canonical 환경에 패키지를 넣으면 계보가 흔들린다. `--system-site-packages`
venv(`datasets/detenv`)로 torch만 공유하고 의존성은 venv에만 설치했다. conda 환경에 `pandas`가
없음을 사후 확인했다. 함정 하나: `yolov5/models/common.py`가 import 시점에
`os.system("pip install -U ultralytics")`를 실행해 무한 대기한다 — 명시적 선설치로 회피.

### 저장 공간

여유가 14 GB뿐이어서 정리했다: CUDA 설치 deb 2개(5.2 GB, `/usr/local/cuda-11.7` 설치 완료 확인 후)
+ Chrome 캐시(1.7 GB) + conda `airsim` 환경(5.5 GB) + `workspaces/airsim`(0.76 GB) 제거 →
**여유 26 GB**. pip 캐시(7.3 GB)는 사용자 요청으로 보존. 학습 체크포인트는 `.pth` 963개 8.0 GB이고
커밋된 결과가 참조하는 것은 고유 16개뿐이지만, 이미 gitignore된 체크포인트 소실로 테스트 2개가
깨진 전례가 있으므로 **삭제하지 않았다**.

### 다음

`tools/eval_air2air_detector_zeroshot.py`로 GLAD 가중치를 NPS에 **교차 데이터셋 zero-shot**
평가한다(ARD-MAV 학습 -> NPS 테스트). 판정 질문: 공개 가중치로 충분한가, 아니면 학습이 필요한가.
크기 구간(<8 / 8-12 / 12-20 / 20-32 / 32+ px)과 IoU 0.3은 결과를 보기 전에 코드에 고정했다 —
8 px는 Johnson recognition 문턱, 12 px는 우리 20 m 표적 크기다.

## 2026-09-04 — GLAD 가중치 교차 데이터셋 zero-shot: 학습을 건너뛸 수 없다

`results/air2air_zeroshot/glad_on_nps_*.json`. ARD-MAV 학습 GLAD YOLOv5s를 **NPS-Drones**에
zero-shot 평가(교차 데이터셋). 시뮬레이터·체크포인트 무관, 실제 이미지만 읽는다.

### 결과 (1,840 프레임 / GT 2,650 박스, IoU 0.3)

| imgsz | P | R | F1 | AP |
|---:|---:|---:|---:|---:|
| 640 (GLAD 학습 크기) | 0.373 | 0.067 | 0.113 | 0.030 |
| 1280 | 0.134 | 0.152 | 0.143 | **0.045** |

크기 구간별 recall (등가 한 변):

| <8 px | 8–12 px | 12–20 px | 20–32 px | 32+ px |
|---:|---:|---:|---:|---:|
| 0.316 | **0.419** | 0.186 | 0.046 | 0.023 |

**recall이 크기에 대해 뒤집혀 있다** — 작은 표적이 잘 되고 큰 표적이 안 된다. 하네스 버그를
의심해 셋을 확인했다: ① 프레임 시크 정확도(순차 읽기와 픽셀 차 0.000) ② 최대 GT 박스
프레임의 예측 직접 비교 ③ 예측 박스 크기 분포. 결론은 **버그가 아니라 실제 스케일 도메인
시프트**다:

- 예측 박스 등가 한 변: 중앙값 **8.2 px**, p95 17.6 px, 최대 23.9 px, **32 px 초과 0개/187**
- 즉 이 가중치는 큰 박스를 **낼 수 없다**. ARD-MAV 평균 물체가 0.02 %(≈9×9 px)이므로 박스
  회귀가 작은 스케일에 고정돼 있다. GT 141×111 px에 예측 10×7 px가 나온다.

### 정확한 해석 — "공개 가중치가 나쁘다"가 아니다

GLAD 논문의 **자체 ablation에서 외형 단독 recall이 0.17**이다. 우리가 교차 데이터셋에서 측정한
외형 단독 recall은 **0.152**로 사실상 같은 수준이다. 공개된 `.pt`는 **외형 분기 하나**이고,
레포가 명시한다: *"the full codes with Kalman Filter, Adaptive Search Region, and other codes
will be published in the future."* 즉 AP 0.80을 만드는 **움직임 융합과 지역 크롭 재탐지는
공개되지 않았다.**

→ **학습을 건너뛸 수 없다.** 이유는 가중치 품질이 아니라 **신호를 나르는 부분이 배포되지 않았기**
때문이다. 그리고 그 부분(ego-motion 보상 + 움직임 융합)은 우리가 depth와 자기운동을 정확히
갖고 있으므로 직접 만드는 편이 오히려 유리하다(호모그래피 근사가 시차에서 깨지는 문제를 우회).

### 공정성 확인

GLAD 원 파이프라인의 입력은 **640**이다(`detector1_trt.py: INPUT_W=INPUT_H=640`). 처음 1280으로
돌린 것은 불공정했으므로 두 크기를 모두 보고한다. 640이 오히려 더 나쁘다(AP 0.030). 또한
`detector2`(크롭 재탐지)와 `MOD2`(움직임)는 실행하지 않았다 — TensorRT 엔진이 하드웨어 종속이고
`.pt`로 제공되는 것은 전역 외형 detector뿐이다.

### 한계

단일 데이터셋(NPS) · IoU 0.3 고정 · 외형 분기 단독 · 크기 구간과 IoU는 결과 이전에 코드에
고정했다(`tools/eval_air2air_detector_zeroshot.py`). 라이선스: NPS는 BSD-3(원문 확인),
GLAD 가중치는 **LICENSE 파일 없음**이므로 측정에만 쓰고 재배포하지 않는다.

## 2026-09-04 — 정정: -55.5 pp는 판정 지표가 아니라 교란된 보조 수치다

커밋 전 문서 검토에서 발견해 정정한다. 위 항목들(2026-09-04 Phase 1 판정, Phase 2 착수)과
`fcc71a0` 커밋 메시지가 distractor envelope의 효과를 **"capture -55.5 pp (68.1 % -> 12.6 %)"** 로
적었고, 이를 S1(shadow FTLR +1.3 pp)·Phase 1(capture -0.34 pp)과 **같은 표에 나란히** 놓았다.
셋을 동등한 증거처럼 제시한 것은 **과장이다.**

원 출처가 명시한다
(`results/navrl_detector_distractor_envelope_seed479/summary.md`):

> "capture/crash/timeout은 원값이며 **판정에 쓰지 않는다**."

그리고 §L5가 이유를 적는다: distractor가 다섯 코드 경로에서 자유 공간으로 남아 있어
**distractor 충돌이 미귀속 contact로 기록**되고 정적 goal이 distractor 안에 놓일 수 있다.
즉 68.13 % -> 12.64 %는 **방향은 명확하지만 크기가 교란된 값**이다.

- envelope의 사전등록 판정 지표는 **FTLR**이고, v7 N=5에서 **90.27 %**다. 이 값은 깨끗하다.
- 세 실험 수렴 서사(구속 조건 = 물체 동일성)는 **바뀌지 않는다.** 근거가 capture 원값에서
  FTLR로 바뀔 뿐이며 오히려 더 단단해진다.

수정 범위: `README.md` 인지 절과 `docs/status/index.html` `04 · PERCEPTION` 표를 FTLR 기준으로
고치고 교란 사유를 본문에 명시했다. **이미 커밋된 `fcc71a0`의 메시지와 그 이전 WORKLOG 항목은
고치지 않는다**(이력 재작성 금지) — 이 항목이 그에 대한 정정 기록이다.

교훈: 다른 실험의 수치를 인용할 때 **그 실험이 그 수치를 판정에 썼는지** 먼저 확인한다.
보조 보고용 원값을 판정 지표와 같은 표에 놓으면 독자는 동등한 증거로 읽는다.

## 2026-09-04 — 안전필터 선행연구: riskcap은 재발견이다 (두 겹으로)

`docs/prereg_2026-09-04_contact_corridor_forensics.md` §5c에 요약. 증거등급을 붙여 조사했다
(A: 원문에 수치 명시 · B: 그림/인접문에서 추론 · C: arXiv only · D: 벤더/코드/특허).

### 우리 것은 재발견이다

**(1) 산업 매니퓰레이터 안전** — Zanchettin & Rocco, IROS 2013 (A, 원문 확인):

> "Let δ ∈ [0, 1] be a scalar quantity adopted to kinematically scale the trajectory in time...
> the robot has to maintain the programmed path, while the traversing speed can be reduced"

스칼라 하나로 크기만 조정하고 경로 보존 — 우리 구조와 동일. 용어는 **trajectory scaling /
path-consistent safety**이며 ISO 10218 / ISO/TS 15066의 **Speed and Separation Monitoring**
계열이다. **이 인용을 빠뜨리면 매니퓰레이터 안전 리뷰어에게 걸린다.**

**(2) ROS 2 Nav2** — `nav2_collision_monitor`의 approach 동작(D, 소스 확인):
`safe_vel = velocity * (TTC / time_before_collision)`, 소스 주석이
*"Apply the same ratio to all components to **preserve curvature**"*. 맵 없음 · raw scan ·
크기만 조정 · 곡률 보존 — 사실상 동일하고 **이미 출하돼 있다**. 다만 **출판된 평가가 없다.**

### 초안 주장 하나 기각

1차 조사는 "0이 아닌 하한을 일부러 두는 사례가 없다"고 했다. **틀렸다.** Regulated Pure Pursuit
(Macenski et al., *Autonomous Robots* 47, 2023, A)는 `regulated_linear_scaling_min_speed =
0.25 m/s`를 기본값으로 둔다. 같은 논문이 **선형 램프를 지수·이차보다 의도적으로 선택**한
근거도 준다("exponential and quadratic ... far too significantly penalized proximity").

### 그래도 남는 니치 (2차 조사 결론)

쿼드로터에서 ① 맵 없이 raw depth/LiDAR clearance의 닫힌 형식 함수로 `v_max`를 정하고
② **명령 방향을 보존**하며 ③ 동일 명목속도에서 with/without ablation을 낸 결과는 **없다**.
가까운 넷이 각각 하나씩 빠진다: Zhao RA-L'24(맵 기반, 수치 그림뿐) · Ryll ICRA'19(cost이지
cap 아님) · Falanga RA-L'19(공식은 맞으나 분석 전용) · DWA'97(지상, 방향 동시탐색).

### 반드시 인용·비교해야 할 것

- **Zhao, Wu, Chen, Gao, "Learning Speed Adaptation for Flight in Clutter," IEEE RA-L 2024**
  (arXiv:2403.04586) — 최근접 이웃. RL 외부루프가 스칼라 `v†`를 EGO-Planner에 부과하므로
  실질적 magnitude-only. 차이는 **맵 기반**.
- **Zhang et al., arXiv:2602.08653 (2026, ZJU FAST Lab)** — 같은 플랫폼·같은 밀집 환경이고
  **NavRL을 벤치마크로 쓴다**(NavRL 3/5/7/9 m/s에서 43.12/5.00/3.12/0 %). 우리가 진 ablation을
  그들은 이겼다(92.50 % vs 단순 baseline 87.08 %). 동시에 **우리 노출시간 기제를 말로 적어놓은
  유일한 문헌**이며 이름까지 붙였다: **"constraint-induced reachability phenomenon"**.
  단 그들의 실패 양태는 **stagnation이고 collision이 아니다** — 노출 기제를 **충돌률**에
  귀속시킨 문헌은 없다. 우리 stopcap 결과가 바로 그 귀속이다.
- Hsu/Hu/Fisac, *Annual Review* 2024 — **Perfect Safety Filter** 조건 2가 우리의 "상한 아래
  요청은 손대지 않음"과 동일. 같은 문헌이 정지 안전집합의 무용함을 명시해 우리 floor를
  정당화한다("some hard-to-please customers may return the robot on the basis that it doesn't
  do anything").
- Fox/Burgard/Thrun 1997 §2가 방향·속도 분리를 **"무한한 힘을 낼 수 있을 때만 정당하다"**고
  공격한다. 답변("방향은 clutter를 이미 본 학습 정책이 정한다")을 논문에 명시해야 한다.

### 부수 발견

- 항공 정본 두 법칙(Falanga RA-L'19, Loquercio *Sci. Robot.* 2021 §S5)은 **제동이 아니라 회피
  법칙**이다: `v = s/(τ + t_maneuver)`. 우리 stopcap은 지상 계열 제동 법칙을 비킬 수 있는
  비행체에 적용한 것 → **stopcap 부진의 경쟁 가설 B**(사전등록 §5b-2에 기록).
- 우리 stopcap은 **교과서 DWA보다 엄격**하다 — DWA 원논문에 reaction/latency 항이 아예 없다
  (단어 전수 확인).
- EGO-Swarm Table II: 밀도 0 -> 0.42 obs/m²에서 평균 속도 1.55 -> 1.61 m/s로 **평평** —
  주요 플래너에 clearance 감속이 없다는 직접 증거.
- Loquercio가 우리 기제를 열린 문제로 지목: *"strong variations of the instantaneous flying
  speed as a function of the obstacle density ... resulting in intractable sampling."*
- 안전필터가 단순 baseline을 못 이긴 **정직한 ablation을 문헌에서 찾지 못했다**(검색어 5종).
  우리 Q1 null(riskcap-fixed2p0 +0.40 pp, CI [-1.98,+2.78])은 그래서 출판 가치가 있으나,
  **부정 결과를 요점으로 삼을 때만**이다.

### 명명 규칙 (동결)

**"direction-preserving speed governor"** 또는 **"magnitude-only (path-consistent) safety
filter with a liveness floor"**. 개입 방식은 saturation-type, 감시는 value-based.
**CBF·shield·"provably safe"로 부르지 않는다** — forward invariance도 recursive feasibility도
없다.

### 다음

접촉 기하 포렌식 사전등록 완료(범주 5개·우선순위·예측 5개 동결, 경쟁 가설 A/B 명시).
GPU 2 arm x 2,049 ep 대기.

## 2026-09-04 — 접촉 기하 포렌식 판정: 충돌의 77~78%는 회랑이 구조적으로 못 보는 곳에서 난다

사전등록 `docs/prereg_2026-09-04_contact_corridor_forensics.md`. seed 491, 3070, N=0 distractors,
70 bars, 2,049 ep/arm, 체크포인트 ref5in ep1900.
`results/navrl_contact_geometry_seed491/summary.{md,json}`.

### 결과 — 부딪힌 막대가 **접촉 1.0초 전**에 어디 있었나

| arm | crash | 접촉 | vertical_out | behind | **lateral** | **no_return** | in_corridor |
|---|---:|---:|---:|---:|---:|---:|---:|
| off | 21.23 % | 303 | **0.0 %** | 1.7 % | **57.1 %** | **20.1 %** | 21.1 % |
| riskcap | 18.35 % | 233 | **0.0 %** | 3.4 % | **58.4 %** | **19.7 %** | 18.5 % |

**구조적으로 감시 불가(lateral + no_return): off 77.2 %, riskcap 78.1 %.**
진짜 종방향 실패(in_corridor)는 **5건 중 1건**뿐이다.

### 사전등록 예측 대조

| 예측 | 결과 |
|---|---|
| 1. riskcap의 `IN_CORRIDOR` 과반 미만 | **성립** (18.5 %) |
| 2. `LATERAL`이 단일 최대 범주 | **성립** (57~58 %, 압도적) |
| 3. `VERTICAL_OUT` ≈ 0 | **성립, 정확히 0.0 %** (막대 높이 2.0 m) |
| 4. riskcap에서 `IN_CORRIDOR` 비중 감소 | **방향만 일치, 유의하지 않음** — +2.67 pp CI[-4.11,+9.44] |
| 7. `LATERAL`(명령) 일부가 `IN_CORRIDOR`(실제속도)로 재분류 | **기각** — 재분류가 **음수**(-38, -27) |
| 8. 회랑 내 막대 2개 이상이 과반 | **기각** — 13.2 % / 11.2 %, 평균 0.67~0.72개 |

(예측 5·6은 비접촉 프레임 기준선을 기록하지 않아 **평가 불가**. 다음 계측에 포함할 것.)

### 가설 판정

- **가설 C(회랑을 명령 방향에 그림) 기각.** 명령-실제 평균 각차는 29~33°로 작지 않지만, 기준을
  실제 속도로 바꾸면 `in_corridor`가 **오히려 줄어든다**(21.1→8.6 %, 18.5→6.9 %). 즉 실제 속도
  방향이 "더 옳은" 기준이 아니다. 회랑을 어느 벡터에 그리느냐는 문제의 핵심이 아니다.
- **가설 D(장애물 집합 축소) 이 작동점에서 기각.** 접촉 1초 전 회랑 안 막대는 **평균 0.67~0.72개**로
  1개도 안 된다. 2개 이상은 11~13 %뿐이다. Fraichard Property 4의 우려는 이론적으로 맞지만
  **이 밀도·이 속도에서는 지배적 기제가 아니다.**
- **빔 간격 사각**은 측정 전 산수로 배제했다(D_Det 8.13 m vs 정지거리 1.81 m, 구속 속도 5.50 m/s).
  `NO_RETURN` 20 %는 빔 사이로 빠진 것이 아니라 **사거리·가림으로 반환이 없는 방향을 자유로
  취급한** 결과다.
- **남은 것은 회랑의 폭 그 자체다.** 반폭 0.45 m는 4 m 전방에서 ±6.4°, 즉 360° 중 **3.6 %**만
  검사한다. 충돌의 57~58 %가 그 밖에서 났다.

### riskcap이 하는 일 — 그리고 하지 않는 일

접촉을 303 → 233건으로 **-23.1 %** 줄인다. 그런데 **구성비는 거의 변하지 않는다**
(lateral 57.1→58.4, no_return 20.1→19.7, in_corridor 21.1→18.5). 필터가 자기가 감시하는
종방향 위협을 특별히 더 잘 처리하는 것이 아니라, **전반적으로 느려져서 모든 범주를 고르게
줄인다.** 예측 4가 유의하지 않은 것이 이를 뒷받침한다.

이는 Q1 `MECHANISM_UNSUPPORTED`(riskcap - fixed2p0 = +0.40 pp, CI[-1.98,+2.78])와 정합한다.
riskcap의 이득은 정교한 해제 기구가 아니라 **감속 그 자체**에서 온다.

### 계측 정정 (측정 전, 스모크가 잡음)

초안은 **접촉 순간**의 기하를 쟀다. 그 시점엔 드론이 이미 막대 옆(중심간 ~0.5 m)이라 막대가
진행 방향의 정확히 옆에 놓이고 전부 `BEHIND`가 됐다 — 원인이 아니라 결과를 재고 있었다.
막대가 정적이므로 **드론의 과거 pose만 링버퍼**에 담아 **접촉 1.0초 전 기하를 정확히 재구성**하도록
고쳤다(근사 아님). 부딪힌 막대의 **식별**은 접촉 시점 최근접으로, **기하만** 과거에서 읽는다.
lookback 1.0 s는 2.5 m/s 정지거리 1.81 m(=0.72 s)를 덮는 값으로 사전등록에 고정. 판정 규칙·범주·
우선순위·예측은 무변경. 이력 부족 접촉은 집계 제외하고 개수를 보고했다(off 10, riskcap 4).

### 처방 — 문헌이 지지하는 순서

1. **감시를 전방향으로.** 회랑을 넓히는 게 아니라 버린다. LiDAR 점마다 제약(288 선형 제약 QP)
   또는 VO 방식. 57~58 %가 회랑 밖이므로 이것이 최대 항목을 직접 겨눈다.
2. **무반환을 자유로 취급하지 않는다.** 검증된 시스템 셋(Bajcsy 누적 `M_t`, RAPPIDS 피라미드,
   SUPER 가시성 다면체)이 **전부** 자유 공간을 센서 원점에서 **구성**한다. 무반환 광선은 아무것도
   아니라는 증거다. 이것이 `NO_RETURN` 20 %를 겨눈다.
3. 정지 판정을 **분해된 공간의 frontier**에서 (RAPTOR Eq. 6 / FLAP `C_sd`).

이 셋으로 이론상 **77~78 %를 겨눈다.** 남은 in_corridor 20 %가 진짜 종방향 문제다.

### 부록 — 빔 간격 문헌 공백, 1차 출처로 확정 (2026-09-04)

포렌식 부수 결과로 남기는 신규성 주장. 조사자가 아래를 **전부 원문에서 직접 확인**했다.

- **Bansal et al.** (ISSRE 2022 → AIAA SciTech 2024, arXiv:2312.02937)만이 "빔 간격 → 보장 탐지거리
  → 속도 상한" 사슬을 쓴다: `D_Det = E/(2·tan(Δθ/2))`, `D_Det ≥ D_stop`,
  `v_safe = √((a·L)² + 2a·D_stop) − a·L`. **에어택시 착륙** 논문이고 MAV 항법이 아니다.
- **Voxblox**(IROS 2017): 팽창은 `8.5 % + 0.3v`(v=voxel)뿐 — **센서 기하 항 없음**.
- **D-Map**(T-RO 2023): `ψ_I = max{d/R, ψ_lidar}`로 각해상도를 쓰지만 **depth image 크기 조정**
  용도이고, 보수성의 방향이 반대다 — *"If the LiDAR point lies outside the projected area, the
  occupancy state of the cell remains unknown."* 장애물을 넓히지 않는다.
- **Wavemap**(RSS 2023, arXiv:2306.01279): *"infinitely thin rays"* 가정의 앨리어싱을 **지적**하고
  각도 반폭 `τ_θ = 3σ_θ`를 쓰지만, **σ_θ를 빔 간격이 아니라 캘리브레이션·pose 불확실성으로 동기**
  하며 기본값이 `angle_sigma = 0`이다.
- **Xiao et al.**(ISPRS Annals 2017)만이 *"standard deviations are determined by the gaps between
  rays"*라고 쓴다 — 유일한 사례이나 **이동물체 검출용이고 계획·안전 용도가 아니며 닫힌 형식이 없다.**
- OctoMap · UFOMap · FIESTA: 각해상도 항 자체가 없다.

→ **거리 의존 빔 간격으로 장애물을 팽창시키는 논문은 없다.** 우리 값(Δθ=5°, 막대 0.71 m →
`D_Det` 8.13 m, 구속 속도 5.50 m/s)은 작지만 정확하고 미점유인 항목이다. 다만 **우리 2.5 m/s에서는
구속력이 없으므로 이번 충돌의 원인이 아니다** — 고속 운용을 논할 때의 기여로 남긴다.

미확인 1건: Fraichard & Kuffner(*Autonomous Robots* 32(3), 2012)의 *"no perceptual errors"* 가정
문장은 검색엔진 추출로만 확보했다. 인용하려면 도서관 사본이 필요하다.

## 2026-09-05 — (A) 진단 논문 계획 수립, 문서 재편 푸시

`docs/plans/diagnostic_paper_plan_2026-09-05.md`(134줄). 커밋 7개 원격 반영
(`dba9e00..58311c4`).

### 논문 축 결정: (A) 진단 우선, (B)는 A3 판정 후

주장 한 문장: **명령 방향을 보존하고 크기만 조정하는 속도 필터에서 충돌의 77~78 %는 그 필터가
감시하는 영역 밖에서 난다.** 더 엄격한 정지거리 법칙은 자기 안전모델을 만족시키면서 충돌을
늘렸고, 정교한 해제 기구는 상수 상한을 이기지 못했다.

부정 결과를 요점으로 삼는 구조이며, 조사에서 이를 지지하는 두 공백을 확인했다 — 안전필터가
단순 baseline을 못 이긴 정직한 ablation이 없고, 노출시간 기제를 **충돌률**에 귀속시킨 문헌도 없다.

### 없는 것을 기계로 확인했다

결과 JSON을 훑어 논문이 요구하는 지표의 유무를 판정했다. **있음**: 성공/충돌/타임아웃 분리,
충돌 원인별, 실행 속도, 개입률, 접촉 시 여유. **없음**: 궤적 전체 clearance 분포, 경로 길이,
필터 계산시간. 여기에 단일 시드(seed 491)와 외부 baseline 부재, 예측 5·6 평가 불가를 더해
결함 5개(D1~D5)로 정리했다.

### 단계와 중단 조건

A1 재현(seed 497) · A2 누락 지표 · **A3 SCP shadow(핵심)** · A4 외부 baseline(`dwa_arc`, `omni`) ·
A5 절제표 · A6 집필. 사람 약 3주, GPU 4.5시간, **재학습 없음**.

**A3가 이 계획의 무게중심이다.** 정책을 건드리지 않고 "SCP였다면 이 접촉이 사전 감지되었나"만
같은 프레임에서 세어, 논문을 "문제를 보였다"에서 "무엇을 고쳐야 하는지도 보였다"로 올린다.
활성 A/B의 비용과 실패 위험 없이 그것을 한다. 판정 경계 동결: 재분류율 ≥50 % `PRESCRIPTION_SUPPORTED`,
<20 % `INSUFFICIENT`, 사이는 `PARTIAL`.

A4에 **`omni`(방위 무관 전방향 최근접 정지거리)를 넣은 이유**는 E7의 교훈이다 — riskcap이
fixed2p0를 못 이겼으므로, SCP도 "그냥 다 보면 되는 것 아닌가"라는 가장 단순한 답을 먼저 이겨야
한다. 못 이기면 그것을 결과로 보고한다.

중단 조건을 결과 이전에 못박았다: A1 재현 실패 시 시드 5개로 늘리고 그래도 흔들리면 E2를
주장하지 않는다. A3가 `INSUFFICIENT`면 처방 절을 삭제하고 순수 진단으로 축소한다 —
**논문은 여전히 선다.**

### 문서 재편 (커밋 `58311c4`)

축척 그림 2장 신규(아레나 기하 1 px=0.05 m, 기체 1 px=1 mm). 질량·추력에서 운동 포락선이
유도되는 과정을 그림이 보이게 했다 — 1.20 kg / 모터당 9.6 N → TWR 3.26 → 45° 틸트 9.81 m/s² →
2.5 m/s에서 정지거리 1.81 m. 안전필터 논의의 그 숫자가 하드웨어의 귀결임이 보인다.

2026-08 PPT/논문 브리프 묶음 8개(약 2,100줄) 삭제 — 판정이 뒤집힌 뒤 쓰인 것들이고
`GENSPARK_PPT_BRIEF`는 `riskcap +5.82 pp`를 여전히 주장했다(현재 판정은 +0.40 pp, CI가 0 포함).
소스·테스트·사이트 잠금이 하나도 없음을 확인하고 지웠다.

**이미 깨져 있던 참조 2건 복구**: ① `docs/prereg_2026-08-13_detector_coupling.md`가 2026-08-20
통합 때 archive로 옮겨졌는데 소스 5곳의 경로 문자열이 갱신되지 않아 2주 넘게 끊겨 있었다 —
스텁으로 복구. ② `tests/test_status_site.js`가 `1b139b0`(내 커밋) 이후 실패 중이었다 —
인지 절을 다시 쓰며 `offline CPU` 문구를 지운 탓. 복구.

`docs/README.md` 색인 신설(82개 중 41개가 소스 잠금임을 기계 판정해 🔒 표시). CLAUDE.md의
`CRASH_TUNING_LOG` 참조 수 정정(4→3)과, 경고가 없던 `reference_platform_proposal_2026-08.md`
추가 — provenance-frozen이라 바이트 하나에 `exit 2`이고 커밋 `921fb1d`가 이미 8개 브랜치를 깼다.

### 미해결

- **브랜치**: CLAUDE.md는 `research/navrl-env`인데 실제 이력이 전부 `main`이라 main에 커밋·푸시했다
- **`SIM2REAL_3DAY_EXECUTION_PLAN.md`**: README가 아직 Track A의 "only next authority"라 부르나
  72시간 창이 열흘 지났다. 연구 방향 결정이므로 미처리

## 2026-09-05 — A1 판정 `REPLICATED`, A2 지표 확보, A3 구현

사전등록 `docs/prereg_2026-09-05_a1_forensics_replication.md`.
`results/navrl_contact_geometry_seed497/summary.{md,json}`.

### A1 — 두 시드 모두 게이트 통과

| arm | lateral+no_return (seed 497) | 허용 구간 (seed 491 CI) | seed 491 |
|---|---:|---|---:|
| off | **75.2 %** | [72.5 %, 81.9 %] | 77.2 % |
| riskcap | **76.3 %** | [72.8 %, 83.4 %] | 78.1 % |

**`verdict_replication = REPLICATED`.** E2("충돌의 77~78 %가 회랑 밖")를 논문에 낼 수 있다.

부수 지표도 일관된다 — `VERTICAL_OUT`이 두 시드 모두 **정확히 0.0 %**, 가설 C 재분류가 두 시드
모두 **음수**(−26/−29, seed 491은 −38/−27), 가설 D 회랑 내 막대 평균 0.69~0.74개(491은 0.67~0.72).
**세 기각 판정이 재현됐다.**

| 지표 | seed 491 off / riskcap | seed 497 off / riskcap |
|---|---|---|
| lateral | 57.1 / 58.4 % | 54.5 / 60.2 % |
| no_return | 20.1 / 19.7 % | 20.7 / 16.2 % |
| in_corridor | 21.1 / 18.5 % | 22.3 / 18.3 % |
| crash | 21.23 / 18.35 % | 21.82 / 17.86 % |

### A2 — 없던 지표 넷을 확보했다

| 지표 | off | riskcap |
|---|---:|---:|
| 경로 길이 | 43.67 m | 44.40 m |
| 회랑 clearance 3 m 미만 체류 | 7.26 % | 7.91 % |
| 명령-실제 각차 (전 프레임) | 29.9° | 29.6° |
| 거버너 계산시간 (env당) | 6.06 µs | 5.89 µs |

**계산시간이 env당 6 µs다.** 문헌의 HOCBF-QP(90.6 µs 평균 / 384.5 µs 최대)보다 빠르므로,
"이 필터가 싸서 쓴다"는 방어는 성립하지 않는다 — 더 비싼 기하 판정을 쓸 예산이 있다.

**riskcap은 "안전해져서 느려진" 것이 아니다.** 경로 길이가 43.67 → 44.40 m로 1.7 % 늘었을 뿐이고
3 m 미만 체류도 7.26 → 7.91 %로 거의 같다. crash를 21.82 → 17.86 %로 줄이면서 우회 비용을
거의 치르지 않았다. 이는 A4에서 `omni`·`dwa_arc`가 넘어야 할 기준선이다.

### 예측 6 — arm에 따라 갈렸다

접촉 프레임의 명령-실제 각차가 전체 평균보다 큰가:

- **off: 기각** (29.5° vs 29.9°, −0.4°)
- **riskcap: 성립** (35.8° vs 29.6°, +6.2°)

필터가 켜졌을 때만 접촉 순간의 방향 불일치가 커진다. 해석은 열어둔다 — 감속이 명령과 실제의
괴리를 키우는지, 아니면 각차가 큰 상황에서 필터가 더 자주 개입하는지 이 자료로는 분리되지 않는다.
**가설 C는 이미 기각됐으므로**(실제 속도 기준이 오히려 나쁨) 이 관측이 C를 되살리지는 않는다.

### 계측 버그 2건 — 스모크가 잡았다

① **경로 길이 5.69 m**(목표 22~28 m인데 말이 안 됨): 초기화 시 128 env가 전부 리셋되며 길이 0을
집계했고, `_cg_prev_pos`를 env별로 무효화하지 않아 리스폰 순간이동이 다음 에피소드에 섞였다.
실제로 달린 에피소드만 집계하고 리셋된 env는 다음 스텝을 건너뛰도록 고쳐 **43~44 m**가 됐다.
② **계산시간 833 µs**: `cuda.synchronize()`로 감싸 GPU 동기화 비용까지 쟀다. 동기화를 빼고
호스트측 발행 비용만 재며 배치·env당을 함께 보고하도록 고쳤다.

### A3 구현 — star-convex, 단위테스트 9/9

`aerial_gym/task/navrl_task/star_convex.py`(100줄, Isaac-free라 CPU 테스트 가능) +
`tests/test_navrl_star_convex.py`. 사전등록 `docs/prereg_2026-09-05_a3_star_convex_shadow.md`.

테스트가 고정한 성질: ① **무반환 광선이 최대사거리 구면의 벽이 된다**(미지=자유 → 미지=경계),
② 측면 장애물이 자기 방위를 구속한다(57~58 % LATERAL을 직접 겨냥), ③ **cone 반각을 π로 넓히면
`omni` baseline으로 수렴**한다 — A4 대조군이 같은 연산자에서 나온다.

테스트가 내 오류도 잡았다: 뒤집기는 `|x̂| = 2R − |x|`라 **반경 순서를 역전**시키므로 "가까운 게
멀리, 먼 게 가까이"가 아니라 **가까운 점일수록 더 멀리** 간다(그래서 볼록껍질에 오른다).
소스 주석과 테스트를 모두 정정했다.

## 2026-09-05 — A3 배선·측정 시작, A4 baseline 2종 구현

### A3 — star-convex shadow 배선

`docs/prereg_2026-09-05_a3_star_convex_shadow.md`. seed 503, arm off·riskcap, 2,049 ep/arm 실행 중.

**입력 스캔 선택을 사전등록에 동결했다**: 거버너가 소비하는 것과 같은 **수직 접힌**
`last_scan_nearest`를 쓴다. 전체 `[B,V,H]`를 넣으면 두 가지(방위 범위와 수직 해상도)가 동시에
바뀌어 비교가 격리되지 않는다. 이 입력에서 회랑과의 차이는 **오직 ① 모든 방위 참여 ② 무반환이
경계** 둘뿐이다.

스모크(60 ep): 접촉 10, 대상(lateral|no_return) 9 = lateral 8 + no_return 1, 재분류 6 → 66.7 %,
`no_return` 1/1, `lateral` 5/8. M2 PASS. 본 측정으로 확정한다.

### A4 — `omni`와 `dwa_arc`

거버너에 두 모드를 추가했다. **둘 다 stopcap의 정지 법칙을 그대로 쓰고 기하만 바꾼다** —
따라서 결과 차이는 전부 "필터가 어디를 보는가"에 귀속된다.

- **`omni`** — 회랑을 없애고 **모든 방위의 최근접**을 본다. 포렌식이 부른 가장 단순한 답이자
  더 정교한 기하가 넘어야 할 기준선이다(Q1에서 riskcap이 상수 캡을 못 이긴 전례).
- **`dwa_arc`** — 직선 대신 현재 `(v, ω)`가 만드는 **원호**를 따라 잰다(Fox et al. 1997 Eq. 14).
  DWA §2의 *"무한한 힘을 낼 수 있을 때만 정당하다"*는 반론을 **우리 자료로 정량화**한다.

단위테스트 5개 추가(거버너 총 18개 PASS)로 고정한 것: ① omni는 회랑이 못 보는 순수 측면
장애물을 본다 ② **yaw rate 0에서 arc는 직선 회랑으로 정확히 수렴한다** ③ 선회 중에는 둘이
어긋난다 ④ 세 모드가 동일한 cap 법칙을 쓴다 ⑤ 설정이 두 모드를 받는다.

### 테스트가 잡은 내 오류 2건

① **수평 투영 누락** — `directional_lidar_clearance`는 각 수직빔을 `× cos(elevation)`으로 수평면에
투영한 뒤 최소를 취하는데, 새 함수 둘이 그것을 빼먹었다. +20° 행에서 6 % 더 멀리 보게 되어
"기하만 바꿨다"는 전제가 깨진다. 공용 헬퍼 `_horizontal_nearest`로 통일했다.
② **테스트 기대값 오류** — 1.5 m 사거리를 +20° 빔에서 투영하면 1.409 m인데 1.5를 기대했다.
투영이 옳고 기대가 틀렸다.

### A2 계측 정정 (앞 항목 보론)

star-convex가 쓰는 스캔이 수직 접힌 것이라, `star_convex.py`의 elevation 인자는 단일 0 행이다.
사전등록 표에 이 선택과 이유를 적었다.

## 2026-09-05 — A3 판정 `PRESCRIPTION_SUPPORTED`: 회랑 밖 접촉의 68.9 %가 사전 감지 가능했다

사전등록 `docs/prereg_2026-09-05_a3_star_convex_shadow.md`. seed 503, 2 arm, 2,049 ep/arm.
정책 무변경 shadow — 같은 프레임에서 반사실만 기록.

| arm | crash | 대상(lateral+no_return) | 재분류 | 비율 | lateral | no_return |
|---|---:|---:|---:|---:|---:|---:|
| off | 22.21 % | 234 | 156 | **66.7 %** | 101/177 (57.1 %) | **55/57 (96.5 %)** |
| riskcap | 17.03 % | 181 | 130 | **71.8 %** | 93/143 (65.0 %) | **37/38 (97.4 %)** |
| 합산 | | 415 | 286 | **68.9 %** CI[64.5, 73.4] | | |

**`verdict_a3 = PRESCRIPTION_SUPPORTED`** (게이트 ≥50 %). 두 arm 각각도 독립적으로 통과.

### 예측 1이 강하게 성립했다

`no_return`의 재분류율이 **96~97 %**다. **무반환 광선을 최대사거리 구면의 벽으로 바꾸는 것만으로
그 범주가 사실상 전부 사전 감지된다.** 이는 코드 한 줄 수준의 변경이 아니라 자유공간을 센서
원점에서 **구성**하는 설계 전환이지만, 겨누는 항목이 명확하고 효과가 거의 100 %다.

`lateral`은 57~65 %로 낮다. 전방위로 보면 절반 이상이 잡히지만 **1/3은 여전히 놓친다** —
star-convex 경계 평균이 7.2~7.5 m인데 부딪힌 막대는 2.0~2.5 m에 있었다는 것은, 그 방위에서
**더 가까운 다른 반환이 경계를 만들지 못했다**는 뜻이다. 즉 5° cone 안에 반환이 없거나
막대가 빔 사이에 있었던 경우다. A4의 `omni`(전방위 최근접)가 이 잔여를 얼마나 더 줄이는지가
다음 질문이다.

### 처방의 위계가 수치로 정해졌다

| 조치 | 겨누는 접촉 | 재분류율 |
|---|---:|---:|
| **무반환을 자유로 취급하지 않기** | 20 % | **96~97 %** |
| **회랑을 버리고 전방위** | 57~58 % | 57~65 % |
| 나머지(종방향) | ~20 % | — |

첫 번째가 **효율이 압도적으로 높다.** 논문의 처방 절은 이 순서로 쓴다.

### VOID 재실행 — 값은 같았다

앞선 seed 503 실행은 내가 평가 중 `navrl_task.py`를 편집해 VOID 처리했다
(`results/VOID_20260905_a3_source_drift_seed503/`). 깨끗한 트리에서 재실행한 `off` arm이
**66.7 %로 동일**했다. 값이 같았다고 해서 VOID 판단이 과했던 것은 아니다 — 계보를 보증할 수
없는 수치를 채택하면 그 뒤 판정이 전부 같은 결함을 물려받는다. 재실행 비용은 1시간이었다.

### A4 사전등록 완료

`docs/prereg_2026-09-05_a4_geometry_baselines.md`. seed 509, 6 arm(off/fixed/riskcap/stopcap/
**omni**/**dwa_arc**), 판정 주지표 crash rate, 기준선 riskcap.

**`NO_IMPROVEMENT`을 실패가 아닌 결과로 미리 규정했다** — 그 경우 "회랑 밖에서 부딪히지만
회랑을 넓히는 것으로는 해결되지 않는다"가 주장이 되고 처방은 star-convex로 좁혀진다.
예측 2에 "`dwa_arc`가 riskcap과 거의 같으면 DWA의 직선분해 반론은 우리 작동점에서 실질적이지
않다는 것이 결과"라고 적어, 리뷰어의 예상 질문에 대한 답이 어느 쪽이든 나오게 했다.

## 2026-09-05 — A4 판정 `GEOMETRY_MATTERS`: 원호가 직선을 모든 축에서 이긴다 (예측 2 기각)

사전등록 `docs/prereg_2026-09-05_a4_geometry_baselines.md`. seed 509, 6 arm, 2,049 ep/arm.
M3 PASS(체크포인트·소스 매니페스트 6 arm 동일). `results/navrl_contact_geometry_seed509/`.

| arm | capture | crash | timeout | 경로 m | <3 m 체류 | 개입률 | 실행 m/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| off | 69.55 % | 21.13 % | 9.32 % | 44.0 | 7.27 % | 0 % | 2.27 |
| fixed2p0 | 69.11 % | 15.67 % | 15.23 % | 46.3 | 7.68 % | 61.5 % | 1.86 |
| riskcap | 71.33 % | 18.77 % | 9.90 % | 44.4 | 7.58 % | 5.8 % | 2.24 |
| stopcap | 67.94 % | 12.30 % | 19.77 % | 46.3 | **21.85 %** | 19.3 % | 1.85 |
| **omni** | **42.59 %** | **7.61 %** | **49.80 %** | 37.4 | **83.51 %** | 70.2 % | 1.05 |
| **dwa_arc** | **77.80 %** | **11.07 %** | 11.12 % | 46.5 | **6.25 %** | **4.0 %** | 2.24 |

**`verdict_a4 = GEOMETRY_MATTERS`** — 두 신규 기하 모두 riskcap 대비 crash를 3 pp 이상 낮추고
CI가 0을 제외한다: `omni` −11.16 pp CI[−13.20,−9.12], `dwa_arc` −7.70 pp CI[−9.87,−5.53].

### 예측 2 기각 — 그리고 이것이 오늘의 가장 큰 결과다

나는 "우리 정책의 yaw rate가 작으니 원호가 직선과 거의 같을 것"이라 예측했다. **틀렸다.**

`dwa_arc`는 riskcap 대비 **crash −7.70 pp**, **capture +6.47 pp**, timeout +1.22 pp,
그리고 **개입률이 오히려 낮다(4.0 % vs 5.8 %)**. 3 m 미만 체류도 7.58 → 6.25 %로 줄었다.

**덜 개입하면서 더 안전하고 더 잘 잡는다.** 안전-완주 교환이 아니라 **측정이 그냥 더 정확한
것**이다. 같은 정지 법칙·같은 스캔·같은 튜브 반폭에서 직선을 원호로 바꾼 것뿐이므로, 차이는
전부 기하에 귀속된다.

Fox, Burgard & Thrun(1997) §2의 *"직선 분해는 무한한 힘을 낼 수 있을 때만 정당하다"*는 반론이
**우리 작동점에서 실질적으로 옳았다.** 리뷰어의 예상 질문에 대한 답이 "우리 속도에서는
무관하다"가 아니라 "그들이 맞았고 우리가 측정했다"가 됐다.

### 예측 1 성립 — `omni`는 "그냥 다 보면 된다"의 반례다

crash는 7.61 %로 가장 낮지만 **timeout 49.80 %**, capture 42.59 %로 무너진다. `<3 m 체류`가
**83.51 %** — 전방위를 보면 항상 무언가가 가깝다. 개입률 70.2 %, 평균 실행 속도 1.05 m/s.

A4에 `omni`를 넣은 이유가 이것이었다: **회랑 밖에서 부딪힌다는 사실이 "회랑을 없애라"를
함의하지 않는다.** 없애면 자유공간이 사라진다.

### Q1이 세 번째 시드에서도 재현된다

`fixed2p0 − riskcap` crash **−3.11 pp** CI[−5.41, −0.80], 0을 제외한다.
**상수 2.0 캡이 riskcap보다 안전하다.** riskcap이 capture에서 +2.2 pp 앞서지만, 해제 기구가
안전을 산다는 주장은 세 시드에서 연속으로 지지되지 않았다.

### stopcap의 노출시간 기제가 지표로 잡혔다

`<3 m 체류`가 7.58 → **21.85 %**(2.9배), timeout 9.90 → 19.77 %. 정지여유는 개선되는데
crash 감소분(−6.47 pp)을 timeout(+9.87 pp)으로 지불한다. **감속해서 틈에 오래 머문다**는
2026-09-02의 기제 가설이 이제 직접 측정된 양으로 뒷받침된다.

### 계보 오류 2건 — 오늘의 실수 패턴

① A3: 평가 중 `navrl_task.py` 편집 → VOID → 재실행(값 동일, 그래도 재실행).
② A4: 스윕 중간에 셸 화이트리스트 수정 후 재개 시도 → 공유 소스 번들이 **첫 arm에서 고정**되므로
드리프트 → 전체 VOID → 재실행.

둘 다 "기다리는 동안 다음 걸 하자"에서 나왔다. **GPU 평가 중에는 소스를 건드리지 않는다.**
`tests/test_navrl_speed_governor.py::WhitelistsAgree`가 파이썬·셸 화이트리스트 불일치를 이제
차단한다.

## 2026-09-05 — A5 절제표·A6 논문 초안 완료: (A) 계획 6단계 종료

`docs/a5_ablation_table.md`(생성물, `tools/build_a5_ablation_table.py`),
`docs/paper_draft_2026-09-05.md`(127줄).

### A5 — 계획서의 표 구조를 자료에 맞춰 바꿨다

계획서 §A5는 "학습 조건 × 평가 조건" Swift 형식을 스케치했다. **우리 측정은 그 형식에 맞지
않는다** — 모든 필터가 추론 시점에만 작동하고 동결 정책이 전 arm 공통이므로, 실제로 변하는 축은
**필터가 어디를 보는가**다. 표를 그 축으로 재구성했고, 그래서 지지되는 주장이 더 좁고 더 단단하다.

표 4개: ① 감시 기하별 결과(6 arm) ② 보수성의 대가(경로·체류·개입률·계산시간) ③ 회랑 밖
접촉의 2시드 재현 ④ star-convex 반사실. 생성기는 시뮬레이션 없이 커밋된 JSON만 읽으므로
재생성·검증이 가능하다.

### A6 — 초안의 뼈대

주장 셋: ① 더 엄격한 법칙이 충돌을 늘렸다(정지여유 +0.395 m인데 crash 15.95→21.31 %)
② 충돌의 75~78 %가 감시 밖(2시드 재현) ③ **그러나 회랑을 없애는 것은 답이 아니다** —
`omni`는 timeout 49.8 %로 무너지고, 답은 **직선을 원호로** 바꾸는 것이었다.

배제한 대안 설명 셋을 §3에 명시했다(명령 vs 실제 방향 · 장애물 집합 축소 · 빔 간격).
빔 간격은 GPU 없이 산수로 배제했다 — `D_Det` 8.13 m vs 정지거리 1.81 m, 구속 속도 5.50 m/s.

§6에 Q1을 두 시드로 병기했다: seed 49에서 +0.40 pp CI[−1.98,+2.78](차이 없음),
seed 509에서 **−3.11 pp CI[−5.41,−0.80]**(상수 캡이 더 안전). **riskcap의 해제 기구가 값을
한다는 주장은 세 시드에서 연속으로 지지되지 않았다.**

한계 5개를 §7에 명시했다. 특히 **모든 arm이 riskcap과 함께 적응한 정책 위에서 추론 시점에만
작동했으므로 `stopcap`·`omni`·`dwa_arc`는 분포 밖**이라는 것, 그리고 `dwa_arc`의 이득이
원호 자체 덕인지 선회 중 튜브가 넓어진 효과인지 **분리되지 않았다**는 것.

### (A) 계획 6단계 종료 — 실제 소요

| 단계 | 결과 | GPU |
|---|---|---|
| A1 재현 | `REPLICATED` | 1 h |
| A2 지표 4종 | 계산시간 6 µs/env · riskcap 우회비용 +1.7 % | (동시) |
| A3 반사실 | `PRESCRIPTION_SUPPORTED` 68.9 % | 1 h ×2 (VOID 1회) |
| A4 baseline | `GEOMETRY_MATTERS`, 예측 2 기각 | 3 h ×2 (VOID 1회) |
| A5 표 | 4개 | — |
| A6 초안 | 127줄 | — |

계획은 GPU 4.5시간이었으나 **계보 오류 2건으로 재실행해 약 9시간** 들었다. 둘 다 "GPU가 도는
동안 다음 단계를 구현"하다 생겼다. 이 교훈이 이 계획에서 얻은 것 중 가장 이전 가능한 것이다.

### 다음 (§8)

① `dwa_arc` 귀속 분리(튜브 반폭 고정, 원호만 토글) ② star-convex를 실제로 켠 A/B
③ 필터와 함께 재적응 학습 ④ 밀도 축 확장. 전부 새 사전등록 필요.

## 2026-09-05 — A7 사전등록·구현 완료, 평가 착수 (법칙 × 기하 2×2)

**계기.** A6 초안의 "dwa_arc가 riskcap보다 안전, 같은 법칙·기하만 교체"는 틀린 문장이었다.
`speed_governor.py:315`와 A4 사전등록 §1 모두 `dwa_arc`가 **stopcap 정지법칙**을 쓴다고 명시한다.
같은 법칙끼리(stopcap→dwa_arc) crash 차이는 −1.23 pp CI[−3.19, +0.74]로 비유의이고, 원호가 한
일은 정지법칙의 비용 제거(timeout −8.6 pp, 개입률 19.3→4.0 %, <3 m 체류 21.85→6.25 %)다.
riskcap 대비 −7.70 pp의 대부분은 법칙(stopcap − riskcap −6.47 pp) 몫이다.
두 번째 위험: stopcap − riskcap 부호가 09-02 스크린(+5.36 pp, 205 bars·ep25000·brake 2.96)과
A4(−6.47 pp, 70 bars·ep1900·brake 2.0)에서 뒤집힌다. 교란은 체크포인트·밀도·brake·기체·목표거리.

**계획 (Fable)**: `docs/prereg_2026-09-05_a7_arc_attribution.md`. 원안(개입률 4.0 %에 맞춘 약화
직선 riskcap)은 법칙 교란을 남기고 튜닝 자유도를 늘려 폐기. 대신 2×2의 빈 칸 `riskcap_arc`
(riskcap 법칙 + arc_clearance), seed 491 재현, 205 bars·ep25000·seed 49·brake 2.0 4 arm.

**구현·감사 (Codex)**: `riskcap_arc` mode(파이썬·셸 화이트리스트·셸 riskcap 검증 세 곳),
`run_navrl_contact_geometry.py`의 `NAVRL_CG_ARMS`/`NAVRL_CG_RESULT_ROOT`/소스 동결 검사,
P3 런처 `eval_navrl_v2_ep25000_arc_attribution.sh`, 요약기 `build_a7_arc_attribution_table.py`,
테스트 27개. 감사(`docs/a7_preexecution_audit_2026-09-05.md`)가 **`arc_clearance` yaw=0 결함**을
찾았다: 반경 1e6 대용의 float32 상쇄로 횡거리 0.46 m 광선이 ±0.45 m 튜브 안으로 들어온다
(직선 12 m vs 원호 3.97 m, 배치 최대 0.107 m). A4 `dwa_arc`는 이 결함 상태로 돌았다.

**결정 (개정 1, 결과 이전)**:
1. 결함 수정(`perp = where(straight, |py|, perp)`). 수정 함수는 A4 dwa_arc와 다르므로 P1을 같은 커밋
   4 arm으로(합계 12 arm, 약 4.5~5.5 h). M5(riskcap 재현)는 보고용으로 남기고 P3 brake 대조만 막는다.
2. 라벨 중복은 `ARC_HURTS_UNDER_RISKCAP` > `INTERACTION`(유일하게 공존 가능한 쌍).
3. M5 |Δ| ≤ 0.5 pp는 `PASS_INEXACT`로 교차 루트 비교 허용·표기, > 0.5 pp는 `FAIL`.
4. P3 라벨 `FLIP_IS_DENSITY`/`DENSITY_LIMITED`는 이름과 달리 조건 전이 검사로 해석(기체·목표거리·시드도 다름).

테스트: 전체 1,110개, failures 2 / errors 1 — 전부 A7 무관 기존 실패(heldout·latency). A7 신규 테스트 51개 통과. P3 런처 CPU preflight PASS.
초안·A5 표·RESEARCH_PLAN·VERIFICATION은 "같은 법칙" 문장을 정정하고 A7 미결로 표시했다.

**실행**: 코드 커밋 후 P1(509) → P2(491) → P3(205/49) 순차, 런처가 arm마다 HEAD·작업트리 동결을 검사.
결과는 `results/navrl_arc_attribution_{seed509,seed491,205bars_seed49}/`, 판정은 요약기가 낸다.

## 2026-09-05 — A7 판정: `LAW_CARRIES_SAFETY` ×2 시드 `REPLICATED`, 205 bars `DENSITY_LIMITED`

12 arm 전부 커밋 742022e에서 13:53→15:05(72분, arm당 70 bars 12분·205 bars 5분). 게이트 M3·M4·M6 PASS,
M5 세 루트 모두 **정확 일치**(riskcap 18.77/18.35/15.95 %). 09-02 스크린의 `runtime_git_dirty=true`는
값이 같으므로 결과 무영향으로 사후 확인. 표: `docs/a7_arc_attribution_table.md`,
`results/navrl_arc_attribution_summary.json`.

| crash Δ (pp, 95 % CI) | seed 509 | seed 491 | 205 bars seed 49 |
|---|---|---|---|
| 법칙, 직선 (stopcap − riskcap) | −6.47 [−8.68, −4.26] | −5.51 [−7.73, −3.30] | +0.30 [−1.95, +2.55] |
| 법칙, 원호 (dwa_arc − riskcap_arc) | −8.68 [−10.83, −6.52] | −7.71 [−9.92, −5.50] | −0.14 [−2.43, +2.15] |
| 기하, 정지법칙 (dwa_arc − stopcap) | −1.85 [−3.80, +0.09] | −1.12 [−3.13, +0.89] | +0.44 [−1.83, +2.71] |
| 기하, riskcap (riskcap_arc − riskcap) | +0.35 [−2.05, +2.75] | +1.07 [−1.32, +3.47] | +0.88 [−1.39, +3.14] |

- **P1/P2 `LAW_CARRIES_SAFETY`, `REPLICATED`.** 안전은 정지법칙이 산다. 원호의 crash 기여는 두 법칙·두 시드
  모두 CI가 0을 포함. `ARC_REMOVES_COST` 양 시드 성립: 정지법칙 아래 원호가 timeout −9.4/−10.2 pp,
  개입률 −15.2/−16.3 pp, capture +11.3/+11.3 pp. riskcap 아래에선 원호가 아무것도 바꾸지 않는다
  (개입률 오히려 +0.5 pp — 예측 P1-1의 "3~5 %" 세부는 기각).
- **P3 `INCONCLUSIVE` → `DENSITY_LIMITED`.** 205 bars·ep25000·brake 2.0에서 정지법칙의 crash 이득이
  사라진다(+0.30 pp). 원호는 여전히 비용을 걷어낸다(timeout 14.0→2.7 %, 개입률 45→20 %, capture +10.9 pp).
  brake 대조 `FLIP_IS_DENSITY`: brake 2.96→2.0으로 stopcap crash −5.05 [−7.44, −2.67] 내려가므로 brake 축도
  실재하지만, 그래도 riskcap을 못 이긴다. 감사 §3대로 "밀도 단독"이 아니라 조건 전이(체크포인트·기체·목표거리 포함).
- 예측 대조: P1-1 라벨 ✔(개입률 세부 ✘), P1-2 ✔, P2 ✔, P3 ✔.
- 초안 헤드라인은 §4 표대로: "정지법칙이 안전을 사고 활력을 잃는다. 원호는 그 활력 비용을 되돌리되 안전을
  더 주지 않는다. 그 안전 이득 자체가 70 bars·ep1900 조건에 한정된다." A4 `GEOMETRY_MATTERS`는 결합 효과 판정으로 보존.
- 남은 일: 초안 §1·§5·§7 반영(A5 표는 A7 표를 인용), 205 bars에서 법칙 이득이 사라지는 기제(체류 46.9 % vs 21.9 %) 분석.

### A7 반영·A8 계획 (같은 날)
- 초안 §1(네 가지 주장)·§5(2×2 표·세 조건 crash Δ)·§7·§8 재작성. §7 정정: ref5in ep1900은 거버너 **off**로 학습
  (`train_navrl_v2_ref5in_d1_adapt.sh` L63)이라 70 bars 2×2는 riskcap 편향이 없다. "riskcap과 함께 적응"은 ep25000에만 해당.
- A8 사전등록 `docs/prereg_2026-09-05_a8_filter_readaptation.md`: ep1900에서 {off, riskcap, dwa_arc} 동반 1,000 epoch
  (T0 대조군 포함), seed 521 평가 10 cell. Q1 비용 회수·Q2 법칙 이득 유지·Q3 필터 의존. 예측 P-2 `LAW_GAIN_PERSISTS`가
  틀리면 §1-2가 "추론 시점 한정"이 된다. 약 10 h GPU, 구현 §6. 미실행.

## 2026-09-05 — A8 구현·착수 + 상태 사이트 A7 반영

- 사이트: `docs/status/index.html` hero 문장·§06 안전필터 단락·"주장할 수 없는 것"에 A7 판정 반영, `docs/assets/motar-safety-filter.svg`의
  "정지여유 양수인데 악화" 주석을 brake 2.96·205 bars 조건으로 한정하고 A7 한 줄 추가.
- A8 구현: `train_navrl_v2_ref5in_a8_readapt.sh`(D1 계약 복제, `A8_MODE` off|riskcap|dwa_arc, ep1900 SHA 게이트, MAX_EPOCHS 2900,
  A7 거버너 파라미터 export; preflight PASS), `tools/run_navrl_a8_readaptation.py`(10 cell, seed 521, run tag로 ep2900 체크포인트 유일 해석,
  소스 동결·기존 루트 거부), `tools/build_a8_readaptation_table.py`(§2 규칙, 학습 arm trailing-100 crash 중단조건 검사),
  `tests/test_navrl_a8_readaptation.py` 8개. 전체 1,118 tests, 신규 실패 0(기존 3 유지).
- 착수: T0 → T1 → T2 학습(각 1,000 epoch) → 평가 10 cell → 요약기, 한 드라이버·한 커밋.

## 2026-09-05 — A8 판정: `LAW_GAIN_PERSISTS` · 동반학습은 이득 없음 · 양 arm `FILTER_DEPENDENT`

`docs/a8_readaptation_table.md`, `results/navrl_a8_readaptation_summary.json`. 상태 `RESULT_CHECKS_PASSED`,
blocker 0. 학습 3 arm 각 1,000 epoch(ep1900→2900, 커밋 5e527ea), 평가 10 cell(seed 521, 커밋 71ce1ff).
대조 건전성 `CONTROL_STABLE`.

| cell | crash | capture | timeout | 개입률 |
|---|---:|---:|---:|---:|
| S/off | 21.47 % | 69.01 % | 9.52 % | 0 % |
| S/riskcap | 17.57 % | 71.69 % | 10.74 % | 5.6 % |
| S/dwa_arc | 11.32 % | 77.27 % | 11.41 % | 3.9 % |
| T0/off | 20.69 % | 77.75 % | 1.56 % | 0 % |
| T0/riskcap | 15.57 % | 82.97 % | 1.46 % | 9.6 % |
| T0/dwa_arc | 9.37 % | 88.97 % | 1.66 % | 7.1 % |
| T1/riskcap | 17.46 % | 80.98 % | 1.56 % | 10.2 % |
| T1/off | 24.52 % | 74.06 % | 1.41 % | 0 % |
| T2/dwa_arc | 11.03 % | 86.19 % | 2.78 % | 8.1 % |
| T2/off | 29.77 % | 68.87 % | 1.36 % | 0 % |

### Q2 `LAW_GAIN_PERSISTS` — 이 실험의 핵심

`L_adapt`(T2/dwa_arc − T1/riskcap) crash **−6.43 pp [−8.56, −4.30]**, capture +5.21 [+2.95, +7.48].
**각자 자기 필터와 적응한 뒤에도** 정지법칙+원호가 riskcap 법칙을 이긴다. A7의 "안전은 법칙이
산다"는 동결 정책의 추론 시점 아티팩트가 아니다. 예측 P-2 적중(−5~−8 예측, 실측 −6.43).

### Q1 `INCONCLUSIVE` — 예측 P-1 기각, 그리고 더 중요한 사실

동반학습은 비용을 회수하지 않았다. `C_arc` crash +1.66 [−0.19, +3.51](CI 0 포함), capture
**−2.78 [−4.80, −0.76]**, timeout **+1.12 [+0.22, +2.02]**. `C_risk`도 같은 방향(crash +1.89,
capture −1.99). **두 arm 모두 필터를 학습 루프에 넣는 것이 미세하게 손해다.**

이유는 대조군이 말한다. `K_*`(T0 − S): 거버너 **없이** 1,000 epoch 추가한 것만으로 timeout이
세 필터 모두에서 **−8.0~−9.8 pp**(10~11 % → 1.5 %), capture +8.7~+11.7 pp다. crash는 −0.8~−2.0 pp로
작다. 즉 **A7에서 정지법칙의 비용으로 관측한 timeout은 필터 탓이 아니라 정책의 미성숙 탓**이었고,
추가 학습만으로 사라진다. 회수할 비용이 없으니 동반학습이 회수할 것도 없었다.

### Q3 `FILTER_DEPENDENT` (T1·T2 모두) — 예측 P-3 부분 적중

`D_arc`(T2/off − T0/off) crash **+9.08 pp [+6.43, +11.72]**, `D_risk` **+3.83 pp [+1.27, +6.39]**.
필터와 함께 학습한 정책은 **필터를 떼면 대조군보다 위험하다**. 강한 필터일수록 의존이 크다
(원호+정지법칙 9.1 pp > riskcap 3.8 pp). T1도 의존적일 줄은 예측하지 못했다(`NEUTRAL` 예측).
09-02 Q3 `FILTER_DEPENDENT`(off−riskcap +9.23 pp)와 같은 방향이며, 실기에서 필터 고장 시 후과다.

### 종합 — 채택 권고

**필터는 추론 시점에만 쓴다.** 학습은 필터 없이(T0), 배치는 dwa_arc로. 그 조합(T0/dwa_arc)이
전 cell 최저 crash 9.37 %·최고 capture 88.97 %다. 동반학습(T2/dwa_arc 11.03 %/86.19 %)보다 낫고
필터 의존도 만들지 않는다.

### 평가 결정성 — 부하가 결과를 바꾼다 (부수 발견)

S_off를 세 번 돌렸다. 유휴 상태 두 번은 **소수 둘째 자리까지 동일**(21.47/69.01/9.52),
NPS 타일링이 CPU·디스크를 점유하던 한 번만 어긋났다(22.35/67.50/10.15). 코드·체크포인트·시드는
세 실행 모두 동일했고 런타임 소스 339개 파일 해시도 전부 일치했다(매니페스트 해시 차이는
생성시각·커밋해시·editable install 줄 3개뿐). 3차는 `navrl_task.py` 수정 후인데도 2차와 완전히
같아, 그 수정이 시뮬레이션에 무영향임도 함께 확인됐다.
→ **GPU 평가 중 무거운 CPU 작업 금지는 예의가 아니라 측정 요건이다.**

### 중단 2회 — 원인이 다르다

① 18:22 VOID: 평가 중 내가 `tools/`에 파일 추가 → 동결 가드가 중단(A3·A4와 같은 실수 패턴 3회째).
② 18:22 VOID: `cfg_search_state`("off" 문자열)가 `float(saved)` 루프에 있어 **재적응 체크포인트
복원 불가**. 이 키가 생긴 뒤 학습한 정책은 전부 평가 불가였고 A8이 첫 사례였다. 커밋 71ce1ff로
값 비교로 분리, 회귀 테스트는 개별 키가 아니라 불변식(float 루프에 `str()`·문자열 리터럴 금지)을
검사한다. 수정 전 2건 실패·수정 후 통과 확인.

잃은 것은 cell 4개 약 25분. 학습 3 arm은 무손실.

## 2026-09-05 — 계획 I1/I2 구현: 접촉별 기록과 프레임 표본 (측면/밀도 계획의 게이트)

`docs/plans/lateral_contact_density_plan_2026-09-05.md` §4 I. 지금까지 접촉 포렌식은 범주 **합계**와 평균 4개만
남겨서 §2의 어떤 가설(속도-미끄러짐·틈 폭·기억·요레이트)도 가를 수 없었다.

- `aerial_gym/task/navrl_task/contact_records.py`(신규, Isaac-free 순수 함수): 범주 우선순위 인덱스, 좌/우 부채꼴(15~165°)
  최근접 **표면** 거리(막대별 외접반경 차감), 기억 창 지표(`seen_frac_window`, `seen_then_lost`), JSONL 기록기.
- `navrl_task.py`: 링버퍼 깊이 11→26(정책 이력 창 2.5 s), 요레이트·거버너(requested/executed/cap) 슬롯 추가, 거버너
  적용 직후 텔레메트리 push. `_record_contact_geometry` 끝에 **접촉당 1행**(35열: 범주 명령/실속 기준, 방위, 전방/측면
  거리, 표면 거리, 1.0/0.5 s 전 속도·요레이트, cap binding, 좌/우 틈, 회랑 내 막대 수, 무반환, 2.5 s 창 관측 여부).
  `_record_contact_geometry_step`에 N스텝마다 전 env 프레임 표본(I2, `NAVRL_CG_FRAME_SAMPLE_EVERY`, 기본 100).
  사이드카 `<cell>.contact_records.jsonl`·`<cell>.frame_samples.jsonl`을 결과 JSON 옆에 쓰고 경로·행 수·SHA를 payload에 기록.
  기존 집계·판정 로직은 그대로(회귀 없음).
- H3 기억 지표는 토큰 ID가 아니라 **기하로** 계산한다: 막대는 정적이므로 과거 포즈 × 막대 위치로 "[t−2.5, t−1.0 s]에
  사거리 안·240° 안이었는가"가 정확히 복원된다. 선택기가 빔 인덱스만 돌려주므로 이 방식이 유일하게 정확하다.
- 테스트 9개(`tests/test_navrl_contact_records.py`), GPU 스모크 32 ep: 접촉 4행 = 집계 4, 범주 일치, 프레임 128행.
- 주의: 평가 환경(`canonical_env`)이 ambient `NAVRL_*`를 지우므로 `NAVRL_CG_FRAME_SAMPLE_EVERY`는 런처가 명시해야 한다.

## 2026-09-05 — 계획 I3 구현: 거버너 추가 knob 3종 (L2 속도의존 폭 · L3 측면 채널 · L5 요레이트 캡)

새 mode가 아니라 **파라미터**다. 어떤 기본 법칙(riskcap/stopcap/dwa_arc/…) 위에도 하나씩 얹을 수 있어 "arm 하나 = 변화
하나"가 지켜지고, 화이트리스트 3곳을 건드릴 필요가 없다. 기본값 0에서 전부 꺼져 **이전 모든 arm과 비트 동일**.

| knob | env | 동작 |
|---|---|---|
| L2 | `NAVRL_SPEED_GOVERNOR_WIDTH_PER_MPS` k | 회랑 반폭 w = w0 + k·|v_req| (Nav2 VelocityPolygon). 직선·원호 모두 per-env 텐서 폭 지원 |
| L3 | `..._LATERAL_MARGIN_M` m(>0이면 켬), `..._LATERAL_SPAN_M` s, `..._LATERAL_FLOOR_MPS` v_floor | 명령 방향 기준 15~165° 양측 최근접 표면 d_lat → cap_lat = v_floor + (v_free − v_floor)·clamp((d_lat−m)/s); 최종 cap = min(전방 cap, cap_lat). 바닥이 있어 omni 교착 불가 (RSS 횡규칙) |
| L5 | `..._YAW_CAP_RADPS` c(>0이면 켬), `..._YAW_CAP_MARGIN_M` | d_lat < margin이면 요레이트 크기를 c로 캡(부호 불변). 요 명령 생성부에 scale 곱 |

- `speed_governor.py`: 필드 6개·검증(floor ≤ free)·`speed_dependent_half_width`·`lateral_clearance`·`lateral_cap`·`yaw_scale`;
  `apply_speed_governor(…, lateral_clearance_m=None)`, 텔레메트리에 `lateral_cap_mps`·`lateral_clearance_m` 추가.
- `navrl_task.py`: 거버너 진입부에서 per-env 폭 계산, L3/L5 중 하나라도 켜졌을 때만 측면 clearance 계산(아니면 연산도 동일),
  `_governor_yaw_scale`을 요 명령에 곱. 체크포인트 env_state·결과 JSON `condition`에 6개 값 기록.
- 평가 셸 `GOVERNOR_VALUES` spec에 6개 추가·export(파이썬과 셸 일치를 테스트가 검사).
- 테스트 8개(`tests/test_navrl_governor_lateral_knobs.py`): 기본값 비트동일, 방향 보존, 바닥, 부호 불변, 셸 파싱 15값.
- GPU 스모크(32 ep, seed 509): 기본 riskcap이 I3 전 스모크와 **완전 동일**(capture 20·crash 13·접촉 4·개입률 0.060018).
  knob 3종 모두 오류 없이 실행·condition 기록. 32 ep 수치는 해석하지 않는다.
- 주의: k=0.2 s는 요구속도 3.5 m/s에서 반폭 1.15 m라 정지법칙이 상시 발동(개입 53 %). L1 반폭 스윕으로 척도를 먼저 잡고
  L2의 k 격자를 정하는 계획 순서가 맞다.

## 2026-09-05 — 격자 러너 `tools/run_navrl_filter_grid.py` + cell 명세 3종 (D1·L1·D3)

cell 명세 JSON(정책·밀도·거버너 env)을 받아 한 루트·한 소스 번들·한 커밋에서 순차 평가한다. 정책은 S/T0/T1/T2/ep25000/절대경로,
env는 **거버너 knob만** 허용(다른 계약은 못 바꿈 — 테스트로 고정). I1/I2 사이드카 항상 켬, `frame_sample_every`를 명시 전달.
명세: `docs/specs/grid_d1_density_filter_T0.json`(20 cell), `grid_l1_halfwidth_T0.json`(20 cell), `grid_d3_lineage_ep25000.json`(4 cell).
스모크(16 ep): 205 bars override·knob 2종 기록·사이드카 확인.

**신호**: T0(70 bars 학습)가 205 bars에서 16/16 crash. 계획 §5.1 게이트 D1(a)에 걸릴 가능성이 커서 D1 전체(2 h) 대신
`off` 5 밀도 게이트(30 min)를 먼저 잰다. 걸리면 205 bars 수치는 인용 불가이고 R1(밀도 커리큘럼 재학습)이 다음 학습 작업이 된다.

## 2026-09-06 — D1 게이트 판정: T0는 100 bars 위에서 분포 밖. 밀도 축은 이 정책으로 물을 수 없다

`results/navrl_grid_d1_gate_off_T0_seed523/`, seed 523, 거버너 off, 2,049 ep/cell, 커밋 22541cd. 20:31→01:36.

| bars | crash [95 % CI] | 증가 | capture | 접촉 | 측면/무반환/회랑안 |
|---:|---|---:|---:|---:|---|
| 70 | 21.02 % [19.3, 22.8] | — | 77.66 % | 383 | 59/18/21 % |
| 100 | 29.02 % [27.1, 31.0] | +8.0 | 69.71 % | 501 | 60/16/24 % |
| 130 | **45.39 %** [43.2, 47.5] | +16.4 | 53.15 % | 753 | 58/12/29 % |
| 160 | 58.66 % [56.5, 60.8] | +13.3 | 40.36 % | 965 | 58/10/30 % |
| 205 | **81.96 %** [80.3, 83.6] | +23.3 | 17.41 % | 1,298 | 61/ 7/31 % |

**게이트 발동**: 계획 §5.1의 "205 bars crash(off) > 45 %"를 **130 bars에서 이미** 넘었다. T0는 70 bars에서만 학습했으므로
100 bars 위의 모든 수치는 분포 밖이다. → **T0로는 밀도 축을 물을 수 없다.** 130/160/205 bars 필터 비교는 이 정책으로 인용 불가.

### 접촉별 기록(I1)이 처음으로 말한 것

| bars | 측면 접촉 v(t−1s) | 측면 접촉 좁은쪽 틈 | 회랑안 접촉 v | 명령−실속 각차 |
|---:|---:|---:|---:|---:|
| 70 | 2.16 m/s | 1.45 m | 2.84 m/s | 18° |
| 205 | 1.57 m/s | 1.02 m | 1.88 m/s | 22° |

1. **틈 폭은 구속 조건이 아니다.** 205 bars에서도 접촉 1 s 전 좁은 쪽 여유가 **1.02 m**로, 기체 상자 0.28 m·팽창 0.65 m보다
   넉넉하다. H2의 단순형("틈이 몸체보다 좁다")은 지지되지 않는다. 대신 2 m/s로 1 s면 2 m를 가므로 1 m 옆의 것에 닿는 것은
   **경로가 밀린 결과**다 → H1(속도-미끄러짐)·H6(선회)이 남는다.
2. **회랑 안 접촉은 언제나 측면보다 빠르다**(모든 밀도에서 +0.3~0.7 m/s). 정면은 과속, 측면은 경로 이탈.
3. **밀도는 접촉의 종류가 아니라 빈도를 바꾼다.** 측면 비율 58~61 % 고정, 회랑 안 21→31 %로 완만히 증가.
   "205에서 정지법칙 이득이 사라진 것은 측면 비중 증가 탓"이라는 설명은 **기각**된다.
4. 기억 지표(관측 후 놓친 뒤 접촉) 16~24 %로 계획 트리거 25 % 미만 → **R4 후순위**.
5. crash 증가가 가속한다(+8 → +16 → +13 → +23 pp). 선형이 아니라 임계 현상에 가깝다(Karaman & Frazzoli 2012).

### 절차 사고 1건 — 알림 내용 불일치

205 셀 완료 알림에 `crash=0.7135`와 완료 표시가 왔으나 디스크는 아직 실행 중이었고, 그 알림 텍스트에는 로그에 없는
XML 조각과 존재하지 않는 도구 이름이 섞여 있었다. 디스크에서 다시 읽은 실제 값은 **81.96 %**다.
→ **알림 본문의 수치는 인용하지 않고 항상 결과 JSON에서 읽는다.**

## 2026-09-06 — D1′ (ep25000 밀도×필터 20 cell): 정지법칙 이득은 **밀도가 아니라 계보**의 문제였다

`results/navrl_grid_d1p_ep25000_seed523/`, contract v2(목표 6~28 m, navrl_quad — 체크포인트가 강제), seed 523,
2,049 ep/cell, 커밋 40d4ec1. 01:49→03:5x. T0와 달리 ep25000은 밀도 커리큘럼으로 205까지 학습해 **전 구간 분포 안**이다.

| bars | off | riskcap | stopcap | dwa_arc | timeout (stop/risk/arc) |
|---:|---:|---:|---:|---:|---|
| 70 | 9.71 % | 5.71 % | 5.37 % | **4.49 %** | 4.20 / 2.44 / 2.10 % |
| 100 | 8.49 % | 6.39 % | 6.20 % | **4.64 %** | 4.39 / 3.22 / 2.24 % |
| 130 | 10.39 % | 6.69 % | 7.56 % | **6.25 %** | 6.25 / 3.07 / 3.17 % |
| 160 | 15.32 % | 9.03 % | 10.93 % | **8.15 %** | 9.12 / 2.64 / 2.93 % |
| 205 | 25.13 % | 16.35 % | 17.21 % | **14.93 %** | 13.55 / 2.44 / 2.15 % |

| bars | stopcap − riskcap | dwa_arc − riskcap | riskcap − off |
|---:|---|---|---|
| 70 | −0.34 [−1.74, +1.06] | −1.22 [−2.56, +0.13] | −4.00 [−5.63, −2.38] |
| 100 | −0.20 [−1.69, +1.29] | **−1.76 [−3.15, −0.36]** | −2.09 [−3.70, −0.49] |
| 130 | +0.88 [−0.70, +2.45] | −0.44 [−1.95, +1.07] | −3.70 [−5.41, −1.99] |
| 160 | **+1.90 [+0.06, +3.73]** | −0.88 [−2.59, +0.84] | −6.30 [−8.29, −4.30] |
| 205 | +0.86 [−1.43, +3.15] | −1.42 [−3.64, +0.81] | **−8.78 [−11.25, −6.32]** |

### 판정 — 초안 §4의 "밀도가 이득을 지운다"는 기각

1. **정지법칙의 riskcap 대비 추가분은 이 계보에서 어느 밀도에서도 없다.** 70 bars부터 −0.34 pp(CI가 0을 크게 포함)이고,
   130 이상에서는 부호가 손해로 넘어간다(160에서 +1.90, CI 0 제외). ref5in에서 70 bars −6.47 pp였던 것과 정반대다.
   → **밀도를 올려서 사라진 게 아니라 이 계보에는 처음부터 없었다.** A7 P1(ref5in, 70 bars)과 P3(ep25000, 205 bars)의
   대비는 밀도 대비가 아니라 **계보 대비**였다. A7 P3에 달아둔 "조건 전이" 단서가 주된 설명이었음이 확인됐다.
2. **가장 그럴듯한 계보 차이는 동반학습이다.** ep25000은 riskcap과 1,000 epoch 함께 학습했고(A8 `FILTER_DEPENDENT`),
   ref5in ep1900은 거버너 off로 학습했다. 자기가 학습한 필터가 이미 잘 맞으므로 더 엄격한 법칙이 이길 여지가 없다.
3. **원호 기하의 이득만 계보를 넘어 살아남는다.** dwa_arc가 다섯 밀도 **전부**에서 최저 crash이고, timeout은 riskcap 수준을
   유지한다(정지법칙은 205에서 13.55 %). 개별 CI는 100 bars만 0을 제외하지만 부호가 5/5로 일관된다.
4. **거버너 자체의 이득은 밀도와 함께 커진다**(riskcap − off: −4.0 → −8.8 pp). 08-11 A/B/C의 −8.80 pp(205 bars)와
   이번 −8.78 pp가 다른 시드에서 일치 — 계보 재현성 확인.
5. **기제(I1)**: dwa_arc의 접촉 시 cap 작동 비율이 31~51 %로 riskcap·stopcap(49~67 %)보다 낮다. 즉 **덜 개입하면서 덜
   부딪힌다**. 정지법칙은 더 자주 감속하고도 crash가 같거나 높다 → 종방향 감속은 이미 한계에 닿았고, 남은 것은 측면이다
   (측면 접촉 비중 57~73 %).

### 정정

앞선 대화에서 stopcap−riskcap이 "밀도에 단조 증가"라고 적었으나 160이 정점(+1.90)이고 205는 +0.86이다.
정확한 서술은 **어느 밀도에서도 이득이 없고 timeout 비용만 커진다**이다.

### 다음

L1 반폭 스윕(측면 가설 H5)이 다음 GPU 작업. 계보 교란을 피하려면 ep25000(v2 계약)에서 도는 편이 낫다 —
T0는 130 bars 위가 분포 밖이고, ep25000은 전 구간 유효하며 dwa_arc가 이미 기준선을 제공한다.

## 2026-09-06 — D4 판정 `CO_ADAPTATION_CONFIRMED`: 정지법칙의 이득을 지우는 것은 동반학습이다

`results/navrl_grid_d4_coadapt_seed521/`, ref5in 계약, 70 bars, seed 521, 2,049 ep/cell, 커밋 b99c103.
T0와 T1은 **같은 기체·같은 출발 체크포인트(ep1900)·같은 1,000 epoch·같은 목표 거리·같은 시드**이고,
오직 학습 루프 안에 riskcap이 있었는지만 다르다.

| cell | crash | capture | timeout |
|---|---:|---:|---:|
| T0 (거버너 off 학습) / riskcap | 15.57 % | 82.97 % | 1.46 % |
| T0 / stopcap | **11.71 %** | 81.16 % | 7.13 % |
| T1 (riskcap 동반학습) / riskcap | 16.74 % | 81.06 % | 2.20 % |
| T1 / stopcap | 17.22 % | 71.22 % | 11.56 % |

| 정책 | stopcap − riskcap | 판정 |
|---|---|---|
| **T0** | **−3.86 pp [−5.95, −1.76]** | 유의. ep1900 원본의 −6.47 pp와 같은 방향·크기 |
| **T1** | **+0.48 pp [−1.82, +2.78]** | CI가 0 포함. ep25000의 −0.34 pp와 같은 그림 |

**결론**: ep25000에서 정지법칙 이득이 없던 것은 밀도도, 0.25 kg 기체도, 6~28 m 목표도, 제동 가정도 아니라
**riskcap과 함께 학습했기 때문**이다. 같은 기체에서 학습 루프의 필터 하나만 바꿔 재현했다. A8의
`FILTER_DEPENDENT`와 같은 기제의 다른 얼굴이다: 동반학습은 그 필터에 정책을 맞추고, 그 결과 더 엄격한 법칙이
얻을 것을 남기지 않는다(T1/stopcap은 timeout 11.56 %만 지불하고 crash는 그대로).

### 미해결 — 교차 루트 1 pp 드리프트

같은 시드·같은 체크포인트인데 A8과 D4의 값이 갈렸다.

| cell | D4 (b99c103) | A8 (71ce1ff) | 차이 |
|---|---|---|---|
| T0/riskcap | 15.57 % (2,049 ep) | 15.57 % (2,049 ep) | **정확 일치** |
| T1/riskcap | 16.74 % (2,049 ep) | 17.46 % (2,050 ep) | −0.72 pp (crash 343 vs 358) |

체크포인트 SHA·시드·계약은 동일하고 `runtime_source_manifest`만 다르다(그 사이 I1 계측·거버너 knob 추가).
T0가 비트 동일하게 재현됐으므로 코드 변경이 일반적으로 결정성을 깨지는 않았다. T1만 갈린 이유는 **미상**이다.
→ **D4 판정은 영향받지 않는다**(네 cell 모두 한 루트·한 커밋의 루트 내 대비). 다만 **다른 커밋의 수치를
1 pp 수준에서 비교하지 않는다**를 규칙에 추가한다. 앞서 "유휴 머신에서 결정적"이라 적은 것은
**같은 커밋 안에서**로 한정해야 한다.

### 이 판정이 논문에 하는 일

초안 §4의 밀도 설명을 대체한다. 새 서술: "정지거리 법칙이 riskcap을 이기는지는 밀도가 아니라 **정책이 어떤
필터와 함께 학습됐는지**로 결정된다. 거버너 없이 학습한 정책에서는 −3.9~−6.5 pp로 이기고, riskcap과 함께
학습한 정책에서는 이득이 사라진다(+0.5 pp). 계보와 무관하게 살아남는 유일한 개선은 원호 기하다."

### 초안 개정 (D1′·D4 반영)

`docs/paper_draft_2026-09-05.md`. §1의 네 주장을 교체하고 §5.1을 신설했다.

- **철회**: "밀도가 오르면 정지법칙 이득이 사라진다". 인용문 블록으로 철회 사유를 본문에 남겼다(계보 교란).
- **새 §1-2**: 어떤 상한 법칙이 옳은지는 **정책이 무엇과 함께 학습됐는지**가 정한다. 거버너 없이 학습한
  세 정책에서 −6.47/−5.51/−3.86 pp, riskcap 동반학습 정책에서 +0.48 pp.
- **새 §1-3**: 원호 기하만 계보를 넘어 살아남는다(다섯 밀도 전부 최저, cap 작동 31~51 % vs 49~67 %).
- **새 §1-4**: 거버너 자체의 이득은 밀도와 함께 커진다(−4.0 → −8.8 pp). 밀도가 무력화하는 것은 필터가 아니라
  **법칙 간의 차이**다.
- **§5.1 신설**: D4 2×2 표(학습 시 거버너 off/riskcap × 평가 riskcap/stopcap)와 D1′ 다섯 밀도 표.
- **§7 한계**: 법칙 비교에 "거버너 없이 학습한 정책에서"라는 단서 필수. dwa_arc 우위는 부호 일관이나 CI 약함.
  교차 커밋 1 pp 비교 금지.
- **§8**: 재적응·밀도 축·기제는 완료로 이동. 남은 것은 star-convex 실켜기, dwa_arc 통계 확정, 실기.
  **측면 접촉 처방을 0번으로 올렸다** — 접촉의 57~73 %인데 아직 손대지 못했고, 틈이 아니라 경로 이탈이 원인이다.

## 2026-09-06 — L1 반폭 스윕 20 cell: 폭을 넓히는 것이 **원호에서만** 값을 한다

`results/navrl_grid_l1_ep25000_seed523/`, contract v2, seed 523, 2,049 ep/cell, 커밋 3b6e7b5.
ep25000, 두 밀도 × 두 법칙 × 다섯 폭. 요약: `python tools/summarize_navrl_grid.py <root> --mechanism`.

| 70 bars | crash | capture | timeout | 개입률 | | 205 bars | crash | capture | timeout | 개입률 |
|---|---:|---:|---:|---:|---|---|---:|---:|---:|---:|
| 직선 0.45 | 5.37 % | 90.43 % | 4.20 % | 17.0 % | | 직선 0.45 | 17.21 % | 69.23 % | 13.55 % | 44.4 % |
| 직선 0.60 | 5.76 % | 83.11 % | 11.13 % | 38.5 % | | 직선 0.60 | 11.96 % | 41.14 % | 46.90 % | 73.8 % |
| 직선 0.80 | 3.71 % | 71.64 % | 24.65 % | 58.5 % | | 직선 0.80 | 7.17 % | 19.77 % | 73.06 % | 87.0 % |
| 직선 1.00 | 3.86 % | 55.69 % | 40.46 % | 67.3 % | | 직선 1.00 | 3.36 % | 11.31 % | 85.32 % | 92.2 % |
| 직선 1.20 | 3.51 % | 49.19 % | 47.29 % | 73.4 % | | 직선 1.20 | 3.61 % | 9.71 % | 86.68 % | 93.7 % |
| **원호 0.45** | 4.49 % | 93.41 % | 2.10 % | 7.4 % | | **원호 0.45** | 14.93 % | 82.92 % | 2.15 % | 20.8 % |
| **원호 0.60** | 3.90 % | 93.61 % | 2.49 % | 9.2 % | | **원호 0.60** | 11.07 % | 85.95 % | 2.98 % | 25.0 % |
| **원호 0.80** | 3.02 % | 94.54 % | 2.44 % | 11.7 % | | **원호 0.80** | 10.69 % | 86.33 % | 2.98 % | 31.2 % |
| **원호 1.00** | 2.73 % | 94.10 % | 3.17 % | 14.1 % | | **원호 1.00** | 10.05 % | 86.77 % | 3.17 % | 36.6 % |
| **원호 1.20** | **1.76 %** | **95.07 %** | 3.17 % | 17.8 % | | **원호 1.20** | **8.64 %** | **87.21 %** | 4.15 % | 43.0 % |

### 판정 — H5는 "기하에 달려 있다"

1. **직선 회랑을 넓히면 임무가 죽는다.** 70 bars에서 capture 90.4 → 49.2 %, 205 bars에서 69.2 → 9.7 %.
   crash는 내려가지만(5.4 → 3.5 %, 17.2 → 3.6 %) 개입률 73~94 %로 사실상 멈춰 선 상태다. omni(timeout 49.8 %)로
   수렴하는 경로를 다섯 점으로 채워 연속적으로 보였다. **고밀도일수록 훨씬 빨리 무너진다**(0.6 m에서 이미 capture 41 %).
2. **원호 튜브를 넓히면 대가가 거의 없다.** 같은 조작이 두 밀도 모두에서 crash를 낮추면서 capture를 **올린다**.
   70 bars: 4.49 → 1.76 % crash, 93.4 → 95.1 % capture. 205 bars: 14.93 → 8.64 %, 82.9 → 87.2 %.
   timeout은 2.1 → 3.2 / 2.2 → 4.2 %로만 오른다.
3. **같은 폭에서 두 기하의 차이가 밀도와 함께 커진다.** w=0.6에서 capture 차이는 70 bars 10 pp, 205 bars **45 pp**.
   w=1.2에서는 46 pp / 78 pp. 직선은 밀집할수록 넓은 띠에 늘 뭔가 들어오지만, 원호는 선회 중 정면 √(0.9R) m까지만
   보므로 곧 비껴갈 장애물을 붙잡지 않는다. **밀도가 높을수록 그 선택성의 값이 커진다.**
4. **최적 폭이 밀도에 따라 다르다.** 70 bars는 1.2 m에서도 안 꺾이고(스윕 범위를 잘못 잡았다), 205 bars는
   0.6 m 이후 포화한다(0.6→1.2에서 crash −2.4 pp에 개입률 +18 pp). 고정 폭은 한쪽을 손해 본다.
5. **기제**: 폭을 넓히면 측면 접촉이 줄고(70 bars 원호 43 → 3건) 회랑 안 접촉이 는다(12 → 16건).
   205 bars 원호는 183 → 14건 / 87 → 121건. 즉 폭은 접촉을 없애는 게 아니라 **측면에서 정면으로 옮긴다**.
   정면 접촉은 감속으로 다룰 수 있으므로 이 교환이 유리한 것이고, 직선에서는 그 감속이 과도해 임무를 삼킨다.

### 폭은 관측 가능한 양으로 정할 수 있다

밀도(막대 수)는 시뮬레이터 파라미터라 드론이 볼 수 없지만, **자기 라이다로 트인 정도는 매 스텝 읽는다.**
D1 게이트의 비접촉 프레임 표본(거버너 off, T0):

| bars | 최근접 표면 | 좌우 중 좁은 쪽 | 회랑 clearance |
|---:|---:|---:|---:|
| 70 | 2.06 m | 2.22 m | 12.00 m |
| 100 | 1.74 | 1.87 | 12.00 |
| 130 | 1.50 | 1.62 | 12.00 |
| 160 | 1.36 | 1.46 | 9.33 |
| 205 | 1.18 | 1.25 | 6.88 |

단조 감소하고 구간이 겹치지 않는다. → **적응형 폭을 "밀도를 안다고 가정"하지 않고 실기에서도 성립하는 형태로
구현할 수 있다.** L2(속도 의존 폭)와 L3(측면 clearance)가 이미 그 구조를 갖고 있어 몇 줄이면 된다.

### 도구

`tools/summarize_navrl_grid.py` 추가. 진행 중인 격자도 한 줄로 본다(`--mechanism`이 접촉별 열 추가).

## 2026-09-06 — 인수인계 문서 작성

`docs/HANDOVER_2026-09-06.md`. 새 세션이 처음 읽을 문서. 프로젝트 목적·시스템 요약·확정된 결과 7건·
진행 중인 격자·인프라(규약)·운영 규칙 7개·내일 할 일 6개·논문 상태·파일 지도.
WORKLOG는 시계열 기록으로 두고, 상태 스냅샷은 이 문서로 분리한다.


## 2026-09-06 — 자체 검증: 83 cell 재계산, 서술 정정 3건, 코드 수정 2건

`docs/verification_report_2026-09-06.md`, 재현 `results/verification_export_2026-09-06/verify.py`.
개수→비율 불일치 0. cond/req 어긋남은 L8 knob 미기록 18건뿐.

**정정 1 (가장 중요)**: "폭은 측면 접촉을 정면으로 옮긴다"는 **정의상 효과**였다. 범주 문턱이 w를 따라가므로 넓히면
재분류된다. 고정 0.45 m 문턱으로 다시 세면 70 bars w=3.0에서 범주 측면 0건 / 오프셋>0.45 m **32/35건**. 맞는 서술:
부딪히는 막대는 폭과 무관하게 0.6~0.7 m 옆에 있고, 넓은 튜브가 그것을 본다. 정의 독립 지표는 **총 접촉 수**(68→23→35).
**정정 2**: 원호 우위의 근거는 부호 5/5(p=0.062, 불충분)가 아니라 역분산 결합 **−1.15 pp [−1.85, −0.45]**.
**정정 3**: 교차 커밋 드리프트는 6쌍 중 **5쌍 비트 동일**, 1쌍 예외(원인 미상). "일반적 드리프트"가 아니다.
**L8 실패 원인**: 프레임 표본으로 복원한 실제 폭이 205 bars에서 **44~45 % 프레임에서 기본폭 미만**(p10 0.10 m).
기준 1.2 m 앵커링 + 바닥 0.1 m가 좁힘을 허용. 설계 결함이지 적응성의 반증이 아님 → 바닥을 w0로 고정(코드), 재실행 내일.
**D4 한계 추가**: 학습 시드 1개라 "동반학습" vs "그 특정 1,000 epoch"를 분리 못 함. T1은 off에서도 +3.8 pp 나쁘나
riskcap 이득(−7.8 pp)은 유지되고 stopcap 추가분만 사라짐 → 결론 유지, 기제 문장 축소.
**주장 2 한계**: "지나갈 자리가 있었다"는 t−1 s 기준. 접촉 순간 틈은 미기록. 측면 접촉은 요레이트 1.3~1.8배·슬립각 2배로
"경로 이탈"은 지지됨.
코드: 조건 기록에 L8 knob 3개 추가, L8 바닥 w0(테스트 갱신). 전체 1,156 tests, 신규 실패 0.


## 2026-09-06 — R-A 드리프트 탐침: A8의 T1/riskcap 358이 단일 예외였다

`results/navrl_grid_r0_drift_probe_T1_seed521/`, 같은 cell 2회, 커밋 4937f77.
rep1 = rep2 = **343 / 1661 / 45 (n 2049)** = D4 값과 비트 동일. A8(커밋 71ce1ff)의 358/1660/32(n 2050)만 어긋난다.
→ 이 cell은 현재 커밋에서 **결정적**이다. 교차 루트 동일 조건 재현은 이제 **8쌍 중 7쌍 비트 동일**, 예외는 A8의 그 한 실행뿐.
원인은 여전히 미상(당시 로그 구조 동일, 동시 부하 기록 없음). 처리: D4 값을 정본으로 쓰고, A8 요약의 T1/riskcap 행은
"재현 안 됨(1회)" 각주. "교차 커밋 비교 금지" 규칙은 유지하되 근거는 "설명 못 한 단일 실행 1건"으로 적는다.


## 2026-09-06 — R-B 시드 반복 착수 (seed 527 완료 22:10, seed 531 진행)

`results/navrl_grid_r1_seedrep_ep25000_s527/` 25/25 완료(커밋 c1c33d62, 2,049 ep/cell, 25 cell 2 h 08 min).
이어서 seed 531을 22:10에 시작했다. 이 시점의 중간 판정표는 3 시드가 모인 뒤 무의미해지므로 남기지 않는다.
**수치와 판정은 아래 2026-09-07 R-B 항목이 정본이다.**


## 2026-09-07 — R-B 완료: 원호 우위는 세 평가 시드에서 재현, P5는 기각(밀도 국소 효과)

`results/navrl_grid_r1_seedrep_ep25000_s531/` 25/25 완료(00:20:47, 커밋 c0ad44bd). 위의 09-06 중간
항목을 대체하는 최종 판정이다. 결합 도구 `tools/pool_navrl_seed_replication.py`, 결합 결과 JSON은
`results/navrl_grid_r1_seedrep_ep25000_s531/pooled_rb.json`. 시드 523은 D1'(좁은 팔)과 L1(1.2 m)에서,
527·531은 R-B 격자에서 읽었다. 셀당 2,049~2,051 에피소드.

**좁은 팔(w 0.45) crash — 원호가 15/15 (3 시드 × 5 밀도)에서 최저**

| 대비 (pp) | seed 523 | seed 527 | seed 531 | 3 시드 결합 (15 cell) | Q (df) | I² |
|---|---|---|---|---|---|---|
| arc − riskcap | −1.15 [−1.85, −0.45] | −1.89 [−2.60, −1.18] | −1.45 [−2.16, −0.74] | **−1.49 [−1.90, −1.08]** | 10.3 (14) | 0 % |
| arc − stopcap | −1.57 [−2.28, −0.87] | −1.03 [−1.71, −0.34] | −1.17 [−1.87, −0.46] | **−1.25 [−1.65, −0.85]** | 16.5 (14) | 15 % |
| stopcap − riskcap | +0.44 [−0.29, +1.18] | −0.84 [−1.57, −0.11] | −0.27 [−1.01, +0.46] | −0.23 [−0.65, +0.20] | 19.7 (14) | 29 % |

시드 간 이질성이 0 %다. 원호 이득은 특정 시드의 성질이 아니다.

**밀도별 결합(3 시드)** — 원호 우위는 모든 밀도에서 같은 부호이고, 정지법칙과 리스크캡의 차이는 저밀도에만 있다.

| bars | arc − riskcap | arc − stopcap | stopcap − riskcap |
|---|---|---|---|
| 70 | −1.87 [−2.67, −1.08] | −0.69 [−1.44, +0.07] | **−1.19 [−2.01, −0.37]** |
| 100 | −1.24 [−2.06, −0.43] | −1.07 [−1.88, −0.26] | −0.17 [−1.02, +0.68] |
| 130 | −0.86 [−1.73, +0.02] | −0.98 [−1.87, −0.10] | +0.13 [−0.78, +1.04] |
| 160 | −1.76 [−2.75, −0.77] | −2.60 [−3.61, −1.59] | +0.84 [−0.21, +1.90] |
| 205 | −2.01 [−3.29, −0.73] | −1.73 [−3.01, −0.46] | −0.28 [−1.58, +1.03] |

**폭 확장(3 시드 결합)**: 70 bars crash −2.18 [−2.81, −1.55], capture +1.39 [+0.54, +2.23].
205 bars crash −5.60 [−6.73, −4.47], capture +4.44 [+3.19, +5.70]. 직선 1.2 m capture는
70 bars 49.19 / 48.85 / 49.44 %, 205 bars 9.71 / 10.64 / 10.05 %로 시드 간 산포가 1 pp 미만이다.

**동결 예측 판정**

- **P1 통과**: 결합 −1.49 [−1.90, −1.08], 15 cell, p = 7.8e−13. 문턱 −0.8 pp를 넘고 CI가 0을 제외한다.
- **P2 통과**: 새 시드 527·531 모두 5/5 밀도에서 음수.
- **P3 6건 중 5건 통과**: seed 527의 70 bars만 −1.32 [−2.43, −0.20]로 부호·CI는 성립하나 사전등록
  크기 문턱 −2 pp에 미달. 나머지(523/531의 70 bars, 세 시드의 205 bars)는 통과. capture는 6/6 비감소.
- **P4 6/6 통과**.
- **P5 기각**: 세 시드 모두 한 밀도씩 CI가 0을 벗어난다. 원인은 노이즈가 아니라 **밀도 국소 효과**다.
  70 bars에서 세 시드의 stopcap − riskcap이 −0.34 / −1.66 / −1.61로 모두 같은 부호이고 결합이
  **−1.19 [−2.01, −0.37]**이다. 100~205 bars에서는 0을 포함한다(523의 160 bars +1.90은 반대 방향의
  단일 이탈). → C3의 "동반학습 계보에서는 정지법칙의 추가 이득이 없다"는 **밀도 조건부**로 다시 쓴다:
  70 bars에서는 약 1.2 pp 이득이 있고, 100 bars 이상에서는 사라진다. 전체 결합은 여전히 0을 포함한다.

**C2 접촉 순간 협착(I4 `pinch_t0`, 시드 527·531의 50 cell, 5,890 접촉)**: dwa_arc 0.45 **1.6 %**(n 1,333),
riskcap 1.8 %(1,686), stopcap 0.9 %(1,610), arc 1.2 4.1 %(763), 직선 1.2 0.0 %(498). 전부 사전 문턱
20 %보다 한 자릿수 아래다 → "지나갈 자리가 있었다"를 **접촉 순간까지** 확장해 쓴다. 고정 문턱
|측면 오프셋 t−1| > 0.45 m 비율은 좁은 팔 62.9~72.0 %. 총 접촉 수는 arc 1,333 < stopcap 1,610 < riskcap 1,686.

**드리프트**: D1'와 L1이 겹치는 4 cell(70·205 bars × dwa_arc·stopcap, w 0.45)은 개수까지 **비트 동일**
(92/2049, 110/2049, 306/2049, 353/2051). 교차 루트 동일 조건 재현은 이제 12쌍 중 11쌍 동일이다.

다음: 초안 §1·§3·§5.2·§5.3·§7 재작성, R-C(학습 시드 반복)는 사용자 실행.


### 커밋 전 독립 감사 (2026-09-07 새벽)

커밋 전에 분석 도구를 **한 줄도 쓰지 않고** 원본 JSON에서 다시 계산했다
(`scratchpad/audit_rb.py`, scipy 1.10.1). 감사가 잡은 유일한 실제 문제는 아래 교차 트리 건이고,
확인 실행으로 해소했다.

**감사가 잡은 문제**: 결합에 쓴 셀들이 **서로 다른 동결 소스 트리**에서 나왔다. seed 523은
`aerial_gym` 트리 `b51c3d2f`(커밋 40d4ec11 / 3b6e7b5e), seed 527·531은 `3aa30cd8`(c1c33d62 / c0ad44bd)다.
그 사이에 L8 knob 3개, I4 접촉 순간 열, L8 바닥 수정이 들어갔다. 이 저장소 규약은 교차 커밋 비교를
금지하므로, 세 시드를 replicate로 묶는 것이 정당한지가 걸린다.

**코드 검토**: 바뀐 경로는 전부 (a) 기록 전용이거나 (b) 이득 0에서 조기 반환이다.
`speed_dependent_half_width`는 `width_per_mps`와 `width_per_open_m`이 모두 0이면 예전과 같은
`return float(config.path_half_width_m)`을 탄다. `open_m` 계산은 `open_width_enabled`(= gain > 0)로
막혀 있어 R-B 셀에서는 아예 호출되지 않는다. 평가기 변경은 기본값 0/1.2/3.0인 env 3개 추가뿐이다.

**확인 실행(추론에 의존하지 않기 위해)**: `docs/specs/grid_r3_crosstree_check_s523.json`,
결과 `results/navrl_grid_r3_crosstree_s523/`. seed 523의 `ep25000_d205_dwa_arc`를 **현재 트리에서**
같은 시드·같은 조건으로 다시 돌렸다.

| | crash | captured | timeout | n | 접촉 | 평균 측면 오프셋 | 개입 배율 |
|---|---|---|---|---|---|---|---|
| 원본 (트리 b51c3d2f) | 306 | 1699 | 44 | 2049 | 296 | 0.6911 m | 0.934264 |
| 재실행 (트리 3aa30cd8) | **306** | **1699** | **44** | 2049 | **296** | **0.6911 m** | **0.934264** |

**비트 동일**. → 세 시드 결합은 유효하다. 교차 루트 동일 조건 재현은 이제 13쌍 중 12쌍 동일이다.

**나머지 감사 결과 (전부 통과)**
- 90 cell 전부 체크포인트 1개(`f70221393660`), 셀별 seed·bars·governor mode·half-width가 명세와 일치,
  cell env는 `NAVRL_SPEED_GOVERNOR*` 외에 아무것도 바뀌지 않았다.
- 에피소드 정산: `crash + captured + timeout − n`이 70 cell 전부에서 **정확히 0**.
- 개수→비율 불일치 0(1e−9 이내).
- 판정에 쓴 15 cell × 3 대비는 **모두 같은 루트 내부** 짝이다. 폭 대비만 seed 523에서 루트가 갈리는데,
  기준 셀이 비트 동일이라 L1 내부 기준으로 계산해도 −2.73 / −6.30 pp로 값이 같다.
- 통계 재현(scipy `norm.ppf`, `chi2.sf`): arc−riskcap **−1.49 [−1.90, −1.08]**, Q 10.3 (df 14, p 0.74),
  대비 p 7.82e−13. arc−stopcap −1.25 [−1.65, −0.85], Q 16.5 (p 0.28). stopcap−riskcap −0.23 [−0.65, +0.20],
  Q 19.7 (p 0.14). 도구 출력과 소수 둘째 자리까지 일치.
- 원호가 crash 최저인 (시드, 밀도) 조합은 독립 재계산으로도 **15/15**.
- 밀도별 stopcap−riskcap: 70 bars −1.19 [−2.01, −0.37](시드별 −0.34 / −1.66 / −1.61로 부호 일치),
  100~205 bars는 0 포함. P5 기각이 밀도 국소 효과라는 판단을 재확인.
- 접촉 기록 무결성: 50 cell 전부 `contact_records_rows`가 실제 행 수와 일치하고 `pinch_t0`가 전 행에 있다.
  접촉 5,890건 중 협착 97건 = **1.65 %**.
- 타이밍: 마지막 셀 종료 00:20:47, 내 후속 작업 시작 00:20:58. 격자 실행 중 무거운 CPU 작업 없음.

전체 스위트 재확인 1,177 tests OK (skipped 4).


## 2026-09-07 — 코드 정비: 빨간 테스트 3건 원인 규명, 통계 공용화, R-B 분석 도구화

평가가 도는 동안에는 동결 경로(`aerial_gym`, `tools`, `resources/robots`)를 건드리지 않고 `tests/`와
scratchpad에서만 작업했다. 격자 COMPLETE 후 일괄 반영. 전체 스위트 **1,177 tests OK (skipped 4)**,
직전 1,157 tests / 실패 3에서 실패 0이 됐다.

**빨간 테스트 3건의 원인은 모두 코드 결함이 아니라 계측의 결함이었다.**
1. `test_navrl_latency_compensate`: 소스를 `SOURCE[start:start+4000]` 고정 창으로 잘라 검사했는데
   `observe()`가 12,036자로 자라면서 LiDAR 백업 게이트가 offset 4,220으로 밀려 창 밖으로 나갔다.
   기능(`navrl_perception.py:799,2034`)은 멀쩡했다. 메서드 본문을 실제로 잘라 보는 `_method_body()`로
   교체하고, 순서 의존이던 `_target_features` 검사도 같은 방식으로 바꿨다.
2. `test_..._heldout_contract`: 고정된 체크포인트(`ppo_260901_1431_...s911`) 디렉터리가 디스크 확보로
   삭제돼 preflight가 exit 2. 런처에서 경로를 읽어 없으면 사유를 밝히고 skip. 함께, 인수 거부 테스트가
   종료코드만 봐서 체크포인트가 없어도 통과하던 약한 단언을 거부 메시지 확인으로 강화했다.
3. `test_..._heldout_summary`: 09-02 결과의 `source_snapshot/`과 셀 로그가 삭제됐고 런타임 파일 11개가
   그 뒤 수정돼 검증이 불가능했다. **기록된 커밋의 blob으로 복구**하는 경로를 넣으니 330개 전부가
   SHA-256으로 입증된다(현재 워크트리 319 + 커밋 복구 10 + 보관 평가기 1). 검증부를
   `verify_runtime_sources()`로 분리하고 `--sources-only`를 추가해, 로그가 없어도 소스 증명은 돌아간다.
   로그 해시 대조가 필요한 전체 요약만 사유를 밝히고 skip한다.

**통계 공용화**: `tools/navrl_stats.py` 신설(Wald 대비, 역분산 결합, Cochran Q, DerSimonian–Laird,
Holm, 부호검정). **비율이 아니라 기록된 개수**에서 계산한다(계획 §4 규약). `summarize_navrl_grid.py`를
여기에 얹었다. 출력 차이는 z를 1.96에서 1.959963984540054로 바꾼 데서 오는 경계 1개 0.01 pp뿐이다.
기존 이력 분석 스크립트 8종은 발표된 숫자를 보존하기 위해 건드리지 않았다.

**R-B 분석 도구화**: scratchpad 일회용 스크립트를 `tools/pool_navrl_seed_replication.py`로 옮겼다.
같은 조건이 두 루트에 있으면 조용히 버리지 않고 일치 여부를 보고한다(위의 4쌍 비트 동일이 이걸로 나왔다).
한 조건에 두 체크포인트가 걸리면 추측하지 않고 거부한다.

**테스트 22개 추가**(`tests/test_navrl_seed_replication.py`, heldout 요약 2건). 합성 데이터로 자족적이라
결과 디렉터리가 지워져도 빨개지지 않는다. 그중 `PreregistrationSyncTest`는 도구의 판정 문턱이
`docs/specs/grid_r1_seedrep_*.json`의 동결된 예측문과 어긋나면 실패한다.


## 2026-09-07 — NPS-Drones 검출기 40 에포크 완주: mAP50 0.579에서 평탄, 최적은 13 에포크

두 머신에 걸친 한 번의 학습이다. 1650 Ti에서 1~9 에포크(에포크당 44분), 나머지 31 에포크를 3070에서
이어 돌렸다(에포크당 2분 30초, 17배). 최종 26 에포크 구간은 1.14시간에 끝났다.
run: `detector_runs/runs/nps_det/s_tiles640_b8_e40/`(저장소 밖, 워크스페이스 루트).
데이터: `datasets/nps_yolo_tiles640` (train 19,659 / val 4,096 타일, 라벨 3,867 박스, `tools/tile_nps_yolo_dataset.py`).
모델 YOLOv5s, 640, batch 8, SGD lr0 0.01, 40 epochs.

| 에포크 | P | R | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| 1 | 0.466 | 0.366 | 0.264 | 0.068 |
| 9 (1650 Ti 마지막) | 0.690 | 0.501 | 0.534 | 0.202 |
| **13 (최적)** | **0.685** | **0.573** | **0.579** | **0.227** |
| 20 | 0.689 | 0.543 | 0.552 | 0.209 |
| 30 | 0.678 | 0.551 | 0.560 | 0.205 |
| 40 | 0.696 | 0.546 | 0.550 | 0.204 |

**곡선은 13 에포크에서 꺾였다.** 9 에포크 시점의 "아직 오르는 중"이라는 판단은 4 에포크만 더 유효했다.
14~40 에포크의 mAP50은 0.545~0.560 대역에 머물고 마지막 5 에포크의 폭은 0.0086에 불과하다. 즉
**40 에포크는 과했고 이 설정에서 이 데이터로는 mAP50 0.58이 천장**이다. 같은 예산을 더 쓰려면 에포크가
아니라 다른 축(입력 해상도, 앵커, 타일 겹침, 증강, 더 큰 백본)을 건드려야 한다.

산출물: `weights/best.pt`(13 에포크, 14.4 MB), `weights/last.pt`(40 에포크). **둘 다 옵티마이저가 제거돼
추론 전용이며 이 파일로는 재개할 수 없다.** 재개가 필요하면 처음부터 다시 돌려야 한다.
곡선·PR·혼동행렬 그림은 같은 폴더에 있고 tfevents 3개(joshuali 1 + fair 2)가 한 폴더에 있어
텐서보드에서 한 줄로 이어 보인다.

**운영 기록 세 가지.**
① 체크포인트가 numpy 2로 저장돼 aerialgym 환경(numpy 1.24)에서 열리지 않는다. Isaac Gym을 깨지 않으려고
   `detector_runs/venv`(rl_study의 torch 2.10 + numpy 2.2.6 상속)를 따로 만들어 썼다.
② **YOLOv5 `utils/general.py`는 임포트 시점에 `os.system("pip install -U ultralytics")`를 실행한다**(34~40행).
   `YOLOv5_AUTOINSTALL`로 막히지 않는다. 셸 pip이 base 환경을 잡아 torch 2.14와 CUDA 13 휠을 받기 시작했고
   디스크 88 % 상태라 중단시켰다. base에는 아무것도 설치되지 않았다. venv에 ultralytics를 먼저 넣어 회피한다.
③ `nohup ... &`만으로는 세션 정리 때 학습이 함께 죽는다(02:14, 오류·OOM 없이 로그가 끊김). **`setsid`로
   분리해야 산다.** 14 에포크까지 저장돼 있어 손실은 없었다.
디스크: 타일 19,659장을 `cache: disk`로 캐싱하면 약 23 GB라 여유가 없어 캐시를 껐다. pip 캐시 8 GB를 비웠다.


## 2026-09-07 — 디스크 정리: 미참조 중간 체크포인트 7.17 GB 회수, 규칙 8-A 제정

Det-Fly 교차 검증(원본 9.34 GB)을 받을 자리를 만들기 위해 정리했다. 지우기 전에 무엇이 실제로
인용되는지부터 셌다.

**조사 결과**: `runs/` 8.4 GB 중 체크포인트가 8.06 GB인데 **결과 JSON이 인용하는 것은 0.12 GB뿐**이었다.
학습 중 주기적으로 저장된 중간본이 나머지 전부다. 로그·설정(csv, tfevents)은 합쳐서 0.34 GB라
회수 대상이 아니다. 예: `recover-curriculum-s1`은 체크포인트 224개 1,862 MB를 갖고 있는데 인용되는
것은 8 MB 하나다.

**삭제**: 932개 중 **870개, 7.17 GB**. 여유 26 GB → 33 GB. 보존은 62개 0.50 GB.
목록은 `tools/audit_checkpoint_references.py --list-deletable`로 뽑았고 세션 scratchpad에
`deleted_2026-09-07.txt`로 남겼다. 삭제 후 재검사에서 **인용 유실은 하나도 늘지 않았다**(11건 그대로).

**정리 중 발견한 기존 사고**: 결과가 인용하는 체크포인트 **4개가 이미 없었다**. 특히
`last_gen_ppo_ep_21750_rew_83.1572.pth`는 seed 911 route-off held-out 평가 6건과 VERIFICATION.md가
인용하는 파일이고, 이것이 없어서 `test_navrl_corrected_nonoverlap_heldout_contract.py`가 건너뛴다.
나머지 7건은 WORKLOG 산문에만 등장한다. 언제 지워졌는지는 기록이 없다.

**규칙 8-A 제정**(`OPERATIONS.md` §8). 산문 규칙("삭제 금지: 최신 terminal checkpoint")이 이미
있었는데도 위 사고가 났다. 그래서 판단을 사람 기억에서 도구로 옮겼다.
`tools/audit_checkpoint_references.py`가 보존 대상을 증거에서 직접 계산한다 —
① 결과 JSON이 인용, ② 추적 파일이 이름으로 고정, ③ 각 run의 최종 `last_gen_*`(없으면 `gen_ppo.pth`).
**모르는 이름은 보존한다**: 삭제 후보가 되는 것은 도구가 주기적 저장본으로 인식하는
`last_gen_ppo_ep_<N>_rew_<X>.pth`뿐이고, `_rlnorm` 변형처럼 패턴에 없는 것은 `unknown`으로 보고만 한다.
`--verify`는 인용된 것이 하나라도 없으면 exit 1이라 정리 직후 사고를 즉시 잡는다.
`tests/test_checkpoint_reference_audit.py` 7개가 세 보존 이유와 fail-safe를 고정한다.

**하지 않은 것**: `datasets/nps_yolo` 3.2 GB(원본 영상에서 뽑은 중간 프레임)는 남겼다. 타일을 다시
만들 때 필요하므로 Det-Fly 작업이 끝난 뒤에 판단한다.


## 2026-09-07 — 종합 계획 작성, 검증 패키지 136 cell 갱신, 기본 브랜치 불일치 발견

**기본 브랜치 불일치.** 원격 기본 브랜치(사이트 서빙 원)는 `research/navrl-env`인데 이 워크트리는 `main`에서
작업·푸시해 왔다. `origin/research/navrl-env`(마지막 커밋 5e527ea, A8 런처·A7 사이트)는 `origin/main`의
**순수 조상**이다(0 뒤처짐 / 31 앞섬). 그래서 09-07 새벽에 main으로 푸시한 사이트 갱신이 배포되지 않았다.
처방은 fast-forward 하나다: `git push origin main:research/navrl-env`. 이력 재작성 없음. 이 세션에서는
기본 브랜치 푸시가 권한 분류기에 막혀 사용자 실행으로 넘긴다. 이후 작업 브랜치를 하나로 통일해야 한다.

**종합 계획** `docs/plans/master_plan_2026-09-07.md`. 두 트랙(진단 논문 A, 실사 인지 B)의 남은 일·순서·기간을
측정 비용에서 계산했다. 근거: 격자 1 cell 4.5~5.1 min(R-B), A8 재적응 1회 **0.81 h**(09-05 세 run 실측
0.80/0.81/0.81), 검출기 1 epoch 2.5 min(3070)·수렴 13~15 epoch. 트랙 A는 R-C(GPU 4 h) 하나가 남았고
병목은 글이라 **D+7(09-14 전후) 제출 가능**. 트랙 B는 Det-Fly가 OneDrive/Baidu 전용이라 **스크립트로 못 받아**
사용자 다운로드가 첫 관문이고, 거리 오차 모델은 MIDGARD 서면 허락에 걸려 **2주(대리 측정) ~ 5주(허락 대기)**.

**검증 패키지** `results/verification_export_2026-09-07/`: 83 → **136 cell**(R-A 2, R-B 50, 교차 트리 1 추가),
루트 13개. `verify.py`는 표준 라이브러리만으로 CSV의 **개수**에서 R-B 결합을 다시 계산한다 —
arc−riskcap −1.49 [−1.90, −1.08] Q 10.3 I² 0 %, 원호 최저 15/15, 70 bars stopcap−riskcap −1.19 [−2.01, −0.37]
세 시드 부호 일치, 폭 확장 70/205 bars −2.18/−5.60, 교차 트리 306/1699/44 비트 동일. 도구 출력과 일치.
README에 Astra에게 묻는 질문 5개와 미리 밝히는 한계 5개를 적었다.


## 2026-09-07 — 브랜치 정책 제정: 작업 브랜치는 `main` 하나

**원인은 git이 아니라 문서였다.** 두 브랜치는 갈라진 적이 없다 —
`origin/research/navrl-env`는 `origin/main`의 순수 조상이었고 fast-forward 한 번으로 지금은 **같은 커밋**
(`e06b68b`)이다. 문제는 원격 **기본 브랜치**가 `research/navrl-env`인데 모든 작업이 `main`에서 이뤄졌고,
`CLAUDE.md`가 작업 브랜치를 `research/navrl-env`라고 **틀리게** 적어둔 것이었다. 그래서 사이트 갱신과
README 도식을 푸시하고도 배포 여부를 확신할 수 없었다. 현재 사이트는 정상이며 새 배너
("원호 튜브의 우위는 평가 시드를 넘어 재현된다 … −1.49 pp")가 서빙되는 것을 확인했다.

**규칙 0 제정**(`OPERATIONS.md` §0): 작업·커밋·푸시는 `main` 하나에서. 장기 작업 브랜치 금지.
**GitHub 기본 브랜치 = `main`, Pages 서빙 = `main`의 `/docs`** — 이 둘이 어긋나면 푸시해도 사이트가
안 바뀐다. 세션 시작 시 `git status -sb` 첫 줄이 `## main...origin/main`인지 확인한다. 예외는
`.codex_worktrees/`의 단기 브랜치뿐이고, 워크트리에 물린 브랜치는 삭제하지 않는다.

`CLAUDE.md`의 낡은 문장을 고쳤고, `tests/test_branch_policy.py` 4개가 두 문서의 브랜치 이름 일치와
Pages 서빙 기술을 강제한다. 판정은 단어 매칭이 아니라 **구조**다: 폐기된 이름은 "이 규칙이 생긴 이유"
블록 안에서만 등장할 수 있고, 규칙 본문이나 `CLAUDE.md`에 나오면 실패한다.

**미완**: `git push origin --delete research/navrl-env`는 GitHub가 거부했다
(`refusing to delete the current branch`). 기본 브랜치를 `main`으로 바꾸는 것은 웹 설정이라
사용자 실행이 필요하다. 순서: ① Settings → General → Default branch → `main`,
② Settings → Pages → Branch `main` / 폴더 `/docs`, ③ 그 뒤 원격 브랜치 삭제.

원격 브랜치는 19개이고 대부분 `codex/*`다. 그중 4개는 워크트리에 물려 있어 삭제 대상이 아니다.


## 2026-09-07 — 외부 감사 반영: 분석 단위를 시드로 올려도 주효과는 살고, 국소 효과는 강등된다

Astra 감사(`results/independent_verification_2026-09-07/`, 커밋 dd8eeda)를 직접 검산하고 반영했다.
감사가 지적한 8건 중 **6건이 실제 결함**이었고 2건은 해석 차이였다. 가장 중요한 것부터 적는다.

**① 분석 단위(핵심).** 15개 셀을 독립으로 취급한 결합은 "이 셀들에 대한 정밀도"이지 새 평가 시드에
대한 일반화가 아니다. 한 시드 안의 다섯 밀도는 같은 정책·장면 샘플러·난수열을 공유한다. 시드를
반복 단위로 삼아(k=3, t, df 2) 다시 계산했다.

| 대비 (crash pp) | 셀 단위 n=15 | **시드 단위 k=3** |
|---|---|---|
| 원호 − riskcap | −1.49 [−1.90, −1.08] | **−1.49 [−2.42, −0.57] p=0.020** |
| 원호 − 정지법칙 | −1.25 [−1.65, −0.85] | **−1.26 [−1.96, −0.55] p=0.017** |
| 정지법칙 − riskcap | −0.23 [−0.65, +0.20] | −0.22 [−1.82, +1.38] p=0.608 |
| 원호 1.2 m − 0.45 m | −2.63 [−3.01, −2.24] | **−2.80 [−4.48, −1.12] p=0.019** |

**세 주요 대비는 시드 단위에서도 0을 제외한다.** 구간이 세 배 넓어지는 것이 3관측의 정직한 대가이고,
그래도 유의하다는 것이 시드 일반화의 근거다. 사용자가 전달한 "−1.2024, p=0.1085"는 주효과가 아니라
**70 bars stopcap−riskcap 국소 효과**의 값이며, 감사 보고서도 "주효과보다 이 국소 차이가 의존성 가정에
훨씬 민감하다"고 적고 있다. 감사 자신의 `recomputed.json`에 주효과 `seed_t` = −1.4942 [−2.4197, −0.5687]
p=0.0201이 들어 있다. 내 `seed_level_t` 구현이 이 값과 scipy에 1e−6 이내로 일치한다.

**② P5 국소 효과 강등.** 70 bars stopcap−riskcap은 셀 단위 −1.19 [−2.01, −0.37](5밀도 Holm p=0.022)이나
시드 단위 −1.20 [−3.06, +0.66] p=0.108이고, 15셀 각각에 Holm을 걸면 유의 셀 0/15다. **탐색적 관찰로
강등**하고 밀도 조건부 처방으로 쓰지 않는다. "100 bars 이상에서 사라진다"도 삭제 — 비유의는 동등성의
증거가 아니다. 동등성을 주장하려면 사전 margin과 TOST가 필요하다(Lakens 2017). 대체 문구는
**"다른 밀도에서는 추가 이득이 검출되지 않았다"**.

**③ verify.py 키 충돌(실제 버그).** `(seed, bars, mode, width)`는 유일 키가 아니다. L1b 적응폭 셀
(`arc_open0p3/0p6/1p0`)이 mode `dwa_arc`, width 0.45로 같은 키를 갖고 crash가 92 대 77·78로 다르다.
게다가 그 루트는 `width_per_open_m`이 CSV에 **빈 값**이라(09-06에 찾은 knob 미기록 18건) 이득으로도
구분할 수 없다. 출력 숫자는 CSV 순서 덕에 우연히 맞았지만 구조가 틀렸다. **시드별 소스 루트를 못박아**
해결하고, 충돌이 남으면 `SystemExit`으로 죽게 했다.

**④ manifest 3개 루트 누락(실제 결함).** A7 루트 3개는 셸 런처로 돌려 `cells.json`이 없고, 내보내기가
그 경우 조용히 건너뛰었다. 결과 JSON 자체가 증언하는 커밋·계약·지문을 기록하도록 고쳐 13/13이 됐다.

**⑤ "bit-identical" 과장.** 교차 트리 재실행은 **기록된 outcome 개수와 집계 텔레메트리**가 일치한 것이지
궤적·난수 상태·텐서 해시를 비교한 것이 아니다. 한 셀이 45개를 보증하지도 않는다. 문구를 정정했다.

**⑥ 명명(실제 결함).** 현재 구현은 원호가 쓸고 지나가는 원판 안의 장애물을 모두 검출하지 못한다.
CPU 반례를 **현재 소스에서 재현**했다: 속도 2.0 m/s·요레이트 1.0 rad/s에서 0.5 m 반사에 대해 직선은
clearance 0.5 m, 원호는 12.0 m를 준다. 호 길이 0.1 m 지점 중심에서 그 반사까지 0.400049 m로 반폭 0.45 m
안이다. **DWA·충돌 안전 보장으로 부르지 않고 `arc-clearance 속도 필터`로 한정**한다. 기하를 고치면
새 버전으로 재평가해야 하며 현재 숫자를 그 성능으로 재사용할 수 없다.

**코드**: `navrl_stats.seed_level_t`(+ 정규화 불완전 베타 기반 Student t sf/ppf, scipy와 1e−6 일치),
`pool_navrl_seed_replication`이 두 단위와 밀도별 이중 표를 출력, `verify.py` 루트 못박기 + 시드 단위,
`export_verification.py` manifest 전수 기록. 테스트 5개 추가(주효과가 시드 단위에서도 0 제외, 국소 효과는
0 포함, 시드 구간이 셀 구간보다 넓음, t 분위수 대조). 전체 **1,193 tests OK**.

**문서**: 초안 §1 주장 2·3, §5.3(이중 단위 표), §7(명명 한계·반례), 확정 계획 C3·C4·P5 행,
VERIFICATION.md, README, 상태 사이트를 같은 기준으로 정정했다.

**미반영(추가 작업 필요)**: episode-level ledger가 없어 군집/짝지음 분석은 불가능하다. 감사가 제안한
새 로깅(scene/layout ID, episode index, initial-condition hash)은 45 cell 재수집 GPU 약 3 h + 구현 4~8 h다.
seed 523 narrow arm을 새 트리로 옮기는 14 cell 재평가(GPU 1~1.5 h)도 미실행.


## 2026-09-07 — Det-Fly 수신 재개, scale-matched arm 사전등록, 좌표 결함 1건 수정

Codex 세션이 사용 한도로 응답만 끊겼고 **다운로드 프로세스는 살아 있었다**(pid 1111614). 어노테이션
13,271개는 완료, 이미지는 4,777/13,271(7.2 GB)이며 약 2 MB/s로 계속 받는 중이다. 실패 0.
전체 스위트 **1,198 tests OK** — Codex가 보고한 사이트 테스트 중단은 재현되지 않는다
(`RESULT_UNAVAILABLE_OR_MALFORMED`는 status.json에 3회 있으나 테스트와 충돌하지 않는다).

**어노테이션만으로 확인한 사실 — Det-Fly 표적은 NPS보다 4.3배 크다.** 예측은 한 건도 보지 않고
배포된 XML 13,271개(box 13,270)를 전수 집계했다.

| 640 px 창 기준 box 대각 | p25 | 중앙 | p75 | p95 |
|---|---:|---:|---:|---:|
| NPS 학습 타일 (14,608 box) | 19 | 25 | 36 | 62 |
| Det-Fly native 4K (13,270 box) | 74 | **109** | 165 | 298 |

**Det-Fly 표적의 75 %가 NPS 학습 표적의 95 %보다 크다.** 따라서 native scale 단독 평가는 도메인 전이와
크기 전이를 분리하지 못한다. 결과 열람 전에 **arm B(scale-matched, `--downscale 4.0`)를 사전등록**했다.
÷4로 960×540을 만들면 Det-Fly 대각 중앙이 27 px로 NPS 25 px와 맞고, NPS의 1920×1080 → 640 타일 구조와도
같다. 두 arm 모두 box를 원본 4K 픽셀로 되돌린 뒤 NMS·IoU·bin을 적용한다. 판정 규칙도 동결했다:
두 arm의 차이가 arm A 값보다 크면 원인은 **크기**(처방: 다중 스케일 학습·앵커 재계산), 둘 다 낮으면
**도메인**(처방: 합동 학습).

**배관 검증에서 결함 1건.** 축소 구현이 각 축을 타일 크기로 따로 clamp해 종횡비를 깨뜨렸다
(2160/4 = 540 → 640, y 3.375배 대 x 4.0배). 되돌릴 때 둘 다 ×4를 곱해 모든 예측이 엉뚱한 자리에 놓였다.
균일 축소 + bottom-right 패딩으로 고쳤고(패딩이 원점을 바꾸지 않아 역변환 불변), raw record의 크기도
작업 해상도가 아닌 원본 4K를 기록하게 했다. threshold·bin·checkpoint는 무변경.

수정 전후를 같은 이미지로 대조했다. GT `[1146,760,1333,808]`에 대해 **수정 후 arm B**의 최상위 예측이
`[1285,762,1312,798]`(신뢰도 0.046)로 같은 자리에 오고, **arm A**는 11~14 px 박스를 신뢰도 0.49로
엉뚱한 곳에서 확신한다. 크기 불일치의 전형적 증상이다. **이 12장은 좌표 검증용이며 P3 결과가 아니다** —
P3는 13,271장 전수로 두 arm을 돌린 뒤에만 판정한다.

다음: 다운로드 완료(ETA 약 90분) → 인덱서 fail-closed 검증 → arm A·B 전수 실행 → 판정.


## 2026-09-07 — Det-Fly P3 전수 완료: size-dominant zero-shot failure

공식 OneDrive 배포를 모두 받았다. XML 13,271개 + JPEG 13,271개,
18,849,340,854 bytes이며 manifest 26,542개의 누락·크기 불일치·`.part`는 모두 0이다.
전 파일 SHA-256, XML–JPEG pairing, JPEG SOF 크기, class·bbox·flag를 검사한 content
manifest SHA-256은 `d8d6875b…`이다. 13,271장에 GT 13,270 box, negative frame 1장이
있다. 전체 평가에서 box를 버리지 않았고, full-width 1개는 `implausible_size`로만 표시했다.

frozen checkpoint `ccd65dc3…`와 사전 고정 threshold로 두 arm을 전수 실행했다.

| arm | images / tiles | IoU 0.3 P / R / F1 / AP | IoU 0.5 P / R / F1 / AP | runtime |
|---|---:|---:|---:|---:|
| native 4K | 13,271 / 424,672 | .0097 / .1668 / .0183 / **.0035** | .0051 / .0873 / .0096 / **.0010** | 1,961.1 s |
| scale-matched ÷4 | 13,271 / 26,542 | .2416 / .3503 / .2860 / **.2382** | .1612 / .2337 / .1908 / **.1126** | 536.6 s |

IoU 0.3 AP 차이 0.2347로 native AP 자체보다 크므로 사전 판정은
**SIZE-DOMINANT ZERO-SHOT FAILURE**다. ÷4로 회복되어도 recall 0.3503, FP 14,587이므로
scale matching을 완성 detector로 해석하지 않는다. 다음 경로는 NPS+Det-Fly 합동 학습,
multi-scale/anchor 재설계, Det-Fly test split 봉인이다. 배경 4종 mapping은 배포
metadata에 없어 작성하지 않았고 source group 010/020을 대체 slice로 보고했다.

raw/report SHA-256은 native `a98e952d…` / `ca45d1f8…`, scale-matched
`4b0277a6…` / `421aeed8…`이며 각 receipt와 독립 재계산이 일치했다.


## 2026-09-07 — Det-Fly 누수 방지 split + NPS 통합 dataset v1 완료

Det-Fly는 video ID 없이 `010`/`020` 그룹과 숫자 ID만 배포하므로 frame 무작위 split을
금지했다. 코드가 P3 prediction/report를 전혀 읽지 않고 source structure만으로 결정하도록
규칙을 고정했다: 더 큰 group은 test, 나머지는 최대 ID gap에서 나누고 큰 쪽은
train이다. 결과는 train=`010` ≤4333 4,200장, val=`010` ≥4752 2,158장,
test=`020` 전체 6,913장이다. 경계 ID 차이는 419이고 test group은 development와 다르다.

검사: 원 JPEG exact SHA duplicate 0, exact 64×36 thumbnail cross-split 0. dHash Hamming ≤2가
2,963개지만 저정보량 하늘 충돌라 누수 근거로 쓰지 않았다. 구조적 source-group
분리와 exact SHA만 gate다. sealed test 6,913장 SHA는 `3ae8bfc0…`이고 학습 YAML은
`test:` key가 없다. P3 결과 후에 split을 만든 순서상 한계도 receipt에 명시했다.

NPS 기존 640 tile은 복사하지 않고 file list로 참조했다. Det-Fly development에서는
P3와 같은 native 640/overlap 128 crop으로 positive 전부 + GT와 교차 0인 negative 1장/frame을
만들었다. train 29,824 samples/20,573 boxes, val 9,307/6,921, 합계 39,131/27,494다.
비정상 full-width annotation 1장은 원 index에는 남기고 학습/val tile에서 frame을 제외했다.

`verify_nps_detfly_joint_dataset.py`가 39,131 sample의 SHA·size·label·source unit·seal을 전수
재검사해 PASS. train/val source unit 교차 0, exact image 교차 0, sealed test 유입 0.
YOLOv5 `check_dataset`도 train/val 경로를 정상 해석했고 `test=None`. 생성물 917 MB,
남은 디스크 약 14 GB. joint manifest SHA `b6d8282e…`, dataset receipt SHA `ef9babda…`.


## 2026-09-08 — 합동 detector·P4 완료, P5 KF v1 기각

NPS+Det-Fly 합동 detector를 사전 동결한 batch 8, 30 epochs, 320–960 multi-scale 계약으로
학습했다. RTX 3070은 batch 8에서 compute 약 96%, 약 188 W로 이미 포화에 가까워 VRAM 점유만
늘리는 batch 16 변경은 하지 않았다. validation fitness가 가장 높은 zero-based epoch 26의
P/R/mAP50/mAP50-95는 `0.77634 / 0.65901 / 0.69167 / 0.32339`다. test 접근 전에
checkpoint SHA-256 `aab12f39…00ac`를 동결했다.

그 뒤 sealed Det-Fly `020` 6,913장을 두 arm에서 한 번 평가했다. native 4K IoU 0.3 P/R/AP는
`0.27291 / 0.86400 / 0.73887`, TP/FP/FN은 `5,972 / 15,911 / 940`이다. scale-matched ÷4
진단 arm은 `0.59319 / 0.58478 / 0.59719`다. NPS-only native AP30 `0.00354`의 크기 실패는
회복됐지만 confidence 0.25 precision이 낮다. test에 맞춰 threshold를 변경하지 않았다.

P4는 NPS validation 2,296 frames/7 clips, test 1,725 frames/8 clips에서 Top-K=5 후보를 생성했다.
각 후보는 `[u,v,w,h,confidence,appearance_64D]`이며 원 clip timestamp를 보존한다. schema, semantic,
manifest, compressed payload hash 검증은 두 split에서 모두 PASS했다. appearance는 parameter-free
RGB-grid/histogram descriptor이며 learned ReID 주장이 아니다.

P5 고정 KF v1은 validation에서 CNN-only보다 낮았고, test에서도 frame hit
`0.61449 → 0.46551`, proxy false lock `0.24501 → 0.48426`, center error
`1.9127 → 3.9748 px`로 악화했다. **KF v1은 REJECTED**다. 원 track ID와 intrinsic이 없어 실제
ID switch/FTLR와 degree bearing error는 unavailable이다. producer mean `61.43 ms`는 Det-Fly 평가와
GPU를 공유한 contended offline 측정이라 배포 지연시간으로 쓰지 않는다.

전체 Python suite는 올바른 aerialgym 환경에서 **1,213 tests OK, 4 skipped**다. SVG XML과 실렌더,
JSON, Python compile, `git diff --check`가 통과했다. 정적 사이트 JS는 새 perception 계약을 통과한 뒤
기존 `status.json`의 Track-B `RESULT_UNAVAILABLE_OR_MALFORMED`와 오래된 기대값 충돌에서 중단되며,
이번 perception 변경과 무관한 선행 문제로 보존한다.


## 2026-09-08 — P6/P7 temporal association 완료, Transformer validation 선택

결과를 보기 전에 commit `5b3ee5e`에서 P6/P7 계약과 코드를 고정했다. 두 arm은 같은 P4 Top-K=5
후보만 읽으며 NPS train clip에서 학습하고 validation clip에서 checkpoint와 arm을 선택한다. target
identity가 없으므로 현재 frame에서 어떤 UAV annotation과든 IoU≥0.3인 후보를 supervision으로 삼고,
이를 ReID 또는 ID-switch 평가로 부르지 않는다.

NPS train 13,510 frames/35 clips의 연속 manifest와 candidate 67,550개를 만들었다. candidate 전수
schema·semantic·manifest·hash 검증이 PASS했고 payload SHA-256은 `bd28f4e2…b19061`이다. 후보 생성은
RTX 3070에서 31.43 frames/s였고 mean latency는 27.92 ms/frame이다.

GRU T=8은 validation loss가 첫 epoch 뒤 악화해 epoch 0이 선택됐으며 utility `0.63153`이었다.
Transformer T=16은 epoch 5가 선택됐고 utility `0.67247`이었다. 네 arm의 validation 결과는 다음과 같다.

| arm | frame hit | proxy false lock / selected | utility |
|---|---:|---:|---:|
| CNN-only | 0.81490 | 0.15492 | 0.66551 |
| KF v1 | 0.62631 | 0.36652 | 0.26394 |
| GRU T=8 | 0.78659 | 0.16466 | 0.63153 |
| Transformer T=16 | 0.80880 | 0.14424 | **0.67247** |

고정 rule에 따라 Transformer를 선택했다. CNN-only 대비 hit는 14 frame 줄고 proxy false lock은 30 frame
줄어 utility가 `+0.00697` 높다. validation 2,296 frames/7 clips만의 선택이고 test는 입력으로 사용하지
않았다. 독립 evaluator가 frozen checkpoint를 다시 읽어 같은 metrics를 재현했고, 압축 해제 prediction
content SHA-256도 training output과 동일한 `b6ca57c0…bba60`이었다.

## 2026-09-08 — P7b/P7c 완료 및 좌표 오류 정정

후보를 보존하는 P7b와 optical-flow/GMC를 추가한 P7c를 구현했다. 첫 P7c는
축소 좌표와 원본 좌표를 혼용한 후보 매칭 버그로 무효 처리하고 원 결과를 보존했다.
정정 commit `3ce7d8d`에서 cache와 P7c를 v2로 다시 실행했다.
utility는 기존 P7 0.67247, P7b 0.67944, corrected P7c 0.68554이며 P7c를 선택했다.
기존 P7 대비 hit −9, false lock −39지만 no-lock과 평균 재획득 시간은 증가했다.
독립 재로드 prediction bytes 일치. test 미실행, P7d는 track-ID 데이터 대기.
전체 Python 1,219 tests OK (4 skipped). 사이트 테스트는 기존 status 데이터 기대값
충돌로 실패했다. [상세 결과·hash](results/perception_p7bc_2026-09-08/README.md).

## 2026-09-08 — P7e 미채택 및 streaming 구현

사전등록 `f71079c` 후 crop-validity CNN을 train clip 3-fold로 평가하고 최종 8 epochs
학습했다. validation utility 0.52352로 P7c v2 0.68554보다 낮아 미채택했다.
`1d8cade`에서 프레임 단위 detector → motion/GMC → T16 API와 검증기를 구현했다.
GT는 온라인 API에 전달하지 않는다. 전체 cached replay는 logits/rank 정확 일치했다.
전체 RGB 두 번 실행은 historical cache와 rank 5/2,296 차이로 strict parity FAIL이다.
기존 producer도 현재 환경의 첫 프레임에서 historical cache와 다르지만 새 pipeline과는
동일했다. 환경·수치 재현성 원인은 아직 미확정이다. 실패 결과를 보존했다.
두 번째 RGB decode 포함 mean 69.38 ms, 14.41 FPS; 실기/ROS/PPO 비용은 제외했다.
P7c를 유지하며 NPS test는 사용하지 않았다. Python 1,221 tests OK (4 skipped).
[결과·hash·한계](results/perception_p7e_streaming_2026-09-08/README.md).


## 2026-09-07 — P3 Det-Fly zero-shot 완료: 실패의 지배적 원인은 도메인이 아니라 **크기**

13,271장 전수, 두 arm, 예측 열람 전 동결한 규칙으로 판정했다.

| IoU 0.5 | arm A native | arm B scale-matched ÷4 |
|---|---:|---:|
| AP | **0.0010** | **0.1126** |
| 정밀도 | 0.0051 | 0.1612 |
| 재현율 | 0.0873 | 0.2337 |

차이 0.1116이 arm A 값 0.0010의 **111배**다. 동결 규칙에 따라 판정은 **크기**다.

크기별 재현율이 결정적이다. native arm은 64 px를 넘으면 **완전히 실패한다** — 64–128 px 4,961개 중 4개,
128 px 이상 2,151개 중 0개. Det-Fly 박스의 **54 %가 64 px를 넘는다.** ÷4로 축소해 학습 분포에 넣으면
같은 구간이 0.246으로 회복된다. 반대로 12–20 px 구간은 native가 0.177로 더 낫다(축소하면 3–5 px가 되어 사라짐).

**도메인 성분도 남는다**: arm B 0.1126은 NPS 자체 검증 0.579의 19 %이고 사전등록 문턱 0.33 미달이다.
크기를 맞춰도 5분의 1이므로 크기가 지배적이되 유일한 원인은 아니다.

처방은 **다중 스케일 학습·앵커 재계산**이 먼저이고, 그 뒤에 남는 격차가 진짜 도메인 격차다.
합동 학습은 그다음이다. 원자료 `detector_runs/p3_detfly_{native,scale_matched}/`.

데이터 확보: 26,542 파일 18.85 GB, 실패 0. 첫 실행에서 8개가 연속 구간에서 끊겨 워커를 줄여 재시도해
받았다. 인덱서 fail-closed 검증 통과(13,271장 / 13,270 박스 / 어려움 990 / 잘림 2,811).
검증 중 걸린 2건은 데이터 성질이었다 — 객체 없는 프레임 1장은 **음성 프레임으로 보존**(오검출 측정용),
전체 폭 3840×17 박스 1건은 **제외하지 않고 표시만** 했다(결과 전에 불리한 GT를 빼지 않는다).


## 2026-09-09 — streaming 재현성 원인 확정(환경 불일치), 병목은 GMC 아닌 광류, P8-lite 계약 초안

보고서 `docs/plans/perception_streaming_findings_2026-09-09.md`. 재학습·threshold 변경·test 열람·
원본 cache 덮어쓰기 없음.

**① 재현성 — 원인은 실행환경 불일치다.** 같은 프레임을 같은 스크립트·같은 가중치로 두 환경에서 돌렸다.

| 환경 | Python/torch/CUDA/cuDNN | 60프레임 완전일치 | confidence 최대 상대차 |
|---|---|---:|---:|
| `detector_runs/venv` | 3.10 / 2.10.0+cu128 / 12.8 / 9.10.2 | **60/60** | **0.000e+00** |
| `datasets/detenv` | 3.8 / 2.4.1+cu121 / 12.1 / 9.1.0 | 0/60 | **0.45** |

cache는 `venv`로 만들어졌는데 RGB 재실행이 `detenv`로 돌았다. cuDNN 9.1 대 9.10.2로 컨볼루션 커널이
달라 TF32·deterministic 플래그로는 메울 수 없었던 것이다. 첫 프레임 차이가 6e-4로 작아 보인 것은 우연이고
60프레임 전체에서는 45 %까지 벌어진다. **"5프레임 선택 불일치"는 증상이지 원인이 아니다.**

`venv`로 전체 2,296프레임 RGB 감사를 새 경로 `stream_rgb_venv_v1.json`에 재실행한 결과
**rank_mismatches 0, rank_parity_pass True, candidate_frame_mismatches 0**이고 selected 2122 /
no_lock 174 / false_lock 274 / center error 1.941796 / loss 106이 cached replay와 전부 일치한다.
새 baseline 채택은 불필요하다 — 기존 frozen output이 그대로 재현된다. RGB 실행 환경을 `venv`로 고정 권고.

**부수 발견**: candidate receipt에 Python·torch·CUDA·cuDNN 버전이 없다(device_name·fp16만 있음).
이번 혼선의 근본이며 receipt 스키마 보강을 제안한다. 조사 중 NPS 단독 `best.pt`(`ccd65dc3…`)로 잘못
실행했으나 SHA 게이트가 즉시 거부했다 — cache가 쓴 detector는 `aab12f39…`(joint)다.

**② 병목은 GMC가 아니라 광류다.** validation 119프레임 분해(1280×960 → flow 640×480):
Farnebäck **36.58 ms(97.7 %)**, features 0.48, mask/grid 0.22, **RANSAC 0.17 ms(0.4 %)**.
OpenCV 스레드는 지렛대가 아니다(1개 36.9 → 24개 36.0 ms, 출력은 스레드 수 무관 비트 동일).

**출력 보존 개선안(실측)**: flow는 `previous_gray`·`gray`만 필요하고 candidates는 그 뒤 마스크부터
쓰이므로, CPU 광류를 GPU 검출기와 겹칠 수 있다. 프로토타입에서 순차 112.3 ms → 겹침 74.7 ms
(37.6 ms 절감, 33 %)이고 **flow 출력 비트 동일**이다. 현재 pipeline에 적용하면 frame 62.13 → 약 35.8 ms,
decode 포함 67.28 → 약 40.9 ms로 **14.86 → 약 24 FPS** 추정. 구현은 사용자 승인 대상이며 적용 시
전후 latency와 ranks·hit·false-lock·no-lock·reacquisition을 함께 보고한다. flow 해상도·빈도·FP16·
다른 알고리즘은 입력 분포를 바꾸므로 별도 계약으로 분리한다.

**③ P8-lite/P9 입력 계약 초안.** PPO 연결 없음. 측정된 것만 쓴다 — center error mean 1.942 /
median 1.034 px, hit rate 0.8049, no-lock 7.58 %, false-lock 12.91 %, loss 106회, reacquisition
mean 0.470 s / max 19.933 s, latency p50 67.18 / p95 70.32 ms. **degree bearing·metric range·실제
ID-switch는 만들지 않는다**(intrinsics·거리 GT 없음, NPS는 영상당 UAV 1기라 identity 전환 측정 불가).
error model은 시간 상관을 갖는 4성분(분위수 직접 샘플링 center offset, 2-state Markov miss burst,
false-lock burst, latency)으로 두고, 입력 schema는 선택 후보 1개 + `lock_state`/`age_frames`/`latency_ms`다.
NO_LOCK은 0으로 채우지 않고 명시적 무효 플래그로, STALE 문턱은 사전등록, reset은 sequence 경계에서.
**세 처리 모두 PPO 연결 전 별도 승인 대상.**

전체 스위트 1,221 tests OK (skipped 4).


## 2026-09-09 — receipt 스키마 보강과 환경 오지시 교정

**스키마**: `tools/runtime_fingerprint.py` 신설. Python·torch·CUDA·cuDNN·OpenCV·numpy 버전과
TF32/benchmark/deterministic 플래그, device 이름·compute capability를 실행 프로세스에서 직접 읽는다.
GPU 수치를 담는 receipt 4곳에 심었다 — `run_perception_candidate_producer`,
`build_perception_motion_features`, `eval_detfly_zeroshot`, `prepare_detfly_dataset`.
`differences(old, new)`가 재현 실패 시 어느 축이 달라졌는지 바로 짚는다. 두 환경에 실제로 걸어보니
torch·cuda·cudnn·numpy·python·platform·executable 7개 축의 차이를 정확히 출력한다.

1프레임 실행으로 receipt에 `runtime`이 실제로 기록되는 것을 확인했다
(python 3.10.19 / torch 2.10.0+cu128 / cuda 12.8 / cudnn 91002 / cudnn_allow_tf32 True).

**교정 — 명세가 사고의 원인을 지시하고 있었다.** `docs/specs/perception_streaming_v1.md`가
"RGB 실행 환경은 `datasets/detenv/bin/python`"이라고 적고 실행 예시까지 그 인터프리터로 주고 있었다.
이것이 09-08 parity 실패의 직접 원인이다. `detector_runs/venv`로 고치고, 왜 다른 환경에서는 재현되지
않는지(cuDNN 9.1 대 9.10.2, 같은 60프레임에서 최대 45 % 차이)를 함께 적었다. "검증 상태" 절의
"rank 5개가 달라 gate FAIL, 원인 미확정"도 해소 사실로 대체했다.

인수인계 문서 상단에 해소 표시를 달고 작업 경계의 detenv 지시를 취소선으로 정정했다.
`results/perception_p7e_streaming_2026-09-08/`의 frozen `summary.json`은 **덮어쓰지 않고** README에
후속 문단을 붙였다 — 그 status는 당시 기록으로 유효하고, 원인이 모델이 아니라 환경이었다는 사실을
가리키게 했다.

**규칙 0.1 제정**(`OPERATIONS.md`): GPU 수치를 담는 receipt는 실행 스택을 기록한다. perception
streaming RGB 실행 환경은 `detector_runs/venv`다. `tests/test_runtime_fingerprint.py` 8개가 이 규칙과
명세의 환경 단일성을 강제한다 — 특히 명세가 `detenv`로 실행하라고 다시 적으면 실패한다.

**작업 중 낸 결함 1건**: 임포트를 AST 없이 정규식으로 끼워 넣다가 다중 행 임포트 중간을 갈랐고,
`build_perception_motion_features.py`에는 `sys` 임포트가 없어 `NameError`가 났다. 테스트 모듈 2개가
임포트 실패로 통째로 사라져 스위트가 1,221 → 1,203으로 줄었는데, 이 숫자 감소가 아니었으면 통과로
보였을 것이다. AST로 마지막 최상위 임포트를 찾아 다시 넣고 `sys`를 추가해 해결했다.
전체 **1,229 tests OK (skipped 4)**.


## 2026-09-09 — perception 우선 계획 재작성: 앞서 제안한 "다중 스케일 학습"은 이미 완료된 중복이었다

계획 `docs/plans/perception_next_plan_2026-09-09.md`.

**정정**: 09-09 초안에서 2순위로 제안한 "검출기 다중 스케일 학습·앵커 재계산"은 **중복 실험이다.**
`runs/nps_detfly_joint/yolov5s_ms_b8_e30_s0/opt.yaml`이 `multi_scale: true`이고 NPS 단독
checkpoint에서 warm-start해 joint 데이터로 30 epoch 학습돼 있다(P3-F, seed 0). 효과도 측정돼 있다.

| Det-Fly IoU 0.5 | NPS 단독 (P3 zero-shot, 13,271장) | joint+multi-scale (P3-F, 6,913장) |
|---|---:|---:|
| native AP | 0.0010 | **0.7166** |
| native 재현율 | 0.087 | **0.839** |
| scale-matched AP | 0.1126 | 0.4137 |

**두 수치를 같은 실험의 전후로 읽으면 안 된다.** P3는 Det-Fly 미노출 모델의 zero-shot 전수 평가,
P3-F는 Det-Fly `010`을 학습에 쓴 모델의 **validation** 성적이다. 0.7166은 일반화 성능이 아니다.
스트리밍 파이프라인이 이미 이 joint detector(`aab12f39…`)를 쓰므로 P3의 처방은 적용된 상태다.
용어도 "진짜 도메인 격차" → **"크기 보정 후 잔여 도메인 격차"**로 교정했다(배경·압축·시점·광학은 남는다).

**남은 것과 순서**: S1 광류 겹침(반나절) → S2 P8 오차 모델(1~2일) → S3 P9 주입기(2~3일) →
S4 봉인 test 개봉(마지막 1회). P5를 빼면 **test는 한 번도 열리지 않았고**
joint 데이터셋의 `training_yaml_contains_test`가 false다. 이 봉인은 파이프라인 확정 후에만 연다.

**S1의 "비트 동일" 표현 규칙**: 프로토타입은 flow 배열만 확인했다. 최종 문장으로 쓰려면 validation
2,296프레임에서 ① rank/candidate 불일치 0 ② **motion feature 5×12 배열 전 프레임 비트 일치**
③ selected/hit/no-lock/false-lock/center error/loss/reacq 전부 일치가 모두 성립해야 한다.
그전에는 "출력 보존 예상"으로만 쓴다. benchmark는 `detector_runs/venv`, **GPU 유휴**, 3회 반복,
mean/P50/P95 전부 보고. **Track A R-C와 동시 GPU 실행 금지** — latency 측정이 오염된다.

**S2는 크기 구간별 조건부 분포로 잰다.** P3에서 크기가 지배 변수임이 확인됐으므로 평균 하나로는
시뮬에 잘못된 분포를 주입하게 된다. degree bearing·metric range·실제 ID-switch는 여전히 만들지 않는다.


## 2026-09-09 — README 영어 전면 재작성, 사이트 갱신

**README**: 496줄 전부 영어로 다시 썼다(한글 0자, 내부 링크 20개 전부 유효). 한국어 원본은 세션
scratchpad에 백업했다. 구조를 재편해 안전필터와 인지를 각각 하나의 서사로 묶고, 흩어져 있던
날짜별 update 블록 5개를 §Status 하나로 통합했다.

새로 담은 것: 원호 결과의 **셀 단위/시드 단위 이중 보고**, arc-clearance 속도 필터라는 **명명 제한**과
반례, P3의 크기별 재현율 근거(native가 64 px 초과에서 4,961개 중 4개·2,151개 중 0개, Det-Fly의 54 %가
그 위), **0.0010 → 0.7166을 전후로 읽지 말라는 경고**(zero-shot 대 학습 데이터 포함 validation),
"크기 보정 후 잔여 도메인 격차"라는 정확한 표현, streaming 환경 불일치 사건과 그 교훈, 사고에서 나온
운영 규칙 4개(§0 단일 브랜치, §0.1 실행 스택 기록, §8-A 체크포인트 수동 삭제 금지, 실행 중 동결 경로).

**사이트**: 배너를 streaming parity 해소와 크기 판정으로 교체했다. P3 절에 크기별 재현율 근거와 잔여
도메인 격차를 넣고, joint detector 절에 전후 오독 경고를 달았다. streaming 절을 신설해 환경 불일치
사건과 광류 병목(Farnebäck 97.7 %, GMC RANSAC 0.17 ms), 겹침 프로토타입 실측(112.3 → 74.7 ms)을 적었다.

## 2026-09-09 — S1 CPU flow/GPU detector overlap 완료

후보 비의존 Farnebäck flow를 단일 CPU worker로 분리해 GPU detector와 겹치고, 후보 의존 GMC는
detector 완료 뒤 수행하도록 streaming pipeline을 변경했다. `--serial-flow` 기준선과 각 프레임
timing 저장, runtime fingerprint, candidate/rank/motion byte/전체 metric fail-closed gate를 추가했다.

`detector_runs/venv`, RTX 3070, validation 2,296프레임에서 직렬·겹침을 교차 순서로 각 3회 실행했다.
여섯 실행 모두 candidate mismatch 0, rank mismatch 0, 5×12 float32 motion byte mismatch 0이며
motion SHA `33c1af29…4e4f9d`와 모든 하위 지표가 동일했다. NPS test는 사용하지 않았다.

3회 pooled decode 포함 latency는 직렬 mean/P50/P95 67.91/67.89/70.64 ms,
겹침 44.49/45.37/47.48 ms다. 실행별 평균 FPS의 평균은 14.72 → 22.48로 52.65 % 증가했다.
학습 compute job은 없었고 GPU snapshot과 원본 artifact hash를 receipt에 보존했다.
clean-tree 전체 Python 1,231 tests OK (4 skipped).
[결과](results/perception_streaming_overlap_s1_2026-09-09/README.md). 다음은 P8 오차 모델이다.
마크업·상대 링크 검사 통과. 스냅샷 재생성.

전체 스위트 1,231 tests OK (skipped 4).

## 2026-09-09 — P8 조건부 오차 모델 측정

계약 `31ee02f`에서 결과 관찰 전 sqrt(GT area) 크기 경계 8/16/32/64 px,
IoU .3, single-GT eligibility, .5 s gap, censoring과 sparse support 규칙을 고정했다.
코드 `48852a7`로 frozen P7c validation과 S1 overlap 3회 timing을 hash 확인 후 집계했다.

전체 2,296프레임의 기존 any-GT 지표는 정확히 재현됐다. 단일-GT는 1,310프레임이며
986프레임에는 2~5개의 GT가 있다. 조건부 구간별 개수는 0/271/849/188/2다.
<8 px와 >=64 px는 지원 부족이며 32~64 px NO_LOCK 전이행도 outgoing 5개로 부족하다.
27개 eligible segment, 1,283개 전이의 실제 관측 간격은 약 50~103 ms다.
조건부 completed reacquisition은 65회, mean .221 s/max .801 s이며, 전체 baseline의
102회/.470 s/19.933 s와 모집단·중도절단이 다르므로 직접 성능 개선으로 해석하지 않는다.

model/frame/burst 세 산출물을 별도 경로에서 다시 생성해 SHA가 모두 일치했다.
표본·전이 보존, 확률합, paired error correspondence, frozen 전체 지표를 검사했다.
PPO·test는 미실행. [원자료와 receipt](results/perception_p8_2026-09-09/README.md).
clean-tree 전체 스위트 1,237 tests OK (skipped 4); P8 신규 6개 포함.


## 2026-09-09 — P9 오차 주입기 완료: 적합도 gate 통과, 시뮬레이터 연결

코덱스 세션이 사용 한도로 끊긴 지점에서 이어받았다. P9 오프라인 모델은 이미 gate를 통과한 상태였고,
남아 있던 시뮬레이터 연결부와 provenance를 검증해 커밋했다. 코덱스가 마지막에 본 테스트 오류는
**코드 결함이 아니라 호출 방식 문제**였다(이 저장소의 `tests`는 패키지가 아니라 모듈 경로 호출이 실패).
올바른 방식으로 전체를 돌리면 **1,243 tests OK (skipped 4)**.

**적합도(64 replicas, seed 1701)**

| bin | 실제 프레임 | 생성 프레임 | 상태점유 TV | latency KS | 판정 |
|---|---:|---:|---:|---:|---|
| 1 | 271 | 17,344 | 0.0415 | 0.00796 | 통과 |
| 2 | 849 | 54,336 | 0.0051 | 0.00396 | 통과 |
| 3 | 188 | 12,032 | 0.0222 | 0.00695 | 통과 |

문턱은 occupancy TV 0.05 / transition max 0.06 / offset KS 0.1 / latency KS 0.05이고 전부 여유 있게
통과했다. 재현성도 확인됐다 — 같은 seed는 동일 SHA, 다른 seed는 다른 SHA.

**세 번 만에 통과한 과정을 기록으로 남긴다.** v1은 전이를 "현재 프레임 크기"에 귀속한 구현 오류와
크기 필터 후 비연속 프레임을 이웃으로 취급한 집계 오류로 실패했다. v2는 코드 오류가 아니라 271개
표본의 raw 전이 MLE가 관측 점유율과 일관된 정상분포를 만들지 못하는 **유한표본 문제**로 bin-1 TV
0.05495에서 근소하게 실패했다(raw 정상분포 HIT 0.697 대 관측 0.635). v3은 임계값을 건드리지 않고
관측 전이에서 KL 변화가 최소가 되도록 주변분포를 관측 점유율에 맞추는 stationary balancing을
**사전 기록한 뒤** 적용했다. 필요한 최대 행 조정은 0.0253으로 이미 고정된 전이 허용오차 0.06 안이다.
**실패한 v1·v2 산출물을 삭제하지 않고** `results/perception_p9_v{1,2}_failed_2026-09-09/`로 보존했다.

**시뮬레이터 연결**: `navrl_empirical_error.py` 신설, `NAVRL_P9_ERROR_MODEL`로 켠다. 기존 노이즈
훅(`NAVRL_PERCEPTION_PERTURB`, `NAVRL_DETNOISE_*`, `NAVRL_DETECTION_LATENCY_S`, `NAVRL_RANGE_ERROR_M`,
`NAVRL_DETECTOR_CHECKPOINT`, `NAVRL_POSE_*`)와 **상호배타**로 막아 입력 계약이 섞이지 않게 했다.
결과 JSON에 `cfg_p9_empirical_error_{enabled,sha256,seed}`를 기록한다.

**모델이 만들지 않는 것**(P8에 없으므로): metric range 오차, confidence 오차, false-lock range.
모두 clean 해석값을 유지한다. 미지원 크기 구간은 사전 고정한 nearest-supported 규칙으로만 처리한다.

**주의(코덱스 인계 사항)**: 관측 간격이 50~103 ms이므로 측정 전이확률을 시뮬레이션 매 프레임에
그대로 적용하면 안 된다. 주입기는 `p_stay(dt) = p_stay(ref_dt)^(dt/ref_dt)` 경쟁위험 변환으로 처리한다.

다음은 P10이다. 계획서상 단순 평가가 아니라 **동일 관측 차원을 유지한 채 P9 오차에 PPO를 재적응**시킨 뒤
별도 seed에서 비교하는 4-arm(기존/재적응 × clean/P9) 설계다.

## 2026-09-09 — P10 완료: P9 오차 비용 −4.57 pp 확인, 재적응 효과는 유의하지 않음

4-arm(기존/재적응 × clean/P9) × 평가 시드 2개 = 8셀을 205 bars에서 완주했다. 전체 수치와 receipt
경로는 `results/perception_p10_2026-09-09/{README.md,summary.json}`.

**사전등록 주 추정량 — adapted-P9 − source-P9 (시드 541+547 결합, 정규근사 95% CI)**

| 지표 | 차이 | 95% CI |
|---|---:|---|
| capture | +1.41 pp | [−0.38, +3.21] |
| crash | −0.73 pp | [−2.44, +0.98] |
| timeout | −0.68 pp | [−1.39, +0.03] |

**셋 다 0을 포함한다.** 시드별로도 +1.79 / +1.04 pp로 방향은 같지만 각각 0을 포함한다.
clean 유지도(adapted-clean − source-clean)는 capture −1.25 pp [−2.95, +0.44]로 역시 유의하지 않다.

P9 오차는 source 정책 capture를 −4.57 pp [−6.32, −2.82], 재적응 정책 capture를
−1.90 pp [−3.65, −0.16] 떨어뜨린다. 커밋 전 검토에서 해석을 교정했다: 비용 변화는 주 추정량과
다른 상호작용이며 +2.67 pp [+0.20, +5.14]다(사후·미보정·독립 셀 정규근사; 동일 seed 셀 공분산
미추정). 개별 CI 겹침으로 이 차이를 판정할 수 없다. 참고 crash/timeout 대비 일부도 명목 CI에서
0을 제외하므로 전체 지표에 대해 "둘뿐"이라는 표현은 부정확했다.

**결론**: 실사에서 잰 인지 오차를 주입하면 동결 ep25000의 capture가 유의하게 4.6 pp 떨어진다.
1,000 epoch 재적응의 주 효과는 방향상 양수지만 CI가 0을 포함한다. clean CI는 −2.95 pp 손실도
포함하므로 성능 보존/비열등성은 입증되지 않았다. **학습 시드가 811 하나이므로 시드 일반적 PPO 주장이 아니다.**

**진행 중 발견한 결함 하나 (커밋 `1a39933`)**: P9 모델 SHA를 `navrl_task.py`의 **수치** config-drift
루프(`abs(float(saved) - current)`)에 넣어둬서 P9로 학습된 모든 체크포인트가 로드 즉시
`ValueError: could not convert string to float`로 죽었다. 첫 평가 4셀이 조용히 실패한 원인이고,
사용자의 "병렬로 셀 못 돌리나?" 질문에 GPU를 확인하다 발견했다(641 MiB / 2%). 09-05 `cfg_search_state`
사고와 같은 부류다. 기존 회귀 테스트가 문자열 리터럴과 `str()`만 거부해서 `IfExp` 안의 attribute가
통과했으므로, 테스트를 **deny-list에서 allow-list로 뒤집고** 결함을 되살렸을 때 실패하는지 확인했다.
실패한 4셀은 삭제하고 전부 재실행했다. 8셀 모두 `runtime_git_dirty false`, commit `1a39933`.

**병렬 실행은 불가로 확정**: 셀당 5,388 MiB / 총 8,192 MiB이므로 두 셀이 못 들어간다. 더구나
동시 부하가 결과를 바꾼 선례가 있다(22.35% 대 21.47%).

다음: S4(봉인 test 1회 개봉, 사전등록 후)와 Track A R-C(학습 시드 replication, 사용자 실행).

## 2026-09-09 — R-C 완료: "동반학습" 설명(C3) 0/2로 철회

`confirmation_phase_plan_2026-09-06.md` §3 R-C를 사용자 실행으로 완주했다(학습 4회, `ref5in`
a8-readapt 계보, 시드 233·239 × {off, riskcap} 각 1,000 epoch → ep2900; 평가 8 cell, 70 bars,
2,049 에피소드/셀, 평가 시드 521 고정). 상세·수치는
[`results/navrl_grid_r2_d4_trainseed_rep/README.md`](results/navrl_grid_r2_d4_trainseed_rep/README.md).

**사전등록 예측 vs 실측 (상호작용 = T1 차이 − T0 차이, T0=off로 학습·T1=riskcap으로 학습)**

| | T0 stopcap−riskcap | T1 stopcap−riskcap | 상호작용 |
|---|---:|---:|---:|
| seed 233 | −2.93 [−5.12, −0.75] | −8.59 [−11.14, −6.04] | −5.65 [−9.01, −2.30] |
| seed 239 | −8.69 [−11.15, −6.22] | −7.17 [−9.68, −4.67] | +1.51 [−2.00, +5.03] |

예측은 T1이 ±2 pp 안(CI 0 포함)이어야 했다. **두 시드 모두 정반대로 T1도 T0만큼 큰 손해를
보였다**(풀링 T0 −5.46 [−7.10,−3.83], T1 −7.87 [−9.66,−6.08], 구간이 크게 겹친다). 상호작용은
seed 233에서 **반대 방향으로 유의**(T1이 T0보다 더 나쁨)하고 seed 239는 방향은 원 가설과 같지만
불유의하다. 계획서에 미리 적힌 판정 규칙대로 **0/2 → C3 철회**.

**대체 결론**: `ref5in` a8-readapt 계보에서 stopcap의 capture 손해는 학습 시 어떤 속도 거버너와
함께였는지와 무관하게 나타난다. 09-05 D4(시드 197)에서 본 T1 무손해는 학습 시드 하나의 우연이었다.
반대 방향("riskcap 학습이 악화시킨다")도 시드 간 방향이 갈려(−5.65 대 +1.51) 주장하지 않는다.
`docs/plans/confirmation_phase_plan_2026-09-06.md` §1 C3 행과 §3 R-C 절을 이 판정으로 갱신했다.

**규율 준수 확인**: 학습 4회 사이 `git status`가 매 cell 전 확인되는 고정 러너를 통과했고
(`runtime_git_dirty: false`, commit `c9fd3b0`), 학습 중 동시 부하 없었다. 체크포인트 SHA 4개
모두 `training_receipt.json`에 기록됨.

다음: 남은 것은 논문 그림 3종과 관련연구 절. 봉인 test(S4)는 이미 09-09 앞선 세션에서 1회
열렸다(utility 0.4701, validation 0.6855 대비 −0.2154 — 다른 영상이라 대응비교는 아니고 일반화
경고로만 기록, `results/perception_s4_2026-09-09/README.md`).

## 2026-09-09 — range 오차 대리 측정: 지배항은 자세가 아니라 검출기 박스 크기 (가설 기각)

MIDGARD가 라이선스 미제공으로 완전히 배제돼(사용자 확인) 거리 GT 없이 상대 range 오차의 크기만
재는 두 대리 측정을 사전등록([`prereg_2026-09-09_range_error_proxy.md`](docs/plans/prereg_2026-09-09_range_error_proxy.md))
하고 실행했다. 도구 `tools/measure_range_error_proxy.py`, 결과
[`results/perception_range_proxy_2026-09-09/README.md`](results/perception_range_proxy_2026-09-09/README.md).
NPS validation만, `test_used: false`.

**원리**: 크기 기반 단안 추정기는 `range = k/s`이므로 상대 range 오차가 크기 비의 역수로 그대로
나온다. `k`(초점거리 × 기체 실제 크기)가 소거되어 intrinsics도 거리 GT도 필요 없다. 절대 미터는 못 얻는다.

| 지표 | 중앙값 | \|오차\| P50 | \|오차\| P95 |
|---|---:|---:|---:|
| 대리 A — 검출기 박스 크기 (n=965) | −3.2 % | 20.3 % | **51.4 %** |
| 대리 B — 겉보기 크기 시간 잔차 W=5 (n=1,213) | 0.0 % | 0.0 % | **12.6 %** |

`E95 = 51.4 %` > 사전등록 문턱 30 % → **`RANGE_ERROR_LARGE`**.

**사전 예측을 기각한다.** 계획서와 사전등록 §0은 "자세에 의한 겉보기 크기 변동(대리 B)이 지배적이고
대리 A는 하한"이라고 적었다. 측정은 정반대로 **대리 A가 대리 B의 4배**다.

**부수 발견 — 오차는 잡음이 아니라 영상별 계통 편차다.** clip 안에서는 IQR이 좁은데 clip 중앙값이
−34.0 %(Clip_36)에서 +28.3 %(Clip_14)까지 흩어진다. 에피소드 내내 거리를 일정 비율로 잘못 보는
구조이고, 제어 관점에서는 프레임 잡음보다 이쪽이 중요하다. 크기별로는 bin 3(32–64 px)이 가장 나쁘다
(중앙값 +17.5 %, P95 59.5 %) — 검출기가 큰 표적의 박스를 작게 잡는다.

**한계(보고서에 명시)**: 대리 B의 중앙값 0은 자세 변동이 없다는 뜻이 아니라 5점 중앙값 필터가 단조
구간에서 중앙 표본을 그대로 돌려주는 성질 때문이다. 즉 대리 B는 고주파 반전만 보고 **느린 자세
변화는 구조적으로 못 본다**. 다른 평활자는 별도 사전등록이 필요하다. hit 문턱 IoU 0.3이 느슨해
대리 A 꼬리 일부가 매칭 느슨함에서 올 수 있다.

**이 결과가 바꾸는 것**: 지배항이 검출기 박스 크기로 밝혀졌고 그것은 **거리 GT 없이 주석만으로 이미
전수 측정된다.** 거리 GT가 꼭 필요한 항(자세)은 빠른 성분 기준 12.6 %로 지배항의 1/4이다. 따라서
판정은 `RANGE_ERROR_LARGE`이지만 "그러므로 거리 GT 데이터셋이 필요하다"로 곧장 이어지지 않는다.
대체 데이터셋 조사는 병행 중이며, 결과를 받아 §1-A를 갱신한다.

**주의**: 이 51.4 %를 현재 시뮬에 그대로 주입하면 안 된다. 시뮬 표적은 반지름 0.15 m 구라 자세에
의한 겉보기 크기 변동이 원리적으로 없고, 시뮬 range는 크기 역산이 아니라 해석적 ray-cast
depth(`navrl_perception.py:1662`)다. P9는 range를 건드리지 않으며 켜지면 기존 range 훅과 배타다
(`navrl_perception.py:938-947`).

### 정정 (같은 날) — 대리 B는 상한이 아니었다

외부 자료 조사 중 대리 B의 결함을 지적받아 직접 검증했다. **지적의 결론은 맞고 진단은 틀렸다.**

지적은 "GT 박스 크기가 대부분 정확히 일정하다(주석이 보간돼 있다)"였다. 실제로는 연속 단일-GT
프레임 간 상대 크기 변화가 P50 1.35 % / P90 17.4 % / P95 27.1 %(n=1,284)로 **자료는 충분히 변한다.**
정확히 반복되는 비율은 7.8 %뿐이다.

진짜 원인은 처음 적었던 중앙값 필터 성질이다. 유효 창 1,213개 중 잔차가 0인 것이 **55.6 %**이고,
그중 **43.3 pp가 "중앙 표본이 곧 창의 중앙값"**이라서 0이다(단조 구간에서 필터가 중앙 표본을
그대로 돌려준다). 나머지 12 pp가 주석 반복이다.

**따라서 대리 B가 보고한 12.6 %는 실제 고주파 변동의 절반 이하다** — 필터를 거치지 않은 연속 차분
P95가 27.1 %다. 103 ms 동안 참 거리가 27 % 변하려면 30 m에서 초속 78 m가 필요하므로 이 꼬리는
겉보기 크기 변동이다.

**사전등록 판정 `RANGE_ERROR_LARGE`는 유지된다** — `E95`는 대리 A(51.4 %)가 결정하고 대리 A는 이
결함과 무관하다. 바뀌는 것은 해석이다: "A와 B가 브래킷한다"는 구조가 깨졌으므로 **자세 항은 상한
없이 미측정으로 남는다.** 결과를 본 뒤 평활자를 바꾸지 않았다(규율). 어제 이 세션에서 "자세 항이
12.6 %라 MIDGARD 문제가 해소된다"고 보고했던 것을 **철회한다** — 정확한 문장은 "필요한 자료가
거리 GT에서 **자세 GT**로 옮겨갔다"이다.

**대체 자료 조사 결과**(외부 조사, 미검증 — 착수 전 직접 재확인 필요):
1순위 **Albl/ETH `drone-tracking-datasets`**(RTK ±1 cm, intrinsics 제공, 13–78 m, ds5에 **RPY 자세
GT**, CC BY-NC-SA 4.0, 등록 없음) — 자세 항을 잴 수 있는 유일한 후보다. 2순위 **MMAUD**(Leica mm급,
DJI 표적, 그러나 180° 어안이라 크기 분해능 나쁨). **LRDDv3**는 도메인 정합 1등이나 수출통제 심사가
걸려 폼만 제출해두고 대기. **AOT**는 거리 GT가 유인기 위주라 보조 검증용.
Anti-UAV 계열·ARD-MAV·Det-Fly·NPS는 거리 GT 없음 확인. Svanström은 범주값뿐이라 관련연구에서 명시 기각.

**하지 않을 것 둘**: SfM/COLMAP(독립 운동 표적 + 하늘 배경 + 등속 추격 기하에서 거리 **형식적
불관측**, Nardone & Aidala IEEE TAES 1981), 단안 metric depth pseudo-GT(UAV 벤치마크 δ₁ 0 %대이고
그 모델도 겉보기 크기로 추론하므로 순환논법).

**비용 0으로 얻은 것**: 크기 기반 추정에서 `σ_Z/Z = σ_w/w`, `σ_Z = Z²·σ_w/(f·W)`. 거리 오차는
거리의 제곱으로 자라고, 이미 가진 σ_w가 곧 1차 range 오차 모델이다.

## 2026-09-10 ETH ds5 cam0 E1–E2: 압축 해제·영상 무결성·검토 자료 준비 (gate 미통과)

cam0 분할 압축본 43개(4,471,880,421 B)를 p7zip 16.02로 `datasets/eth_ds5_cam0_extracted/cam0.mp4`
(4,520,030,301 B, CRC OK, SHA-256 `d3e6727e…`)에 풀었다. h264 1920×1080, 30000/1001 fps,
컨테이너 패킷 20970 = 전체 디코딩 20970 = nb_frames. **그러나 공개 `cam0_frame_ts.txt`는 20969행**이다.

**원인 규명(같은 날 추가 조사)**. 두 blocker 모두 기전을 특정했다.

(1) *행 수 차이*: mp4 비디오 트랙 edit list가 `media_time=1001`(정확히 1프레임), 오디오·메타 트랙은 0이다.
edit list를 따르는 판독기는 20969프레임만 제시하고, upstream이 쓴 MATLAB `VideoReader.readFrame` 루프가
그렇게 동작했다. 반면 ffmpeg/OpenCV는 그 프레임을 버리지 않는다 — 기본과 `-ignore_editlist 1` 모두 20970
디코딩, cv2 첫 3프레임은 ffmpeg 기본 출력과 바이트 동일. 남는 후보는 세 가지(`frame_id`, `frame_id-1`,
`frame_id+1`)이고 **시각만으로는 분리 불가**(모두 정수 프레임 재라벨링이라 적합이 불변).

(2) *scale 불일치*: 공개 시각은 frame id에 정확히 선형(잔차 33 ns), `t(j)=0.033367703956·j+10.551275280`.
이를 `scale·(j+origin)·period+shift`로 놓고 6개 카메라 행을 모두 시험하면, 기울기는 **cam1의 scale**과
5.9e-10까지 일치(다른 카메라는 2.1e-6 이상 차이)하고, 절편은 **cam0의 shift**에서만 정수에 가까운
origin(1.9486, 정수 2에서 0.051프레임)을 준다. origin=2일 때 함의되는 shift는 10.48454 s로 현재
10.48625553 s와 1.7 ms 차이다. 갱신 전 표가 반올림 `1.000 / 10.48`로 표시됐던 것과도 맞는다(origin 1이나
3이면 10.518/10.451이라 10.48로 반올림되지 않는다). 즉 **시각 파일이 계수 개정보다 앞선 것**이지 손상이
아니다. cam0 현재 계수로 재계산하면 origin=2에서 겹침 구간 −3.0…+1.7 ms(±0.1프레임 미만), origin 0/1/3에서는
1–2프레임. scale 차이 단독 기여는 겹침 전체에서 4.7 ms 이하다.

1프레임 시각 오차는 영상에서 중앙값 2.2 px, p95 7.6 px, 최대 20.3 px 변위를 만든다. 재투영 게이트가 4 px
RMS이므로 **검토된 박스가 생기면 정렬을 판별할 수 있다.** 그때까지 **fail-closed**로 남긴다.

**틀린 부분 수정**: 첫 pilot은 edit list를 모르던 때 `container_index = frame_id - 1`을 하드코딩해 뽑았다.
이를 `--index-offset` 인자로 빼고, 컨테이너 증거가 지지하는 offset 0으로 36프레임을 다시 렌더링했다
(`pilot_frames_offset0/`, `review_material_offset0/`, 검토 대상은 이쪽). 첫 세트는 출처 보존용으로 남긴다.
재투영 검사에서 `d = offset - shift`로 참 정렬을 역산하도록 `--container-index-offset`을 추가했다 —
offset 0에서 shift 0이 이기면 edit list 후보가, +1이 이기면 마지막 프레임 누락 후보가 맞는 것이다.
새 패널의 frame 901 crop에서 **암 6개** 기체가 선명하다. drone1(DJI Phantom)·drone2(DJI Mavic)는 쿼드로터라
6암 기체일 수 없으므로 로터 수가 가장 강한 식별 단서다. 검토 지침에 반영했다.

**코드 역산 검증(사용자 요청)**. 손계산·독립 구현과 대조했다. 공개 타임스탬프를 유도 파라미터로 재구성하면
4.4e-7 s 일치(공개 계수 9자리 반올림으로 정확히 설명). 투영·광선복원·Kabsch 회전적합은 직접 작성한
핀홀+Brown 모델과 1e-12 이하로 일치. 보간·방위·속도는 브래킷 직접계산과 완전 일치. `d = offset - shift`는
렌더 offset과 참 offset 6조합에서 종단 확인.

**그 과정에서 실제 결함 6개를 찾아 고쳤다.** (1) edit list 프레임 환산이 30000/1001을 가정 — 트랙별 mdhd
timescale과 stts sample duration을 읽도록 수정. (2) **재투영 검사가 정렬을 아예 못 가렸다** — pilot 프레임은
프레임당 1.5 px밖에 안 움직여 완벽한 박스로도 인접 shift 3개가 4 px 게이트를 통과한다. 이제 통과가 정확히
하나일 때만 RESOLVED로 보고하고 판별력을 함께 낸다. (3) shift마다 다른 프레임 부분집합으로 채점되던 문제 —
공통 집합으로 고정. (4) 카메라 뒤 점 미거부 — 뒤에 있어도 그럴듯한 화면 안 픽셀이 나온다. 거부하도록 수정.
(5) **왜곡 접힘 미거부** — 이 보정에서 반경 다항식은 정규화 반경 1.023에서 증가를 멈추는데 화면 모서리는
0.713이다. 광축에서 70° 벗어난 표적이 화면 안으로 접혀 들어오고 undistortPoints가 엉뚱한 가지로 역변환한다.
계수에서 한계 반경을 유도해 거부. (6) 보간 자세각이 [-180,180]을 벗어날 수 있던 문제.

**정렬 해소에는 빠른 프레임이 필요하다.** 겹침 구간 판별력은 median 1.61, p90 4.41, max 20.23 px/frame인데
stride 150 pilot은 median 1.40이라 원리적으로 부족하다. `select_eth_ds5_alignment_frames.py`를 새로 만들어
운동량 기준(≥4 px/frame, ≥25 m, 화면 안 예측)으로 17프레임을 골랐다(4.07–6.94 px/frame, 62–99 m).
시뮬레이션에서 박스 잡음 3 px까지 유일 해소, 4 px에서 fail-closed. 화면 안 예측에는 근사 카메라 방향이
필요해 명시적 인자로 받고 미검증 가정으로 기록한다(az 25.8, el 17.3, roll 0; frame 901·1651의 6암 기체
2점 적합, 잔차 0.11°). 이 가정은 사람에게 보여줄 프레임만 정하고, 검사는 박스만으로 방향을 다시 적합한다.
이 제약이 없던 20프레임 세트는 8개가 드론이 화면 밖이어서 폐기했다.

**직접 검수(잠정)와 그 결론**. 사용자 요청으로 정렬용 17프레임을 직접 검수했다. GT를 보지 않고 시간차분으로
움직이는 어두운 덩어리를 찾고, 확대 크롭에서 기체를 육안 식별한 뒤, 어둡기 가중 중심으로 박스 중심을 잡았다.
1778번은 나무와 겹쳐 제외, 16개를 기록했다. **검수자는 사람이 아니라 Claude이므로 식별 gate는 닫히지 않는다.**

**(1) 판별은 된다.** RMS 곡선이 단일 최소를 갖고 shift 1프레임당 2–3 px 올라간다(−6:11.4 −5:8.7 −4:6.9
−3:7.0 −2:9.1 −1:12.2 0:15.4). stride 150 pilot로는 불가능했을 일이다. 설계 의도대로 작동한다.

**(2) 그런데 답이 정수가 아니다.** 정밀 최적이 −3.53프레임, 즉 −117.6 ms이고 정수에서 0.47프레임 떨어져
있다. frame_id↔컨테이너 index 재라벨링으로는 설명이 안 된다. 기존 ±3 탐색은 이 최소를 아예 놓쳤다. 탐색을
±8로 넓히고 연속 최적을 정밀화하며, 정수가 아니면 index offset을 보고하지 않도록 고쳤다.

**(3) 공개 보정은 실패한다.** 그 최적에서도 RMS 6.9 px로 4 px 게이트를 넘는다. 잔차가 주점 거리와 0.78로
상관되고 화면 가장자리 두 프레임이 20.1 px, 11.0 px로 지배한다. 파라미터를 하나씩 풀면 초점거리만 자유일 때
3.58 px, **반경왜곡 k1만 자유일 때 2.34 px(k1 −0.100, 공개 −0.0112)**, 둘 다 풀어도 2.34 px에 초점배율은
1.00이다. 초점거리는 맞고 왜곡이 틀렸다는 뜻이다. **Sony5100 파일은 ds5 cam0 렌즈를 공개 상태 그대로는
기술하지 못한다.** 적합한 k1을 채택해 보정이 유효하다고 선언하면 순환논법이므로 하지 않는다.

식별 근거: 추적한 물체의 방위 궤적이 drone0 GT와 최대 0.6° 안에서 일치하고, pilot의 901번 프레임에서 6암
기체가 보인다(DJI 쿼드로터 둘은 배제됨). 다만 −118 ms 오프셋과 왜곡 불일치는 부분적으로 얽혀 있어
16점으로는 분리되지 않는다. E3는 시작하지 않는다. 이제 blocker는 프레임 인덱싱이 아니라 왜곡 모델이다.

**왜곡 모델 조사 결론: 보정 파일 탓이 아니다.** 앞선 "왜곡 계수가 틀렸다"는 잠정 판단을 정정한다.

(1) 데이터셋이 a5100 체커보드 이미지 122장을 함께 공개한다. 해시 검증 후 119장에서 보드를 찾아 절반으로
재보정하고 나머지 절반에서 채점했다. **홀드아웃 코너 RMS: 공개 1.245 px, 재계산 1.262 px.** 재계산값도
공개값과 근접(fx 1542.8 vs 1545.4, k1 −0.0136 vs −0.0112). 공개 파일은 자기 이미지에 대해 정확하다.

(2) 검수한 41개 중심을 이웃 프레임으로 전파해 **3495프레임을 추적**했다. 궤적 매끄러움으로 잰 추적 잡음은
**0.198 px**. 678점에서 공개 보정 + 전역 회전 + 자유 시간오프셋의 잔차는 **5.6 px**, 잡음의 28배다.
잔차는 방사 5.0 px 대 접선 2.6 px로 방사가 지배하고 반경에 따라 +1.4→+7.9 px로 커진다.

(3) **모든 가설을 홀드아웃으로 시험했다**(검증셋에서 회전 재적합해 외부 드리프트 배제). 방사왜곡·초점거리·
주점·카메라 위치·시간 드리프트·8초 창 회전 재적합·프리즘 레버암. **어느 것도 모든 분할에서 이기지 못하고,
최선 홀드아웃도 3.04 px로 잡음의 15배다.** 특히 전반부에서 적합한 방사 모델은 후반부를 5.17→12.24 px로
악화시킨다. 즉 고정된 렌즈 성질이 아니다. 자유 레버암은 0.64 m를 원하는데 물리적으로 불가능하다.
모든 변형이 −3.6프레임(−120 ms) 오프셋을 요구하며 이는 여전히 미설명이다.

(4) 방사성이면서 시간에 따라 변하고 큰 시간 오프셋을 요구하는 잔차는 카메라보다 **공개 타임스탬프나 융합
pose** 쪽일 가능성이 높다. 공개 시각이 cam1 scale로 만들어졌고 계수 개정 전이라는 점, ds5가 README와 달리
자체 보정을 공개하지 않은 점이 이를 뒷받침한다. 확정하려면 ds5 보정 세션이나 저자 문의가 필요하다.

(5) **그래도 E3가 실제로 필요한 것은 살아 있다.** 5 px 위치 오차는 크기 측정을 망치지 않는다. 18–108 m에서
추적한 3429프레임에서 겉보기 크기×거리가 안정적이다: sqrt(픽셀수) 기준 상대산포 중앙값 **6.9%**, p90 16.4%.
세로 extent는 30–115 m 구간별로 0.199/0.195/0.199/0.183 m로 일관된다. 절대 기하 용도는 막히지만
**크기-거리 관계는 측정 가능**하며, 별도 사전등록으로 진행할 수 있다.

새 도구 3개(보정 이미지 수집, 보정 재계산, 표적 추적, 카메라 모델 감사)와 테스트를 추가했다. 테스트 1316개 통과.

**디스크**: 이전 세션 중복 추출본을 전체 SHA-256이 보존본과 일치함을 확인한 뒤 삭제하고, 사용자 지시로
Downloads의 Antigravity 설치본도 지웠다. 2.2 GB → 8.0 GB 확보. 데이터셋·영수증·run은 하나도 지우지 않았다.

36개 pilot 프레임을 `--allow-count-mismatch`로 추출(정렬 미해결 플래그 기록)하고, 사람 검토 패널(GT 거리·
방위·고도·속도, ±3프레임 motion cue, 확대 crop, contact sheet)과 빈 `review_template.csv`를 만들었다.
motion cue는 identity가 아니며 박스도 아니다. drone0 GT: ~30 s까지 cam0에서 5.8 m 지상, 이후 5–108 m.

Sony5100 보정 후보: 해상도·fps는 일치하나 모델/렌즈 태그 없음, ds5 전용 보정 없음 → **미검증**.
검토된 박스로 회전 전용 Kabsch 적합 + PnP 중심 vs 측량 위치를 검사하는 `check_eth_ds5_reprojection.py`를
박스가 하나도 없는 지금 임계(RMS<4 px, 중심 2 m, ≥6 박스, 정렬 −3…+3프레임)와 함께 고정했다.
TrackingStatus는 Leica 토탈스테이션 상태(0 정상, 1 경고), 자세는 ArduPilot EKF body→NED(위치는 ENU).

디스크 4.0 GB뿐이라 conda tarball 캐시·pip 캐시만 비웠다(데이터·결과·run 삭제 없음). 이후 감사에서 이전
세션이 이미 같은 영상을 `datasets/eth_ds5_extracted_cam0/`에 풀어놨음을 발견했다 — 이번 추출본
`datasets/eth_ds5_cam0_extracted/`와 바이트 동일(SHA-256 `d3e6727e…`)이라 4.3 GB가 중복이다. 삭제하지 않고
보고만 한다. 테스트 1316개 통과(ETH 모듈은 72개로 증가).
E3(오차 모델)는 시작하지 않았다. 다음: 사람 검토 → 재투영 검사 → 통과 시에만 dense segment 등록.

## 2026-09-10 E3 분리: E3-S 실행 완료, E3-P는 BLOCKED

E3를 한 덩어리로 돌리지 않고 근거가 확보된 부분만 분리했다. **E3-S**는 "겉보기 크기로 거리를 얼마나 정확히
복원하는가", **E3-P**는 "그 크기 변화 중 얼마가 거리가 아니라 상대 자세 때문인가"를 묻는다. E3-S는 표적 위치
GT와 초점거리만 쓰므로 미해결 blocker(카메라 방향, −120 ms 오프셋)를 우회한다. E3-P는 두 자세 사이의 각도가
필요해 카메라 방향이 있어야 하는데 재투영 잔차가 측정 잡음 0.196 px 대비 5.6 px라 불가능하다.

**사전등록을 먼저 커밋했다**(572314c). 모집단·제외기준·크기척도·적합법·15초 블록 leave-one-block-out·오차
지표·거리 bin·최소표본·게이트 4개를 결과를 보기 전에 고정했다. 해석 범위도 구속했다: 이 수치는 "크기 기반
거리 추정 성능"일 뿐이고, 이전 6.9%는 거리 오차가 아니며, 자세 기여 분해는 금지다.

**결과: SIZE_RANGE_USABLE.** 9블록 3107프레임(31–108 m), 블록 단위 홀드아웃 |상대오차| 중앙값 **6.2%**,
안정성(p90−p10) 9.3%p. 적합 유효크기는 0.236–0.242 m로 안정적이다. 거리 bin은 50–70 m에서 bias +15.5%,
70–90 m +0.4%, 90–110 m −5.3%이지만 **이 비행에서는 거리와 시간이 교락**되어 있다. 50–70 m bin은 블록 11·12가
지배하고 같은 거리대의 초반 블록 3은 7.7%다. 원인 분해는 하지 않는다.

민감도: 시간 shift −3.6프레임 6.5%(주 분석 6.2%), 왜곡 보정 적용 6.2%, 세로 extent 19.7%, 가로 extent 13.0%.
즉 **미해결 타임스탬프 오프셋이 E3-S 결론을 바꾸지 않는다.** 데이터 품질: pose 브래킷이 0.5 s 한계에 닿고
포함 프레임의 2375/3107이 총국 TrackingStatus 1(경고) 구간이다. 가중·제외에 쓰지 않고 한계로만 기록했다.

추적 도구는 창을 이전 extent에 맞춰 넓히고 창 가장자리에 닿는 blob은 버리도록 고쳤다. 고정 창이 근접 표적의
크기를 조용히 잘라내던 문제였다. 새 도구 `measure_eth_ds5_size_range.py`와 단위 테스트 추가, 테스트 1326개 통과.

**E3-P는 BLOCKED**로 남긴다. 전제조건 4개(시간 정합, 좌표 규약 확인, 카메라 외부 파라미터, 자세 GT 신뢰성)와
각각의 현재 상태를 계획서에 적었다. E3-S 결과로 E3-P의 가설이나 기준을 바꾸지 않는다.

## 2026-09-10 E3-P 게이트 실측: 전제조건 2개는 과했고, 남은 하나에서 막힘

"왜 blocked인가"를 묻길래 실제로 재봤더니 **내가 과하게 막아 놨다.** 근거는 E3-S 결과가 아니라 기하·동역학
계산이며, 원래 문구는 이력에 남긴다.

**철회한 전제 둘.** (1) 카메라 방향은 필요 없다. 시선-기체 각도는 표적 GT 위치와 측량 카메라 위치, 그리고
자세만으로 나오고 카메라 회전은 면적 기반 척도에 들어가지 않는다. 화면상 가로·세로 extent를 쓸 때만 필요하다.
(2) 타이밍도 구속하지 않는다. −120 ms가 aspect에 주는 오차는 p90에서 0.88°, 관측 폭 30.8°의 2.9%다.

**C1 자세 규약: 통과.** 다중회전익기는 추력축을 기울여 수평 가속한다. 공개 각도의 32가지 해석을 각각
GT 위치에서 얻은 수평 가속 방향과 비교했다. 승자는 **내재 xyz 오일러, body→NED, 추력 −z, NED→ENU 변환**으로
방향오차 중앙값 **17.7°**, 2위와 **16.3° 차**다. 업스트림 코드만 믿던 규약을 데이터로 확인했다.

**C2 자세 신뢰성: 실패.** |a_h| = g·tan(tilt) 형태는 기울기 0.885인데 상관 0.18(기준 0.5). 이 모델은
공기저항을 빼먹어 물리적으로 틀렸다 — 정속 비행 중에도 항력을 상쇄하려 기울기 때문이다. 추력·항력을 벡터로
함께 적합한 정정형(기준 사전 고정)은 추력이득 0.73, 항력계수 −0.017, 상관 0.64로 셋은 통과했으나 항력항의
잔차 개선이 4.4%로 기준 20%에 못 미쳐 실패했다. **세 번째 변형은 돌리지 않았다.** 통과할 때까지 바꾸면
답을 보고 검사를 고르는 것이다. 게이트는 사후에 고른 기준으로 여는 것보다 막아 두는 편이 낫다.

**C3 분리 가능성: 통과.** aspect-거리 상관 0.21, 20프레임·2블록 이상인 칸 6개, 네 거리대 모두 aspect 폭
20° 초과(21.6/24.6/25.9/23.3°). 거리와 시간이 교락됐던 것과 달리 aspect와 거리는 공선적이지 않다.
다만 채워진 칸이 60–90°에 몰려 있어 E3-P 설계는 이 좁은 폭을 감안해야 한다.

**판정: C2b 하나로 `E3P_GATE_BLOCKED`.** 게이트를 열려면 "항력이 큰가"가 아니라 "자세가 기체를 기술하는가"를
묻는 신뢰성 기준을 한 번만, 미리 정해서 써야 한다. 미분 창 길이도 그 기준의 선언된 파라미터여야 한다.
그건 E3-P 자체 사전등록에 들어가야지 이 게이트를 또 덧대는 방식이면 안 된다.

새 도구 `check_eth_ds5_attitude_gate.py`와 단위 테스트 추가. 상태 사이트도 갱신했다.

## 2026-09-10 — README 그림 리뉴얼과 PPT용 배포 묶음

사용자 요청에 따라 기존 결과를 발표용으로 재구성했다. **실험·학습·정책·제어 코드 변경 없음.**
기존 README 그림 8개의 상태 설명을 갱신하고 E3 그림 1개를 추가했다. 전체 구조도는 Track A/B/C의
검증 범위를 구분하며, 인지 그림은 구현 계획 대신 S1/S4/P8–P10의 완료된 측정과 한계를 표시한다.
나머지 6개 상세 패널은 기존 내용을 보존하고 현재 상태와 해석 범위를 붙였다.

발표용은 9개 파트를 16:9 SVG와 3840×2160 PNG로 내보냈다. `docs/assets/presentation/`에 미리보기,
사용 안내, 원본·근거 SHA-256 manifest, 전체 ZIP을 두고 README·문서 색인·사이트에 연결했다.
`tools/render_presentation_figures.py --raster`로 재생성한다(Chrome + websocket-client 필요;
이번 실행은 `detector_runs/venv/bin/python`). 옛 `render_readme_figures.py` 진입점은 새 빌더로 넘겨
과거 생성 코드가 수동 교정된 패널을 덮어쓰지 않게 했다.

설명도 근거 보고서와 맞췄다. E3-S 6.2%는 블록별 절대 상대 거리 오차 중앙값의 중앙값이며,
9.3 pp는 블록 간 p90−p10 산포다. GT bbox가 아닌 dark-pixel 크기 척도, 동일 비행 재사용,
시간·거리 교락, E3-P의 남은 자세 신뢰성 blocker를 명시했다. 0.196 px를 전체 측정 잡음으로
부르던 표현은 궤적 매끄러움 잔차로 제한했다. P10 주 추정량과 탐색적 상호작용을 혼동하던
README·사이트 문구는 이미 교정된 P10 보고서에 맞췄다. 원본 결과 receipt는 변경하지 않았다.

검증: PNG 실렌더 확인, Chrome에서 9장 전체 텍스트의 캔버스 이탈 검사, SVG XML/중복 ID,
4K 크기·SHA·ZIP 무결성·갤러리 링크·한계 문구 검사 7개, branch policy 4개 통과.
SVG 재생성 바이트 동일 확인. arena route/motion 및 headless WebGL 테스트 통과.
`git diff --check` 통과. 기존 `test_status_site.js`는 새 그림/링크 계약을 통과한 뒤 241행의
과거 recovery gate에서 중단한다: snapshot은 `RESULT_UNAVAILABLE_OR_MALFORMED`인데 테스트는
`PASS_32_CELL_INTEGRITY`를 요구한다. 이 선행 불일치를 숨기기 위해 snapshot을 바꾸지 않았다.

### 후속 — 결과 카드 대신 논문형 블록 다이어그램

사용자가 요청한 것은 결과 요약이 아니라 모듈·입출력·화살표 중심 구조도였으므로 인지 과정과
safety filter를 새로 도식화했다. 기존 streaming 명세와 safety 상세 그림만 재구성했으며
알고리즘·실험은 변경하지 않았다. 인지는 검출/광류 병렬 경로, 특징 결합, 시간 이력과 선택 출력을
표시한다. safety는 LiDAR 처리와 정책 명령의 분기·결합을 표시하며 **직선 회랑 기준선**으로
한정했다. arc variant나 실기 통합으로 읽지 않도록 캡션에 명시했다.

`docs/assets/paper/`에 SVG·4K PNG 각 2장, 설명, SHA manifest와 ZIP을 배포한다.
README와 사이트의 두 파트는 새 블록도를 표시하고 이전 요약/상세도는 링크로 보존한다.
Chrome 실렌더·텍스트 캔버스 이탈 검사, 이미지/ZIP/SHA/문서 연결 검사를 수행했다.

## 2026-09-11 P10 시드 재현: 판정 INCONCLUSIVE — 재현도 철회도 아니다

P10이 학습 시드 1개에 걸려 있어서 시드 857·863을 같은 계약으로 돌렸다. **판정 규칙 두 가지를 학습 시작
전에 커밋**했다(`d0e1aea`). 평가 시드는 541·547로 P10과 동일하게 두어 학습 시드만 변인이 되게 했고,
얼은 정책 셀도 캠페인 안에서 다시 돌려 모든 추정량이 캠페인 내부에서 계산되게 했다.

**결과.** 주 추정량(adapted−source, P9 하)이 시드별로 +1.41 / +0.78 / −0.01 pp다. 신규 2시드 중 양수는
1개라 부호 규칙에서 재현(2/2)도 철회(0/2)도 아니다. 시드를 반복 단위로 한 t 검정은 평균 +0.73 pp,
CI [−1.04, +2.50]로 0을 포함한다. 두 규칙 모두 미달이므로 **`INCONCLUSIVE`**이고 재적응의 순이득은
**입증되지 않았다**. 사후에 마진을 옮기거나 시드를 더 붙이지 않았다. 사전등록이 셋 다 금지했다.

**세 시드가 합의하는 것 셋.** (1) 측정된 인지 오차가 얼은 정책의 capture를 **−4.57 pp** 깎는다. 세 캠페인
모두 동일하고 CI가 0을 제외한다. (2) 재적응 후에도 잔여 비용이 남고 그 크기가 −1.90 / −2.71 / −3.84 pp로
시드마다 커진다. 셋 다 CI가 0을 제외한다. 즉 재적응은 오차 비용을 **완전히 회복하지 못하며, 얼마나 회복하는지가
시드마다 다르다.** 그 변동이 이번 발견이다. (3) clean 성능을 −1.25 / −1.08 / −0.74 pp 깎는다. 공짜 회복이
아니라 거래다.

**재현성 확인.** 얼은 정책 셀은 학습 시드와 무관하므로 두 캠페인 모두 처음부터 다시 돌렸고, 8셀 전부가
P10의 capture·crash·timeout·episode 수와 **정확히 일치**했다. 이 저장소는 환경 불일치로 재현에 실패한 적이
있어 가정하지 않고 확인했다. 설계상 추정량이 캠페인 내부라 여기서 실패했어도 비교가 조용히 왜곡되지는 않는다.

**논문 문장 교체.** "재적응이 손실을 회복한다"는 못 쓴다. 쓸 수 있는 것은 "오차가 4.57 pp를 물리고, 1,000
epoch 재적응이 잔여 비용을 시드별 2.67 / 1.86 / 0.73 pp만큼 줄이되 clean capture를 0.7–1.3 pp 대가로
치르며, 직접 대비의 시드 단위 구간이 [−1.04, +2.50]이라 순이득은 3시드에서 입증되지 않았다"이다.

학습 각 1시간, 평가 캠페인당 40분, 총 3시간 반. TensorBoard는 포트 6009에서 실제 학습 로그를 본다.

## 2026-09-11 — README 전체 그림의 논문형 블록도 갱신

README 본문 그림 9개를 모두 직접 렌더링 검수하고, 모듈·연결 관계 중심의 블록도로 교체했다.
긴 설명과 결과 수치는 캡션으로 분리했다. 기존 상세도와 요약 카드는 참고/아카이브 링크로 보존했다.
README와 연구 사이트에 동일한 SVG를 연결하고, 각 그림의 4K PNG와 한 페이지 벡터 PDF,
설명 README·해시 manifest·전체 ZIP을 배포 대상으로 생성했다.

기존 연구 내용의 표현만 변경했다. safety 비교군은 대체 조건임을, SAM은 보관된 제안임을,
E3-P는 gate 뒤 BLOCKED임을 명시했다. 알고리즘·실험 결과·status.json은 변경하지 않았다.
기존 미추적 ETH 검수 자료 세 항목은 수정하거나 스테이징하지 않았다.

검증: 그림 테스트 11개, branch-policy 테스트 4개, arena route/motion 및 headless WebGL 검사 통과.
9개 PDF 모두 한 페이지·텍스트 선택 가능·래스터 이미지 없음 확인. SVG 텍스트 블록 경계,
PNG 해상도, 링크, ZIP/manifest 해시, git diff --check 통과.
기존 test_status_site.js의 status snapshot 기대값 불일치(RESULT_UNAVAILABLE_OR_MALFORMED와
PASS_32_CELL_INTEGRITY 관련)는 그대로 남아 있으며 이번 그림 변경으로 해결됐다고 주장하지 않는다.

## 2026-09-11 — R1 독립 renderer 정적 감사 산출물

사용자의 "R1 구현"을 앞서 정의한 현재 rendering path 조사 단계의 산출물 작성으로 한정했다.
`docs/renderer_r1_audit_2026-09-11.md`에 요청 항목 10개, class/function·buffer 흐름,
material 전달 경계, package import 경계, 독립 scene의 재사용 후보를 기록하고 docs 색인에 연결했다.
기준은 `17e4a82f185787c080ef8fea52f3c4cc4870a580`; 코드·자산 23개 SHA를 별도 목록에 남겼다.

중요한 확인: normal camera는 depth를 출력하지 않으며 face index는 material/instance ID가 아니다.
Warp GPU 경로에는 명시적인 material table 전달이 없고, package 일반 import는 task 등록을 동반한다.
native RGB와 normal debug visualization, task-owned pseudo-RGB를 서로 다른 경로로 구분했다.

R1 상태는 `STATIC_AUDIT_COMPLETE`, runtime smoke는 `NOT_RUN`, R2–R5는 `NOT_STARTED`다.
기존 소스·자산·실험 결과·appearance overhaul 계획은 변경하지 않았고 simulator/GPU/task/policy는
실행하지 않았다. 이 문서는 shading 구현이나 성능 검증 완료를 의미하지 않는다.

검증: SHA 23개가 현재 파일 및 기준 커밋 양쪽에서 일치, 보고서 링크 24개 확인,
범용 kernel AST signature/import 정적 검사, 상태값·색인 연결·git diff --check 통과.
렌더링·perception·policy 테스트는 실행하지 않았다.

## 2026-09-11 — R2 독립 shading prototype 구현, 실제 실행은 인수인계

사용자가 R2 구현만 요청하고 실행·판정을 별도로 맡기기로 했다. `tools/renderer_validation/`에
일반 triangle scene·camera·sequence-fixed material/light 계약, SHA-pinned 범용 Warp kernel 로더,
두-pass G-buffer, flat/Lambertian shading을 추가했다. 초기 fixture는 일반 상자 두 개이고
기존 UAV asset, renderer/task/perception/policy 코드는 변경하거나 실행하지 않았다.

`tools/run_renderer_validation.py`는 NPZ의 RGB 3채널과 별도 debug buffer, source/runtime/입력/hash
receipt만 생성한다. output 덮어쓰기·소스 drift·ray pass 불일치를 거부하고 학습/실험 판정은 하지 않는다.
정상 실행 상태도 `RENDERED_UNASSESSED`이며 실패는 `FAILED_INCOMPLETE`로 남긴다.

`docs/renderer_r2_prototype_2026-09-11.md`에 API·출력·미검증 항목과 Sol 인수인계를 기록했다.
상태는 `IMPLEMENTED_RUNTIME_UNVERIFIED`다. CPU 단위 테스트는 fake Warp/직접 구성한 tensor로만
수행했으며 실제 Warp ray casting, GPU smoke, R3–R5 실험·benchmark·학습은 실행하지 않았다.

검증 결과: CPU/모의 backend 단위 테스트 39개 통과(CUDA 비노출), 신규 Python 6개 AST 파싱,
R2 문서 링크 6개와 git diff --check 통과. R1 근거 파일 23개의 SHA도 그대로 일치한다.
이번 테스트의 NPZ/receipt 쓰기는 임시 디렉터리의 모의 데이터에 한정했고 실제 렌더링 산출물은 없다.

## 2026-09-11 — R2 실제 GPU smoke 및 R3 renderer validation PASS

R2 implementation을 커밋(`24470e2`)한 뒤 RTX 3070에서 Warp 1.0.0 camera kernel을 실제 실행했다.
seed 0 기술 smoke 두 프로세스는 160×120 frame 2개씩을 만들었고 모든 배열 hash가 exact 일치했다.
유효 geometry는 4,098 pixels, visible instance 2개였다. 다만 사전등록 전·dirty source 실행이므로
정식 판정에서는 제외하고 `TECHNICAL_SMOKE_PASS`로만 기록했다.

R3 기준과 실행 코드를 결과 전에 별도 커밋(`83c62c3`)하고 seed 173을 두 독립 GPU 프로세스에서
실행했다. 두 run 모두 12개 고정 check를 통과했고 metric·11개 배열 SHA·runtime 축이 exact 일치해
최종 `PASS`다. uniform flat luminance variance 0, Lambertian variance 0.018891,
light-direction RGB MAE 0.201582, material 0의 2,196 pixels만 변경되고 외부 최대 변화는 0이었다.
geometry buffer와 instance-ID leakage 검사도 exact 조건을 통과했다.

이는 일반 상자 fixture의 renderer 계약 판정이다. 모델·label·loss·데이터셋이 없는 비학습 실험이므로
학습은 실행하지 않았다. detector/association/task/policy도 import·수정·실행하지 않았으며,
shortcut 감소나 task 성능 개선을 주장하지 않는다. R4 background와 R5 throughput은 미실행이다.

## 2026-09-11 — R3 재검증, R5 처리량, R4·R4b는 기준 C에서 FAIL

R3이 "예상보다 빨리 끝났다"는 의심에 따라 코드를 역산했다. 구현은 진짜다. 기존 warp 커널 두 개를
실제 launch하고, 두 패스의 hit 마스크가 어긋나면 이미지를 거부하며, 색은 face ID로 재질 표를 조회해
가져온다. 빨랐던 이유는 **URDF 자산 로딩이 아예 없고**(코드로 만든 상자 2개) 픽스처가 최소여서다.
이 자산 로딩 공백은 계획서 V1의 선행 작업으로 추가했다.

R5 벤치마크(`tools/benchmark_renderer_r5.py`). 128장면 480×270에서 Lambertian은 flat 대비 **1.185배**다.
반복당 기하 23.72 ms, flat 음영 4.80 ms, Lambertian 음영 10.07 ms이고 기하가 70%를 차지한다.
삼각형 24개짜리 픽스처이므로 실제 메시로 가면 비율이 1에 수렴한다. **1.185는 상한이다.**
초당 3,788장, torch 예약 2.1 GB. 작은 9개 셀에서는 1.053–1.176이었다.

R4는 사전등록(`f61123c`)을 먼저 커밋하고 실행했다. **판정 FAIL.** 기준 A(flat 분산 0),
B(depth arm R² 1.0), D(같은 깊이 구간 휘도 퍼짐 60.8–874.4배), E(두 독립 프로세스 exact 일치)는
통과했고 **C(lambertian의 range→휘도 R² < 0.5)가 최대 0.5861로 실패**했다.

첫 진단은 "상자별 material-깊이 교란"이었고, R4b(`f99b663` 사전등록)로 face→material 배정만 바꿔
한 번 실행했다. **역시 FAIL, 0.5861 → 0.5816.** 그리고 두 가지가 드러났다.

첫째, 내 재배정이 이미지에 거의 닿지 않았다. 삼각형 24개 전체 표를 보고 설계했는데 실제로 보이는
quad는 4개뿐이라, **픽셀의 98.36%가 원래 material 번호를 유지했고** 보이는 색은 4→3으로 줄었다.

둘째, 진짜 결함은 기준 C 자체다. **이것은 픽셀 36,242개의 회귀가 아니라 면 4개의 회귀다.**
외형 모델은 면마다 색 하나를 칠하고, 상자 두 개 장면에서 보이는 면은 언제나 4개(quad 0,5,6,10,
평균 거리 3.240/3.308/3.808/4.059 m)다. 실패 장면을 면 4개 가중 평균으로 회귀하면 R² = 0.997이다.
통계 단위가 픽셀이 아니라 면이어야 했다 — E3-S의 시간 블록, P10의 시드와 같은 자리다.
material 재배정으로는 고쳐지지 않으므로 **세 번째 픽스처는 만들지 않는다**(사전등록 준수).

색을 통일한 진단용 arm은 두 픽스처에서 R² ≤ 0.0903으로 동일하다. 음영 계산 자체는 깊이의 함수가
아니다. 계획서 V3의 검증 기준("깊이→휘도 R² < 0.5")은 폐기하고, 단위를 면으로 잡고 독립 면 개수를
선언된 파라미터로 두는 기준으로 교체했다. 어떤 모델의 shortcut 의존도도 주장하지 않는다.
전체 테스트 1,405개 통과(skip 4).

## 2026-09-11 — 정정: "로터 팔 6개" 식별 단서 철회

2026-09-10에 "frame 901 crop에서 암 6개 기체가 선명하고, drone1·drone2는 DJI 쿼드로터라
6암 기체일 수 없으므로 로터 수가 가장 강한 식별 단서"라고 기록했다. **이 주장은 틀렸다.**

사용자가 검수 중 팔이 4개이고 착륙 지지대가 있다고 지적했고, 14배 확대로 확인한 결과 로터가 달린
굵은 팔 4개, 가는 착륙 다리 2개, 안테나 마스트였다. 가는 다리 둘을 팔로 잘못 셌다.
**세 대 모두 쿼드로터이므로 로터 개수로는 구분되지 않는다.** 이 판별자는 무효다.

식별 자체는 유지되나 근거가 다르다. 남은 것은 방위 궤적이 넓은 호에서 drone0의 GT를 **0.6도**
이내로 따라간다는 점과, drone0이 노출된 착륙 다리·안테나 마스트를 가진 Pixhawk 자작기라는
근거리 양식 단서다. **사람 검수는 이만큼 약해졌다.** 원거리 crop에서 "drone1·drone2가 아니다"를
가릴 수단이 사라졌고, 검수 지침을 그렇게 고쳐 적었다.

영향 없는 것: 프레임 선정에 쓴 카메라 지향 추정(방위 25.8도, 고도 17.3도, 잔차 0.11도)은 그 기체의
**영상 좌표**로 적합한 것이라 그대로다. E3-S 6.2%, 추적 잡음 0.196 px, 재투영 5.6 px도 그대로다.

정정 문서 `results/eth_ds5_intake_2026-09-10/CORRECTION_2026-09-11_rotor_count.md`.
검수 지침 4종·README·상태 사이트·E3 계획·실행 계획을 고치고 검수 zip을 다시 만들었다.
`provisional_review_2026-09-10/README.md`에는 숫자를 고치지 않고 안내만 붙였고,
`alignment_queue.json`은 기계가 읽는 receipt이라 전혀 건드리지 않았다. 발표 자료에는 이 주장이 없어 hash 고정 매니페스트는 건드리지 않았다.

## 2026-09-11 — 2차 검증: 식별 근거 서술을 다시 고치고, R5 방법 단서를 보완

사용자가 "잘 됐는지 한번 더 검증해 달라"고 해서 내 작업을 독립적으로 다시 계산했다.

**R4 수치는 전부 재현됐다.** r4_metrics를 쓰지 않고 numpy 최소제곱으로 R²를 다시 구하니 receipt와
최대 2.9e-16 차이였고, 분위 구간을 다른 방식(argsort + array_split)으로 나눠 구한 within-bin 비율도
3.1e-15 차이로 같았다. **세 번째 독립 프로세스**의 배열 SHA-256도 receipt와 전부 일치했다.
depth arm은 법선·face를 난수로 뒤섞어도 바이트 단위로 같은 이미지를 냈다. 보이는 quad가 4개라는
사실과 장면 6의 면 4개 가중 R² = 0.9974도 다시 확인했다. 재배정이 material 번호를 유지한 픽셀
비율은 장면별 97.79–98.44%였다(보고서에 적은 98.36%는 장면 6 값이다).

**식별 근거 서술이 부정확했다. 고쳤다.** 어제 정정문에서 "방위 궤적이 넓은 호에서 GT를 0.6도 이내로
따라간다"를 첫 근거로 들었는데, 출처를 추적하니 그것은 독립 측정이 아니라
`reprojection_check.json`의 `angular_residual_deg_max`, 즉 **검수된 상자 15개에 맞춘 PnP 카메라 자세의
잔차**였다. 최적 정렬(shift −4)에서 0.5999도다. 문제는 **같은 적합이 보정 게이트에서 떨어진다**는
것이다. 같은 shift에서 픽셀 RMS 7.10 px(게이트 4 px), 최대 20.3 px, 상태
`CALIBRATION_CANDIDATE_NOT_VALIDATED`, 일치 정렬 0개. 픽셀 형태로 실패하는 적합의 각도 형태만
근거로 드는 것은 선택적이다.

가장 강한 근거는 **E3-S**로 바꿨다. 물리 크기 하나만 적합하고 leave-one-block-out으로 예측했을 때
**3,107 프레임 · 9블록 · 30.7–108.4 m에서 held-out 상대 거리 오차 중앙값 6.2%**
(`G2_central.median_of_block_medians` = 0.061865)다. 카메라 자세가 들어가지 않아 정렬·보정
블로커와 독립이다. 0.6도는 보조 정황으로만 남긴다. 정정문·intake README·E3 계획·실행 계획·
상태 사이트를 그에 맞게 고쳤다.

**R5 보고에 빠졌던 방법 단서 둘을 넣었다.** 반복당 총시간은 측정값이 아니라 단계별 평균의 합이고
각 표본이 자체 동기화 경계를 포함하므로, 비율이 실제 융합 반복보다 1쪽으로 아주 약간 치우친다.
그리고 배치 안의 모든 장면이 같은 카메라 자세를 쓰므로 광선 적중률이 동일하다. 실제 워크로드는
시야가 달라 적중률이 흩어진다.

## 2026-09-11 — 독립 감사가 잡아낸 것들

2차 검증을 서브에이전트 감사로도 돌렸다. 실제 결함이 나왔고 전부 고쳤다.

**살아 있던 철회 지시.** `HUMAN_REVIEW_HANDOFF.md`의 안내 표에 "**암 6개**가 보입니다 / 같은 6암
기체가 계속 보입니다"가 그대로 남아 있었다. 같은 파일 2절에는 정정을 넣었으면서 표를 놓쳤다.
내 검색이 `6암`·`six-arm` 표기만 훑어서 **어순이 뒤집힌 `암 6개`를 지나쳤다.** 자작기 양식 서술로 고쳤다.

**내가 하지 않은 일을 했다고 적은 곳 둘.** 정정문과 WORKLOG에 "`alignment_queue.json`에 안내를
붙였다"고 썼는데 그 파일은 **전혀 건드리지 않았다.** 기계가 읽는 receipt이라 문구를 넣지 않은 것이
맞는 판단이었고, 잘못은 하지도 않은 일을 했다고 적은 것이다. 두 곳 다 사실대로 고쳤다.

**커밋 메시지가 적용되지 않은 수정을 주장했다.** b873c38 메시지에 "98.36%를 장면 6으로 표기했다"고
썼는데 그 치환은 **실패했고 파일은 그대로였다.** 굵게 표시 위치가 달라 문자열이 어긋났는데
그 치환에만 assert를 걸지 않아 조용히 넘어갔다. 다른 치환들에는 걸어 두고 하나를 빠뜨렸다.

**장면 하나의 값을 픽스처 전체의 값처럼 적은 곳 셋.** material 유지 비율 98.36%, quad 4개의 평균
거리 3.240/3.308/3.808/4.059 m는 전부 **장면 6**의 값이고, 함께 적은 "픽셀 36,242개"는 엉뚱하게
**장면 0**의 값이었다(장면 6은 35,279개). 전부 범위를 명시했다. 유지 비율은 장면별 97.79–98.44%,
전체 98.15%다.

**면 단위 표가 여덟 중 넷만 보여주고 있었다.** 그것도 가장 큰 넷이었고 부분집합이라는 말이 없었다.
여덟 장면 전부로 바꿨다. 그 표와 quad 평균 거리는 **receipt에 없는 파생값**이라 그렇게 표시했다.

**철회한 진단에 적었던 상자별 거리 구간(2.85–3.77 / 3.67–4.37 m)은 어느 receipt에도 없었고
틀렸다.** 여덟 장면에서 보이는 실제 거리는 2.746–4.435 m다.

**"면"이 한 문단에서는 삼각형, 다른 문단에서는 사각면을 뜻했다.** 용어를 정의하고 quad로 통일했다.

**재현성 서술이 비교 스크립트의 범위를 넘어섰다.** `camera_poses`·`aggregation_rule`·진단 arm 비율은
대조 목록에 없다. 다만 두 `run.json`이 **바이트 단위로 동일**하므로 그쪽이 더 강하고 단순한 주장이다.

**R5 receipt에 출처가 없었다.** `git_commit`도 `tracked_tree_clean`도 없었고, 벤치마크 스크립트가
커밋되기 **전**에 실행됐다. 어떤 트리에서 나온 숫자인지 확인할 수 없는 값은 결과가 아니다.
스크립트에 출처 기록과 더러운 트리 거부를 넣고 커밋 26b85bf에서 두 캠페인을 다시 돌렸다.
**재현된다**: 128장면에서 1.188배(첫 캠페인 1.185), 64장면 1.186(1.1835), 9개 셀
1.060/1.122/1.177(1.053/1.127/1.176). 셀 사이 편차가 캠페인 사이 편차보다 크다.
첫 캠페인은 지우지 않고 나란히 보고한다.

**"1.185는 상한"의 축을 분리했다.** 메시가 무거워지면 비율이 1로 내려가므로 메시 축에서는 상한이
맞지만, 단계를 따로 재서 더한 방식이 비율을 1쪽으로 끌어당기므로 같은 픽스처의 참값은 그보다
약간 높다. 방향이 반대인 별개의 축이다.

감사가 통과시킨 것: R5 표 전 항목, R3/R4/R4b 판정과 임계, 사전등록이 실행보다 앞선다는 순서
(f61123c → 8ae00e5 → R4 실행, f99b663 → 6ae50be → R4b 실행, 둘 다 ancestor 확인),
검수 zip 14개 항목과 이미지 해시, 상태 사이트 태그 균형. 그리고 두 독립 run이 **바이트 단위로
동일**하다는 것은 내가 주장한 것보다 강한 결과다.

## 2026-09-11 — R3–R5 전체 재실행과 메모리 계측 교정

사용자의 전체 재실행 요청에 따라 독립 일반 상자 렌더러만 GPU로 검증했다. detector/tracker/PPO의
실제 실행이나 기존 태스크의 변경은 없다. 결과는
`results/renderer_reverification_2026-09-11_1951/README.md`와 `summary.json`에 있다.

- R3/R4/R4b 각각 2회 GPU 실행: 역사적 지표·배열 SHA exact 재현, 단계별 새 두 run.json 바이트 동일.
  R3 PASS, R4/R4b C FAIL 그대로다. 원인이나 기준 무효가 확정됐다는 서술은 철회했다.
- R4/R4b 각각 추가 GPU 렌더 후 NumPy 독립 재계산: 4 arm × 8장면의 scalar 지표 차이 최대
  4.54e-16 미만. 기준을 변경하지 않았다.
- R5 기존 9+2셀과 128 단독 셀 재실행. 합산 비율은 128장면에서 1.187986이다.
  64→128 연속 실행의 Torch peak 1,830.528 MiB와 128 단독의 1,601.134 MiB 차이는 이전
  64장면 G-buffer의 229.394531 MiB와 exact 일치했다. 숫자의 반복 재현만으로 올바른 계측이 되지 않는다.
- 새 보완 경로는 셀별 프로세스에서 전체 `shade(renderer.render())`를 직접 측정했다(11셀 전부).
  128장면은 flat 31.210 / Lambertian 37.380 ms, 비율 1.197689. 어느 것도 일반적 상한이 아니다.
  GPU/process VRAM 표본, utilization, Warp/driver/runtime, 원시 시간과 mean/P50/P95를 보존했다.
  작은 셀은 이상치 영향이 크며 주기적인 nvidia-smi 계측과 desktop 부하를 제거하지 않았다.
- 기존 실행은 tracked-clean 7c62dbf. 새 보완 도구/규약은 미커밋임을 명시하고 실제 전체 소스
  SHA와 HEAD 추적/일치 여부를 기록했다. 실행 전후 및 셀 간 source manifest가 같다.
  기존 renderer/판정 구현과 역사적 JSON은 수정하지 않았다. 기존 R5 runner도 재현용으로 보존했다.
- CPU renderer 테스트 67개 통과. 전체 unittest는 1,415개 실행 / 1,411 PASS / 4 skip이다.
  최초 전체 실행은 내가 CUDA_VISIBLE_DEVICES를 비워 CUDA import 계약에서 1 failure/1 error를 냈다.
  기존 코드 변경 없이 GPU-visible 환경에서 해소했다. 신규 계측 테스트 10개를 별도로 추가했다.
- R3 README의 잘못된 전체 commit SHA, R2의 오래된 상태표, R4의 원인 단정과 밝기 통제 주장,
  결과 문서/계획서의 R5 상한 주장을 교정했다. 위 직전 작업 기록의 "메시 축 상한" 해석도 철회한다.

추가 background/articulated scene 연구와 학습은 이번 재검증에 포함하지 않는다.
커밋·푸시는 하지 않았다. 원자료는 새 root에 보존했으며 삭제/덮어쓰기는 없다.

## 2026-09-11 — R4 background v1 구현 TECHNICAL_PASS, 계측 결함 수정, 학습 해상도 재측정

**R4에 없던 것을 만들었다.** 원래 요청에 있었으나 구현되지 않았던 일반 background 장면과
intervention 검사다. 절차적 바닥·벽·12각 기둥·2링크 경첩 패널이며 자산 로더도 시뮬레이터도
UAV도 쓰지 않는다. 상자 픽스처 대비: 삼각형 24→144, patch 12→62, **뷰당 보이는 삼각형 8→60–67**,
서로 다른 법선 4→10, 물체 2→4, 거리 2.7–4.4→4.1–10.2 m. R4가 막혔던 바로 그 지점이다.

검사는 통계 검정이 아니라 **반사실 검사**다. material 0 알베도를 절반으로 하면 그 material의
픽셀이 전부 바뀌고 나머지는 bit-exact로 불변이어야 한다. face→material을 `(id+1)%4`로 순환하면
보이는 material ID와 RGB가 **100%** 바뀌어야 한다. 광원을 반전하면 영상이 움직이고 material은
그대로여야 한다. instance ID를 +100 해도 RGB는 불변이어야 한다. 빈 mask는 통과가 아니라 거부다.
**R4b가 놓친 것이 이것이다** — 재배정했다고 선언만 하고 보이는 픽셀의 98%는 그대로였다.

커밋 914d520, 깨끗한 트리, 두 독립 프로세스에서 `run.json`과 `arrays.npz` SHA가 전부 일치하는
**TECHNICAL_PASS**다. 결과는 `results/renderer_background_v1_clean_2026-09-11/`.

**첫 실행의 FAIL은 계측 결함이었다.** 실패한 두 값이 0.9999999999999999였다. 전부 바뀌었는데
1 미만으로 나온 것이다. **CUDA의 `mean()`은 세지 않고 n으로 나눈다.** [1000,41000) 표본조사에서
**약 13%의 크기**가 영향받는다. float32는 n=7600, float64는 n=7898·25815에서 깨지고, 실패한 두 뷰의
개수가 정확히 그것이었다. **CPU는 모든 크기에서 정확하므로 CPU 테스트로는 못 잡는다.**
비율을 정수 합으로 바꿨고 이번 실행에서 n=7600·7898이 정확히 1.0이다.

**R3에도 같은 결함이 있었다.** `material_changed_fraction_selected`를 float 평균으로 구해 1.0과
비교하고 있었다. R3의 2,196 픽셀이 영향받는 크기가 아니어서 결과는 바뀌지 않았다 — **운으로
통과하고 있었다.** 정수 합으로 고치고 재실행해 기존 receipt와 `metrics`·`checks`·`array_sha256`·
판정이 모두 동일함을 확인했다(`renderer_r3_seed173_after_countfix_2026-09-11`).

**R5를 실제 학습 해상도에서 다시 쟀다.** 기존 수치는 480×270인데 학습 기본값은 **160×90**이다.
128장면 160×90에서 기하 3.22 ms, flat 0.63 ms, Lambertian 1.28 ms,
**추가 비용 반복당 0.66 ms, torch 최대 할당 183.9 MiB**(예약 228.0 MiB)다.
480×270의 1,601 MiB가 아니므로 **메모리는 V2의 병목이 아니다.**

진단으로만: 기존 기준 C를 이 장면에서 계산하면 네 뷰에서 0.027–0.228이다. **"R4가 통과한다"가
아니다.** 다른 픽스처, 뷰 4개, 광원 하나이며 그 가설을 검정하도록 설계되지 않은 실행이다.
**기존 R4/R4b 판정은 FAIL 그대로다.** 전체 테스트 1,440개 통과(skip 4).

## 2026-09-11 — URDF 자산 로딩 v1 구현 (계획 1번), TECHNICAL_PASS

계획의 1번, V1 선행 작업이다. 프로토타입에 자산 로더가 없어 장면을 코드에서 프리미티브로 만들어
왔다. 이제 URDF의 visual geometry를 `MeshScene`으로 읽는다. 표준 라이브러리 XML과 numpy만 쓰고
시뮬레이터도 URDF 라이브러리도 import하지 않는다(AST 테스트로 고정).

지원 범위는 저장소 실측을 따랐다: box 1107, cylinder 118, sphere 14, **mesh 3**(외형 개편 경로 밖).
mesh와 비-fixed joint, 없는 링크, 순환, 루트 복수, 음수 치수, 미선언 material은 전부 거부한다.
계약 `docs/renderer_urdf_loader_v1_contract.md`를 구현 전에 커밋했다.

**맞다는 근거는 눈이 아니라 세 성질이다.** 닫힌 표면(모든 모서리가 삼각형 2개에 공유, 위반 0),
바깥 winding(위반 0), 그리고 **부피가 해석값에 아래에서 수렴**한다 — 구 16×8 −6.26% → 64×32 −0.40%,
원기둥 16분할 −2.55% → 128분할 −0.04%. 내접 분할이므로 방향이 아래인 것이 맞다.
상자는 float64에서 정확하고 float32 저장 후 7.6e-8(float32 eps 1.19e-7 아래)이다.
**테스트가 두 층을 분리**해서 저장 정밀도가 분할 오류로 읽히지 않게 했다.
`rpy`가 고정축 `Rz@Ry@Rx`임을 독립 구성과 1e-14로 대조했고, 모터 링크가 URDF가 적은
±0.0777817 m에 놓이는 것도 확인했다.

GPU smoke: 다섯 자산 전부 TECHNICAL_PASS, 두 독립 프로세스 일치, 깨끗한 트리.
**요격기의 링크 9개와 재질 3개가 모두 화면에 픽셀을 만든다.** run1은 FAIL이었는데 원인이 자산이
아니라 **내 프레이밍**이었다 — 1.6 m 장대를 경계구로 맞추니 coverage 0.3%였다. 링크·재질은
정상 도달했다. **임계값은 건드리지 않고** 카메라 축 투영 범위로 맞추도록 고쳤고(종횡비 무관,
자산별 조정 불필요) 장대는 4.2–8.8%가 됐다. 실패 receipt는 보존한다.

**V1이 착수 전에 정해야 할 것이 측정으로 드러났다.** 계획의 V1("표적을 요격기 자산으로 교체")을
그대로 하면 의도와 반대로 간다.
- 요격기 visual은 0.176 m로 **자기 충돌 상자(0.283 m)의 62%**다. **프로펠러가 visual에 없다.**
  URDF 주석의 프로펠러 반경 0.0635 m와 모터 위치 ±0.0777817 m를 더하면 0.2826 m로 상자와 맞는다.
- 그대로 바꾸면 표적의 겉보기 선형 크기가 같은 거리에서 **약 72%**(투영 면적 기준)가 된다.
  겉보기 크기-거리는 E3-S가 측정한 양이고 검출기가 쓸 법한 단서다. 28% 변경은 개입이다.
- 요격기 보이는 픽셀의 **64.4%가 밋밋한 흰 구**다. 탐지 거리에서 사실상 흰 공이다.
  "표적이 드론처럼 보이게"가 목표인데 드론처럼 안 보이는 자산을 복제하면 목표를 못 만족한다.

**권고: V1을 "공유 드론 형상 자산을 만들어 양쪽에 적용"으로 바꾼다.** 프로펠러 원반 4개를 추가하고
몸체를 구에서 상자로 바꾸면 0.2826 m가 되어 충돌 상자와도 표적의 현재 크기와도 맞는다. URDF가
스스로 적은 산술을 따르는 것이라 새 가정이 없다. **결정 전에는 자산을 바꾸지 않는다.**
시뮬레이터 자산은 아직 하나도 건드리지 않았다. 전체 테스트 1,465개 통과(skip 4).

## 2026-09-11 — URDF 로더를 라이브러리 기반으로 교체, 측정으로 버그 5개 수정

사용자 지적: "urdf 라이브러리를 import 안 하면 어떻게 하라는 거야? 무조건 해야지." **맞는 지적이다.**
이 프로토타입의 격리는 aerial_gym·시뮬레이터·태스크·검출기·정책을 쓰지 않는다는 뜻이지 범용 파서까지
피하라는 뜻이 아니었다. 검증된 동작을 아무도 시험하지 않은 코드로 옮기는 것은 위험만 늘린다.

기본 백엔드를 **`urdfpy 0.0.22` + `trimesh 4.11.5`**로 바꿨다. 링크 트리·순기구학·재질·mesh 파일과
scale을 라이브러리가 담당한다. 직접 쓴 파서는 지우지 않고 **교차검증용**으로 남겼다
(`compare_backends`). **mesh 지원이 함께 생겨** 초판의 거부 규칙을 해제했다(BlueROV 180,450 삼각형).

**측정으로 찾은 버그 5개.** 셋은 라이브러리가 이 계약을 조용히 어기던 것이고, 둘은 내 검사가 틀린 것이다.

1. urdfpy는 **limit이 있는 revolute 관절을 받아들이고 영 자세로 평가**한다. 관절 있는 로봇이
   아무도 고르지 않은 자세로 로드된다. 가장 위험했다. 이제 거부한다.
2. urdfpy는 **선언되지 않은 material 참조를 기본색으로 조용히 대체**한다. 이제 거부한다.
3. 치수 0인 형상이 렌더러까지 가서 "Degenerate triangle"로 죽었다. 이제 **형상 이름을 말하며** 거부한다.
4. **내 비교 함수가 정점 평균으로 기구학을 재고 있었다.** 정점 평균은 기구학량이 아니다 — 같은 구라도
   UV 분할과 icosphere 분할의 평균점이 다르다. 배치를 재는 검사에 분할이 새어 들어와 나노미터
   "불일치"가 나왔다. **링크 월드 변환을 직접 비교**하도록 고쳤다.
5. **내 바깥 법선 검사가 볼록 형상 전용이었다.** 오목한 BlueROV 선체에서 88,721건을 보고하는데 전부
   무의미하다. 일반 표면용으로 **열린 모서리 0 + winding 불일치 0 + 부호 부피 > 0**을 추가했다.
   그 기준으로 재니 **출하된 BlueROV STL이 방수가 아니다**(열린 모서리 4,854, 불일치 312).
   자산의 성질이지 로더 결함이 아니므로 보고하되 막지 않는다.

거부 테스트는 **두 백엔드에 같은 케이스**를 건다. 다섯 자산에서 `compare_backends` 불일치 0이다.
격리 테스트는 공유 프로세스의 `sys.modules`가 아니라 **별도 프로세스**에 묻도록 고쳤다.

**삼각형 증가 비용을 쟀다 (128장면 160×90).** 상자 24개 → 요격기 736개 → 2,304개에서 기하 패스가
3.09 → 6.29 → **9.14 ms**로 약 3배가 되고, Lambertian 음영은 1.29 → 1.34 ms로 **변하지 않는다**
(픽셀에 비례하지 삼각형에 비례하지 않음). 메모리는 183 MiB로 동일하다.
그래서 **Lambertian/flat 비율이 1.175 → 1.063으로 내려간다.** R5에서 "메시가 무거워지면 1에
수렴한다"고 적었던 것이 이제 주장이 아니라 측정이다.

GPU smoke 다섯 자산 전부 TECHNICAL_PASS, 두 독립 프로세스 일치, 깨끗한 트리.
전체 테스트 1,470개 통과(skip 4). 시뮬레이터 자산은 아직 하나도 바꾸지 않았다.

## 2026-09-11 — V1: 표적을 빨간 상자에서 쿼드로터 실루엣으로 (계획 2번)

사용자 요청의 출발점이었던 문제다. 표적이 밋밋한 빨간 상자라 색만으로 찾을 수 있었다.
새 자산 `navrl_target_drone_v3.urdf`, 생성기 `tools/generate_shared_airframe.py`,
테스트 `tests/test_shared_airframe_v1.py`(14개), 계약 `docs/v1_shared_airframe_contract.md`.

**기본값은 안 바꿨다.** `NAVRL_TARGET_APPEARANCE=v3` 옵트인이고 기본은 v2다. 저장소가 이미 쓰는
`NAVRL_PHYSICAL_GEOMETRY_VERSION` 선택자와 같은 방식이다. 기본을 바꾸면 기존 학습·평가가 자산이
하나 생겼다는 이유로 조용히 달라진다.

**물리는 건드리지 않았고, 설명이 아니라 호출로 확인했다.** 시뮬레이터가 URDF 기하를 읽는 곳은
`asset_loader._urdf_collision_half_extents`와 `navrl_task`의 `base_link` 충돌 상자 조회 둘뿐이고
**둘 다 `collision`만 읽는다.** 테스트가 그 함수를 실제로 호출해 v2/v3 결과가 같음을 확인한다
([0.1415, 0.1415, 0.06], "0.283 0.283 0.12"). `<inertial>`·`<collision>` 토큰도 동일,
링크도 base_link 하나다. **visual이 충돌 상자를 벗어나지 않는지도** 검사한다.

**새로 정한 숫자가 하나도 없다.** 모터 위치·팔·모터 원기둥은 `quad_navrl_ref5in_v2.urdf`에서,
프로펠러 반경 0.0635는 `navrl_task.py`의 `PROP_RADIUS_5IN_M`에서, 몸체 상자 0.15×0.15×0.12는 같은
URDF 주석의 관성 근사에서 **읽는다.** 테스트가 생성기 소스에 그 숫자들이 리터럴로 없음을 확인하고,
커밋된 URDF가 재생성 결과와 바이트 동일함도 확인한다. 결과: visual 13개, 삼각형 1,548개,
닫힌 표면·winding 일치·부호 부피 > 0, 두 백엔드 일치, 경계 상자 0.282563 × 0.282563 × 0.120000.

**겉보기 크기는 바뀐다. 이건 측정했다.** 같은 카메라·3.0 m·**21개 시선**에서 픽셀을 셌다.
투영 면적 비 v3/v2가 0.539–0.700(중앙값 **0.587**), 겉보기 선형 비가 0.734–0.837(중앙값 **0.766**)이다.
**폭은 0.16%만 줄었는데 면적은 41% 줄었다** — 쿼드로터는 팔 사이가 비고 상자는 꽉 차 있다.
설계 실수가 아니라 표적을 드론 모양으로 만들면 반드시 따라오는 결과다.
**V4에 반드시 반영할 것**: E3-S가 겉보기 크기-거리를 측정했고 검출기가 그것을 쓸 수 있으므로,
개편 전후 오추적률을 그냥 비교하면 크기 변화와 형상 변화가 교란된다. **면적을 맞춘 상자 대조군**이
한 팔로 필요하다.

**실루엣을 만드는 것은 몸체와 프로펠러다.** 28개 시선에서 몸체 57.0%, 프로펠러 36.7%, 모터 5.8%,
**팔 0.5%**. 몸체 상자 0.15 m의 반대각선 0.1061 m에 모터 거리가 0.1100 m라 **팔이 3.9 mm만 나온다.**
문서화된 치수를 그대로 따른 결과이고, 팔을 더 보이게 하려면 몸체를 줄여야 하는데 **출처가 없으므로
지어내지 않는다.**

**색은 아직 화면에 닿지 않는다.** `render_raw_rgbd()`가 표적 픽셀을 `target_color`로 평면 채움한다.
v3는 부품별 중립 회색을 선언해 뒀고(어느 재질도 빨강 우세가 아님을 테스트로 확인) V2에서 평면
채움을 음영으로 바꿀 때 쓰인다. **이번 단계는 색 지름길에 대해 아무 효과도 주장하지 않는다.**

요격기와 방해물은 그대로다. 방해물은 `test_navrl_distractors.py`(1,555줄)가 단일 프리미티브로
고정하고 시뮬레이터가 그것으로 footprint를 계산하므로 별도 단계다. 전체 테스트 1,484개 통과.

## 2026-09-11 — 전체 코드 점검: 다섯 축 병렬 조사, 확정 결함 수정

사용자 요청으로 저장소 전체(535파일 144,373줄, 동결 receipt 제외)를 다섯 축으로 병렬 조사했다:
수치 정확성, 중복 상수, 조용한 기본값, 낡은 코드·규약, 대리 측정·미명시 가정.
**모든 항목을 직접 재현한 뒤에만 고쳤다.** 조사 결과를 그대로 믿지 않았고, 실제로 두 건은
조사 쪽 판단이 과했다.

### 고친 것 — 재현 → 수정 → 재확인

| 무엇 | 재현 결과 |
|---|---|
| `navrl_stats` 퇴화 표준오차 | `wald_diff(0/2048, 2048/2048)` → se=0.0, p=0.0, **`excludes_zero=True`**, 폭 0 신뢰구간. A5/A7/A8 표와 시드 풀링의 PASS/FAIL를 가른다. `pool_fixed`·`cochran_q`는 `ZeroDivisionError` |
| `CLAUDE.md` RUNNING 주장 | 권위 JSON은 `OPERATOR_STOPPED_INCOMPLETE`+`resume_forbidden`, 학습 프로세스 0개, 같은 파일 85행이 스스로 반박 |
| 밀도붕괴 FAIL-STOP | `except Exception: pass` 안에 있어 며칠간 **출력 없이** 건너뛸 수 있었다 |
| 관측 폭 fallback 574 | `navrl_perception`의 모든 `ValueError`를 계보에 없는 574로 바꿔 resume이 shape 오류로 죽고 원인 메시지는 사라진다 |
| 게이트 무장 플래그 fail-open | `=Y`·`=enabled`가 조용히 "불필요"가 돼 출처 증명 없이 학습이 돈다 |
| `motor_model` bare `except` | 오타 난 적분기 이름이 조용히 rk4가 돼 A/B가 같은 값을 두 번 잰다. `KeyboardInterrupt`도 삼켰다 |
| `orientation_report`(내 코드) | motor_0만 뒤집으면 그 링크 −1.56e−5인데 합계 +6.88e−4라 **True**. 대체한 볼록 검사보다 약했다 → shell별 부피로 교체 |
| 생성기 인터프리터 의존(내 코드) | `ET.indent`가 3.8에 없어 `--check`가 3.8은 IDENTICAL, 3.13은 DIFFERS |
| 실루엣 테스트(내 코드) | 분할 정점을 재고 있었다. 내접 오차 1.22 mm > 실제 여유 0.218 mm → 선언된 형상의 해석적 지지로 교체 |
| 낡은 인용 5건 | 5~700줄 드리프트, 둘은 출력되는 provenance 안. 줄번호 대신 심볼로 |
| `camera_target_radius` 주석 | "0.30 m 표적 footprint"라는데 그런 표적이 없다(0.28 / 0.283) |
| 생성기 docstring(내 코드) | "모든 치수를 읽는다"는데 둘은 직접 적었다 → 사실대로 고치고 전사 검증 함수 추가 |

### 고치지 않기로 한 것 — 사유

- **`_arena_contract`의 surface clearance 기본값 0.0.** 조사는 "오늘 틀린 기록"이라 했으나,
  `asset_manager.py:133-136`에서 `navrl_band` 모드는 이 값을 **소비하지 않는다.** 0.0은 "이 계약이
  적용되지 않았다"는 뜻으로 방어 가능하고, 체크포인트 호환성을 가르는 값이라 바꾸지 않는다.
  추적된 receipt 40개는 전부 0.45다. **틀린 것은 값이 아니라 docstring이다.**
- **표적 충돌상자 0.283 vs 센서 0.28 불일치.** 실재하지만 고치면 검출기 기하가 바뀌어 기존 비교가
  무효가 된다. 연구 영향이 있는 결정이라 사용자 판단이 필요하다.
- **바이트 동결 계약 문서 2건.** `CLAUDE.md:45-52`가 잠그고 있고 과거 커밋 `921fb1d`가 이걸
  '정리'했다가 브랜치 8개를 깼다. 조사 권고가 와도 건드리지 않는다. 동결 테스트 통과 확인함.

### 조사가 통과시킨 것

CUDA `mean()==1.0` 함정은 torch 코드에서 **0건** 남았다(내가 앞서 고친 두 곳이 전부).
누적 순서 위험 0건, 다르게 계산된 GPU 값의 정확 비교 0건. 문서의 backtick 경로 39개 전부 실재.
전체 테스트 1,484개 통과(skip 4).

## 2026-09-12 — README와 상태 사이트를 현재 상태로 정리

이번 세션의 결과가 두 문서에 반영돼 있지 않았다. 코드와 문서가 갈라진 채로 두지 않는다.

**README.** Status 날짜를 2026-09-12로 올리고 **트랙 D(시뮬레이터 외형)**를 추가했다 —
"렌더러와 자산은 준비됐고 옵트인, 그것이 가능하게 하려는 shortcut 재측정은 아직 안 돌렸다".
최근 결과에 다섯 항목을 넣었다: 표적이 빨간 상자였고 방해물도 같은 빨강이라 색만으로 찾을 수
있었다는 것, 드론 형상으로 바꾸면 **투영 면적이 41% 줄어 다음 실험의 교란**이 된다는 것(면적을
맞춘 상자 대조군이 필요하다), 렌더러 기준 C가 **두 번 실패했고 그대로 보존**한다는 것과 그 이유,
음영 비용이 학습 해상도에서 0.66 ms·184 MiB라는 것, 그리고 전체 코드 점검에서 **한 모양의 결함**
(한 모듈이 검증한 값을 다른 모듈의 넓은 예외가 그럴듯한 값으로 대체)을 고쳤다는 것.
트랙 C에는 **6암 식별 단서 철회**를 명시했다. 평가 표에 5행(R4/R4b, background v1, R5 비용,
URDF 로더, V1 실루엣), 저장소 지도에 2행(자산 디렉터리, 격리된 렌더러 프로토타입)을 더했다.

**상태 사이트.** 히어로 상태줄을 외형 개편으로 교체하고 `#appearance` 절을 새로 넣었다(내비 포함).
독립 프로토타입이 시뮬레이터를 import하지 않는다는 계약, 7단계 표(R3 PASS / R4·R4b FAIL 보존 /
C 실패의 진짜 이유 / background v1 / R5 비용 / URDF 로더 / V1), 물리 무영향을 **호출로** 확인한다는
점, 겉보기 크기 41% 감소가 교란이라는 점, 색은 아직 화면에 닿지 않으므로 **색 지름길 감소를
주장하지 않는다**는 점을 적었다.

편집은 줄 단위로 했고(문자열 슬라이스 금지 규칙 준수) 태그 균형 검사와 `html.parser` 전체 파싱으로
확인했다. 567 → 630줄. 전체 테스트 1,484개 통과(skip 4).


## 2026-09-12 — 공개 정합성 교정 1: 현재 판정과 역사 기록 분리

사용자 승인 범위는 저장소 정리·독립 renderer 재현뿐이며 policy·제어 실험은 실행하지 않는다.
R4/R4b FAIL을 유지하면서 기준 자체가 무효라는 단정을 철회했다. C3 요약부를 WITHDRAWN으로,
E3-P를 세 번째 검사 실행 후 ATTITUDE_NOT_RELIABLE/BLOCKED로 정정했다. six-arm 식별 단서는
철회 표시하고 0.196 px를 정확도가 아닌 궤적 매끄러움 잔차로, 183.9 MiB를 Torch peak allocated로
명시했다. Det-Fly 020과 NPS P4/P5/S4 test 열람을 분리했다. VERIFICATION 상단이 현재 판정을
안내하고 OPERATIONS의 소비된 P10 명령은 역사 기록으로 남긴다. 이전 WORKLOG 서술은 작성 당시
기록이며 이번 교정이 현재 해석을 대체한다. raw JSON·사전등록·정책 코드·실험 수치는 변경하지 않았다.

검증: 새 문서 회귀 테스트 8개와 git diff --check. 전체 스위트는 후속 정리 완료 후 재실행한다.

## 2026-09-12 — 공개 배포 정합성: 인수인계 계획 항목 2·3·5·6·7·9·11 실행

다른 세션이 항목 1(stale claim 정리)을 `c634ad1`로 커밋하고 항목 2의 파일을 미추적으로 남겼다.
그 위에서 이어받았고, **주장한 것을 전부 직접 재현한 뒤에만** 커밋했다.

**항목 2·3 — 비교기와 증거.** `None == None` fail-open이 실제로 닫혔는지 실 receipt로 시험했다:
정상 두 개 `exit 0`, **둘 다 필수 필드 누락 `exit 2`**(필드 이름을 출력), per_view 값 하나 변조
`exit 1`, JSON 절단 `exit 2`. 결과 디렉터리는 base commit·clean 플래그·파일별 SHA·13개 소스
스냅샷·원배열 해시 일치를 확인했다. 다만 그 README가 **`arrays.npz`를 추적한다고 잘못 적고
있었다** — `.gitignore:3`의 `*.npz`로 제외된다. 정정했다.

**항목 5 — 설치·Quick Start.** `requirements.txt`는 `urdfpy=0.0.22`(등호 하나)로 **pip이 파일
전체를 파싱하지 못했다.** 더 심각한 것은 `networkx==3.1` 선언인데 실제로는 2.2가 깔려 있고
**urdfpy setup.py가 `networkx==2.2`를 고정**한다 — 선언대로 설치하면 URDF 로더가 깨진다.
`trimesh`는 로더가 직접 import하는데 미선언이었다. 전부 고치고 실제 버전을 주석으로 남겼다.
Quick Start 4단계는 **실행해서** 확인했다(3단계 renderer 146개는 PYTHONPATH 없이도 통과).

**항목 6 — 라이선스.** `THIRD_PARTY_LICENSES.md`를 파일 수준으로 작성하고 코드/데이터셋 라이선스를
분리했다. **미해결 항목 하나가 실재한다**: ETH 검수 이미지 34장과 1.3 MB zip이
**CC BY-NC-SA 4.0** 파생물인데 ShareAlike·NonCommercial을 BSD-3이 만족하지 못한다. 루트 LICENSE가
그 디렉터리를 덮는 것으로 읽히면 안 된다. `THIRD_PARTY_NOTICE.md`를 파일 옆에 두고 선택지 셋을
적었으며 **하나를 조용히 고르지 않았다.** 확인한 것: 비밀정보 0, YOLOv5 소스 미포함(AGPL 경계 유지),
`datasets/` 추적 0, `.pth` 18개 = 상류 예제 11개(50 MB) + 프로젝트 산출물 7개(100 KB).

**항목 7 — 인용.** `CITATION.cff`는 저장소가 실제로 기록하는 것만 담는다(핸들·이메일·원격).
**실명과 ORCID는 저장소 어디에도 없어서 넣지 않았다.** 추측하지 않았고 미입력임을 명시했다.

**항목 9 — 공개 감사 미해결.** 추적 파일 **83개에 `/home/fair` 절대경로**가 있다. 66개 셸 중 58개는
`${PYTHON:-...}` 형태로 덮어쓸 수 있으나 사용자명이 노출되고, 8개는 대체값이 없다. 런처 바이트가
training source manifest에 해시로 들어가므로 **일괄 수정은 receipt를 무효화한다.** 미해결로 보고한다.

**항목 11 — 검사.** README·THIRD_PARTY 로컬 링크 56개 전부 해소, 사이트 `html.parser` 전체 파싱 OK,
CFF YAML 구조 검증 OK(cffconvert는 환경에 없음). 전체 테스트가 한 번 **실패**했다 — 다른 세션이
고정된 문서 둘을 고쳐 발표 자료 해시 핀이 어긋났다. 슬라이드 주장(6.2%, 3,107프레임, E3-P BLOCKED)은
여전히 유효해 **핀만** 문자열 치환으로 갱신하고 zip의 해당 멤버 하나만 교체했다.
최종 **1,516개 통과**(skip 4, 기존 1,484에서 증가, 깨진 것 없음).

미실행: 항목 4(README 전면 재구성), 항목 8(외부 인용 audit), 항목 10(문서 역할 고정),
항목 12의 나머지, 항목 13(push). push는 하지 않았다.

## 2026-09-12 — 23e6818 보고 감사: 수치 재현, 전체 동일성 단정 철회

새 simulator/학습/제어 실행 없이 `results/target_appearance_in_sim_2026-09-12/raw.json`을
독립 재계산했다. SHA-256 `0589df29f51cace0ac7c756c29531f6f53021aaf739bf6793eac4d95046700a6`.
각 arm 3,840개 모두 유한·양수이며 저장된 거리/픽셀 수가 항목별로 같다. 픽셀 수 비의
최솟값/Q1/중앙값/Q3/최댓값 전부 1.000. [4,5)/[5,6)/[6,7) m 구간 n은 1196/1804/840,
두 arm 픽셀 수 중앙값은 18/6/6이다. 원자료는 변경하지 않았다.

원자료에 pose/mask/RGB/env-frame ID/runtime/source commit이 없어 "전체 궤적·영상이 같다"를
철회하고 PARTIAL_EVIDENCE로 제한했다. 보관 commit과 실행 commit도 구분한다. 같은 색 cue는
foreground segmentation과 지정된 한 물체의 identity를 구분해야 한다. 독립 prototype의
면적비 0.587을 현재 detector 입력 변화로 읽던 README·사이트·계획·VERIFICATION을 교정했다.
두 collision 추출기와 visual mesh를 읽는 Warp loader도 구분했다. 상세 `AUDIT.md` 및
Python 표준 라이브러리 재계산 테스트 6개를 추가했다.

**기존 통합 회귀 실패를 발견:** 23e6818에서 1,516 tests / 1 failure / 4 skipped.
`test_shared_airframe_v1.PhysicsIsUntouchedTest.test_it_is_still_one_base_link`가 새 13-link
자산과 충돌한다. 계약에 CONTRACT_MISMATCH를 기록하고 실패를 유지했다. URDF, 생성기,
검출기·제어 코드나 기존 통합 테스트 기준을 바꾸지 않았다. 보관된 로드 실패 로그가 없으므로
로드 성공/실패를 이번 감사가 새로 재현했다고 주장하지 않는다.

사이트 테스트는 오래된 PASS 기대 대신 근거 누락 상태의 source·BLOCKED·authority·hardware_claim
전체 필드를 검사하도록 고쳤다. 허위 PASS/하드웨어 주장/권한 승격/필드 누락 5종은 거부한다.
`status.json`과 historical 판정은 변경하지 않았다. docs 색인의 R2 미실행 문구도 정정했다.

검증: 재계산 6개, 문서 주장 10개, 발표 산출물 11개, 독립 renderer 146개 통과.
snapshot tests 19개 실행(1 skip), 나머지 통과. Node와 최종 전체 스위트 결과는 아래 후속 기록.
시작 시 live origin/main은 eaa7f73, local 23e6818은 **10 commits ahead**였다(보고의 11 정정).
새 통합/정책 실험 권한을 열지 않았고 push는 하지 않는다.

후속 확인: 최종 전체 스위트 **1,524 tests / 1 failure / 4 skipped**(38.387초).
새로 추가한 8개 테스트는 모두 통과했고 실패는 같은 one-link 계약 1개뿐이다.
Node 사이트 테스트 PASS. 기존 링크 검사도 디렉터리 자체의 Git 추적을 요구하는 결함이 있어
gallery의 실제 `index.html` 존재·추적을 검사하도록 고쳤다. 문서/발표 원본 hash는 유지된다.

## 2026-09-12 — 독립 배경 검증 원배열의 공개 재현성 복구

기존 비교 테스트는 Git에서 제외된 `arrays.npz` 두 개를 필요로 했다. 합성 일반 배경만 담은
`results/renderer_background_v1_2026-09-12/run{1,2}/arrays.npz`를 각각 1,573,320 bytes로 확인해
이 두 경로만 `.gitignore` 예외 처리했다. 두 파일 SHA-256은
`bd4c7d4664b78d76683b1a89760ebdfeecf8427fe064a96ae8a08c3074736492`이며 receipt와 일치한다.
decoded 14개 배열과 historical Git source 14개도 비교기가 검증한다. 직전 기록의 "13개 source"는
14개로 정정한다. 다른 NPZ·실사 데이터·체크포인트 ignore는 그대로이며 historical JSON은 보존했다.

`--system-site-packages` 없는 새 Python 3.8.20 venv에 NumPy 1.23.0만 설치해 비교 테스트
24개를 실행했고 통과했다. Torch/Isaac Gym은 이 환경에서 검색되지 않는다.
이는 원배열/receipt의 CPU 검증이며 새 GPU 렌더링이나 전체 설치 quickstart 성공을 뜻하지 않는다.
전체 Git clone에서의 검증은 이 원배열 포함 커밋 이후 별도로 수행해 기록한다. push는 하지 않는다.

## 2026-09-12 — 독립 checkout의 CPU 근거 재현 완료

`ce7d191`을 `/tmp/motar-evidence-clone-C38xRP/repo`에 full local clone했다(`--no-hardlinks`).
ignored 원배열이나 source_snapshot은 복사하지 않았다. 앞서 만든 NumPy-only venv로 appearance
기술통계 6개·배경 비교 테스트 24개, 실제 비교 CLI(PASS/evidence_verified true×2)를 확인했다.
Node 사이트 계약 검사도 PASS, 검사 후 clone은 clean이다. 실제로 push하지 않았으므로 원격
배포 검증은 아니다. `docs/public_evidence_reproduction_2026-09-12.md`에 명령과 범위를 남긴다.

전체 환경 테스트의 남은 실패 1개는 그대로이며, 전체 renderer 신규 설치·README 전면 재편·
외부 인용/라이선스/전체 history 감사는 완료하지 않았다. 앞선 CPU Torch 신규 설치는 의존성
해석/build 단계에서 실패했으며 이번 NumPy-only 성공으로 덮지 않는다. 새 simulator 실험·
통합 코드 변경·사용자 데이터 삭제·push는 수행하지 않았다.

## 2026-09-12 — 독립 일반 renderer CPU 신규 설치 완료, 버전 동일성 가설 기각

이전 항목의 NumPy-only 근거 점검과 별도로 실제 renderer 신규 설치를 수행했다. 이 작업 파일은
다른 세션이 검토 후 `ef59832`로 커밋했다. 근거는 `results/renderer_cpu_install_2026-09-12/`다.

| 시도 | 실제 결과 |
|---|---|
| 새 진단 venv + PyPI urdfpy 0.0.22 | pip check 성공, renderer 기존 146 tests 중 errors 8 |
| 같은 버전 VCS 설치, 강제 교체 없음 | exit 0이지만 pip report의 install 목록 0; 실제 교체 아님 |
| 진단 venv에 정확한 source 강제 교체 | 기존 146 tests PASS; 신규 설치 성공으로 분류하지 않음 |
| 두 번째 새 venv + 별도 CPU profile | 첫 다운로드 read timeout, 설치 전 중단; 동일 profile 재시도로 성공 |
| 두 번째 환경 계약 | 기존 146 + 패키징 6 = 152 tests PASS, skip 0; pip check PASS |
| 두 CPU 프로세스의 일반 상자 smoke | 각 2프레임, 160×120, scene 1, seed 0; 프레임당 8개 배열 SHA 일치 |

정상 urdfpy upstream source는 `5466842899b33bd549e8f9e2a9a987bd5e37373b`다. 같은 버전 문자열의
공개 wheel과 cylinder 구현이 다르다. 로컬 urdfpy checkout도 이 commit이고 clean임을 확인했다.
`requirements-renderer-cpu.txt`는 Linux x86-64/CPython 3.8/CPU profile이며, 설치 후 실제 Git
출처·비-editable·venv 내부 설치 경로를 확인한다. root simulator 환경을 덮어쓰지 않았다.
OS/build 의존성까지 잠근 hermetic 환경은 아니다.

공개 CPU smoke의 source는 별도 clean checkout `cdc8113`이다. 설치 profile은 당시 후보의 SHA로
식별했으며 보관 commit `ef59832`를 실행 commit으로 소급하지 않는다. 4개 NPZ만 ignore 예외로
추가했고 file/decoded array/source SHA를 근거 테스트 3개로 검증한다. receipt의
RENDERED_UNASSESSED/NOT_EVALUATED/NOT_SUPPORTED는 유지한다. GPU·전체 simulator 신규 설치나
성능 향상을 주장하지 않는다. 실패한 설치와 당시 전체 회귀 실패 1개도 summary에 보존했다.

## 2026-09-12 — ef59832 후속 검사: 테스트 충돌 해소와 미측정 범위 분리

사용자가 보고한 `5cea0e4`(V1 테스트 수정), `ef59832`(설치 패키징 보관)를 확인했다. 검사 시작
HEAD는 ef59832, 트리는 clean, 로컬 origin/main(eaa7f73) 대비 15 ahead였다. V1 테스트·자산·
실행 코드 자체는 이번 후속 작업에서 수정하지 않았다.

깨끗한 ef59832에서 전체 회귀 **1,533개 실행 / 1,529 통과 / 4 skip / 실패·오류 0**, 37.416초.
별도 CPU profile에서 renderer **152개 통과**, 저장 근거 **3개 통과**, Node 사이트 PASS다.
`results/renderer_cpu_install_2026-09-12/followup.json`에 출처와 실행 구성을 기록한다.

README 일부만 성공으로 바뀌고 VERIFICATION·사이트·계약·CPU 설치 문서에는 현재 실패라고
남아 있던 모순을 고쳤다. 현재 상태는 TEST_CONTRACT_RECONCILED이며 당시 CONTRACT_MISMATCH는
실제 이력으로 유지한다. 설치 당시 `summary.json` SHA
`e5669ea4d1c2069eb34f983195435d3ce720e505c7e687ab75d9f04d8a07ebf9`는 그대로다.
문서 검사 기존 10개 중 상태 검사 1개를 갱신하고, 이력 보존·미측정 비용 검사 2개를 추가했다.
문서 검사 12개·발표 자료 11개·Node 사이트는 통과했다. 변경 후 전체 회귀는 아래 후속 확인에 기록한다.

기존 URDF smoke의 3.09/9.14 ms는 다른 장면의 기하 패스이며 새 경로의 추가 비용 측정이 아니다.
“몇 ms가 추가된다”는 확정 추정을 채택하지 않는다. 보고된 5 mm 변조 검사는 별도로 재실행하지
않았다. 3,840쌍 probe의 PARTIAL_EVIDENCE, R4/R4b FAIL, shortcut 감소 미측정도 유지한다.
요격 시스템의 표적 검출 개선용 커널은 격리 prototype을 포함해 구현하지 않았다. 새 detector·
정책·제어 실행, 사용자 데이터 삭제, 원격 push는 수행하지 않았다. 다음은 독립 CPU 공개 입구와
남은 배포 체크리스트 정리다. 상세 `docs/repository_followup_2026-09-12.md`.

최종 후속 확인: 문서 검사 2개 추가 후 전체 **1,535개 실행 / 1,531 통과 / 4 skip /
실패·오류 0**, 37.898초, exit 0. 이는 ef59832 위 문서·근거 테스트 변경이 있는 작업 트리의
회귀이며 clean 실행으로 표시하지 않는다. `git diff --check` PASS, 기존 실행 코드·자산·
CPU profile·historical 설치 summary는 변경 없음. 이번 후속 변경은 미커밋·미푸시 상태로 남긴다.

## 2026-09-13 — D7 기존 커밋 푸시와 공개 연구 개요 사이트 재구성

사용자의 새 첨부 요청에 따라 연구 실행 대신 공개 설명 계층을 정리했다.
`git fetch origin` 후 원격 `77d885b55d642ffe6ae10aa4d89b9cdc962d7717`,
HEAD `52b5dd878b28a15e0391efdee7cc5b2e01bdca65`, clean tree, 원격 ahead 0 / local ahead 4와
ancestor 관계를 확인했다. `git push origin main`으로 cfeb0ac / 06c7643 / 1edf171 /
52b5dd8 기존 네 커밋을 정상 푸시했다. force push 및 D7 재실험은 하지 않았다.

`docs/status/index.html`을 Overview → Contributions → Environment → System → Perception →
Parameters → Algorithms → Evidence → External Data 구조로 줄였다. 기존 WebGL 실행 코드·
컨트롤 ID·script 순서는 그대로이고 긴 설명은 details에 넣었다. 이전 HTML 전문을
`docs/status/archive-2026-09-13.html`에 원본 바이트 그대로 보존했다(SHA-256
`a96982824b82293172b73ac226ade7396b8773c62366c21e32a5f4694accf2bb`). 상세 이동과 소스는
`docs/status/overview-sources-2026-09-13.md`가 연결한다. Archive의 공유 JS는 live이므로
독립 실행 환경 snapshot이라고 부르지 않는다.

새 그림 7종은 `docs/assets/paper/overview-2026-09-13/`에만 생성했다. SVG 7 + 3840×2160
PNG 7 + 벡터 PDF 7, 해시 manifest, ZIP이다. 기존 paper manifest·ZIP·historical figure 및
result 파일은 덮어쓰지 않았다. `tools/render_research_overview.py`는 문서 생성 도구만
재사용하며 simulator를 임포트하지 않는다. 그림은 기존 모듈의 상위 설명이며 새로운
표적 인지·제어·요격 개선 설계가 아니다. 실사 selector 출력은 candidate rank/no-selection이고
metric target state나 live policy 통합이 아니라는 점을 본문·점선으로 구분했다.

공개 manifest의 뒤처진 D6–D8 명칭을 schema 2의 실제 D1–D9 기록으로 이관했다.
D6 INCONCLUSIVE, D7 GO는 shadow 비용/출력 비간섭에만 해당, D8 NOT_STARTED,
D9 NOT_RUN이다. 기존 generic-box benchmark 계획과 D6 target-mesh 결과를 합치지 않았다.
기존 assistance scope BLOCKED_BY_POLICY와 실제 연구 상태를 별개로 설명했다.
E3-S 6.2%는 단일 비행 dark-pixel 크기 proxy의 블록별 절대 상대오차 중앙값들의 중앙값이며,
일반 센서 정확도/자세 분리가 아니다. E3-P·P10·C3 철회·R4/R4b 실패의 한계를 유지한다.

설정 확인 중 default와 historical run의 차이를 명시했다: LiDAR 기본 36×4/4 m와
canonical 72×4/12 m, 축별 속도 기본 2.0와 historical 2.5 m/s, 환경 기본 256과 D7 주요 셀
128은 다른 것이다. 현재 실행값으로 묶지 않았다. Actor·실사 selector Transformer도 별개다.

검증: 전체 unittest 첫 실행 **1,582 실행 / 1,578 통과 / 4 기존 skip / 실패·오류 0**,
42.352초. 신규 개요 계약 8개, 기존 Node 사이트/arena motion/route/manifest, headless WebGL,
공개 경로·Draft-7 schema·CFF 1.2.0, SVG XML/텍스트 overflow·figure hash/ZIP, diff-check 통과.
역사적 수치/그림 assertion은 그 내용이 보존된 archive로 이동했고, 현재 페이지의 DOM·
링크·claim boundary는 신규 테스트로 계속 검사한다. CPU CI에 새 개요 테스트를 추가했다.
전체 suite의 고의 실패주입 traceback과 기존 dependency warning은 테스트 오류와 구분했다.

실렌더 첫 검수에서 inherited CSS가 모바일 nav를 GitHub만 남기고 숨김을 발견했다.
overview 전용 CSS로 교정하고 desktop 1360×1000 / tablet 800×1000 / mobile 390×844에서
각각 nav 8개·manifest 9행·WebGL canvas·이미지 decode·문서 가로 overflow 없음을 확인했다.
manifest 요청 차단 시 성공으로 보이지 않는 fallback도 확인했다. 7개 그림 PNG와 화면
표본을 직접 봤다. `results/public_site_overview_2026-09-13/browser/`에 스크린샷 12개와
실제 HTML/CSS/JS/SVG/tool SHA가 있는 dirty-tree receipt를 보존했다. 자세한 재현 명령과
검증 한계는 같은 결과 디렉터리 README에 있다. Archive 생성 때 끝에 붙었던 빈 줄 하나는
최종 원본 SHA 비교로 발견해 제거했고 원본 바이트 해시로 테스트를 고정했다.

이번 변경으로 연구 결과·센서 기하·detector·정책·제어·viewer motion을 바꾸지 않았다.
D8 구현/적응/새 학습과 표적 인지 개선 실험은 진행하거나 설계하지 않았다. 기존 기하·
관측 계약의 미결 상태, 별도 계보·사전등록이 필요하다는 경계만 문서에 남겼다.
사이트 변경은 사용자 요청대로 검토·커밋까지 진행하며, 이번 명시적 원격 푸시 범위는
위 D7 네 커밋이다. 새 사이트의 hosted CI/공개 배포 완료는 주장하지 않는다.

## 2026-09-13 — 공개 사이트를 논문형 단일 컬럼 페이지로 재설계

사용자가 대시보드/제품 랜딩처럼 보인다고 지적한 `be89675` 사이트를 그 커밋 위에서 다시
구성했다. 시작 확인에서 보고와 달리 `origin/main`도 이미 `be89675`를 가리켰다. 다른 세션이
먼저 원격에 반영한 상태로 판단했으며, history rewrite나 force push는 하지 않았다. 이번
논문형 변경은 별도 후속 커밋으로 만들고 사용자 검토 전 push하지 않는다.

`docs/status/index.html`은 제목·저자/저장소·140-word Abstract 뒤에 1 Introduction,
2 Research Environment, 3 System Architecture, 4 Experimental Setup, 5 Algorithms,
6 Evidence and Current Results, 7 Discussion, 8 Next Research Steps, availability 순으로
읽히는 단일 컬럼 문서가 됐다. 본문 폭은 960 px, 그림 최대 폭은 1120 px다. 기존 WebGL
arena는 Figure 2로 유지하고 여섯 정적 SVG와 합쳐 번호·caption이 있는 Figure 1–7로
제시한다. 관찰/Transformer 그림은 dated download package의 supplementary asset으로 남긴다.

CSS는 Georgia/Times 계열 serif 본문, 흰 배경, charcoal/gray와 muted blue 한 가지 accent,
얇은 표/구분선으로 다시 작성했다. dashboard card 20개, gradient, shadow, 큰 pill/metric
box와 교대 section background는 제거했다. 6개 navbar 항목은 얇은 흰 navigation으로
유지한다. renderer 도구로 Figure 1/5/6의 논문형 block diagram과 전체 파생 PDF를 다시
내보냈으며 같은 날짜 package의 manifest와 ZIP도 현재 21개 산출물 해시로 갱신했다.
SVG가 정본이고 PNG는 3840×2160, PDF 일곱 개는 `pdfimages -list`에서 raster row가 없다.

근거 경계는 유지했다. D6는 INCONCLUSIVE, D7 GO는 shadow cost/output non-interference만,
D8은 NOT_STARTED, D9는 NOT_RUN이다. 실사 selector의 no-selection/rank를 persistent identity나
metric state로 읽지 않으며, P10 net adaptation·appearance shortcut 감소·real flight/sim-to-real을
성립한 결과로 쓰지 않았다. 데이터셋은 역할 표 하나로 줄이고 라이선스 세부는 기존
`THIRD_PARTY_LICENSES.md`로 연결했다. 기존 상세 HTML archive SHA와 historical result/문서는
건드리지 않았다. 실험·학습·simulator/detector/policy/controller 코드는 실행하거나 바꾸지 않았다.

브라우저 검수 첫 시도에서 inherited responsive CSS가 tablet nav를 하나만 보이게 해 실패했다.
이를 override한 뒤 mobile evidence table의 760 px 최소 폭이 390 px viewport를 774 px로
확장하는 두 번째 실패를 찾았다. 640 px 이하에서 evidence row를 label/value 세로 형식으로
바꾸고 preview의 device metrics와 scroll-to-top을 고정했다. Chrome profile 삭제 race도
명시적 Browser.close와 cleanup tolerance로 교정했다. 최종 1360×1000, 800×1000,
390×844에서 nav 6, manifest status 4, canvas, 모든 그림 decode, route contract,
document overflow를 검사해 PASS했다. manifest 요청 차단 시 UNAVAILABLE로 fail closed한다.
스크린샷 12개와 실제 source SHA receipt는
`results/public_site_paper_2026-09-13/browser/`에 있다.

동일 파서로 `be89675`와 비교한 text/interface volume은 HTML 24,974→27,062 bytes,
visible 6,291→14,380 characters / 1,235→1,929 words, paragraph 44→30,
dashboard cards 20→0, numbered figures 7→7이다. 문서 자체가 짧아졌다고 주장하지 않는다.
요청된 Abstract/방법/한계/caption/table을 추가하면서 UI fragmentation과 status-card 반복을
줄인 결과다.

검증: 전체 unittest **1,584개 실행 / 1,580 통과 / 기존 skip 4 / 실패·오류 0**,
43.503초, exit 0. 논문 페이지 계약 10개, status manifest/static site Node, arena
fixed-clock/route/headless WebGL, 공개 local links와 Draft-7 schema, CFF 1.2.0,
figure hash/ZIP/XML, PDF vector 검사와 `git diff --check`가 모두 통과했다. 전체 suite의
dependency/resource warning과 고의 fault-injection traceback은 exit 0인 테스트 출력으로
구분했다. 새 사이트의 원격 배포 완료는 주장하지 않으며 이 후속 커밋은 push하지 않는다.

## 2026-09-13 — D8 결과 전 기하 계약과 기술 gate 사전등록

사용자의 장시간 D8 구현 요청을 시작하기 전에 `VERIFICATION.md` 실행 authority와 Track D 상태를
대조했다. 시작 HEAD/origin은 모두 `23d48b5`, working tree는 clean이었다. 연구 authority 검사는
`PASS_RESEARCH_AUTHORITY_FREEZE`; 기존 route/PPO GPU 권한은 닫혀 있으며 새 학습은 허용하지 않는다.

`docs/preregistration_dynamic_mesh_detector_d8_2026-09-13.md`에 D8-A 질문·세 arm·지표·판정·중지
조건을 treatment 코드와 결과 전에 고정했다. 기하는 선택지 C로 결정했다: collision은 v2/v3
`0.283×0.283×0.12 m`, historical sensor baseline은 analytic OBB half-extents
`(0.14,0.14,0.06 m)`, D8 treatment는 SHA-256
`c843e0bd9004ab596d5b948dc7566c9f3d3e28b7a3d98d3e8f4de581465dcad0`인 v3 URDF visual mesh다.
서로를 정답 하나로 합치지 않는다.

arm은 `analytic_flat`, geometry-only `mesh_flat`, 같은 mesh에 deterministic material/normal/light만
추가한 `mesh_shaded`다. D8-A 주요 셀은 128 env×160×90, warm-up 50/측정 500, seed 20260913이며
D7의 비용 GO/NO-GO 경계를 결과 전에 재사용한다. 정확성·결정성·occlusion·debug-buffer 비유출을
통과하지 못하면 빠르더라도 GO가 아니다. detect-resolution decoupling은 구현 전 silent analytic
fallback을 금지한다.

현재 authority는 D8-A 코드와 고정-action GPU 무결성/비용 측정까지만 연다. D8-B frozen-policy
평가는 D8-A `TECHNICAL_GO` 뒤 별도 addendum, adaptation은 다시 별도 multi-seed training
사전등록이 필요하다. D9 기준을 D8 결과 뒤에서 바꾸지 않는다. D6 INCONCLUSIVE와 D7의
cost/non-interference-only GO는 유지했다. 아직 D8 코드·GPU 결과·학습은 없다.

## 2026-09-13 — D8-A mesh-derived observation 구현, GPU 실행 전 고정

사전등록 커밋 `e538052`의 후속으로 D8-A 구현을 작성했다. 기존 `NavRLTargetDetector`의 analytic
kernel을 기본으로 유지하고, 명시적으로 attach된 경우에만 별도 target-local v3 visual mesh 질의가
같은 private `target_mask`/`target_depth`를 덮어쓴다. static scene과 target mesh를 따로 질의해
self-occlusion을 피하고, 표적 자세의 역회전으로 광선을 local frame에 옮기므로 움직일 때 BVH를
재구축하지 않는다. `mesh_flat`과 `mesh_shaded`의 기하는 동일하며 shaded arm만 v3 material의
상대 휘도와 고정된 ambient/Lambertian 세기를 기존 nominal red paint에 곱한다. 이는 새 hue/class를
도입하는 효과와 geometry/shading 효과를 섞지 않기 위한 처리다.

normal·face·material·raw-hit·occlusion buffer는 treatment 내부 진단 전용이며 task observation에
등록하지 않았다. unset/off는 treatment 모듈을 import하지도, mesh나 buffer를 할당하지도 않는다.
알 수 없는 mode, detect-resolution decoupling, D7 shadow와 동시 부착, 중복 부착은 모두 fail
closed한다. 실험 launcher는 v3 URDF SHA를 다시 확인하고, dirty tree를 거부하고, 사전등록 commit이
구현 HEAD의 엄격한 ancestor인지 검사한다. 21 visible pose(4–7 m)와 bar-occluded pose를 두 번,
128 env fixed-action step을 arm별 세 번 독립 process에서 실행하며 결과/failure receipt를 새
directory에만 쓴다. policy는 load하지 않는다.

구현 중 첫 CPU 테스트 시도는 Warp stub을 torch보다 먼저 설치해 torch introspection을 깨뜨렸고,
Python 3.8에 없는 `ast.unparse`도 사용해 5 error를 냈다. 구현 결함으로 숨기지 않고, torch 선행
import와 `ast.get_source_segment`로 테스트 harness를 교정했다. 최종 D8 계약 14개, 기존 D7 shadow
9개, perception 31개(skip 1), appearance 12개, detector noise 17개가 통과했다. D8 판정기의 합성
fixture에서 GO/중간 INCONCLUSIVE/정확성 NO_GO/비용 NO_GO가 사전등록 경계대로 나뉘는 것도
검사했다. 아직 GPU 커널 컴파일·실험 receipt·판정·D8-B·학습은 없다.

전체 회귀는 올바른 `aerialgym` interpreter와 `PYTHONNOUSERSITE=1`에서 **1,598개 실행 / 1,594개
통과 / 기존 skip 4 / 실패·오류 0**, 42.753초, exit 0이었다. 출력의 dependency warning과
obs-dump traceback은 고의 fault-injection 테스트가 기대한 경로이며 suite 판정과 구분했다.
`git diff --check`와 연구 authority 검사 `PASS_RESEARCH_AUTHORITY_FREEZE`도 통과했다.

## 2026-09-13 — D8-A attempt 1 환경 실행 실패 보존

clean implementation commit `8fdeed9`에서 공식 D8-A runner를 열었으나 첫 pose child가 task 생성
전에 종료됐다. `PYTHONNOUSERSITE=1`이나 D8 Warp kernel 자체가 원인이 아니라, absolute conda
Python을 호출하면서 해당 prefix의 `bin`이 inherited `PATH`에 없어
`torch.utils.cpp_extension`이 `ninja` executable을 찾지 못한 것이 직접 원인이다. 설치된 executable은
`/home/fair/miniconda3/envs/aerialgym/bin/ninja`, version
`1.13.0.git.kitware.jobserver-pipe-1`, SHA-256
`696f9628a79d9ce50314cf9556d7cd1a1d1ec52b8fd52828f6f9db1719565b67`이다.

0 pose/0 step/0 cost cell이므로 이 attempt는 `VOID_EXECUTION`이며 D8-A의 기하·무결성·비용
NO-GO 근거가 아니다. runner가 만든 `failure.json`을 삭제하거나 덮어쓰지 않고
`results/dynamic_mesh_detector_d8a_2026-09-13/`에 보존했다. OPERATIONS의 기존 사고 기록과 같은
실패 유형이다. 후속 수정은 child `PATH`에 선택 interpreter의 bin을 명시적으로 prepend하고
executable path/version/SHA를 provenance에 기록해야 하며, 재실행은 새 directory에서만 한다.

후속 launcher 수정은 이 요구를 코드로 강제한다. parent와 child가 모두 selected Python 옆의
executable `ninja` 존재·실행 가능성을 확인하고, child `PATH` 첫 항목과 `NAVRL_NINJA`를 같은
절대 경로로 설정한다. path·version·binary SHA는 parent provenance와 각 child report에 기록하며,
반복 간 runtime뿐 아니라 launcher fingerprint도 동일해야 무결성 검사를 통과한다.

## 2026-09-13 — D8-A attempt 2 완료: `TECHNICAL_GO`

launcher 수정 commit `c50a26d`의 clean tree에서 사전등록 본 실험을 새
`results/dynamic_mesh_detector_d8a_attempt2_2026-09-13/`에 실행했다. pose 2회와 128 env,
160×90, warm-up 50, measured 500의 세 arm×3회가 모두 완주했다. receipt SHA-256은
`92ce1c6a9d5f419de7b873af327c006b92246be9d9ba0da8c656dc9fe659e7ee`다.

사전등록 무결성 check 전부가 true다. 두 pose run hash, mesh-flat/shaded mask와 depth,
arm별 세 process output hash, fixed-action robot/target trajectory, runtime/launcher fingerprint가
각각 일치했다. 4–5/5–6/6–7 m band에서 mesh pixel이 존재하며 analytic proxy와 다른 silhouette를
냈다. 21 visible pose의 mesh/analytic 면적비 중앙값은 0.556(범위 0.429–0.889)이다. raw mesh
hit 164개 중 정적 bar가 12개를 가렸고 published survivor는 0개다. visible 152 hit의 invalid
depth/face/material/normal은 전부 0개다. flat 내부 red variance는 0이고 shaded는 0보다 크다.

세 반복의 step-median 중앙값은 analytic 43.656 ms, mesh-flat 43.911 ms, mesh-shaded 44.173 ms다.
증가는 flat +0.256 ms/+0.585%, shaded +0.517 ms/+1.184%; throughput 손실 0.734%/1.436%,
torch reserved +44/+66 MiB, NVML +44/+64 MiB다. 모두 사전등록 GO 경계 안이므로 판정은
**`TECHNICAL_GO`**다. 이는 mesh observation을 기술적으로 연결할 수 있고 정해진 비용 예산 안이라는
결론뿐이다. detector 정확도·association·shortcut 감소·policy robustness·adaptation·실기 성능은
측정하지 않았다. 다음 단계 D8-B는 별도 addendum 뒤 frozen-policy sensitivity로만 열며, 학습은
계속 금지한다.

receipt 수치의 별도 재계산과 historical execution commit의 8개 source hash 대조를 새 evidence
test 4개로 고정했다. 전체 회귀는 **1,602개 실행 / 1,598 통과 / 기존 skip 4 / 실패·오류 0**,
42.877초, exit 0이었다. 고의 fault-injection traceback과 dependency warning은 suite 판정과
구분했으며 `git diff --check`도 통과했다.

## 2026-09-13 — D8-B frozen-policy sensitivity addendum 사전등록

D8-A 결과 commit `81f680e` 뒤, D8-B runtime auto-attach나 평가 cell을 만들기 전에
`docs/preregistration_dynamic_mesh_policy_sensitivity_d8b_2026-09-13.md`를 고정했다. frozen ref5in
D1 ep1900 checkpoint SHA `197ea269…278e`와 built-in segmenter threshold 0.55를 세 arm 모두
사용한다. arm은 analytic-flat/mesh-flat/mesh-shaded, fresh evaluation seed는 593/599/601,
각 2,049 episode로 총 9셀이다. 70 bars, goal 22.5–28 m, camera/detect 160×90, deterministic
action, governor off, distractor/error/appearance perturbation 0을 고정한다.

1차 추정량은 seed별 `mesh_shaded − analytic_flat` capture rate 차이의 3-seed 평균이며, seed를
단위로 한 paired Student-t 95% CI(df 2)를 쓴다. −3.0 pp를 practical non-inferiority margin으로
결과 전에 고정했다. CI upper가 −3 pp보다 작으면 `MATERIAL_LOSS`, CI lower가 −3 pp보다 크면
`NO_MATERIAL_LOSS_WITHIN_MARGIN`, 나머지는 `INCONCLUSIVE_POLICY_SENSITIVITY`다. mesh-flat contrast와
crash/timeout/acquisition/visibility/action telemetry는 보조이며 판정을 바꾸지 않는다.

D8-A receipt/commit, checkpoint, 9-cell complete accounting, shared clean source, held-fixed condition,
effective treatment/v3 asset attestation, debug observation 비유출과 no-blanket-force가 무결성 gate다.
어느 하나라도 실패하면 policy verdict 없이 `INVALID_D8B_EXECUTION`이다. 이 addendum은 평가만
허용하며 adaptation/PPO/새 detector/제어 변경은 계속 금지한다.

## 2026-09-13 — D8-B runtime attachment와 9-cell launcher 구현

사전등록 commit `0aba981` 뒤 D8-B 코드 경로를 구현했다. `NavRLTask`는
`NAVRL_DYNAMIC_MESH_TREATMENT`가 unset/off이면 D8 module이나 URDF loader를 import하지 않는다.
명시적 mesh mode에서만 pinned v3 asset을 dual-backend 감사에 사용한 loader로 읽고 SHA를 확인한
뒤 detector treatment를 attach한다. bulk result의 condition은 effective `target_render_mode`, attach
여부, v3 SHA, triangles/material/light/ambient/directional/material-gain contract를 기록한다. debug
buffer는 여전히 actor observation에 넣지 않는다.

Generic evaluator의 기본 source roots는 바꾸지 않았다. D8-B가 명시적으로 요청할 때만 allowlist된
`resources/models/environment_assets/objects`와 `tools/renderer_validation`을 source snapshot에 더하며,
그 밖의 ambient root는 거부한다. 따라서 기존 historical evaluator의 root contract는 그대로이고,
D8-B에서는 실제 실행한 URDF/parser bytes가 shared manifest에 포함된다.

새 `tools/run_dynamic_mesh_policy_sensitivity_d8b.py`는 기존 D9의 audited default-detector/N=0
canonical environment를 재사용한다. per-arm diff는 result path와 D8 flag뿐, per-seed diff는 result
path와 seed뿐인지 CPU test로 확인한다. matching Python/ninja를 바인딩하고 D8-A/checkpoint/v3/prereg
ancestor/runtime clean을 preflight하며, generic evaluator로 9개 evaluation cell만 실행한다. 각 cell의
result/receipt/checkpoint/source snapshot SHA, episode outcome accounting과 effective treatment를 검증한
뒤에만 seed-level t interval과 frozen verdict를 만든다. training entry point는 없고 blanket force도
금지했다.

첫 D8-B CPU test는 사전등록 문장의 정확한 어순보다 강한 문자열 `paired Student-t`를 요구해 1
failure였다. 문서는 이미 Student-t와 paired seed differences를 각각 명시했으므로 구현/명세를 바꾸지
않고 test를 실제 문구 `Student-t interval`로 교정했다. 최종 D8-B 계약 8개와 D8-A 계약/evidence
18개가 통과했다. 아직 D8-B GPU preflight/cell/result는 없다.

전체 회귀는 **1,610개 실행 / 1,606 통과 / 기존 skip 4 / 실패·오류 0**, 42.116초, exit 0이다.
고의 fault-injection traceback과 dependency warning은 suite 판정과 구분했다.

## 2026-09-13 — D8b 9셀 무결성 감사와 동결 판정 종료 (GPU 재실행 없음)

시작 Git: HEAD `1e0eed8b963ed3ccdae93cc2e9ea67d9f9ddbaab`, origin/main
`23d48b5eb8579ee742d177da1b3481794a117917`, 로컬 7커밋 앞섬. 추적 변경은 없고 D8b 결과만
미추적이었다. 평가 GPU 프로세스는 없었다. 기존 9셀은 재실행하지 않았다.

요청 전달문의 "6개 gate" 대신 실제 사전등록 §4의 **8개**를 사용했다. 원문은 actual≥2,049이고,
실제로는 9/9 셀 모두 정확히 2,049다. 3/3 seed·3/3 arm, 중복 없는 9 nonce, outcome 합계·rate,
결과/로그/환경/manifest SHA, 같은 checkpoint SHA, 모든 held-fixed contract를 대조했다.
370개 source snapshot 전부 manifest 및 runtime Git blob과 바이트 일치한다. 원문·threshold 수정 없음.

| 평가 시드 | analytic capture | mesh-flat capture | mesh-shaded capture |
|---:|---:|---:|---:|
| 593 | 71.01% | 64.81% | 22.40% |
| 599 | 70.96% | 63.15% | 22.16% |
| 601 | 71.94% | 64.42% | 22.45% |

기존 runner의 finalize 뒤 verify PASS. primary mesh-shaded−analytic의 3개 시드 차이 평균
**−48.96697576053359 pp**, df=2 95% t CI **[−50.11285929556478, −47.821092225502404] pp**.
−3.0 pp margin에 대한 동결 판정은 **`MATERIAL_LOSS`**. 별도 stdlib-only `audit.py`는 runner를
import하지 않고 count와 df=2 t-quantile 닫힌식으로 재계산한다. 평균은 일치, CI endpoint의
최대 차이 약 4.31e-11 pp는 원래 runner의 t 상수와 닫힌식 수치 차이다.

한계: actor debug 비유출은 pinned source 검토와 runtime dimension 기록이지 새 동적 정보흐름
증명은 아니다. Python/ninja 환경은 당시 source/로그/package inventory로 확인했지만, finalize가
새로 읽는 ninja binary SHA를 당시 9셀 fingerprint라고 부르지 않는다. 전체 TF32/cuDNN runtime
flags도 없다. 비활성 noise 기본값과 실제 활성 noise를 구분했다. 학습 시드 일반화·원인 분해·
shortcut 감소·D8c 성공을 주장하지 않는다. 상세는 결과 폴더 `AUDIT.md`.

패키지: 원시 JSON/receipt/CSV, 작은 원본 로그 9개, 환경 목록, shared source manifest를 보존한다.
중복 checkpoint/source snapshot 및 절대 manifest symlink는 로컬 유지·Git 제외한다. 삭제 0건.
검증기 기본 모드는 Git blob을 읽어 새 clone에서 snapshot/체크포인트 없이 기록을 검증하며,
`--local`은 로컬 checkpoint/source bytes까지 검사한다. 이것을 weight 재배포나 학습 재현 보장으로
오인하지 않는다. 최종 README 생성기의 trailing space 1개만 정리했고 숫자/원시 결과는 그대로다.

신규 archive corruption/portable-package 테스트 **13개 통과**. 추가 셀·중복·누락·count/rate 불일치,
NaN, 비정수 outcome, 조건 변경, 중복 JSON key, summary shape 변조를 거부한다.
전체 회귀 및 커밋 전 최종 검사는 아래 후속 기록으로 남긴다.

이번 구현은 보존·검증 도구뿐이다. UAV 요격 경로의 검출·표적 연결·정책 입력을 진단해 성능 개선으로
잇는 D8c는 지원 범위 밖으로 알렸으며, 사전등록·학습·새 GPU 측정을 시작하지 않았다. 정책에서
분리된 일반 renderer 검증은 별도 가능한 작업이지 이 요청의 D8c를 완료한 것으로 대체하지 않는다.

커밋 전 전체 회귀: **1,623개 실행 / 실패 0 / 오류 0 / 기존 skip 4** (`aerialgym`,
`PYTHONNOUSERSITE=1`, `CUDA_VISIBLE_DEVICES=0`). 처음 GPU를 숨겨 실행한 검사는 1,611개/
failure 1/error 1/skip 5였으며, 기존 GPU 초기화 의존 import가 실패해 일부 테스트가 로드되지
않았다. 이 실패를 숨기거나 테스트를 삭제하지 않고 기존 환경에서 전체 개수를 회복해 확인했다.
회귀 종료 뒤 평가/학습 GPU 프로세스는 없다. D8b 원래 verify도 통과했고 추가 실험은 0회다.

원본 로그의 logger 끝 공백과 CSV의 CRLF는 변경하지 않았다. 이 파일 형식에만 좁게
`.gitattributes`를 적용해 바이트/해시를 보존하며, 코드·JSON·문서의 whitespace 검사는 유지한다.

## 2026-09-13 — D8b 종료 이후 공개 상태 정합성 교정

D8b 결과 commit `295223d` 뒤에도 공개 manifest와 사이트가 `D8 NOT_STARTED`라고 적어 모순이었다.
D8 manifest는 D8-A 기술 판정 `TECHNICAL_GO`와 그 근거만 나타내고, 표에 D8b `MATERIAL_LOSS`를
별도 행으로 기록하도록 고쳤다. D8c는 미실행, D9는 `NOT_RUN`이다. 기존 D6/D7 및 실패 판정은 유지.
manifest schema와 보호 검사도 이 새 근거에 맞췄다. `COMPLETE`로의 근거 없는 승격은 계속 거부한다.
해시가 고정된 그림·ZIP·archive HTML을 수정하지 않고 Figure 1/6 캡션에 pre-D8 역사 그림임을
명시했다. 이전 site revision의 설명은 이력으로 보존하고 상단에 현재 상태 정정을 붙였다.
뷰어·renderer·perception·정책 코드와 원시 결과는 변경하지 않았다. 새 실험이나 adaptation 승인 없음.

검증: 공개 문서/schema PASS, 사이트·문서 테스트 17개 PASS. 처음 연구 환경에서 schema 검사는
`jsonschema` 누락으로 실패했다. 연구 환경을 변경하지 않고 기존 별도 공개 검증 환경
`/tmp/motar-release-validation-6rTnrm/venv/bin/python`으로 재검사해 통과했다.
최종 전체 회귀는 **1,624개 실행 / 실패 0 / 오류 0 / skip 4**, 48.954초다.
원격 재조회 결과 origin/main은 여전히 `23d48b5`이며 외부 커밋 유입은 없다. 요청의 최종 push 조건에
포함된 D8c 구현·검증은 수행하지 않았으므로 이번 두 커밋은 로컬에 남기고 push하지 않는다.

## 2026-09-13 — 렌더러 특성화 트랙(RC-R1~R6) 신규 수행

D8/D8b 계보 9개 커밋을 fast-forward로 push(`23d48b5..879e57c`)한 뒤, **지각·정책과 완전히 분리된
독립 렌더러 연구**를 새로 시작했다. 목표는 이 렌더러가 geometry·apparent area·material·shading·
lighting을 어떻게 표현하는지 일반적·재현 가능하게 정량화하는 것이며, **D8b 손실의 원인을 추정하지
않는다**. 모든 결과 파일에 `causality_vs_d8b: NOT_TESTED`를 기록했다.

이름 충돌 주의: 2026-09-11의 외형 프로토타입 트랙도 R1~R5를 썼다. 두 이름공간은 별개이며 숫자를
섞지 않는다. 이 트랙은 `RC-R1 … RC-R6`으로 표기한다.

**Preregistration을 코드보다 먼저 작성해 커밋**(`c709eec`)했다. 이후 구현 중, box의 한 면이
삼각형 2개라서 G6의 최소 가시삼각형 3이 RC-R2 fit view 4개를 전부 거부한다는 사실을 발견해,
**실험 실행 전에** 날짜와 사유를 적은 증보 절을 추가하고 3→2로 내렸다(`4cab0f4`). 이 변경은 뷰를
배제하는 게 아니라 가장 구조가 적은 뷰를 포함시키므로 실패 게이트를 통과로 바꿀 수 없다. S3는
손대지 않았고, 축 정렬 box 뷰가 S3에서 실패할 것임을 그 문서에 미리 적었다(실제로 그렇게 됐다).

결과(8개 디렉터리, `results/renderer_characterization_2026-09-13/`):

- **RC-R1 `GEOMETRY_DEFECT`.** G1·G2·G5·G6 통과. 독립 CPU Möller–Trumbore 교차기와 비교해 두 mesh
  specimen 24개 뷰 전부에서 실루엣 불일치 **0픽셀**, 최대 range 차 1.4e-6 m. 해석적 구는 닫힌 형식
  대비 반지름 0.03 px, 깊이 2.4e-8 m. G3(1.038 px vs 1.0), G4(3.6~7.2 % vs 2 %),
  G7(2.1~3.2 % vs 2 %)은 다면체 specimen에서 미달. **임계값은 결과를 본 뒤 바꾸지 않았다.**
- **RC-R1 진단(게이트·판정 없음).** 미달 원인이 실루엣 양자화인지 묻고, 숫자를 보기 전에
  "초점거리 2배면 오차 절반"을 예측으로 적었다. 320×240의 최악 뷰 오차는 box 3.0 %,
  quadrotor 2.2 %, 해석적 구 0.14 %이고 640×480에서 1.0~1.2 %로 줄어 비율 1.84~3.01이다.
  교차 경로가 아니라 측정 해상도의 문제라는 읽기를 지지한다. RC-R1 수치는 그대로 둔다.
- **RC-R2 `AREA_MATCH_FAILED`.** fit view 4개에서 적합해 동결한 등방 스케일 0.845가 held-out 20개
  뷰에서 19.0 % 초과(허용 5 %). 재적합하지 않았다. box는 mesh보다 평균 면적 1.67배, 구는 1.53배.
- **RC-R3 `SHADING_GATE_FAILED`.** 한 방향만 보일 때 lambertian 음영은 공간 변화를 만들지 않는다.
  방위 0·180, 고도 0에서 quadrotor mesh는 가시삼각형 98·118개인데 가시법선 엔트로피는 정확히
  **0 bit**, 평균 |n·view| = 1.000, 실루엣 휘도 분산 정확히 0. **삼각형 수는 음영 구조의 지표가
  아니다.** 해석적 구는 삼각형이 없는데 32개 법선 bin 중 16개, 3.99 bit를 채운다.
- **RC-R4 `LIGHTING_CHARACTERIZED` / RC-R4M `MATERIAL_CHARACTERIZED`.** 41개 셀 전부에서 6개
  geometry 버퍼 해시와 실루엣 픽셀 수가 동일한 채 평균 휘도만 0.52·0.45 움직였다.
- **RC-R5 `DESCRIPTIVE_NO_VERDICT`.** 54/54 셀 측정, 자원 중단 규칙 미발동. 640×480·32장에서
  quadrotor G-buffer 14.3 ms, host copy 175 ms, lambertian 6.4 ms. 삼각형 129배 증가의 비용은
  12 %다. 해석적 arm은 CPU numpy 구현이라 933 ms이며, 이는 그 구현의 비용이지 해석적 교차 일반의
  비용이 아니다. **D6(1.5338배)·D7(+0.411 ms)과 비교하지 않는다.**
- **determinism `DETERMINISTIC`.** 독립 프로세스 2회 export에서 7개 배열 해시 전부 일치.

전체 스위트에서만 실패하고 단독으론 통과하는 신규 테스트 11개를 통해 **기존 테스트 하네스의 실제
결함 2건**을 찾아 고쳤다(`c707316`). (1) dynamic-mesh raycast 게이트가 teardown에서 실제 warp
패키지를 `sys.modules`에서 제거했다. warp 하위 모듈은 남으므로 이후의 `import warp`가 반쯤 만들어진
모듈을 다시 실행해 `warp.config`에서 죽는다. (2) fake-warp 소스 로더 테스트가 커널 모듈 캐시를
비우지 않아, 먼저 실행된 실제 렌더 테스트의 캐시를 검사하고 있었다. 캐시를 먼저 비우도록 고치고
mutation으로 단언이 살아 있음을 확인했다. **테스트를 삭제·skip·약화하지 않았다.**

그림 6종은 커밋된 `summary.json`에서만 읽어 그린다(`docs/assets/paper/renderer-characterization-2026-09-13/`,
SVG+PNG+벡터 PDF, 흰 배경·3색·그라디언트 없음, 새 파일명). 기존 해시 고정 그림·ZIP·archive는
건드리지 않았다.

검증: 최종 전체 회귀 **1,702개 실행 / 실패 0 / 오류 0 / 기존 skip 4**, 53.412초. 각 결과의
`source_manifest.json`에 기록된 파일별 sha256은 커밋된 파일과 **전부 일치**(불일치 0)한다.
RC 커밋 6개는 로컬에 있고 push하지 않았다.

## 2026-09-14 — RC 첫 계보 10커밋 보존·푸시, 후속 실험 사전등록

실제 HEAD `32ee105`, origin `879e57c`, clean main에서 RC의 10개 커밋을 확인했다.
전체 baseline **1,702 실행 / 실패 0 / 오류 0 / skip 4**, 57.44초. 8개 source manifest의 파일별
SHA가 현재 커밋된 소스와 모두 일치하고 receipt/summary 판정도 일치한다. 당시 dirty source에서
실행됐다는 기록은 보존했다. 원본 생성 SVG의 공백과 determinism README의 끝 빈 줄로 기존
`git diff --check origin/main..HEAD`에는 경고 1,314건이 있다. 역사 파일을 정리해 감추지 않았다.
사용자 지시대로 force/squash/rewrite 없이 **`879e57c..32ee105`를 origin/main에 푸시**했다.
위 이전 항목의 '6개 로컬'은 작성 시점 기록이며 현재는 10개가 공개됐다.

새 사전등록 `docs/preregistration_renderer_followup_2026-09-14.md`는 R5b→R1b→R2b→R3b의
지원 arm, 데이터 분리, 자원 중단, threshold와 문서 산출물을 새 측정 전에 고정한다.
Camera 기존 상한 때문에 reference는 2048×1536. MeshScene에 authored vertex/smooth normals가
없으므로 N1/N2는 UNSUPPORTED로 미리 정했다. 과거 기준·source·receipt는 수정하지 않는다.
단계별 코드와 결과는 별도 커밋하며, 정책/검출기와 인과 연결은 `NOT_TESTED`로 유지한다.

## 2026-09-14 — R5b 전송 하네스 구현 (실측 전)

새 `transfer_strategies.py`는 RSS reader의 context manager로 조기 return/예외에서도 파일을 닫는다.
기존 R5 소스·receipt는 변경하지 않는다. A0 개별 복사, A1 device-resident+scalar, A2 dtype별 pack,
A3 pinned nonblocking+완료 대기의 네 arm을 같은 렌더 출력에 적용한다. A1 전체 export 검증 비용과
A3 사전 할당 비용은 별도 기록한다. 2 fixtures×4 arms×3 processes, 20 warmup, staged/headline 각
100 sample. 전체 버퍼 해시와 반복 간 해시가 일치해야 비교하며 CUDA/G-buffer 코드는 바꾸지 않았다.
기존 R5 copy_once는 `cell.arrays` 안에서 shading도 실행하므로 그 175 ms를 순수 D2H라고 부르지
않는다. 새 stage 경계는 geometry/shading/transfer strategy/total로 분리한다.

신규 회귀 12개 통과: RSS 조기 return/예외/반복 실행, A0/A2 dtype·shape·byte 보존, A1 전체 host
복사 부재, A3 CPU 거부, 계약 drift 거부, 역사 R5 source SHA 불변. 아직 새 GPU 수치는 없다.

## 2026-09-14 — R5b 24셀 완료: 출력 보존, host strategy 비용 우세

`results/renderer_characterization_r5b_2026-09-14/`, source `dd0fd4f`. 2 fixtures × 4 arms ×
3 독립 프로세스, 각 staged/headline 100회. 7개 버퍼의 arm 간·repeat 간·첫/마지막 SHA 전부 일치,
receipt와 historical Git blob 검증 통과. 판정 `TRANSFER_CHARACTERIZED`.

640×480×32, 3 repeat 평균 (ms; staged 성분과 별도 headline 전체 시간):

| Arm | Geometry | Shading | Host strategy | Headline total |
| --- | ---: | ---: | ---: | ---: |
| A0 개별 owned copy | 16.879 | 7.043 | 178.620 | 205.215 |
| A1 device/scalar | 15.559 | 6.922 | 2.042 | 24.348 |
| A2 dtype grouped | 15.422 | 6.917 | 109.554 | 131.582 |
| A3 pinned + completion wait | 15.293 | 6.912 | 17.362 | 39.592 |

A0 staged host 비율은 88.02/88.08/88.46%, 사전등록된 >50% 조건을 모두 충족한다.
이는 allocation/CPU copy를 포함한 host strategy 병목이지 순수 PCIe 대역폭 측정은 아니다.
A3는 full-buffer 출력을 보존하지만 소비 후 버퍼가 재사용되며 compute/DMA overlap은 없다.
A1은 scalar만 host에 보내므로 full-export 속도와 동등한 작업이라고 비교하지 않는다.
R5 역사 warning과 기존 negative 판정은 보존. 다음은 고정된 R1b 해상도 수렴 측정이다.

## 2026-09-14 — R1b/R2b/R3b 계산 도구 구현 (실측 전)

새 `tools/measure_renderer_contract.py`: 288개 단일-view 해상도 비교, calibration 6개만으로
anisotropic box fitting 후 fit.json SHA 고정·held-out 24개 채점, authored normal이 없는
N1/N2 미지원 표시와 N0 normal entropy/광도 분포 측정. 기존 renderer/exporter 소스는 그대로다.
source manifest는 실제 새 실행 파일을 포함하며 R5b의 과거 manifest는 수정하지 않는다.
새 단위 테스트 18개: inclusive extent, clipping/최소픽셀 거부, 해상도 정규화, centroid 0 안전성,
고정 gate, fit/validation 분리, 폐형식 면적·synthetic scale 회복, 비유한 값 거부, normal 출처 계약.
R1b→R2b→R3b는 별도 프로세스·결과·커밋으로 진행하며, 결과에 따라 threshold를 바꾸지 않는다.

## 2026-09-14 — R1b 완료: 1280×960이 등록된 측정 해상도 조건 충족

`results/renderer_characterization_r1b_2026-09-14/`, source `901d4d8`. 3 specimens×24 views×
4 resolutions = 288행, 거부 0. 2048×1536 sampled reference 대비 모든 72개 specimen-view의
최악 상대 오차(%):

| Resolution | Width | Height | Area | Centroid / equivalent diameter | Depth |
| --- | ---: | ---: | ---: | ---: | ---: |
| 320×240 | 5.391 | 2.476 | 7.021 | 1.267 | 0.195 |
| 640×480 | 2.609 | 1.000 | 3.119 | 0.707 | 0.074 |
| 1280×960 | 1.217 | 0.483 | 1.143 | 0.299 | 0.056 |

판정 `MEASUREMENT_RESOLUTION_QUALIFIED`, 최소 추천 1280×960. 이는 이 거리 2 m의 고정 view
grid에서 측정한 finite-resolution discrepancy이며 보편적 오차 상한이나 정확한 기하 GT가 아니다.
RC-R1의 GEOMETRY_DEFECT는 유지한다. 다음 R2b는 원래 고정한 1280×960에서 한 번 fitting한다.

## 2026-09-14 — R2b 완료: anisotropic 대조군도 등록 gate 실패

`results/renderer_characterization_r2b_2026-09-14/`, source `be631bf`. 6 calibration view로 7회
함수 평가 뒤 scale `[0.7844494024, 0.8725480318, 0.6582063554]`를 동결했다. fit.json SHA를
held-out 렌더 전에 저장했고 끝까지 동일하다. 24개 held-out view 재적합은 없었다.

| Phase / control | Median ARE % | P90 % | Worst % |
| --- | ---: | ---: | ---: |
| Fit / historical C0 | 22.772 | 25.268 | 25.978 |
| Fit / C1 anisotropic | 7.317 | 11.429 | 11.774 |
| Held-out / historical C0 | 23.525 | 32.211 | 34.301 |
| Held-out / C1 anisotropic | 8.132 | 11.051 | 11.544 |

C1은 C0보다 오차가 작지만 median≤5%, P90≤10%를 충족하지 못하므로 `AREA_CONTROL_FAILED`.
1280×960은 R1b의 측정 지원 조건을 충족한다. 기존 RC-R2 실패를 바꾸거나 이 대조군을
area-matched라고 채택하지 않는다. 다음 normal 연구는 사전등록대로 기술적 분포 측정만 한다.

## 2026-09-14 — R3b 72 view 완료: normal/광도 분포 기록, smoothing arm 미지원

`results/renderer_characterization_r3b_2026-09-14/`, source `a19d9fe`. 3 specimens×24 views,
640×480. shading 전후 geometry hash 불일치 0. `NORMAL_FIELD_CHARACTERIZED`는 완료 상태이며
효과 gate의 PASS가 아니다. N1/N2는 source/loader에 authored normal contract가 없어 UNSUPPORTED.

| Specimen | Entropy median (bits) | Occupied bins min–max | Luminance variance median | Pearson r |
| --- | ---: | ---: | ---: | ---: |
| Analytic sphere | 3.99149 | 16–16 | 0.0109250 | −0.80985 |
| Box | 0.89306 | 1–3 | 0.0071478 | +0.57161 |
| Quadrotor mesh | 1.25934 | 1–14 | 0.0053678 | +0.59242 |

Sphere 광도 variance의 전체 범위는 약 1.64e-9뿐이다. 등록된 계산은 r을 반환하지만 이 사실상
일정한 구에서의 상관계수를 물리적 효과로 해석하지 않는다. mesh의 entropy 중앙값은 box보다
높아도 광도 variance 중앙값은 낮다. triangle 수→음영 다양성이라는 보편 법칙을 도출하지 않는다.
R4/R4M grid 재실행 0, 기존 SHADING_GATE_FAILED 유지, D8b 원인 기여 NOT_TESTED.

문서 경계 검사에서 기존 characterization exporter의 설명이 face ID까지 'never shading inputs'라고
적은 것을 찾았다. 실제 shader는 face ID로 material table을 조회하며 instance ID는 읽지 않는다.
기존 source/receipt는 보존하고 새 v1 계약 및 테스트에서 정확히 구분한다.

## 2026-09-14 — RC 후속 4종(R5b/R1b/R2b/R3b)과 Renderer Contract v1

첫 RC 계보 10개 커밋을 `32ee105`로 push해 별도 역사로 고정한 뒤, **실패한 RC 판정을 재해석하지
않고 실패 이유가 드러난 부분만 새 계보에서 다루는** 후속 연구를 진행했다. 사전등록을 구현보다 먼저
커밋(`3e6d074`)했고, RC-R1 `GEOMETRY_DEFECT`·RC-R2 `AREA_MATCH_FAILED`·RC-R3
`SHADING_GATE_FAILED`와 R5의 알려진 ResourceWarning은 **원본 그대로 보존**한다.

- **R5b `TRANSFER_CHARACTERIZED`** (`dd0fd4f`→`ad414f6`). 같은 mesh·appearance·view로 전송 전략
  4종(A0 개별 전체 복사 / A1 device 상주+스칼라 / A2 dtype 묶음 / A3 pinned 비동기+완료 대기)을
  2 fixture × 3 프로세스 반복으로 측정. 640×480×32에서 A0 205.2 ms(host 178.6 ms), A1 24.3,
  A2 131.6, A3 39.6 ms이고 A0의 host 단계는 staged total의 88.02/88.08/88.46 %다. **7개 출력 해시가
  arm·반복 전부에서 동일**하므로 비용 비교이지 출력 변화가 아니다. 기존 R5의 host_copy에는 shading과
  NumPy 복사가 섞여 있어 새 전송 단계 수치와 동일시하지 않는다. A1은 전체 export가 아니므로 그
  처리량을 dataset export 속도로 광고하지 않는다.
- **R1b `MEASUREMENT_RESOLUTION_QUALIFIED`** (`901d4d8`→`be631bf`). 3 specimen × 24 view ×
  4 해상도 = 288행 전부 측정(거부 0). 카메라 계약의 축당 2048 픽셀 한계 때문에 기준은 2048×1536
  **샘플링**이며 GT가 아니다. 등록 허용치(폭·높이·면적 2 %, centroid·depth 1 %)를 모든 뷰에서
  만족하는 최소 해상도는 **1280×960**(최악 1.217/0.483/1.143/0.299/0.056 %)이다. 이는 유한 해상도
  불일치의 측정치이지 절대 정확도 증명이 아니며, RC-R1 판정을 수정하지 않는다.
- **R2b `AREA_CONTROL_FAILED`** (`be631bf`→`a19d9fe`). 6개 보정 뷰에서 3축 스케일을 log-면적
  최소제곱으로 적합하고 `fit.json`과 SHA를 **렌더 전에 동결**한 뒤 disjoint 24개 held-out 뷰를
  측정했다. C1은 held-out median 8.132 %, P90 11.051 %, worst 11.544 %로 등록 게이트 5/10/20 %의
  median·P90을 넘겼다. 역사적 등방 C0(23.525/32.211/34.301 %)보다 낫지만 **채택하지 않는다.**
  재적합·임계값 변경·초기값 교체는 없었다.
- **R3b `NORMAL_FIELD_CHARACTERIZED`** (`a19d9fe`→`62865ac`). MeshScene과 로더 계약에 authored
  vertex normal이나 smoothing group이 없어 **N1·N2는 UNSUPPORTED**로 기록했다(0 효과 arm으로
  위장하지 않음). 640×480 24뷰에서 sphere/box/mesh의 median entropy 3.99149/0.89306/1.25934,
  median 휘도 분산 0.0109250/0.0071478/0.0053678이다. mesh는 entropy가 더 높은데 분산은 더 낮다 —
  **entropy만으로도, 삼각형 수만으로도 음영 법칙이 서지 않는다.** 구의 분산은 24뷰에서 1.64e-9만
  변하므로 그 Pearson r(−0.810)은 물리적 추세가 아니라 수치 잔차이며, 그렇게 기록했다.

**Renderer Contract v1**(`9b8ab6d`)을 `docs/renderer_contract_v1_2026-09-14.md`,
`docs/renderer_measurement_contract_v1.md`, 기계가독 `docs/renderer_buffer_contract_v1.json`으로
발행했다. 버퍼 7종의 의미·miss 값·좌표 규약, 지원되는 normal, 측정 해상도와 양자화 하한, compute와
host 전송의 분리를 기록한다. **blanket PASS가 아니다**: 채택된 area control이 없고 N1/N2는
UNSUPPORTED이며 과거 부정 판정은 유효하다. 과거 문구 오류도 정정했다 — `instance_id`는 shading에
들어가지 않지만 **`face_id`는 material 테이블을 인덱싱한다**. 원본 소스 문자열은 재현을 위해 보존하고
새 테스트로 두 경계를 각각 증명한다.

논문형 그림 5종(`docs/assets/paper/renderer-contract-v1-2026-09-14/`, SVG+PNG+벡터 PDF, 흰 배경·3색)
과 그림 중심 페이지 `docs/status/renderer-contract-v1.html`를 새로 만들고, manifest가 결과 요약
해시·생성기·산출물 해시를 고정한다. 기존 해시 고정 그림·ZIP·archive는 수정하지 않았다. 메인 페이지
evidence 절의 기존 source-note 줄에 링크 한 줄만 추가했다(`6bc6f8f`).

검증: 전체 회귀 **1,751개 실행 / 실패 0 / 오류 0 / 기존 skip 4**, 57.7초(직전 baseline 1,702개).
독립 재계산 테스트가 R1b 288행, R2b fit/held-out 통계, R3b entropy·상관계수, R5b 타이밍 요약과
12,000개 원시 샘플, 모든 receipt·git blob·사전등록 조상 관계, 첫 RC 계보의 바이트 보존을 다시
확인한다. manifest 해시 훼손과 페이지의 부정 판정 약화는 mutation으로 실패함을 확인했다.
D8b와의 인과는 모든 산출물에서 `NOT_TESTED`로 유지한다.

## 2026-09-14 (2) — 렌더러 v1 동결, 과제 수준 진단(TD-T1/TD-T2) 계측

렌더러 특성화 트랙을 **v1에서 동결**했다. 기계가독 기록은 `docs/renderer_track_status_v1.json`,
사람용 문서는 `docs/renderer_track_v1_freeze_2026-09-14.md`다. 종합 상태는
`RENDERER_CONTRACT_V1_COMPLETE`지만 **blanket PASS가 아니다**: area control은 두 대조군이 모두
held-out에서 실패해 `NOT_ADOPTED`, normal은 asset이 face normal만 제공하므로 `N0_ONLY`이며,
RC-R1/R2/R3의 부정 판정은 그대로 유효하다. 각 행에 근거 경로와 경계를 붙였다. 실패한 게이트를
계속 고치는 R2c/R3c는 하지 않으며, v2는 별개 질문이 생길 때만 새 사전등록으로 연다.

사이트는 요청대로 Appearance/Rendering 절에 **표 1개 + 그림 1개**만 넣고 상세는 renderer-contract-v1
페이지로 링크했다. 표는 번호를 붙이지 않았다 — 기존 Table 1–3 참조가 공개 문서에 있어서 재번호는
그 참조를 깨뜨린다. 그림 추가로 overview 테스트의 figure/이미지 고정값 2개를 함께 옮겼다.

**로드맵 경계 변경을 명시적으로 기록했다.** 마스터 플랜은 P2(search/reacquisition)와 T0/T1(terminal
forensics·strict-contact instrumentation)을 `BLOCKED_BY_POLICY`로 두고 "evaluation-only labels do not
remove that intended operational role"라고 적고 있었다. 소유자가 2026-09-14에 이 경계를 바꿨으므로,
**기존 문장을 수정하지 않고 그대로 둔 채** 변경 절을 앞에 추가했다. 허용된 것은 기존 체크포인트
실행의 계측뿐이고, 정책·보상·검출기·필터·컨트롤러·종료 변경과 재학습·탐색 휴리스틱·터미널 컨트롤러는
여전히 막혀 있다. 이름 충돌을 피해 새 작업은 `TD-T1`/`TD-T2`로 쓴다.

사전등록 2건을 구현 전에 작성했다(`docs/preregistration_task_diagnostics_t1_2026-09-14.md`,
`..._t2_...`). T1은 8개 분석 라벨과 손실 구간 경계 10스텝(1.0 s), 에피소드별 기록 필드, Q1–Q6,
밀도축 70/115/160/205를 고정한다. T2는 **`success_radius = 0.5 m`를 건드리지 않고** 평가 전용 지표
(minimum_center/surface_distance, closest approach 상대속도, time_inside_1m/0p5m)를 옆에 추가하고,
10개 실패 분류를 **우선순위 순서까지** 고정하며 `UNKNOWN`을 허용한다. 모든 임계값(창 20스텝,
근접 1.0 m, 빠른 반경속도 1.5 m/s, 느린 접근 0.3 m/s, governor 50 %, 명령오차 0.5 m/s)이 사전등록에 있다.

구현: `navrl_episode_forensics.py`(라벨 상태기계·분류기는 순수 함수), `navrl_trajectory_digest.py`,
그리고 navrl_task.py의 **가드된 읽기 전용 훅 4개**(관측 진단 캐시, capture 스윕 거리, per-step 기록,
에피소드 종료). 기본 off이고 체크포인트 평가 밖에서는 거부한다. 라벨은 관측·보상·종료에 들어가지
않으며 이를 소스 수준 테스트가 강제한다.

**행동 불변성은 주장하지 않고 측정했다**(`results/task_diagnostics_invariance_2026-09-14/`).
같은 감사된 평가 환경에서 3회 실행(off/off/on, 70 bars, seed 593, 128 에피소드, deterministic)의
궤적 digest가 모두 `b9cc980d…`로 동일하다. off/off 비교로 하네스 자체의 재현성을 먼저 세우고,
그 위에서 off/on 불변성을 주장한다. digest는 세 arm 모두에서 켜져 상쇄된다. 판정
`TRAJECTORY_INVARIANT`.

도중 두 가지 실제 함정을 만났고 기록해 둔다. (1) 러너의 `quiet_rl_io` stdout 필터는 허용 목록에 없는
출력을 삼키므로 digest는 파일로 읽어야 한다. (2) 평가기는 자기 디렉터리에서 실행되므로 상대 출력
경로는 결과 디렉터리가 아니라 런처 옆에 쓰인다 — 런처가 경로를 절대화한다. 또 예전 실험의 공유
소스 번들을 재사용하면 평가기가 **정당하게** 거부한다(그 사이 트리가 움직였으므로).

`on` arm의 forensics 산출은 밀도 1개·seed 1개의 smoke 표본이며 그렇게 라벨링했다. **TD-T1 결과가
아니다.** 사전등록된 T1/T2는 밀도축 전체와 기존 held-out 프로토콜이 필요하고 아직 실행하지 않았다.

검증: 전체 회귀 **1,784개 실행 / 실패 0 / 오류 0 / 기존 skip 4**(직전 1,751). 정책·보상·검출기·
연관·필터·컨트롤러·종료와 기존 결과는 변경하지 않았다. D8b와의 인과는 계속 `NOT_TESTED`다.

## 2026-09-14 (3) — 정책 비실행 범위의 기록 무결성·CPU 계측 검사

사용자는 12셀 평가 대신 **정책 실행과 분리된 로그 스키마·해시·중복·누락 검사, 합성 데이터 계측,
공개/renderer/metadata 회귀 검사** 범위에 동의했다. 이번에는 TD full sweep, acquisition/terminal
성능 분석·분류, 모델/컨트롤러/계측 hook 수정이 없다. 위 TD 계측 상태나 원래 trajectory verdict를
이 검사로 다시 쓰지 않는다. 시작 HEAD/origin `7451577`, clean. 커밋·푸시는 하지 않았다.

새 stdlib 도구 `tools/check_record_integrity.py`는 generic JSON record envelope만 검사한다.
SHA와 strict JSON(중복 key·NaN/Infinity·비유한 숫자), 필수 key·null/type·SHA 형식, 복합 ID 중복,
context 일치, row count를 검사하며 값이나 operational metric은 출력하지 않는다. 오류 행은 보존,
output 덮어쓰기 거부. 감사 계약 `docs/record_envelope_audit_2026-09-14.json`은 기존 파일을 열람한
뒤 작성한 소프트웨어 검사 계약이지 prospective experiment preregistration이 아니다.

**발견:** `results/task_diagnostics_invariance_2026-09-14/on_episode_forensics.json` 128행의
`seed`·`density_bars`가 전부 null이고 `checkpoint_sha256`은 해시가 아닌 파일 경로다. context도
같다. 선언한 metadata 계약에는 `INVALID_FOR_DECLARED_CONTRACT` (null 258건, SHA 형식 129건,
context 포함). 파일 SHA `1475b0c226e9…78870a`는 원래 Git blob과 일치하고, 중복 ID 0·비유한 값 0·
필수 key 자체 누락 0이다. 원본·checkpoint를 수정/열람하거나 주변 receipt로 값을 추정하지 않았다.
이 판정은 파일 byte 손상이나 기존 invariance smoke의 VOID 판정이 아니다. 원본 조회 검사 7.35 ms.

새 `benchmark_record_integrity.py`는 generic 5필드 합성 row 128/10,000/100,000개에만 실행했다.
총 21.999초; 직렬화+hash+parse+validation 평균 0.593/45.402/468.670 ms, P95
0.602/45.914/472.571 ms. 3 timing batches×5 samples, 총 225 raw sample의 요약 독립 재계산 일치.
실기/시뮬레이터 계측 overhead나 12셀 소요시간으로 환산하지 않는다. 디스크 fsync·GPU도 미측정.

검증 harness의 실패 2건도 보존했다. 첫 시도는 aerialgym에 jsonschema가 없어 문서 검사 실패;
기존 별도 docs 환경(jsonschema 3.2.0, cffconvert 2.0.0, PyYAML 6.0.2, pip check PASS)을 사용해
해소했다. **패키지 설치/환경 변경 0**. 두 번째는 내가 cffconvert를 `python -m`으로 호출했는데
그 패키지에는 __main__이 없었다. 설치된 CLI entrypoint 호출로 수정했다. 첫/둘째 run의 logs,
summary, runner source snapshot은 새 결과 디렉터리에 그대로 남겼다.

최종 **선택된 회귀 358개 PASS / 실패·오류·skip 0**, 문서/CFF/Node 검사도 PASS, 14.311초.
이 중 신규 generic 테스트 27개. 기존 test 수정/삭제/skip/약화 0. 이는 public/독립 renderer/
metadata allowlist이고, **기존 1,784개 전체 스위트는 NOT_RUN**이다. CUDA_VISIBLE_DEVICES 빈 값,
OMP/MKL threads 2. task/policy suites는 선택하지 않았다.

결과·명령·범위·재현 소스 hash 및 시간 기록:
`results/record_integrity_review_2026-09-14/README.md`, `summary.json`, `receipt.json`.
기존 renderer 및 task code/result는 그대로다. 알려진 결함은 metadata 완전성 문제로 남기며,
이를 근거로 성능 병목이나 다음 시스템 개선을 선택하지 않았다.

## 2026-09-14 (3) — Record Envelope v2: 미래 producer의 provenance 계약

record-integrity 감사 결과에 대한 대응을 **기록 수정이 아니라 producer 수정**으로 했다. 128행 smoke
artifact `on_episode_forensics.json`은 그대로 두고 두 판정을 모두 유지한다: byte integrity `MATCH`
(`1475b0c2…78870a`), metadata contract `INVALID_FOR_DECLARED_CONTRACT`. 주변 receipt나 런처에서
seed/density/hash를 **추론해 채우지 않는다** — 추론한 값은 기록된 값이 아니다.

**Record Envelope v2**(`docs/record_envelope_v2.json`, `tools/record_envelope_v2.py`):

- identity와 location을 분리한다. `checkpoint_path`는 사람이 파일을 찾는 정보이고
  `checkpoint_sha256`은 바이트에서 계산한 정체성이다. config도 같은 방식으로 분리. digest 필드에
  경로·파일명·심볼릭 이름이 오면 오류이고, 63/65자 해시도 오류다.
- `seed`, `density_bars`, `checkpoint_sha256`, `source_git_commit`은 **null 불가**. 얻을 수 없으면
  artifact가 생기기 전에 fail closed.
- `source_dirty`는 `git status`로 관측한다. clean이라고 가정하지 않는다.
- `run_id`는 UUIDv4이며 결과 의미를 담지 않는다.
- 행이 context 식별자를 반복하면 반드시 일치해야 하고 아니면 `CONTEXT_RECORD_MISMATCH`로 거부한다.
  v2는 context를 단일 소스로 쓰지만, 행 식별자를 읽는 기존 v1 소비자가 있어 **마이그레이션이 아니라
  별도 형식**으로 두었다.
- preflight가 생성 전을, postflight가 발행 전을 막는다. `publish()`는 postflight 통과 시에만 receipt를
  쓰고, 실패하면 원시 artifact를 남긴 채 failure 기록만 남긴다.

`tools/check_record_integrity.py`는 v1 historical audit과 v2 producer validation을 **둘 다** 지원하며
두 모드를 CLI에서 상호 배타로 강제한다. 역사적 artifact가 새 schema 덕분에 갑자기 PASS가 되는 일은
없고, 그 사실을 회귀 테스트가 고정한다.

상태 용어는 좁게 유지한다: `producer_unit_validation = PASS`,
`live_generation_validation = NOT_RUN`(`docs/record_envelope_v2_status.json`). 이 producer로 만든
런타임 artifact는 아직 없으므로 합성 파일 단위 테스트 통과는 `METADATA_FIXED`가 아니다. 상태 승격,
역사적 artifact를 repaired로 표시, 판정 완화 — 세 가지 모두 mutation으로 테스트가 실패함을 확인했다.

사이트에는 evidence source-note 줄에 한 문장만 추가하고 상세는 감사 문서로 링크했다.

검증: 전체 저장소 회귀 **1,852개 실행 / 실패 0 / 오류 0 / 기존 skip 4**, 65.2초(v2 테스트 41개 포함).
정책 실행·12셀 평가·과제 결과 분석·학습·컨트롤러/보상 변경은 하지 않았다.

## 2026-09-14 (4) — Envelope v2 live 시도, result manifest, evidence index, 공개 정리

**Phase 1 — Envelope v2 live-generation은 `NOT_APPLICABLE`이다.** generic renderer dataset exporter로
실제 시도했고, 15개 필수 필드 중 5개(`density_bars`, `checkpoint_path/sha256`, `config_path/sha256`)가
task-independent producer에 **정직한 출처가 없다**. producer는 세 번 모두 서로 다른 코드로 거부했다
(`INVALID_DENSITY_BARS`, `MISSING_CHECKPOINT_PATH`, `MISSING_CONFIG_PATH`). `density_bars = 0`을 넣거나
URDF를 checkpoint로 가리키거나 exporter 소스를 "config"로 해싱했다면 초록색 결과와 **거짓 기록**이
나왔을 것이다. 이것을 schema-design limitation으로 기록하고 **v2를 고치지 않았다** — task 섹션을
optional로 만드는 v2.1은 검증 부수효과가 아니라 별도 결정이다. 상태 테스트는 이제 네 가지 선언값을
허용하되 `PASS`는 실제 live receipt 파일을 가리켜야만 성립한다. 근거는
`results/record_envelope_v2_live_2026-09-14/`.

**Phase 2 — Experiment Manifest v1**(`tools/build_result_manifest.py` → `results/MANIFEST.json`).
201개 결과를 identity·provenance·status 문자열·링크·해시로만 색인한다. capture rate, 개선폭, 실패
원인 같은 **연구 수치는 추출하지 않는다** — 해석하는 manifest는 결과가 서술되는 두 번째 미검토
장소가 되고 둘은 어긋난다. 176개는 현재 규약 이전이라 `legacy_exception`으로 두고 누락 파일을
결함이 아니라 이력으로 기록한다. track 디렉터리는 container로 인식해 하위 실험을 색인한다.
source-manifest drift는 missing file과 분리해 보고한다(결과는 실행 당시 소스를 고정하므로 이후 커밋의
변경은 손상이 아니라 이력이다). 실제 drift 1건이 그 경우였다.

**Phase 3/6 — evidence index와 reproduction entry point.** `docs/RESEARCH_EVIDENCE_INDEX.md`는 7개 축
각각에 question/method/최대로 말할 수 있는 것/status/경로/한계를 적는다. bounded claim을 그대로
운반한다: P2·D1 FAIL과 P3 BLOCKED, P10 INCONCLUSIVE(적응 이득 미확립), S4 일반화 경고, E3-P
ATTITUDE_NOT_RELIABLE, D8b `MATERIAL_LOSS` −48.967 pp, renderer `causality_vs_d8b = NOT_TESTED`.
`docs/REPRODUCIBILITY.md`는 GPU 없이 되는 것/필요한 것/재배포 불가 데이터를 먼저 말한다.

**Phase 4 — paper page editorial pass.** 8절의 D8→D9 로드맵 스트립(실험 연대기)을 **덜어내고**
Reproducibility 절로 교체해 재현 진입점·evidence index·manifest로 보낸다. 연대기는 VERIFICATION·
WORKLOG·날짜별 결과 페이지에 그대로 있다. 고정된 주장 문자열은 모두 살아 있다.

**Phase 5 — release audit**(`docs/public_release_audit_2026-09-14.md`). 추적 바이너리 인벤토리:
checkpoint 18개(49.5 MiB), PNG 64개, 아카이브 4개, npz 10개, JPEG 13개. **blocker 2건**은 모두
CC BY-NC-SA 4.0 ETH ds5 파생물(JPEG 13개 + review ZIP)이며 **삭제·재라이선스하지 않고 보고만** 했다 —
삭제는 커밋된 결과가 참조하는 증거를 파괴하고, 재라이선스는 이 저장소의 권한이 아니다.
`NEEDS_CONFIRMATION` 4건(NavRL 복사 인벤토리, fork 기여자 저작권, Det-Fly 데이터셋 약관, NPS-Drones
파생물)은 추론으로 닫지 않았다.

**Phase 7 — 종료 상태**(`docs/repository_status_2026-09-14.json`): Envelope v2 COMPLETE(live
NOT_APPLICABLE), Manifest v1 COMPLETE, Evidence Index COMPLETE, Renderer Contract v1 FROZEN,
paper page REVIEWED, release audit COMPLETE_WITH_BLOCKERS. 제출 준비는 저장소 정리에 대한 것이지
연구 결과가 충분하다는 주장이 아니다.

검증: 전체 회귀 **1,869개 실행 / 실패 0 / 오류 0 / 기존 skip 4**, 63.9초(직전 1,852). 역사적 128행
artifact는 `1475b0c2…78870a` 그대로이고 판정 두 가지도 그대로다. 정책 실행·평가·학습은 없었다.

## 2026-09-14 — ETH ds5 current-tree 비배포 계약과 제거 전 인벤토리

사용자의 명시적 제거·커밋·normal push 승인에 따라 release engineering만 수행한다.
시작 시 fetch 후 HEAD=origin/main=`f7496004a1027ecf21b666d6da2d040adb16dec3`, clean.
제거 전 JPEG 13개와 ZIP 1개(합계 3,321,884 bytes)의 경로·SHA·마지막 커밋·참조·ZIP 멤버를
`docs/eth_ds5_public_release_inventory_2026-09-14.json`에 고정했다. ETH 비이미지 파일 46개를
핀하며 수치·receipt·CSV·과거 소스는 바이트 보존한다. 유일한 editorial 예외는 handoff의
깨질 이미지 링크 두 개와 availability 설명이다. 외부 데이터 계약·로컬 파일 검사·좁은 ignore를
추가했다. 기존 검수팩의 완전한 중심 좌표가 이미 유실됐다는 재현 제한은 유지한다.
아직 최종 회귀/제거 후 감사가 끝난 상태는 아니며, 후속 항목에서 실제 결과를 기록한다.
과거 Git blob은 삭제하지 않으며 과학적 재계산·GPU 평가·학습은 실행하지 않는다.

### ETH current-tree 제거와 외부 참조 계약 검증

`ec15d53`으로 제거 전 계약·inventory를 기록한 뒤 `79209d8`에서 정확한 14개 자산만 제거했다.
총 3,321,884 bytes이며 역사적 커밋에서 복구 가능하다. 제거 후 audit은 current-tree RESOLVED,
historical risk OPEN, 예상하지 않은 ETH evidence 변경 0개다. 46개 비이미지 핀 중 45개는
바이트 동일하고 handoff 하나만 가용성/링크를 교정했다. 남은 ZIP 3개 71멤버에 제거 이미지의
동일 바이트 사본이 없으며 E3 도표 2개는 실제로 열어 사진이 아닌 도식임을 확인했다.
기존 ZIP 직접 열기 테스트는 skip하지 않고 보존된 원 멤버 SHA/notice와 비배포 계약 검증으로
전환했다. 별도 synthetic ZIP 바이트 보존 테스트도 유지한다. 새 regression 13개 PASS;
public docs/schema PASS. Manifest는 정확한 path+SHA에만 external exception을 적용하며,
임의 missing/hash mismatch는 여전히 보고한다. 전체 회귀와 최종 push는 다음 단계다.

### ETH release 최종 회귀와 배포 판정

코드 완료 `d6bccb4`에서 canonical aerialgym Python 3.8 / CUDA_VISIBLE_DEVICES=0으로 전체
unittest 회귀 **1,882 run / 1,878 pass / 4 기존 skip / fail 0 / error 0**, **66.638 s**.
pytest는 해당 환경에 설치되어 있지 않아 설치·환경 변경 없이 저장소의 기존 unittest runner를
사용했다. pytest를 실행했다고 보고하지 않는다. 사이트 JS 검사 5종(실제 headless WebGL 포함),
public docs/schema, CFF 검사 PASS. 최종 문서 수정 뒤 docs/schema와 외부 데이터 13개 regression을
다시 확인했다. 로그와 파일 SHA receipt는 `docs/release_validation_2026-09-14/`에 보존한다.
394개 tracked 문서의 제거 대상 활성 링크 0개. 과거 단순 path/hash는 의도적으로 남긴다.

현재 트리의 ETH image/ZIP blocker는 **RESOLVED**, 14개 historical blob reachable이므로
**HISTORICAL_REDISTRIBUTION_RISK=OPEN**. NavRL copying·fork ownership·Det-Fly data terms·NPS
파생물의 네 확인 사항은 검색만으로 닫지 않았다. 과거 18 weights 모두 자체 학습이라는 감사
서술도 새 release status에서 7 project / 11 inherited로 정정했다. 과학 결과는 재계산·삭제하지
않았다. root LICENSE와 역사적 receipt/summary는 보존됐다. 새 release status와 체크리스트는
현재 availability만 표현하며 이전 audit은 당시 기록으로 유지한다.

다음 선택은 필요할 경우 **별도 clean public-release repository**를 명시적으로 승인받아 만드는
것이다. 이번에는 history rewrite/force push/새 repo 생성 없이 normal fast-forward push만 한다.

## 2026-09-14 (5) — clean public-release candidate (로컬 완성, 공개 없음)

기존 MOTAR history는 **전혀 변경하지 않았다**(rewrite·filter·force 없음). 대신 현재 commit의 내용만
담은 별도 스냅샷을 로컬에 만들었다: `../MOTAR-public-release-candidate/`.

**빌더**(`tools/build_public_release_candidate.py`)는 `git archive`로 내보내 `.git`을 상속하지 않고,
저장소 내부 절대 symlink 272개를 상대 경로로 바꾸고, 문서화된 제외 규칙을 적용한 뒤 **스스로를
반증하려 시도한다**: 모든 정규 파일과 **모든 아카이브 멤버**를 denylist 해시와 대조한다. ZIP 안에 숨은
이미지도 재배포이기 때문이다. denylist는 79209d8에서 제거된 ETH ds5 파생물 14개의 내용 해시
(`docs/public_release_denylist.json`)다.

**결과: `ETH_DENYLIST_MATCHES = 0`** (파일 5,310개·아카이브 멤버 71개 대조). 해시/파일명이 receipt
안에 **문자열로** 남아 있는 것은 provenance라서 유지한다 — 이건 바이트가 아니다.

정책은 `docs/public_release_file_policy.md`에 적었다. 제외는 (1) ETH 파생물 14개, (2) `.git`,
(3) 캐시, (4) **source commit에서 이미 깨져 있던** symlink 3개뿐이다.

빌드가 드러낸 **기존 저장소의 세 가지 비자립성**:
1. 일부 증거 테스트가 연구 history의 특정 commit을 검증한다 — 스냅샷에는 그 commit이 없다.
2. 일부는 `.gitignore`가 "immutable local receipts with raw traces"로 **의도적으로 제외**한 번들
   (`..._recovery_v2_gate_lower1p25_seed827` 57 MB 등)을 직접 읽는다. `check_research_authority.py`가
   그 안의 `summary.json`을 frozen evidence로 요구하므로 **어떤 clone에서도 실패**한다.
3. 일부는 추적되지 않은 학습 체크포인트/receipt를 요구한다.
셋 다 내 빌드가 만든 문제가 아니라 측정해서 드러난 기존 속성이다. 해당 검사들은 이제 stack trace 대신
**사유를 명시하고 skip**한다(`tests/history_helpers.py`). 연구 저장소에서는 가드가 무력해 그대로 실행된다.
스냅샷 판별은 SHA 목록이 아니라 "commit 1개·조상 없음"이라는 일반 규칙을 쓴다.

manifest 빌더도 고쳤다: 추적되지 않은 결과 디렉터리 3개를 `untracked_results`로 드러내고, git이 없는
스냅샷에서는 legacy 분류를 "모른다"고 하거나 연구 manifest에서 **상속**하며 그 manifest 해시를 기록한다.
릴리스 색인은 `results/RELEASE_MANIFEST.json`(198개)로 연구 `MANIFEST.json`(201개)과 **덮어쓰지 않고**
분리했다.

검증(후보 안에서): 전체 스위트 **1,884개 / 실패 0 / skip 29**(가드된 history·local evidence),
공개 문서 PASS, CITATION.cff 파싱 OK, 절대 경로는 공개 재현 경로 13개 파일에서 **0건**, 시크릿 0건.
별도 임시 디렉터리로 **clean clone**해서 다시 돌린 결과도 동일하게 통과했고 진입 문서의 깨진 링크는 0이다.

후보 저장소는 로컬에서만 `git init` + 첫 commit까지 했다(`Initial public release snapshot from MOTAR
research commit …`). **remote 생성·push·기존 MOTAR visibility 변경은 하지 않았다.**

## 2026-09-15 — Pages 랜딩의 저장소 루트 링크 404

공개 사이트 `https://joshualikaist.github.io/MOTAR/status/`는 `/docs`만 배포한다.
`docs/status/index.html`의 `../../CITATION.cff` 등은 Pages 루트를 벗어나
`https://joshualikaist.github.io/CITATION.cff`로 해석되어 404였다. Code 링크
`github.com/joshualikaist/MOTAR`도 비공개 저장소라 로그아웃 방문자는 404였다.

랜딩 페이지의 저장소 루트·results 링크를 공개 스냅샷
`https://github.com/joshualikaist/MOTAR-public/blob/main/…`으로 바꿨다.
해시 고정된 `archive-2026-09-13.html`은 수정하지 않았다. 과학 결과·시뮬레이터 코드는
변경하지 않았다.

## 2026-09-16 — MOTAR 약자 복원

원래 이름은 `9f67ca3`(2026-07-09)의
`Moving Object Tracking and Reinforcement-Learning-Based Approach for UAV Navigation in Random Obstacle Fields`
이다. `22f952e`(2026-07-22) README 축약에서 약자가 한 줄로 줄었고,
`23d48b5`(2026-09-13) 논문형 사이트 부제가 `Moving-Target Rendezvous in Dense Obstacle Environments
with Measured Perception Uncertainty`로 바뀌어 앞글자와 맞지 않았다.

사이트 부제·title, README 첫 줄, `CITATION.cff` title을 원문 약자로 되돌렸다.
본문의 interception/rendezvous 구분 설명은 그대로 둔다. archive 페이지는 해시 고정이라 수정하지 않았다.

## 2026-09-16 — matched baseline, 외부 문헌 관계, 상태 registry, target behavior ladder

현재 main `195ad05`의 README·VERIFICATION·evidence index·plans·results·status site를 다시
대조했다. 사이트에는 D8b primary contrast 외에 같은 계약 안의 정량 baseline 비교가 거의
없었고, P8/P9/D8-A/D8b 완료 뒤에도 그림에 generic dashed future 표현이 남아 있었다.

원 result 문서를 다시 읽어 Section 6에 8개 matched row를 추가했다: arc−riskcap
−1.4903 pp [−1.8981, −1.0826], 205-bar arc width crash −5.60/capture +4.44 pp,
riskcap adaptation capture +3.75 pp [1.30, 6.19], latency correction +40.21 pp,
learned detector NI −0.015 pp [−1.752, 1.723], P7 utility +0.00697, P10 +0.73 pp
[−1.04, 2.50] INCONCLUSIVE, D8b −48.967 pp [−50.113, −47.821] MATERIAL_LOSS.
새 근거 검사 9개가 사이트 문자열과 각 원 result를 함께 고정한다.

외부 시스템은 18개를 1차 검토하고 NavRL/NavRL++, YOPO/YOPOv2-Tracker, OPEN, AgilePE,
Fast-Tracker, Elastic Tracker, MAD, PILOT, FlowPilot, Temporal Barrier를 10개 행으로 사이트에
남겼다. 같은 benchmark와 metric인 Class A는 0개다. 공개 구현이 있는 NavRL/YOPO/OPEN/
Fast-Tracker/Elastic Tracker만 향후 port 후보 범위를 갖고, unreleased/incompatible 축은 C로
구분했다. 외부 논문 percentage를 MOTAR 수치에서 빼지 않았다.

`docs/research_status_registry.json`은 lifecycle과 evidence verdict를 분리한다.
COMPLETED/PLANNED/BLOCKED/NOT_TESTED/ARCHIVED_WITHDRAWN 5종을 badge·선 스타일로 표시하며
P10 INCONCLUSIVE, D8b MATERIAL_LOSS, D8c NOT_STARTED, D9 NOT_RUN을 보호한다. P6–P9와
D8-A/D8b 그림은 완료 lifecycle로 재생성했고 live RGB→policy는 dotted NOT_TESTED,
SAM candidate는 ARCHIVED, degree bearing/metric range/persistent ID switch는 BLOCKED다.

Target motion은 새로 추정하지 않고 기존 구현을 감사했다. legacy는 CV/waypoint와 순간 wall
reflection/push-out, bounded는 4 m/s²·150 deg/s·1 s lookahead의 obstacle-aware receding horizon,
physical은 100 Hz PhysX/motor actor와 optional GT-obstacle global route다. 브라우저 기본은
routed-preview이며 target은 pursuer에 반응하지 않는다. TM-E0 static, TM-E1 CV, TM-E2
obstacle-aware scripted를 opt-in `NAVRL_TARGET_BEHAVIOR_LEVEL`로 노출했고 historical default는
그대로다. TM-E2는 target-side obstacle GT만 사용하며 pursuer observation은 바꾸지 않는다.
TM-E3/TM-E4는 선택 시 fail closed한다. 새 PPO나 E0/E1/E2 policy grid는 실행하지 않았고
기존 physical `FAIL_ROUTE_MECHANISM`도 유지했다.

제목은 `MOTAR: Moving Object Tracking And Reinforcement Learning for UAV Pursuit in Random
Obstacle Fields`로 README/site/CFF/Figure 1 caption에 통일했다. 최종 research 전체 unittest
**1,906개 / 실패·오류 0 / 기존 skip 4**, 59.154초. target-motion 29,
source-bound comparison 9, overview 16,
public-doc 7, Node site/manifest/arena와 CFF/schema가 PASS했다. 브라우저 검수에서 800 px
literature-table overflow를 발견해 내부 scroll로 수정했고 desktop/tablet/mobile 모두
document overflow 0, component status 19행 로드, 이미지·WebGL·fail-closed PASS다.
공개 스냅샷의 Node route 검사는 연구 ancestor `a373202`가 없어 처음 실패했다. 연구 저장소에서는
hash 검사를 유지하고, `RELEASE_PROVENANCE.md`가 있는 공개 스냅샷에서만 그 ancestor hash 한 항목을
명시적으로 skip하며 현재 route geometry/determinism 검사는 계속 실행하도록 고쳤다.
공개 스냅샷 full unittest도 후속 public commit이 1개를 넘으면서 기존 `commit_count < 2`
판별이 무력화되어 1 failure/12 errors를 냈다. snapshot은 영구히 1-commit일 필요가 없으므로
`RELEASE_PROVENANCE.md`의 세 문구를 durable marker로 검증하게 고쳤다. 파일명만 만든 가짜 marker는
인정하지 않고, research checkout에서는 모든 ancestor 검사가 그대로 실행된다.
수정 후 공개 스냅샷 전체 suite는 **1,906개 / 실패·오류 0 / skip 29**, 52.662초로 통과했다.
29 skip은 snapshot에 의도적으로 없는 research ancestor/local evidence를 사유와 함께 표시한다.

## 2026-09-17 — Browser GT tracking preview and public evidence wording

사이트 3D arena를 코드 기준으로 감사한 뒤, browser-only GT tracking preview를 추가했다.
기존 local heuristic pursuer는 exact target 좌표를 이미 받고 있었으나 global route/prediction/
continuous follow가 없어 dense bar에서 제자리 선회처럼 보였다. 새 `gt-route-track` /
`gt-free-roam`은 exact browser target state와 obstacle AABB만 사용하며 PPO observation,
PhysX, TM-E3, research evaluation이 아니다. HUD badge
`BROWSER GT PREVIEW / NOT PPO · NOT PHYSX · NOT RESEARCH EVIDENCE`는 GT mode에서 숨길 수 없다.
카메라 DETECTED/OCCLUDED/OUT OF FOV는 GT planner와 독립이다. Historical
legacy/bounded/physical-style/routed-preview와 local heuristic은 보존했다.

Editorial: MOTAR 전개는 `Moving Object Tracking And Rendezvous`로 맞추고, COMPLETED는
named stage 완료이며 긍정 판정/후속 비교 완료를 의미하지 않는다고 고쳤다. 외부 문헌은
18 UAV systems screened / 10 retained / 8 omitted이며 fictitious self-play는 방법론
기초로 18에 넣지 않는다. public README의 Git-history 문구는 research history와
MOTAR-public snapshot을 분리한다. 기존 P10 INCONCLUSIVE, D8b MATERIAL_LOSS, live RGB
NOT_TESTED, bearing/range/ID BLOCKED는 그대로다.

Node: arena motion/route/demo-planner/site/manifest/WebGL PASS. Python overview,
comparison, public-docs, target-motion, GT-observation-boundary PASS. aerialgym 전체
discover는 CUDA import 환경 실패 2건만 확인했고 이번 변경과 무관하다.


## 2026-09-17 — GT tracking preview: measured, four defects found and fixed, GT_BROWSER_V1 frozen

어제 추가한 browser GT tracking preview를 **처음으로 matrix에서 측정**했다. 단위 테스트는
전부 PASS였는데 실제로는 추적을 못 하고 있었다. `tools/validate_gt_browser_tracking.js`
(밀도 70/115/160/205 × target speed 0.3/0.9/1.5 m/s × seed 10 × 60 simulated seconds,
고정 10 Hz, **120 runs**)로 재면 tracker가 **run의 47–87 %를 정지**해 있었고, 여러 셀에서
60 s 뒤 상대거리가 spawn보다 **더 멀었다**(160 bars/0.3 m/s: 18.13 → 18.49 m).
hard invariant도 하나 깨져 있었다.

### 찾은 결함 4개와 원인

| | 증상 | 원인 |
|---|---|---|
| **D1** | `acceleration_limit_violation` > 0 | `integrateBounded`가 swept step이 unsafe인 순간 속도를 0으로 만들었다. 2.5 m/s → 0을 0.1 s에 하면 **25 m/s²**로 4.0 m/s² 계약 위반이고, 거부된 command를 다음 tick에 그대로 재발행해 stop/stutter loop에 갇혔다. |
| **D2** | 유효 route와 full-speed command를 쥔 채 safety envelope에 **끼임** | carrot이 polyline을 따라 1.8 m 간 점인데 follower는 거기까지의 **직선**을 탄다. route가 bar를 끼고 되꺾이면 그 chord가 certified corridor를 벗어나 장애물을 가리킨다. 205 bars에서 command heading 202° vs 다음 waypoint heading −69°로 확인. |
| **D3** | 205 bars에서 `no_safe_route_fraction` 최대 74 %, replan 5–7.8/s | tracker의 support disc + tracking margin이 target보다 커서, target이 빠져나가는 틈이 tracker에게는 막혀 있다. `nearestSafe`가 snapping 대신 포기했다. |
| **D4** | 두 기체가 step 0부터 `no_path`로 **영구 정지** | 고밀도에서 `navrl_band`가 닿은 bar를 compound wall로 합치며 pocket을 봉인한다. 거기서 **zero command는 옳았고 spawn이 틀렸다**. |

D4는 분명히 적어 둔다: fail-closed 동작이 정답이었고 시나리오가 틀렸다. 이걸 controller에서
"고쳤다면" 벽을 뚫고 바쁘게 움직이는 preview가 나왔을 것이다.

### 수정

- **D1** `integrateBounded`가 bounded candidate(scale 1, 0.7, 0.45, 0.25, 0.1, 0) 중 swept
  segment가 certified된 첫 번째를 고른다. 모든 candidate가 **같은** `limitPlanarVelocity`를
  통과하므로 어느 것이 채택돼도 가속·선회 계약이 유지된다. scale 0은 최대율 bounded brake다.
  brake조차 envelope를 쓸고 갈 경우의 emergency hold는 남겼고 **횟수를 센다**.
- **D2** `carrotPoint`가 현재 pose에서 **certified segment로 닿는 가장 먼** look-ahead를
  돌려주고, 전부 막히면 `null`을 돌려 replan을 강제한다. `advanceAlongRoute`는 지나쳐 버린
  waypoint도 통과시켜 follower가 뒤를 겨누지 않게 했다. 새 `approachVelocity`가 남은 선회량으로
  command 속도를 깎아 코너에서 감속한다.
- **D3** `nearestSafe`가 `snapToSafe`로 폴백하고, no-route 재시도는 `noRouteRetryS`로 throttle해
  unroutable pose가 tick당 A* 한 번을 먹지 않게 했다.
- **D4** `createSession`이 A* cache가 이미 만든 occupancy grid에서 연결성분(`freeComponents`)을
  구해 봉인된 pocket 밖으로 **결정적으로** 재배치한다. cached occupancy만 읽고 새 geometry는
  만들지 않는다. 120 runs 중 target 12회·tracker 16회 발동했다 — D4는 드문 사건이 아니었다.

### 같은 matrix 재측정 (120 runs, 60 s/run)

| | 수정 전 | 수정 후 |
|---|---|---|
| hard invariant 위반 | `acceleration_limit_violation` ≠ 0 | **11개 항목 전부 0 / 120 runs** |
| stall fraction | 47–87 % | 0.2–1.3 % |
| no-safe-route fraction | 최대 74 % | 0.0 % (205/0.9 한 셀만 5.2 %) |
| median 상대거리 | 8.7–18.5 m | 1.52–2.13 m |
| final 상대거리 | 6.5–18.5 m | 1.35–2.17 m (spawn 14.8–21.4 m) |
| replans/s | 최대 7.8 | 0.16–1.36 |

추가 진단(120 runs 집계): `distance_reduction` 평균 **16.14 m**, `minimum_distance` 평균
0.190 m(최소 0.004 m), terminal tracking error 평균 **1.602 m**, `heading oscillation
period-2`(>25° 반전) **0회**, valid-route-but-stalled 평균 0.38 s/60 s, emergency hold 평균
7.7 tick/600 tick(1.3 %).

1.5 m 바닥은 **display-only standoff**(`CONTRACT.standoffM = 1.55 m`)다. 문서상 tracking
reference는 상대 위치 오차 0이고, standoff는 mesh overlap 방지용 렌더링 오프셋이지
capture radius가 아니다. historical 0.5 m capture semantics와 연결하지 않는다.

### Determinism / browser validation

`tests/test_status_gt_tracking_determinism.js` 신규: 동일 seed 재현, **30/60/120 FPS render
cadence가 committed trajectory를 바꾸지 않음**(30 s, state digest 완전 일치), paused renderer는
0 step, 장애물 없는 합성 케이스의 거리 수렴(quantile 계약), matrix hard invariant, certified
look-ahead 회귀 가드.

`tools/browser_validation/`로 실제 Chrome 146 headless(swiftshader)에서 desktop 1440×900 /
tablet 1024×768 / mobile 390×844 각 65 s 실측했다. probe는 published page를 바꾸지 않고
`?probe=1`일 때만 주입된다.

측정 중 두 가지를 발견해 고쳤다. ① arena는 IntersectionObserver로 화면에 있을 때만 도는데,
probe가 스크롤하지 않아 **정지한 장면을 재고 있었다**(거리 7.44 m 고정). ② teleport 카운터가
wall-clock 기반이라 render 부하에서 drift를 불연속으로 오판했다 — committed simulation step
수로 bound하고, bars/speed 변경이 일으키는 **의도된 scene rebuild**는 `resets` serial로 분리했다.
runner가 중단될 때 headless Chrome을 orphan으로 남겨 다음 run의 frame time을 깎는 것도
확인해서 child reaper를 넣었다(orphan이 붙은 desktop run은 37.1 fps, 깨끗한 run은 54.2 fps).
③ headless Chrome이 창 폭을 ~500 CSS px 아래로 내려주지 않아 `--window-size=390`이 조용히
500 px viewport를 준다는 것도 찾았다. 즉 좁은 breakpoint가 실제로는 돌지 않고 있었다.
390 px 미만 viewport는 **정확히 그 폭의 iframe**에 태우고(iframe은 자체 viewport라 media query가
진짜 폭에서 평가된다), verdict가 `window.innerWidth`가 요청 폭과 일치하는지 **검사**하게 했다.

### Editorial

method subtitle을 `Reinforcement Learning for UAV Tracking and Close Approach in Random
Obstacle Fields`로 확정하고 README / 라이브 페이지 / `CITATION.cff` / figure generator를 맞췄다.
`tools/check_public_docs.py`가 이제 **세 표면에서 동일한지**를 검사한다(한 곳만 보던 것을 확장).
`docs/assets/paper/overview-2026-09-13/`는 hash-pinned이므로 재생성하지 않았다 — 그 SVG의
embedded `<title>`/`<desc>`는 2026-09-13 상태로 남으며, 이유를
`docs/status/overview-sources-2026-09-13.md`에 provenance로 적었다.

### Evidence boundary

actor observation tensor, `aerial_gym` task observation builder, reward, checkpoint, 기록된
research 판정은 **하나도 건드리지 않았다**. `tests/test_browser_gt_state_not_in_policy_observation.py`
가 이를 강제하며 PASS다. P10 INCONCLUSIVE, D8b MATERIAL_LOSS, D8b causality NOT_TESTED,
D8c PLANNED, D9 NOT_RUN, live RGB NOT_TESTED, bearing/true-range/persistent-ID BLOCKED,
TM-E0/E1/E2 IMPLEMENTED, TM-E2 policy comparison NOT_TESTED, TM-E3/E4 PLANNED — 전부 그대로다.

### 다음

`docs/prereg_2026-09-17_target_motion_complexity_e0_e1_e2.md`를 **사전등록만** 했다.
상태는 `PREREGISTERED / NOT_RUN`이고, 이번 작업에서 outcome experiment는 실행하지 않았으며
새 PPO 학습도 없다. 실행에는 별도 GPU authority 승인이 필요하다.

## 2026-09-17 — Target motion: one canonical explanation, bound to source by test

"타겟은 어떤 알고리즘으로 움직이나요?"에 대해 README·사이트·기술문서·FAQ가 **같은 말을
하도록** 정리했다. 새 research result는 만들지 않았고, 코드 동작도 바꾸지 않았다.

### 먼저 source를 다시 감사했다 — 그리고 가장 중요한 사실이 나왔다

작업 전 가정은 "MOTAR 타겟은 A*를 쓴다"였는데, 소스를 읽으니 **틀렸다**.

| 계보 | global route | local step | 근거 |
|---|---|---|---|
| legacy | 없음 | `steer_target_step` — 10개 heading 후보, full speed, 90° 연속성 선호, least-bad fallback | `target_motion.py` |
| **TM-E2 (bounded)** | **없음** | `bounded_drone_target_step` — 24 heading × cruise scale (1.0/0.5/0.25) + stop, lookahead rollout, **첫 스텝만** 실행 | `target_motion.py` |
| physical | **선택적** A* (`NAVRL_TARGET_ROUTE_MODE`, 기본 `off`) | `braking_aware_route_step` → PhysX actor | `navrl_task.py:886` |
| browser GT free-roam | **있음** — A* 또는 reachable-set flood | `integrateBounded` | `arena_*.js` |

즉 **TM-E2는 A*를 쓰지 않는다.** `target_motion.py` 전체에 `heapq`도 A*도 없다.
연구 시뮬레이터에서 A*가 등장하는 곳은 physical 계보의 opt-in route mode 하나뿐이고,
그 mode는 `"physical+waypoint-only lineage"`로 virtual/bounded 타겟에는 **거부**되며
기본값이 `off`다. 그 계보의 판정은 여전히 `FAIL_ROUTE_MECHANISM`이다.

browser가 mirror하는 것은 physical 계보의 `global_astar_v1` **geometry contract**이지
TM-E2가 아니다. 둘을 같은 알고리즘으로 설명하면 안 된다.

두 번째로 나온 정밀한 사실: browser AUTO ROAM은 **"랜덤 goal 뽑고 A*"가 아니다.**
`planToConnectedGoal`은 현재 셀에서 free grid를 uniform-cost flood한 뒤 **실제로 도달된
셀 중에서** goal을 고르고, route는 그 flood의 parent chain에서 나온다. reachability가
rejection sampling이 아니라 **구성적으로** 보장된다. A*(`plan`)는 goal이 고정된 경우 —
click/tap goal과 추적 드론 자신의 경로 — 에만 쓴다.

geometry 대조도 확인했다: research와 browser 양쪽 모두 8-connected, cell 단위 Euclidean
heuristic, 그리고 **대각선 corner-cutting 거부**(양쪽 직교 이웃이 모두 free일 때만 대각 허용)가
일치한다. route 단순화는 양쪽 다 **greedy farthest-visible shortcut**이고 spline이 아니다.

### 만든 것

- `docs/target_motion_algorithm_2026-09-17.md` — canonical. 30초/2분 설명, 계보 분류표,
  browser 정밀 기술, TM-E2 정밀 기술, GT 경계, 제약식, pseudocode 2종(browser와 TM-E2를
  **따로**), FAQ 15문항, known limitations, source binding.
- `docs/presentation_target_algorithm_answers_2026-09-17.md` — 15초/45초/technical 답변
  (한국어·영어), 예상 후속질문 9개 한 줄 답, **말할 때 피해야 할 표현** 표.
- 사이트 `2.2 Target motion` 섹션 + **Figure T1**(research와 browser가 갈라지는 지점을
  보여주는 분기 다이어그램). CSS로만 그려서 hash-pinned figure package는 건드리지 않았다.
- README에 "How does the target move?" 한 줄 진입점.
- ladder 문서에 canonical 문서 상호참조.

### Source-bound test — 이게 핵심이다

`tests/test_target_algorithm_documentation.py` 24개. 문서가 코드와 어긋나면 FAIL한다.

- `target_motion.py`에 `heapq`/`astar`가 나타나면 FAIL → "TM-E2는 A*를 안 쓴다" 문장이
  거짓이 되는 순간을 잡는다.
- research/browser 양쪽 planner가 8-connected가 아니게 되면 FAIL.
- browser planner가 corner-cut 거부를 잃으면 FAIL.
- 어느 planner에든 `spline`/`bezier`/`catmull`이 나타나면 FAIL(문서는 shortcut이라고 적혀 있다).
- route mode 기본값이 `off`가 아니게 되거나 physical-only 제한이 사라지면 FAIL.
- TM-E3/E4가 fail-closed가 아니게 되면 FAIL.
- `uses_privileged_pursuer_gt: False`가 사라지면 FAIL.
- §9 수치표의 값이 소스에 없으면 FAIL, 소스에 있는데 표에 없어도 FAIL.
- 문서가 "MOTAR target uses A*" 류로 일반화하면 FAIL.
- 사이트 target-motion 섹션이 browser-only 라벨이나 pursuer 언급을 잃으면 FAIL.

음성 검증도 했다: canonical 문서에 "The MOTAR target uses A* everywhere, including TM-E2"를
일부러 주입하니 정확히 2개 테스트가 짧은 메시지로 FAIL했고, 되돌리니 24/24 PASS.

### 검증

Node 7종 PASS, Python 문서/사이트 계열 PASS. aerialgym env에서
`test_navrl_target_motion`·`test_navrl_target_route_planner` PASS(타겟 모션 코드는 손대지
않았으므로 당연하지만 확인). 사이트 3 viewport 실측에서 horizontal overflow 0, page error 0
(mobile 390 px 포함).

`test_research_overview`의 figure 수 계약을 8 → 9로 **의도적으로** 갱신했다. Figure T1은
CSS로만 그린 lettered supporting figure라 image 자산이 없고, 따라서 image 수는 7로 그대로이며
dated hash-pinned figure package도 그대로다.

### 바꾸지 않은 것

target motion 구현, 관측, reward, checkpoint, 기록된 판정. `aerial_gym/` 아래 변경 0건.

## 2026-09-17 — Retraining readiness audit: 세 가지 설계 결함을 측정 전에 잡았다

"현재 frozen policy가 지금 contract에서 여전히 타당한가"를 판정하려 했고, **판정에
도달하지 못했다.** 이유가 결과다: 평가를 돌리기 전에 **그 평가 설계 자체의 결함 3개**와
코드 결함 9개를 찾았다. 먼저 돌렸으면 해석 불가능한 숫자가 나왔을 것이다.

**새 PPO 학습 없음. GPU 작업 자체를 하지 않았다.** `tools/check_research_authority.py`가
"offline bottleneck analysis and a new preregistration are required before any GPU work"를
요구하며, 이 감사가 그 offline analysis다.

### 결함 1 — 사전등록에 in-distribution arm이 없었다 (가장 중요)

checkpoint `f702213936…`의 `env_state`를 읽으니
`cfg_target_motion_model = symmetric_local_steer_v2_heading_continuity90`,
`cfg_target_pattern = mixed`다. launcher `train_navrl_v2_search.sh:154`의
`NAVRL_TARGET_DYNAMICS:-legacy`도 같은 말을 한다. 즉 **이 정책은 legacy 계보 / mixed
pattern에서 학습됐다.** accel bound도 turn-rate bound도 없고, wall reflection과 bar
push-out이 있는 그 계보다.

그런데 내가 전 세션에 쓴 사전등록은 세 arm 모두 `bounded`를 고정했다. TM-E2는
`bounded|physical`+`waypoint`, E1은 `cv`, E0는 speed 0을 강제한다. **E0/E1/E2 중 어느
것도 학습 분포가 아니다.** 그대로 돌렸으면 E2 저하를 "E2가 어렵다"와 "세 arm이 전부
off-distribution이다"로부터 분리할 수 없었다.

→ **arm H(historical) 추가.** 4 arms × 4 densities × 3 seeds = 48 cells.

### 결함 2 — `time_within_approach_band_frac`는 이 task에서 정의되지 않는다

`navrl_task.py:4999` 주석이 명시적이다: **"Interception semantics (always on): capture
ends the episode."** `success_radius = 0.5 m` swept 판정으로 **episode가 끝난다**(:6025).

따라서 "approach band 안에 머문 시간"은 구조적으로 편향된다 — **잘 추적할수록 더 일찍
끝나서 표본을 적게 남긴다.** band 숫자를 못 정한 게 아니라 metric이 termination과
양립하지 않는다. → **제거.** 임의의 숫자를 고르지 않았다. 대신 capture termination
아래에서 정의되는 `min_relative_distance_m`(모든 episode에서 정의)와 `capture_rate`를
primary로 올렸다. §6 판정은 **A. CLOSE_APPROACH_TASK**(termination 유지, continuous
tracking 주장 축소). termination은 이번에 건드리지 않았다.

### 결함 3 — 학습 계약이 HEAD 기본값으로 재현되지 않는다

`tools/audits/extract_runtime_contract.py`(정적 추출, CUDA context 없음)로 대조했다.
checkpoint `cfg_` 112개 중 **14개가 다르다.** 전부 env-var opt-in이고, **10개는 아무도
검사하지 않으며 4개는 warning만 낸다.**

| key | 학습 | HEAD 기본 | guard |
|---|---|---|---|
| `cfg_lidar_hbeams` | 72 | 36 | warn | **관측 차원** |
| `cfg_lidar_max_range` | 12.0 | 4.0 | warn |
| `cfg_max_velocity` | 2.5 | 2.0 | warn | **action scale + 관측 정규화 분모** |
| `cfg_yaw_rate_max` | 3.0 | 2.5 | warn |
| `cfg_episode_len_steps` | 600 | 300 | **없음** |
| `cfg_oob_margin` | 1.0 | 0.5 | **없음** |
| (+8개 더) | | | 없음 |

시뮬레이터 guard는 *"warn, never override: an eval may deliberately change these"*라고
명시돼 있다. 시뮬레이터로선 옳은 기본값이고 matched comparison으로선 틀린 기본값이다.
→ 시뮬레이터를 바꾸지 않고 **strict gate를 추가**했다:
`tools/audits/check_eval_condition_contract.py`, `CONFOUNDED`면 exit 2.
HEAD 기본값 시뮬레이션에 대해 CRITICAL confound 6개를 잡고 거부하는 것을 확인했다.

### 관측 호환성 — 비대칭 실패가 핵심

normalization은 **사용된다**(`normalize_input: True`). 저장 위치는 `env_state`가 아니라
checkpoint의 `model` state dict(`running_mean_std`, actor `(898,)` / critic `(906,)`).
`env_state`에 `norm` 키가 없는 것은 미사용 근거가 아니다.

```text
폭이 틀리면        -> RuntimeError (strict load_state_dict)
폭은 같고 의미가 틀리면 -> logger.warning만, 실행 계속
```

그리고 **restored checkpoint의 관측 차원을 runtime과 비교하는 검사는 어디에도 없다.**
raise하는 preflight(`navrl_checkpoint_preflight.py`)가 있지만 **frozen checkpoint가 실제로
지나가는 eval 경로에서 호출되지 않는다.** 위 14개 drift가 만들 수 있는 게 정확히
"같은 폭, 다른 의미"다. strict gate의 근거가 이것이다.

### 코드 결함 9건 — 전부 소스에서 직접 인용 확인, **수정하지 않음**

서브에이전트 보고를 그대로 옮기지 않고 고영향 항목은 내가 다시 읽었다.

- **D1** `navrl_task.py:8184-8252` — legacy push-out이 순수 변위이고
  `target_vel_w = Δpos/dt`로 재계산되므로 **realized 속도가 라벨된 episode 속도를 넘을 수
  있다.** reflection counter는 `if self._bulk_eval_mode:` 안에만 있어 **학습 중에는 전혀
  계측되지 않았다.** bounce jitter는 bar contact 조건부로 **global torch RNG**를 뽑아
  이후 draw를 desync시킨다. **frozen policy가 학습한 바로 그 계보다.**
- **D2** `:9289` results receipt의 `target_pattern` 기본값이 `"static"`(실제 기본은 `mixed`).
  `env_state`는 맞다 — receipt만 거짓말한다.
- **D3** `:2224` `target_speed_mps`를 `NAVRL_TARGET_SPEED` 기본 0으로 기록(실제는 curriculum).
- **D4** `:3440` surface clearance를 `0.0`으로 attest하는데 arena는 `0.45`로 짓는다
  (`navrl_bars_env.py:96`). drift guard가 **같은 잘못된 값을 재계산**하므로 영원히 발화 못 함.
- **D5** `navrl_perception.py:960` `int(round(0.05/0.1)) = round(0.5) = 0` — banker's
  rounding으로 0.05 s latency arm이 물리적으로 0 latency.
- **D6** `:5918` 비유한 LiDAR 픽셀을 `1.0`(= 전 범위, "아무것도 없음")으로 매핑. 가장
  유리한 값이고 safety reward와 governor 양쪽에 들어간다.
- **D7** `speed_governor.py:44` `free_speed_cap = √2·2.5` 하드코딩인데 `max_velocity`
  기본은 2.0(도달 norm 2.83) → HEAD 기본값에서 governor가 개활지에서 절대 안 걸린다.
  이 checkpoint(2.5 학습)에서는 맞다.
- **D8** `:1319-1324` `_detector_noise_range_ar` AR(1) 상태가 episode reset 안 됨.
  두 knob 기본값이 0.0이라 기본 경로는 무해.
- **D9** `:1960` LiDAR→target range에 **카메라** 구 반경 0.15를 더하는데 LiDAR는 0.20으로
  주입 → 모든 LiDAR fallback 보정이 0.05 m 편향.

기록에 남는 결과를 바꿀 수 있는 것이 8건이다. **하나도 고치지 않았다.** D1은 frozen
checkpoint의 학습 분포 자체를 건드리므로 수정은 기존 결과 수정이 아니라 새 계보를 만든다.
D2/D3는 물리는 그대로고 라벨만 틀리므로 재실행이 아니라 erratum이 필요하다. 나머지는
result별 impact analysis가 먼저다. **historical result는 하나도 덮어쓰지 않았다.**

### 그 밖에 확인한 것

- heading-validity threshold: checkpoint에 키 **없음** → `ASSUMED_PRE_KEY_DEFAULT`.
  소스 주석이 pre-key 계보의 inline **1e-05 m/s**를 명시하고 현행은 **0.10 m/s** — 1e4배.
  arm 간 동일하게 유지하고 결과에 provenance를 명시한다. **0.10을 소급 기록하지 않는다.**
- TM-E2 dynamics: `v·ω = 1.5 × 150°/s = 3.9270 m/s²` vs envelope `4.0` → 일치하지만
  **여유 1.83%**. 최대 속도·최대 선회의 coordinated turn이 가속 한계에 거의 붙어 있어
  동시 속도 변화 여유가 사실상 없다. 2-D bounded kinematic이지 rigid-body가 아니다.
- action: xy는 **축당** ±2.5 → 도달 norm 2.5√2 = 3.5355. z는 altitude PI가 덮어쓰지만
  prev-action 관측에는 그대로 실린다 → **미래 training lineage의 design debt로 기록**,
  이번에 바꾸지 않음(checkpoint 호환성이 이 평가의 전제).
- reset 감사: target/pursuer/tracker/history/prev-action은 reset됨. route manager의
  4개 버퍼는 `valid` gate 덕에 command 경로에 못 닿음(진단 노출만).

### 산출물

```text
docs/audits/frozen_policy_training_contract_2026-09-17.md      provenance 태그별 계약표
docs/audits/current_runtime_contract_2026-09-17.json           정적 스냅샷
docs/audits/training_contract_vs_current_runtime_2026-09-17.json  14개 diff
docs/audits/retraining_readiness_audit_2026-09-17.md           본 감사
docs/audits/retraining_readiness_status_2026-09-17.json        기계 판독 상태
tools/audits/extract_runtime_contract.py                       정적 추출/대조
tools/audits/check_eval_condition_contract.py                  strict gate (exit 2)
tools/audits/build_retraining_readiness_status.py              status 생성기
tests/test_retraining_readiness_audit.py                       19개, drift 시 FAIL
```

사전등록은 **측정 전에** Amendment 1로 갱신했다: arm H 추가, 결함 metric 제거,
seed 4101-4103 / cell당 정확히 2048 episode(128-env × 16 batch; 과거 2,049 tail 제거) /
Wilson CI / seed-paired BCa bootstrap / Holm-Bonferroni 고정.

### 판정

```text
RETRAIN_DECISION = BLOCKED_PENDING_EVALUATION
EVALUATION       = READY_NOT_RUN
```

재학습 전 freeze해야 할 6개 계약 중 **3개가 아직 안 잠겼다**: observation contract
(§9의 미기록 perception knob들), perception contract(live RGB NOT_TESTED, true range
BLOCKED, persistent ID BLOCKED, P10 INCONCLUSIVE), target behavior contract(D1이
legacy 계보 안에 있음), robot dynamics contract(asset hash가 checkpoint에 없음).
따라서 지금 재학습을 승인할 근거는 없다. §9 때문에 **case C(target generator부터 고쳐라)가
실재 가능성**이고, 설계가 그걸 검출할 수 있도록 validity gate를 outcome보다 먼저 읽는다.

## 2026-09-17 — Defect impact matrix: D1은 H 전용임을 구조로 증명, TYPE-B 0건

9개 defect 중 **무엇이 historical training distribution의 일부이고 무엇이 앞으로의
frozen-policy comparison을 무효화하는가**를 가렸다. GPU outcome evaluation은 실행하지 않았다.

### 핵심 결과 — D1은 arm H에만 해당한다 (구조적 증명)

`_advance_target`의 제어 흐름을 AST로 확인했다:

```text
if self._target_dynamics in ("bounded", "physical"):
    ...
    return          <-- :8082, 무조건, else 없음

# 아래는 dynamics == "legacy"일 때만 도달:
#   :8205  bar push-out (순수 위치 변위, 최대 6라운드)
#   :8232  bounce reflection, GLOBAL torch RNG jitter
#   :8249  target_vel_w = (new_pos - old_pos) / dt
```

E0/E1/E2는 전부 `bounded`이므로 push-out / reflection / velocity-rewrite 블록에
**구조적으로 도달할 수 없다.** 들여쓰기 눈대중이 아니라 AST로 확인했고, matrix 생성기가
빌드 시 이 사실을 재도출해서 깨지면 matrix 발행을 거부한다.

```text
E2_UNAFFECTED_BY_D1 = TRUE (증명됨)
```

D1은 **TYPE-A / preserve**다. H는 frozen policy의 실제 학습 계보를 재현하는 것이 목적이므로
H 안에서 D1을 "버그니까" 고치면 H가 재현이 아니게 된다.
**historical defect ≠ evaluation implementation bug.**

### 분류 결과

```text
TYPE-A (preserve)        D1
TYPE-B (invalidating)    없음
TYPE-C (receipt only)    D2, D3, D4
TYPE-D (future debt)     D5, D6, D7, D8, D9
```

arm별 영향: `H: D1,D3,D6,D9` / `E0,E1,E2: D3,D6,D9`.
D3은 receipt 전용, D6·D9는 공유 perception stack이라 **arm-symmetric** — 절대값은 흔들지만
H-vs-E2 대비를 편향시키지 못한다. arm 비대칭인 것은 D1뿐이고 그건 H에 갇혀 있다.

48-cell 계약에 대해 좁혀진 것들:
- **D2 무해** — 48셀 전부 `NAVRL_TARGET_PATTERN`을 명시 설정하므로 잘못된 기본값에 도달 안 함.
- **D3 활성** — manifest는 `NAVRL_TARGET_SPEED`를 **일부러 설정하지 않는다**(설정하면
  `speed_fixed`가 켜져 physics가 바뀐다). 따라서 receipt의 `target_speed_mps`는 모든 arm에서
  0으로 적힌다. 라벨을 고치려 env를 건드리지 말고 `cfg_target_speed_min/final`을 읽을 것.
- **D4 무해** — `placement_surface_clearance`의 유일한 실소비자는
  `asset_manager._footprint_clearance_xy_spacing`이고 48셀은 전부 `navrl_band`다.
- **D5/D7/D8 무해** — 각각 latency 0.0, `NAVRL_MAX_VELOCITY=2.5` 고정, detnoise 0.0 기본.

### 감사 중 발견 — heading-validity threshold가 turn-rate bound를 **게이트한다**

defect 목록에 없던 것이고, defect가 아니라 **provenance가 없는 계약**이다.

```python
limited_heading = torch.where(
    current_speed > HEADING_VALID_SPEED_MPS, limited_heading, desired_heading)
```

docstring도 명시한다: *"Below HEADING_VALID_SPEED_MPS there is no heading of travel."*
즉 **0.10 m/s 미만에서는 slew limit이 적용되지 않는다.** `speed_min=0.3`에
cruise scale `0.25` → **0.075 m/s**이므로 정상 E1/E2 운용 중에도 free pivot이 가능하다.

그리고 이 키는 frozen checkpoint가 **attest하지 않는다**(`ASSUMED_PRE_KEY_DEFAULT`, pre-key
계보는 inline `1e-05`). `1e-05`면 slew limit이 사실상 항상 걸리고 `0.10`이면 안 걸린다.
→ 이 threshold는 metric semantics만이 아니라 **target kinematics 자체를 바꾼다.**
`limit_planar_velocity`는 bounded executor가 쓰므로 E0/E1/E2에 해당하고, H(`steer_target_step`)에는
해당하지 않는다. 전 arm 동일하게 유지하고 결과에 `ASSUMED`로 표기한다.

### 내 감사 하네스가 세 번 틀렸다 — 실행기가 아니라

E2 validity를 처음 돌렸을 때 pen/turn/teleport가 났는데 전부 하네스 문제였다.
이걸 E2 결함으로 보고했으면 심각한 오보였다.

1. **spawn 64개 중 3개가 애초에 bar 안에서 시작** — 실행기 탓이 아니다. rejection sampling 추가.
2. **"teleport"가 bound 초과 1.8e-06** — float32 반올림. 상대 허용오차로 교체.
3. **turn 위반**이 정지→재출발 구간. 그리고 결정적으로 임계값을 `1e-4`로 썼는데
   계약 임계값은 `HEADING_VALID_SPEED_MPS = 0.10`이다. 실제 이벤트를 뽑아보니
   prev |v| = 0.0199 < 0.10 → 계약상 free heading. **계약 준수 동작을 위반으로 세고 있었다.**

### E2 validity 최종 — PASS, 그러나 하네스를 네 번 고친 뒤에

production 계약을 정확히 재현하고 나서야 통과했다. 12 cases, **115,200 env-steps**,
penetration/wall/clearance/speed/accel/turn/teleport/NaN/RNG **전부 0**.

네 번의 오류가 **전부 하네스 쪽**이었고 하나도 실행기 결함이 아니었다:

1. spawn 64개 중 3개가 bar 안에서 시작 → rejection sampling 추가.
2. "teleport"가 bound 초과 **1.8e-06** → float32 노이즈. 상대 허용오차로 교체.
3. turn 체크를 `1e-4`에서 했는데 계약 임계값은 `HEADING_VALID_SPEED_MPS = 0.10`.
   문제의 이벤트는 `|v| = 0.0199 < 0.10` → 계약상 free heading. **준수 동작을 위반으로 셈.**
4. **계보를 잘못 잡았다.** `bars_half_extents`를 넘기고 surface clearance 1.0 m를 썼는데
   그건 **physical** 계약이다. bounded 계보(=E0/E1/E2)는 `bars_half_extents = None`,
   `clearance = tm.obstacle_clearance = 0.77` m **centre-to-centre**다
   (`navrl_task.py:7873`, `_target_planner_clearance`). 이게 결정적이다: 0.77 m는
   navrl_band 복도 반폭 0.8 m 안에 **일부러** 들어가게 잡힌 값이라 실제 계약은 합법 복도를
   통과하고 physical 계약은 못 통과한다. 잘못된 계약으로 감사하니 합법 복도가 막히면서
   남은 penetration을 전부 만들어냈다.

교훈: **감사는 production call contract를 그대로 재현해야 한다.** 아니면 자기 설정을 잰다.
네 개 중 셋은 그럴듯한 실패처럼 보였고, 덜 의심했으면 target generator 결함으로 발표했을 것이다.

### RNG / reset

- `target_motion.py`에 **난수 호출 0건**(빌드 시 정규식 검증). bounded executor는 RNG를 안 쓴다.
- legacy bounce jitter(H)는 bar contact 조건부로 **global** stream을 소비한다.
- obstacle pose는 `asset_manager.reset_idx`에서 **매 episode** global stream으로 재샘플.
- 따라서 **같은 seed라도 arm이 다르면 bar layout이 다르다.** 이건 **편향이 아니라 pairing 손실**이다:
  분포는 동일하고 2048 ep × 3 seed로 비교한다. 설계를 **distributional matching**으로 기술하고
  paired-layout matching이라고 쓰지 않는다. prereg의 seed-paired BCa는 seed 평균 수준에서
  짝을 짓지 episode layout으로 짓지 않으므로 영향 없다. dedicated generator 도입은
  H가 재현해야 할 historical RNG 거동을 바꾸므로 **하지 않는다**.
- reset: target/pursuer/tracker/history/prev-action/route validity 모두 reset. route manager의
  4개 버퍼는 `valid` gate 뒤에 있고 route mode는 48셀 전부 `off`. speed governor는 per-env
  상태 자체가 없다. → **cross-arm leakage 없음.**

### 48-cell dry preflight

```text
48 cells (4 arms × 4 densities × 3 seeds), 2048 ep/cell, 98,304 episodes
checkpoint present + SHA 검증 통과
strict gate 48/48 MATCHED, confounded 0
arm별로 다른 env 키는 전부 NAVRL_TARGET_* 뿐 (테스트로 강제)
outcome 산출 없음 (dry)
```

### 산출물

```text
docs/audits/target_motion_defect_impact_matrix_2026-09-17.{md,json}
results/target_motion_e0_e2_preflight_2026-09-17/{cell_manifest,contract_comparison,go_no_go,e2_target_validity}.json
tools/audits/{build_defect_impact_matrix,build_e0_e2_cell_manifest,build_go_no_go,audit_e2_target_validity}.py
tests/test_target_motion_defect_impact.py   16개
```

**physics 코드 수정 0건.** push-out / reflection / action semantics / termination / reward /
controller 전부 그대로다. `aerial_gym/` 아래 diff 0.

## 2026-09-18 — Browser arena: interception episode(기본) + capture/timeout termination

브라우저 GT preview가 "무한 following"만 보여줘 MOTAR의 핵심(detection→tracking→pursuit→
close approach→**capture**)을 잘못 표현하던 conceptual bug를 고쳤다. browser visualization
전용 작업. `aerial_gym/`·`resources/`·`configs/` 변경 0.

### 정확한 원인 (재검증 완료)

`arena.js:simulationStep`의 `gt-route-track` 브랜치가 `return;`(구 :902)으로 끝나서 그 아래
`sweptCapture(...,0.5)`와 `episode.age>=30` watchdog에 **도달하지 못했다**. 즉 기본 GT
preview는 outcome 검사를 아예 안 했다. 게다가 `predictedFollowPoint`가 `standoffM=1.55 m`를
target **뒤**에 영구히 두어 조준점이 target에 닿지 않으니 0.5 m capture가 구조적으로 불가능했다.

### 수정

- `simulationStep`을 `stepTarget → stepPursuer → 공통 evaluateEpisodeOutcome → terminal 전환`
  으로 재구성. historical/GT 두 경로가 **하나의** outcome layer를 지난다. capture literal을
  브랜치에 복붙하지 않았다.
- 공통 함수 `Motion.episodeOutcome`을 arena.js와 planner(headless)가 **같은 입력**으로 호출 →
  capture/timeout semantics drift 불가. capture는 swept(스텝 사이 crossing 포착), timeout은
  task episode budget.
- interception 모드: standoff를 **거리의 연속함수**로 감쇠(CLOSE 4.0 m에서 1.55 m → INTERCEPT
  1.2 m에서 0). INTERCEPT phase는 target 자신을 short-horizon 예측해 조준. continuous 모드는
  1.55 m 고정 유지.
- terminal freeze + ~1.5 s hold + **정확히 1회** reset. TIMEOUT/ABORT도 terminal 처리.
- capture radius(0.5 m)·timeout(600×0.1=60 s)은 **연구 task 값**을 viewer.js가 provenance
  주석과 함께 싣고 `tests/test_browser_capture_provenance.py`가 소스에 바인딩.

### hesitation — 느낌 아니라 수치로, 네 원인 분리 (continuous 120런)

| 후보 | 측정 | 판정 |
|---|---|---|
| 10 Hz 클럭 | 30/60/120 FPS 동일 궤적 | **원인 아님** |
| replan | 0.64/s(최대 5.75/s) | 이동 중 발생, 정지 아님 |
| goal handoff | pause **0.035 s** 평균 | 무시 가능 |
| emergency hold | 7.7 tick/600 = **1.28%** | 지배적, 안전장치 → 유지 |

goal handoff pause가 이미 0.035 s라 prefetch rewrite는 fail-closed를 위험에 빠뜨리면서
얻는 게 없어 **구현하지 않았다**(brief의 "확인되면" 조건부). 10 Hz는 hesitation 원인이 아니다.

### 검증

- **continuous before/after 완전 동일** — 모든 metric(goal transition/handoff/dwell/stall/
  emergency hold/replan/route switch) 일치. 추적 데모 byte-for-byte 보존.
- interception 120런: episode 676 종료 / **capture 676 / timeout 0**, time-to-capture 8.8 s,
  closest 0.39 m(<0.5 m). terminal-correctness 5종(무근거 capture/누락 capture/terminal 중
  이동/reset 횟수/stale state) 전부 0.
- hard invariant 11종 **세 매트릭스 모두 ALL ZERO**.
- Node 7종 + headless WebGL + provenance/doc python 테스트 PASS.
- raw: `results/browser_interception_v1_2026-09-18/`, 문서: `docs/status/interception_episode_2026-09-18.md`.

### evidence boundary

"Browser interception preview mirrors the task termination semantics, but is not PPO or
PhysX performance evidence." 48-cell 사전등록 평가·정책·checkpoint·reward 미변경.

## 2026-09-18 — Browser termination provenance 정리 + GT_BROWSER_EPISODE_V1 FROZEN

browser 작업을 마무리하고 H/E0/E1/E2 preflight로 복귀했다. GPU/PPO 실행 없음.

### 문제: provenance source가 분산돼 있었다

termination 값(0.5 / 600 / 0.1)이 **세 곳에 literal**로 있었다 — `viewer.js`, `arena.js`,
`validate_gt_browser_tracking.js`. 값은 맞았지만 단일 출처가 없었다. `status.json`은
`generated_at=2026-09-08`의 old snapshot이라 termination field가 없었고, harness는 fallback을
쓰고 있었다.

`status.json`을 그냥 regenerate하면 `latest_run`·`active_run`·run summary 같은 **무관한
live field가 함께 바뀐다**. 그래서 하지 않았다.

### 해결: static contract를 dynamic snapshot과 분리

```text
docs/status/status.json                  DYNAMIC dashboard snapshot (active/latest run, 요약)
docs/status/research_task_contract.json  STATIC task contract (termination + stable geometry)
```

`tools/build_research_task_contract.py`가 **research source에서 읽어** 생성한다:

| 값 | 바인딩 |
|---|---|
| `success_radius_m` 0.5 | `navrl_task_config.py: success_radius` |
| `episode_len_steps` 600 | `train_navrl_v2_search.sh: NAVRL_EPISODE_LEN_STEPS` |
| `rl_step_dt_s` 0.1 | `base_sim_config.dt(0.01)` × `navrl_bars_env.num_physics_steps_per_env_step_mean(10)` — **유도**, 단언 아님 |
| arena/placement | 같은 launcher의 `NAVRL_ARENA_*` / `NAVRL_PLACEMENT_*` |

output에 source path·git commit·source SHA-256 포함. `--check` 모드가 committed contract와
source의 drift를 검사(provenance 필드는 제외, 계약 본문만).

**fail closed**: 바인딩 regex가 안 맞으면 `ContractError`로 생성 거부. silent default 없음.

### 소비자 통합

page(fetch, malformed면 부팅 거부) / arena(configure로 주입, `terminationFromContract` 노출) /
harness(contract 못 읽으면 실행 거부) / tests 전부 이 한 파일에 bind. `arena.js`의 literal은
**explicitly labelled dev fallback**으로만 남겼고 production 경로에서는 사용 0회.
`update_status_snapshot.py`에 넣었던 termination field는 **되돌렸다**(dynamic-only 유지).

### Public terminology — UI label만

```text
CHASE→TRACKING  CLOSE→CLOSE APPROACH  INTERCEPT→FINAL APPROACH
CAPTURED→APPROACH COMPLETE  TIMEOUT→TIMEOUT  ABORT→RESET / ABORT
```

**internal state name·`success_radius`·`capture`·historical record는 rename하지 않았다.**
테스트가 양쪽을 강제한다(label map 존재 + planner/motion의 internal name 보존).

### 검증

- `tests/test_browser_capture_provenance.py` 23개(기존 11 → 확장): contract가 source와 일치,
  `rl_step_dt`가 유도값과 일치, 생성기 `--check` 통과, 소비자 fail-closed, dev fallback 라벨링,
  status.json에 termination field 누출 없음, UI label 매핑, internal name 보존.
- Node 7종 + headless WebGL PASS(새 fetch 부팅 경로 실브라우저 확인).
- browser 120런 재측정(contract-bound): interception **676 episode / 676 capture / 0 timeout**,
  continuous 포함 **hard invariant 16종 전부 0**.

### GT_BROWSER_EPISODE_V1 = FROZEN

`docs/status/gt_browser_episode_v1_freeze_2026-09-18.md`. continuous 계약 / close-approach
episode 계약 / termination provenance / public terminology 동결. planner parameter
(standoff, close·final-approach threshold, prediction horizon, A* resolution)는 이제
prereg나 amendment 없이 조정하지 않는다. browser engineering metric은 research result
table에 넣지 않는다.

### 연구 preflight 복귀 (GPU 미실행)

- defect matrix 재확인: **TYPE-B 0건**, `E2_UNAFFECTED_BY_D1 = TRUE`(AST 재도출).
  arm 영향 `H: D1,D3,D6,D9` / `E0,E1,E2: D3,D6,D9`.
- 48-cell dry preflight: **48/48 MATCHED**, confounded 0, checkpoint SHA 검증 통과.
- E2 validity: **PASS**(navrl_band, production bounded 계약 0.77 m centre-to-centre).
- Go/No-Go: 8개 기준 중 `git_tree_clean` 외 전부 PASS → 커밋 후 재생성.

```text
GPU_EVALUATION = READY_FOR_USER_AUTHORIZATION (자동 실행 안 함)
RETRAINING     = BLOCKED_PENDING_EVALUATION
```

---

## 2026-09-18 — External quantitative positioning (CPU/docs only, GPU 격리)

GPU에서 H/E0/E1/E2 frozen-policy evaluation이 도는 동안, **완전히 분리된 worktree**
(`paper/quantitative-positioning-20260918`, base `origin/main` = `096eee5`)에서 문헌 정량
positioning만 수행. GPU worktree 변경 0, CUDA workload 0, result-dir write 0.

### 해결한 gap

기존 사이트는 within-MOTAR 수치 비교(Table 3)와 published-system **정성** 관계(Table 4)는
보여줬지만 **external reported numerical positioning**이 사실상 없었다. 이번에 3-layer 구조로
채웠다: Layer A(외부 보고값) / Layer B(MOTAR 자체 측정) / Layer C(matched comparison, **비어 있음**).

### External ledger — 13 works, 45 rows

`docs/literature_quantitative_ledger_2026-09-18.json`. **34 rows에 값, 11 rows는
`NOT_EXTRACTED`.** source: primary_paper 42, official_code 3, third_party_benchmark 0.
12 works가 사이트 10행을 채우고(NavRL/NavRL++, YOPO/YOPOv2-Tracker가 각각 한 행),
Fast-Tracker 2.0은 screened-not-retained로 분리 기록.

검증 과정에서 **기존에 후보로 적어둔 숫자 여러 개가 정정됐다**:

| 주장 | 검증 결과 |
|---|---|
| OPEN "100% capture rate" | simulation only, Random/Passage(OOD)만 1.000, **Wall은 0.987**. 3 pursuers vs 1 evader, capture radius 0.3, 300 episodes. **입력이 privileged relative state + LOS mask — 카메라 없음.** real-world capture rate는 미발표 |
| FlowPilot "8 m/s" | **commanded**이지 achieved 아님. 달성된 sim peak는 6.14 m/s |
| FlowPilot "5.5 m/s real clutter" | real·achieved 맞지만 forest **sparse 구간** peak. indoor cluttered는 3.8 / 3.1 m/s |
| FlowPilot "<18 ms" | Table II "Total inference latency" 16.294 ms(max 17.055). **MPC 2.384 ms는 별도 행** — abstract의 "full perception-to-action" 표현이 더 넓다 |
| YOPO RK3566 INT8 ~20 ms | **official_code(README master)로 확인**. 단 paper 본문은 paywall + arXiv 없음 → paper-internal 값 전부 `NOT_EXTRACTED` |
| MAD 9.66 m/s | **abstract에만 존재**, 본문 미대응. 본문 최대는 corridor 6.37 m/s |

`NOT_EXTRACTED`가 많은 건 실패가 아니라 기록이다. Elastic Tracker Fig. 8(c)
(out-of-FOV / too-near / occlusion 분해)와 YOPOv2-Tracker Fig. 10B success rate는
**bar chart·plot이라 텍스트에 수치가 없어** 추정하지 않고 그대로 남겼다.

### 가장 쓸모 있는 positioning 사실

**Elastic Tracker 결론이 "tracking escaping target"을 future work로 명시**한다. 즉 obstacle-aware
자율 evader는 고전 tracking 계열의 **평가 밖 영역**이다. 이 계열의 target은 전부 cooperative
(marker 부착 / position broadcast / GT future trajectory oracle). MOTAR의 TM-E2는
pursuer-independent obstacle-aware라서, matched comparison은 arena만이 아니라 **target 자체를
고정**해야 한다.

### MOTAR 내부 수치 — 전부 source-bound

`docs/quantitative_positioning_registry.json`에 11개 항목. 10개 수치를 **인용한 result 파일에서
실제로 grep 되는지 검증**했고, 그 검증을 테스트로 고정했다. P9 perception error가 frozen policy에
주는 비용 **−4.57 pp**(3개 training-seed campaign 전부 동일, CI가 0 제외)를
`preregistration_p10_seed_replication`에서 찾아 Layer B에 추가.

`target_motion_generalization` 행은 **`RESULT_PENDING`** — GPU 48셀이 끝나고 integrity PASS +
raw manifest freeze 전에는 값이 들어갈 수 없게 테스트로 막았다.

### 새 파일

- `docs/literature_quantitative_ledger_2026-09-18.json` (기계 판독), `..._positioning_2026-09-18.md` (생성물)
- `docs/quantitative_positioning_registry.json`, `docs/paper_claim_evidence_matrix_2026-09-18.md`
- `docs/external_matched_baseline_readiness_2026-09-18.md`, `docs/paper_evidence_outline_2026-09-18.md`
- `tools/build_literature_positioning_doc.py` (`--check`), `tools/build_quantitative_positioning_figure.py` (`--check`)
- `docs/assets/paper/quantitative-positioning-2026-09-18.svg` (Figure 9)
- `tests/test_quantitative_positioning.py`, `test_external_numeric_sources.py`, `test_site_quantitative_positioning.py`

MD 본문과 SVG는 **손으로 쓰지 않고 JSON에서 생성**한다. 사이트는 6.2 Quantitative positioning
신설, 기존 6.2→6.3 / 6.3→6.4, Table 4 신설로 4→5 / 5→6 재번호.

### 도구 버그 2건 (기각된 가정 포함)

- `build_quantitative_positioning_figure.py`: 첫 판 matrix가 viewBox를 넘었다(마지막 열 x=1592,
  row rule 1632, MOTAR rect 1668 > 1600). **"XML로 파싱되면 맞다"는 가정 기각** — overflow SVG도
  정상 파싱되고 오른쪽만 조용히 잘린다. bounds guard 추가 후 실제 범위 x 60..1536 / y 56..852.
- `tests/test_quantitative_positioning.py`: 금지어 검사 초안이 "not이 한 줄에 있으면 통과"라
  `"outperforms X, but not in real flight"`를 놓쳤다. 부정어가 **용어 앞 120자 이내·마침표 없이**
  올 때만 면제하도록 수정. 세 테스트 모두 심어놓은 위반으로 **negative test** 확인.

### 검증

`tests.test_quantitative_positioning` 9 / `test_external_numeric_sources` 7 /
`test_site_quantitative_positioning` 10 전부 PASS. docs·site 관련 33개 모듈 458 tests 재실행 →
남은 FAIL 2건은 **내 변경과 무관**(참조 파일 교집합 0): `test_result_manifest`는 git 미추적
`results/*` 디렉터리가 새 worktree에 없어서, `test_navrl_corrected_nonoverlap_route_gate`는
tools import 문제. error 32건은 base python에 torch/trimesh 없음.

`test_research_overview`의 figure 수(9→10), image(7→8), figcaption(9→10)과
heading split 참조는 **내 변경이라 같이 갱신**했다.

### 환경 관찰 (조치 안 함)

디스크 `/` **100% (47M free)**. 원인은 `/tmp`의 과거 세션 임시 디렉터리 ~4.7G와 conda
`pkgs/` 6.9G(전부 extracted, tarball 0 → 삭제 위험). **평가 산출물은 셀당 0.1 MB, 남은 27셀에
약 2 MB만 필요**하므로 진행 중인 GPU run은 위험하지 않다고 판단. 남의 임시 디렉터리는
임의로 지우지 않았다. 사용자 판단 필요.

```text
GPU_EVALUATION = RUNNING (별도 worktree, 이 작업과 무관)
CLASS_A_EXTERNAL = 0 (변동 없음)
RETRAINING = BLOCKED_PENDING_EVALUATION
```

---

## 2026-09-19 — H/E0/E1/E2 frozen-policy 평가 완주 (초기 판정, 아래 정정 항목 참조)

사용자 승인 하에 48셀 매트릭스 실행 완료. frozen `ep25000+riskcap`
(SHA `f702213936…`, 실행 직전 재검증 일치). 4 arms × 4 densities(70/115/160/205) × 3 seeds
(4101–4103) × 2048 episodes = **98,319 episodes**, wall 11,347 s. 학습은 하지 않았다.

### 8단계 게이트

`stage1 integrity PASS`(48/48, nonce 전부 고유) · `stage2 target validity PASS` ·
`stage3 contract equivalence PASS` · stage4/5/6 recorded · stage7 computed ·
**stage8 = `NO_RETRAIN_NEEDED`**. 분석 전에 `RAW_MANIFEST.json`으로 raw 동결.

### arm별 결과 (seed 평균)

| arm | capture | crash | timeout | closest_nocrash |
|---|---:|---:|---:|---:|
| E0 static | 84.31% | 8.58% | 7.04% | 1.85 m |
| E1 cv | 85.07% | 10.49% | 4.41% | 1.24 m |
| **H historical (in-dist ref)** | **87.89%** | **9.50%** | **2.61%** | **0.90 m** |
| E2 obstacle-aware | 89.22% | 9.61% | 1.17% | 0.61 m |

### H 대비 (seed-paired BCa95, 20000 resamples)

| arm | Δcapture | BCa95 | 0 제외 |
|---|---:|---|---|
| E0 | **−3.58 pp** | [−4.04, −3.29] | 예 |
| E1 | **−2.82 pp** | [−3.53, −2.44] | 예 |
| E2 | **+1.33 pp** | [+1.15, +1.50] | 예 |

**세 arm 모두 CI가 0을 제외**한다. 당시 분석 도구는 5 pp 문턱으로 `materially_degraded = false`,
verdict `NO_RETRAIN_NEEDED`를 냈다. **그 5 pp는 사전등록된 것이 아니었다 — 같은 날 아래 항목에서
정정한다.** 어느 쪽이든 "차이가 없다"가 아니라
**"차이는 실재하지만 작다"**가 정확한 표현이다.

### E0/E1/E2 상호 대비 (분석 도구가 빠뜨려 별도 계산, `contrasts_within_E_arms.json`)

capture: E1−E0 **+0.76 pp** [+0.51,+0.90] · E2−E0 **+4.91 pp** [+4.34,+5.36] ·
E2−E1 **+4.16 pp** [+3.53,+4.70]. 전부 0 제외.

### 핵심 발견 — 가설 기각: "정지 표적이 가장 쉽다"는 **틀렸다**

네 지표가 전부 같은 순서다: **E0 < E1 < H < E2**. 즉 **표적이 느릴수록 frozen policy가 나쁘다.**
정지 표적(E0)이 최악이고, 장애물 회피까지 하는 E2가 최고다.

메커니즘은 관측 쪽에 있다. step-weighted target visible fraction:

| arm | overall | capture | crash | timeout |
|---|---:|---:|---:|---:|
| E0 | 0.2236 | 0.3444 | 0.0199 | **0.0015** |
| E1 | 0.2536 | 0.3355 | 0.0788 | 0.0058 |
| H | 0.2932 | 0.3557 | 0.0853 | 0.0075 |
| E2 | 0.3285 | 0.3638 | 0.1319 | 0.0355 |

visibility가 capture 순서와 단조 일치한다. 결정적으로 **E0의 timeout episode에서 표적 가시율이
0.0015** — 사실상 전혀 보이지 않는다. 정지 표적은 한 번 놓치면 스스로 시야로 돌아오지 않으므로
재획득이 일어나지 않고 timeout(7.04%, H의 2.7배)으로 끝난다. E0의 closest_nocrash 1.85 m는
success_radius 0.5 m에 한참 못 미친다 — 접근 자체를 못 한다.

밀도 상호작용도 있다(F1): 70 bars에서 arm 간 격차가 가장 크고(E2 93.9% vs E0 87.3%)
205 bars에서 거의 수렴한다(H 82.0 / E2 82.8 / E0 80.1 / E1 79.0). 고밀도에서는 장애물 난이도가
표적 운동 효과를 덮는다.

### D1 격리 경험적 확증

48셀 전부에서 E0/E1/E2의 wall/bar reflection이 **정확히 0.0**, H만 비영(bar_reflection_any_rate
0.00195). AST로 주장했던 "D1은 H에만 존재"가 런타임 데이터로 확인됐다.

### 도구 버그 2건 (둘 다 내 쪽, 평가 데이터는 정상)

- `verify_canary.py`: `(x or -1)`이 E0의 정당한 `target_speed_max_mps=0.0`(falsy)을 FAIL시켜
  캐너리 게이트가 거짓 실패했다. None-safe 비교로 수정 후 4셀 전부 PASS.
- `analyze_arms.py` stage5: strata 집계가 `successes`만 읽는데 task export가
  `distance`/`speed`는 `successes`, `initial_target_bearing`은 **`captured`**로 내보낸다.
  그 결과 bearing capture_rate가 4개 arm 전부 **0.0으로 조용히 계산**됐다(전체가 ~85%인데).
  두 키를 모두 받고 **둘 다 없으면 raise**하도록 고친 뒤 재실행. 수정 후 bearing은
  0.838–0.900으로 정상이고 좌/우 비대칭은 없다.
  **"XML/JSON이 파싱되면 값도 맞다"는 가정 기각** — 스키마 불일치는 조용히 0을 만든다.

### 보고해야 할 편차 3건

1. `HEAD == origin/main` 게이트 미충족. HEAD `ae286e5`(평가 런처 추가 커밋 1개)가 origin/main
   `096eee5`보다 앞선다. fast-forward push를 시도했으나 **환경 permission classifier가 차단**했고
   우회하지 않았다. 셀 receipt마다 정확한 commit SHA가 기록돼 무결성은 보존된다. **사용자 push 필요.**
2. n=3에서 sign-flip permutation은 2³=8 배열뿐이라 최소 양측 p가 **0.25**(Holm 후 0.752).
   어떤 대비도 p<0.05에 도달할 수 없다. 추론은 BCa95 CI가 담당하며, permutation p를
   "유의차 없음"으로 읽으면 안 된다.
3. 사전등록 primary인 `min_relative_distance_m`은 bulk export에 없고
   `closest_nocrash_mean_m`(무충돌 조건부)만 있다. 조건부 형태로 보고한다.

### 산출물

`results/target_motion_e0_e2_evaluation_2026-09-18/`: 48 cell 디렉터리(result+receipt+log),
`RAW_MANIFEST.json`, `analysis_report.json`, `contrasts_within_E_arms.json`,
`figures/F1..F4.png`.

```text
RETRAINING = NOT_AUTHORISED (NO_RETRAIN_NEEDED)
PPO_TRAINING_STARTED = false
```

---

## 2026-09-19 — 정정: 5 pp 문턱은 사전등록이 아니었다 + canonical result package

위 항목의 판정 근거를 감사한 결과 **두 가지를 철회**한다. GPU는 재실행하지 않았고 PPO training도
시작하지 않았다. raw artifact는 immutable이며 **144/144 파일이 `RAW_MANIFEST.json`과 일치**한다.

### 철회 1 — "사전등록 5 pp materiality threshold"는 존재하지 않는다

| 검색 | 결과 |
|---|---|
| `git log --all -S"material_threshold"` | **0 commits** |
| `git log --all -S"NO_RETRAIN_NEEDED"` | **0 commits** |
| prereg §6 Decision rule (`096eee5`, sha256 `7d8744c4…`) | validity gate / confounding / CI 비교 / deployment 확장 금지 **4개뿐. 효과크기 문턱 없음, retraining 어휘 없음** |
| Amendment 1 §A1.3 | arms·densities·seeds·cells·episodes/cell·CI method·seed aggregation·multiple comparison 고정. **materiality 문턱 없음** |

5 pp는 이번 분석 세션에서 내가 쓴 untracked 도구(`analyze_arms.py`, `material_threshold = 0.05`)가
도입한 것이다. **사전등록을 소급 수정하지 않았고**, 5 pp는 `POST_HOC DECISION CONTEXT`로만 남긴다.

**판정을 좁힌다**: `NO_RETRAIN_NEEDED` → **`NO_RETRAINING_JUSTIFIED_FOR_E2_TARGET_MOTION_SHIFT`**.
근거는 문턱이 아니라 측정된 부호다 — E2는 H 대비 **+1.33 pp**(BCa95 [+1.15,+1.50], 3/3 seed 양수)로
저하되지 않았다. E0 −3.58 pp / E1 −2.82 pp는 **실재하는 감소**이며, 이를 material/immaterial로
분류할 사전등록 기준이 없으므로 pass/fail이 아니라 측정값으로 보고한다.

### 철회 2 — `closest_nocrash_mean_m`을 primary로 쓰지 않는다

Amendment 1 §A1.2가 primary로 올린 `min_relative_distance_m`은 **기록되지 않았다**.
`navrl_task.py:9745-9746`이 `ep_min_goal_dist`를 **non-crash episode에 대해서만** 누적하고
전체 episode 누적기는 어디에도 없다. per-episode record도 export되지 않는다.
→ `min_relative_distance_m = NOT_RECORDED`, `closest_nocrash_mean_m`은
`POST_HOC_CONDITIONAL_DIAGNOSTIC`로 재분류(결과 조건부 선택이므로 대체재가 아니다).

### 98,319 − 98,304 = +15의 원인 규명

**vectorised tail overshoot.** `navrl_task.py:9750-9751`의 정지 조건이
`if total >= self._progress_log_interval`이고 이 검사는 **vectorised step마다 한 번**, 그 step에서
끝난 모든 env를 합산한 뒤 평가된다. 128 env에서 2047에 있던 카운터는 두 env가 같은 step에
종료하면 2049가 된다. 분포는 0:35셀 / +1:11셀 / +2:2셀. 이론상 최대 overshoot은 `num_envs-1 = 127`.

기각한 원인: canary 오염(canary 4셀 중 3셀이 excess 0), 중복 terminal record(48/48에서
outcome triple == actual), resume 중복(셀 단위 skip이므로 +2048이지 +1이 아님).

**A1.3의 근거가 실현되지 않았다**: "2048로 고정하면 tail 비대칭이 구조적으로 사라진다"고 적었지만
구현은 target을 **cap하지 않고 `>=`로 비교만** 하므로 비대칭이 남는다. 이건 진짜 protocol deviation이다.

**영향은 유계**: 15개가 전부 capture였다/전부 실패였다고 가정한 최악 envelope가
arm별 **최대 0.018 pp**로, 가장 작은 효과(0.76 pp)보다 두 자릿수 작다. 순서·부호·결론 불변.

exact-2048 view는 **구성 불가**(`NOT_CONSTRUCTIBLE`) — bulk export에 per-episode record가
전혀 없다(episode_id/env_id/배열 없음). 재실행 없이는 만들 수 없으므로 **합성하지 않았다.**

### canonical 재계산 — 예비 보고와 숫자는 동일

| arm | capture | crash | timeout |
|---|---:|---:|---:|
| E0 static | 84.31% | 8.58% | 7.04% |
| E1 CV | 85.07% | 10.49% | 4.41% |
| H (in-dist ref) | 87.89% | 9.50% | 2.61% |
| E2 obstacle-aware | 89.22% | 9.61% | 1.17% |

12개 capture 대비 전부 3/3 seed 부호 일치. n=3에서 permutation 최소 p가 0.25이므로
**"statistically significant"라고 쓰지 않는다** — effect size와 seed 일관성만 말한다.

visibility는 pooled step-weighted(`visible_steps/observation_steps`)로 재계산했다:
E0 0.2202 / E1 0.2502 / H 0.2889 / E2 0.3215. 예비 보고는 cell 평균이라 0.003–0.010 높았다
(순서는 동일). **E0의 timeout episode 가시율 0.0016**이 메커니즘의 핵심이다.

### 도구 버그 1건 추가 (stage5 strata)

task export가 `distance`/`speed` strata는 `successes`, `initial_target_bearing`은 `captured`로
내보내는데 전자만 읽어 **bearing capture_rate가 4개 arm 전부 0.0으로 조용히 계산**됐다.
두 키를 모두 받고 **둘 다 없으면 raise**하도록 수정 → 0.838–0.900, 좌우 비대칭 없음.

### 산출물

`results/target_motion_e0_e2_2026-09-18/`: `RAW_MANIFEST.json`, `episode_count_audit.json`,
`primary_2048_manifest.json`, `canonical_summary.json`, `seed_effects.csv`,
`statistical_sensitivity.json`, `figures/F1..F4.png`.
`docs/audits/target_motion_protocol_deviations_2026-09-19.md`,
`docs/results/target_motion_generalization_2026-09-19.{md,json}`,
`tools/build_target_motion_result_doc.py`(`--check`), `tools/build_target_motion_figures.py`,
`tests/test_target_motion_result_package.py`(22 tests PASS).

```text
VERDICT = NO_RETRAINING_JUSTIFIED_FOR_E2_TARGET_MOTION_SHIFT
5PP_THRESHOLD = NOT_PREREGISTERED (post-hoc decision context)
min_relative_distance_m = NOT_RECORDED
PPO_TRAINING_STARTED = false
GPU_RERUN = none
```

---

## 2026-09-19 (2) — paper evidence spine + external baseline 선정 (CPU/docs only)

frozen target-motion 결과는 **건드리지 않았다**. GPU 실행 0, PPO training 0,
`aerial_gym/`·`resources/`·`configs/` 변경 0. raw 144/144 파일 불변 재확인.

### 새 발견 — 기존 frozen 데이터만으로 메커니즘이 더 선명해졌다

`first_acquisition` 블록이 export에 이미 있었다(시뮬레이션 재실행 없음). arm × outcome으로
집계한 결과:

| arm | class | never_acquired | first_visible_step | vis→hid/ep |
|---|---|---:|---:|---:|
| E0 | timeout | **95.42%** | 565.5 | 0.110 |
| E1 | timeout | 83.01% | 548.4 | 0.415 |
| H | timeout | 84.11% | 551.7 | 0.371 |
| E2 | timeout | 84.38% | 454.9 | 0.316 |
| E0 | crash | **78.05%** | 80.2 | 0.374 |
| E1 / H / E2 | crash | 60.69 / 61.74 / 54.38% | 77.5 / 63.1 / 62.2 | 1.049 / 1.078 / 1.302 |

**E0 timeout episode의 95.42%에서 표적을 단 한 번도 획득하지 못했다.** 이건 기존 visibility
fraction이 시사하던 "놓치고 못 되찾는다"와 다른 진술이다 — 실패가 **first contact** 단계에 있다.
capture에서는 네 arm 모두 never_acquired ≤ 0.07%이고 대신 **획득 속도**로 갈린다
(E2 58.0 < H 60.9 < E0 66.1 < E1 70.2 step). fused와 camera 획득이 모든 행에서 정확히 일치 —
camera가 binding source다.

**여전히 association이다.** mediation/counterfactual 실험은 하지 않았고 승인되지도 않았다.

### 재획득 지표 감사 (§5)

```text
visible→hidden transitions      = RECORDED_DIRECTLY (navrl_task.py:5525, 한 방향만 셈)
hidden→visible / reacquisition  = DERIVABLE (종료 시 가시상태 미기록 → episode당 ±1 bound)
loss duration / max / track age = NOT_RECORDED
visibility before capture/timeout = RECORDED_DIRECTLY
```
aggregate가 지탱하지 못하는 건 복원하지 않았다.

### External baseline 선정

6 후보 전부 감사. **MATCHABLE = 0** — 전부 최소 한 축이 불일치라 미래 비교는 구조적으로
`PARTIALLY_MATCHED`다.

```text
PRIMARY   = Elastic Tracker   (PARTIALLY_MATCHABLE)
SECONDARY = NavRL             (architectural reference)
OPEN      = ARCHITECTURAL_ONLY — privileged state + multi-agent 둘 다 load-bearing
YOPOv2-Tracker = BLOCKED — repo가 placeholder
```

Elastic Tracker를 고른 이유는 성능이 아니라 **계약 적합성 + 재작성 최소**: 학습이 필요 없는
classical planner(GPU 0), 공개 arena 42×40×5가 MOTAR 40×40×3에 가깝고, released target이
global map을 쓰는 obstacle-aware 드론이라 TM-E2 궤적 replay가 재설계가 아닌 치환이다.
그리고 **MOTAR가 스스로 답하지 못하는 질문**(학습 정책이 유능한 고전 추적기 대비 값을 하는가)을
답한다. NavRL은 구현은 제일 가깝지만 표적을 추적하지 않아 moving goal 재학습이 필요하다.

### 문서

`docs/paper_evidence_spine_2026-09-19.md`(C1–C7, 각 항목에 "증명하지 못하는 것" 포함),
`paper_claim_evidence_matrix_2026-09-19.md`(10 axis, parity 전부 NO DIRECT MATCH),
`paper_outline_2026-09-19.md`(Q1/Q2/Q3 + contribution 5개, 전부 수치 포함),
`paper_figure_plan_2026-09-19.md`(6개, Fig2·Fig3만 미생성 — **새 실험 불필요, 플롯 작업**),
`external_baseline_selection_2026-09-19.{md,json}`,
`preregistration_external_matched_baseline_draft_2026-09-19.md`(**DRAFT, 미실행**),
`docs/results/target_motion_visibility_reacquisition_audit_2026-09-19.{md,json}`(생성기 `--check`).

### 테스트 가드 확장

금지어 가드가 신규 paper 문서 7개를 **스캔하지 않고 있었다**. 목록에 추가하자 내가 쓴
`external_baseline_selection`의 "worse than having no baseline"을 잡아내 표현을 고쳤다.
가드를 푸는 대신 문서를 고쳤다.

### 다음 결정

```text
B. External matched baseline = 다음 실험으로 최고 가치
```
내부 증거(C1–C7)는 이미 source-bound로 충분하고, Elastic Tracker는 **GPU 학습 없이** 공정하게
port 가능하다. 단 어떤 후보도 MATCHABLE이 아니므로 결과는 Class A가 아니라 `PARTIALLY_MATCHED`다.
n=3은 ordering 주장(12개 대비 전부 3/3 부호 일치)을 막지 못하므로 D는 아니고,
mechanism은 이번 감사로 증거가 늘어 C의 긴급도가 내려갔다. **실행하지 않았다.**

```text
NEW_GPU_EVALUATION = NO      PPO_TRAINING = NO
REWARD/CONTROLLER/TARGET 수정 = NO
CLASS_A_EXTERNAL = 0 (변동 없음)
```

---

## 2026-09-20 — a4badde push + Elastic Tracker B0: `UPSTREAM_REPRODUCTION_FAIL` (환경)

승인된 두 건만 수행. MOTAR GPU 실행 0, PPO training 0, `aerial_gym/`·`resources/`·`configs/` 변경 0.
frozen target-motion 결과 불변.

### 1. push

`58d5835..a4badde` 일반 fast-forward. force/reset/rebase 없음. 이후 HEAD == origin/main,
tree clean, `check_public_docs.py` PASS.

### 2. B0 = UPSTREAM_REPRODUCTION_FAIL

```text
repository 0a302a2a9cc8b733e74941fdd4af3fb449447bea (main, 2023-06-16)
license    GNU GPL v3
clone      2026-09-19T15:28:27Z, /home/fair/workspaces/external_baselines/ (MOTAR 트리 밖)
```

**빌드 불가 — 원인은 환경이지 baseline 결함이 아니다.** ROS 1 미설치(`/opt/ros` 없음),
`sudo -n` 비밀번호 요구로 설치 불가, 디스크 97%(3.5G)에 `ros-noetic-desktop-full` ~3.0G.
우회 시도하지 않았다. 알고리즘이 아예 실행되지 않았으므로 PARTIAL이 아니라 FAIL이다.
**성능 수치는 한 줄도 기록하지 않았다.**

게이트에 따라 **B1은 착수하지 않았다**(B1은 B0 PASS/PARTIAL 이후에만 허용).

### 3. 라이선스가 통합 모드를 결정했다

**Elastic Tracker GPL-3.0 vs MOTAR BSD-3-Clause.** vendoring하면 결합저작물에 GPL-3 의무가
붙는다. 따라서 `EXTERNAL_DEPENDENCY_ONLY`가 선호가 아니라 **요구사항**이다.
MOTAR/MOTAR-public 어디에도 반입하지 않았다.

### 4. 가장 중요한 발견 — public simulation은 visual tracking이 아니다

`simulation1.launch`가 `target_ekf_sim_node`의 `~yolo` 입력을 **`/target/odom`(표적의 GT
odometry)** 로 remap한다. 노드는 이를 `nav_msgs::Odometry`로 받아 표적의 **참 위치·자세를 그대로**
EKF에 넣는다.

| | `target_ekf_node`(실제) | `target_ekf_sim_node`(공개 시뮬) |
|---|---|---|
| 입력 | `object_detection_msgs::BoundingBoxes` | `nav_msgs::Odometry` |
| 거리 추정 | bbox 높이에서 `depth = 0.7/height*fy_` | 추정 없음 — GT |
| 루프 내 perception | 있음 | **없음** |

게다가 **`check_fov_` 기본값이 `false`**(`target_ekf_sim_node.cpp:20`)이고 `simulation1.launch`는
`check_fov`를 설정하지 않는다(`pitch_thr`만 설정). 즉 문서화된 흐름에서 planner는 FOV 검사도
occlusion 검사도 없이 표적 참값을 연속으로 받는다. `check_fov`를 켜도 GT 위치에 대한 기하학적
frustum 검사(640×480, fx 346.74, depth gate 0.1–5.0 m)일 뿐 perception 모델이 아니다.

→ **공개 시뮬레이션은 privileged oracle target state를 준다. visual target tracking이라고 부르면 안 된다.**
planner 목적함수의 "visibility guarantee"는 가시성을 *유지하도록 계획*하는 것이지 가시성을
*감지*하는 것이 아니다.

**향후 비교에 대한 함의**: MOTAR는 측정된 perception error가 섞인 sensor-only 증거를 쓰고
Elastic은 표적 참값을 쓰면 어느 방향으로도 공정하지 않다. 기존 4개(action space, vehicle model,
target sensing, simulator) 외에 **일급 unmatched 차원으로 선언**하거나 표적 스트림을 열화시켜야
하며, 후자는 그 자체로 baseline 수정이므로 선언 대상이다. 이건 B1이 분류할 사안이고 B1은 미승인이다.

### 5. 예상 패치 (빌드로 확인한 것 아님 — 소스 판독)

- P-1 CUDA arch: `local_sensing/CMakeLists.txt`가 `ENABLE_CUDA true` + `sm_61`(Pascal), 이 머신은
  **sm_86**. README도 "remember to change the CUDA option"이라고 명시.
- P-2 `vikit_ros`, `svo_msgs` 미vendored (나머지 비표준 의존성은 전부 vendored).

**패치는 작성·적용하지 않았다.** upstream은 pinned commit과 byte-identical.

### 6. 분류 유지

```text
Elastic Tracker = PARTIALLY_MATCHABLE  (상향도 하향도 아님)
```
replay 가능성을 입증하지 않았으므로 올리지 않고, baseline 자체의 치명적 비호환을 발견한 것도
아니므로 `BLOCKED`으로 내리지도 않는다. 실패한 것은 이 머신의 ROS 1 빌드 능력이다.

### 7. 문구 정정 (숫자 불변)

"static arm was hardest" → "the static arm produced the lowest capture rate and the highest timeout
rate under the frozen policy". "earns its keep" → "exhibit different success, collision and failure
profiles under partially matched scenarios". 결과 수치는 하나도 바꾸지 않았다.
금지어 가드에 B0 문서도 추가.

```text
B0 = UPSTREAM_REPRODUCTION_FAIL (environmental)
B1..B5 = NOT AUTHORISED / NOT STARTED
NEW_GPU_EVALUATION = NO   PPO_TRAINING = NO
```

---

## 2026-09-21 — 7fb547d push + B0 환경 복구 (여전히 FAIL, 블로커는 sudo 하나)

승인 범위만 수행. MOTAR GPU 실행 0, PPO training 0, 과학적 결과 수정 0,
`aerial_gym/`·`resources/`·`configs/` 변경 0.

### 1. push

`a4badde..7fb547d` fast-forward. force/reset/rewrite 없음. HEAD == origin/main, tree clean.

### 2. 디스크 3.1G → 6.6G

두 군데만 건드렸고 둘 다 안전성이 검증된다:
- **1.16 GB 이번 세션 내 산출물** — MOTAR-public 클론(이미 push됨, remote에 전부 있음)과
  public release candidate 스냅샷(`build_public_release_candidate.py`로 재생성 가능).
- **2.33 GB conda 미참조 패키지** — 내 판단이 아니라 `conda clean --packages`가 "어떤 env도
  참조하지 않는다"고 판정한 것.

**손대지 않은 것**: `datasets/`(34G), `results/`(3.1G, frozen raw 포함), `aerial_gym/`(3.2G),
`detector_runs/`, `tensorboard_archive/`, 이전 release candidate, Cursor state.vscdb(1.6G, 계속 증가),
타 세션 `/tmp` 디렉터리.

conda 조작 후 `aerialgym` env 무결성 확인: torch 2.4.1+cu121 CUDA available, numpy 1.24.4,
matplotlib 3.7.5, MOTAR 테스트 32건 green.

6.6G − 약 3G 설치 = **약 3.6G 여유**. 이전의 수백 MB 여유와 다르다.

### 3. 의존성 감사 — 이전 기록을 정정한다

- `local_sensing`은 **데모 경로에 있다**: `simulation1.launch` → `mapping.launch` →
  `uav_simulator.launch`가 `local_sensing_node`의 `pcl_render_node`를 띄운다
  (`sensing_horizon 5.0`, EKF의 0.1–5.0 m depth gate와 일치). 이전에 "데모 경로 밖"이라고
  추정했던 것을 **철회**한다.
- 그러나 `vikit_ros`/`svo_msgs`는 **빌드 요구사항이 아닐 가능성이 높다**: `package.xml`에만
  있고 **CMakeLists 두 분기 어느 쪽도 `find_package` 하지 않는다**. stale 선언으로 보인다.
  → `ANTICIPATED_NOT_CONFIRMED`. 실제 빌드가 판정한다.
- `cmake_utils`는 의존성이 **아니다**: `uav_simulator/uav_utils`만 참조하는데 그 디렉터리에
  `package.xml`이 없어 catkin이 빌드하지 않는다. 참조가 무효다.
- **Armadillo는 진짜 필요**: `pose_utils`/`odom_visualization`이 쓰고 `odom_visualization`은
  `simulation1.launch`와 `fake_target.launch` 양쪽에서 기동된다.
- Qt 필요: `decomp_ros_utils`의 rviz 플러그인.

### 4. B0 = UPSTREAM_REPRODUCTION_FAIL 유지

디스크는 더 이상 블로커가 아니다. **남은 블로커는 `sudo` 비밀번호 하나**다.
`sudo -n true`가 비밀번호를 요구하며 우회하지 않았다. 설치 명령은 문서에 그대로 적어두고
실행하지 않았다(`ros-noetic-desktop` + pcl-ros/cv-bridge/image-transport/dynamic-reconfigure/
nodelet/tf + `libarmadillo-dev`; `desktop-full`은 Gazebo·perception 전체를 끌어와 불필요).

CUDA `sm_61`→`sm_86`은 **문서화된 `catkin_make`를 먼저 돌리기 전에는 건드리지 않는다**.
컴파일러가 실제로 아키텍처에서 실패할 때까지 `ANTICIPATED_NOT_CONFIRMED`이고, 실패하고
README 지침과 일치하면 **environment/build reproduction patch**로 기록한다(planner 알고리즘
변경이 아니다 — 렌더러가 어느 GPU를 타깃하는지만 바뀐다).

### 5. 라이선스 문구 정정

이전 표현("결합저작물에 GPL-3 의무가 붙는다")은 필요 이상으로 강한 법적 주장이었다. 교체:

> Elastic Tracker is GPL-3.0 while MOTAR is BSD-3-Clause. MOTAR therefore treats Elastic Tracker as
> a pinned external dependency and does not vendor it, avoiding redistribution/licensing ambiguity.

단순 병치가 독립적인 MOTAR 파일을 재라이선스한다고 주장하지 않는다.

### 6. 토큰 고정

```text
PUBLIC_SIM_TARGET_INPUT = PRIVILEGED_GROUND_TRUTH_ODOMETRY
```
공개 시뮬레이션은 MOTAR와 동등한 visual-perception 벤치마크가 **아니다**. 반대되는 upstream
증거가 나오기 전까지 이 해석을 바꾸지 않는다.

```text
B0 = UPSTREAM_REPRODUCTION_FAIL (블로커: sudo 하나)
B1 = NOT_STARTED   B2 = NOT_STARTED   B3-B5 = NOT_AUTHORISED
upstream 수정 0, adapter 0, core planner 수정 0
```

## 2026-09-24 — 저장소·문서·사이트 재구성 (연구 변경 0, GPU/PPO 0, 커밋 전 사용자 검토 대기)

브랜치 `cleanup/repository-docs-site-20260924`(`7c40d5d`에서 생성; `main`은 `7c40d5d` 그대로, origin/main보다
1커밋 앞선 B0 기록 보존). 연구 숫자·preregistration·`results/`·`aerial_gym/`·`resources/`·frozen browser
preview(`GT_BROWSER_EPISODE_V1`) 파일은 **바이트 변경 0**(`git status`로 확인).

**정본 문서 체계(질문 하나에 파일 하나):** `README.md`(5분 진입점) · `PROJECT.md` · `ARCHITECTURE.md` ·
`AGENTS.md`(에이전트 규칙 정본; `CLAUDE.md`는 `@AGENTS.md` import 포인터, 옛 내용은
`docs/archive/agents/CLAUDE_2026-09-11.md`) · `DESIGN_SYSTEM.md` · `docs/{EVIDENCE,REPRODUCIBILITY,OPERATIONS,HISTORY}.md`.
`docs/README.md`는 짧은 지도 + 정본 표(옛 보존 색인은 `docs/archive/indexes/docs_index_2026-09-16.md`).

**사이트:** `docs/status/index.html` = 새 논문형 프로젝트 페이지(hero·콜아웃 3개·섹션 9개·Figure 1–6·마지막에
browser GT demo, "NOT PPO EVIDENCE" 표기). 옛 상세 페이지는 `git mv` → `docs/status/evidence.html`(표·lifecycle·
옛 그림 전부 유지, 계약 테스트도 이동). 모바일 390/768 px iframe 실측: 가로 넘침 0, 12.5 px 미만 글자 0.

**그림:** `tools/build_paper_figures.py` 하나로 Figure 1–6 + 시스템 맵(SVG/PDF/PNG, `docs/assets/paper/final/`).
모든 수치를 canonical JSON에서 읽고 `manifest.json`에 값·소스 SHA 기록, `--check` byte-exact PASS.
정정: D8b는 ep25000이 아니라 **ref5in D1 ep1900(`197ea269…`, 70 bars)** — 그림·문서에 별도 checkpoint로 표기.
E0 timeout never-acquired 95.42 %는 다른 arm(83–84 %)과 함께 보여야 오해가 없어서 Fig 4d는 "timeout 비율 ×
first-acquisition 분할"로 그림(E0 never-acquired timeout = 전체의 6.78 % vs E2 0.99 %).

**정리:** 문서 9개 + 스크립트 3개 + stale Cursor skill(`publish_dashboard.sh`가 retired branch로 자동 commit/push)
을 `git mv`로 archive. 삭제는 untracked 재생성물뿐(`__pycache__` 39개, examples 이미지 8개, 16 MB);
**tracked 파일 삭제 0**. 죽은 함수 `_latest_barprobe()` 제거. 기록: `docs/cleanup/`,
`docs/documentation_inventory_2026-09-24.json`, `docs/documentation_cleanup_plan_2026-09-24.md`.

**테스트(의도적 계약 변경 포함, 사유는 cleanup plan):**

| | baseline `7c40d5d` | 이후 |
|---|---:|---:|
| Python 전체(CPU-only) | 2027 run, F1 E1 S5 | 2064 run, F1 E1 S5 |
| 위 F1/E1(= `aerial_gym` import 시 CUDA 필요) GPU 노출 재실행 | 8 OK | 8 OK |
| Node 테스트 | 7/8 (`test_public_status_manifest.js` stale TM_E2) | 8/8 |
| `check_public_docs.py --schema`, `cffconvert` | — | PASS, valid |
| 생성기 `--check` 6종 | — | 전부 PASS |
| Markdown 로컬 링크(전체) | 깨짐 13(실제 7 + 오탐 6) | 새 깨짐 0, 오탐 6만 |

README 숫자는 이제 금지가 아니라 **source-bound**(`tools/check_public_docs.py`가 registry/target-motion JSON과
대조). stale 핀 "No E0/E1/E2 policy-performance grid is reported"는 사실과 달라(Table 3에 결과 있음) 참 경계
문장("TM-E3 and TM-E4 have no implementation or result")으로 교체.

**남긴 drift(연구 기록이라 수정하지 않음, 사용자 결정):** paper outline/spine의 "single frozen checkpoint", registry
"all contrasts 3/3"(capture 6/6은 참, E2−H crash 불일치), −4.57 pp "3/3 campaigns"(결정론 재실행), registry
temporal selector↔S4(P7c-v2) 짝, `results/MANIFEST.json` 201(HEAD 재빌드 207), selection JSON의 Elastic 라이선스·
"disk 97 %". 목록: `docs/documentation_cleanup_plan_2026-09-24.md`.

다음: 사용자 diff 검토 → 커밋/푸시 결정(자율 커밋 없음). `NEW_GPU_EVALUATION = NO`, `PPO_TRAINING = NO`.

## 2026-09-24 — P0 주장 감사 · 2차 정리 · 테스트 프로파일 · D8c read-only 감사 (측정값 변경 0, GPU/PPO 0, 커밋 전 검토 대기)

사용자 지시(허위·과장 가능성 최소화)로 현재 표면 전체를 재감사. 측정값·사전등록·`results/`는 한 바이트도 바꾸지
않았고, **기록과 어긋난 문장만** 고쳤다. 전 항목은 `tests/test_canonical_docs.py::ClaimConsistencyTest`로 고정.

| 항목 | 발견 | 조치 |
|---|---|---|
| manifest 수 | `results/MANIFEST.json` `counts.results` = **201**(2026-09-14 build). 논문 초안의 204는 `a4badde`에서 수기 입력, 근거 manifest 없음. "with receipts"도 과장(receipt 31/201) | 사용자 승인으로 **재빌드 → 207**(2026-09-24T08:56Z, scratch dry run과 동일). 새 6개 = 09-17/18 결과(target-motion evaluation 포함). 기존 항목 변경은 D8b `files` 442→443뿐 — 무시된 `__pycache__/audit.cpython-313.pyc`(09-17 `tests/test_d8b_archive.py`가 Python 3.13으로 생성); tracked 결과 변경 0. 현재 표면 207 + build 날짜, 테스트가 둘 다 manifest에 결박 |
| "twelve contrasts" | prereg A1.3의 12 = per-density 탐색 대비. **10/12만** 3/3 부호 일치(E2−H @115: −0.11/+2.10/+1.57, @160: +0.49/+1.03/−0.25). arm-level 18개 중 17(E2−H crash 혼합) | "All six reported arm-level capture contrasts were sign-consistent…" + 혼합 대비 명시 |
| 단일 정책 | policy F(`f7022139…`: P10 frozen cost·safety·TM) vs policy R(`197ea269…`: D8b). outline "same frozen policy loses −48.967", matrix "an order larger than" | F/R 전 표면 명시, 교차 계약 크기 비교 삭제 |
| 추론 단위 | E3-S 6.2 % = 한 비행 9 block median의 median(3,107 frame은 표본 아님). safety CI는 15 seed×density cell fixed-effect pooled, **seed-level t CI [−2.42, −0.57]**(n=3, `recomputed.json` `seed_t`). P10 −4.57 CI는 episode-level(평가 seed 2개, 3,161/4,099 vs 3,350/4,101). D8b·TM은 seed n=3 | README·EVIDENCE·사이트·registry(`ci95_unit`)·그림 범례에 단위 명시 |
| 기타 | spine "recovers part of", README "Every comparison is preregistered", registry P10 한계 "three training seeds", docs "GPU tests skip themselves" | 정정 |

**새 발견(원 결과 미수정):** count 기반 정지(합계 ≥ N)는 env별 진행 중 episode(주로 긴 timeout)를 버려
길이 편향. CPU renewal 모형(측정 아님): capture +1.8 / +0.7 / +0.4 pp(timeout 9 / 2.5 / 1.2 %), per-env quota는
±0.1 pp. 09-18 결과의 ≤ 0.018 pp 경계는 +15 초과분만 다룸. → 재현 사전등록에서 quota 규칙 + 두 추정치 병기.

**2차 정리:** final PNG/PDF 14개 untracked(`.gitignore`, manifest 해시 + `--check`로 byte-exact 재생성), 정리 문서
6→3(`docs/cleanup/cleanup_record_2026-09-24.md`, `new_file_budget.md`, `inventory_2026-09-24.json`), archive 사본 2개
삭제(`git show 7fb547d:…`로 동일), `tools/archive/README.md`를 `docs/archive/README.md`에 통합. tracked 5,365 →
**5,392(+27)**, 1차는 +44. reader-facing canonical 9개.

**테스트 프로파일:** `tools/run_tests.py` — PUBLIC_CPU(기본), GPU_REQUIRED, FULL_RESEARCH. GPU 필요 test id 2개를
명시 제외(사유 포함), assertion 변경 0.

| | 결과 |
|---|---|
| PUBLIC_CPU (A만, B 파일 제거한 작업 트리) | 2,072 run, **0 F 0 E**, 5 skip, 5 excluded |
| GPU_REQUIRED | 이번 세션 미실행(GPU 사용 미승인), 1차 세션 GPU 노출 8 OK |
| Node 20.20.2(scratchpad, SHA-256 검증) | CI JS 7/7, GT validator 2종 HARD INVARIANTS PASS |
| `check_public_docs` / `--schema`(rl_study env) / 생성기 `--check` 6종 | PASS / PASS / 전부 PASS |

**시각 검수 pack:** `/home/fair/workspaces/aerial_gym_ws/review_pack_2026-09-24/index.html` — 사이트 1440/768/390(정확한
viewport, overflow 0, 깨진 이미지 0), Fig 1–6 contact sheet, 자동 검사. Fig 1 evidence box 사이 화살표 제거(인과 연쇄
오독 방지), 모든 범례에 추론 단위. 이후 Fig 1–6을 **인쇄 폭 7 in로 재배치**(이전 최소 5.0–6.0 pt): 최소 7.5 pt(Fig 1
평가 격자 장식 라벨만 7.0 pt), 8 pt 이상 비율 63–89 %, 수치 변경 0; Fig 1 evidence는 5개 전폭 행, Fig 6은 method를 system
아래로. `tests/test_paper_figures_final.py`가 504 pt 폭·7 pt 하한 강제.

**D8c read-only:** `docs/d8c_perception_path_audit_2026-09-24.md`. D8b에는 mesh_flat arm도 있음. never-acquired
18 % → 24 % → 67 %(analytic → mesh_flat → mesh_shaded), 검출기 측 visible fraction 0.18 → 0.12 → 0.025; flat↔shaded는
mask·depth 동일, RGB만 다름. shading-only 대비 −41.79 pp [−43.59, −39.99](기록에서 유도, 사전등록 아님). 거리·방위
오차, actor observation 통계, per-episode는 NOT_RECORDED. **재학습: NOT_YET_JUSTIFIED**(Case A 방향이나 인과 경로
미확정; mesh-shaded가 최종 관측 분포인지 NOT_STATED — 사용자 결정 시 Case C). D8C 라벨을 "perception-path audit"으로
통일(lifecycle PLANNED/NOT_STARTED 유지).

**Elastic B0:** ROS Noetic 미설치, `sudo` 필요 — 변동 없음. 디스크 93 %(8.2 GB 여유).

다음: A 커밋·push(사용자 지시 2026-09-24), B는 7 seed로 수정 후 별도 검토. `NEW_GPU_EVALUATION = NO`, `PPO_TRAINING = NO`.

## 2026-09-24 — TM 7-seed 독립 bias-corrected 재현 사전등록 + D8c 결정 기록 (측정 없음, PPO 0)

원 결과(09-18, 3 seed)는 닫힌 기록. **INDEPENDENT BIAS-CORRECTED REPLICATION**:
`docs/prereg_2026-09-24_target_motion_replication_7seed.md`. 원 사전등록과 별개이며, 원 3 seed는 확증 검정에 넣지 않는다.

- 조건 동일(계측만 추가): policy F(`f7022139…`), 원 launcher byte-unchanged, 4 arm × 70/115/160/205, 128 env.
- seed 규칙(데이터 전 고정): 4101–4103 다음의 미사용 정수 7개 → **4104–4110**. 40,709 파일 seed 문맥 검색
  PRIOR_USE = 0(대조군 4101은 68 파일에서 검출). **112 cell × 정확히 2,048 = 229,376 episode**.
- estimand: env당 첫 16 episode(bias-corrected quota). 09-18은 pooled legacy stopping window → byte-for-byte 반복이 아님.
  legacy window는 진단 전용.
- 계측: `navrl_episode_ledger.py`(기본 off), `navrl_task.py` +16줄 hook, `runner.py` cap 1줄. episode마다 cell·seed·
  episode_id·outcome·capture/crash/timeout·`min_relative_distance_m`(crash 포함).
- 통계(수정): contrast마다 seed-paired effect 7개·평균·BCa95·exact sign-flip p·Holm p·부호 일치 수를 보고. **성공 판정 =
  원 방향 유지 + Holm-adjusted exact p < 0.05**. 부호 일치는 기술만 하고 합격 기준이 아니다(7/7 규칙 없음 — 이전
  초안의 "한 seed라도 반대면 확정 불가" 문장은 삭제). 7 seed = Holm 3개에서 p < 0.05가 가능한 해상도(하한 0.046875), 기각
  보장 아님. optional stopping 없음.
- canary(옛 cell H/70/4101, 비간섭 확인 전용·증거 아님): ledger off/on, trajectory digest + actor observation dump(stride
  20). 게이트 11개(return code, legacy 재현, result.json nonce 외 동일, digest 동일, RNG 추가 소비 없음, actor 관측 동일,
  물리·제어·보상·target 불변(소스는 baseline `839cc8e` 대비 ledger와 hook만), quota 2,048, env당 16, episode ID 유일·완전,
  모든 episode 최소거리). 하나라도 실패하면 CANARY_FAIL, 보존 후 정지.
- 런타임 ≈ 13 h(11.5–14.8) + canary ≈ 12 min.

**D8c 결정(사용자, 2026-09-24):** `D8C_READ_ONLY_AUDIT = COMPLETED`, `MESH_SHADED_FINAL_POLICY_OBSERVATION = NO`(현 논문·현
policy 계약 기준; 향후 연구 계약 가능성은 열어 둠), `PPO_RETRAINING_FOR_D8B = NOT_REQUIRED_FOR_CURRENT_CLAIM`. D8b는
observation-contract 민감도 증거로 유지, `causality_vs_d8b = NOT_TESTED` 유지. 기록: `docs/d8c_perception_path_audit_2026-09-24.md` §6.

다음: B 커밋·push → canary(승인됨) → 결과 보고 후 정지; 112-cell 본 측정은 별도 승인 필요. `PPO_TRAINING = NO`.

## 2026-09-26 — TM 7-seed 독립 bias-corrected 재현 완료·기록 확정: 세 확증 대비 모두 재현 (PPO 0)

측정 commit `b1c0bc6`, checkpoint `f7022139…`, RTX 3070, 2026-09-25T14:48Z → 09-26T03:34Z(12 h 45 min). 112/112 셀 유효,
주 표본 229,376(env당 첫 16), 원시 ledger 397,619행(NONPRIMARY_TAIL 168,243). 분석 전 동결: `RAW_MANIFEST.json`(562 파일,
commit `2f723ed`, push됨). 분석은 커밋된 `analyze`만. 기록: `results/target_motion_replication_7seed/README.md`.

| 대비(quota, n=7) | seed 효과 (pp) | 평균 | BCa95 | exact p | Holm p | 부호 | 판정 |
|---|---|---:|---|---:|---:|---|---|
| E0−H | −5.57 −5.86 −5.31 −4.27 −5.64 −6.21 −4.72 | −5.37 | [−5.78, −4.85] | 0.015625 | 0.046875 | 7/7 | 재현 |
| E1−H | −3.12 −3.23 −3.63 −3.54 −3.66 −4.22 −2.71 | −3.45 | [−3.79, −3.11] | 0.015625 | 0.046875 | 7/7 | 재현 |
| E2−H | +1.22 +1.27 +2.42 +1.17 +0.93 +0.79 +1.68 | +1.35 | [+1.07, +1.87] | 0.015625 | 0.046875 | 7/7 | 재현 |

- 판정 `REPLICATED`. Holm p는 7-seed exact 설계의 해상도 경계값. arm capture: H 87.76 / E0 82.39 / E1 84.32 / E2 89.12 %.
- 같은 7 seed에서 legacy window는 세 대비를 모두 0 쪽으로 축소(quota − legacy: E0−H −1.01, E1−H −0.33, E2−H +0.27 pp);
  capture 과대 0.23–1.51 pp·timeout 과소 0.37–1.60 pp(E0 최대). 원 n=3(legacy)와의 차이 중 추정량 변경이 큰 몫이나
  seed 집합 차이와 분리할 수 없다. 합산 확증 p 없음.
- 밀도 한계(탐색적): E2−H 부호 일치 160 bars 5/7, 205 bars 4/7 — 고밀도에서 균일하지 않음.
- **`min_relative_distance_m` 의미 검사 실패 → 공개 보류:** 주 표본 capture 197,026 중 306건이 반경 0.5 m 초과(최대
  0.5294 m, 허용 1e-6). 원인: capture는 step 내 swept-segment 최근접, 지표는 step 끝 점거리(사전등록 정의) → 최근접의 상한.
- 원시 보관(Git 밖, 업로드 안 함): `archives/target_motion_replication_7seed_raw_2026-09-26.tar.zst` 9,855,954 B,
  sha256 `0536897b…eeb1b`, 563 멤버, RAW_MANIFEST 562/562 일치, 재빌드 동일. canary 보관 47,062,975 B `3b16e564…fe01`.
- 가설 기각 없음; E0/E1 저하는 사전등록된 배치 성능 기준이 없어 재학습 조건이 아니다. seed 4104–4110으로 종료.

다음: 사용자 검토. `PPO_TRAINING_STARTED = false`, 추가 seed 없음.

## 2026-09-26 — 공개 표면을 7-seed 재현으로 갱신, result manifest 207 → 208 (실험 0)

- 현재 target-motion 증거 = n=7 재현(E0−H −5.37, E1−H −3.45, E2−H +1.35 pp; 229,376 주 표본). 원 09-18 n=3 캠페인은
  "historical"로 나란히 두고 합산하지 않는다. 갱신: README, PROJECT, docs/EVIDENCE, HISTORY, spine·outline·claim matrix,
  site(index·evidence), registry 행 `target_motion_generalization`(+재생성 positioning doc), Figure 1 행 4·Figure 4 전면
  (b 재현 arm, c 재현 vs 원 캠페인, d stopping-window bias), `check_public_docs` headline 값, 관련 테스트 pin.
- `min_relative_distance_m`는 어느 표면에도 싣지 않는다(의미 검사 실패). p-value는 callout으로 쓰지 않는다.
- `tools/build_result_manifest.py` 공식 실행(스크래치 dry run 선행): 208개, 추가는 `target_motion_replication_7seed` 하나,
  기존 항목 변경 0. 새 항목 `files` 584는 로컬 디스크 기준(무시된 원시 셀 포함; Git 추적 11). build 2026-09-26, 표면·테스트 바인딩.
- 불변 확인: 원시 562/562 RAW_MANIFEST 일치, prereg·측정 소스·원 캠페인 diff 0(b1c0bc6 대비), checkpoint sha 일치, 셀 112·seed 4104–4110만.

다음: 사용자 diff 검토 후 커밋·push 여부 결정(`0e1c91c`와 이 변경은 로컬). `PPO_TRAINING_STARTED = false`.

## 2026-09-26 — Final release review: portable n=7 evidence, public page and fast-forward publication

- User explicitly authorized self-review, commit, push and website publication; no further scientific
  work is authorized. Reviewed `0e1c91c60d0aa28cb4b1c442dffbf57fe0f2c5d1`: result finalization,
  provenance listing, ignore rules, record builder/test and log only. No raw cell bulk or scientific
  source edits. `primary_selection_manifest.json` is a 19,699,337-byte episode-ID provenance listing.
  `2f723edb1a7e28d4f1a85ce98af650a55b4876bb` was already on origin/main.
- CURRENT target-motion evidence is generated as `REPLICATED`, scope
  `INDEPENDENT_BIAS_CORRECTED_REPLICATION`, from frozen analysis/integrity/preflight records by
  `tools/build_tm_publication.py`; 112 valid cells, 229,376 primary episodes, 7 fresh seeds,
  PPO training false. H/E0/E1/E2 capture = 87.76/82.39/84.32/89.12%; contrasts =
  −5.37 [−5.78, −4.85], −3.45 [−3.79, −3.11], +1.35 [+1.07, +1.87] pp (BCa95).
  Exact p 0.015625 and Holm p 0.046875 for each; seven-seed resolution limit stays explicit.
- README remains 10 major sections, adding the dedicated replication comparison and combining
  citation/license. Site retains academic project-page styling, three E0/E1/E2 hero effects, exact
  inference and density limits, original/current comparison, and external-archive provenance.
  New record links use the public MOTAR repository; the older MOTAR-public snapshot is not relabelled
  as containing the new replication. Figure 1 adds E1, range measurement and precise safety/observation
  values without causal arrows between evidence modules. Figure 4 shows seven seeds, paired BCa
  intervals, preserved n=3 and the same-seed stopping-window diagnostic. All final SVG whitespace is
  normalized by the generator; the other figures change only serialized whitespace.
- Portable result index: 208 entries. Counts mean Git-tracked public files, not ignored local files.
  Replication entry: 12 public files; RAW_MANIFEST has 562 entries (561 external plus tracked preflight);
  raw archive has 563 members including RAW_MANIFEST. Archive remains outside Git, not uploaded:
  `target_motion_replication_7seed_raw_2026-09-26.tar.zst`, 9,855,954 bytes,
  SHA-256 `0536897b418cc75dc2a8cadb0096f15fa83293fa4aabb509add53862b37eeb1b`.
- Integrity independently checked: 562/562 raw hashes; archive members and SHA match; checkpoint
  SHA `f702213936601860995cf61dcc570247e72543b1976e3716055cd8ec5593ad40` matches actual bytes;
  112 receipts use measurement commit `b1c0bc612339d2f8dfb86a0ca16de11bdffe09b5` and seeds 4104–4110.
  Preregistration/scientific source/checkpoint and both original n=3 result directories unchanged.
  No PPO training, extra seeds, D8c experiment or Elastic experiment started. Minimum distance remains
  WITHHELD_SEMANTIC_MISMATCH; D8b cause NOT_TESTED; P10 INCONCLUSIVE.
- Final PUBLIC_CPU: 2,112 tests, 0 failures, 0 errors, 5 skipped, 5 GPU-only excluded. Node 20.20.2:
  seven contract scripts and both GT validators PASS. Eight figure/document/record generators --check
  PASS; public-doc/schema checks PASS; manifest portability tests 2/2 and manifest tests 17/17 PASS.
  Browser captures at 390/768/1440: no document overflow, no broken images, alt text and visible keyboard
  focus present. Screenshots/logs retained in `/tmp/motar-final-20260926/` outside the publication tree.
  Remote links: 39/43 already respond; four newly committed result paths await the authorized push and
  will be rechecked before reporting deployment complete. Local paths/anchors validated.
- Next concrete step: normal fast-forward push of the reviewed result and surface commits, verify all
  43 remote links and the deployed HTML/figure bytes, then stop. No new scientific hypothesis tested.

## 2026-09-27 — 논문 초안·발표 PPT·README/사이트를 n=7 재현 중심 하나의 스토리로 재작성 (실험 0)

기준 `2da5b12`. 사용자가 준 원본 `~/MOTAR_KRoC2027_논문_이민석 (1).docx`(한국어 본문, 옛 "interception·교집합" 서사, 템플릿
잔재 메타데이터)와 `~/MOTAR_이민석.pptx`(25장, 향후 실험 약속 포함)는 수정하지 않고, 최신 증거로 새로 만들었다. Codex가
시작한 작업(초안·덱·생성기)을 이어받아 검수·수정·검증까지 마쳤다.

| 산출물 | 경로 | 내용 |
|---|---|---|
| 논문 초안(영문) | `paper/MOTAR_draft_2026-09-26.md` (+ Word 사본 `.docx`) | 11개 절, 기여 5개, 그림 6·표 4, 한계 10항목 |
| 체크리스트 | `paper/PAPER_TODO_2026-09-26.md` | 인용·그림 export·표·외부 baseline 부재·venue·금지 주장 |
| 발표 | `presentations/MOTAR_overview_2026-09-26.pptx` | 12장, 한국어 핵심 문장 + 영문 도식, 전 슬라이드 한국어 발표자 노트, 네이티브 편집 가능 |
| 생성기 | `presentations/build_companion.py` (`--check` 바이트 일치) | 수치는 figure manifest(원 증거 SHA 검증)에서만 읽음 |

- 출처로 확인한 문구 정정 2건(수치 불변): ① ETH ds5 6.2 % 거리 proxy는 별도 측정이며 주입되지 않는다 — P9 injector는
  NPS P8 픽셀/시간 오차를 주입하고 analytic range·confidence를 유지(`results/perception_p9_2026-09-09/p9_error_injector.json`).
  ② arc − riskcap −1.4903 pp는 기하와 속도 법칙이 함께 바뀐 비교(`speed_governor.py`: dwa_arc = stopping-distance 법칙,
  riskcap = floor+release 램프). claim matrix의 증거 사슬과 spine C2 질문도 이에 맞춰 분리.
- 사이트: evidence 페이지 초록 162단어로 축약, n=7 상세 표(평균·BCa95·exact/Holm p·7/7·원 n=3 나란히, 합산 없음) 추가,
  Table 3 안전 행에 "No formal collision-safety guarantee" 복원. README 147줄·1,498단어, dated 링크 3개.
- 새 실험·PPO·추가 seed·GPU 평가 없음. 과학 수치 변경 없음.

- 2026-10-01 추가: 색인 보강 — `docs/README.md`(현재 n=7 재현·사전등록 링크, 논문·덱 링크), `ARCHITECTURE.md`
  디렉터리 표에 `paper/`·`presentations/`, `docs/HISTORY.md` 이정표 1행. 사용자 지시로 로컬 커밋, push는 승인 대기.
  검토용 ZIP(`/tmp/MOTAR_paper_presentation_2026-09-27.zip`, sha256 `6b96f852…1a53`)은 Git 밖에 둔다.

다음: push 승인 후 사이트의 논문·덱 링크 확인. `PPO_TRAINING_STARTED = false`.

