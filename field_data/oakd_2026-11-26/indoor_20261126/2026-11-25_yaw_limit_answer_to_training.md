# Jetson 측 → 학습 측: yaw 회전 상한 질문에 대한 답 (2026-11-25)

상태 표기: MEASURED(직접 측정) / FROM_SOURCE(소스 코드 확인) / DESIGN(설계만, 미구현) / NOT_MEASURED(미측정)

## 0. 결론 먼저
- **실기체 PX4 버전은 v1.14.x가 아니라 v1.17.0이다.** 연구실이 2026-11-24에 v1.14.3에서 올렸다.
- **offboard yaw_rate 명령에는 MPC_YAWRAUTO_MAX(60 °/s)가 적용되지 않는다.** [FROM_SOURCE]
  - offboard에서 실제로 걸리는 제한은 자세 제어기의 MC_YAWRATE_MAX뿐이다. 11-24 값은 200 °/s다. 11-25 재설치로 1000 °/s가 됐다가, 같은 날 **200 °/s로 되돌렸다**.
  - 따라서 60 °/s는 PX4가 지켜 주는 값이 아니다. **학습에 쓴 상한과 같은 값으로 우리 쪽(PHASE 7 안전 필터)에서 직접 잘라야 한다.**
- Jetson 측 권고: **CAM-S2b는 60 °/s를 유지한다.** 조건은 아래 두 가지다.
  - 손에 든 회전 시험에서 VIO가 90 °/s까지 버틸 것(1.5배 여유)
  - 전체 지연 p95가 0.25 s 이하일 것
  - 둘 중 하나라도 실패하면 45 °/s로 낮춘다.

## 0.1 추가 (2026-11-25 저녁): FC 펌웨어 재설치 뒤 파라미터가 바뀜
- 새 백업: `px4_params_20261125_185125.params`. 66개 값이 달라졌다.
- 에어프레임이 4001(일반 쿼드)에서 **4050(Generic 250 Racer)**으로 바뀌었다.
- 회전 상한이 크게 올랐다: MC_ROLLRATE_MAX·MC_PITCHRATE_MAX 1600 °/s, **MC_YAWRATE_MAX 1000 °/s**.
- **같은 날 저녁, 사용자 결정으로 조종 설정 17개를 11-24 일반 쿼드 값으로 되돌렸다**(MC_YAWRATE_MAX 200 °/s, 이득과 필터 포함). 그래서 아래 1.2 표가 다시 현재 값이다.
- 어느 쪽이든 PX4 상한(200 °/s)은 학습 상한(60 °/s)보다 크다. 학습 상한은 우리 쪽에서 반드시 잘라야 한다.

## 1. offboard에서 yaw rate가 어디서 제한되는가

### 1.1 PX4 v1.17.0 소스 경로 [FROM_SOURCE, 태그 v1.17.0, GitHub PX4/PX4-Autopilot]
| 단계 | 파일:줄 | 하는 일 | 제한 |
|---|---|---|---|
| MAVLink 수신 | `src/modules/mavlink/mavlink_receiver.cpp:1116` | `SET_POSITION_TARGET_LOCAL_NED.yaw_rate` → `trajectory_setpoint.yawspeed` | 없음 |
| 위치 제어 | `src/modules/mc_pos_control/PositionControl/PositionControl.cpp:105` | yawspeed 저장. `:116`에서 NaN이면 0, yaw NaN이면 현재 yaw | 없음 |
| 위치 제어 출력 | `PositionControl.cpp:269` | `vehicle_attitude_setpoint.yaw_sp_move_rate = yawspeed` | 없음 |
| 자세 제어 입력 | `src/modules/mc_att_control/mc_att_control_main.cpp:316` | `setAttitudeSetpoint(q_d, yaw_sp_move_rate)` | 없음 |
| 자세 제어 | `src/modules/mc_att_control/AttitudeControl/AttitudeControl.cpp:104-105` | yawspeed를 피드포워드로 더함 (세계 z축 → 기체 좌표) | — |
| **자세 제어 출력** | `AttitudeControl.cpp:109-110` | `rate_setpoint`를 `_rate_limit`로 자름 | **MC_YAWRATE_MAX** |
| 상한 값 설정 | `mc_att_control_main.cpp:97-98` | `_rate_limit = (MC_ROLLRATE_MAX, MC_PITCHRATE_MAX, MC_YAWRATE_MAX)` | 200 °/s (11-24), 1000 °/s (11-25) |

- **MPC_YAWRAUTO_MAX가 쓰이는 곳:** `src/modules/mc_pos_control/MulticopterPositionControl.cpp:210`의 `_goto_control`(goto_setpoint)뿐이다.
- 같은 파일 `:431-432`를 보면, trajectory_setpoint(offboard)가 들어오는 동안에는 goto 제어를 쓰지 않는다.
- 그 밖에 auto 모드(미션, RTL 등)의 FlightTask에서 쓰인다. offboard 경로에는 없다.
- v1.14.3도 같다. `AttitudeControl.cpp:106`에서 MC_YAWRATE_MAX로만 자른다.

### 1.2 실기체 파라미터 [MEASURED, MAVROS 파라미터 전체 백업 `px4_params_v1.17_20261124_025210.params`, CSV 형식 "이름,값"]
| 파라미터 | 값 |
|---|---|
| MPC_YAWRAUTO_MAX | 60.0 °/s (offboard에는 적용 안 됨) |
| MPC_YAWRAUTO_ACC | 20.0 °/s² |
| MC_YAWRATE_MAX | **200.0 °/s** (11-24) → **1000.0 °/s** (11-25 재설치 뒤) |
| MC_YAWRATE_P / I / D / K / FF | 0.20 / 0.10 / 0.0 / 1.0 / 0.0 |
| MC_YAW_P | 2.8 |
| MC_YAW_WEIGHT | 0.4 |
| MPC_MAN_Y_MAX | 150.0 °/s |
| MC_ACRO_Y_MAX | 100.0 °/s |

- QGC 형식 파일이 아니라 MAVROS로 받은 전체 파라미터 CSV다(QGC를 USB로 연결하지 않는 규칙 때문).

### 1.3 PX4 버전
- 2026-11-23: Flight software `010e03ff` = **v1.14.3**, git `1dacb4cd`. 출처는 `px4_version_20261123.txt` [MEASURED].
- 2026-11-24 연구실 업그레이드 뒤: **v1.17.0** [MEASURED, Phase 5 재시험 보고서].
  - MAVROS의 AUTOPILOT_VERSION 요청은 응답이 없었다.
  - `ver all` 출력은 NOT_MEASURED다. nsh는 QGC MAVLink 콘솔이 필요하다. 텔레메트리 무선 연결로 받을 수 있다.

### 1.4 우리 쪽 명령 형식
| 항목 | 내용 | 상태 |
|---|---|---|
| 현재 | **PX4로 명령을 보내는 경로가 없다.** MAVROS 플러그인 목록에 setpoint 계열이 없어서 Offboard 전환이 거부된다 | MEASURED |
| PHASE 7 계획 토픽 | `/mavros/setpoint_raw/local`, `mavros_msgs/PositionTarget` | DESIGN |
| PHASE 7 계획 좌표 | coordinate_frame `FRAME_LOCAL_NED` (MAVROS가 ENU→NED 변환) | DESIGN |
| PHASE 7 계획 type_mask | **1507** = 무시 PX, PY, VZ, AFX, AFY, AFZ, YAW. 쓰는 값은 vx, vy(최신 요로 한 번 회전), z 위치(1.5 m), **yaw_rate** | DESIGN |
| yaw 보내는 방식 | yaw 각도가 아니라 **yaw_rate**. 학습과 같다 | DESIGN |
| 우리 노드의 yaw 검사 | 계약 상한(receipt NAVRL_YAW_RATE_MAX)을 넘는 제안은 `OUT_OF_CONTRACT_COMMAND`로 거부한다(`session.py:457`). 자르는 것이 아니라 거부다 | 코드 확인 |
| MAVROS의 yaw 제한 | 없음 | 코드 확인 |
| PHASE 7 안전 필터 | 학습 상한과 같은 값으로 clamp | DESIGN |

### 1.5 SITL·벤치 시험
- **SITL:** NOT_MEASURED.
  - Jetson(aarch64)에서 PX4 SITL을 빌드하면 비행 배터리를 오래 쓴다.
  - 학습 측 x86 PC에서 v1.17.0 SITL + 위 파라미터 파일로 하기를 권한다(같은 결과가 나올 것으로 본다).
  - 소스 경로가 위와 같아서, 예상은 30·60·90·120 °/s가 모두 그대로 통과하는 것이다. 이는 **예상이며 측정값이 아니다.**
- **실기체 벤치(프롭 없이 offboard 명령):** 하지 않는다.
  - 실기체에 시동과 명령을 보내는 일이라 Jetson 측 안전 규칙(연구실 승인 전 금지)에 걸린다.
  - MAVROS setpoint 플러그인도 아직 없다.

## 2. 지연 시간
| 구간 | 값 | 상태 |
|---|---|---|
| OAK-D 촬영 → Orin 도착 (깊이, 설정 D) | p50 약 77 ms | MEASURED (2026-11-23 카메라 설정 시험, 장치 시각은 depthai가 호스트 시계로 맞춘 ROS stamp) |
| 촬영 → 제안 publish (CAM-K2 런타임, 208×156) | 115~190 ms | MEASURED (PHASE 6, 부하에 따라 다름) |
| 런타임 v1 (CAM-S2, 624×468 재투영) 구간별 | — | NOT_MEASURED (노드를 v1로 바꾸는 중) |
| publish → PX4 수신 | — | NOT_MEASURED (PX4로 보내는 경로가 아직 없음) |
| latency guard에 걸린 비율 | — | NOT_MEASURED |
- 그림자 모드 1,000스텝 기록은 노드를 런타임 v1로 바꾼 뒤 하겠다.
- 그림자 모드에서는 publish → PX4 수신을 잴 수 없다. 이 구간은 PHASE 7에서 잰다.

## 3. 카메라 노출 시간
- NOT_MEASURED.
- 지금 ROS 드라이버는 프레임별 노출을 토픽으로 내보내지 않는다. 별도 depthai 스크립트로 재야 한다(드라이버와 동시 사용 불가).
- 자동 노출이다(드라이버 기본값, 설정 파일에 수동 노출 없음).

## 4. (선택) VIO 빠른 회전 시험
- 계획: 기체를 손에 들고(프롭 없음, 시동 없음) 한 바퀴를 8·6·4·3초에 돈다(약 45·60·90·120 °/s).
- 실제 회전 속도는 IMU로 잰다.
- 한 바퀴 뒤 같은 자리로 돌아왔는지(위치 오차)와 추적 실패·발산을 본다.
- 결과는 측정 뒤 보낸다. 지금은 NOT_MEASURED다.
