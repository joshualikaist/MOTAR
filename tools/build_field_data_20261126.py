"""Assemble the public 2026-11-26 OAK-D field-data package from the workstation copies (maintainer workstation only).

Sources (outside Git, unchanged):
  ~/motar_tmp/jetson_in_20261126/extract/motar_jetson_to_training_20261126_analysis  (vehicle team, indoor, hand-held)
  ~/motar_tmp/jetson_in_20261127_outdoor/motar_jetson_to_training_20261126_outdoor  (vehicle team, outdoor, hand-held)
  ~/motar_tmp/outdoor_20261127                                                       (our obstacle-scan analysis)

Output: field_data/oakd_2026-11-26/ and docs/assets/field_2026-11-26/ (depth + invalid panels only).

Left out on purpose (they stay on the workstation, listed in field_data/oakd_2026-11-26/EXCLUDED.json with SHA-256):
sampled raw RGB/depth frames (raw_pairs.npz, drone_stop_frames images), PX4 .ulg logs, the colour panel of every
samples.png and phantom_examples.png (they show people and an identifiable site).

Every copied vehicle-team file is checked against the vehicle team's own SHA256SUMS before it is copied.
Run: python -I -B tools/build_field_data_20261126.py; after editing README.md: ... --rehash
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
SRC_IN = HOME / 'motar_tmp/jetson_in_20261126/extract/motar_jetson_to_training_20261126_analysis'
SRC_OUT = HOME / 'motar_tmp/jetson_in_20261127_outdoor/motar_jetson_to_training_20261126_outdoor'
SRC_SCAN = HOME / 'motar_tmp/outdoor_20261127'
PKG = ROOT / 'field_data/oakd_2026-11-26'
ASSETS = ROOT / 'docs/assets/field_2026-11-26'

INDOOR_SCENES = ['044318_rotate', '050447_walk', '050939_wall', '051922_poles', '052033_floor', '052146_target']
OUTDOOR_SCENES = ['160725_drone_dist', '160855_drone_dist_side', '161121_treeA_approach', '161800_treeB_approach',
                  '161952_treeC_approach', '162213_pole_approach', '163017_rotate_out', '163318_walk_out']
SCENE_FILES = ('stats.json', 'masks.npz', 'px4_pose_10hz.csv', 'fc_imu_50hz.csv', 'vio_10hz.csv',
               'raw_pairs_index.json', 'stops_analysis.json')
TOP_FILES = {
    'indoor': ('00_analysis_KO.md', 'summary.txt', '2026-11-25_yaw_limit_answer_to_training.md',
               'camera_info/D_rgb43_624_align_rgb_camera_info.yaml',
               'camera_info/D_rgb43_624_align_stereo_camera_info.yaml',
               'px4/2026-11-25_px4_reflash_param_diff.md', 'px4/param_changes.log',
               'px4/px4_params_20261126_053515.params'),
    'outdoor': ('00_outdoor_KO.md', 'summary.txt', 'scene_descriptions.json', 'sky_false_wall_stats.json',
                'yaw_stats.json', 'camera_info/D_rgb43_624_align_depth_camera_info.yaml',
                'camera_info/D_rgb43_624_align_rgb_camera_info.yaml', 'px4/param_changes.log',
                'px4/px4_params_20261126_070248.params', 'flight/flight_20261126_report.txt',
                'drone_stop_frames/160725_drone_dist_index.json', 'drone_stop_frames/160855_drone_dist_side_index.json',
                'drone_stop_frames/drone_boxes_measured.json', 'drone_stop_frames/drone_boxes_visual.json'),
}
SCAN_FILES = ('REPORT.md', 'sky_scan_analysis.json', 'frame_bins.npz', 'frames.json', 'attitude_check.json',
              'shift_test.json', 'source_sha256.txt', 'estimator_height_assumption.txt')
SCAN_SCRIPTS = ('scanlib.py', 'run_scan_analysis.py', 'summarize.py', 'attitude_check.py', 'shift_test.py',
                'shift_geometry.py', 'crosscheck.py', 'explore_ground.py', 'smoke.py', 'phantom_examples.py')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def team_sums(src):
    out = {}
    for line in (src / 'SHA256SUMS').read_text().splitlines():
        digest, name = line.split(None, 1)
        name = name.strip()
        out[name[2:] if name.startswith('./') else name] = digest
    return out


def copy_checked(src_root, rel, dst_root, sums):
    src = src_root / rel
    if sums.get(rel) != sha(src):
        raise SystemExit(f'vehicle-team SHA256SUMS mismatch or missing: {src}')
    dst = dst_root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def crop_samples(src, dst):
    """Keep the depth and invalid-mask panels (right two thirds); drop the colour photograph (left third)."""
    from PIL import Image
    im = Image.open(src)
    w, h = im.size
    if (w, h) != (840, 672):
        raise SystemExit(f'unexpected samples.png size {w}x{h}: {src}')
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.crop((w // 3, 0, w, h)).save(dst, optimize=True)


def main():
    if PKG.exists() or ASSETS.exists():
        raise SystemExit(f'refusing to overwrite {PKG} or {ASSETS}; remove them first')
    excluded = []
    for part, src, scenes in (('indoor', SRC_IN, INDOOR_SCENES), ('outdoor', SRC_OUT, OUTDOOR_SCENES)):
        sums = team_sums(src)
        dst_root = PKG / f'{part}_20261126'
        for rel in TOP_FILES[part]:
            copy_checked(src, rel, dst_root, sums)
        for scene in scenes:
            for name in SCENE_FILES:
                if (src / scene / name).exists():
                    copy_checked(src, f'{scene}/{name}', dst_root, sums)
            if sums.get(f'{scene}/samples.png') != sha(src / scene / 'samples.png'):
                raise SystemExit(f'samples.png hash mismatch: {scene}')
            crop_samples(src / scene / 'samples.png', ASSETS / f'{scene}_depth_invalid.png')
        shutil.copyfile(src / 'SHA256SUMS', dst_root / 'VEHICLE_TEAM_SHA256SUMS')
        kept = {p.relative_to(dst_root).as_posix() for p in dst_root.rglob('*') if p.is_file()}
        for rel, digest in sorted(sums.items()):
            if rel not in kept:
                reason = ('colour panel removed; depth + invalid panels in docs/assets/field_2026-11-26/'
                          if rel.endswith('samples.png') else 'raw sensor data or raw log, kept on the workstation')
                excluded.append({'package': f'{part}_20261126', 'path': rel, 'sha256': digest, 'reason': reason})
    dst = PKG / 'outdoor_scan_analysis_20261127'
    for name in SCAN_FILES:
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC_SCAN / name, dst / name)
    for name in SCAN_SCRIPTS:
        (dst / 'scripts').mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC_SCAN / name, dst / 'scripts' / name)
    excluded.append({'package': 'outdoor_scan_analysis_20261127', 'path': 'phantom_examples.png',
                     'sha256': sha(SRC_SCAN / 'phantom_examples.png'),
                     'reason': 'colour photographs showing people and an identifiable site'})
    (PKG / 'EXCLUDED.json').write_text(json.dumps(excluded, indent=1) + '\n')
    print(f'PASS: {rehash()} files, {len(excluded)} excluded entries')


def rehash():
    """(Re)write SHA256SUMS over the package and its figures; README.md is written by hand after the build."""
    lines = []
    for p in sorted(list(PKG.rglob('*')) + list(ASSETS.rglob('*'))):
        if p.is_file() and p.name != 'SHA256SUMS':
            lines.append(f'{sha(p)}  {p.relative_to(ROOT).as_posix()}')
    (PKG / 'SHA256SUMS').write_text('\n'.join(lines) + '\n')
    return len(lines)


if __name__ == '__main__':
    if sys.argv[1:] == ['--rehash']:
        print(f'PASS: SHA256SUMS lists {rehash()} files')
    else:
        sys.exit(main())
