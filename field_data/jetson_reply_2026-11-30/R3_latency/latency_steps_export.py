#!/usr/bin/env python3
"""Per-step absolute times for an OLD latency run (tools/latency_probe.py before 2026-11-30, which logged only
relative times). Newer runs already carry rgb_capture_s .. publish_s in steps.csv.

  python3 tools/latency_steps_export.py data/latency/<run> OUT.csv

Clock: every time below is ROS time = the Jetson system clock (no sim time). Camera stamps are OAK-D device times that
the depthai driver maps onto this clock; receipt times are rospy.get_time() at the subscriber callback.
Reconstruction (OK steps with a proposal):
  capture_s  = oldest input of the step = min(rgb_t, depth_t, state_t) (= proposal stamp) = wall_s - capture_to_publish
               (wall_s is taken just before publishing; error < 1 ms, publish itself p50 0.1 ms)
  tick_s     = capture_s + input_age_at_tick   (computation start; the session tick)
  result_s   = capture_s + latency_to_result   (runtime step finished)
  publish_s  = capture_s + capture_to_publish
  rgb_* / depth_*: the colour and depth frames whose stamps pair with capture_s (one equals it within 1 ms, the other
               is the nearest later frame of the other stream within the 25 ms sync bound). receipt = arrival on the Jetson.
               match_note says which stream was the oldest; 'ambiguous' rows leave the other stream empty.
"""
import bisect
import csv
import sys
from pathlib import Path


def main():
    run, out = Path(sys.argv[1]), Path(sys.argv[2])
    arr = {'rgb': [], 'depth': []}
    for r in csv.DictReader(open(run / 'arrivals.csv')):
        if r['topic'] in arr:
            arr[r['topic']].append((float(r['stamp_s']), float(r['receipt_ros_s'])))
    for v in arr.values():
        v.sort()
    keys = {k: [x[0] for x in v] for k, v in arr.items()}

    def near(kind, t, lo, hi):
        ks = keys[kind]
        i = bisect.bisect_left(ks, t + lo)
        best = None
        while i < len(ks) and ks[i] <= t + hi:
            if best is None or abs(ks[i] - t) < abs(ks[best] - t):
                best = i
            i += 1
        return None if best is None else arr[kind][best]

    cols = ['step', 'status', 'capture_s', 'tick_s', 'result_s', 'publish_s', 'rgb_capture_s', 'rgb_receipt_s',
            'depth_capture_s', 'depth_receipt_s', 'match_note', 'input_age_at_tick_ms', 'latency_to_result_ms',
            'capture_to_publish_ms', 'preprocess_ms', 'detect_ms', 'observe_ms', 'actor_ms', 'step_ms']
    n = 0
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for i, r in enumerate(csv.DictReader(open(run / 'steps.csv'))):
            row = {k: r.get(k, '') for k in cols if k in r}
            row.update(step=i, status=r['status'])
            if r['status'] == 'OK' and r.get('capture_to_publish_ms'):
                cap = float(r['wall_s']) - float(r['capture_to_publish_ms']) / 1e3
                row['capture_s'] = '%.6f' % cap
                row['publish_s'] = '%.6f' % (cap + float(r['capture_to_publish_ms']) / 1e3)
                if r.get('input_age_at_tick_ms'):
                    row['tick_s'] = '%.6f' % (cap + float(r['input_age_at_tick_ms']) / 1e3)
                if r.get('latency_to_result_ms'):
                    row['result_s'] = '%.6f' % (cap + float(r['latency_to_result_ms']) / 1e3)
                rg, dp = near('rgb', cap, -0.0015, 0.0015), near('depth', cap, -0.0015, 0.0015)
                if rg and not dp:
                    dp, note = near('depth', cap, 0.0, 0.025), 'rgb oldest'
                elif dp and not rg:
                    rg, note = near('rgb', cap, 0.0, 0.025), 'depth oldest'
                elif rg and dp:
                    note = 'rgb and depth same stamp'
                else:
                    note = 'ambiguous (state oldest or no match)'
                for kind, x in (('rgb', rg), ('depth', dp)):
                    if x:
                        row[kind + '_capture_s'], row[kind + '_receipt_s'] = '%.6f' % x[0], '%.6f' % x[1]
                row['match_note'] = note
                n += 1
            w.writerow(row)
    print('%d OK steps with absolute times -> %s' % (n, out))


if __name__ == '__main__':
    main()
