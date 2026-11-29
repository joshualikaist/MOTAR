# PX4 펌웨어 재설치 뒤 파라미터 비교 (2026-11-25 18:51)

- 비교: `data/px4/px4_params_20261124_025210.params`(v1.17.0, 11-24) → `data/px4/px4_params_20261125_185125.params`(재설치 뒤)
- 방법: 읽기 전용 백업(`docker/px4_param_backup.sh`). 파라미터를 쓰지 않았고, 시동이나 명령도 보내지 않았다.
- 펌웨어 버전: FC가 AUTOPILOT_VERSION에 답하지 않아 직접 확인하지 못했다. 파라미터 이름 1093개가 11-24와 완전히 같아서 **같은 v1.17.0일 가능성이 높다** [추정].
- 66개 값이 다르다. 아래 B만 바뀐 것이 아니라 **11-23(v1.14.3) 때의 레이서 설정이 거의 돌아왔다.**

## A. VIO 사용이 꺼짐 — Position 모드와 정책 비행이 불가능
| 파라미터 | 11-24 | 지금 | 영향 |
|---|---|---|---|
| EKF2_EV_CTRL | 11 (VIO 위치·속도·yaw 사용) | **0 (VIO 안 씀)** | PX4가 VIO를 무시한다. 위치 추정이 없다 |
| EKF2_HGT_REF | 3 (VIO 높이) | 1 (GPS 높이) | 실내에는 GPS가 없다 |
| EKF2_GPS_CTRL | 0 | 7 (GPS 사용) | 실내 GPS 없음 |
| EKF2_EV_DELAY | 15 ms | 0 | VIO 지연 보정 없음 |
| EKF2_MAG_TYPE | 5 (지자기 안 씀) | 0 (자동, 사용) | 실내 철골 때문에 방향이 틀어질 수 있다 |
- **Stabilized 수동 비행은 영향이 없다**(자세만 씀).
- **Position 모드(실험 C), 그림자 모드, 정책 비행은 A를 11-24 값으로 되돌려야 가능하다.**

## B. 에어프레임과 조종 성향이 레이서로 바뀜 — 비행 느낌이 다르다
| 파라미터 | 11-24 | 지금 |
|---|---|---|
| SYS_AUTOSTART | 4001 (Generic Quadcopter) | **4050 (Generic 250 Racer)** |
| MC_ROLLRATE_MAX / PITCHRATE_MAX | 220 °/s | **1600 °/s** |
| MC_YAWRATE_MAX | 200 °/s | **1000 °/s** |
| MC_ROLL_P / PITCH_P | 4.0 | 8.0 |
| MC_YAW_P | 2.8 | 4.0 |
| MC_ROLLRATE_P / PITCHRATE_P | 0.15 | 0.08 |
| MC_ROLLRATE_D / PITCHRATE_D | 0.003 | 0.001 |
| MC_ROLLRATE_I | 0.20 | 0.25 |
| IMU_GYRO_CUTOFF / IMU_DGYRO_CUTOFF | 40 / 20 Hz | 90 / 50 Hz |
| MPC_MAN_TILT_MAX | 35° | **60°** (Stabilized에서 스틱을 끝까지 밀면 60° 기울어짐) |
| MPC_THR_HOVER | 0.25 | 0.50 (MPC_USE_HTE 1이라 비행 중 자동 추정) |
| MPC_Z_VEL_MAX_DN | 1.5 m/s | 3.0 m/s |
| THR_MDL_FAC | 0.0 | 0.3 |
| SDLOG_PROFILE | 1 | 19 |
- 11-23(v1.14.3) 백업도 4050이고 이득, 필터, 기울기, 호버 추력이 지금과 같았다. 2024-12 비행 로그도 이 설정 시절일 가능성이 있다 [미확인].

## C. 모터 출력 배선 순서가 또 바뀜 — **프로펠러 달기 전 반드시 확인**
| 출력 | 11-23 (v1.14.3) | 11-24 (v1.17.0) | **지금** |
|---|---|---|---|
| AUX1 | Motor 1 | Motor 1 | **Motor 4** |
| AUX2 | Motor 2 | Motor 4 | **Motor 1** |
| AUX3 | Motor 4 | Motor 2 | Motor 2 |
| AUX4 | Motor 3 | Motor 3 | Motor 3 |
| PWM 범위 | 1100~1900, 400 Hz | 1000~2000, TIM -4 | 1100~1900, 400 Hz |
- 모터 배치(CA_ROTOR0~3 위치와 회전 방향)는 세 번 모두 같다. **같은 배선에서 출력 순서가 세 번 달랐으니 맞는 것은 하나뿐이다.**
- 순서가 틀리면 이륙하는 순간 뒤집힌다.
- **비행 전에 연구실(조종사)이 프로펠러 없이 QGC 모터 시험으로 순서와 회전 방향을 확인해야 한다.** Jetson은 모터 명령을 보내지 않는다.
- QGC는 USB가 아니라 텔레메트리로 연결하거나, MAVROS를 끈 뒤에 연결한다.
- PWM 범위가 바뀌었으므로 ESC 보정이 이 범위와 맞는지도 연구실이 확인한다.

## D. 좋아지거나 영향 없는 것
| 파라미터 | 내용 |
|---|---|
| BAT1_V_CHARGED 4.05 → **4.20** | 이제 PX4의 %가 실제에 가깝다. 모니터 경고는 계속 전압으로 판단한다 |
| BAT1_V_DIV 18.673 → 18.546 | 전압 측정 보정(약 0.7% 차이) |
| CAL_ACC0/1, CAL_GYRO0/1, CAL_MAG0 | 센서 보정을 새로 함 (재설치 뒤 정상) |
| COM_FLIGHT_UUID, LND_FLIGHT_T_LO | 비행 횟수·시간 카운터 |

## E. 바뀌지 않은 안전 설정 (확인함)
NAV_RCL_ACT 2, COM_RC_LOSS_T 0.5, NAV_DLL_ACT 0, COM_LOW_BAT_ACT 0, COM_DISARM_PRFLT 10, RC_MAP_FLTMODE 6
(FLTMODE1 Offboard / 4 Position / 6 Stabilized), RC_MAP_KILL_SW 5, MPC_YAWRAUTO_MAX 60, SENS_BOARD_ROT 0,
EKF2_BARO_CTRL 1, EKF2_RNG_CTRL 1, EKF2_OF_CTRL 1, EKF2_EVP_GATE 5, COM_ARM_WO_GPS 1.

## Jetson 쪽에서 맞춘 것
- `scripts/8_record_handheld.sh`: PX4 위치(`/mavros/local_position/odom`)가 없어도 녹화한다. VIO 위치와 PX4 IMU는 그대로 저장한다.
- `tools/px4_live_monitor.py`: 배터리 % 설명을 바꿨다. 경고는 그대로 전압으로 판단한다.
- `reports/2026-11-25_yaw_limit_answer_to_training.md`: MC_YAWRATE_MAX 1000 °/s를 반영했다.
- **PX4 파라미터는 바꾸지 않았다.** A를 되돌리는 것과 B·C를 유지할지는 사용자와 연구실의 결정이다.

## F. 되돌림 (2026-11-25 18:59~19:03, 사용자 승인)
`docker/px4_param_set.sh`로 하나씩 바꾸고, 바꿀 때마다 FC에서 다시 읽어 확인했다. 기록은 `data/px4/param_changes.log`에 있다.
| 파라미터 | 재설치 뒤 | 지금 (= 11-24) |
|---|---|---|
| EKF2_EV_CTRL | 0 | 11 |
| EKF2_GPS_CTRL | 7 | 0 |
| EKF2_HGT_REF | 1 | 3 |
| EKF2_EV_DELAY | 0 | 15.0 |
| EKF2_MAG_TYPE | 0 | 5 |
- 바꾸기 뒤 전체 백업은 `px4_params_20261125_190333.params`다. 바꾸기 전 백업과 비교하면 **이 5개만** 다르다(비행 횟수 카운터 제외).
- EKF2_EV_DELAY는 처음 두 번 거부됐다. 첫 번째는 현재 값 표기(`0` / `0.0`)가 달라서 안전장치가 멈췄고, 두 번째는 정수 `15`라 FC가 받지 않았다. 세 번째에 `15.0`으로 성공했다.
- B(레이서 설정)와 C(모터 출력 순서)는 바꾸지 않았다. 연구실 결정 사항이다.
- **다음에 켤 때 FC 전원을 한 번 껐다 켠다.** 그다음 `7_status.sh`에서 `/mavros/local_position/pose`가 30 Hz로 나오는지(PX4가 VIO를 다시 쓰는지) 확인한다.

## G. 레이서 조종 설정을 일반 쿼드(11-24) 값으로 되돌림 (2026-11-25 19:10~19:15, 사용자 결정)
- 이유: 정책은 일반 쿼드 기준으로 학습했다. 250 레이서 성향이 아니다.
- 바꾼 17개(전부 FC에서 다시 읽어 확인함):
  - 회전 상한: MC_ROLLRATE_MAX 220, MC_PITCHRATE_MAX 220, MC_YAWRATE_MAX 200
  - 자세 이득: MC_ROLL_P 4.0, MC_PITCH_P 4.0, MC_YAW_P 2.8
  - 각속도 이득: MC_ROLLRATE_P/PITCHRATE_P 0.15, MC_ROLLRATE_D/PITCHRATE_D 0.003, MC_ROLLRATE_I 0.2
  - 필터: IMU_GYRO_CUTOFF 40, IMU_DGYRO_CUTOFF 20
  - 조종 한계: MPC_MAN_TILT_MAX 35, MPC_THR_HOVER 0.25, MPC_Z_VEL_MAX_DN 1.5, THR_MDL_FAC 0
- 바꾼 뒤 전체 백업: `px4_params_20261125_191528.params`. 재설치 직후와 비교하면 F절 5개와 이 17개, 합계 22개만 다르다.
- **11-24와 아직 다른 것 (일부러 유지):**
  | 항목 | 이유 |
  |---|---|
  | PWM_AUX_FUNC1/2, PWM_AUX_MIN/MAX 1~4, PWM_AUX_TIM1 | 모터 출력은 바꾸지 않는다(사용자 결정). 연구실이 프로펠러 없이 모터 순서·방향·ESC 범위를 확인한다 |
  | SYS_AUTOSTART 4050 | 바꾸고 재부팅하면 에어프레임 기본값이 다시 깔려, 모터 출력이나 위 값이 바뀔 수 있다. 실제 조종 값은 위에서 직접 지정했다 |
  | CAL_ACC/GYRO/MAG | 재설치 뒤 새로 한 센서 보정. 새 값이 맞다 |
  | BAT1_V_CHARGED 4.20, BAT1_V_DIV | 더 정확함 |
  | SDLOG_PROFILE 19 | 로그를 더 많이 남김. 분석에 도움 |
- 주의: 11-24 일반 이득은 이 기체에서 **실제 비행한 적이 없다**(11-24에는 프로펠러 없는 지상 시험만 했다). 첫 호버에서 떨림(진동)을 잘 본다.

## H. 출력 신호 방식 (2026-11-26 02:33, 사용자 승인)
- Pixhawk 6C(보드 56, PX4 v1.17.0 `boards/px4/fmu-v6c/src/timer_config.cpp`)에서 출력과 타이머 그룹은 다음과 같다.
  - AUX1~4 = Timer1 = **PWM_AUX_TIM0**
  - AUX5~6 = Timer4 = PWM_AUX_TIM1
  - AUX7~8 = Timer5 = PWM_AUX_TIM2
- **모터(AUX1~4)는 재설치 전후 모두 PWM_AUX_TIM0 = -4 (DShot300)였다.** 따라서 PWM_AUX_MIN/MAX(1100~1900)는 모터에 쓰이지 않는다.
- 재설치로 바뀐 PWM_AUX_TIM1(AUX5~6, 사용하지 않는 출력)을 11-24처럼 400 → -4로 되돌렸다. 바꾼 뒤 백업 `px4_params_20261126_023342.params`에서 이 값만 달라졌다.
- 반복되던 경고음은 FC 메시지가 없었고, 사용자가 모터 커넥터를 다시 꽂은 뒤 멈췄다. **원인은 신호 방식이 아니라 커넥터 접촉으로 보인다.** 비행 전 모터 시험에서 같이 확인한다.
- 적용하려면 FC를 재시작한다(배터리를 뺐다 꽂기).
