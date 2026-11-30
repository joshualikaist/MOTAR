# R2 PX4 설정 (비행 전 기준선, 2026-11-30)

- **펌웨어:** PX4 **v1.17.0** 공식(0x011100ff), git d6f12ad1c4, Holybro Pixhawk 6C(FMUv6C)
  - 읽은 시각: 2026-11-30 14:55
  - 읽은 방법: MAVROS sys_status + command만 켜고 AUTOPILOT_VERSION 요청(읽기 전용)
- **파라미터:** `px4_params_20261130_145641.params`(1,093개, QGC 형식)
  - 11-26 07:02 백업(`px4_params_20261126_070248.params`)과 비교하면 8개가 다릅니다.
  - CAL_ACC0/1_X/Y/ZOFF 6개: PX4가 시동을 끌 때 가속도 오프셋을 스스로 저장한 값입니다(11-26 로그 74의 "offset committed").
  - COM_FLIGHT_UUID, LND_FLIGHT_T_LO: 비행 횟수와 시간 카운터
- **파라미터 변경 이력:** `param_changes.log`. 모두 사용자와 연구실이 승인했고, 전후 백업이 있습니다.
- **`ver all`:** 아직 없습니다. 비행 세션 날 MAVROS를 끄고 QGC MAVLink 콘솔로 받아서 그대로 붙이겠습니다.

## 주요 값 (현재)
| 구분 | 값 |
|---|---|
| 기체 | SYS_AUTOSTART 4050, 쿼드 X, AUX1~4 DShot300(PWM_AUX_TIM0 −4), AUX FUNC 104/101/102/103 |
| 자세 제어 | MC_ROLL_P/PITCH_P 4.0, MC_YAW_P 2.8, rate P 0.15 / I 0.2 / D 0.003(roll·pitch), yaw rate P 0.2 / I 0.1, MC_AIRMODE 0 |
| 각속도 상한 | MC_ROLLRATE_MAX / PITCHRATE_MAX 220 °/s, MC_YAWRATE_MAX 200 °/s |
| 필터 | IMU_GYRO_CUTOFF 40 Hz, IMU_DGYRO_CUTOFF 20 Hz, IMU_GYRO_RATEMAX 800 Hz |
| 위치 제어 | MPC_XY_P 0.95, MPC_XY_VEL_P/I/D_ACC 1.8 / 0.4 / 0.2, MPC_Z_P 1.0, MPC_Z_VEL_P_ACC 4.0 |
| 수동 모드 한계 | MPC_POS_MODE 4, MPC_VEL_MANUAL 10 m/s, MPC_ACC_HOR 3, MPC_ACC_HOR_MAX 5, MPC_JERK_MAX 8, MPC_MAN_TILT_MAX 35°, MPC_TILTMAX_AIR 45°, MPC_MAN_Y_MAX 150 °/s, MPC_Z_VEL_MAX_UP 3 / DN 1.5 m/s |
| 추력 | MPC_THR_HOVER 0.25, MPC_USE_HTE 1, THR_MDL_FAC 0 |
| EKF2 | EV_CTRL 11(수평 위치 + 높이 + yaw), HGT_REF 3(vision), EV_DELAY 15 ms, GPS_CTRL 0, BARO_CTRL 1, MAG_TYPE 5(안 씀), RNG_CTRL 1, OF_CTRL 1, EV 잡음 0.1 |
| 로그 | **SDLOG_PROFILE 19 = 기본 + estimator replay + high rate**, SDLOG_MODE 0(시동부터 시동 끌 때까지) |
| 배터리 | BAT1_N_CELLS 4, V_CHARGED 4.2, V_EMPTY 3.6, CAPACITY −1(미설정) |
| 비행 모드 | RC_MAP_FLTMODE 6, 슬롯 1 Offboard(쓰지 않음) / 4 Position / 6 Stabilized, NAV_RCL_ACT 2(GPS가 없어 실제로는 착륙) |

## 지금까지의 실제 로그
- **2024-12-30 로그 04, 05:** 연구실의 예전 비행입니다. v1.14.3이었고, 호버 추력은 약 0.287이었습니다. 11-23 패키지로 보냈습니다.
- **11-26 로그 74~77:** 지상 시동과 이륙 시도입니다. 이륙 직후 중단했습니다. 11-26 야외 패키지로 보냈습니다.
- **v1.17.0에서 성공한 비행은 아직 없습니다.**
