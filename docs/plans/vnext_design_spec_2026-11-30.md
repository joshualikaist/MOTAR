# MOTAR vNext 설계 명세: RGB-D 공간 인지와 비접촉 항법

작성일: 2026-11-30.

**Current contract, 2026-12-02:** §23 supersedes earlier target-motion, success-hold, training, teacher-privilege and
occupancy-prediction claim text under D-2026-12-01-5 and D-2026-12-02-1 through -7. Historical calculations and
static-target results retain their original scope. The main learned method is now hidden-target motion prediction
on the incomplete map built online, with no information about obstacle density or its uniformity (D4/D6/D7).
This mutable design specification is not a preregistration or permission to run C1′.

**버전 이력**
- v1: 초안.
- v2: 같은 날 사용자 결정을 반영했다.
  - 임무를 "가려진 드론 탐색·탐지 후 비접촉 관측"으로 정했다.
  - 새 계보 `vnext/dev`를 승인받았다.
  - Gazebo 스택 설치를 승인받았다.
  - 필터 재설계(§4A)를 추가했다.

- v3: 같은 날 검토 r1(MAJOR_REVISION, 범위 한정)에 대응하는 §20을 추가했다. 본문과 §20이 다르면 §20을 따른다. 기체 PX4는 v1.18.0이다(사용자 확인).

검토 r2 전 상태다.

**표기 규칙**
- **근거 상태:** 모든 사실에 하나를 붙인다.
  - MEASURED: 측정 자료와 측정 조건이 이 작업장에 있다.
  - IMPLEMENTED: 실행 코드나 설정에서 확인했다. 실기 검증을 뜻하지 않는다.
  - DECLARED: 사용자, 기체 팀, 장비 문서에 적혀 있다. 원자료는 여기에 없다.
  - INFERRED: 다른 자료에서 추정했다.
  - PROPOSED: 이번에 제안한다.
  - UNKNOWN: 확인하지 못했다.
- **명세 항목의 지위:** **[확정]**은 사용자 요구나 저장소 결정으로 이미 정해진 것, **[제안]**은 근거를 들어 권하는 것, **[미정]**은 사용자 결정이나 측정이 필요한 것이다.
- **근거 파일:** `docs/evidence/vnext_2026-11-30/`의 다섯 파일이다(작성 원본: `~/motar_tmp/vnext_20261130/evidence/`).
  - `01_docs_decisions.md`: 문서와 결정, 충돌 14건
  - `02_hardware_measured.md`: 기체·센서·지연·데이터 실측표
  - `03_pipeline_audit.md`: 코드 경로 감사
  - `04_sim_infra.md`: 설치 버전과 처리량
  - `05_local_memory_literature.md`: 국소 기억과 월드모델 문헌 36편 검증
  - 이 문서는 그 결론만 옮긴다. 줄 번호가 있는 원 근거는 각 파일에 있다.
- **경로 별칭:** `WT` = `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b`, `FD` = `WT/field_data/oakd_2026-11-26`.

---

## 0. 범위

**[확정] 포함:**
- 실제 기체 자세와 카메라 기하를 반영한 RGB-D 관측
- VIO/IMU 자기 운동 추정
- 해석 가능한 국소 3D 기억
- 불확실성과 실행 가능성을 고려한 비접촉 항법
- 독립 비행제어기를 쓰는 velocity 명령
- 월드모델 확장
- 새 장애물 배치와 외형에 대한 일반화
- 실측 FOV·지연을 이용한 시뮬레이션 정합

**[확정] 제외:** 사람이나 기체와의 접촉 유도, 상대 기체 제압, 회피하는 상대에 대한 요격이나 충돌 최적화. 이동 물체는 인지·상태추정 평가 대상이거나 회피해야 할 동적 객체로만 다룬다.

**[확정, 사용자 2026-11-30] 임무: 가려진 드론의 탐색과 탐지, 그리고 비접촉 관측.** 고정된 목표 지점은 없다.

| 단계 | 정의 |
|---|---|
| SEARCH | 드론이 장애물 뒤에 가려져 처음에는 보이지 않는다. 드론이 있을 수 있는 공간을 안전하게 관측한다 |
| DETECT | 연속 프레임 확인으로 탐지를 확정한다. 오탐은 별도 집계한다 |
| OBSERVE | 안전거리 d_min ≤ d ≤ d_max를 지키며 드론이 계속 관측되도록 유지한다. 드론에 다가가는 것 자체는 목적이 아니다 |
| RE-SEARCH | 관측을 잃으면 다시 탐색한다 |
| FINAL_APPROACH → 종료 | **[확정, 사용자 2026-11-30] 최종적으로 0.5 m 이내로 근접한 뒤 종료한다.** **[변경, 사용자 2026-11-30, §20.11–20.12] 중심 거리 0.7 m 이내 정지, 최소 중심 거리 0.4 m 초과.** [제안] 성공은 중심 거리 ≤ 0.5 m + 접근 속도 ≤ v_term(초기값 0.3 m/s) + 그 step에 탐지 유지 + 접촉 없음. 실패는 접촉(기존 계보 기준 0.4 m 미만, IMPLEMENTED `navrl_cams2.py`)과 충돌이다. 실기에서는 성공 뒤 HOLD하고 안전거리로 후퇴한다 |

**최종 접근에서 계산으로 나온 설계 제약 (INFERRED, DECLARED 값의 산술)**
- **depth로 표적을 볼 수 없다.** 중심 거리 0.5 m에서 카메라(중심에서 +0.075 m) 기준 표적 앞면 거리는 약 0.5 − 0.075 − 0.15 ≈ 0.27 m다. MinZ 0.315 m보다 가까워 depth가 invalid가 된다. 실측에서도 얇은 표적의 depth가 35–50 % 멀게 읽혔다(투과, MEASURED). → 최종 구간의 거리는 RGB 검출 크기(기지 크기 0.165–0.222 m 정면 폭) + track 예측으로 추정한다.
- **여유가 작다.** 0.5 m 성공과 0.4 m 충돌 사이가 0.1 m다. 지연 p95 185 ms 동안 0.3 m/s면 약 0.056 m를 더 간다. → 지연을 보정한 감속 법칙이 필수다. 후보:
  - 거리 기반 상한 ḋ ≤ √(v_term² + 2a_f(d_eff − 0.5)), d_eff = d − ḋ·t_ℓ
  - tau-dot 일정 법칙(종료 반경 오프셋)
  - 협조 표적과의 근접 종료이므로 요격·회피 대응이 아니며, §0 제외 항목에 해당하지 않는다.
- **[미정, 실기 위험] 근접 시 하강기류 상호작용.** 0.5 m에서 두 기체의 프롭 하강기류 영향은 시뮬에 없다(UNKNOWN). 실기 승인 때 별도로 다룬다.

- **Target:** cooperative moving quadrotor, episode cruise speed U[1.0,1.5] m/s, with a GT-planned collision-free
  route. Hovering-only episodes are outside the current task; static mode exists only for explicit replays (§23).
- **[제안] 안전거리 초기값:** d_min = 2.0 m, d_max = 검출기 신뢰 거리. 검출기 신뢰 거리는 측정 전이라 UNKNOWN이다. 이전 계보에서는 0.4 m 미만을 표적 충돌로 셌다.
- **Current information contract (D-2026-12-02-4/-6):** the vehicle builds its own map from its narrow-FOV RGB-D
  camera and ego-motion estimate; it receives no prior map, obstacle density, uniformity information, curriculum
  label or scene-class flag. Unknown-as-free is the baseline occupancy treatment for target-motion prediction.
  The predicted hidden-target probability guides viewpoint selection; it does not certify free space for motion.
  Density and heterogeneity are hidden randomised factors, reported as evaluation strata; GT may enter the critic,
  never the actor. The learned world-model focus is hidden-target motion (§8 and §23), not occupancy completion.
- **기존 근거:** S3-W에서 막대 충돌 에피소드의 29 %가 표적을 한 번도 탐지하지 못한 채 일어났다(독립 검토 r1). 이 수치가 이 임무의 탐색 단계 안전 문제를 직접 보여 준다.

**이 범위 때문에 바뀌는 것**
- **포획 목표 폐기:** 기존 camera-only 계열의 과제 정의는 거리 ≤ 1.0 m, 접근 속도 ≤ 1.0 m/s, 표적 검출 시 포획이었다(D-2026-11-23-3, IMPLEMENTED `WT/aerial_gym/task/navrl_task/navrl_cams2.py`). vNext는 이 포획 목표를 쓰지 않는다.
- **S3-W 비교 불가:** S3-W는 목표 입력이 없는 포획 정책이다. 따라서 vNext의 비교 기준선이 될 수 없고 역사적 참고로만 남는다.
- **후보 제외:** 2026-11-29 조사 보고서의 tau-dot 포획 제동, 매형 추격 유도, 숨는 적대 표적은 범위 밖이므로 뺀다.
- **[확정] 동적 객체 모델:** 동적 객체는 실제와 같은 쿼드로터 형상을 쓴다. 빨간 구는 쓰지 않는다(사용자 규칙, 2026-11-23).

---

## 1. 확인된 사실과 중요한 불일치

### 1.1 저장소 상태 (2026-11-30 확인)

| 항목 | 값 | 상태 | 근거 |
|---|---|---|---|
| remote | `origin = git@github.com:joshualikaist/MOTAR.git` | MEASURED | `git remote -v` |
| 원격 main | `git fetch origin`을 실행했고 갱신은 없었다. origin/main = `a6a428c` | MEASURED | fetch 출력, `git rev-parse origin/main` |
| 연구 브랜치 | `camonly/s2b` HEAD `b2b2c64`로, origin/main보다 3커밋 앞선다(2026-11-26 현장 자료 패키지 3e90a7d 포함) | MEASURED | `git rev-list --left-right --count` = 0/3 |
| 작업 트리 | 7개 worktree 모두 tracked 변경 0. main checkout에 untracked `results/sitl_ref_v1_r2/` 1개 | MEASURED | `git status` |
| 실행 중 작업 | GPU 학습·평가 없음. D-2026-11-29-1 자동 일일 publish가 별도 clone(`~/motar_tmp/daily_publish/clone_b2b2c647dda3`)에서 PUBLIC_CPU 테스트를 돌리는 중 | MEASURED | `pgrep`, `/proc/<pid>/cwd` |
| 자동 공개 규칙 | `camonly/s2b`의 커밋은 검사를 통과하면 하루 안에 GitHub main으로 fast-forward push된다 | DECLARED (D-2026-11-29-1) | `WT/docs/DECISIONS.md:564-` |
| 적용 규칙 | `WT/AGENTS.md`: GPU 실행마다 승인과 커밋된 사전등록, 독립 검토, 결과·체크포인트 불변 | IMPLEMENTED (문서) | `WT/AGENTS.md` |

**규칙상 주의:** D-2026-11-13-1은 "합의된 camera-only 구조를 바꾸지 말라"고 적고 있다(`WT/docs/DECISIONS.md:452`). vNext를 시작하려면 이것을 대체하는 새 사용자 결정 기록이 필요하다(evidence/01 §1).

### 1.2 기체·센서·연산·지연 기준표 (요약, 전체는 evidence/02)

| 구분 | 항목 | 값 | 상태 | 근거 |
|---|---|---|---|---|
| 기체 | 등급, 질량 | 250급, 이륙중량 1.1 kg. 배터리 포함 여부는 사용자 발언 메모뿐이고 DECISIONS는 미결로 둠. 계량 기록 없음 | DECLARED | `DECISIONS.md:428-441, 478` |
| 기체 | 모터·프롭·배터리 | Velox 2550KV ×4, 5×4.3×3, 4S(용량 미설정) | DECLARED / 파라미터 IMPLEMENTED | `DECISIONS.md:428-431`; param dump |
| 기체 | 외형 | 모터 대각 약 235–240 mm, 프롭 포함 폭 약 0.30 m | INFERRED (사진 판독) | evidence/02 §4.1-A |
| 기체 | 질량중심, 관성 | 측정·CAD 없음 | UNKNOWN | — |
| 기체 | 추력 대 무게 | 약 3.5. 2024-12 hover throttle 0.287의 역수이고, 당시 설정은 THR_MDL_FAC 0.3, 현재는 0.0 | INFERRED | `~/motar_tmp/jetson_data_20261123/` DYN |
| 기체 | 현재 설정의 hover, 속도·yaw 응답 | 측정 없음. 11-26 ULog는 이륙 직후 roll 38.8°와 배터리 오류로 중단 | UNKNOWN | FLT(`FD/outdoor_20261126/flight/`) |
| 시뮬 기체 | navrl_quad | 0.25 kg, 모터 대각 0.368 m, Lee 속도 게인 2.0–3.0, 추력을 T/W 3.5 ±15 %로 환산, 모터 τ 0.02–0.04 s | IMPLEMENTED | `navrl_vehicle_rand.py`, `lee_controller_config.py:20-43` |
| FC | 하드웨어 | Pixhawk 6C | MEASURED (ULog 헤더) | FLT |
| FC | 펌웨어 | **PX4 v1.17.0.** ULog 해시 `d6f12ad1c4`가 v1.17.0 태그와 동일 | MEASURED (외부 대조) | evidence/02 §4.1-E F6 |
| FC | 제어 파라미터 | MPC_XY_VEL_P_ACC 1.8, MC_YAWRATE_MAX 200°/s, tilt 45°, EKF2가 VIO 위치·속도·yaw·높이를 융합, GNSS 없음 | IMPLEMENTED (param dump) | `FD/outdoor_20261126/px4/px4_params_20261126_070248.params` |
| 카메라 | 장치 | OAK-D-PRO-FF: 컬러 IMX378, 스테레오 OV9282, IMU BNO086 | DECLARED (EEPROM 판독 보고) | evidence/02 §4.2-A |
| 카메라 | 사용 스트림("setting D") | 컬러 624×468 30 fps, depth 400P 스테레오를 장치에서 컬러 좌표계로 정렬(16UC1 mm, 0 = invalid) | DECLARED | `FD/outdoor_20261126/00_outdoor_KO.md:54-62` |
| 카메라 | intrinsics (충돌) | 드라이버 camera_info fx 500.47(MEASURED 메시지) 대 기체 팀 정정값 fx = fy 473.8, cx 309.5, cy 246.7 → 66.7°×52.6°(DECLARED). 보정 파일 없음 | 충돌 | `FD/*/camera_info/*.yaml`; CPT |
| 카메라 | depth 유효 영역 | 0–18행은 4,685프레임 전부 invalid. invalid의 64–95 %가 큰 덩어리. 오른쪽 가장자리 손실이 더 큼. 하늘 픽셀 76.9 %에 가짜 depth | MEASURED | `FD/*/*/stats.json`, `masks.npz` |
| 카메라 | MinZ, 분해능 | MinZ 0.315 m, 5 m에서 0.105 m, 10 m에서 0.42 m | DECLARED | evidence/02 §4.2-A |
| 카메라 | 기체 장착 | FLU (0.075, 0, 0.025) m, 수평(사진 추정). 2.5° pitch 의심이 미해결. 학습은 (0.08, 0, 0.03), yaw-only | DECLARED / IMPLEMENTED | evidence/02 §4.2-B |
| VIO | 구성 | OpenVINS, OAK-D 스테레오 mono 640×400 30 Hz + BNO086 400 Hz. 하나의 ROS1 depthai 드라이버가 스트림 공유 | DECLARED | evidence/02 §4.2-B |
| VIO | 품질 | 손에 든 시험만 있음: 드리프트 약 0.4–0.7 %, 발산 2회, 점프 0.73 m와 1.19 m. 비행 중 진동 영향은 미측정 | DECLARED / UNKNOWN | evidence/02 §4.2-B |
| 연산 | Jetson | Orin NX, JetPack 5.1.3, ROS1 Noetic, MAVROS 1.20, PX4와 USB 연결 | DECLARED | evidence/02 §4.2-C |
| 명령 경로 | MAVROS setpoint plugin | 로드 안 됨. policy → PX4 명령 경로가 없다 | DECLARED | evidence/02 §4.2-C |
| 명령 경로 | 계획된 명령 | `/mavros/setpoint_raw/local`, type_mask 1507(vx, vy, z = 1.5 m, yaw_rate), 20 Hz | DECLARED (설계만) | `~/motar_tmp/ros1_port_20261124/DESIGN.md` |
| 지연 | 캡처 → Orin 도착 | setting D 기준 depth 77, 컬러 73, mono 43 ms | DECLARED | CPT |
| 지연 | 캡처 → 계산 시작 | p50 76.5 / p95 107.3 ms | DECLARED | WL:27368 |
| 지연 | 계산(재투영 + 인지 + actor) | p50 69.1 / p95 74.3 ms | DECLARED | WL:27364 |
| 지연 | 캡처 → 제안 발행(종단) | p50 153.7 / p95 185.2 / max 366.4 ms, 12,010 step, shadow mode | DECLARED (원자료 없음) | WL:27362-27365 |
| 지연 | 노출, 명령 전달, PX4 응답 | 측정 없음 | UNKNOWN | — |
| 데이터 | Git 안 | invalid mask(npz), 통계, 10 Hz VIO·50 Hz IMU CSV, param dump, camera_info. 원시 RGB-D 없음 | MEASURED (inventory) | `FD/README.md:41-46` |
| 데이터 | 로컬(Git 밖) | 실외 RGB-D 239쌍(145 MB), 드론 정지 이미지 84장, ULog 6개 | MEASURED (inventory) | evidence/02 §4.4 |
| 데이터 | rosbag | 이 작업장에는 없고 Jetson에만 있다 | MEASURED (inventory) | evidence/02 §4.4 |

**요약 통계만으로 가능한 분석**
- invalid depth의 행·열 구조와 덩어리 통계, 그리고 그 마스크의 학습 주입
- 손에 든 VIO의 드리프트와 점프, 회전률
- 파라미터 diff

**원시 자료가 필요한 분석**
- depth 오차, 얇은 물체 투과
- intrinsics, extrinsics, 정렬 정확도 재보정
- 단계별 지연 분포
- PX4 응답과 hover 동정
- 비행 중 VIO

### 1.3 설계에 영향을 주는 불일치 (우선순위순)

1. **카메라 자세.** 시뮬레이션은 카메라를 yaw-only 수평 자세로 렌더링한다(IMPLEMENTED `navrl_detector.py:820-831`, `math.py:176-180`). 실기 OAK-D는 기체에 고정되어 roll과 pitch를 그대로 받는다. 런타임은 추정 자세로 재투영해 수평 카메라를 다시 만들고, 기울기 때문에 생긴 빈 띠를 "반사 없음"(20 m)으로 채운다(IMPLEMENTED `camera_policy_runtime.py:786-823, 889-946`). 학습은 이 빈 띠를 경험하지 않는다.
2. **invalid = free.** invalid 픽셀, 미관측 픽셀, 바닥 제거 영역, 렌더러 no-hit, 표적 carve 영역이 모두 "반사 없음", 즉 자유 공간으로 인코딩된다. 시뮬과 런타임이 같다(IMPLEMENTED `navrl_depth_model.py:29-31`, `navrl_perception.py:216-229`). 관측에 validity 채널이 없다.
3. **장애물 depth 해상도.** 장애물 depth를 40×24로 광선 투사한 뒤 bilinear 보간으로 312×234까지 키운다(IMPLEMENTED `navrl_detector.py:334-338, 927-938`). 얇은 막대 누락과 경계의 중간 거리 픽셀은 의심 단계이고 확인되지 않았다(evidence/03 S1).
4. **바닥과 천장.** 시뮬에는 바닥과 천장이 없다(IMPLEMENTED `navrl_bars_env.py:60`). 실기는 바닥과 하늘의 가짜 depth를 본다(MEASURED, 하늘 픽셀 76.9 %).
5. **기체 동역학.** 시뮬 0.25 kg + Lee 제어기 대 실기 1.1 kg + PX4 v1.17 cascade다. 양쪽 모두 관성과 응답을 모델링하지 않았다.
6. **PX4 버전.** 실기 v1.17.0 대 SITL·ROS2 바인딩 v1.14.3(IMPLEMENTED, `~/workspaces/px4_ws/PX4-Autopilot` `1dacb4cd`). DECISIONS는 아직 v1.14.3로 적혀 있다.
7. **명령 회전 시점.** 시뮬 제어기는 100 Hz로 현재 yaw를 써서 회전한다. 런타임과 SITL 경로는 캡처 시점 yaw로 한 번만 회전한다(IMPLEMENTED `sitl_camera.py:236-241`). ROS1 설계는 20 Hz로 최신 yaw를 쓴다.
8. **안전 계층 적용 시점.** 시뮬은 지연된 명령을 최신 프레임으로 감속한다. 런타임은 캡처 시점에 감속한다(DECLARED P2-4).
9. **ego 상태.** 시뮬은 노이즈 없는 정답 ego 상태를 쓰고, 표적 검출 지연(P9)은 99.5 % 이상이 0 step이다. 실기는 VIO/EKF 추정치에 점프가 있다.
10. **문서 노후화.** ARCHITECTURE.md는 LiDAR를 필수로 적고 있다(`:16, 31, 37-42`). PROJECT.md는 camera-only가 철회됐고 GPU 작업이 금지라고 적고 있다. README.md:122는 `ros2/`를 탑재 런타임이라 부르지만, 결정 기록은 ROS1이다. 이 목록은 evidence/01 K1–K14에서 골랐다.
11. **표적 크기.** 시뮬은 0.30 m를 가정한다. 실측 정면 폭은 0.165–0.222 m이고, depth가 35–50 % 멀게 읽힌다(얇은 기체를 투과).
12. **intrinsics와 장착값.** fx는 500.47과 473.8이 충돌한다. 장착값은 8/3, 7.5/2.5, 10/3 cm 세 가지가 있다.

---

## 2. 기존 시스템 감사

**시뮬 경로** (`navrl_task.py`)
- `step` → 정책 행동 → 행동 지연 버퍼(cams2, k ∈ {1, 2} step)
- → `transform_action_to_command`: clamp → riskcap 감속기(카메라 sector 여유) → 시야 밖 1 m/s cap(camsafe) → z는 고도 PI가 덮어씀 → yaw rate × 1.5708
- → Lee 제어기 100 Hz(45° tilt) → PhysX
- → yaw-only 카메라 렌더(40×24 → 312×234) → perception(검출, KF, sector 축소) → 898-D 관측 → 다음 정책 입력

**실기 경로**
- OAK-D → ROS1 driver → (미구현) → 재투영 → 같은 perception → actor → 제안만 내보낸다(`command_sent: False`). PX4 명령 경로는 없다.

| 질문 | 답 | 상태 | 근거 |
|---|---|---|---|
| Q1 실제 자세 = 렌더 자세? | 아니다. 기체는 전체 자세, 센서는 yaw-only다. 관측의 yaw·속도·각속도는 위치보다 10 ms 늦다 | IMPLEMENTED (영향은 의심) | `navrl_detector.py:820-831`; `math.py:176-180` |
| Q2 yaw-only 가상 카메라 생성 위치 | 시뮬: 검출기 카메라 자체가 수평. 런타임: 재투영으로 생성 | IMPLEMENTED | `camera_policy_runtime.py:786-823, 889-946` (CUDA `:956`) |
| Q3 재투영 입력 | 추정기 quaternion(roll·pitch만), 프레임별 장착 회전과 이동, 프레임별 rectified intrinsics(왜곡 모델 없음) → 312×234 fx 237. 상태를 캡처 시각으로 보간하지 않는다(skew ≤ 25 ms) | IMPLEMENTED | 같은 파일 |
| Q4 미관측 표시 | 기울기 띠, 가림 해제 영역, 테두리를 20 m "반사 없음"으로 채운다. 내부 구멍이 있으면 프레임을 거부한다 | IMPLEMENTED | 같은 파일 |
| Q5 invalid와 free 혼동 | 혼동한다. 시뮬과 런타임 모두 같다 | IMPLEMENTED | §1.3-2 |
| Q6 시각 정렬 | 시뮬: RGB, depth, 상태가 같은 순간. 런타임: skew ≤ 25 ms, 캡처 나이 ≤ 0.35 s, 0.25 s 이상이면 step 거부 | IMPLEMENTED | `camera_policy_contract_cams2.py:17, 35-38` |
| Q7 좌표계 | 관측 속도는 수평 차량 좌표계(vz 포함), 각속도는 body z. 행동 xy는 수평 차량 좌표계, yaw는 Euler yaw rate | IMPLEMENTED | `base_lee_controller.py:141-143` |
| Q8 덮어쓰기 | vz는 고도 PI가 항상 덮어씀. xy는 riskcap(최대 2.0–2.5 m/s), blind cap(±33.35° 밖에서 1 m/s), tilt 45°로 제한. 4축 모두 1–2 step 지연. 이전 행동 채널은 지연된 xy와 현재 z·yaw가 섞여 있다 | IMPLEMENTED | `navrl_task.py:4953-5057` |
| Q9 리셋 | 시뮬: tracker, history, 지연 버퍼, 적분기를 리셋. 런타임: `reset()`은 있으나 비행 중 호출 시점은 설계에만 있다 | IMPLEMENTED / DECLARED | `navrl_task.py:4890-4902`; `navrl_perception.py:1193-1219` |
| Q10 GT의 actor 누출 | S3-W 경로에서는 발견하지 못했다. r_ss 보상은 360° 시뮬 광선을 읽고(학습 전용), critic은 GT 8차원을 받는다. 레거시 1265-D 경로는 actor에 LiDAR 표적 mask를 넣으므로 재사용하면 안 된다 | IMPLEMENTED | `navrl_camsafe.py:190-200`; `navrl_task.py:6408-6428, 6520-6540` |

**vNext 설계 영향**
1. 관측에 validity·unknown을 별도 상태로 넣는다.
2. 카메라를 전체 자세로 렌더링하고, 지도는 중력 정렬 좌표계에서 만든다. 재투영 띠 문제가 없어진다.
3. 바닥, 하늘, 벽이 있는 장면을 쓴다.
4. 고해상도 depth 렌더링이나 측정 mask 주입을 쓴다.
5. ego 추정 노이즈와 지연 모델을 넣는다.
6. 명령 회전은 최신 yaw로 통일한다.
7. 실제 적용된 명령을 피드백한다.
8. 런타임 세션 상태기계와 리셋을 결합한다.
9. ROS1 gateway를 구현한다.

---

## 3. 추천 구조와 가장 강한 대안

### 3.1 [제안] 추천 R: "명시적 국소 3D 기억 중심의 모듈 계층"

```
OAK-D RGB/depth ─┐            ┌─ D 상위 판단(규칙 상태기계: PROGRESS / OBSERVE / HOLD / RECOVER)
VIO+IMU(PX4 EKF2)┼─ A 인지 ─┐ │        ▲ 실행가능성·정보부족·피드백
                 │          ├─ C 국소 3D 기억(프레임 버퍼 + 링 버퍼 voxel) ─┤
                 └─ B 상태추정(ego 품질, 동적객체 track) ┘ │        ▼ 목적(goal dir, 관측 요구)
                                                         E 국소 운동 생성 ── F 실행 감시 ── G PX4 velocity
                                                         (A안: 표본 기반 primitive 평가 / C안: 학습 정책)  ▲
                                                                      ▲─────── 추종오차·stale·위반·재계획 사유 ┘
```

**이 구조를 권하는 이유**
1. **감사에서 찾은 실패를 구조로 막는다.** §1.3의 불일치 1–4(자세, invalid = free, 해상도, 바닥)는 정책 내부가 아니라 인지·기억 계층의 계약 문제다. 명시적 상태(occupied / free / unknown / stale / dynamic)를 두면 각각을 독립적으로 시험할 수 있다.
2. **좁은 FOV에서 가장 큰 효과는 "무엇을 기억하는가"를 정해 준 기억에서 나왔다.**
   - Malczyk·Kulkarni·Alexis, ICRA 2026, arXiv 2602.01266(전문 확인): 고정 카메라에 3상태 격자를 넣자 충돌이 32.4 %에서 4.8 %로 줄었다. 대신 시간초과가 2.3 %에서 9.7 %로 늘었다(시뮬).
   - 순환망만으로는 공간 기억이 약했다(2026-11-29 보고서). 과제가 달라서 우리 효과 크기로 옮길 수는 없다(INFERRED).
3. **VIO 점프에 대응할 수단이 생긴다.** NanoMap(Florence 외, ICRA 2018, arXiv 1802.09076, 전문 확인) 시뮬 결과다.
   - 0.5 m 자세 점프를 무시하면 충돌이 18 %, 2 m 이상이면 50 %를 넘었다.
   - 저장된 depth 프레임의 자세를 다시 잡으면 5 % 미만이었다.
   - 우리 VIO는 손에 든 시험에서 0.73 m와 1.19 m 점프가 있었다(DECLARED). 프레임 버퍼를 두면 지도를 다시 만들 수 있다.
4. **학습 위치를 실험으로 정할 수 있다.** E 계층을 A안(비학습 표본 평가)과 C안(학습 정책)으로 바꿔 끼워도 나머지는 같다. 그래서 "학습이 실제로 필요한가"를 같은 정보 조건에서 비교할 수 있다(§9).
5. **월드모델 확장의 검증 경로가 분명하다.** 예측은 별도 층에 둔다. 관측 증거와 섞지 않고, 관측된 voxel에 대해서만 채점한다(§8).

**R 안의 기본 학습 위치 [제안]**
- A안(비학습)을 먼저 완성한다. 기준선이면서 안전 envelope 검사기이기도 하다.
- C안(국소 운동 학습)은 A안의 실패 유형이 측정된 뒤에 학습한다.
- B안(상위 판단 학습)은 상태 분기(save/restore)가 필요하다. Isaac에서 현재 지원되지 않으므로(IMPLEMENTED, 이전 감사) 가장 늦게 둔다.

### 3.2 [제안] 가장 강한 대안 S: "정답으로 지도한 latent 기억을 가진 단일 학습 정책"

**구성:** depth(+mask) CNN + GRU latent → velocity·yaw rate. 학습 중에만 latent에서 occupancy·visibility 격자, 동적 객체 상대 상태, 지연 후 상태를 디코딩하게 지도한다(MAD arXiv 2606.04534, SkyDreamer arXiv 2510.14783 계열, 전문 확인). 해석 가능성은 디코딩된 격자로 확보한다.

**S가 이기는 조건 [INFERRED]**
- 명시 지도 갱신이 얇은 막대, invalid depth, 측정 잡음에 취약해 오경보나 누락이 많을 때
- 같은 정보 조건에서 학습 정책이 규칙 판단보다 크게 나을 때
- VIO 정합 비용이나 위험이 latent 쪽에서 더 작을 때

**S가 지는 조건**
- 해석 가능한 3D 기억이 요구 사항일 때. 디코딩된 격자는 행동에 쓰인 증거임이 보장되지 않는다. MAD에는 지도 수치 지표와 안전 검사가 없다(evidence/05).
- 분포 밖 배치일 때
- 실패 원인을 분리해야 할 때

**판별:** §17의 X3–X4. 같은 정보와 예산에서 R(A안 또는 C안)과 S를 보류 배치, VIO 드리프트·점프 조건으로 비교한다.

---

## 4. 모듈 명세 (기능 책임이며, 별도 신경망을 뜻하지 않는다) [제안]

| 모듈 | 책임 / 책임 밖 | 입력 → 출력 | 상태 | 주기, stale 판정 | 좌표계 | 실패 상태 | 피드백 | 학습 | 독립 지표 |
|---|---|---|---|---|---|---|---|---|---|
| A 인지 | depth 유효성 분류(valid, invalid, MinZ 미만, 하늘·가짜 의심, 바닥), 동적 객체 검출과 3D 측정, 정적 점군 / 지도 갱신·경로 판단은 하지 않음 | SensorPacket → 분류된 depth, ObjectMeasurement[] | 없음(프레임 단위) | 30 Hz 입력, 10 Hz 처리. 캡처 나이 > T_stale_A(제안 0.25 s, 기존 runtime 값)면 거부 | C(광학), 출력 점은 B 경유 O | 프레임 거부, 검출기 실패 | 거부율, invalid 비율을 F에 | 검출기만 학습(사전학습 + 실사 미세조정). depth 분류는 규칙 | 클래스별 정밀도·재현율(실측 mask 대조), 검출 재현율·위치 오차 |
| B 상태추정 | ego pose·속도와 품질(공분산, 점프 감지, 지연), 동적 객체 track / VIO 자체는 외부(OpenVINS + EKF2) | EKF2 odom, IMU, ObjectMeasurement → EgoState, ObjectEstimate[] | track 목록, VIO 점프 이력 | odom 30–50 Hz, IMU 200 Hz. odom 나이 > 50 ms 또는 점프 감지 시 품질 저하 | O(중력 정렬 VIO 좌표계, ENU) | VIO 발산, 점프, track 유실 | 품질 등급, 점프 이벤트를 C·D·F에 | 없음(KF). 필요 시 동적 객체 운동 모델만 학습 | ego 오차(시뮬 GT 또는 실측 루프), 점프 감지 지연, track 위치 RMSE, 공분산 보정 |
| C 국소 3D 기억 | 관측 증거의 유지, 감쇠, 재정합, 클래스 질의 / 미래 예측은 별도 층(§8) | 분류된 depth + EgoState + ObjectEstimate → LocalMapState | 프레임 버퍼(N개 depth + 상대 자세), 링 버퍼 voxel | 10 Hz 통합. voxel별 마지막 관측 시각으로 stale 판정 | M(O 축과 평행, 기체 중심, voxel 단위 이동) | 통합 시간 초과, 점프로 무효화 | 클래스 질의, 정보 부족 영역, 기억 품질을 D·E에 | 없음(명시). 예측 head는 §8 | 클래스 정확도, 시야 밖 재현율 대 경과시간, 위험 오판(false-free), 갱신 시간 |
| D 상위 판단 | 목적 진행, 관측 필요, 실행 가능성으로 모드 선택 / 연속 명령은 만들지 않음 | DecisionContext → 모드, 하위 목적(goal dir, 관측 요구 yaw 범위) | 현재 모드, 체류시간, 실패 이력 | 사건 구동 + 최소 0.1 s 주기. 하위 피드백 나이 > 0.3 s면 HOLD | H(heading) | 실행 가능 후보 없음 → HOLD/RECOVER | 모드와 사유를 기록 | 처음엔 규칙. B안은 필요성이 입증된 뒤 | 모드별 결과, 불필요한 전환 빈도, 판단 후회값(분기 가능 시) |
| E 국소 운동 생성 | 목적을 실행 가능한 velocity·yaw rate로 변환 / 장기 경로 탐색은 하지 않음 | 모드, 목적, LocalMapState, EgoState, 동적 객체 → MotionReference | (C안) 정책 hidden state | 10 Hz. 입력 지도 나이 > 0.2 s면 무효 | H에서 생성, 명령은 H 또는 O로 표시 | 실행 가능 primitive 없음, 추론 시간 초과 | 실행 가능성 점수, 여유, 예상 정보 이득을 D에 | A안 비학습 / C안 학습 | envelope 여유, 시간당 진척, 추론 지연 |
| F 실행 감시 | 명령 유효기간, stale 입력, 추종 오차, 제약 위반, 계산 실패 감시와 대체 행동(감속, hover) / 경로 설계는 하지 않음 | MotionReference, EgoState, LocalMapState, 타이밍 → 최종 명령, ExecutionFeedback | 위반 이력, 대체 행동 상태기계 | 20–50 Hz(gateway 주기). 명령 나이 > 유효기간이면 대체 행동 | O(PX4 송신) | 대체 행동 진입 | 모든 실패 사유를 D·E에 | 없음 | 개입률, 대체 행동 진입 원인 분포, 감지 지연 |
| G 비행제어 | velocity·yaw rate 추종(PX4 v1.17 offboard) / 상위 판단은 없음 | 최종 명령 → 모터 | PX4 내부 | 수백 Hz | O(NED, MAVROS가 변환) | offboard 이탈, 추력 포화 | 추종 오차와 모드를 F에 | 없음 | 계단 응답(지연, 상승시간, 오버슈트), 추종 RMSE |

**피드백 경로 [제안]**
- E가 실행 가능 후보를 못 찾으면 사유와 함께 D에 알리고, D는 HOLD나 OBSERVE로 바꾼다.
- F의 추종 오차 초과, 명령 stale, 지연 초과는 E에 알려 속도 상한을 낮추게 하고, D에는 모드 재판단을 요청한다.
- B가 VIO 점프를 감지하면 C를 재정합하거나 무효화하고, D에는 정보 부족(지도 불신)을 알린다.
- 계산 실패(E 추론 시간 초과)가 나면 F가 직전 명령을 유효기간까지 유지한 뒤 감속한다.

**[확정] 안전 계층의 지위:** 사용자 규칙(2026-11-25)에 따라 F의 감속과 개입은 보조 수단이다. 개입률을 지표로 보고하고, 시뮬 평가에는 F 개입을 끈 arm을 둔다.

**[제안] D의 임무 모드:** SEARCH / DETECT_CONFIRM / OBSERVE / FINAL_APPROACH / RE-SEARCH와 안전 모드 HOLD / RECOVER로 둔다. FINAL_APPROACH는 다음 조건에서만 진입한다: track 확정, 지도상 가시선 확보, VIO 품질 정상, d ≤ d_start. D가 받는 목적 입력은 목표 지점이 아니라 다음 세 가지다.
- **드론 존재 확률 층(TargetBelief, §6):** 시점 후보마다 "드러나는 확률 질량"을 매긴다.
- **OBSERVE 중 관측 조건:** 거리 범위, 가시선 확보, 시야 중심 유지
- **정보 부족 상태**

---

## 4A. 안전 필터 재설계: 속도 크기만 줄이는 방식에서 바꾼다

**현행 (IMPLEMENTED)**
- riskcap: 명령 방향의 카메라 sector 여유와 TTC로 속도 크기만 줄인다. 방향은 유지한다(`speed_governor.py:465-475`).
- 시야 밖 cap: 기체 기준 ±33.35° 밖으로 향한 명령을 1 m/s로 줄인다(`navrl_camsafe.py:85-92`).
- 둘 다 지연된 명령을 최신 프레임으로 다룬다(시뮬). 런타임은 캡처 시점에 적용한다.

**한계**

| # | 한계 | 결과 |
|---|---|---|
| L1 | 방향을 바꾸지 못하고 멈추기만 한다 | 비스듬한 접근에서 불필요하게 정지한다. 시간초과와 진동 |
| L2 | 명령 방향만 검사하고 실제 미래 궤적(현재 속도 + 지연 + 응답)은 보지 않는다 | 방향을 바꾸라는 명령이 즉시 운동을 바꾸지 못한다. 지연 p95 약 185 ms(DECLARED) + 미측정 명령·응답 지연 |
| L3 | invalid를 빈 공간으로 읽는 입력을 쓴다 | 가장 위험한 곳에서 필터가 눈이 멀어 있다 |
| L4 | 시야 밖 cap은 "안 본 곳으로 움직이지 마라"의 각도 대리 규칙이다 | 기억된 빈 공간은 시야 밖이어도 안전하고, 처음 보는 공간은 1 m/s라도 위험하다. Malczyk ICRA 2026(시뮬, 다른 과제): 시야 내 이동 제한은 기억이 없을 때 충돌 32.4 % → 19.6 %. 격자 기억이 있을 때는 추가 효과 없음(4.8 % 대 5.1 %) |
| L5 | 움직이는 객체의 안전거리를 표현하지 못한다 | 비접촉 조건(d ≥ d_min)을 보장할 수단이 없다 |
| L6 | 조용히 줄인 명령이 정책의 이전 행동 채널에 섞인다 | 정책이 필터에 기대는지 측정할 수 없다. 개입량이 보이지 않는다 |

**[제안] F의 안전 필터: 예측형, 방향 수정형, 지도 결합**
1. **지연 보상:** 이미 보낸 명령과 지연 추정 t_ℓ로 명령이 실제로 적용될 시점의 상태 x̂(t+t_ℓ)를 예측한다. 운동 모델은 PX4 속도 루프의 1차 지연 τ_v와 가속 상한 a_max다. 실기 계단 응답이 오기 전까지는 보수적 사전값을 쓰고 무작위화한다.
2. **후보 생성:** 원하는 명령 v_des 주변에서 후보 속도 N개를 뽑는다. 방향 회전, 크기 축소, 수직 성분을 섞는다. yaw rate는 상한만 적용하고 그대로 통과시킨다.
3. **후보 검사:** 각 후보마다 "후보로 이동 → 제동" 궤적을 horizon H ≥ t_ℓ + v/a_max에 걸쳐 굴린다. 다음 집합과의 교차를 검사한다.
   - 알려진 점유와 오래된 점유(pose_unc만큼 확장)
   - 모름. 단, 기체 주변 작은 구는 free로 가정한다(Oleynikova JFR 2020 방식)
   - 동적 객체의 안전거리 구역: 예측 위치 + 공분산 확장 + d_min
   - 고도 범위
4. **선택:** 통과한 후보 중 ‖v − v_des‖_W가 가장 작은 것을 고른다. W는 방향 유지와 크기 유지의 상대 가중치다. 통과 후보가 없으면 BRAKE를 쓰고, BRAKE 궤적도 검사한다. BRAKE마저 실패하면 "회피 불가" 사건으로 기록한다. 이것이 동역학적으로 피할 수 없는 상황의 지표가 된다.
5. **피드백:** 개입량 ‖v_out − v_des‖, 개입 사유, 통과 후보 비율을 ExecutionFeedback으로 D, E와 학습에 돌려준다. 학습에서는 개입량을 벌점으로 쓰고, 필터를 끈 평가 arm으로 의존도를 잰다.

**[제안] yaw를 걸지 않는 이유:** yaw는 기체를 이동시키지 않고 모르는 공간을 알려진 공간으로 바꾸는 수단이다. 모르는 공간으로의 이동만 막으면 "먼저 보고, 그다음 움직인다"는 행동이 구조적으로 유도된다. 각도로 만든 시야 밖 cap보다 원리에 맞다(L4).

**[제안] 계산 비용:** 후보 N(예: 64–256) × 궤적 step × 지도 질의다. Isaac에서는 env별로 batch 처리한다. Orin NX 시간은 측정 대상이다(B0, X1).

**선행 사례 (2026-11-29 노트, 확인 수준 그대로)**
- ZJU 2026 PPO + CBF 필터(시뮬). 필터 단독 효과는 분리되지 않았다.
- NavRL의 velocity-obstacle shield
- LECO의 단기 검사와 A* + MPC 대체: 네트워크가 결정의 88.6–95.8 %를 냈다.
- 이 사례들은 개입형 필터가 쓰이고 있다는 근거일 뿐이다. 우리 설정에서 어느 필터가 나은지는 아래 X2-F로 판별한다.

**[제안, 사용자 요청 2026-11-30] 현행 필터를 고쳐 가는 사다리.** 여섯 한계는 모두 현행 riskcap 틀 안에서 고칠 수 있다. 위 F 필터는 그 수정을 모두 합친 것이다. 각 수정의 기여를 분리하기 위해 하나씩 더한다.

| 단계 | 수정 | 고치는 한계 |
|---|---|---|
| S0 | 현행 | — |
| +R1 | 명령 방향 ± 회전 후보를 검사해 여유가 충분한 가장 가까운 방향 선택 | L1 |
| +R2 | 여유를 "현재 속도 + t_ℓ 동안의 이동 + 제동" 예측 궤적에서 측정 | L2 |
| +R3 | invalid, MinZ 미만, 하늘 의심 영역을 보수적 거리의 장애물로 입력 | L3 |
| +R4 | 각도 cap 대신 기억의 알려진 빈 공간 여부와 경과시간으로 상한 결정 | L4 |
| +R5 | 추적 드론을 예측 위치 + 공분산 + d_min 금지 구역으로 입력. FINAL_APPROACH에서만 종료 반경까지 축소 | L5 |
| +R6 | 개입량 출력, 이전 행동 채널에 실제 적용 명령, 학습에 개입 벌점 | L6 |

**최적성 판단 방법 [제안].** 전역 최적성은 증명하지 않는다. 다음 넷을 보고한다.
1. **정의상 최적성:** "제약을 지키며 원래 명령을 최소 변경"이라는 목적에 대해 최근접 통과 후보 선택은 구성상 최적이다. 지도, 지연, 운동 모델이 맞다는 전제가 붙는다. 남는 질문은 그 전제의 정확도다.
2. **oracle과의 차이:** 같은 계획기에 GT 기하, 정확한 상태, 지연 0을 쓰는 oracle 필터를 붙인다. 제안 필터와의 차이가 개선 여지의 상한이다.
3. **파레토 비교:** 충돌, 시간초과, 첫 탐지 시간, 개입량 평면에서 S0, 사다리 각 단계, oracle을 비교한다. 지배당하는 단계와 기여 없는 수정은 뺀다. 보류 배치에서 신뢰구간과 함께 본다.
4. **민감도:** 여유, horizon, 후보 수 변화에 대한 평탄성을 본다.

보고 형식은 "시험한 설계군 안에서 비지배, oracle과의 차이 X, 회피 불가 사건 Y"다.

**[제안] 판별 실험 X2-F:** 같은 계획기 A, 같은 지도, 같은 배치에서 사다리 S0 → +R1 … +R6과 oracle을 비교한다. 요약하면 다음 네 arm이 대표 비교다.

| arm | 내용 |
|---|---|
| S0 | 현행: 속도 크기 축소 + 시야 밖 cap |
| F1 | 방향 수정만(지연 예측 없음, 현재 위치 기준) |
| F2 | F1 + 지연 예측과 제동 궤적 검사 |
| F3 | F2 + 기억 기반 모름 금지(시야 밖 cap 제거) |

- **지표:** 충돌, 안전거리 위반, 시간초과, 첫 탐지 시간, 개입률과 개입량, 명령 급변(jerk), 회피 불가 사건 빈도
- **판정:**
  - F1 ≈ F2면 지연 예측을 뺀다.
  - F3가 F2보다 충돌이 같거나 적고 탐지가 빠르면 시야 밖 cap을 제거한다.
  - S0가 비열등이면 단순한 S0를 유지한다.

---

## 5. 좌표계와 velocity 인터페이스

### 5.1 좌표계 [제안]

| 기호 | 정의 | 비고 |
|---|---|---|
| O | VIO/EKF2 국소 좌표계. 중력 정렬, ENU(MAVROS 관례), 원점은 VIO 시작점 | 드리프트와 점프가 있다. 시뮬에서는 GT world + 추정 오차 모델 |
| B | body FLU | MAVROS 관례. PX4 내부는 FRD/NED |
| H | heading 좌표계: 원점 기체, z는 중력 반대, x는 body x의 수평 투영 | 현재 시뮬의 "vehicle frame"과 같다(IMPLEMENTED `vehicle_frame_quat_from_quat`) |
| C | OAK RGB 광학 좌표계(x 오른쪽, y 아래, z 앞) | depth가 정렬되는 좌표계(MEASURED camera_info) |
| M | 지도 좌표계: 축은 O와 평행, 원점은 기체 근처 voxel 격자점 | O를 정수 voxel만큼 평행이동한 것이다. 회전 재표본화가 없다 |

### 5.2 velocity 명령 선택지 (현재 코드 확인 결과 기반)

| 선택지 | 내용 | 현재 상태 | 장점 | 단점 |
|---|---|---|---|---|
| V1 | vx, vy(H) + z 위치 유지 1.5 m + yaw rate | 시뮬: vx, vy + 고도 PI + yaw rate(IMPLEMENTED). 실기: mask 1507(DECLARED 설계) | 기존 코드·설계와 같고 수직 위험이 낮다 | 3차원 이동 불가. 고도 기준이 EKF 원점(바닥 높이와 다름, P2-5) |
| **V2 (권장)** | vx, vy, vz(H) + yaw rate, 모드 플래그 `ALT_HOLD`이면 vz 대신 z 목표 | 없음 | 3D 커리큘럼 축을 수용하고, ALT_HOLD 모드로 V1을 그대로 재현한다 | 수직 제약(고도 대역, 천장·바닥)을 F가 감시해야 한다 |
| V3 | vx, vy, vz + yaw 각도 목표 | 없음 | PX4가 heading 폐루프를 맡아 지연에 강하다 | 시선과 이동을 함께 정하는 10 Hz 생성기와 맞지 않는다. 학습 정책은 yaw rate가 자연스럽다 |

**V2를 권하는 근거**
- **yaw rate 유지:** 좁은 FOV에서는 진행 방향과 시선이 결합돼야 한다. 문헌은 시선 정렬 보상과 시야 cone 제약이 충돌을 크게 줄였다고 보고한다(2026-11-29 보고서, 시뮬). offboard yaw는 MC_YAWRATE_MAX 200°/s로만 제한된다(DECLARED, 기체 팀의 v1.17.0 소스 판독). 그래서 상한은 우리 F가 강제해야 한다. yaw rate 명령은 이 상한을 직접 다룬다.
- **명령 회전 시점 [제안]:** MotionReference에 생성 시점의 기준 yaw를 함께 싣는다. gateway(F)는 송신 주기마다 최신 yaw로 H → O 변환을 한다. 시뮬 제어기의 100 Hz 현재 yaw 회전과 일치하고, §1.3-7의 불일치를 없앤다.
- **[미정]** 수직 이동이 연구 요구에 언제 들어오는지는 커리큘럼 축(§12)으로 둔다. 인터페이스는 처음부터 V2로 만든다.

---

## 6. 데이터 구조 명세 [제안, 구현 초안]

아래 필드 속성은 다음 형식으로 적는다: `dtype[shape] 단위, 좌표계, 기준 시각, validity, 불확실성, 생성 → 소비, GT 사용 가능 여부, 저장/전송 필요 여부`. 별도 표시가 없으면 "GT 없음(배포 입력)"이다. GT 필드는 접두사 `gt_`를 붙인 별도 구조(`TrainingOnlyLabels`)에만 둔다. 배포 코드 경로에서 이 구조를 import하면 테스트가 실패하게 한다.

```python
from dataclasses import dataclass, field
from enum import IntEnum
import numpy as np

@dataclass(frozen=True)
class CameraModel:
    width: int; height: int                 # px. 624x468 (setting D, DECLARED). The sim must render the same.
    fx: float; fy: float; cx: float; cy: float   # px. [UNDECIDED] 473.8 (DECLARED) vs 500.47 (camera_info). Re-calibrate.
    distortion_model: str                   # "none" | "rational_polynomial"; RGB D has 8 coefficients (camera_info), depth D = 0
    distortion: np.ndarray                  # float64[8]
    depth_frame: str                        # "oak_rgb_camera_optical_frame" (depth aligned on device, MEASURED camera_info)
    T_body_cam: np.ndarray                  # float64[4,4], B <- C. (0.075, 0, 0.025) m, level (DECLARED, photo); 2.5 deg pitch [UNDECIDED]
    T_body_cam_cov: np.ndarray              # float64[6,6] mount uncertainty (photo estimate -> large prior)
    source: str                             # "calibration file id" | "declared" -> carry the evidence status

class DepthClass(IntEnum):                  # A -> C, D. Every pixel gets exactly one class.
    VALID = 0; INVALID_SENSOR = 1           # 0 mm = stereo failure
    BELOW_MINZ_SUSPECT = 2                  # range below MinZ cannot be measured -> "possibly very near", not free
    SKY_OR_FAKE_SUSPECT = 3                 # suspected fake depth (sky false wall, MEASURED 76.9 %)
    FLOOR = 4; DYNAMIC_OBJECT = 5           # pixels inside a dynamic-object mask (A); excluded from the static map
    OUT_OF_RANGE = 6                        # beyond the max trusted range (e.g. resolution > voxel size)

@dataclass
class SensorPacket:                         # A input. Timestamps are on one host clock (depthai device time -> host map)
    t_capture: float                        # s, device capture time mapped to host (latency reference point)
    t_arrival: float                        # s, host arrival; t_arrival - t_capture is logged every frame
    rgb: np.ndarray                         # uint8[468,624,3], C, t_capture, no validity (exposure UNKNOWN)
    depth_mm: np.ndarray                    # uint16[468,624], C (aligned to RGB), 0 = invalid
    depth_class: np.ndarray                 # uint8[468,624] DepthClass, made by A
    depth_sigma_m: np.ndarray               # float16[468,624] stereo range uncertainty (f*B / disparity model; f*B 29.88 px*m DECLARED)
    cam: CameraModel
    T_odom_body_at_capture: np.ndarray      # float64[4,4], from B by INTERPOLATING to t_capture (not done today, Q3)
    pose_cov_at_capture: np.ndarray         # float64[6,6]
    exposure_s: float | None                # not recorded today -> None (UNKNOWN, data request)
    frame_id: int                           # trace id

@dataclass
class EgoState:                             # B -> C, D, E, F
    t: float                                # s, estimate time (EKF2 odom stamp)
    p_O: np.ndarray                         # float64[3] m, O
    q_O_B: np.ndarray                       # float64[4] xyzw, full attitude
    v_O: np.ndarray                         # float64[3] m/s, O (H frame = yaw rotation of this)
    w_B: np.ndarray                         # float64[3] rad/s, body rate
    cov: np.ndarray                         # float64[9,9] (p, attitude, v); EKF2 output if available, else a model
    quality: int                            # 0 = OK, 1 = DEGRADED (covariance / innovation threshold), 2 = JUMP_DETECTED, 3 = LOST
    last_jump_t: float | None               # s; jump = |dp| exceeding a dynamics-consistent bound
    jump_delta_O: np.ndarray | None         # float64[6] estimated jump (used to re-pose the frame buffer)
    age_s: float                            # now - t at consumption; F decides staleness
    # sim only: gt_* lives in TrainingOnlyLabels

@dataclass
class ObjectEstimate:                       # B -> C (exclude from static map), D, E (avoid)
    track_id: int
    t_last_meas: float                      # s, last measurement time
    p_O: np.ndarray; v_O: np.ndarray        # float64[3] m, m/s (constant-velocity KF)
    cov: np.ndarray                         # float64[6,6] position/velocity covariance = POSITION uncertainty
    detection_confidence: float             # [0,1] detector score = EXISTENCE / identity confidence (NOT equated with position uncertainty)
    existence_prob: float                   # [0,1] track existence (detection history)
    extent_m: np.ndarray                    # float32[3] size (measured frontal width 0.165-0.222 m, MEASURED; sim 0.30 m mismatch)
    state: int                              # 0 VISIBLE, 1 OCCLUDED (behind known geometry), 2 OUT_OF_FOV, 3 LOST
    occlusion_reason: int                   # occluded / out of view / detector miss: kept apart

class VoxelState(IntEnum):
    UNKNOWN = 0; FREE = 1; OCCUPIED = 2
    STALE_OCCUPIED = 3; STALE_FREE = 4      # observed in the past but older than the trust time (age > tau_trust)
    DYNAMIC = 5                             # occupied by a tracked object at the last observation (not in the static layer)

@dataclass
class LocalMapState:                        # C -> D, E, F. Ring buffer; numbers below are candidates (see 7.7)
    t: float                                # s, last integrated frame
    origin_M_in_O: np.ndarray               # float64[3] m; integer voxel steps only (no resampling)
    voxel_m: float                          # 0.10 / 0.15 / 0.20 candidates
    dims: tuple[int, int, int]              # e.g. (64,64,24)
    log_odds: np.ndarray                    # int8[X,Y,Z] clamped log-odds (OctoMap-style clamp keeps it updatable)
    last_obs_t: np.ndarray                  # float16/uint16[X,Y,Z] s since map epoch (age source)
    n_obs: np.ndarray                       # uint8[X,Y,Z] observation count
    evidence_kind: np.ndarray               # uint8[X,Y,Z] bit flags: MEASURED_HIT, MEASURED_PASS, SUSPECT(invalid/minz), PREDICTED (8)
    pose_unc_m: np.ndarray                  # float16[X,Y,Z] pose uncertainty accumulated since the last observation (drift x age)
    dynamic_mask: np.ndarray                # bool[X,Y,Z] tracked-object region (ObjectEstimate projection)
    frame_buffer: list                      # last N (10-30) (depth_class, depth_mm, T_O_C, cov, t) for re-posing
    epoch_id: int                           # +1 on a jump re-pose or reset; consumers check it
    def query(self) -> np.ndarray: ...      # -> uint8 VoxelState per voxel (thresholds t_free, t_occ, tau_trust)

@dataclass
class TargetBelief:                         # C (belief layer) -> D, E. Where the hidden drone could be: the "goal" of SEARCH
    t: float
    grid_ref: str                           # the same M grid as LocalMapState (or a coarser 2.5D column grid, candidate in X1)
    presence_logp: np.ndarray               # float32[X,Y(,Z)] log probability that the drone is in the cell (normalised over the search region)
    region_mask: np.ndarray                 # bool: plausible region (flyable space that is not observed-free)
    p_detect_given_visible: float           # detector hit probability when the cell is in view and in range (from detector stats; UNKNOWN for real)
    motion_diffusion_mps: float             # assumed drone speed bound -> probability spreads per step (0 = hovering)
    last_negative_update_t: np.ndarray      # float16: when each cell was last seen with no detection (negative information)
    # update: in-view, unoccluded cells without detection: p <- p*(1-p_d)/Z; with detection: collapse to the track
    # (ObjectEstimate); prediction: dilate by motion_diffusion*dt. Inputs: map visibility (C), detector output (A). No GT.

@dataclass
class DecisionContext:                      # D input. Assembled from B, C, E, F
    t: float
    objective: str                          # [FIXED 11-30] "search_detect_observe" (no goal point)
    mission_mode: int                       # SEARCH / DETECT_CONFIRM / OBSERVE / FINAL_APPROACH / RE_SEARCH (+ safety HOLD / RECOVER)
    target_belief: "TargetBelief"           # SEARCH / RE_SEARCH: expected probability mass revealed per viewpoint candidate
    observe_track_id: int | None            # OBSERVE: the drone being observed (ObjectEstimate)
    standoff_m: tuple                       # (d_min, d_max) [PROPOSED] (2.0, detector reliable range)
    goal_O: np.ndarray | None               # always None in this mission; kept so the interface is reusable
    goal_dir_H: np.ndarray | None           # derived from the chosen viewpoint (SEARCH) or the observation geometry (OBSERVE)
    info_deficit: dict                      # {unknown share in the stopping envelope, stale share, VIO quality, unseen time of object tracks}
    feasible_options: list                  # [(mode, feasibility score, min margin m, expected info gain, compute ms)] from E
    exec_feedback: "ExecutionFeedback"
    mode: int; mode_since_t: float          # current mode, dwell time
    latency_estimate_s: float               # measured capture -> command latency distribution (p95) -> stopping-distance input

@dataclass
class MotionReference:                      # E -> F
    ref_id: int                             # trace id (matched in ExecutionFeedback)
    t_created: float                        # s
    t_capture_basis: float                  # capture time of the data used (delay accounting)
    valid_until: float                      # s; F starts the fallback after this
    frame: str                              # "H" (with yaw_ref_rad) or "O"
    yaw_ref_rad: float                      # yaw used to build H (gateway re-rotates with the latest yaw)
    v_cmd: np.ndarray                       # float32[3] m/s (V2); in ALT_HOLD vz is ignored and z_hold_O is used
    yaw_rate_cmd: float                     # rad/s; our cap enforced by F (PX4 limits offboard only by MC_YAWRATE_MAX)
    alt_mode: int                           # 0 ALT_HOLD, 1 VEL3D
    z_hold_O: float | None                  # m
    limits: dict                            # {v_max, a_max, yaw_rate_max, tilt_max} applied
    source: str                             # "planner_A" | "policy_C" | "fallback"
    predicted_margin_m: float               # minimum margin E expects within the horizon

@dataclass
class ExecutionFeedback:                    # F -> D, E (and log)
    ref_id: int
    t: float
    status: int                             # 0 EXECUTING, 1 CLAMPED, 2 FALLBACK, 3 REJECTED
    reasons: int                            # bit flags: STALE_INPUT, LATENCY_EXCEEDED, TRACKING_ERROR, CONSTRAINT_VIOLATION,
                                            # MAP_EPOCH_CHANGED, INFERENCE_TIMEOUT, VIO_DEGRADED, NO_FEASIBLE
    tracking_err_v: np.ndarray              # float32[3] m/s, commanded - estimated (latency-aligned)
    applied_cmd: np.ndarray                 # float32[4] the command actually sent (the previous-action channel uses this)
    latency_s: float                        # capture -> send
    intervention_share: float               # moving-window share of F interventions (safety-filter-is-auxiliary metric)

@dataclass
class TrainingOnlyLabels:                   # sim only. Never imported by deployment code (test-enforced)
    gt_occupancy: np.ndarray                # bool[X,Y,Z] (same grid as the map)
    gt_ego: np.ndarray; gt_objects: list
    gt_visibility: np.ndarray               # whether each voxel lies inside the camera ray footprint
```

---

## 7. 해석 가능한 국소 3D 기억

**기억이 풀어야 할 문제 [제안]**
- 지금 시야 밖이거나 가려졌거나 depth가 invalid인 영역에 대해, 정지거리 envelope 안의 점유 여부를 "알 수 없음"과 구분해 답한다.
- 그 답의 나이와 자세 불확실성을 함께 낸다.

**평가 기준**
- 위험 오판율(false-free): 실제 점유 voxel을 free로 답한 비율. envelope 안에서 따로 잰다.
- 클래스 정확도
- 마지막 관측 후 경과시간별 재현율
- 갱신 시간

| # | 설계 항목 | 권장 [제안] | 근거 |
|---|---|---|---|
| 1 | 좌표계 | O 축과 평행하고 기체 중심인 링 버퍼(M). 정책이나 계획기 입력용 heading 정렬 crop은 소비할 때만 만들고 저장하지 않는다 | Usenko 외 IROS 2017, arXiv 1703.01416(전문): 3D 원형 버퍼, 이동은 offset 변경만. 회전 재표본화 오차가 없다 |
| 2 | 이동에 따른 정렬 | 정수 voxel 평행이동만 한다. 버퍼 밖으로 나간 셀은 UNKNOWN으로 초기화 | 같은 근거. ROG-Map(arXiv 2302.14819, venue 미확인)의 zero-copy sliding |
| 3 | VIO 오차 누적 | (a) 프레임 버퍼(10–30개 depth + 상대 자세)로 점프 시 지도 재구성(epoch +1). (b) voxel별 pose_unc = 드리프트율 × 나이로 확장하고, 신뢰 시간을 넘으면 STALE로 바꾼다 | NanoMap(전문): 재자세화로 충돌 5 % 미만. Dynablox(RA-L 2023, arXiv 2304.10049) 규칙 τ ≈ voxel / 최대 드리프트율. **우리 드리프트율은 UNKNOWN이므로 측정 먼저** |
| 4 | invalid depth | invalid 픽셀은 통과(free) 증거로 쓰지 않는다. MinZ 미만 의심 픽셀은 근거리 SUSPECT 영역으로 표시한다. 기체 주변 작은 구는 free로, 그 밖 일정 반경은 occupied로 가정하고 실측이 들어오면 덮어쓴다 | Oleynikova 외 JFR 2020, arXiv 1812.03892(전문): unknown을 free로 두면 밀도가 높고 FOV가 좁을수록 위험해진다 |
| 5 | 가림 대 시야 밖 | 광선이 투과한 셀만 free로 둔다. 시야 안에서 가려진 셀은 갱신하지 않아 나이만 늘어난다. 시야 밖 셀도 같다. 질의 결과에 "마지막으로 시야 안에 있었던 시각"과 "마지막으로 투과 관측된 시각"을 둘 다 남겨 구분한다 | 광선 투사 규칙(OctoMap, Voxblox) |
| 6 | 유지, 감쇠, 삭제 | log-odds를 clamp해 갱신 가능하게 유지한다. 나이 > τ_trust면 STALE이고, 계획기는 STALE_OCCUPIED를 점유로, STALE_FREE를 unknown으로 취급한다. 버퍼 밖이면 삭제. 높은 신뢰의 free 증거로만 지운다 | OctoMap clamp [0.12, 0.97](전문). Dynablox의 고신뢰 free. 얇은 막대가 산발 광선 하나에 지워지는 것을 막는다 |
| 7 | 범위, 해상도, 계산량 | 후보 셋을 벤치마크로 고른다(아래 표). 2.5D 열(min/max 높이) 변형을 저비용 비교군으로 둔다 | 정지거리 2.06–2.31 m(v = 2.5 m/s, a = 2 m/s², t_ℓ = 0.2–0.3 s, INFERRED 계산), depth 분해능 0.105 m @ 5 m(DECLARED), 얇은 막대 0.20–0.30 m(IMPLEMENTED bars_h3_thin) |
| 8 | 리셋 | episode 리셋, 실기 세션 시작, VIO 재초기화 시 전체를 UNKNOWN으로 두고 epoch +1. 소비자는 epoch가 바뀌면 hidden state와 이전 결정을 폐기한다 | §2 Q9 런타임 리셋 공백 |
| 9 | 동적 객체 잔상 | ObjectEstimate가 투영된 영역(공분산만큼 확장)은 정적 층 갱신에서 제외하고 DYNAMIC 층에 둔다. track이 떠난 뒤의 free 증거로 잔상을 지운다 | Xu 외 ICRA 2023, arXiv 2209.08258(전문): RGB-D로 추적하고 잔상을 제거, Xavier NX에서 약 40 ms |
| 10 | 관측 증거 대 모델 예측 | evidence_kind 비트로 구분한다. PREDICTED 셀은 안전 envelope 판정(F, E의 충돌 검사)에 절대 쓰지 않는다. 진척과 탐색 판단(D, E의 목적 점수)에만 쓴다 | §8. ALONE(arXiv 2610.11591, 전문)의 신뢰도 분리 |

**7.7 [미정] 지도 범위와 해상도 후보 (벤치마크 X1로 결정)**

| 후보 | voxel | 수평 범위 | 수직 대역 | 셀 수 | 메모리(셀당 6 B 가정) | 시험할 위험 |
|---|---|---|---|---|---|---|
| M-a | 0.10 m | ±3.2 m | 2.4 m | 64×64×24 = 98,304 | 약 0.6 MB/env | 범위가 정지거리 + 여유에 빠듯함 |
| M-b | 0.15 m | ±4.8 m | 2.4 m | 64×64×16 = 65,536 | 약 0.4 MB/env | 0.20 m 막대가 1–2 셀 |
| M-c | 0.20 m | ±6.4 m | 2.4 m | 64×64×12 = 49,152 | 약 0.3 MB/env | 얇은 막대 표현 오차 |
| M-2.5D | 0.10 m 열 | ±3.2 m | 열당 min/max 높이 | 64×64×2 | 작음 | 가지나 돌출 구조를 놓침 |

**X1에서 잴 것**
- 128 env 기준 Isaac GPU 갱신 시간과 VRAM. S3-W는 이미 7,500 MiB 정점이다(MEASURED, GPU 전체 사용량).
- Orin NX 단일 갱신 시간. nvblox 문서에는 AGX Orin 0.05 m TSDF 0.5–0.8 ms가 있지만 Orin NX 수치는 없다(evidence/05).
- GT 대비 클래스 정확도와 envelope 내 위험 오판율
- 경과시간별 시야 밖 재현율
- 드리프트·점프 주입 시 위험 오판율

---

## 8. 월드모델 확장

**Current direction, D-2026-12-02-4/-6/-7.** The map is built online without a prior map or density information.
The scoped WM-0 development study found no gain from perfect occupancy over unknown-as-free; this is a limit of
that 2-D study, not evidence that occupancy completion can never help. Occupancy prediction is no longer the main
learned component. Unknown-as-free stays the baseline treatment of unknown space for the target-motion belief.
The safety filter retains its measured-space rules; the belief's optimistic occupancy treatment does not make
unknown space executable.

| Component | Current role | Learned component |
|---|---|---|
| Measured map | Retain observed static geometry and unknown/stale status under ego motion (§7) | None required; prediction cannot overwrite measured evidence |
| Hidden-target motion | Predict target-position probability after loss on the vehicle's own incomplete map | Goal heatmap and behaviour residual, constrained by a differentiable route layer |
| Null detection | Remove probability according to the deployable sensor model and actual non-detection | Exact Bayes update, not learned |
| Viewpoint selection | Score which target probability can be revealed by a safe camera motion | Compare forecasts through the same viewpoint rule; geometric visibility remains explicit |

The main proposed method is the goal-conditioned neural motion filter in §23.2. Structure-only method A and the
pure-network alternative C are comparisons, not earlier versions that can be dropped after observing results.
Goal-directed, patrol, wander, wall-following and ETH-shaped target behaviours must support held-out-family tests.

**Outputs and evaluation.** The output is a normalised forecast of hidden target position over specified horizons,
with its probability and calibration exposed for viewpoint selection. The exact forecast horizons, losses,
calibration diagnostics and comparison budgets belong in the future method preregistration. Required task outputs
are M1 (first acquisition), M2 (reacquisition) and collisions, with held-out maps and target behaviour families.
The hybrid must improve over both A and C without increased collisions; the true-generator oracle is an upper
reference. Prediction is excluded from F's safety decisions and from the measured static map. Adversarial and
shuffled predictions remain controls of that separation and of forecast utility. No performance or novelty claim
is established by selecting this architecture. The former voxel-occupancy IoU/BCE/ECE study is a deferred direction,
not the current main-method gate. See the scoped WM-0 result and limitations linked from D-2026-12-02-6.

---

## 9. 학습 방법 비교

같은 문제 정의를 쓴다: 가려진 드론 탐색·탐지 후 비접촉 관측(§0).
- **A의 판단:** 존재 확률에 대한 시점 정보이득(geometric next-best-view)과 규칙 모드다.
- **B가 학습하는 것:** 시점·모드 선택의 장기 가치
- **C가 학습하는 것:** 지도와 존재 확률을 조건으로 한 국소 운동, 즉 velocity + yaw rate

| 항목 | A: 비학습 | B: 상위 판단 학습 | C: 국소 운동 학습 | D: 통합 학습(=S) |
|---|---|---|---|---|
| 필요한 데이터 | 없음(파라미터 조정용 시뮬 rollout) | 결정 상태별 분기 rollout 결과(상태 복원 필요) | 시뮬 상호작용 수백만–수천만 step(INFERRED, 기존 PPO 규모) | C 이상 + 디코더 라벨 |
| 학습 비용 | 0 GPU-h + 파라미터 탐색 | 분기 생성이 지배적. Isaac에 save/restore 부재(IMPLEMENTED, 이전 감사) | 기존 단위: seed당 3,000 epoch 약 4.0 GPU-h, 12,000 epoch 약 11.3 GPU-h(MEASURED, 128 env, 4,096 step/epoch, 3.5–4.4 s/epoch). 지도 입력 추가 비용은 UNKNOWN(X1) | C와 비슷하거나 더 큼(디코더 + 순환 BPTT) |
| 추론 비용 | primitive N개 × 지도 질의. Orin NX 미측정 | A + 작은 MLP | 작은 CNN·MLP. 문헌의 Orin NX 1–15 ms(2026-11-29 보고서) | 비슷 |
| 해석 가능성 | 높음(모든 판단이 지도 질의) | 중간(가치 출력 보정 가능) | 중간(입력이 해석 가능한 지도, 출력은 블랙박스) | 낮음(디코더 출력이 행동 근거임이 보장되지 않음) |
| 실패 원인 분리 | 쉬움 | 쉬움(선택 후회값) | 중간(지도 정답 주입 oracle로 분리 가능) | 어려움 |
| 분포 밖 처리 | 규칙이 그대로 일반화하지만 보수적 | 보류 규칙으로 되돌림 | 지도가 정규화된 입력이라 외형 변화에 강할 가능성(INFERRED) | 외형 변화에 취약할 가능성(INFERRED) |
| RTX 3070 현실성 | 높음 | 낮음(분기 비용, 복원 구현) | 중간. VRAM 여유가 작음(S3-W 7.5 GB 정점) | 중간–낮음 |
| Gazebo 처리량 제약 | 평가만 하면 되어 문제 없음 | Gazebo 학습 불가(약 10 env-step/s 실시간, MEASURED RTF) | Gazebo 학습 불가. Isaac에서 학습 | 같음 |

**결정 [제안]**
- A를 먼저 만든다. 지도·인지·제어기의 검증 harness이자 안전 envelope 검사기이고, 비교 기준선이다.
- C는 X3에서 A 대비 이득이 있을 때만 채택한다. A와 같은 지도, 같은 GT 접근, 같은 F를 쓴다.
- B는 A나 C의 실패가 "모드 선택 오류"로 분해되고 상태 복원이 구현된 뒤에만 한다.
- D(=S)는 X4에서 R과 같은 예산으로 비교한다.

---

## 10. 학습 대상과 동결 대상 [제안]

| 구성 | 학습 | 동결 / 비학습 | 조건 |
|---|---|---|---|
| A의 depth 분류(invalid, MinZ, 하늘, 바닥) | 아니오 | 규칙 + 실측 mask 통계 | — |
| A의 동적 객체 검출기(RGB) | 예(사전학습 backbone + 실사 미세조정) | backbone은 기본 동결 | 실사 보류 재현율이 목표 미달이고 head만으로 정체될 때 unfreeze |
| B(VIO, EKF2, KF) | 아니오 | 외부·해석 모델 | 동적 객체 운동 예측만 X5 이후 학습 후보 |
| C 명시 지도 | 아니오(감쇠·임계값은 X1 격자 탐색) | — | — |
| C 예측 층(§8) | 예 | 인지·지도 동결 | X1·X3에서 unknown 때문에 시간초과가 우세할 때만 |
| D 상위 판단 | 아니오(규칙) | — | B안 조건(§9) |
| E 국소 운동 | A안 아니오 / C안 예(policy + value) | 인지·지도·예측 층 동결 | X3 |
| F, G | 아니오 | — | — |

---

## 11. 단계별 학습 계획 [제안]

| 단계 | 시작 조건 | 학습 파라미터 | 동결 | 입력 데이터 | supervision / loss | validation | 종료 기준 | 실패 시 수정 범위 | 다음 단계 근거 |
|---|---|---|---|---|---|---|---|---|---|
| 1. 관측·좌표계·센서 파이프라인 검증 | 사용자 결정 Q2(계보 승인) | 없음 | — | 시뮬 렌더(전체 자세 카메라 + 바닥 + 하늘), 현장 자료(mask, 실외 239쌍) | 단위 시험: 좌표 변환 왕복, 보간된 자세, depth 클래스(실측 mask와 비교), 바닥·하늘 오경보 | 양성·음성 대조 쌍(알려진 결함 mutant가 반드시 실패) | 모든 시험이 비공허하게 통과 | 센서 모델과 변환 코드만 | 계약이 고정됨 |
| 2. 공간 기억 독립 검증(X1) | 1 통과 | 없음(감쇠·임계값 격자 탐색) | 인지 | 스크립트 궤적과 원격 조종 궤적, GT 지도, 드리프트·점프 주입 | GT 대비 클래스. 위험 오판 | 보류 배치 | envelope 위험 오판율 ≤ 사전등록 값(측정 뒤 고정), 갱신 시간이 예산 안 | 지도 해상도·범위·감쇠 | 후보 1–2개 확정 |
| 3. 표현·예측 모듈 사전학습(조건부) | 4에서 unknown 기인 시간초과 우세가 측정됨 | 예측 head | 인지, 지도 | 4의 rollout 기록(지도 + 이후 관측 + GT) | 이후 관측된 셀만 BCE + 보정 정규화 | 보류 배치, §8 지표 | 지속성 기준선보다 우월하고 ECE ≤ 목표 | 예측 head 구조와 범위. 실패하면 이 층을 폐기 | 항법 효용 시험 통과 |
| 4. 고정 인지·기억 항법 기준선(A) | 2 통과 | 없음(계획기 파라미터 탐색) | 전부 | Isaac 학습 배치 | — | 보류 배치(평가 전용, §15) | 지표 수렴, 실패 유형 분해 완료 | 계획기와 판단 규칙 | 실패 원인별 비율로 C·B 필요성 판정 |
| 5. 선택한 정책 모듈 학습(C 또는 B) | 4의 실패 분해가 학습 대상을 지목 | C: policy, value | 인지, 지도, (예측) | Isaac rollout, 비대칭 critic(GT 지도 + ego) | PPO. 보상 = 진척 + 충돌 − envelope unknown 진입 − 비시선 이동 − 급변 | 고정 평가 episode의 과제 지표(보상 아님) | 사전등록 지표가 정체(§13 진단 후) | 보상, 입력, LR(§13 절차 순서대로) | A 대비 비열등 이상 |
| 6. 공동 fine-tuning(조건부) | 5에서 고정 표현 병목이 입증됨(probe와 oracle 시험) | 예측 head + policy(낮은 LR) | 명시 지도 계산, 검출기 | 5와 같음 | 5의 손실 + 보조 손실 유지 | 같음 + 지도 지표 퇴화 감시 | 보류 성능 향상과 모듈 지표 비퇴화 | 공동 학습 중단 | — |
| 7. 보류 환경 최종 평가 | 5 또는 6 종료 | 없음 | 전부 | 보류 배치, 외형, 동적 객체 → Gazebo SITL(PX4 v1.17) → 현장 shadow | — | 사전등록 분석 | 보고 | — | — |

**"일단 전체를 end-to-end로 학습"은 기본값이 아니다.** 6단계는 5단계의 실패가 표현 병목으로 진단될 때만 연다.

---

## 12. 커리큘럼 [제안] (축을 하나씩 올린다)

| 축 | 학습시키려는 능력 | 어려움을 올리면 늘어나는 실패 | 진급 기준(복합) | 이전 경험 유지 | 퇴화 발견 | 누출 방지 |
|---|---|---|---|---|---|---|
| 공간 구조 복잡도(밀도, 얇기, 배치 유형) | 좁은 통로 통과, 얇은 장애물 회피 | 정면 충돌, 막힘 시간초과 | 충돌 없는 성공률 ≥ 기준, envelope 위반률 ≤ 기준, 위험 오판 비증가 | 이전 단계 배치를 30–50 % 섞어 표본 추출(INFERRED, 관행값이며 실험으로 조정) | 고정 회귀 세트(각 단계 대표 배치)를 매 평가마다 측정 | 배치 파일을 학습/검증/보류로 분할하고 seed 범위를 분리 |
| 관측 범위와 가림 | 시야 밖 기억 사용, 관측 행동(yaw) | 측면 충돌, 시야 밖 이동 충돌 | 시야 밖 충돌 비율 감소, 시선-이동 각도 분포 안정 | 같음 | 충돌 직전 마지막 관측 경과시간 분포 | 같음 |
| 이동의 3차원성(vz 해제) | 고도 변경을 이용한 회피 | 바닥·천장 근접, 고도 이탈 | 고도 대역 위반 0, 수평 단계 성능 비퇴화 | ALT_HOLD 단계 episode를 혼합 | 수평 전용 회귀 세트 | 같음 |
| 기체 자세 변화(공격적 기동, 카메라 기울기) | 기울어진 카메라 관측 처리 | 기울기 띠 미관측으로 인한 충돌 | 기울기 구간별 성공률 차이 ≤ 기준 | 같음 | tilt 구간 층화 지표 | 같음 |
| 시각 외형(질감, 조명, 막대 외형, 동적 객체 외형) | 외형 불변 인지 | 검출 실패, invalid 패턴 변화 | 외형 보류 세트 비퇴화 | 같음 | 외형 회귀 세트 | 외형 자산을 분할(보류 외형은 학습 미사용) |
| 실측 지연 | 지연에 맞는 감속과 예측 | 고속 충돌, 진동 | 지연 분포 표본(실측 p50–p95)에서 비퇴화 | 지연 0 단계를 섞지 않는다(배포 조건이 아님) | 지연 층화 지표 | 해당 없음 |
| 동적 장애물 | 동적 객체 회피와 track 사용 | 교차 충돌, 잔상 오경보 | 동적 충돌률 ≤ 기준, 정적 성능 비퇴화 | 정적 episode 혼합 | 정적 회귀 세트 | 객체 운동 패턴을 분할 |
| 은닉 난이도(임무 축) | 드론을 가린 장애물 수와 거리, 숨은 위치까지의 가시선 경로 길이, 드론 정지 대 이동 | 탐지 실패, 탐색 중 충돌, 오탐 | 제한시간 내 탐지율 ≥ 기준, 탐색 중 충돌 ≤ 기준, 오탐 ≤ 기준 | 쉬운 은닉 episode 혼합 | 은닉 수준별 회귀 세트 | 숨는 위치 생성 seed와 배치를 분할 |

**[확정] 센서 열화 범위:** 사용자 지시에 따라 연구 축으로 확장하지 않는다. 실측 수준만 반영한다: 측정 invalid mask(MEASURED), MinZ, 하늘 가짜 depth, VIO 드리프트·점프(실측 범위).

**진급 판정:** 평균 보상 하나로 판정하지 않는다. 충돌 없는 성공, envelope 위반, 추정 품질(지도 위험 오판, ego 오차), 실행 유효성(F 개입률, stale 비율)을 함께 본다.

---

## 13. Optimizer와 learning rate [제안. 숫자는 초기값이고 확정이 아니다]

**현 계보의 참고값 (IMPLEMENTED)**
- `WT/aerial_gym/rl_training/rl_games/ppo_navrl_perception_transformer.yaml:32-81`:
  - Adam LR 1e-4 고정(IdentityScheduler, kl_threshold 0.016은 읽히지 않음)
  - grad_norm 1.0, e_clip 0.2, horizon 32, minibatch 2048, mini_epochs 4
  - entropy 0.003, critic_coef 2
  - 별도 central value(LR 1e-4 고정, 주석: 5e-4에서 특권 critic이 발산했음)
- 이 yaml이 S3-W의 기반인지는 launcher 연쇄로 INFERRED다. S3-W warm start의 LR은 checkpoint 값 7.5e-6이었다(MEASURED `train_w_run_report.json`).

| 그룹 | Optimizer | 초기 LR와 탐색 범위 | Scheduler | Warm-up | Gradient clipping | Weight decay | Freeze/unfreeze | Batch·sequence | 중단 조건 |
|---|---|---|---|---|---|---|---|---|---|
| 사전학습 시각 encoder(동적 객체 검출기 backbone) | AdamW: 미세조정 표준, decoupled decay | head 1e-4. backbone 1e-5(head의 1/10). 탐색 {3e-5, 1e-4, 3e-4} × head | cosine. 검증 재현율 기준 조기 종료 | 총 step의 1–3 %. 미세조정 초반 큰 갱신으로 특징이 붕괴하는 것을 막는다 | global norm 10에서 시작하고 norm 분포를 기록 | 0.01–0.05. norm·bias 제외 | 기본 동결. head 정체 + 실사 보류 재현율 미달 시 마지막 블록만 해제 | 실사 이미지 batch 32–64(Orin이 아니라 학습 GPU 기준) | 학습-보류 재현율 격차 확대(과적합), 사전학습 도메인 성능 하락 |
| 새 공간 기억 모듈 | 명시 지도: optimizer 없음(격자 탐색) | — | — | — | — | — | — | X1 궤적 | — |
| 월드모델 예측 head | AdamW | 3e-4. 탐색 {1e-4, 3e-4, 1e-3} | cosine 또는 plateau(보류 관측셀 손실) | 500–1,000 step | global norm 1.0(순환 구조면 필수) | 1e-4–1e-2. norm·bias 제외 | 인지·지도는 항상 동결 | context 1 s + horizon ≤ 2 s → 30 step(10 Hz) truncated BPTT. batch는 VRAM에 맞춤 | 보류 배치의 관측셀 손실 상승, ECE 악화, 지속성 기준선 미달 |
| 정책(PPO actor) | Adam: rl_games 기본, 기존 계보와 같음 | 처음부터 학습: {1e-4, 3e-4}를 짧게 1 seed씩 탐색 | rl_games adaptive(KL 목표 0.008–0.016) 대 고정 1e-4 비교 | 불필요(PPO clip이 대신함) | 1.0(기존과 같음). clip 비율과 norm 기록 | 0 | 인지·지도 동결 | horizon 32 × 128 env = 4,096 step/epoch, minibatch 2,048, mini_epochs 4(기존 값에서 시작). 순환 정책이면 seq_len 16–32 | 근사 KL 폭증, 엔트로피·σ 붕괴, 행동 포화율 상승, 고정 평가 지표 퇴화 |
| 가치함수(비대칭 critic) | Adam | actor와 같거나 낮게(1e-4). 기존 계보에서 5e-4 고정이 발산했음 | 고정 또는 actor와 같은 일정 | 불필요 | 1.0 | 0 | 해당 없음 | actor와 같음. GT 지도 crop + ego를 입력 | explained variance 하락, 가치 손실 발산, 보류 rollout의 return 예측 오차 증가 |

**RL과 지도학습을 구분해 읽는다**
- **policy 상태:** 근사 KL, clip 비율, 엔트로피·σ, 행동 포화율로 본다.
- **value 상태:** explained variance, 가치 손실, 보류 rollout의 return 예측 오차로 본다.
- **보상 곡선:** 정책이 바뀌면 분포도 바뀌는 비정상 신호다. 진척 판정은 고정 평가 episode(배치·seed 고정)의 과제 지표로 한다.
- **지도학습 validation loss:** 보류 배치의 일반화 지표로 읽는다. 지도학습 head는 정책 학습과 분리해 평가한다.

**정체 진단 절차 [제안]** 시간을 늘리기 전에 아래 순서로 확인한다.
1. **시뮬레이터·인터페이스 오류**
   - 재현성(같은 seed byte 동일)
   - 행동 → 응답 단위 시험
   - 관측 통계(상수 차원, NaN, 클래스 비율)
   - 보상 항별 기록
   - 이전 감사에서 412개 상수 차원과 invalid = free를 이 단계에서 발견했다.
2. **loss·보상 불일치:** 보상은 오르는데 과제 지표가 그대로인가. 보상 항별 기여를 분해한다.
3. **optimization 문제:** KL·clip·norm·value EV 이상을 본다. 짧은 LR 탐색으로 확인한다.
4. **관측 정보 부족:** 같은 네트워크에 GT 지도를 넣은 oracle을 돌린다. oracle도 정체하면 정보 문제가 아니다.
5. **표현 병목:** latent나 지도 crop에서 GT 점유를 linear probe로 복원할 수 있는가. 입력 해상도와 crop을 바꿔 본다.
6. **데이터 다양성 부족:** 학습 대 보류 격차를 보고, 배치 파일 수를 축으로 학습 곡선을 그린다.

---

## 14. Gazebo·GPU 실행 현실성

**설치 확인 (MEASURED, evidence/04)**
- OS·하드웨어: Ubuntu 20.04.6, i7-13700K, RAM 31 GiB, RTX 3070 8 GB(driver 570.133.07), **디스크 여유 3.6 GB**
- Gazebo: Classic 11.15.1만 있다. gz-sim은 없다.
- PX4: v1.14.3 checkout 하나(`~/workspaces/px4_ws/PX4-Autopilot` `1dacb4cd`, 사용자 airframe 포함)
- **없음:** ROS1, ROS2, MAVROS, Docker. pymavlink와 MAVSDK는 `px4` conda 환경에 있다.
- 학습 스택: Isaac Gym Preview 4, torch 2.4.1+cu121, rl-games 1.6.5

**처리량 (MEASURED)**
- **Gazebo SITL:** 모든 단위가 실시간 고정 단일 인스턴스였다(RTF 0.995–1.006, 정책 10 Hz). 약 10 env-step/s다. 인스턴스 하나만 허용된다. 에피소드당 고정 비용 약 42 s는 S4R-1 12개의 적합값이라 INFERRED다.
- **Isaac:** 학습 128 env 기준 4,096 step/epoch에 3.5–4.4 s(약 930–1,160 env-step/s). 평가는 753–821 env-step/s.
- **기존 Gazebo 센서:** 160×90 87° RGB-D + LiDAR였고, 카메라 전용 정책은 Gazebo에서 한 번도 비행하지 않았다.

**결론**
- **[확정, 사용자 요구] Gazebo가 검증의 출발점이다.**
- **[제안] Gazebo는 평가·정합 검증 환경으로 쓰고, 주 학습 환경으로 쓰지 않는다.** 실시간 단일 인스턴스로는 PPO 규모의 상호작용(수백만 step 이상)에 수일에서 수주가 걸린다(INFERRED, 측정한 RTF에서 산술). 이 추정은 확정하지 않고 B0로 잰다.
- **[제안] 주 학습은 Isaac에서 하되, Gazebo와 같은 모델·센서·제어 인터페이스를 쓰도록 정합 검증을 둔다.**

**B0 성능 측정 계획 (학습 시간 추정 전에 수행, 각 항목 짧게)**
1. Gazebo 최대 속도. 실시간 해제가 가능한지 본다(lockstep 상태에서).
2. 624×468 RGB-D 렌더링 비용. 같은 기체 형상의 동적 객체를 포함한다.
3. step 시간의 CPU·GPU 분해
4. VRAM 사용량. Isaac과 함께 띄울 수 있는지 본다.
5. 실시간 비율 안정성
6. reset 비용: warm reset 대 재부팅
7. 병렬 인스턴스 확장성. 현 harness는 1개로 제한돼 있다.
8. 부하 시 timing 무결성
9. 반복 재현성
10. 에피소드 길이와 에피소드당 디스크 사용량. 로그가 약 10 MB인데 디스크 여유는 3.6 GB다.
11. 공통 단위(env-step/s)
12. 시험한 버전 기록

Isaac 쪽은 지도 갱신을 포함한 s/epoch와 VRAM을 잰다(X1 일부).

**Isaac → Gazebo 정합 검증 [제안]**

| 차이 | 검증 방법 |
|---|---|
| 기체·제어기 | 같은 속도 계단·yaw rate 계단을 Isaac의 Lee 제어기와 Gazebo의 PX4 SITL **v1.17.0**(실기와 같은 버전으로 올림, §18 Q3)에 넣고 지연·상승시간·오버슈트를 비교한다. 이후 실기 ULog와도 비교한다(자료 요청 R2) |
| 카메라 | 같은 intrinsics·해상도·장착값과 같은 invalid mask 주입. 같은 배치를 두 시뮬레이터에서 렌더링해 depth 클래스 분포를 비교한다 |
| 지도 | 같은 궤적을 재생해 두 시뮬레이터의 LocalMapState 클래스 일치율과 위험 오판율을 비교한다 |
| 시간 | Gazebo에는 실제 gateway(F)의 지연 경로가 있다. Isaac 지연 모델 분포와 비교한다 |
| 폐루프 | 같은 보류 배치에서 성공·충돌·시간초과를 비교한다. 차이가 크면 원인을 위 단계로 되짚는다 |

---

## 15. 평가 설계

**모듈 평가**

| 대상 | 지표 | 자료 |
|---|---|---|
| 센서 변환과 timestamp | 왕복 변환 오차, 보간 자세 오차, 캡처-자세 skew 분포 | 시뮬 GT, 현장 CSV |
| 국소 지도 정확도 | 클래스별 정밀도·재현율, envelope 위험 오판율 | 시뮬 GT |
| unknown 처리 | unknown이 free로 바뀐 셀 중 실제 점유 비율 | 시뮬 GT |
| 기억 유지 | 시야 밖 재현율 대 경과시간 | 시뮬 GT |
| 자기 운동 오차 민감도 | 드리프트율·점프 크기별 위험 오판율. 프레임 버퍼 재자세화 유무 비교 | 주입 실험 |
| 월드모델 | §8 표 | 시뮬 GT |
| velocity 추종 | 계단 응답, 추종 RMSE, 명령 지연 | Isaac, SITL, 실기 ULog |

**시스템 평가 지표**
- 임무 지표(2026-11-30 임무 정의):
  - 첫 탐지까지 시간, 제한시간 내 탐지율(생존 분석으로 보고)
  - 오탐지율
  - 탐지 후 관측 유지 비율(시간 기준)
  - 재탐지 시간
  - 안전거리 위반 횟수와 최소 거리 분포
- 충돌 없는 항법 성공률
- 접촉과 제약 위반(고도, 속도, yaw rate 상한)
- 경로 길이, 시간, 시간초과율
- 관측 상실과 복구: VIO 품질 저하, 동적 객체 track 유실 후 재획득
- 계획 실패: 실행 가능 후보 없음의 빈도
- 계산 지연: 단계별 분포
- 분포 밖 환경에서의 퇴화량
- F 개입률과 F를 끈 arm의 결과

**비교 원칙**
1. 센서 정보와 GT 접근 권한을 맞춘다. 같은 지도와 같은 critic 정보를 쓴다.
2. 평가 환경을 같게 하고, 평가 seed를 고정한다.
3. 학습과 평가 배치를 분리한다. **학습 중 확인한 검증 배치는 "보류 환경"이라 부르지 않는다.** 보류 세트는 최종 평가 한 번에만 연다.
4. 계산 예산을 맞추거나 차이를 명시한다.
5. 학습 seed(정책 다양성)와 환경 seed(평가 표본)를 구분한다. 학습 구성요소의 통계 단위는 학습 seed다. 최소 3개로 방향을 판정하고, 확정 주장에는 5개를 쓴다(기존 보고서 근거).
6. 실패 사례를 포함해 보고한다.
7. 효과 크기와 불확실성(Wilson, 짝지은 bootstrap)을 보고한다.

---

## 16. 연구 가설 [제안]

형식: 조건 X에서 기존 방법이 실패하는 이유는 Y다. Z가 Y를 해결한다면 지표 A는 개선되고, 관련 없는 지표 B나 통제 조건에서는 같은 변화가 없어야 한다.

| # | 가설 | 기존 근거(확인 수준) | 경쟁 설명 | 최소 판별 실험 | 지지되는 결과 | 반박되는 결과 → 중단 방향 |
|---|---|---|---|---|---|---|
| H1 | 좁은 FOV + invalid depth에서 충돌의 일부는 invalid·MinZ 영역을 free로 읽어서 생긴다(Y). unknown을 분리한 지도와 envelope 규칙(Z)이 이를 줄이면, **충돌 시점에 해당 장애물이 invalid·unknown이었던 충돌**(A)은 줄고, **유효하게 관측된 장애물과의 충돌**(B)은 변하지 않는다 | Oleynikova JFR 2020(전문, 정성). MOTAR 자체 invalid mask 효과는 +1.33 pp로 작았고 CI가 0을 포함했다(독립 검토 r1) | 충돌이 동역학·지연 때문임. 보수성 증가로 충돌이 준 것(속도 저하) | X2: 같은 계획기 A에서 unknown = free 대 unknown 분리, 같은 속도 상한 | A는 감소, B는 불변, 평균 속도 차이 통제 후에도 유지 | A 불변 → unknown 처리는 부차적. 동역학·지연 축(H6)으로 |
| H2 | 회전·측면 이동 시 시야를 벗어난 장애물을 잊어서 충돌한다. 국소 기억(Z)이 있으면 **충돌 장애물의 마지막 관측 후 경과시간 > 0인 충돌**(A)이 줄고, 시야 안 충돌(B)은 변하지 않는다. 통제: 기억 감쇠 시간 = 0 | Malczyk ICRA 2026(전문, 시뮬, 다른 과제): 32.4 → 4.8 % | 기억은 보수성만 높인다(시간초과 증가로 충돌 감소) | X2: A + 지도(τ_trust 후보) 대 A + 현재 프레임만 | A 감소, B 불변, 시간초과 증가가 사전등록 한도 이내 | A 불변 → 기억은 병목이 아님. 범위나 해상도 문제가 아닌지 X1으로 확인한 뒤 중단 |
| H3 | yaw-only 카메라로 학습·설계하면 실기의 기울기 띠가 미관측 자유로 들어간다. 전체 자세 렌더링 + 중력 정렬 지도(Z)가 있으면 **tilt가 큰 구간의 성능 저하**(A)가 줄고, 수평 비행 구간(B)은 변하지 않는다 | 코드 감사(IMPLEMENTED 경로, 영향은 의심) | 기울기 구간이 드물어 영향이 작음 | X1·X2를 tilt 층화로 분석. 시뮬에 전체 자세 카메라 대 yaw-only 렌더 | tilt 층에서만 차이 | 차이 없음 → 렌더 단순화를 유지하되 재투영 띠를 unknown으로 표시하는 것만 남김 |
| H4 | 같은 지도·정보에서 규칙 기반 국소 계획(A)은 좁은 FOV의 정보 부족을 보수적으로만 처리해 시간초과가 많다. 학습 국소 정책(C)이 관측 행동과 이동을 함께 최적화하면 **시간초과와 경로 시간**(A)이 줄고, **충돌**(B)은 비열등하다 | ClearNav, ScanDreamer 등 시뮬 결과(2026-11-29 보고서). 같은 정보 조건의 비교는 없음 | 이득이 A의 파라미터 조정 부족 때문임 | X3: A(같은 예산으로 파라미터 탐색) 대 C, 보류 배치 | C가 시간초과 감소, 충돌 비열등 | 차이 없음 → A 채택, 학습은 중단 |
| H5 (superseded as main direction by D6/D7) | Hidden-target motion prediction on a self-built incomplete map can reduce acquisition/reacquisition time; the main hybrid combines a learned goal prior and behaviour residual with a differentiable route layer and exact null-detection update | Scoped WM-0 DEV found no occupancy-oracle gain over optimistic occupancy; it motivates motion prediction but does not qualify the hybrid | Improvements arise from generator-specific shortcuts or a stronger viewpoint heuristic | Hybrid versus structure-only A and pure-network C on held-out maps and target behaviour families; same viewpoint/filter/budget; generator oracle upper reference | Hybrid improves both required comparisons on the preregistered M1/M2 endpoints without increased collisions | No improvement over A/C, or no held-out-family generalisation: the hybrid claim is unsupported; retain the stronger baseline |
| H6 | 실측 지연(p95 약 185 ms + 미측정 명령·응답 지연)에서는 정지거리가 커져 근접 충돌이 는다. 지연을 정지거리와 명령 유효기간에 넣은 F·E(Z)는 **고속 구간 충돌**(A)을 줄이고, 저속 구간(B)은 변하지 않는다 | MOTAR 자체: 지연 2 대 1 step에서 막대 충돌 +7.0 pp(MEASURED, S3-W) | 지연이 아니라 속도 상한 효과임 | X2에 지연 분포 층화. 지연 인식 대 비인식, 같은 속도 상한 | 고속 층에서만 차이 | 차이 없음 → 지연 인식 로직 단순화 |

**H7 (임무 가설)**

| 항목 | 내용 |
|---|---|
| 가설 | 좁은 FOV로 가려진 드론을 탐색할 때 기존 방식은 존재 확률이 높은 가려진 공간과 안전하게 볼 수 있는 공간을 구분하지 못한다. 그래서 헤매다 충돌하거나 탐지가 늦다. S3-W에서는 탐지 실패 에피소드가 막대 충돌의 29 %였다. 존재 확률 층 + 기하 가시성 정보이득 + 필터 F3(Z)가 이를 해결하면 **첫 탐지 시간과 탐색 중 충돌**(A)이 함께 줄어야 한다. 탐지 후 관측 단계의 충돌(B)과 처음부터 보이는 배치(통제)에서는 차이가 작아야 한다 |
| 기존 근거 | SEER(ICRA 2023, arXiv 2209.11034), Occupancy Anticipation(ECCV 2020): 탐사 과제의 예측 정보이득. UAST 탐색 모드: 탐색 모드를 빼면 장거리 성공 0.89 → 0.52(2026-11-29 노트) |
| 경쟁 설명 | 탐지 개선이 단지 넓게 도는 휴리스틱(나선, 회전) 덕분임 |
| 최소 판별 실험 | 같은 지도·필터에서 정보이득 시점 선택 대 나선·회전 휴리스틱 대 무작위 시점, 은닉 배치와 가시 배치 |
| 지지되는 결과 | 은닉 배치에서만 정보이득이 우월 |
| 반박되는 결과 → 중단 방향 | 휴리스틱과 같음 → 존재 확률 층은 단순화하고, 휴리스틱 탐색 + 안전 필터로 간다 |

**H8 (최종 접근 가설)**

| 항목 | 내용 |
|---|---|
| 가설 | 0.5 m 종료 반경과 0.4 m 접촉 기준 사이의 여유는 0.1 m다. 지연 185 ms와 근거리 depth invalid(MinZ) 아래에서, 지연을 보정하지 않는 접근은 overshoot로 접촉한다. 기존 계보에서는 표적 접촉이 막대 충돌과 별개로 9.4 %였다(S3-W, 1 m 포획 기준). RGB 크기 기반 거리 추정 + 지연 보정 감속 법칙(Z)이 이를 해결하면 **최종 접근 중 접촉률**(A)은 줄고, **최종 접근 전 단계의 지표**(B)는 같아야 한다 |
| 기존 근거 | 2026-11-29 노트: 근접 감속을 다룬 학습 추적 연구는 착지·perching뿐이다(PerchRL 실기 충격 0.37–0.63 m/s). tau 제어로 단안 카메라와 IMU를 써서 쿼드로터 접근을 한 연구(J. Guidance, Control, and Dynamics 2015)가 있다(노트 기준) |
| 경쟁 설명 | 단순히 느리게 접근하면 해결된다. 이 경우 시간만 늘어난다 |
| 최소 판별 실험 | 같은 OBSERVE 종료 상태에서 (i) 일정 저속, (ii) 거리 기반 상한(지연 보정 유무), (iii) tau-dot 법칙 |
| 지지되는 결과 | (ii) 또는 (iii)이 같은 시간에서 접촉을 줄인다 |
| 반박되는 결과 → 중단 방향 | 일정 저속과 같음 → 일정 저속을 쓰고 법칙 연구는 중단 |

**기여로 주장하지 않는 것:** 모듈 결합 자체, 월드모델 사용 자체, 긴 학습. 기여 후보는 H1·H2·H4가 **같은 정보 조건**과 **VIO 드리프트·점프 하**에서 판별되는 측정이다. 학습 드론 연구 중 드리프트 하 기억 비교를 한 것은 찾지 못했다. NanoMap만 통제 연구가 있다(evidence/05).

**Current claim scope (D-2026-12-02-4/-6/-7):** the system and its controlled evaluation on a map built online
without density information are the contribution framing; hidden-target motion prediction is the main learned
comparison in §23.2. The earlier H1/H2/H4 directions do not replace that comparison. Neither selecting the hybrid
architecture nor combining existing components establishes novelty or performance.

---

## 17. 최소 판별 실험 (순서대로, 각각 별도 승인)

| 실험 | 내용 | GPU | 판별하는 것 | 승인 |
|---|---|---|---|---|
| X0 | 현장 자료 재생(CPU): 실외 239쌍과 mask로 depth 분류, 바닥·하늘 오경보 측정. intrinsics 두 값의 재투영 일관성(테이프 거리 기준, 가능한 범위에서) | 없음 | 인지 계약, intrinsics 선택 근거 | 코드 작성(새 브랜치) |
| B0 | Gazebo·Isaac 성능 측정(§14) | 짧음(Isaac 수 분) | 학습·검증 환경 역할, 예산 | 실행 |
| X1 | 기억 벤치: 지도 후보 M-a/b/c/2.5D × 감쇠 × 드리프트·점프 주입, 스크립트 궤적, GT 비교 | 짧음(학습 없음) | 지도 범위·해상도·감쇠, 프레임 버퍼 필요성 | 사전등록 + 실행 |
| X2 | 비학습 A로 H1·H2·H6 판별: unknown 분리 유무, 기억 유무, 지연 인식 유무. 보류 배치, 같은 속도 상한 | 평가 수 시간(학습 없음) | 정보 문제인가, 동역학·지연 문제인가 | 사전등록 + 실행 |
| X3 | A 대 C(PPO, 같은 지도·critic 정보), 3 seed | seed당 수 시간–십수 시간(B0 뒤 산정) | 학습 위치(H4) | 사전등록 + 학습 승인 |
| X4 | R 대 S(같은 예산), 드리프트·점프 조건 포함 | X3 수준 | 구조 선택 | X3 결과 뒤 |
| X5 | 승자를 Gazebo SITL(PX4 v1.17.0)에서 보류 배치로 검증, 이어 현장 shadow | 없음(SITL은 CPU 위주) | 시뮬 간 정합, 실기 인터페이스 | 실행, 환경 변경 승인(Q3) |

---

## 18. 확정 / 제안 / 미정 요약과 필요한 결정·자료

| 항목 | 지위 |
|---|---|
| 범위·제외(§0), RGB-D·VIO, velocity 명령, Gazebo 검증 출발, RTX 3070, 해석 가능 3D 기억 | 확정 |
| 구조 R, 대안 S, 모듈 책임·피드백, 좌표계 정의, V2 인터페이스, 데이터 구조 | 제안 |
| 지도 범위·해상도·감쇠(X1), intrinsics 값, 장착 pitch, 드리프트율, 지연 분해, 기체 응답 | 미정(측정 필요) |
| 임무 목적(Q1) | **확정 2026-11-30:** 가려진 드론 탐색·탐지, 비접촉 관측. 목표 지점 없음 |
| 계보·브랜치·공개(Q2) | **확정 2026-11-30:** 승인. 로컬 `vnext/dev`(worktree `src/MOTAR-vnext`), 일일 자동 공개 대상 아님(`tools/daily_publish.sh`는 `camonly/s2b`만 push) |
| Gazebo 검증 스택(Q3) | **확정 2026-11-30:** 디스크·설치 승인(PX4 v1.17.0 SITL + ROS Noetic + MAVROS). **막힘:** 비밀번호 없는 sudo가 없어 apt 설치는 사용자가 실행해야 한다. 디스크 여유 2.9 GB(worktree 생성 후)라 정리가 필요하다 |
| 필터 설계 | **제안 2026-11-30:** §4A. X2-F로 판별 |
| 기체 측정 전 진행 | **확정 2026-11-30:** 측정 없이 가능한 부분은 학습 포함 전부 진행. 측정 의존 값은 현재 신고값 중심으로 무작위화하고, 측정 뒤 재검증 |

**자료 요청 (기체 팀, 질문이 아니라 측정 요청)**
- R1: intrinsics·extrinsics 보정 자료. 체커보드 또는 Kalibr 기록, OAK EEPROM dump, OpenVINS 설정.
- R2: v1.17.0에서 수동 hover와 속도·yaw rate 계단 응답 ULog + MAVROS bag.
- R3: 단계별 지연 원자료(per-step 로그).
- R4: 비행 중 VIO 기록(진동 영향).
- R5: 이륙중량 계량값(배터리 포함 여부).

**묶음 질문:** 대화 답변의 7번 항목과 같다.

---

## 19. 연결할 기존 문서 (중복 작성하지 않음)

- 규칙과 결정:
  - `WT/AGENTS.md`
  - `WT/docs/SENSOR_CONTRACT.md`(camera-only 절)
  - `WT/docs/DECISIONS.md`(D-2026-11-04-3, 11-06-1, 11-13-1, 11-18-1, 11-23-2/3, 11-29-1)
- 증거 색인: `WT/docs/EVIDENCE.md`, `WT/docs/EXPERIMENTS.md`(camera-only, SITL, runtime 계열)
- 현장 자료: `WT/field_data/oakd_2026-11-26/`(README, stats, masks, PX4 param, camera_info)
- 런타임 계약: `WT/tools/camera_policy_contract_cams2.py`, `WT/tools/camera_policy_runtime.py`
- ROS1 포트 설계: `~/motar_tmp/ros1_port_20261124/DESIGN.md`
- 이전 분석:
  - `~/motar_tmp/research_20261128/reports/`의 세 보고서(1단계, 계층 설계, 2026-11-29 구조 동향)
  - `~/motar_tmp/research_20261128/notes/E0_implementation_findings_20261129.md`
- 이번 근거: `docs/evidence/vnext_2026-11-30/01–05`

---

## 20. v3: 검토 r1 대응 (2026-11-30)

검토 r1은 Claude Opus 5.5가 commit `f2473a5`를 대상으로 했다. 사본은 `docs/evidence/vnext_2026-11-30/REVIEW_r1.md`이고 판정은 MAJOR_REVISION(범위 한정)이었다. 이 절이 v2 본문의 해당 문장을 **대체**한다. 본문과 이 절이 다르면 이 절을 따른다.

### 20.0 새로 확인된 사실
- **[정정됨 → §22.1: 기체는 v1.17.0, MEASURED]** ~~기체 PX4 펌웨어는 v1.18.0이다.~~ 사용자가 2026-11-30에 확인했다(DECLARED). 11-26 ULog 해시 `d6f12ad1c4`는 v1.17.0 커밋과 정확히 같다(MEASURED). 따라서 그 이후 재업로드된 것으로 본다. v1.18.0은 2026-11-24 02:09 UTC에 출시됐고 커밋은 `935addf1d6`이다(MEASURED, GitHub). SITL은 v1.18.0으로 새로 빌드한다(`~/workspaces/px4_ws/PX4-Autopilot-v1.18.0`). 기존 v1.14.3 checkout은 증거가 참조하므로 그대로 둔다.
- **riskcap의 실제 동작**(IMPLEMENTED `speed_governor.py:465-475`): TTC 항이 없고, 속도 상한은 2.0 m/s 아래로 내려가지 않는다. 즉 정지 규칙이 없다. 따라서 §4A 한계 L1의 결과("멈추기만 한다")는 S0가 아니라 stopcap/omni의 성질이다. S0의 실제 결함은 반대다. 여유 0에서도 2.0 m/s를 허용한다. 또 L2(정지 거리)는 riskcap 틀 안에서는 고칠 수 없고, stopcap이나 dwa_arc 법칙이 필요하다.
- **저장소의 이전 필터 연구**(검토 P2-2, ref5in 70 bars, LiDAR 시대):

  | 필터 | 결과 |
  |---|---|
  | 고정 2.0 m/s cap | riskcap보다 충돌 −3.11 pp |
  | stopcap | 충돌 −6.47 pp, 대신 시간초과 19.8 % |
  | omni(모든 방향 검사) | 시간초과 49.8 %, 개입률 70.2 % |
  | dwa_arc | 충돌 −7.70 pp, 시간초과 11.1 % |

  즉 "모름 = 장애물"류 규칙은 시간초과와 개입을 크게 늘린 전례가 있다. 이것이 X2-F의 주된 위험이다.
- **근거 표시 정정**(P3-1, P3-6, P3-13):
  - 하늘 가짜 depth 76.9 %와 표적 투과(+34.5–53 %)는 DECLARED다.
  - 표적 정면 폭은 INFERRED다(fx 473.8에서 유도).
  - 0–18행 invalid는 "약 100 %"다.
  - VIO 드리프트는 0.2–0.7 %다.
  - 시뮬 표적 폭은 0.28 m다(반폭 0.14 m, `navrl_detector.py:332`).
  - 12,000 epoch 비용은 13.1 h wall(env만 11.7 h)이다.
- **디스크와 설치**(P2-15):
  - ROS Noetic, MAVROS 1.20.1, gazebo_ros 2.9.3을 사용자가 apt로 설치했다.
  - 남은 gazebo_plugins 설치는 사용자 sudo가 필요하다.
  - Downloads 정리로 여유는 4.9 GB다(PX4 v1.18 빌드 전).

### 20.1 최종 접근 (P1-1, P2-16)
- **성공 정의(대체):** FINAL_APPROACH 중 다음을 모두 만족할 때만 성공이다.
  1. Enter the deployable STOP-HOLD rule at centre distance ≤0.60 m with current unclipped detection and clear LOS.
  2. Match the moving target and maintain the non-contact band for **1.0 s**, at relative speed ≤0.15 m/s (§23).
  3. 정지와 유지 전체 구간의 최소 중심 거리가 > 0.40 m다.
  4. 유지 구간의 탐지 유지율이 ≥ 80 %다.
- **에피소드는 유지가 끝날 때 끝난다.** 정지 과정이 반드시 시뮬된다. 최소 거리 ≤ 0.40 m면 그 시점에 성공이 아니라 접촉 실패다.
- **진입 조건:** 다음을 모두 만족해야 한다.
  - track 확정
  - The former stationary-target speed gate is withdrawn (D-2026-12-01-5); moving tracks can enter FINAL.
  - 지도상 가시선 확보
  - VIO 품질 OK
  - 고도차 |Δz| ≤ 0.1 m(같은 고도). 표적보다 아래나 위에서 접근하지 않는다(하강기류).
  - d_start = 2.0 m
- **중단 조건(OBSERVE로 복귀, 후퇴):**
  - 탐지 0.3 s 이상 상실
  - 검출 상자가 영상 가장자리에서 잘림
  - VIO 품질 저하나 epoch 변경
  - Target speed alone does not abort FINAL (D-2026-12-01-5).
  - F의 NO_FEASIBLE
- **H8 재설계:** 위 정의에서는 정지 과정이 시뮬되므로 "일정 저속" arm도 접촉할 수 있다. H8의 지표는 다음 세 가지다.
  - 접촉률
  - 정지 시 최소 거리 분포
  - 최종 접근 시간

  arm은 다음 셋이다.
  - (i) 일정 저속 0.3 m/s
  - (ii) 지연을 보정한 거리 법칙
  - (iii) tau-dot 법칙(협조 정지 표적과의 docking 법칙. 요격이 아님)

  비열등성 한계는 사전등록에서 정한다.
- **실기 판정:** mocap이 없는 현장에서의 0.5 m 판정 방법(테이프 기준과 영상, 또는 근접 깊이 대신 RGB 크기)은 실기 승인 때 정한다. **현재는 시뮬 판정만 주장한다.**

### 20.2 표적 존재 확률 (P1-2, P2-10)
- **검색 영역:** 비행 가능한 **모든** 공간이다. depth로 비어 있다고 관측된 공간과 점유 셀도 제외하지 않는다. 표적은 depth에 투과되고, 움직일 수 있다.
- **확률을 낮추는 유일한 근거는 검출기의 미검출**이다. depth는 가시선 판정(가림)에만 쓴다. 지금 코드(`motar_vnext/belief.py`)가 이미 이렇게 동작하고, v2 문구는 틀렸다.
- **p_d:** 스칼라가 아니라 p_d(거리, 영상 내 위치, 부분 가림, 가장자리 잘림)다. 시뮬에서는 검출기 모델로, 실기에서는 R6 자료로 맞춘다. 시뮬 검출기가 oracle에 가까우므로 첫 탐지 시간은 p_d에 대한 민감도 sweep과 함께 보고한다.
- **같은 시점의 연속 미검출은 독립이 아니다.** 같은 셀에 대한 미검출 갱신은 시점이 일정 각도나 거리만큼 바뀌었을 때만 새 증거로 센다(시점 다양성 gate).
- **거짓 양성:** 단일 검출은 belief를 붕괴시키지 않는다. 확정(연속 N회)한 뒤에만 track으로 넘긴다.
- **확산:** 확률 질량을 보존하고, 확산 범위는 장애물을 넘지 않는다.
- **belief 위치:** 경기장 규모의 고정 격자에 둔다(현재 1 m 셀). ring buffer에 두면 탐색 기억이 사라진다. 이것도 현재 코드와 일치한다.

### 20.3 안전 필터 (P1-3, P1-4, P1-5, P2-3, P2-4)
- **yaw 궤적:** rollout은 yaw rate를 포함해, 명령을 최신 yaw로 다시 회전하는 gateway 규약 그대로 **호(arc)**를 굴린다. dwa_arc를 사다리의 비교군으로 추가한다.
- **표적 부피 규칙**(P1-4): 비례 원칙으로 둔다.
  1. 표적 track 주변 반경 r_t(= 표적 반폭 + 2σ)의 구 **안쪽만** DYNAMIC으로 두어 정적 층 갱신에서 뺀다. 검출 상자 전체가 아니다. 표적 옆의 가리는 막대는 그대로 남는다.
  2. 표적을 투과한 depth로는 그 너머의 free를 새로 기록하지 않는다. 그 광선은 표적 구에서 끊는다.
  3. 필터는 표적 구를 안전거리 구(OBSERVE: d_min, FINAL: 0.45 m)로만 다룬다. 즉 "모름"으로 막지 않는다.
  4. 후퇴 경로는 접근에 쓴 궤적, 즉 기억된 free를 역으로 쓴다.
- **X2-F의 요청자:** 스스로 안전을 지키지 않는 명령원이어야 한다(P1-5).
  - 1순위: 계획기 A에서 envelope 검사를 끈 버전(시점만 쫓음)
  - 2순위: 고정된 S3-W 정책의 명령 재생
  - 각 arm의 개입률을 함께 보고한다.
- **사다리 설계 변경**(P2-4):
  - full F에서 하나씩 빼는 leave-one-out으로 바꾼다.
  - R1 × R3은 2×2로 본다.
  - 각 arm의 blind cap 여부를 명시한다.
  - "차이 없음"은 사전등록한 동등성 한계(TOST)로만 판정한다.
  - R6(학습 벌점)는 X3로 미룬다.
- **최적성 주장 축소**(P2-3): "표본 후보 N개와 가중치 W 아래에서의 최근접 통과 후보"라고만 쓴다.
  - oracle은 상한이 아니다. 같은 지연을 유지하고 정보만 정답으로 바꾼 "정보 oracle"과, 지연만 0으로 바꾼 "지연 oracle"로 나눈다.
  - 비교군에 CBF-QP(ESDF 기반 연속 최소 변경)와 백업 제어기형 예측 필터를 추가한다.
  - 하늘 의심 depth를 장애물로 쓰지 않는다(실외 sky phantom wall 전례). R3은 invalid와 MinZ 의심에만 적용한다.
  - 제동조차 실패할 때의 행동(회피 불가 사건)은 기록만 하고 BRAKE를 유지한다. 이 빈도가 동역학적 한계 지표다.

### 20.4 H1/H2 분류 (P1-6)
- 각 충돌을 **"제동이 아직 가능했던 마지막 시점" t_b**(정지거리 = 장애물까지 거리가 되는 시점)에서 분류한다.
- 분류 기준은 모든 arm에 공통인 **센서 기록**이다(그 시점 실제 depth 픽셀의 상태: valid / invalid / 시야 밖). 각 arm의 지도 상태로 분류하지 않는다(처리 후 변수).
- H2는 "t_b에 그 장애물이 시야 밖이었고, 그 전 τ초 안에 유효 관측된 적이 있음"으로 정의한다.

### 20.5 지연, epoch, GT 격리, VRAM (P2-5 – P2-8)
- **지연은 둘로 나눈다.**
  - 인지 지연(캡처 → 제안, 지도와 track의 나이)
  - 구동 지연(odom 나이 + 전송 + PX4 응답, F의 x̂(t+t_ℓ))

  stale 임계값은 하나의 지연 예산 표에서 도출한다(캡처 → 계산 p95 107 ms 기준).
- **Orin NX 단계별 지연 예산 표:** 검출기, 지도, 계획, 필터, OpenVINS. B0와 HIL에서 잰다.
- **epoch:** EgoState, ObjectEstimate, TargetBelief, MotionReference가 모두 epoch를 가진다. epoch가 바뀌면 track과 belief를 재정합하거나 리셋하고, F는 해당 명령을 거부한다.
  - 점프 감지는 위치와 속도 동시 불연속에 IMU 적분과의 불일치를 쓴다.
  - OpenVINS 점프는 "보정"이 아니라 "오류"일 수 있다. 그래서 프레임 버퍼 재정합은 점프 후 VIO가 안정됐을 때만 하고, 그 전에는 STALE로 둔다.
- **GT 격리:** import 검사 대신 **GT 섭동 불변 시험**을 쓴다. 표적, 숨은 위치, 센서 범위 밖 점유를 바꿔도 actor 입력이 bit 단위로 같아야 한다.
- **VRAM:** 624×468 렌더링은 64/128 env에서 OOM 전례가 있다(E01). 해상도는 용도별로 다르게 쓴다.

  | 용도 | 해상도 | 근거 |
  |---|---|---|
  | 학습 | 156×117 또는 78×58 | — |
  | 평가 | 312×234 | — |
  | SITL | 624×468 | 실기와 같음 |

  프레임 버퍼는 시뮬에서 다운샘플이나 희소 저장으로 둔다. B0와 X1이 VRAM을 잰다.

### 20.6 표적 거리 모델 (P2-9)
- 2–5 m에서 depth는 표적을 35–53 % 멀게 읽는다(투과). 그래서 **안전거리 판정에 표적 depth를 쓰지 않는다.**
- 거리는 RGB 검출 상자 크기(표적 크기 사전값, 방향에 따라 ±15 %)와 track 융합으로 추정한다. 불확실성은 공분산으로 보수적으로 둔다.
- 근거리(0.4–1 m) 검출과 초점 심도는 미확인이라 R6(요청서 추가)로 확인한다.

### 20.7 보상과 지표 (P2-11)
- **학습 보상**(목표 지점 없음):
  - belief 엔트로피 감소 또는 드러난 확률 질량
  - OBSERVE 안전거리 대역 유지
  - 탐색 단계 충돌 벌점
  - 개입 벌점

  "진척"은 쓰지 않는다. 표적 쪽으로 다가가는 보상은 FINAL_APPROACH 조건 안에서만 준다.
- **주 지표:** 첫 탐지 시간(생존 분석), 탐색 중 충돌, 안전거리 위반, 최종 접근 접촉률. 경로 시간은 부지표다.
- §3.1 그림의 PROGRESS 모드는 SEARCH로 읽는다.

### 20.8 통계와 관문 (P2-12, P2-13, P2-14)
- **데이터 분할:** 배치와 seed를 dev / validation / sealed test로 나눈다. sealed test는 최종 평가에서 한 번만 연다.
- **층화:** 처리 전 공변량(배치, 숨은 위치, 기준 arm의 궤적)으로 한다. 처리 후 변수(tilt, 속도)로 층화하지 않는다.
- **판정:** "차이 없음"은 TOST로 판정한다. 주 지표와 다중성 보정은 사전등록에서 정한다. 채택 결정은 학습 seed 5개로 한다.
- **기억 관문:** X1의 위험 오판 임계값은 안전 주장에서 먼저 도출한다(정지 거리 envelope 안 false-free ≤ 1 % 등, 사전등록). 알려진 불량 대조인 "unknown = free 지도"가 반드시 실패해야 한다.
- **LR:** rl_games adaptive scheduler arm은 뺀다. 같은 yaml에 NaN 재현 기록이 있다(1e-4 → 1e-2). §13의 encoder/head 수치는 관행값(PROPOSED, MOTAR 근거 없음)으로 표시한다.

### 20.9 Gazebo 검증 (P2-15)
- **SITL 기체는 실제 기체 모델로 새로 만든다.** 예전 `navrl_quad`는 0.25 kg 학습용 가상 기체였다. 각 값과 근거는 다음과 같다.

  | 항목 | 값 | 근거 |
  |---|---|---|
  | 질량 | 1.1 kg | DECLARED |
  | 모터 대각 | 약 0.24 m | INFERRED |
  | 추력 대 무게 | 약 3.5 | INFERRED |
  | 관성 | 250급 가정값 | INFERRED, 측정 없음 |
  | PX4 파라미터 | 11-26 dump 사용 | IMPLEMENTED |
  | EKF2 설정 | 외부 비전만 융합(EV_CTRL 11, HGT_REF 3, GPS 끔) | IMPLEMENTED |
  | 카메라 | OAK-D 수준 624×468, 66.7° | DECLARED |

- **VIO 흉내:** Gazebo 정답에 드리프트와 점프를 넣은 가짜 VIO 노드가 `/mavros/vision_pose`로 보낸다.
- **표적:** 같은 기체 형상의 모델이다(빨간 구는 쓰지 않는다).
- **명령 경로:** ROS1 gateway(MAVROS setpoint_raw)를 쓰고, 기체 실행 경로와 같은 코드로 시험한다.

### 20.10 기타
- **X4 판정 규칙**(P2-17): S에도 같은 F와 지도 기반 필터를 준다. S가 C보다 보류 배치와 드리프트 조건 양쪽에서 비열등 이상이면, R 안의 E를 S의 latent 표현으로 바꾸는 것을 검토한다(해석 가능 지도는 F에 그대로 남는다).
- **X0 범위**(P2-18): depth 분류, 하늘, 바닥 점검으로 한정한다. fx 선택은 R1(체커보드, EEPROM)을 기다린다.
- **DepthClass**(P2-19): BELOW_MINZ_SUSPECT와 SKY_OR_FAKE_SUSPECT는 depth 픽셀 하나로 판별할 수 없다. 입력(RGB 하늘 분할, 근접 물체 시간 추적, 행 사전값)과 검증 자료(근접 녹화, R6)를 정의하기 전까지 이 두 클래스는 쓰지 않는다. invalid로 둔다.
- **자료형**(P3-8, P3-9):
  - 시각은 float32 또는 uint16 decisecond로 둔다.
  - 시야 내 시각과 투과 관측 시각을 둘 다 둔다.
  - RGB와 depth의 시각과 시계 영역을 분리한다.
  - applied_cmd에 alt_mode, z_hold, 송신 시각, PX4 echo를 추가한다.
- **실기 안전**(P3-14): offboard 상실 failsafe(COM_OF_LOSS_T, COM_OBL_RC_ACT), geofence, RC 인계, VIO LOST 시 대체 행동을 실기 프로토콜 초안(E04:139)과 연결한다. 실기 단계에서 정한다.
- **나무 형상**(P3-12): 실제 현장은 소나무 숲이다. 가지와 수관이 있는 형상 계열을 보류 평가에 추가한다.

### 20.11 최종 접근 기준 변경 (사용자 결정 2026-11-30, D-2026-11-30-2; 검토 r2 N-P1a 대응)
- **사용자 결정:** "중심 거리 0.7m, 최소거리 0.3m초과로 진행". §20.1의 성공 조건 1과 3을 다음으로 바꾼다. 나머지(2.0 s 유지, 유지 중 탐지 ≥ 80 %, 진입·중단 조건, d_start 2.0 m, 정지 표적 한정)는 그대로다.
  1. 중심 거리 ≤ **0.70 m**인 지점에서 상대 속도 노름 ≤ 0.15 m/s로 정지한다.
  3. 접근, 정지, 유지 전체 구간의 최소 중심 거리가 > **0.30 m**다. ≤ 0.30 m면 그 시점에 접촉 실패다.
- **적용 범위:** vNext 계보만이다. 기존 계보의 0.4 m 접촉 기준(`navrl_cams2.py`)과 그 결과는 바꾸지 않는다.
- **N-P1a에 대한 영향 [INFERRED, 계산]:**
  - 성공 구간 (0.30, 0.70]의 비는 2.33이다. RGB 상자 크기 기반 거리의 축척 오차(정면 폭 0.165–0.222 m, 1.345배)보다 넓다.
  - 축척을 폭 범위의 기하 평균으로 맞추면 오차는 ±16 %다. 정지 목표를 추정 0.5 m로 두면 실제 정지 거리는 약 0.43–0.58 m다. 지연 p95 185 ms 동안 0.3 m/s의 overshoot(약 0.056 m)를 더해도 구간 안이다. 실제 판정은 H8에서 측정한다.
  - **depth:** 중심 0.7 m에서 렌즈와 표적 앞면 거리는 약 0.7 − 0.075 − 0.15 ≈ 0.475 m라서 기본 MinZ 0.315 m보다 멀다. 정지 지점에서는 기본 depth가 유효하다(얇은 표적의 투과 편향은 남는다). 기본 depth는 중심 약 0.54 m 아래에서 invalid다. extended disparity(MinZ 약 0.16 m, 미검증)를 쓰면 중심 약 0.385 m까지 유효하다. 그래서 extended disparity는 필수가 아니라 근접 감시와 교차 확인용이다. 기체 팀 요청서 R6-2로 확인한다.
- **[주의, INFERRED] 0.30 m는 안전 여유가 아니라 접촉 경계에 가깝다.**
  - 프롭 포함 폭 약 0.30 m(§3 외형, 사진 판독)라면, 같은 기체 두 대가 정면으로 마주볼 때 프롭 끝은 중심 거리 약 0.30 m에서 닿는다. 모터 대각 0.235–0.24 m와 5인치 프롭이면 대각 방향 반경은 약 0.18 m라서, 대각으로 마주보면 약 0.36 m에서 닿는다.
  - 따라서 vNext 시뮬은 중심 거리 기준 외에 **두 기체 충돌 형상의 실제 겹침도 접촉 실패로 센다.** 사용자 임무 문구("접촉 없이")와 같은 뜻이다. 형상은 R5(중심에서 프롭 끝까지 거리) 실측으로 바꾼다.
  - 실측이 이 추정과 같으면 사용자에게 최소 중심 거리 기준의 재확인을 요청한다.
- **함께 바뀌는 것:** H8의 거리 법칙 목표(0.5 → 정지 목표 d*, 초기값 0.5 m), §0 표의 종료 반경, N-P1b의 표적 주변 자유 구 반경(0.45 m 기준이었다)을 다시 유도한다. N-P1b는 여전히 열려 있다.
- **변하지 않는 것:** 실기 판정 방법은 실기 승인 때 정한다. 같은 고도 0.3–0.7 m에서의 하강기류 상호작용은 UNKNOWN이다.

### 20.12 최소 중심 거리 0.3 → 0.4 m (사용자 결정 2026-11-30, D-2026-11-30-3)
- **사용자 결정:** §20.11의 주의(0.3 m는 프롭 접촉 경계)를 본 뒤 "0.4m로 설정하자". §20.11의 "0.30 m"는 이 절 이후 **0.40 m**로 읽는다(§20.11 본문은 이력으로 둔다).
- **새 성공 구간:** (0.40, 0.70] m 중심 거리. 비는 1.75다.
- **N-P1a 재계산 [INFERRED, 산술]:**
  - 크기 기반 거리의 축척 오차: 실제 거리는 추정의 0.862–1.160배다(정면 폭 0.165–0.222 m, 기준 폭 0.191 m = 기하 평균).
  - 정지 목표 d* = 0.55 m로 두면 실제 정지 거리는 0.474–0.638 m다. 지연 p95 185 ms, 0.3 m/s의 overshoot 약 0.056 m를 가까운 쪽에 더하면 0.418–0.638 m다. (0.40, 0.70] 안이지만 **가까운 쪽 여유가 약 2 cm**다. 이 계산은 크기 범위의 양 끝을 모두 가정한 최악의 경우다.
  - 따라서 크기만으로는 부족하고, 거리 법칙은 RGB 크기 + depth + track의 융합과 지연 보정에 의존한다. 이것을 H8에서 시험한다. 0.45 m로 더 올리면 이 계산상 구간이 닫힌다.
- **§20.11의 depth 서술 정정 [INFERRED]:** §20.11은 "정지 지점에서 기본 depth가 유효하고 extended disparity는 보조"라고 썼다. 정지 목표를 0.55 m로 두면 렌즈-표적 앞면 거리는 약 0.325 m로 MinZ 0.315 m 바로 위이고, 실제 정지 분포(0.42–0.64 m)의 약 절반이 기본 depth의 invalid 구간(중심 약 0.54 m 미만)에 걸친다. 그래서 **extended disparity(미검증)는 보조가 아니라 접촉 방지에 가깝게 필요하다.** R6-2를 [필수]로 올렸다.
- **충돌 형상:** 0.40 m는 대각 접촉 추정 약 0.36 m보다 약 4 cm 크다. 형상 겹침도 접촉으로 세는 규칙(§20.11)은 유지하고, R5-3(프롭 끝까지 거리)이 오면 이 여유를 다시 계산한다.
- **적용:** vNext만. 기존 계보의 0.4 m 접촉 기준과 우연히 같은 값이다.

### 20.13 [승인 2026-11-30, D-2026-11-30-4: d* = 0.60 m, SAFE_MISS 구분] 비대칭 구간과 정지 목표 (사용자 발언 2026-11-30: "접촉을 하지 않고 살짝 빗나가는 정도도 아주 좋다")
- **관점:** 거리 추정이 틀릴 때 가까운 쪽 오차는 접촉이고, 먼 쪽 오차는 접촉 없는 근접 통과다. 그래서 하한(0.40 m)은 엄격하게, 상한은 완화한다.
- **계산 [INFERRED, 산술]:** 크기 기반 거리의 실제/추정 비는 0.862–1.160(정면 폭 0.165–0.222 m, 기준 0.191 m), 지연 overshoot는 0.3 m/s × 0.185 s = 0.056 m다.

  | 정지 목표 d* | 실제 정지 거리 | overshoot 포함 가까운 쪽 | 0.40 m 여유 | 0.70 m 대비 먼 쪽 | 렌즈-앞면(d*) | 기본 depth invalid 비중(균등 가정) |
  |---|---|---|---|---|---|---|
  | 0.55 | 0.474–0.638 | 0.419 | 0.019 | +0.062 | 0.325 | 0.40 |
  | 0.58 | 0.500–0.673 | 0.445 | 0.045 | +0.027 | 0.355 | 0.23 |
  | 0.60 | 0.517–0.696 | 0.462 | 0.062 | +0.004 | 0.375 | 0.13 |
  | **0.62** | 0.535–0.719 | 0.479 | **0.079** | −0.019 | 0.395 | 0.03 |
  | 0.65 | 0.560–0.754 | 0.505 | 0.105 | −0.054 | 0.425 | 0.00 |

  (§20.12의 "절반 정도"는 균등 가정으로 다시 세면 d* = 0.55에서 약 40 %다. 정정한다.)
- **제안:** d* = **0.62 m**. 근접 쪽 여유 약 8 cm를 확보하고, 먼 쪽은 최대 약 0.72 m까지 간다. 결과를 셋으로 나눠 따로 보고한다.
  - SUCCESS: 0.40 m 초과, 0.70 m 이내 정지 + 2.0 s 유지.
  - SAFE_MISS: 접촉 없이 0.70 m 초과 0.85 m 이내에서 정지(상한 0.85 m는 임시값). 실패는 아니지만 성공률에 합치지 않는다.
    - **[확정, 사용자 2026-11-30] 빗나감은 표적 드론에 대해서만이다.** "빗나감 시 드론을 빗나감인거지 장애물을 다 피해야돼." SAFE_MISS와 SUCCESS 모두 에피소드 전체에서 장애물(막대, 나무, 바닥, 천장, 벽) 충돌이 0이어야 한다. 장애물 충돌은 표적 결과와 무관하게 CRASH 실패다.
  - CONTACT: 최소 중심 거리 ≤ 0.40 m 또는 충돌 형상 겹침.
- **효과:** 기본 depth의 invalid 구간(중심 약 0.54 m 미만)에 걸리는 정지 비중이 40 %에서 3 %로 줄어, extended disparity는 근접 감시용 보강으로 내려간다(요청서 R6-2의 [필수]는 그대로 두었다. 사용자가 0.62를 승인하면 [권장]으로 낮출 수 있다).
- **한계:** 위 범위는 크기 편차 양 끝을 가정한 최악의 경우이고, 실제 분포는 R6 촬영 후에 정한다. SAFE_MISS 상한과 d*는 H8 사전등록에서 확정한다.
- **장애물 규칙 (사용자 확정 2026-11-30, 위 SAFE_MISS 항목):**
  - 결과 분류 순서: 장애물 충돌(CRASH) → 표적 접촉(CONTACT) → SUCCESS / SAFE_MISS → 기타(TIMEOUT 등). 장애물 충돌이 있으면 다른 조건과 상관없이 CRASH다.
  - 정지 목표 d*는 표적과의 거리만 정한다. FINAL_APPROACH 중에도 안전 필터 F(장애물, unknown 차단, 지연 rollout)가 우선한다. 정지 목표를 맞추려고 장애물 여유를 줄이지 않는다.
  - 먼 쪽 오차로 표적 옆을 지나가는 경우도, 그 경로가 F를 통과해야 한다. 표적 근처 장애물(N-P1b의 표적 주변 자유 구)은 이 규칙 때문에 더 중요하다.

---

## 21. 상세 설계 v1: 결과 판정, 인지, 제어, 보상 (2026-11-30)

§3–§4는 모듈의 책임만 정했고, §20.7은 보상 항목의 이름만 적었다. 이 절은 구현과 사전등록에 바로 쓸 수 있도록 수치, 입출력, 전이 조건, 보상 식을 정한다. 숫자는 모두 [제안] 초기값이고, 사용자가 확정한 값만 [확정]으로 표시한다. 식은 이 설계의 것이며 문헌에서 가져온 식이 아니다.

### 21.0 확정된 최종 접근 기준 (D-2026-11-30-2 ~ -4)
- [확정] 정지 목표 **d\* = 0.60 m**(사용자: "0.6이나 0.62나 똑같아"). 성공 반경 0.70 m, 접촉 0.40 m, SAFE_MISS 상한 0.85 m(임시).
- [확정] **빗나감은 표적 드론에 대해서만이다. 장애물은 항상 전부 피한다.** 장애물 충돌은 다른 모든 결과보다 먼저 판정되는 실패다.
- 근거 계산은 §20.13 표의 0.60 행이다: 크기 기반 거리만으로 최악 0.462–0.696 m, 0.40 m까지 약 6 cm, 기본 depth invalid 구간에 걸리는 정지 약 13 %(균등 가정).

### 21.1 결과 판정 (시뮬, 매 step, 우선순위 순)
| 순위 | 결과 | 조건 (GT 사용 가능: 판정 전용) | 종료 |
|---|---|---|---|
| 1 | CRASH | 기체 충돌 형상과 장애물(막대, 나무, 바닥, 천장, 벽)의 겹침. 시뮬 간이판은 최소 장애물 거리 < 기체 반경 | 즉시 |
| 2 | CONTACT | 표적과 중심 거리 ≤ 0.40 m, 또는 두 기체 충돌 형상의 겹침 | 즉시 |
| 3 | OUT_OF_BOUNDS | 비행 영역 밖, 또는 고도 범위 밖 | 즉시 |
| 4 | SUCCESS | STOP-HOLD entry ≤0.60 m, current unclipped detection and visible clear LOS; then FINAL, latched, visible follow in (0.40,0.70] for 1 s, relative speed ≤0.15 m/s, detection share ≥80% | After the full hold |
| 5 | SAFE_MISS | 같은 정지·유지 조건이지만 중심 거리 ∈ (0.70, 0.85] | 유지 종료 시 |
| 6 | TIMEOUT | 시간 초과(60 s 초기값) | 시간 초과 시 |

- 1–3은 에피소드 전체에 대해 검사한다. 유지 중 CRASH나 CONTACT가 나면 SUCCESS가 아니다.
- **[확정, 사용자 2026-11-30, D-2026-11-30-7] 표적이 보여야 한다.** 정지·유지 구간의 모든 step에서 표적 중심이 카메라 시야 안에 있고, 카메라와 표적 사이 시선이 장애물에 가리지 않아야 한다(시뮬 GT 판정). 벽이나 막대 너머로 0.6 m에 멈춘 경우는 SUCCESS도 SAFE_MISS도 아니다. 보이지 않는 step이 생기면 유지 타이머를 0부터 다시 센다(`outcome_reward.py`의 `target_visible`).
- Current success and SAFE_MISS timers are separate. Losing the follow band, LOS, latch or FINAL resets success and
  requires a new ≤0.60 m entry. SAFE_MISS is a 1 s hold in (0.70,0.85]. A stop at 0.65 m without a qualifying entry
  does not become success. The former trailing-window majority rule is available only as an explicit legacy replay.
- 보고: SUCCESS와 SAFE_MISS는 따로 센다. "비실패율" = SUCCESS + SAFE_MISS는 부지표다.

### 21.2 인지 (A)
**입력 계약 [제안]:** OAK-D RGB 624×468(30 Hz)과 RGB에 정렬한 depth(같은 해상도, 정렬 비용 UNVERIFIED). 처리 주기 10 Hz.

**A1 depth 분류(규칙, 학습 없음)**
| 클래스 | 규칙 | 지도에서 쓰는 법 |
|---|---|---|
| VALID | 0.315 m ≤ z ≤ 5.0 m | 광선 끝 점유, 광선 경로 free |
| FAR | z > 5.0 m | 경로를 5.0 m까지만 free. 끝은 점유로 쓰지 않음 |
| INVALID | z = 0, 상단 19행(실측 항상 invalid), 하늘 후보 포함 | **free로 쓰지 않음.** unknown 유지 |
| FLOOR | 추정 높이 < 0.15 m(ego 자세로 변환) | 바닥 층으로만 기록, 장애물 아님 |

- 5.0 m 한계는 스테레오 오차 증가(거리 제곱 비례)에서 정한 초기값이다. X1에서 3/5/7 m를 비교한다.
- BELOW_MINZ와 SKY 의심 클래스는 §20.10대로 쓰지 않는다.

**A2 표적 검출**
- 실기: RGB 검출기(YOLOv5s 계열 후보, 기존 NPS+Det-Fly 계보). 출력은 상자, 신뢰도, 시각이다. Orin NX 추론 시간은 미측정이다.
- 시뮬: **검출기 에뮬레이터.** GT 표적 위치와 가시선으로 상자를 합성하고, 다음 잡음을 더한다.
  - p_d(거리, 영상 내 위치, 가림 비율, 가장자리 잘림)
  - 상자 중심과 크기 잡음
  - 오탐률
- **GT 격리 계약:** 에뮬레이터 출력(상자) 이후에는 GT가 흐르지 않는다. 시험: 에뮬레이터 뒤에서 GT 표적 상태를 임의 값으로 바꿔도 actor 입력 텐서가 같아야 한다(byte 비교). 비공허성 대조로, 에뮬레이터 앞에서 바꾸면 반드시 달라져야 한다.

**A3 표적 거리 추정**
- 크기 기반: r̂_box = f_x · W_ref / w_px, W_ref = 0.191 m(정면 폭 기하 평균), σ_box = 0.16 · r̂_box.
- **접촉 판정용 보수 하한:** r_low = 0.862 · r̂_box − v_close · t_lat. 접촉 회피 규칙(F의 표적 금지 구역, FINAL 감속)은 r_low를 쓴다.
- depth: 상자 안쪽 70 %의 VALID 픽셀 10 백분위값 r_dep(투과 때문에 먼 쪽 편향이 커서 중앙값은 쓰지 않는다). R6로 편향을 측정하기 전에는 **r_dep < r_low일 때만** r_low를 낮추는 데 쓴다(보수 쪽 정보만 사용).
- R6 결과가 오면 r̂_box와 r_dep를 KF 측정으로 융합하는 판으로 바꾼다(사전등록 별도).

### 21.3 상태추정 (B)
- **ego:** PX4 EKF2 출력(VIO 융합)을 그대로 쓴다. 품질 플래그:
  - 점프: 한 주기 위치 변화 − 속도 × dt > 0.30 m, 또는 EKF2 reset 카운터 증가
  - stale: odom 나이 > 50 ms
  - 점프가 나면 C는 프레임 버퍼에서 지도를 다시 만들고, D는 HOLD로 간다.
- **표적 track:** O 좌표 등속 KF(상태 p, v). 측정은 상자 중심 방위와 r̂_box다.
  - 게이트: 마할라노비스 거리 χ²(3) 99 %
  - 확정: 최근 5 프레임 중 3회 탐지
  - 상실: OBSERVE에서 1.0 s, FINAL에서 0.3 s 미탐지
  - No stationary-target FINAL gate. Deployable track velocity drives relative approach and velocity matching.

### 21.4 기억 (C)
- 국소 voxel 지도: 0.10 m, 64×64×24(6.4×6.4×2.4 m), 기체 중심, 세계 축 정렬 ring buffer(구현됨 `local_map.py`). 클래스 free / occupied / unknown / stale / dynamic.
- stale: 마지막 관측 후 10 s(초기값). stale은 계획에서 unknown처럼 막는다.
- 표적 존재 확률: 0.25 m 2D 격자, 영역 전체 균등 사전(구현됨 `belief.py`). 확률은 **검출기 미검출로만** 낮춘다. depth는 가시선 판정에만 쓴다.
- 프레임 버퍼: 최근 30 프레임(3 s)의 depth와 자세. VIO 점프 때 재정합에 쓴다.

### 21.5 상위 판단 (D): 모드 전이표
| 현재 | 다음 | 조건 |
|---|---|---|
| SEARCH | CONFIRM | 신뢰도 ≥ 0.5인 탐지 1회 |
| CONFIRM | OBSERVE | track 확정(5 중 3) |
| CONFIRM | SEARCH | 0.5 s 안에 확정 실패 |
| OBSERVE | FINAL_APPROACH | Confirmed track held ≥3 s, altitude difference ≤0.1 m, measured clear LOS, VIO quality OK, unclipped box, estimated distance ≤2.6 m; moving target allowed |
| OBSERVE | RE_SEARCH | 1.0 s 미탐지 |
| FINAL_APPROACH | OBSERVE(후퇴) | Detection lost 0.3 s, clipped box (§22.3), VIO quality loss, or F NO_FEASIBLE; no target-speed-only abort |
| RE_SEARCH | CONFIRM | 탐지 |
| RE_SEARCH | SEARCH | 5 s 경과(존재 확률을 마지막 추정 위치 주변 가우시안 σ = 1 m + 0.5 m/s × 경과시간으로 재초기화한 뒤) |
| 모든 모드 | HOLD | VIO 점프나 stale, 명령 경로 stale. 원인 해소 후 1 s 지나면 이전 모드 |
| 모든 모드 | RECOVER | E가 실행 가능 후보 없음 0.5 s 연속. 프레임 버퍼 궤적을 따라 마지막으로 free였던 위치로 후퇴 |

- OBSERVE 거리 대역: [2.0, 3.5] m, 유지 목표 2.5 m(초기값). 검출기 신뢰 거리 측정 후 다시 정한다.
- FINAL 진입 거리: §20.1의 d_start 2.0 m는 OBSERVE 목표 3.0 m와 맞물리지 않아 진입이 일어나지 않는다(유지 목표가 진입 거리보다 멀다). 2.6 m로 바꾼다(유지 목표 2.5 m + 0.1 m).

### 21.6 국소 운동 (E, A안: 표본 기반)
- **후보:** 수평 속도 방향 9개(카메라 heading 기준 −40°…+40°, 10° 간격) × 속력 4개(0, 0.4, 0.8, 1.2 m/s) × yaw rate 5개(−90, −45, 0, +45, +90 °/s), 고도 유지. 1.5 s 지평의 호(arc)로 펼친다.
- **[확정 원칙] 시야 밖으로 날지 않는다.** 이동 방향은 카메라 heading ±28°(HFOV 66.7°의 절반 − 5°) 안이어야 한다. 예외는 지도에서 지나갈 부피 전체가 free(관측됨, stale 아님)인 경우뿐이다. 좁은 FOV에서 "보지 않은 곳으로 가지 않는다"를 구조로 강제한다.
- **비용:**
  J = w_g·heading_err(부목표) − w_i·ΔM_reveal + w_c·Σ max(0, 0.5 − c_k)² + w_u·n_unknown + w_s·‖u − u_prev‖²
  - c_k: 호 위 점에서 장애물(점유 + inflate) 거리
  - n_unknown: 호가 지나는 unknown·stale voxel 수
  - ΔM_reveal: 그 호 끝 시점에서 드러날 존재 확률 질량(가시선은 occluder 지도로 판정)
  - 초기 가중치 w_g 1, w_i 5, w_c 10, w_u 0.5, w_s 0.2. X2에서 격자 탐색으로 정한다.
- **모드별 부목표:** SEARCH는 다음 최적 시점(이동 시간당 드러나는 질량이 최대인 후보 위치), OBSERVE는 표적을 시야 중심에 두고 거리 대역 유지, FINAL은 표적 방향 직선.
- **STOP-HOLD (D-2026-11-30-7, updated D-2026-12-01-5):** the non-learned layer overrides the requester with
  measured-track velocity matching plus a relative standoff correction. It does not command zero world velocity.
  The current default `settle` latch requires nominal measured distance ≤0.60 m and relative closing speed ≤0.10 m/s,
  current detection and an unclipped box. Earlier response/legacy laws below are replay options; §23 governs.
  1. 이번 프레임에 검출기가 표적을 검출했다(track 예측만으로는 안 됨).
  2. 검출 상자가 영상 가장자리에서 잘리지 않았다.
  3. r̂ − v·t_lat ≤ d\*(0.60 m).
  - latch 중에도 yaw는 표적 방위를 따라간다. §21.5의 중단 조건이 생기면 latch를 풀고 OBSERVE로 후퇴한다. 학습(C안)에서는 스위치(`stop_hold_latch`, 기본 ON)로 둔다.
- **FINAL 속도 법칙(H8 arm ii):** v = min(0.5, √(0.1² + 2·0.5·max(0, r̂ − v·t_lat − d\*))), t_lat = 0.2 s. r̂ − v·t_lat ≤ d\*이면 0으로 정지하고 유지 단계로 간다.
  - **정정(2026-11-30):** 첫 판은 이 식에 보수 하한 r_low를 넣었다. 그러면 실제 정지 거리가 0.60–0.81 m로 밀려 대부분 SAFE_MISS가 된다. 정지 법칙은 명목 추정 r̂를 쓰고(§20.13 표의 가정), r_low는 F의 표적 금지 구역에만 쓴다. 금지 구역 반경은 (0.40 + 0.05)/0.862 = 0.52 m(추정 위치 기준)다.

### 21.7 실행 감시와 안전 필터 (F)
- §4A 사다리 중 기본 판은 R4 + R5다.
  - R4: 지도 기반. unknown·stale을 막고, invalid depth 방향을 근접 장애물로 본다. 지연 rollout 0.2 s를 쓰고 호 단위로 검사한다.
  - R5: 표적 금지 구역. 반경은 0.40 m + R5 실측 프롭 여유, r_low 기준이다.
- 장애물 여유는 FINAL에서도 줄이지 않는다(§20.13 장애물 규칙).
- 모든 개입은 (원 명령, 수정 명령, 사유)로 기록한다. 개입률은 주 지표이고 F-OFF arm을 둔다(사용자 규칙 2026-11-25).

### 21.8 명령 경로 (G, ROS1 gateway)
- **토픽:** `/mavros/setpoint_raw/local`(mavros_msgs/PositionTarget), 30 Hz 송신. coordinate_frame FRAME_LOCAL_NED(MAVROS가 ENU↔NED 변환).
- **type_mask:** vx, vy, vz, yaw_rate만 쓴다. position, accel, yaw는 무시한다.
- **고도:** ALT_HOLD이면 vz = PI(z_ref − z), |vz| ≤ 0.5 m/s.
- **변환:** E는 heading 좌표 H로 명령한다. gateway는 송신 직전 최신 yaw로 O 좌표에 다시 회전한다.
- **Simulation caps:** |v_xy| ≤2.0 m/s (D-2026-12-01-5), |vz| ≤0.5 m/s, |yaw rate| ≤90 °/s.
  Updating the real ROS1 gateway to 2.0 m/s remains a vehicle-team change; this specification does not authorise flight.
  - **정정:** 첫 판은 60 °/s라고 썼다. 60 °/s는 CAM-S2b 계보의 계약값(기체 팀 11-25 권고, `field_data/oakd_2026-11-26/indoor_20261126/2026-11-25_yaw_limit_answer_to_training.md`)이고 vNext 값이 아니다.
  - **확인할 위험:** 그 문서는 60 °/s 상한에 대해 "VIO가 90 °/s까지 버틸 것(1.5배 여유)"을 조건으로 달았다. 90 °/s 상한이면 같은 여유로 약 135 °/s의 VIO 시험이 필요하다. 아직 측정이 없다(R2-4 yaw 계단 비행 bag으로 확인).
- **유효기간:** 명령 나이 > 0.3 s이면 속도 0 + yaw rate 0(hover)을 송신한다. offboard 상실은 PX4 failsafe(COM_OF_LOSS_T)에 맡긴다.

### 21.9 보상 (C안 학습 정책과 대안 S에 공통)
**원칙**
- 목표 지점이 없으므로 "목표 쪽 진척" 항은 쓰지 않는다.
- **장애물 회피는 정책이 스스로 배운다.** F는 보조다. 장애물 쪽 항은 결과 벌점뿐 아니라 여유 shaping과 F 개입 벌점으로도 준다(사용자 규칙 2026-11-25).
- 보상에는 GT를 쓸 수 있다(판정 전용). actor 입력에는 쓰지 않는다.
- 탐색 보상은 배치 가능한 신호(검출기 출력과 그것으로 갱신한 존재 확률)로 계산한다. 그래야 실기 행동과 같은 신호를 학습한다.
- 누적 상한은 보상 착취를 막는다. 움직이는 표적이면 존재 확률이 확산돼 같은 영역을 다시 배제해 보상을 반복해서 얻을 수 있고, 관측 유지 보상은 시간에 비례해 커진다.

**종료 보상 (§21.1 우선순위와 같다)**
| 결과 | 보상 | 이유 |
|---|---|---|
| CRASH | −20 | 양의 step 보상 총합 상한 U = 12.0(아래)보다 크게 잡아, 장애물 충돌 에피소드의 return이 항상 음수가 되게 한다 |
| CONTACT | −15 | 접촉 에피소드도 항상 음수. 장애물 충돌보다는 덜 나쁘게 둔다(사용자: 장애물이 우선) |
| OUT_OF_BOUNDS | −5 | |
| SUCCESS | +10 | |
| SAFE_MISS | +4 | 실패보다 훨씬 낫지만 SUCCESS를 선호하게 한다 |
| TIMEOUT | 0 | |

**step 보상 (dt = 0.1 s)**
| 항 | 식 | 초기 계수 | 신호 출처 |
|---|---|---|---|
| 탐색 정보 | k_i · ΔM_ruled_out(이번 step에 미검출로 줄어든 존재 확률 질량), 에피소드 누적 상한 5 | k_i = 5 | 검출기 + belief (배치 가능) |
| 첫 확정 탐지 | +2, 1회. 확정 track이 GT 표적 0.5 m 안일 때만(오탐 이득 방지) | 2 | 검출기 track + GT 대조 |
| 관측 유지 | OBSERVE 중 탐지 중이고 거리 ∈ [2.0, 3.5]: +0.05, 에피소드 누적 상한 3 | 0.05 | track + GT 거리 |
| 관측 중 근접 | OBSERVE 중 거리 < 2.0: −0.1 · (2.0 − d) | 0.1 | GT |
| 최종 접근 | FINAL 중 d > d\*: +k_a·(d_prev − d), d < d\*: −k_o·(d\* − d) | k_a 1, k_o 5 | GT |
| 장애물 여유 | −k_c · max(0, (0.5 − c)/0.5)², c = 최소 장애물 거리 − 기체 반경 | k_c 0.01 | GT |
| 시야 밖 이동 | 속력 > 0.3 m/s이고 이동 방향이 카메라 heading ±28° 밖: −0.005 | 0.005 | 배치 가능 |
| unknown 진입 | 이번 step 이동 부피 중 unknown·stale voxel 비율 · −0.01 | 0.01 | 지도 (배치 가능) |
| F 개입 | −k_f · ‖u_policy − u_filtered‖ | k_f 0.01 | F |
| 부드러움 | −0.005 · ‖Δu‖² | 0.005 | 정책 |

**step 벌점 계수 재조정(2026-11-30, 벤치 첫 실행 후):** 처음 계수(장애물 여유 0.2, 개입 0.1 등)로는 충돌 없이 시간 초과한 계획기 A 에피소드가 600 step 동안 −12.3을 받았다(장애물 여유 −5.0, 개입 −7.3). 장애물 충돌 −20과 구별이 약하고 hover보다 나빠진다. step 벌점은 에피소드 전체 합이 몇 점 이내가 되도록 1/10–1/20로 줄였다(위 표). 장애물 회피의 주 신호는 −20 종료 벌점이고, step 항은 방향만 준다.

**보상 순서 점검 (학습 전 관문, CPU)**
같은 배치 집합에서 스크립트 행동 5개의 평균 return을 계산하고, 아래 순서가 성립해야 학습을 시작한다. 순서가 깨지면 계수를 고친다(사전등록 전에만).
1. 무모한 직진(장애물 무시) < 제자리 hover < 계획기 A
2. 표적에 0.3 m까지 들이받는 FINAL < 0.75 m에서 멈추는 FINAL(SAFE_MISS) < 0.6 m에서 멈추는 FINAL(SUCCESS)
3. 같은 경로가 장애물 충돌로 끝나는 궤적 < 충돌 없이 TIMEOUT으로 끝나는 궤적. 그리고 해석적 조건: 양의 step 보상 총합 상한 U = 5(탐색) + 2(탐지) + 3(관측) + 2.0(FINAL 접근, 2.6 → 0.6 m) = 12.0 < \|CRASH\| = 20. 즉 장애물 충돌 에피소드는 무엇을 이뤘든 return이 음수다
4. 시야 밖 횡이동 탐색 < 같은 경로를 시야 정렬로 탐색

**actor 입력 (C안, 모두 배치 가능)**
- 국소 지도 crop: 기체 중심 32×32×8, 3채널(free, occupied, unknown 또는 stale)
- 존재 확률 crop: 기체 중심 32×32 (0.25 m)
- 표적 track: 확정 여부, 상대 위치와 공분산, r_low, 마지막 탐지 이후 시간
- ego: body 속도, 중력 방향, yaw rate, 직전 명령
- 모드 one-hot, 부목표 방향
- **critic(비대칭):** 위 입력에 GT 지도, GT 표적 상태, GT 최소 장애물 거리를 더한다.

### 21.10 구현 순서
1. `motar_vnext/outcome_reward.py`: §21.1 판정과 §21.9 보상을 CPU 함수로 만든다. 시험에는 우선순위, 유지 타이머, 순서 점검 대조를 넣는다.
2. bench를 §21.1 결과 체계로 바꾸고 planner A를 §21.5–21.6 수치로 맞춘다(d\* 0.60, yaw rate 90 °/s).
3. X1 사전등록(기억), X2-F 사전등록(필터) → 사용자 승인.
4. Isaac 학습 환경 이식(C안) → 보상 순서 점검 통과 → 학습 사전등록 → 사용자 승인.

---

## 22. 기체 팀 1차 회신 반영 (2026-11-30)
자료: `field_data/jetson_reply_2026-11-30/`(41개 파일, `SHA256SUMS` 40/40 OK). 요약과 대조는 `docs/evidence/vnext_2026-11-30/06_vehicle_reply_R1.md`.

### 22.1 사실 갱신
| 항목 | 이전 | 지금 | 근거 |
|---|---|---|---|
| 기체 PX4 | v1.18.0 (DECLARED, 사용자) | **v1.17.0** (`d6f12ad1c4`, FMUv6C), 11-26 이후 펌웨어 변경 없음 | MEASURED: FC AUTOPILOT_VERSION 2026-11-30 14:55 |
| RGB intrinsics 624×468 | fx = fy = 473.8 (DECLARED, 문장만) | fx 473.81, fy 473.62, cx 309.48, cy 246.73 | EEPROM 공장 보정(3840×2160 K) → crop + 2/13 축척. 산술은 우리가 다시 계산해 일치 |
| 드라이버 camera_info fx 500.47 | 틀린 값(DECLARED) | 틀린 이유 확인: 3840×2160 K를 crop 없이 624/3840로 축척 | 같은 파일 |
| 카메라 장착 pitch | 0° 또는 약 2.5°, 미확정 | 광축이 FC x축보다 약 **1.7° 위**(p10–p90 1.3–1.9°), roll 1.0°, ±1° | ESTIMATED: 두 IMU 중력 비교 13구간. 사진(R1-2) 대기 |
| 종단 지연(촬영 → 결과) | p50 153.7 / p95 185.2 ms (요약만) | p50 153.7, p95 185.2, p99 192.5, max 366.4 ms(11,992 step). 촬영 → 발행 p50 154.3 / p95 185.9. 계산 시작 시점 입력 나이 p50 76.5 / p95 107.3 | MEASURED: 원자료에서 우리가 다시 계산 |
| 11-26 비행 | 이륙 직후 중단 | 원인 추정: 전원·ESC 배선 순간 단절, 왼쪽 추력 부족. 이후 비행 없음 | DECLARED |
| SDLOG_PROFILE | 미확인 | 19(기본 + replay + high rate) | IMPLEMENTED(param) |

**시뮬 반영:**
- 카메라 모델 기본값을 위 intrinsics로 맞춘다.
- 장착 pitch는 +1.7° ± 1.5°(위쪽) 범위로 무작위화한다.
- 명령 지연은 측정된 촬영 → 결과 분포(p50 154, p95 185 ms)에 PX4 응답 지연(미측정, R3-3)을 더해 둔다. PX4 응답 지연은 측정 전까지 0–50 ms로 무작위화한다.

### 22.2 SITL 버전
- 지금 SITL은 v1.18.0이다(사용자 정보로 빌드). 기체는 v1.17.0이다.
- 명령 경로(MAVROS setpoint_raw)와 EKF2 외부 비전 설정은 두 버전에서 같은 인터페이스라, 개발은 v1.18.0으로 계속한다. **실기 대표성 시험(검증용)은 v1.17.0 SITL에서만 한다.**
- v1.17.0 재빌드는 디스크가 필요하다(여유 1.5 GB). 사용자 결정 대기.
- **갱신(2026-11-30 16:38):** 같은 checkout을 v1.17.0(d6f12ad1c4)으로 그 자리에서 전환했다. SITL은 이제 기체와 같은 v1.17.0이고, smoke 5가 COMPLETED였다(WORKLOG 같은 날). v1.18.0 객체와 빌드는 지웠다.

### 22.3 기체 팀 검토 3건에 대한 답
1. **depth 하한(런타임 `minz` 0.315 m)이 근접 구간을 가린다.** 맞다. 중심 약 0.54 m 미만이 무효다.
   - vNext는 자체 인지 계약을 쓰므로 S3-W 계약의 `minz`는 바꾸지 않는다.
   - d\* = 0.60 m에서 렌즈-앞면 거리는 0.375 m로 0.315 m보다 멀다.
   - extended disparity가 R6-2에서 확인되면, vNext 인지 계약의 MinZ를 학습과 런타임에서 **함께** 바꾼다(기체 팀 지적대로).
2. **근거리에서 표적이 화면을 넘친다.** 맞다.
   - 폭 0.30 m 기준 각폭: 중심 0.60 m에서 43.6°, 0.50 m에서 57°, 0.45 m 근처에서 66.7°(HFOV)를 넘는다.
   - 새 규칙: **검출 상자가 영상 가장자리에 닿으면 크기 기반 거리를 쓰지 않는다.** 대신 거리 상한을 r_clip(표적이 HFOV를 채우는 중심 거리 ≈ 0.45 m, 표적이 화면 중앙에서 벗어날수록 더 멀어짐)으로 두고 즉시 후퇴(OBSERVE)한다. §20.1의 "상자 잘림 → 중단" 조건을 이렇게 구체화한다.
   - 상자 폭 기준값: 우리는 11-26 실측 상자 폭(0.165–0.222 m)의 기하 평균 0.191 m를 쓴다. 기체 팀은 프롭 포함 물리 폭 0.30 m로 계산했다. 상자가 프롭을 포함하지 않는 것으로 보이며, R6 촬영으로 확인한다.
   - 고정 초점 흐림(렌즈 0.3 m 이내): R6 사진으로 확인한다.
3. **0.4 m에서 프롭 여유가 작다**(정면 약 0.10 m, 대각 0.02–0.06 m). 맞다.
   - 0.4 m는 목표가 아니라 접촉 실패 경계다. 목표 정지 거리는 0.60 m이고, 최악 계산에서 가장 가까운 정지는 0.46 m다(§20.13).
   - VIO 점프는 FINAL 중단 조건(VIO 품질 저하 → 후퇴)으로 다룬다.
   - R5-3(프롭 끝까지 거리) 측정 후 0.4 m 기준의 재확인을 사용자에게 요청한다.

### 22.4 아직 오지 않은 자료
R1-2 장착 사진, R2-1 hover 비행, R4-1 VIO 비행 bag, R5 질량·치수, R6-1/R6-2 근거리 촬영. 기체 팀 일정: 지상 세션 1(R6 → R5 → R1-2) → 비행 전 정비 → 비행 세션.

## 23. Moving-target and C1′ contract (2026-12-02)

Authority: D-2026-12-01-5, D-2026-12-02-1 through -7, and the user's December 2 engineering handoff
(`~/motar_tmp/vnext_20261202_claude/CODEX_PROMPT_20261202b.md`). This section supersedes earlier static-target
examples, the stationary-track FINAL gate, zero-world-velocity hold, two-second success hold, occupancy-main-claim
wording and unrestricted teacher-map privilege. Existing preregistrations, raw results and checkpoints remain
unchanged and describe their original tasks.

### 23.1 Motion, perception and judgement

The cooperative target is the same quadrotor, with episode cruise speed drawn uniformly from 1.0–1.5 m/s and a
collision-free GT route. Its own GT route planning may use GT; the student actor and online belief may not. Target
GT remains restricted to its motion, supervision, reward, termination, critic and evaluation. Planning failure
must not silently substitute a stationary target in an episode labelled moving.

D-2026-12-02-5 bounds the target's heading rate at 45 °/s and its total velocity-vector acceleration at 1.0 m/s²,
including corners. The route slows before corners and uses tangent fillets with tracking margin 0.75 m. It flows
through route-end goals without intentional hover stops. The straight-leg duration prior is approximately 3.5–9 s;
obstacle detours and corner blending may subdivide it, so that prior is not a measured guarantee about every realised
straight segment. Apparent tilt is atan(a/g) plus approximately 5° wobble. The target-motion implementation and its
dense-scene failure repair are a separate qualification dependency; changing these limits requires a new decision,
not weakening the contract to make a teacher run pass.

The pursuer horizontal action scale and velocity normalisation are 2.0 m/s. OBSERVE and FINAL commands must support
following the target. Relative closing speed drives approach and STOP-HOLD; a latched command matches measured
track velocity plus a standoff correction. Current actor schema is `motar_vnext.obs_builder.SCHEMA_VERSION`
(`vnext-obs-v2`), with the deployable `track_vel_H` in its 40-dimensional vector. Old schema-v1 checkpoints/B0
measurements do not qualify this configuration. Exploration standard deviation must be specified in both normalised
units and m/s before training.

The current D candidate can hand startup/map-reset SCAN to OBSERVE when the deployable track is active, confirmed
by three of five detections, detected on this frame and unclipped. It preserves that track instead of discarding
it after a completed scan. Single-hit and no-hit cases still finish the full scan. `scan_confirm_handoff=False`
is the explicit historical full-scan replay. Per-environment handoffs are recorded separately from completed scans
and timeouts. This is an unqualified development change; it does not relax FINAL entry or SUCCESS judgement.

SUCCESS requires rule-stop entry within 0.60 m, current unclipped detection and visible clear LOS, then one
continuous second of relative following in (0.40,0.70] m without contact, while FINAL and latched. This explicitly
interprets the decision's “within 0.60 m” as entry and “within the band” as maintenance. The existing relative-speed
limit (0.15 m/s) and detector share (80%) remain. Missing judgement visibility or latch/clipping inputs cannot
qualify success. Interruptions restart entry qualification. SAFE_MISS remains separate, in (0.70,0.85] m, and is
not added to success. CRASH, CONTACT and OUT_OF_BOUNDS keep higher priority, including on the final hold step.

Presence transport is a measured-obstacle-bounded, mass-conserving cardinal Markov baseline with nominal rate
1.5 m/s. It cannot cross measured fine-grid walls between coarse cells or jump diagonally through corners. Unknown
space remains eligible; initial start exclusion is an initial prior, not a permanent hole for a moving target.
It is not a learned dynamics model or a hard continuous reachable-set bound. Gaussian collapse/reseed may initialise
support on both sides of a wall; this transport property alone does not solve that limitation. Neither predicted
occupancy nor learned motion enters the safety filter or the measured static map.

### 23.2 Claim W and expert imitation

Claim W addresses hidden moving-drone search and reacquisition on the incomplete map the vehicle builds online
from a narrow-FOV camera, without a prior map or information about obstacle density or its uniformity (D4). No
density, uniformity, bar-count, curriculum or episode-class label enters actor inputs or controller parameters.
Density and heterogeneity must vary across training and evaluation; evaluations report these hidden strata.
Scene metadata may support evaluation and the critic, never the deployable belief or actor.

Following the scoped WM-0 DEV result, unknown-as-free is the occupancy baseline and hidden-target motion is the
learned focus (D6). The main proposed method is a goal-conditioned neural motion filter (D7):

1. A learned goal heatmap uses the vehicle's own map, presence belief and recent track.
2. A differentiable route layer predicts obstacle-aware motion on that map; a learned behaviour residual covers
   deviations from shortest paths, including wander, patrol and wall-following.
3. The null-detection Bayes update remains exact, not learned, so output probability can guide viewpoint selection.

Training is end to end on simulated rollouts, optimising the probability of the true post-loss target position over
the prediction horizon. The claim requires the hybrid to improve over both structure-only A and pure-network C
on held-out maps and held-out behaviour families, without increasing collisions. A true-generator oracle is an
upper reference. Simulated families include goal-directed, patrol, wander, wall-following and ETH-shaped motion;
real target-flight logs are sought if available. The obstacle-structure × motion-correlation factorial, shuffled
prediction and adversarial-predictor safety controls remain planned tests to specify in the method preregistration.
There is no established performance or novelty claim: differentiable filters and planners exist separately, and
the combination still needs the dedicated prior-work check. WM-0's 2-D/noiseless-sensor limits carry forward.

C1′ is a separate base-task learnability unit: expert BC, then DAgger, then PPO. Its privileged planner-A teacher has
an independent local-motion state and latch. GT obstacle corrections may affect only cells already observed by the
student map, preserving its seen/unknown mask; they must not reveal hidden structure or density. SEARCH and RE_SEARCH
use the student's own belief and never access current GT target state. CONFIRM uses the measured track only;
confirmed OBSERVE and FINAL may use current GT target position/velocity for teacher labels. The teacher never uses
the target's future route and cannot mutate the student's modes, latch, map, subgoal or actor tensors. The canonical
integration is `motar_vnext/imitation/teacher.py`, reusing the private planner-A motion/latch core; no second teacher
may silently use broader privileges.
All student samples come from the normal camera/VIO-derived schema-v2 actor hook. Demonstration provenance and
positive/negative GT-isolation controls must cover every training phase.

Teacher qualification and demonstration collection must execute the same canonical pre-filter teacher request
through the normal R6 filter using observed geometry. An unrestricted hidden-obstacle oracle is a separate
diagnostic, not a qualifying teacher. The executed teacher request is not shortened merely to meet the imitation
label's normalised ±0.95 clip; that clip bounds BC labels for the squashed policy. The current shard stores the
clipped label and actual override flags; raw requests remain inspectable through the teacher API and F metrics
through the bench/filter hook. Per-sample raw-request and intervention receipt fields are not implemented.

ETH ds5 remains path-shape calibration/validation under the December 2 handoff; its speed-domain mismatch prevents
treating the existing flight as the current target-speed training distribution. It is one fixed-camera flight,
not independent onboard replications. C1′ absolute task success does not test the hybrid claim or establish an
imitation benefit over teacher-free PPO.

### 23.3 Readiness and judgement requirements

C1′ is **NOT_READY / NOT_RUN**. The CPU candidate and the subsequent engineering integration are not qualified
moving-task teacher policies. Candidate tests do not establish end-to-end success or safety. The common safety
rollout repair and final integration require independent review; measured-map target trails and dense target-route
failures must not be hidden by broad geometry privileges or stationary fallback.

The current engineering teacher DEV gate (the user's December 2 handoff) is separate from the student judgement
criteria below. In each of the 20-bar and 205-bar scenes, at least 64 episodes must meet all of: success ≥80%, the
lower endpoint of a two-sided 95% Wilson interval ≥70%, target contact ≤2%, and zero obstacle crashes. The interval
convention is stated here so the development report can reproduce it. Report each scene separately; pooling cannot
qualify a failing stratum. The dense run waits for Claude's target-route repair commit. Search still has no GT target
information. No threshold or outcome rule is relaxed after seeing results, and failed development cohorts remain
recorded. Requalification after source changes uses a new labelled cohort.

The following are implemented CPU candidates to verify on the final integrated source, not Isaac qualifications:

| Item | Current source contract / modelling limit |
|---|---|
| Vehicle/motor/gain prior | C1 launcher `measured_v1`: nominal T/W3.5 (inferred),20% thrust spread,5% motor imbalance, motor time constant0.020–0.060s,20% gain spread, worst-case T/W≥1.5 guard. A normalised `navrl_quad` translational surrogate; measured1.1kg frame inertia/geometry are not matched |
| Thin target | Quad primitive union with transparent gaps; width U[0.165,0.222]m per episode. Width endpoints are measured; body/arm/prop support geometry is a prior |
| Target attitude | Acceleration tilt plus combined wobble vector bounded at5°;0.7/0.9Hz random-phase frequencies are priors |
| Sky false depth | Probability0.027 on no-hit upward rays, range U[0.5,5]m; a field-motivated ray prior, not a calibrated pixel rate |
| Moving obstacles | Two full-height3m boxes, half-width0.3m, x sine amplitude0.6m at0.25rad/s (max0.15m/s); all motion/shape values are priors; swept geometry constrains target routing |
| Reward/placement | Alignment-conditioned first-detection bonus candidate and1024 bounded-memory FINAL placement candidates; moving I4 ordering and Isaac S_F placement floor still require measurement |
| Target keep-out | Outside-FINAL radius2.0m retained by the engineering handoff after the CPU radius comparison; FINAL0.52m. Obstacle and target safety must accept the same brake or the same hold continuation, including yaw/queue history |

The current runtime shares the realism random generator (seed+10,000,003) among width, wobble, sky and moving
obstacles; vehicle and gain randomisation currently share the launch seed. This is not a claim of independent noise
streams. Receipts must record actual generator coupling and source values. The mode layer's RECOVER default is OFF;
a future C1′ preregistration must select it explicitly. CPU fake-task placement does not qualify the Isaac floor.
Before C1′, the moving/schema-v2 GPU-display baseline plus justified incremental allocation within7,444MiB, final
source GT-isolation checks, moving reward ordering, placement floor, qualified teacher, and Isaac DEV smoke remain
release conditions. The imitation checkpoint/warm-start/freeze integration must be checked on the final bytes;
its source candidate alone is not an Isaac runtime result.

The new judgement preregistration must bind moving target, speed/action scale, actual schema, BC→DAgger→PPO phases,
teacher restrictions, evaluation populations and confidence-bound form. Its acceptance criteria are success ≥70%,
obstacle collision ≤5%, target contact ≤2%, filter-OFF collision ≤10%, and filter intervention share ≤10%. The old
static C1 draft cannot be used. A final judgement preregistration is premature while teacher and implementation
contracts are incomplete. Independent review and scoped user GPU approval still precede execution; no GPU result
or training approval follows from this design update.


## 24. Amendment 2026-12-04: success-hold speed and contact reporting (D-2026-12-04-2)

Appended note; §20.11, §21.1, §21.9 and §23 above are kept as written and describe the rule before this decision.
Authority: user decision D-2026-12-04-2 (`docs/DECISIONS.md`). It applies to new runs only; results recorded with
0.15 m/s or with contact as a failure are not relabelled.

| Constant / rule | Before | Now | Source field |
|---|---|---|---|
| SUCCESS / SAFE_MISS hold relative-speed limit | ≤0.15 m/s | **≤0.30 m/s** (inclusive) | `OutcomeConfig.stop_speed_mps` |
| Contact (centre distance ≤0.40 m, or the swept test) | CONTACT outcome, ends the episode, −15 | **reported flag**, episode continues, no terminal reward | `OutcomeConfig.contact_terminal` (False) |
| Outcome priority | CRASH > CONTACT > OUT_OF_BOUNDS > SUCCESS / SAFE_MISS > TIMEOUT | CRASH > OUT_OF_BOUNDS > SUCCESS / SAFE_MISS > TIMEOUT | `OutcomeTracker.step` |
| Contact radius, rule-stop entry, hold band, hold time, detection share | 0.40 m, ≤0.60 m, (0.40, 0.70] m, 1 s, ≥80 % | unchanged | `OutcomeConfig` |
| Safety-filter target keep-out (built on the 0.40 m contact radius; FINAL 0.52 m) and rule stop d* = 0.60 m | as before | unchanged | `FilterConfig.final_keepout_m`, `RewardConfig.d_star_m`, `planner_a` |
| STOP-HOLD latch settle speed (controller, not judgement) | 0.10 m/s closing | unchanged | `PlannerConfig.latch_v_settle` |

- **Contact record.** `outcome_reward.ContactRecorder` keeps, per episode: contact steps, contact onsets (a contact step
  after a non-contact step), onsets attributed to our vehicle and to the target, and the first onset's attribution,
  both closing-speed components and time. Attribution: with u the unit vector from our vehicle to the target on the
  last pre-contact sample (start of the onset step), own = v_own·u and target = −v_target·u (true velocities; their
  sum is the rate at which the centre distance closes). The larger component closed the distance; a tie goes to our
  vehicle. Both components are recorded so another rule can be applied later. The bench returns the record with every
  result (`contact*` keys, `summarise()["contacts"]`); the Isaac wrapper exposes it per env
  (`task._vnext_contact_*`) and counts ended episodes with contact in the `[vnext]` line (`contact_flag ...`).
  It is GT and judgement / reporting only, never an actor, latch or reward input.
- **Contact during the hold (implementation choice, for user confirmation).** The decision says only that contact is
  not a failure. A contact step still breaks a running SUCCESS or SAFE_MISS hold: SUCCESS needs one continuous
  contact-free second in (0.40, 0.70] m after a new ≤0.60 m entry. Reason: the hold band's lower edge is the contact
  radius, and counting contact steps toward the hold would let a touching stop score SUCCESS, which would reward
  contact. Contact earlier in the episode does not prevent a later SUCCESS.
- **Obstacles.** Any obstacle collision is still CRASH and is judged first on every step, including a contact step and
  the last step of a hold.
- **Reward.** No term rewards contact. The CONTACT terminal reward (−15) is no longer paid in new runs, because the
  outcome no longer occurs; inside FINAL, standing closer than d* = 0.60 m still costs the overshoot term
  k_overshoot·(d* − d) on every step. Outside FINAL only OBSERVE has a near-target penalty (`observe_near`).
- **Replays.** `contact_terminal=True` restores the previous priority and terminal CONTACT outcome; the band/majority
  legacy rule (`hold_entry_r_m=None`) requires it. `tools/vnext_order_analyse.py` replays logs recorded without the
  field with `contact_terminal=True`; the historical static ordering protocol in `tools/vnext_order_run.py` pins
  0.15 m/s and `contact_terminal=True`.
- **Open for the user.** §23.3's "target contact ≤2 %" criteria (teacher DEV gate and student acceptance) were
  written when contact was a failure. They are left unchanged here; whether they now apply to the contact flag, to
  own-caused contact only, or are retired is a user decision before the next gate.

## 25. Amendment 2026-12-04: vehicle–target collision at ≤0.30 m (D-2026-12-04-3)

Appended note; amends §24 (D-2026-12-04-2 had made contact a non-failure at any distance). New runs only.

| Constant / rule | §24 | Now | Source field |
|---|---|---|---|
| Vehicle–target collision | none (contact never a failure) | centre distance **≤0.30 m** (inclusive; point test plus the swept relative segment of the step) = **TARGET_COLLISION**, ends the episode, terminal −15 | `outcome_reward.TARGET_COLLISION_R_M`, `OutcomeConfig.target_collision_r_m`, `RewardConfig.r_target_collision` |
| Contact flag | ≤0.40 m | (0.30, 0.40] m reported, not a failure (a collision step is also a contact step in the record) | `ContactRecorder` |
| Outcome priority | CRASH > OUT_OF_BOUNDS > SUCCESS / SAFE_MISS > TIMEOUT | CRASH > **TARGET_COLLISION** > OUT_OF_BOUNDS > SUCCESS / SAFE_MISS > TIMEOUT | `OutcomeTracker.step` |

- 0.30 m is provisional: it is the named constant `TARGET_COLLISION_R_M`, to be replaced by the vehicle team's
  measured prop-tip reach (request R5-3).
- Attribution: the first TARGET_COLLISION step gets the same own / target closing-speed attribution as a contact
  onset (`target_collision_by`, closing speeds; bench result keys and `task._vnext_target_collision_by`).
- Terminal reward −15 (`r_target_collision`) reuses the former CONTACT value and its §21.9 reason (always negative,
  less bad than an obstacle crash); this value is an implementation choice for the user to confirm.
- Replays: `contact_terminal=True` (pre-D-2026-12-04-2) or `target_collision_r_m=None` switches the outcome off;
  the order-analysis shim and the historical static ordering protocol set both.
- Unchanged: safety-filter / rule-stop keep-out, nothing rewards or induces contact, obstacle CRASH first.

## 26. Amendment 2026-12-04: gate wording and close-approach penalty (D-2026-12-04-4)

Appended note; §23.3, §24 and §25 above stay as written. Authority: user decision D-2026-12-04-4. New runs only.

- **§23.3 gate criteria.** Every "target contact ≤2 %" in §23.3 (the engineering teacher DEV gate: success ≥80 %,
  Wilson lower bound ≥70 %, target contact ≤2 %, zero obstacle crashes per scene; and the student acceptance list:
  success ≥70 %, obstacle collision ≤5 %, target contact ≤2 %, filter-OFF collision ≤10 %, intervention ≤10 %) now
  reads **TARGET_COLLISION (centre distance ≤0.30 m) ≤2 %**. The (0.30, 0.40] m contact flag is reported as a rate
  only (`ContactRecorder`, `bench.summarise()["contacts"]`), never gated. No in-repo code encodes these gate numbers;
  the C1′ power calculation outside the repository (`~/motar_tmp/vnext_20261202_claude/c1prime/power_calc.py`,
  criterion label `contact<=0.02`) is an unedited record and must be read as TARGET_COLLISION from now on.
- **Hold restart on contact** (item 1) and **TARGET_COLLISION terminal −15** (item 3): confirmed as implemented in
  `ca97ec90` / `120414f8`.
- **Close-approach shaping** (item 4): while the centre distance is in (0.30, 0.40] m, in any mode, the reward pays
  −`k_close` per step, at most `cap_close` per episode (`RewardConfig.k_close = 0.05`, `cap_close = 2.0`,
  `close_band_m = (TARGET_COLLISION_R_M, 0.40)`; reward term `close`).

  | Quantity | Value | Comparison |
  |---|---|---|
  | per step | −0.05 | = r_observe, the smallest step-reward magnitude of §21.9; 1 s in the band = −0.5 |
  | per episode (cap) | −2.0 | < r_success +10 (this term alone can lower a successful episode by at most 2); < \|r_target_collision\| 15 |

  Rationale: the policy should learn to keep out of the band itself (the safety filter stays an auxiliary backstop,
  user rule 2026-11-25), but the term must stay small next to the outcomes. The cap keeps lingering in the band always
  cheaper than a collision (−15, episode ends), so the penalty can never make colliding attractive. Inside FINAL the
  overshoot term k_overshoot·(d* − d) applies in addition. 0.30 m itself is TARGET_COLLISION (terminal), so the band
  excludes it; 0.40 m is included. Replays: `k_close = 0` (the order-analysis shim for logs without the field, the
  historical static ordering protocol, and bench runs with `contact_terminal=True`).
- **Design page.** `docs/status/vnext-design.html` was regenerated with `tools/build_vnext_design_page.py`: the
  distance ruler shows COLLISION (≤0.30 m, fail) and the contact flag (0.30–0.40 m); the priority list shows
  TARGET_COLLISION. The value comes from `OutcomeConfig.target_collision_r_m` (record key
  `outcome_target_collision_r_m`).

## 27. Amendment 2026-12-04: SAFE_MISS only when not closing (D-2026-12-04-7)

Appended note; §20.13, §21.1 and §24–§26 above stay as written. Authority: user decision D-2026-12-04-7. New runs only;
recorded results keep the rule they were measured under, and comparisons across the change are labelled as such.

| Constant / rule | Before | Now | Source field |
|---|---|---|---|
| SAFE_MISS hold step, centre distance in (0.70, 0.85] m | stop conditions as SUCCESS (FINAL, visible, relative speed ≤0.30 m/s, no contact) | the same **and not closing**: range rate ≥ −0.05 m/s (inclusive, provisional); a closing step restarts the SAFE_MISS hold and the episode continues | `OutcomeConfig.safe_miss_closing_gate` (True), `OutcomeConfig.safe_miss_max_closing_mps` (0.05) |
| SUCCESS, TARGET_COLLISION, contact flag, CRASH, terminal and step rewards, legacy band/majority replay | as §24–§26 | unchanged | — |

- **Range rate.** (d_t − d_{t−1}) / dt from the centre distances the outcome judgement already receives
  (`OutcomeTracker.step(target_dist=...)`). The decision compares the change itself, d_t − d_{t−1} < −(0.05 · dt) =
  closing: one elementwise subtraction and a scalar comparison, so CPU and CUDA give the same decision for the same
  inputs (no division, no TF32-sensitive op). The first judged step after a reset has no previous distance and is not
  judged as closing. `OutcomeTracker.range_rate` holds the last value for logging.
- **Why.** In the FINAL diagnosis at 205 bars (seed 102), all three normal-arm SAFE_MISS outcomes completed while the
  teacher was still closing (for example 0.85 → 0.71 m in the last second at ≤0.24 m/s relative speed), so the 1 s
  band hold ended episodes that could still have reached 0.60 m.
- **Replays.** `safe_miss_closing_gate=False` reproduces the previous rule bit for bit. `tools/vnext_order_analyse.py`
  replays logs recorded without the field with the gate off; the historical static ordering protocol in
  `tools/vnext_order_run.py` pins it off (its band/majority rule never used the gate). Bench results carry
  `safe_miss_closing_gate`.

## 28. Amendment 2026-12-08: TARGET_COLLISION ≤10 %, the hard last line (D-2026-12-08-3)

Appended note; §23.3 and §26 above stay as written. Authority: user decision D-2026-12-08-3. New plans only.

- **Gate value.** §26 reads every "target contact ≤2 %" in §23.3 as TARGET_COLLISION (centre distance ≤0.30 m) ≤2 %.
  That bar now reads **TARGET_COLLISION ≤10 %**, in the engineering teacher DEV gate and in the student acceptance
  list. 10 % is a hard upper limit, not a target: no plan may allow more.
- **Unchanged.**
  - The TARGET_COLLISION definition (§25).
  - The −15 terminal reward and the close-approach penalty (§26).
  - The (0.30, 0.40] m contact rate, which is reported only.
  - Every obstacle criterion: zero obstacle crashes in the teacher DEV gate; obstacle collision ≤5 %, filter-OFF
    collision ≤10 % and intervention ≤10 % in the student acceptance list.
- **Recorded bars.** Committed plans, preregistrations and results keep the bars they recorded. The search-reward DEV
  run adopts the new bar through its pre-data amendment A2
  (`docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A2_2026-12-08.md`).

## 29. Amendment 2026-12-09: success rule `watch_v1`, latch OFF, collision bar and outcome terms (D-2026-12-07-2, D-2026-12-07-3, D-2026-12-09-1)

Appended note; §21.1 and §23–§28 above stay as written and keep governing the records made under them. Authority:
user decisions D-2026-12-07-2, D-2026-12-07-3 and D-2026-12-09-1 (`docs/DECISIONS.md`). This note collects rules
already decided there and adds none. New runs and new plans only. The *Current contract* line at the top of this
file predates §24–§29: read §23 as amended by §24–§29.

### 29.1 Success rule

| Item | `follow` (STOP-HOLD; records before 2026-12-07) | `watch_v1` (new runs) |
|---|---|---|
| SUCCESS | rule-stop entry ≤0.60 m, then a 1 s FINAL, latched, visible hold in (0.40, 0.70] m, relative speed ≤0.30 m/s (§24), detection share ≥80 % | 1 s of watching steps, cumulative, not necessarily consecutive |
| Watching step | — | the vehicle is safe; the target centre distance is 0.40–0.80 m, both ends inclusive; every corner of the target's oriented body box projects inside the image at least `watch_margin_px` (8) pixels from the edge; the line of sight is clear (`watch_los="corners"`: the centre ray and the 8 corner rays). Judged on simulator GT only; never an actor or latch input |
| SAFE_MISS | (0.70, 0.85] m hold, only when not closing (§27) | none |
| Relative speed, FINAL mode, latch, detection share | part of the rule | not part of the rule |
| CRASH, TARGET_COLLISION (centre ≤0.30 m), OUT_OF_BOUNDS, TIMEOUT | §21.1, §25 | unchanged |
| Contact flag, centre distance in (0.30, 0.40] m | reported only (§24, §25) | unchanged |
| STOP-HOLD latch | ON | OFF: `PlannerConfig(stop_hold_latch=False)` |
| Rule stop d* = 0.60 m | the success entry distance | not a success condition |
| Reward | `legacy` | `simple_v1`; the SEARCH arm of the search-reward DEV run uses `simple_search_v1` (D-2026-12-08-2) |

- **Code defaults are unchanged on purpose** (D-2026-12-07-3), so recorded runs and their reproduction tests keep
  their meaning: `OutcomeConfig.success_rule="follow"`, `RewardConfig.reward_version="legacy"`,
  `PlannerConfig.stop_hold_latch=True`. A new run therefore sets `success_rule="watch_v1"`, `watch_los="corners"`,
  its `reward_version` and `stop_hold_latch=False` explicitly, as the committed plans do
  (`docs/evidence/vnext_2026-11-30/student_imitation/PLAN_WATCH_V1_TRAIN_2026-12-07.md`, *Arm W*;
  `docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.json`, `common` and `arms`).
- **Comparisons.** watch_v1 success rates are not compared with STOP-HOLD success rates. Comparisons across the
  change use the same episodes re-judged under both rules, or CRASH and TARGET_COLLISION only (D-2026-12-07-2).
- **Formulas and evidence.** Rule and reward formulas: the watch_v1 training plan above. Latch ON/OFF paired
  evaluation: `docs/evidence/vnext_2026-11-30/student_imitation/RESULT_WATCH_V1_EVAL_2026-12-07.md`. The old line:
  `POSTMORTEM_STOP_HOLD_TASK_2026-12-07.md` in the same folder.

### 29.2 Collision bar (D-2026-12-09-1)

- **New vNext plans.** The hard last line is the combined collision rate, CRASH plus TARGET_COLLISION, ≤10 % at each
  density; a rate equal to the bar passes. This corrects the reading of D-2026-12-08-3 recorded in §28, which changed
  only the TARGET_COLLISION bar and kept the obstacle bars.
- **Reporting.** Every result reports collisions split by what was hit: the target, static obstacles, the floor or
  ceiling, and moving obstacles, as far as the records distinguish them, each with counts and rates. The bench
  computes one crash clearance, the minimum over static surfaces and moving obstacles, so the class is lost; recording
  it is a code follow-up of D-2026-12-09-1, due before the next GPU run.
- **Recorded bars.** Committed plans, preregistrations and results keep the bars they recorded. The search-reward DEV
  run keeps its A2 label (SEARCH CRASH ≤2 % and TARGET_COLLISION ≤10 % per density); its results record also reports
  the combined reading and the split.
- **Open.** Whether the per-class obstacle criteria listed under *Unchanged* in §28 still apply next to the combined
  bar is a user question. Until it is answered, a new plan states every bar it uses.

### 29.3 Outcome terms

| Term | Meaning in vNext | Not to be confused with |
|---|---|---|
| TARGET_COLLISION (TC) | centre distance ≤0.30 m to the target drone; a failure that ends the episode (§25) | "target contact(s)" in some records, which means TC (for example the k24 result) |
| contact flag | centre distance in (0.30, 0.40] m; reported only, never a failure (§24, §25) | TC; the 0.40 m CONTACT outcome of §21.1, which §24 retired |
| CRASH | an obstacle collision: bars, trees, floor, ceiling, walls (§21.1), and the moving obstacles the bench includes | Policy F's crash, which also counted leaving the arena |
| SAFE_MISS | `follow` only (§27) | absent under watch_v1 |
| capture | not a vNext term | Policy F's capture, a distance below 0.5 m that ended the episode |
| DEV run | a run under a run plan, labelled DEV; no gate claim (D-2026-12-01-4) | a judgement run, which needs a committed preregistration and an independent review (D-2026-12-01-4) |

### 29.4 Path aliases of this spec

`WT` (header) named the `camonly/s2b` worktree, removed on 2026-12-04 (`docs/cleanup/repo_cleanup_2026-12-04.md`).
The tracked files it cites are read at `b2b2c64`, the commit `vnext/dev` was created from (D-2026-11-30-1):
`git show b2b2c64:<path>`. Its untracked run folders moved to
`/home/fair/workspaces/aerial_gym_ws/worktree_preserved_20261204/MOTAR-camonly-s2b/`. `FD` is
`field_data/oakd_2026-11-26` in this worktree.

### 29.5 Gateway horizontal clamp (D-2026-12-09-2)

The ROS 1 gateway (§21.8, `ros1/motar_vnext_ros/scripts/cmd_gateway.py`) clamps |v_xy| at 2.0 m/s by default, the
simulation cap; a launch lowers it with `~vxy_max` (`launch/sitl_r250.launch` sets 1.5 m/s).
`tests/test_vnext_gateway_caps.py` ties the gateway defaults to the simulation caps. This note does not authorise
flight.
