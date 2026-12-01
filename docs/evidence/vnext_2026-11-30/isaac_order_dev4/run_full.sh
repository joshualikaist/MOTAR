#!/bin/bash
C=/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v4dev
R=/home/fair/motar_tmp/vnext_20261130/b0_run1/runs/b0-main-warp-s69601/receipt.json
O=/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_dev4
PY=/home/fair/miniconda3/envs/aerialgym/bin/python
L=/home/fair/motar_tmp/vnext_20261201_codex/dev4_logs
cd "$C" || exit 9
crash(){ journalctl -k -b 0 --no-pager | grep -cE "Machine check|segfault|general protection"; }
while awk '{exit !($1>0.9)}' /proc/loadavg; do sleep 10; done
echo "launch $(date -Iseconds) load $(cut -d' ' -f1 /proc/loadavg) crash $(crash)"
PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch --backend isaac --stage dev_full --dev --ec1-receipt "$R" --qualification-run "$O/dev_stage0" --out "$O/dev_full" --envs 128 > $L/dev_full_driver2.log 2>&1 || { echo "DEV_FULL_FAILED rc=$?"; exit 3; }
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c 'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2"' _ "$PY" "$O/dev_full" > $L/dev_full_analysis.log 2>&1 || { echo "DEV_FULL_ANALYSIS_FAILED"; exit 4; }
echo "ALL_DONE $(date -Iseconds) crash_after $(crash)"
