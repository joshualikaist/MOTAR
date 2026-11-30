# R4 비행 중 VIO — 비행 세션에서 기록 [PENDING]

R2 비행과 같은 bag 하나에 다음을 함께 기록합니다(Jetson `scripts/14_flight.sh ... pos`).
- **VIO:** `/ov_msckf/odomimu`(약 400 Hz), `/ov_msckf/poseimu`(30 Hz), `/ov_msckf/points_msckf`
- **PX4:** `/mavros/local_position/odom`, `/mavros/local_position/pose`, `/mavros/imu/data`, `/mavros/state`, `/mavros/estimator_status`, `/mavros/battery`, `/mavlink/from`(RC, 모터 출력)
- **카메라:** `/oak/imu/data`, 컬러와 깊이 5 Hz(`/motar/rec/*`), camera_info, `/tf_static`
- **연결 노드:** `/motar/vio_bridge/status`. HOLD_RESET이나 점프 거부가 기록됩니다.
- `/mavros/setpoint_raw/*`: 없습니다. Jetson은 setpoint를 보내지 않습니다.

## 비행 전 확인
Position 비행 전에 연결 노드 상태가 `OK`인지, `/mavros/local_position/odom`이 20 Hz 이상인지 스크립트가 확인합니다. 11-26 야외 녹화는 연결 노드가 HOLD_RESET이어서 PX4 위치를 쓸 수 없었습니다.

## 지금까지의 VIO 기록 (손에 든 시험)
- 실내 걷기: 출발점 복귀 오차 0.25 m(약 37 m)
- 야외 걷기: 0.20 m와 0.37 m(95.8 m)
- 야외 제자리 회전: 0.73 m, 1.19 m 점프. 느린 회전 중에 생겼습니다.
- 11-26 03:50 발산 1회: 배터리 전압 급락과 같은 시각이었습니다.
