"""In-run guard of tools/train_vnext_c.sh (stdlib only): host RSS cap and whole-GPU VRAM limit (2026-12-01).

usage: python3 tools/vnext_run_guard.py --pid PID --out DIR [--rss-cap-gb 24] [--rss-every-s 20]
           [--vram-limit-mib 7444] [--vram-hold-s 5] [--vram-every-s 1] [--term-wait-s 30]
           [--train-log FILE] [--active-after-epoch 1] [--alarm-ref-mib 6672] [--alarm-margin-mib 400] [--settle-s 60]

RSS (B0 review r1 P3-1): the launcher's bash watchdog summed `pgrep -P $RUN_PID` (the python child of `timeout`) and
  `pgrep -f .../vnext_entry.py` (which matches `timeout` and the same python again), so the python process counted twice
  and the effective cap was about half of VNEXT_RSS_CAP_GB. Here the guarded set is PID and all its descendants (from
  the parent links in /proc/<pid>/stat), each process exactly once; the summed VmRSS is compared with the cap every
  --rss-every-s seconds.
VRAM (B0 review r1 P2-5; B0 results review r1 thresholds; C1 preregistration draft section 13): whole-GPU memory.used
  from nvidia-smi every --vram-every-s seconds (the quantity of B0's rule V, limit 7,444 MiB = capacity 7,844 MiB - 400
  MiB; B0 measured a first-PPO-update spike of 7,244 MiB, the planning peak, and a steady 6,672 MiB). With --train-log
  the guard follows the rl_games dashboard ("epoch : N / M", printed when epoch N ends):
  - stop (VRAM_ABORT) when, after epoch --active-after-epoch has ended, the samples stay above the limit for more than
    --vram-hold-s seconds: a continuous run of over-limit samples (a sample at or below the limit ends it; a failed poll
    neither ends nor extends it; samples before that epoch end are not counted) whose last sample is more than hold_s
    after its first. Without --train-log the rule applies from the first sample;
  - stop (VRAM_ABORT) on any CUDA / Warp out-of-memory message in the log (OOM_PATTERN), at any time;
  - alarm only (vram_guard.log ALARM line, guard.json 'alarm'): after that epoch, the settled memory (median of the
    samples of the last --settle-s seconds, once that window is covered) exceeds --alarm-ref-mib + --alarm-margin-mib
    (6,672 + 400 = 7,072 MiB). The run continues.
  --vram-limit-mib 0 disables the VRAM guard and the log rules (kind b0: the B0 driver polls VRAM itself).
Stop: SIGTERM to PID and every descendant, up to --term-wait-s seconds for them to exit, then SIGKILL. Records in DIR:
  watchdog.log (RSS stop; the launcher's RSS_CAP verdict), vram_guard.log (VRAM stop; VRAM_ABORT), vram_poll.csv (every
  VRAM sample: epoch seconds, MiB; empty value = failed poll), guard.json (summary: label VRAM_ABORT / RSS_CAP / null,
  peaks, sample and failure counts, limits), written when the guard ends (PID gone, a stop, or SIGTERM / SIGINT).
The guard ends by itself when PID has exited (or is a zombie waiting for the launcher's `wait`).
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time

VRAM_LIMIT_MIB = 7444       # B0 rule V (docs/plans/prereg_vnext_b0_v1_2026-12-01.md), whole GPU
PLAN_PEAK_MIB = 7244        # B0 measured first-PPO-update spike (B0 results review r1): the planning peak
ALARM_REF_MIB = 6672        # B0 measured steady whole-GPU memory
ALARM_MARGIN_MIB = 400
SETTLE_S = 60.0
ACTIVE_AFTER_EPOCH = 1
VRAM_HOLD_S = 5.0
VRAM_EVERY_S = 1.0
RSS_EVERY_S = 20.0
TERM_WAIT_S = 30.0
VRAM_ABORT = "VRAM_ABORT"
RSS_CAP = "RSS_CAP"
EPOCH_LINE = re.compile(r"^\s*epoch\s*:\s*([0-9]+)\s*/", re.MULTILINE)
OOM_PATTERN = re.compile(r"(CUDA|cuda|Warp)[^\n]{0,80}out of memory|OutOfMemoryError|CUBLAS_STATUS_ALLOC_FAILED")


# ==== process tree and RSS ============================================================================================
def ppid_map(proc="/proc"):
    """{pid: ppid} of every process (the parent link is the field after the ')' that closes the command name)."""
    out = {}
    for name in os.listdir(proc):
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc, name, "stat")) as fh:
                rest = fh.read().rsplit(")", 1)[1].split()
            out[int(name)] = int(rest[1])
        except (OSError, IndexError, ValueError):
            continue
    return out


def process_tree(root, parents):
    """root and all its descendants under the {pid: ppid} map, each pid once (sorted)."""
    children = {}
    for pid, pp in parents.items():
        children.setdefault(pp, []).append(pid)
    seen, todo = {int(root)}, [int(root)]
    while todo:
        for c in children.get(todo.pop(), ()):
            if c not in seen:
                seen.add(c)
                todo.append(c)
    return sorted(seen)


def rss_kb(pid, proc="/proc"):
    """VmRSS of one process in kB (0 when it has exited or has no resident set, e.g. a zombie)."""
    try:
        with open(os.path.join(proc, str(pid), "status")) as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except (OSError, IndexError, ValueError):
        pass
    return 0


def tree_rss_kb(root, proc="/proc"):
    """(summed VmRSS in kB of root and its descendants, counted once each; the pids)."""
    pids = process_tree(root, ppid_map(proc))
    return sum(rss_kb(p, proc) for p in pids), pids


def alive(pid, proc="/proc"):
    """True while pid exists and is not a zombie."""
    try:
        with open(os.path.join(proc, str(pid), "stat")) as fh:
            state = fh.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state not in ("Z", "X")


# ==== VRAM ============================================================================================================
def memory_used_mib(timeout=5.0):
    """Whole-GPU memory.used (MiB) from nvidia-smi; the largest value if several GPUs are listed; None on failure."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    try:
        vals = [int(x.strip()) for x in out.stdout.splitlines() if x.strip()]
    except ValueError:
        return None
    return max(vals) if vals else None


class VramHold:
    """Stop rule: samples above limit_mib continuously for more than hold_s seconds, counted only while `active`
    (after the preregistered epoch); alarm rule: settled (median of the last settle_s seconds of active samples)
    above alarm_ref_mib + alarm_margin_mib."""

    def __init__(self, limit_mib=VRAM_LIMIT_MIB, hold_s=VRAM_HOLD_S, alarm_ref_mib=ALARM_REF_MIB,
                 alarm_margin_mib=ALARM_MARGIN_MIB, settle_s=SETTLE_S):
        self.limit, self.hold = int(limit_mib), float(hold_s)
        self.alarm_at_mib = int(alarm_ref_mib) + int(alarm_margin_mib)
        self.settle = float(settle_s)
        self.over_since = None
        self.peak = self.peak_active = None
        self.samples = self.failures = self.samples_active = 0
        self.fired_at = None
        self.alarm = None                 # (t, settled MiB) of the first alarm
        self.t_active = None
        self.window = []                  # (t, MiB) of active samples within the last settle_s seconds

    def update(self, t, mib, active=True):
        """One poll at time t (s); mib None = failed poll; active = the stop / alarm rules apply (after the epoch).
        Returns True once the stop rule fires."""
        if mib is None:
            self.failures += 1
            return False
        self.samples += 1
        self.peak = mib if self.peak is None else max(self.peak, mib)
        if not active:
            self.over_since = None
            return False
        if self.t_active is None:
            self.t_active = t
        self.samples_active += 1
        self.peak_active = mib if self.peak_active is None else max(self.peak_active, mib)
        self.window = [(ts, m) for ts, m in self.window if t - ts <= self.settle] + [(t, mib)]
        if self.alarm is None and t - self.t_active >= self.settle:
            vals = sorted(m for _, m in self.window)
            settled = vals[len(vals) // 2] if len(vals) % 2 else 0.5 * (vals[len(vals) // 2 - 1] + vals[len(vals) // 2])
            if settled > self.alarm_at_mib:
                self.alarm = (t, settled)
        if mib <= self.limit:
            self.over_since = None
            return False
        if self.over_since is None:
            self.over_since = t
        if t - self.over_since > self.hold and self.fired_at is None:
            self.fired_at = t
            return True
        return False


class LogFollower:
    """Incremental reader of the training log: the last completed epoch and the first out-of-memory line."""

    def __init__(self, path):
        self.path = pathlib.Path(path) if path else None
        self.offset = 0
        self.carry = ""
        self.epoch = 0
        self.oom = None

    def poll(self):
        if self.path is None or not self.path.is_file():
            return
        with open(self.path, "r", errors="replace") as fh:
            fh.seek(self.offset)
            chunk = fh.read()
            self.offset = fh.tell()
        if not chunk:
            return
        text = self.carry + chunk
        cut = text.rfind("\n") + 1                      # complete lines only; the rest waits for the next poll
        done, self.carry = text[:cut], text[cut:]
        for m in EPOCH_LINE.finditer(done):
            self.epoch = max(self.epoch, int(m.group(1)))
        if self.oom is None:
            m = OOM_PATTERN.search(done)
            if m is not None:
                line_start = done.rfind("\n", 0, m.start()) + 1
                line_end = done.find("\n", m.end())
                self.oom = done[line_start:line_end if line_end >= 0 else None].strip()[:300]


# ==== stop ============================================================================================================
def stop_tree(root, wait_s=TERM_WAIT_S, proc="/proc", sleep=time.sleep):
    """SIGTERM to root and its descendants, up to wait_s for them to exit, then SIGKILL. Returns the pids signalled."""
    pids = process_tree(root, ppid_map(proc))
    for p in pids:
        try:
            os.kill(p, signal.SIGTERM)
        except OSError:
            pass
    t_end = time.monotonic() + float(wait_s)
    while time.monotonic() < t_end and any(alive(p, proc) for p in pids):
        sleep(0.2)
    for p in pids:
        if alive(p, proc):
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
    return pids


# ==== loop ============================================================================================================
def _log(out, name, msg):
    with open(pathlib.Path(out) / name, "a") as fh:
        fh.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), msg))


def run(pid, out, rss_cap_kb, vram_limit_mib=VRAM_LIMIT_MIB, vram_hold_s=VRAM_HOLD_S, vram_every_s=VRAM_EVERY_S,
        rss_every_s=RSS_EVERY_S, term_wait_s=TERM_WAIT_S, train_log=None, active_after_epoch=ACTIVE_AFTER_EPOCH,
        alarm_ref_mib=ALARM_REF_MIB, alarm_margin_mib=ALARM_MARGIN_MIB, settle_s=SETTLE_S, query=memory_used_mib,
        clock=time.time, sleep=time.sleep, proc="/proc", should_stop=lambda: False):
    """Guard pid until it exits, a limit fires, or should_stop() is True. Returns the summary dict (also guard.json)."""
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    vram = None
    if vram_limit_mib and vram_limit_mib > 0:
        vram = VramHold(vram_limit_mib, vram_hold_s, alarm_ref_mib, alarm_margin_mib, settle_s)
    follow = LogFollower(train_log if vram is not None else None)
    rec = {"pid": int(pid), "label": None, "reason": None, "rss_cap_kb": int(rss_cap_kb), "rss_peak_kb": 0,
           "rss_samples": 0, "rss_max_pids": 0, "vram_limit_mib": int(vram_limit_mib or 0), "vram_hold_s": vram_hold_s,
           "vram_every_s": vram_every_s, "plan_peak_mib": PLAN_PEAK_MIB, "alarm_ref_mib": alarm_ref_mib,
           "alarm_margin_mib": alarm_margin_mib, "settle_s": settle_s,
           "train_log": str(train_log) if train_log else None,
           "active_after_epoch": active_after_epoch if train_log else 0, "vram_peak_mib": None,
           "vram_peak_active_mib": None, "vram_samples": 0, "vram_samples_active": 0, "vram_failures": 0,
           "alarm": None, "last_epoch_seen": 0, "oom_line": None, "t_start": clock(), "t_end": None}
    csv = open(out / "vram_poll.csv", "a") if vram is not None else None
    if csv is not None and csv.tell() == 0:
        csv.write("t_s,memory_used_mib,epoch\n")
    # loop tick <= 1 s: the end of PID and a SIGTERM are noticed within a second (VRAM polls every tick)
    period = min(1.0, rss_every_s, vram_every_s if vram is not None else 1.0)
    next_rss = clock()

    def stop(label, reason, logname):
        rec["label"], rec["reason"] = label, reason
        _log(out, logname, reason + "; stopping")
        rec["stopped_pids"] = stop_tree(pid, term_wait_s, proc, sleep)

    try:
        while alive(pid, proc) and not should_stop():
            t = clock()
            if vram is not None:
                follow.poll()
                if follow.oom is not None:
                    stop(VRAM_ABORT, "CUDA out of memory in the training log: %s" % follow.oom, "vram_guard.log")
                    break
                active = follow.epoch >= active_after_epoch if train_log else True
                mib = query()
                csv.write("%.3f,%s,%d\n" % (t, "" if mib is None else int(mib), follow.epoch))
                csv.flush()
                had_alarm = vram.alarm is not None
                fired = vram.update(t, mib, active)
                if vram.alarm is not None and not had_alarm:
                    rec["alarm"] = {"t": vram.alarm[0], "settled_mib": vram.alarm[1], "epoch": follow.epoch}
                    _log(out, "vram_guard.log", "ALARM settled whole-GPU memory %.0f MiB > %d MiB (B0 steady %d + %d); "
                         "the run continues" % (vram.alarm[1], vram.alarm_at_mib, alarm_ref_mib, alarm_margin_mib))
                if fired:
                    stop(VRAM_ABORT, "whole-GPU memory.used above %d MiB for more than %.1f s after epoch %d (since "
                         "%.3f, now %d MiB)" % (vram.limit, vram.hold, active_after_epoch if train_log else 0,
                                                vram.over_since, mib), "vram_guard.log")
                    break
            if t >= next_rss:
                total, pids = tree_rss_kb(pid, proc)
                rec["rss_samples"] += 1
                rec["rss_peak_kb"] = max(rec["rss_peak_kb"], total)
                rec["rss_max_pids"] = max(rec["rss_max_pids"], len(pids))
                next_rss = t + rss_every_s
                if total > rss_cap_kb:
                    stop(RSS_CAP, "RSS %d kB of %d process(es) > cap %d kB" % (total, len(pids), rss_cap_kb),
                         "watchdog.log")
                    break
            sleep(max(0.0, period - (clock() - t)))
    finally:
        if csv is not None:
            csv.close()
        if vram is not None:
            follow.poll()
            rec.update(vram_peak_mib=vram.peak, vram_peak_active_mib=vram.peak_active, vram_samples=vram.samples,
                       vram_samples_active=vram.samples_active, vram_failures=vram.failures,
                       last_epoch_seen=follow.epoch, oom_line=follow.oom)
        rec["t_end"] = clock()
        tmp = out / "guard.json.tmp"
        tmp.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, out / "guard.json")
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rss-cap-gb", type=float, default=24.0)
    ap.add_argument("--rss-every-s", type=float, default=RSS_EVERY_S)
    ap.add_argument("--vram-limit-mib", type=int, default=VRAM_LIMIT_MIB)
    ap.add_argument("--vram-hold-s", type=float, default=VRAM_HOLD_S)
    ap.add_argument("--vram-every-s", type=float, default=VRAM_EVERY_S)
    ap.add_argument("--term-wait-s", type=float, default=TERM_WAIT_S)
    ap.add_argument("--train-log", default=None)
    ap.add_argument("--active-after-epoch", type=int, default=ACTIVE_AFTER_EPOCH)
    ap.add_argument("--alarm-ref-mib", type=int, default=ALARM_REF_MIB)
    ap.add_argument("--alarm-margin-mib", type=int, default=ALARM_MARGIN_MIB)
    ap.add_argument("--settle-s", type=float, default=SETTLE_S)
    a = ap.parse_args(argv)
    if a.rss_cap_gb <= 0 or a.vram_every_s <= 0 or a.rss_every_s <= 0 or a.vram_hold_s < 0 or a.vram_limit_mib < 0:
        ap.error("caps and periods must be positive")
    flag = {"stop": False}

    def on_signal(signum, frame):
        flag["stop"] = True
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    rec = run(a.pid, a.out, int(a.rss_cap_gb * 1024 * 1024), a.vram_limit_mib, a.vram_hold_s, a.vram_every_s,
              a.rss_every_s, a.term_wait_s, train_log=a.train_log, active_after_epoch=a.active_after_epoch,
              alarm_ref_mib=a.alarm_ref_mib, alarm_margin_mib=a.alarm_margin_mib, settle_s=a.settle_s,
              should_stop=lambda: flag["stop"])
    print("[vnext-guard] " + json.dumps({k: rec[k] for k in ("label", "alarm", "rss_peak_kb", "vram_peak_mib",
                                                             "vram_samples", "vram_failures")}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
