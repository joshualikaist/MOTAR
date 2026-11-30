# 구간별 지연 (실험 E, 2026-11-26 13:40:18, CAM-S2a)

- 체크포인트 9fc9dfb7edfc..., 런타임 (MOTAR-camonly_31a71ad), 재투영 장치 CUDA (warm-up [1.5571, 0.0407, 0.0436, 0.0461, 0.0393] s), torch 스레드 1, 세션 나이 상한 0.25 s, 원본 624×468 (축소 없음)
- 측정 스텝 11992개 (전체 틱 12010개), 기체 책상 위 수평 정지

| 구간 | median / p95 / max (ms) | 표본 | 상태 |
|---|---|---|---|
| ① 촬영 → Jetson 도착 (컬러) | 73.9 / 77.8 / 267.1 | 35960 | MEASURED (header.stamp → 노드 수신 ROS 시각) |
| ① 촬영 → Jetson 도착 (깊이) | 62.2 / 80.3 / 268.0 | 35969 | MEASURED (header.stamp → 노드 수신 ROS 시각) |
| 참고: PX4 위치(odom) 발행 → 도착 | 19.4 / 45.8 / 202.3 | 35998 | MEASURED (header.stamp → 노드 수신 ROS 시각) |
| 메시지 변환(디코드) | 5.7 / 6.9 / 15.5 | 11992 | MEASURED |
| ② 탐지 (`_detect_rgbd`) | 2.7 / 3.7 / 13.7 | 11992 | MEASURED |
| ③ 재투영 (`preprocess`: 624×468 → 312×234 + 필터) | 39.3 / 43.4 / 74.0 | 11992 | MEASURED |
| 관측 생성 전체 (`observe`, ② 포함) | 13.7 / 18.6 / 227.5 | 11992 | MEASURED |
| ④ 정책 추론 (`deterministic_actions`, CPU) | 9.3 / 12.1 / 122.9 | 11992 | MEASURED |
| 런타임 한 스텝 전체 (`step`) | 69.1 / 74.3 / 280.1 | 11992 | MEASURED |
| 촬영 → 결과 (세션 latency_s) | 153.7 / 185.2 / 366.4 | 11992 | MEASURED |
| ⑤ 추론 → 제안 발행 (`publish`) | 0.0 / 0.0 / 0.4 | 11990 | MEASURED |
| 촬영 → 제안 발행 | 154.3 / 185.9 / 224.6 | 11990 | MEASURED |
| ⑥ 발행 → PX4 수신 (대용: MAVROS TIMESYNC 왕복 시간 Jetson↔PX4 USB) | 4.7 / 10.6 / 13.7 | 12093 | MEASURED 왕복값. 편도는 약 절반. 실제 setpoint 경로는 NOT_MEASURED (PX4로 명령을 보내지 않음) |

- 실제 제어 주기: 스텝 간격 median 0.10 s (10.00 Hz), 목표 0.1 s (10 Hz)
- 결과 코드: OK 11990, STALE_INPUT 18, RESULT_EXPIRED 2
- 0.25 s 제한에 걸려 버려진 비율: 0.0% (2 / 12010)
- 측정 중 CPU 평균 사용률 37% (8코어 평균, max 53%), GPU 21% (tegrastats 1206줄)
