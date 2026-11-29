# Hand-held OAK-D field data, 26 November 2026

The vehicle team carried the real vehicle's forward OAK-D camera by hand through indoor and outdoor scenes and
analysed the depth on the vehicle's Jetson. This folder holds their analysis packages and our offline obstacle-scan
replay of the outdoor depth. The camera was hand-held: no policy ran and the vehicle did not fly in these
recordings. The PX4 text summary in `outdoor_20261126/flight/` covers separate, short manually armed sessions
(some with a brief lift-off) logged around the same time; their `.ulg` logs are not published.

Web page: [docs/status/field-2026-11-26.html](https://joshualikaist.github.io/MOTAR/status/field-2026-11-26.html)
(generated from these files by `tools/build_field_page_20261126.py`).

## Re-run the checks

Python 3.8 or newer with numpy; about five seconds. From the repository root:

```bash
pip install numpy
python tools/field_data_check.py
```

In a browser, open the repository in [GitHub Codespaces](https://codespaces.new/joshualikaist/MOTAR) and run the
same two commands in its terminal. The script prints PASS or FAIL for:

1. `integrity`: every file in `SHA256SUMS` (this folder and the figures in `docs/assets/field_2026-11-26/`), and
   every vehicle-team file against the vehicle team's own `VEHICLE_TEAM_SHA256SUMS`;
2. `masks`: per scene, the invalid-depth statistics in `stats.json` (frames, whole-frame and below-top-band
   mean / median / 95th percentile, the per-row profile and the 9 x 13 grid), recomputed from `masks.npz`;
3. `scan`: `outdoor_scan_analysis_20261127/sky_scan_analysis.json`, recomputed by running the original
   `scripts/summarize.py` on the recorded per-frame bins. One section (`q4_other/invalid_on_object_at_stops`)
   needs the raw depth frames and is reported as not reproducible.

## Contents

| Folder | What it is |
| --- | --- |
| `indoor_20261126/` | Vehicle-team package, indoor scenes. Per scene: `stats.json`, `masks.npz` (invalid = depth 0, bit-packed along rows), PX4 pose at 10 Hz. Report `00_analysis_KO.md` (Korean), camera info, PX4 parameter diff |
| `outdoor_20261126/` | Vehicle-team package, outdoor scenes. Per scene also VIO and flight-controller IMU CSVs, the sampled-frame index and stop analyses. `scene_descriptions.json`, report `00_outdoor_KO.md` (Korean), `flight/flight_20261126_report.txt` (vehicle team's text summary of separate manually armed PX4 sessions) |
| `outdoor_scan_analysis_20261127/` | Our replay of the outdoor depth through the flight runtime's projection and both obstacle scans: `REPORT.md`, `sky_scan_analysis.json`, per-frame bins `frame_bins.npz` + `frames.json`, attitude and yaw-shift checks, and the original scripts in `scripts/` |
| `../../docs/assets/field_2026-11-26/` | The vehicle team's sample figures with the colour panel removed (depth + invalid pixels) |

`EXCLUDED.json` lists, with SHA-256, every file of the received packages that is not published: sampled raw RGB-D
frames (`raw_pairs.npz`), drone-stop photographs, PX4 `.ulg` logs, the colour panels and our `phantom_examples.png`.
They show people and an identifiable site, or are raw sensor data, and stay with the research team. Because
`raw_pairs.npz` is not here, `scripts/run_scan_analysis.py` (which produced `frame_bins.npz`) cannot be re-run from
this folder; it also needs the camera-runtime sources it names in `source_sha256.txt`.

## Limits

Hand-held, not flown. Camera height is estimated, not taped (`outdoor_20261126/scene_descriptions.json`); attitude is from the accelerometer;
the sky mask is a heuristic. The `scripts/` keep the maintainer's absolute paths as they ran on 27 November 2026.
Policy output, true camera height, roll offset and any closed-loop effect are NOT_MEASURED.
