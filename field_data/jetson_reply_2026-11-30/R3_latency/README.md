# R3-1 지연 원자료 (11-26 13:40 UTC, v2 GPU, 1,200 s)

- **실행 정보:** 그림자 모드, 런타임 31a71ad, 재투영 GPU, torch 1스레드, CAM-S2a 계약. 결과는 PX4로 보내지 않았습니다.
- 요약 수치(촬영→결과 p50 153.7 / p95 185.2 ms)는 이 자료에서 나왔습니다.
- 11-26과 11-27에 다른 그림자 실행은 없습니다. 같은 날 앞선 CPU 실행 3개(v1, 1단계)는 필요하시면 같은 형식으로 보내겠습니다.

## 시계
- **기준:** 모든 시각은 Jetson의 ROS 시간 = 시스템 시계(UTC epoch, 초)입니다. sim time은 쓰지 않았습니다.
- **촬영 시각:** OAK-D 장치 시각입니다. depthai 드라이버가 호스트 시계와 맞춘 값을 ROS 시간으로 바꿉니다.
- **수신 시각:** 구독 콜백에서 읽은 `rospy.get_time()`입니다.
- 둘 다 같은 시계 기준입니다. 같은 기준인지는 다음 두 결과로 확인했습니다.
  - 컬러 촬영→수신이 p50 73.5 ms로 항상 양수입니다.
  - 마지막 수신→계산 시작이 최소 −0.7 ms입니다. 재구성 오차 1 ms 안입니다.

## 파일
| 파일 | 내용 |
|---|---|
| `steps_abs_20261126_224010.csv` | **스텝별 절대 시각**(`latency_steps_export.py`로 재구성). capture_s(그 스텝 입력 중 가장 오래된 촬영 = 제안 stamp), tick_s(계산 시작), result_s(런타임 결과), publish_s(발행), rgb/depth 촬영 시각과 Jetson 도착 시각, 구간별 ms |
| `live_20261126_224010/steps.csv` | 원본 스텝 로그(상대 시간). `wall_s`는 발행 직전 시스템 시각 |
| `live_20261126_224010/arrivals.csv` | 원본 메시지별 촬영 stamp → 수신 시각(컬러, 깊이, odom 107,927개) |
| `live_20261126_224010/timesync_status.csv` | Jetson↔PX4 MAVLink TIMESYNC 왕복 |
| `live_20261126_224010/tegrastats.log`, `meta.json`, `summary.md` | 부하 기록, 실행 설정, 요약 |
| `latency_probe.py`, `latency_steps_export.py` | 측정 코드와 재구성 코드 |

## 재구성에 대해
- 이 실행의 원본 로그에는 상대 시간만 있습니다. 그래서 절대 시각을 다시 계산했습니다.
  - capture_s = wall_s − capture_to_publish
  - tick_s = capture_s + input_age_at_tick
  - result_s = capture_s + latency_to_result
- 오차는 1 ms 미만입니다.
- rgb와 depth의 짝은 `match_note`에 적었습니다. 사례 수는 다음과 같습니다.
  - rgb가 먼저: 8,490
  - depth가 먼저: 2,490
  - 같은 stamp: 917
  - 짝 불명: 93
- 컬러와 깊이 stamp는 p50 8.4 ms 차이가 납니다. 드라이버 동기화가 꺼져 있어 30 Hz에서 서로 엇갈리기 때문입니다.
- 11-30부터 측정 도구가 이 열들을 직접 기록합니다(rgb_capture_s, depth_capture_s, rgb_receipt_s, tick_s, result_s, publish_s). 다음 그림자 실행(S3-W)부터는 재구성이 필요 없습니다.
