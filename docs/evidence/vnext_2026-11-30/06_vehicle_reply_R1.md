# 06 — Vehicle team reply 1 to the measurement request (2026-11-30)

- **Source:** the Jetson-side team's package `motar_jetson_to_training_20261130_R`, delivered by the user on 2026-11-30
  and committed unchanged as `field_data/jetson_reply_2026-11-30/` (41 files, 11 MB). `sha256sum -c SHA256SUMS`: 40/40 OK.
  The package README is `field_data/jetson_reply_2026-11-30/00_README_KO.md`.
- **Request answered:** `~/motar_tmp/vnext_20261130/vehicle_team_request_R1-R6.md` rev 2 (PDF sha256 `4d11af03…8fcc`, in
  the delivery zip `9645c9c6…5f64`, which the team confirmed).

## What arrived and what we checked ourselves

| Item | Content | Label | Our check |
|---|---|---|---|
| R2 firmware | PX4 **v1.17.0** official release, git `d6f12ad1c4`, FMUv6C (board 0x38), read from AUTOPILOT_VERSION 2026-11-30 14:55; 8 of 1,093 parameters differ from 11-26 (6 accel offsets saved at disarm, 2 flight counters) | MEASURED | Hash equals the 11-26 ULog hash we found earlier. Corrects the user statement "1.18.0" (D-2026-11-30-5) |
| R1-1 intrinsics | EEPROM K at 3840x2160 (fx 3079.79, fy 3078.52, cx 1903.63, cy 1163.73); crop offset (108, 440) into 4056x3040; scale 2/13 -> fx 473.81, fy 473.62, cx 309.48, cy 246.73 at 624x468 | MEASURED (factory calibration) + arithmetic | Recomputed: 473.814 / 473.619 / 309.482 / 246.727. The crop assumption (centred 3840x2160 in 4056x3040, no binning) is theirs |
| R1 driver fx 500.47 | Explained: driver scales the 3840x2160 K by 624/3840 without the crop | MEASURED (code behaviour, their reading) | 3079.79 x 624/3840 = 500.47 |
| R1 mount | Camera axis ~1.7 deg up (p10-p90 1.30-1.92) and roll 1.0 deg relative to the FC, from gravity in 13 still segments; yaw not observable; about +-1 deg | ESTIMATED | Not re-derived (needs the bags). Photo R1-2 pending |
| R1 OpenVINS | `openvins_oakd_raw400/` (estimator, Kalibr IMU and IMU-cam chains), `body_T_cam_provisional_20261123.yaml`, `vio_to_mavros.yaml`, `imu_noise.json`, distortion fits for the mono cameras, driver parameter files incl. `rgb43_624_align_ext.yaml` (extended disparity) | IMPLEMENTED (configuration files) | Present |
| R3-1 latency | 11-26 shadow run (v2 GPU, 1,200 s): absolute per-step times reconstructed from relative logs (< 1 ms), raw arrivals, TIMESYNC, tegrastats | MEASURED | Recomputed from `steps_abs_20261126_224010.csv`: 12,012 rows (11,990 OK); capture -> result p50 153.7, p95 185.2, p99 192.5, max 366.4 ms; capture -> publish p50 154.3 / p95 185.9; input age at tick p50 76.5 / p95 107.3; step compute p50 69.1 / p95 74.3; colour capture -> receipt p50 73.5 / p95 77.1 ms. Matches their summary |
| R5 | Template only | NOT_MEASURED | Pending ground session 1 |
| R6 | Capture tool `target_capture.py` and procedure; extended-disparity driver file ready | PENDING | Pending ground session 1 (first item) |
| R2-1, R4-1 flights | Not flown; pre-flight maintenance first (power/ESC wiring, motor test, level calibration) | PENDING | — |

## Their review of the final-approach rule (0.7 m stop, > 0.4 m)
1. Runtime depth minimum 0.315 m (S3-W contract) hides centre distances below about 0.54 m.
2. The target overfills the 66.7 deg field below about 0.45 m centre distance (0.30 m width): 35 deg at 0.7 m, 57 deg at
   0.5 m, 81 deg at 0.4 m; box-size ranging fails and boxes clip at the edge; fixed focus may blur within 0.3 m.
3. Prop clearance at 0.4 m: about 0.10 m head-on, 0.02-0.06 m diagonally; VIO jumps of 0.7-1.2 m were seen hand-held.

Our answers are in spec §22.3. In short: d* = 0.60 m keeps the stop above the depth minimum; a clipped box now forces
an immediate retreat; 0.4 m is the contact boundary, not the target, and is to be re-confirmed with R5-3.
