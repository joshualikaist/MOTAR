#!/bin/bash
# Operator loop (no source change): wait for 1-min load <= 1.5, then exact-config --resume; repeat only while the
# runner's last event is a load-only guard refusal. Stage deadline is the runner's own (not reset by resume).
C=/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v2; P=docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md
R=/home/fair/motar_tmp/vnext_20261130/b0_run1/runs/b0-main-warp-s69601/receipt.json
O=/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_run2; PY=/home/fair/miniconda3/envs/aerialgym/bin/python
L=/home/fair/motar_tmp/vnext_20261201_codex/run2_logs; B=$O/stage1/batches.jsonl
cd "$C"
RES=""
for i in $(seq 1 30); do
  while awk '{exit !($1>1.5)}' /proc/loadavg; do sleep 5; done
  echo "[loop $i] $(date -Iseconds) load $(cut -d' ' -f1 /proc/loadavg) -> resume"
  PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch --backend isaac \
    --stage stage1 --prereg "$P" --ec1-receipt "$R" --qualification-run "$O/stage0" --out "$O/stage1" --envs 128 $RES >> $L/stage1_driver.log 2>&1
  rc=$?
  RES="--resume"
  last=$(tail -1 "$B")
  done_n=$(grep -c '"event": "end".*"status": "COMPLETED"' "$B")
  echo "[loop $i] rc=$rc completed=$done_n last=$(echo "$last" | cut -c1-200)"
  if [ "$done_n" -ge 20 ]; then echo LOOP_ALL_20_COMPLETED; exit 0; fi
  if echo "$last" | grep -q '"event": "refused"' && echo "$last" | python3 -c 'import json,sys;p=json.loads(sys.stdin.read())["problems"];sys.exit(0 if p and all("load average" in x for x in p) else 1)'; then continue; fi
  echo LOOP_STOP_NON_LOAD_REASON; exit 2
done
echo LOOP_ITER_CAP; exit 3
