# R1 카메라 보정 (2026-11-30)

- **장치:** OAK-D-PRO-FF, mxid 1844301001BB850E00
  - 컬러: IMX378 고정 초점
  - 스테레오: OV9282 ×2, 기선 7.5 cm
  - IMU: BNO086
- **소프트웨어:** depthai-core 2.28.0, depthai-ros 2.10.3(ROS1 Noetic, 컨테이너 `vins:latest`), OpenVINS 2.7.0
- **dump 일시:** 2026-11-23 15:32

## 파일
| 파일 | 내용 |
|---|---|
| `oakd_eeprom_readCalibration.json` | `readCalibration()` 결과. 실제로 쓰이는 보정입니다 |
| `oakd_eeprom_readFactoryCalibration.json` | 공장 보정. 위 파일과 바이트까지 같습니다(사용자가 다시 보정한 적 없음) |
| `oakd_device_info.txt` | 센서, 모드, IMU 펌웨어, USB 속도 |
| `intrinsics_624x468_from_eeprom.json` | 설정 D(12MP, ISP 2/13 → 624×468) intrinsics를 EEPROM으로 계산한 결과와 계산 방법 |
| `camera_info_setting_D_*_DRIVER.yaml` | 드라이버가 내보내는 camera_info. **fx 500.47은 틀린 값입니다** |
| `driver_params/` | 드라이버 설정. 기본은 `oakd_400p.yaml`이고, 그 위에 `rgb43_624_align.yaml`(설정 D)을 덮어씁니다. `rgb43_624_align_ext.yaml`은 R6-2용 확장 시차, `oakd_ir_on.yaml`은 IR 투사기를 켤 때 씁니다 |
| `openvins_oakd_raw400/` | OpenVINS 설정 전체(estimator, IMU, IMU-카메라) |
| `body_T_cam_provisional_20261123.yaml` | 기체 중심(FC) 기준 카메라 위치 [ESTIMATED, 사진+자] |
| `vio_to_mavros.yaml` | VIO → PX4 연결 노드 설정(cam_T_imu 설계값, 점프 게이트) |
| `extrinsics_methodA.json`, `distortion_fit.json`, `imu_noise.json` | OpenVINS 외부·내부 파라미터를 만든 근거 |
| `mount_from_gravity_ESTIMATED.json` | 카메라와 FC의 상대 자세 추정(아래 3절) |

## 1. 624×468 intrinsics (R1-1 확인 결과)
- **EEPROM 원본:** 컬러는 3840×2160에서 보정되어 있습니다(fx 3079.79, fy 3078.52, cx 1903.63, cy 1163.73).
- **계산 방법:** 3840×2160 모드를 4056×3040 센서의 가운데를 같은 화소 크기로 잘라낸 영역으로 보고, 오프셋 (108, 440)을 더한 뒤 2/13을 곱했습니다.
- **결과:** **fx 473.81, fy 473.62, cx 309.48, cy 246.73.** 기체에서 쓰는 473.8 / 309.5 / 246.7과 0.2 px 안에서 일치합니다.
- **드라이버 값(500.47)이 틀린 이유:** 같은 K를 잘라내지 않고 크기만 바꿨기 때문입니다(3079.79 × 624/3840 = 500.47).
- **왜곡:** EEPROM에는 14계수 rational 모델(3840×2160 기준)이 있습니다. 기체 런타임은 설정 D에서 왜곡을 무시합니다. 이것은 가정이고, 남는 왜곡의 크기는 NOT_MEASURED입니다.
- **스테레오:** EEPROM 1280×800 → 400P(640×400)로 절반 크기입니다. 왼쪽 fx는 약 399.96, 기선은 7.506 cm입니다.
  - 최소 깊이: 표준(최대 시차 95)에서 약 0.316 m, 확장 시차(190)에서 약 0.158 m입니다. 계산값이고 실측은 R6에서 합니다.

## 2. 장착 위치 (R1-2, 일부)
- **위치 [ESTIMATED]:** FC 기준 앞 +0.075 m, 옆 0.0 m(재지 않음), 위 +0.025 m
  - 출처: 2026-11-23 자를 대고 찍은 사진(위·앞·옆)
  - 연결 노드가 이 레버암을 보정하므로 PX4 EKF2_EV_POS는 0입니다.
- **각도:** 눈으로 0°라고 둔 값입니다. 정식 측정은 아닙니다.
- **남은 것 [PENDING]:** 옆에서 찍은 사진과 mm 단위 위치는 지상 세션 1에서 다시 측정합니다.

## 3. 카메라와 FC의 상대 각도 [ESTIMATED]
- **방법:** 11-26 손에 든 녹화 6개에서, 정지 구간 13곳의 중력 방향을 두 IMU로 비교했습니다. 카메라 IMU는 OAK-D BNO086이고, RGB 프레임으로 바꾸는 데는 설계값을 썼습니다. FC IMU는 PX4 값입니다.
- **결과:**
  - pitch: **카메라가 FC보다 약 1.7° 위를 봅니다**(p10~p90 1.3~1.9°). "+pitch = 앞이 아래" 관례로는 −1.7°입니다.
  - roll: 약 1.0°
  - yaw: NOT_MEASURED(모든 구간이 거의 수평이라 구할 수 없음)
- **오차:** 약 ±1°입니다. BNO086 가속도 bias를 보정하지 않았고, IMU와 카메라 사이 회전이 설계값이기 때문입니다.
- **결론:** 장착 각도는 0° 근처(3° 이내)입니다. 0°인지 2.5°인지 확정하려면 사진(R1-2)이 필요합니다.
- **주의:** FC 자체도 11-26 지상에서 roll +3.8~4.4°가 보였습니다(바닥 기울기 또는 수평 보정 문제). 비행 전 정비에서 수평 보정을 합니다.

## 4. IMU 외부 파라미터
- EEPROM에는 IMU 외부 파라미터가 없습니다(imuExtrinsics toCameraSocket −1, 0 이동).
- 그래서 OpenVINS의 IMU-카메라 관계는 Luxonis URDF 설계값 + EEPROM 카메라 간 외부 파라미터로 만들었습니다(`extrinsics_methodA.json`).
- `calib_cam_extrinsics`는 꺼 두었습니다. 켜면 온라인 보정이 기선을 부풀려 축척이 −25% 틀어졌기 때문입니다.
