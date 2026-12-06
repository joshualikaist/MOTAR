#!/usr/bin/env python3
"""Export read-only training metadata into a separate TensorBoard overview.

No torch/CUDA import, checkpoint load, rollout read, or source-run mutation.
Config: {"runs": [{"name": "A4", "run_dir": "/.../run_A4_r1",
"outer_dir": "/.../a4_unit_r1", "raw_tb_dir": "/.../success_replay_A4",
"plan_path": "/.../PLAN.json", "eta_path": "/.../eta_A4/CURRENT.json"}]}.
Runs are ordered oldest to newest. Imported identical post-checkpoints count once.
All event wall times are original metadata/event times, never optimizer steps.
"""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time

KST = dt.timezone(dt.timedelta(hours=9), "KST")
FORMAT = "vnext-metadata-dashboard-v1"


def clock_text(epoch):
    value = dt.datetime.fromtimestamp(float(epoch), dt.timezone.utc)
    return value.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST"), value.isoformat()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def read_json(path, errors):
    path = Path(path)
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("expected JSON object")
        return value
    except (OSError, ValueError) as exc:
        errors.append(str(path) + ": " + str(exc))
        return None


def observed_time(path, value=None):
    # Older receipts lack a completion timestamp: disclose their original OS
    # file-write time rather than inventing one from simulator/optimizer steps.
    for key in ("finished_utc", "finished", "time_utc", "observed_at"):
        if value and number(value.get(key)):
            return float(value[key]), key
    return Path(path).stat().st_mtime, "original file mtime (OS write time)"


def record(key, stamp, scalars=None, text=None):
    return {"key": key, "wall_time": float(stamp), "scalars": scalars or {}, "text": text or {}}


def _alive_metadata(run, outer, current, errors):
    pidmeta = read_json(outer / "training.PID.json", errors) if outer else None
    pid = (pidmeta or {}).get("pid", current.get("pid"))
    if not isinstance(pid, int):
        return None
    try:
        cmdline = Path("/proc/%d/cmdline" % pid).read_bytes().replace(b"\0", b" ").decode("utf-8")
        # A reused PID that is not the intended run is not a live training job.
        return str(run) in cmdline
    except (OSError, UnicodeError):
        return False


def run_state(spec, errors):
    run = Path(spec["run_dir"]).resolve()
    outer = Path(spec["outer_dir"]).resolve() if spec.get("outer_dir") else None
    current_path = run / "CURRENT_STATUS.json"
    current = read_json(current_path, errors) or {}
    for folder in ([outer, run] if outer else [run]):
        for name in ("UNIT_ABORT.json", "UNIT_DONE.json"):
            path = folder / name
            value = read_json(path, errors)
            if value:
                stamp, source = observed_time(path, value)
                detail = value.get("error", "")
                if name == "UNIT_ABORT.json":
                    watchdogs = sorted(run.glob("ABORT_watchdog_*.json"), key=lambda p: p.stat().st_mtime)
                    if watchdogs:
                        watchdog = read_json(watchdogs[-1], errors) or {}
                        if watchdog.get("reason"):
                            detail += "; " + str(watchdog["reason"])
                return {"state": "STOPPED" if name == "UNIT_ABORT.json" else "FINISHED",
                        "verdict": value.get("verdict", name), "detail": detail,
                        "wall_time": stamp, "timestamp_source": source, "current": current,
                        "authoritative_path": str(path)}
    # Hard exits can leave only a watchdog abort and stale RUNNING_DEV metadata.
    aborts = sorted(run.glob("ABORT_watchdog_*.json"), key=lambda p: p.stat().st_mtime)
    if aborts:
        path = aborts[-1]
        value = read_json(path, errors) or {}
        stamp, source = observed_time(path, value)
        return {"state": "STOPPED", "verdict": value.get("verdict", "WATCHDOG_ABORT"),
                "detail": value.get("reason", ""), "wall_time": stamp,
                "timestamp_source": source, "current": current, "authoritative_path": str(path)}
    live = _alive_metadata(run, outer, current, errors)
    stamp, source = observed_time(current_path, current) if current_path.exists() else (None, "no status")
    state = "RUNNING" if live is True else "STOPPED_PROCESS_MISSING" if live is False else "UNKNOWN"
    return {"state": state, "verdict": current.get("verdict", "NO_STATUS"), "detail": "",
            "wall_time": stamp, "timestamp_source": source, "current": current,
            "authoritative_path": str(current_path)}


def table_scalars(table, prefix):
    values = {}
    for key in ("success_rate", "crash_rate", "target_collision_rate", "timeout_rate",
                "success_conditional_entry", "intervention_share", "route_fail_excluded"):
        if number(table.get(key)):
            values[prefix + "/" + key] = table[key]
    contact = table.get("contacts", {}).get("contact_episode_share")
    if number(contact):
        values[prefix + "/contact_episode_share"] = contact
    n = table.get("n")
    if number(n):
        values[prefix + "/episodes"] = n
        for count in ("ever_detected", "ever_final", "admissible_hold_entry"):
            if number(table.get(count)) and n > 0:
                values[prefix + "/" + count + "_rate"] = table[count] / n
    return values


def raw_host_records(spec, errors):
    """Read lightweight host events only; retain their exact original wall_time."""
    root = spec.get("raw_tb_dir")
    if not root or not Path(root).exists():
        return []
    from tensorboard.backend.event_processing.event_file_loader import EventFileLoader
    result = []
    for path in sorted(Path(root).rglob("events.out.tfevents.*")):
        if not path.parent.name.startswith("host_"):
            continue
        try:
            for event in EventFileLoader(str(path)).Load():
                for item in event.summary.value:
                    if not item.tag.startswith("host/"):
                        continue
                    if item.HasField("simple_value"):
                        value = item.simple_value
                    elif item.tensor.float_val:
                        value = item.tensor.float_val[0]
                    elif item.tensor.double_val:
                        value = item.tensor.double_val[0]
                    else:
                        continue
                    if number(value) and number(event.wall_time) and event.wall_time > 0:
                        tag = "04_Resources/" + item.tag[5:]
                        result.append(record("host:" + str(path) + ":" + str(event.wall_time) + ":" + item.tag,
                                             event.wall_time, {tag: value}))
        except (OSError, ValueError) as exc:
            errors.append(str(path) + ": " + str(exc))
    return result


def collect(config, now=None):
    now = time.time() if now is None else float(now)
    errors, records, completed_keys, states = [], [], set(), []
    latest_eval, latest_train, accepted_total = {}, None, 0
    planned_total = None
    runs = config.get("runs")
    if not isinstance(runs, list) or not runs:
        raise ValueError("config needs a nonempty runs list")
    for spec in runs:
        name = spec["name"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError("invalid run name")
        run = Path(spec["run_dir"]).resolve()
        state = run_state(spec, errors)
        states.append(dict(name=name, **state))
        plan = read_json(spec["plan_path"], errors) if spec.get("plan_path") else None
        if plan:
            population = plan.get("population", {})
            cells = population.get("train_cells")
            arms = plan.get("arms")
            if isinstance(cells, list):
                arm_count = len(arms) if isinstance(arms, (list, dict)) and arms else 2
                planned_total = len(cells) * arm_count
        for path in sorted(run.glob("*/*_UPDATE.json")):
            receipt = read_json(path, errors)
            if not receipt:
                continue
            update = receipt.get("update", {})
            cell = receipt.get("cell", {})
            arm, label = path.parent.name, path.name[:-len("_UPDATE.json")]
            post = receipt.get("post", {})
            if (not isinstance(update, dict) or not isinstance(cell, dict)
                    or not isinstance(post, dict)
                    or not re.fullmatch(r"[0-9a-f]{64}", post.get("sha256", ""))):
                errors.append(str(path) + ": missing/invalid completed-update metadata")
                continue
            # Reusing a receipt at continuation startup is not a second update.
            identity = (arm, label, post.get("sha256", str(path)))
            if identity in completed_keys:
                continue
            completed_keys.add(identity)
            stamp, stamp_source = observed_time(path, receipt)
            prefix = "02_Training/" + arm
            scalars = table_scalars(cell.get("table", {}), prefix + "/stochastic_rollout")
            scalars[prefix + "/completed_cells"] = sum(1 for x in completed_keys if x[0] == arm)
            for key in ("samples", "final_mean_kl", "final_max_row_kl", "preupdate_kl"):
                if number(update.get(key)):
                    scalars[prefix + "/" + key] = update[key]
            if isinstance(update.get("rollback"), bool):
                scalars[prefix + "/rollback"] = int(update["rollback"])
            steps = update.get("optimizer_steps", {})
            steps = steps if isinstance(steps, dict) else {}
            for optimizer, counts in steps.items():
                for key in ("accepted", "rejected"):
                    if number(counts.get(key)):
                        scalars[prefix + "/" + optimizer + "_" + key] = counts[key]
            accepted = (steps.get("ppo_actor", {}).get("accepted", 0) > 0
                        and not update.get("rollback", False))
            accepted_total += int(accepted)
            for key in ("measured_cell_wall_s", "measured_compute_wall_s", "preparation_wait_s"):
                if number(receipt.get(key)):
                    scalars["03_Performance/" + arm + "/" + key] = receipt[key]
            prep = cell.get("preparation", {})
            if number(prep.get("native_prepare_s")):
                scalars["03_Performance/" + arm + "/CPU_input_native_prepare_s"] = prep["native_prepare_s"]
            duration = receipt.get("measured_compute_wall_s")
            if number(duration) and duration > 0 and number(cell.get("valid_env_steps")):
                scalars["03_Performance/" + arm + "/valid_transitions_per_compute_s"] = cell["valid_env_steps"] / duration
            records.append(record("update:" + str(identity), stamp, scalars,
                                  {"05_Provenance/" + name + "/" + arm + "/" + label:
                                   "Receipt: `%s`\n\nCheckpoint: `%s`\n\nSHA-256: `%s`\n\nTime source: %s; %s / %s."
                                   % (path, post.get("path", "unrecorded"), post.get("sha256", "unrecorded"),
                                      stamp_source, *clock_text(stamp))}))
            if latest_train is None or stamp > latest_train["wall_time"]:
                latest_train = {"name": name, "arm": arm, "cell": label, "wall_time": stamp,
                                "post_checkpoint": post, "accepted": accepted,
                                "update": {"final_mean_kl": update.get("final_mean_kl")
                                           if number(update.get("final_mean_kl")) else None},
                                "duration_s": duration if number(duration) else None}
        for path in sorted(run.glob("**/RESULT.json")):
            if "_train_" in path.parent.name:
                continue
            value = read_json(path, errors)
            if not value or not isinstance(value.get("table"), dict):
                continue
            stamp, _ = observed_time(path, value)
            # Round selection and each final-test chunk have distinct cards and
            # denominators. One 128-episode chunk is never shown as a 256 total.
            label = path.parent.name
            match = re.fullmatch(r"r(\d+)_validation_\d+", label)
            if label.startswith("initial_validation"):
                phase = "initial_policy"
            elif match:
                phase = "round_validation_r" + match.group(1)
            elif re.fullmatch(r"test_\d+", label):
                phase = "final_test_chunk_" + label
            else:
                phase = "other_evaluation_cell_" + label
            arm = path.parent.parent.name if path.parent.parent != run else "initial"
            bars = value.get("bars")
            prefix = "01_Evaluation/" + phase + "/" + arm + "/bars_" + str(bars)
            records.append(record("eval:" + str(path), stamp, table_scalars(value["table"], prefix)))
            key = (phase, arm, bars)
            if key not in latest_eval or stamp > latest_eval[key]["wall_time"]:
                latest_eval[key] = {"wall_time": stamp, "phase": phase, "arm": arm,
                                    "bars": bars, "table": value["table"], "path": str(path)}
        records.extend(raw_host_records(spec, errors))
    current = states[-1]
    kst, utc = clock_text(now)
    lines = ["# MOTAR current training status", "", "**Observed: %s / %s**" % (kst, utc), "",
             "| Run | Actual state | Verdict | Last source timestamp |", "| --- | --- | --- | --- |"]
    for state in states:
        source_clock = clock_text(state["wall_time"])[0] if state["wall_time"] else "unknown"
        lines.append("| %s | **%s** | %s | %s |" % (state["name"], state["state"], state["verdict"], source_clock))
    lines.extend(["", "Completed training cells: **%d%s**; cells with accepted actor update: **%d**."
                  % (len(completed_keys), " / %d" % planned_total if planned_total is not None else "", accepted_total),
                  "A prepared/collecting cell is not a completed update. PPO is already the current student-learning algorithm.", ""])
    if latest_train:
        lines.extend(["Last completed: **%s / %s / %s**, %s."
                      % (latest_train["name"], latest_train["arm"], latest_train["cell"], clock_text(latest_train["wall_time"])[0]),
                      "Checkpoint: `%s`" % latest_train["post_checkpoint"].get("path", "unrecorded"), ""])
    lines.extend(["| Evaluation phase | Arm | Bars | Success | Obstacle crash | Target collision | Any target-contact episode |",
                  "| --- | --- | --- | --- | --- | --- | --- |"])
    for item in sorted(latest_eval.values(), key=lambda x: (x["phase"], str(x["arm"]), str(x["bars"]))):
        table = item["table"]
        denominator = table.get("n", "?")
        def count_rate(count):
            return str(table.get(count, "?")) + "/" + str(denominator)
        contact = table.get("contacts", {}).get("contact_episodes", "?")
        lines.append("| %s | %s | %s | %s | %s | %s | %s/%s |"
                     % (item["phase"], item["arm"], item["bars"], count_rate("success"), count_rate("crash"),
                        count_rate("target_collision"), contact, denominator))
    if not any(x["phase"].startswith(("round_validation_", "final_test_chunk_")) for x in latest_eval.values()):
        lines.extend(["", "**No post-training evaluation yet: the initial-policy scores do not measure learning improvement.**"])
    lines.extend(["", "Dates use real Unix event time; charts' Step is an ordinal display index, not a date.",
                  "In Scalars select the **Wall** horizontal axis to see actual dates; Text shows KST and UTC explicitly.",
                  "Resource curves are historical measurements at their displayed times, not a live GPU meter."])
    for state in states:
        if state["detail"]:
            lines.extend(["", "**%s stop reason:** %s" % (state["name"], state["detail"])])
    if errors:
        lines.extend(["", "**Metadata warnings (missing/invalid values are not plotted as zeros):**", *errors])
    overview = {"00_Overview/01_completed_training_cells": len(completed_keys),
                "00_Overview/02_cells_with_accepted_actor_update": accepted_total}
    if planned_total is not None:
        overview["00_Overview/03_planned_training_cells"] = planned_total
    if current["state"] != "UNKNOWN":
        overview["00_Overview/00_training_running"] = int(current["state"] == "RUNNING")
    for item in latest_eval.values():
        table = item["table"]
        for metric in ("success_rate", "crash_rate", "target_collision_rate"):
            if number(table.get(metric)):
                tag = "00_Overview/04_%s_%s_bars_%s_%s" % (item["phase"], item["arm"], item["bars"], metric)
                overview[tag] = table[metric]
    if latest_train:
        mean_kl = latest_train["update"].get("final_mean_kl")
        if number(mean_kl):
            overview["00_Overview/05_latest_update_mean_KL"] = mean_kl
        if number(latest_train["duration_s"]):
            overview["00_Overview/06_latest_training_compute_s"] = latest_train["duration_s"]
    eta = None
    if current["state"] == "RUNNING" and runs[-1].get("eta_path"):
        candidate = read_json(runs[-1]["eta_path"], errors)
        if candidate and not candidate.get("unit_abort") and not candidate.get("unit_done"):
            # A stale estimate is not a current finish promise.
            eta_file = Path(runs[-1]["eta_path"])
            if now - eta_file.stat().st_mtime <= 120:
                eta = candidate.get("estimated_finish_kst_range")
    lines.extend(["", "Estimated finish (KST, heuristic): **%s**." % (" – ".join(eta) if eta else "unavailable / stopped")])
    records.append(record("overview:" + hashlib.sha256("\n".join(lines).encode()).hexdigest(), now, overview,
                          {"00_Overview/00_STATUS_KST_UTC": "\n".join(lines)}))
    return {"format": FORMAT, "observed_at": now, "observed_kst": kst, "observed_utc": utc,
            "states": states, "completed_training_cells": len(completed_keys),
            "planned_training_cells": planned_total, "accepted_update_cells": accepted_total,
            "latest_completed_training": latest_train, "metadata_errors": errors, "records": records}


class DashboardWriter:
    """Small TensorBoard protobuf writer; deliberately independent of torch."""
    def __init__(self, destination):
        from tensorboard.summary.writer.event_file_writer import EventFileWriter
        self.destination = Path(destination).resolve()
        repo = Path(__file__).resolve().parents[1]
        if self.destination == repo or repo in self.destination.parents:
            raise ValueError("dashboard output must be outside this Git checkout")
        if (self.destination.exists() and not (self.destination / "EXPORT_STATE.json").exists()
                and any(self.destination.iterdir())):
            raise ValueError("refusing to touch an existing non-dashboard directory")
        self.destination.mkdir(parents=True, exist_ok=True)
        self.lock = (self.destination / "EXPORT.lock").open("a")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state_path = self.destination / "EXPORT_STATE.json"
        if state_path.exists():
            state = json.loads(state_path.read_text())
            if state.get("format") != FORMAT:
                raise ValueError("not an owned dashboard destination")
        else:
            if any(p.name != "EXPORT.lock" for p in self.destination.iterdir()):
                raise ValueError("refusing to mix dashboard with existing raw events")
            state = {"format": FORMAT, "seen": [], "next_step": 0}
            state_path.write_text(json.dumps(state) + "\n")
        self.seen, self.next_step = set(state["seen"]), state["next_step"]
        self.writer = EventFileWriter(str(self.destination), max_queue_size=10, flush_secs=5)
        self._layout()

    def _event(self, summary, stamp, step):
        from tensorboard.compat.proto.event_pb2 import Event
        self.writer.add_event(Event(wall_time=stamp, step=step, summary=summary))

    def _layout(self):
        from tensorboard.compat.proto.summary_pb2 import Summary
        from tensorboard.compat.proto.tensor_pb2 import TensorProto
        from tensorboard.compat.proto.types_pb2 import DT_STRING
        from tensorboard.plugins.custom_scalar import layout_pb2, metadata
        layout = layout_pb2.Layout()
        for title, chart, tags in [
            ("00 Overview", "Actual status and completed updates", ["00_Overview/.*"]),
            ("01 Evaluation", "Initial policy — 170 / 205 bars", ["01_Evaluation/initial_policy/.*/bars_(170|205)/(success_rate|crash_rate|target_collision_rate|contact_episode_share)"]),
            ("01 Evaluation", "Round validation — 170 / 205 bars", ["01_Evaluation/round_validation_r.*/.*/bars_(170|205)/(success_rate|crash_rate|target_collision_rate|contact_episode_share)"]),
            ("01 Evaluation", "Final test — individual chunks", ["01_Evaluation/final_test_chunk_test_.*/.*/bars_(170|205)/(success_rate|crash_rate|target_collision_rate|contact_episode_share)"]),
            ("02 Learning", "KL and update acceptance", ["02_Training/.*/(final_mean_kl|rollback|ppo_actor_accepted|ppo_actor_rejected)"]),
            ("03 Performance", "Preparation / compute seconds", ["03_Performance/.*/.*_s"]),
            ("04 Resources", "GPU used / allocator MiB", ["04_Resources/(gpu_used_mb|torch_alloc_mb|torch_reserved_mb)"]),
        ]:
            category = next((c for c in layout.category if c.title == title), None)
            if category is None:
                category = layout.category.add(title=title)
            category.chart.add(title=chart, multiline=layout_pb2.MultilineChartContent(tag=tags))
        summary = Summary()
        summary.value.add(tag=metadata.CONFIG_SUMMARY_TAG,
                          metadata=metadata.create_summary_metadata(),
                          tensor=TensorProto(dtype=DT_STRING, string_val=[layout.SerializeToString()]))
        self._event(summary, time.time(), 0)

    def publish(self, snapshot):
        from tensorboard.compat.proto.summary_pb2 import Summary, SummaryMetadata
        from tensorboard.compat.proto.tensor_pb2 import TensorProto
        from tensorboard.compat.proto.tensor_shape_pb2 import TensorShapeProto
        from tensorboard.compat.proto.types_pb2 import DT_STRING
        for item in sorted(snapshot["records"], key=lambda r: r["wall_time"]):
            if item["key"] in self.seen:
                continue
            summary = Summary()
            for tag, value in item["scalars"].items():
                if number(value):
                    summary.value.add(tag=tag, simple_value=float(value))
            for tag, value in item["text"].items():
                metadata = SummaryMetadata()
                metadata.plugin_data.plugin_name = "text"
                summary.value.add(tag=tag, metadata=metadata,
                                  tensor=TensorProto(dtype=DT_STRING,
                                                     tensor_shape=TensorShapeProto(dim=[TensorShapeProto.Dim(size=1)]),
                                                     string_val=[value.encode("utf-8")]))
            self._event(summary, item["wall_time"], self.next_step)
            self.next_step += 1
            self.seen.add(item["key"])
        self.writer.flush()
        state = {"format": FORMAT, "seen": sorted(self.seen), "next_step": self.next_step}
        self._atomic("EXPORT_STATE.json", state)
        self._atomic("CURRENT.json", {k: v for k, v in snapshot.items() if k != "records"})

    def _atomic(self, name, data):
        tmp = self.destination / (name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(self.destination / name))

    def close(self):
        self.writer.close()
        self.lock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--logdir", required=True)
    parser.add_argument("--poll-seconds", type=float, default=30)
    parser.add_argument("--max-seconds", type=float, default=43200)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.poll_seconds < 5 or args.max_seconds <= 0 or args.max_seconds > 43200:
        raise ValueError("poll must be >=5s; hard runtime must be within (0,43200]s")
    started = time.monotonic()
    def load_config():
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        destination = Path(args.logdir).resolve()
        for run in config["runs"]:
            for key in ("run_dir", "outer_dir", "raw_tb_dir"):
                if not run.get(key):
                    continue
                source = Path(run[key]).resolve()
                if destination == source or destination in source.parents or source in destination.parents:
                    raise ValueError("dashboard and original metadata/event trees must be disjoint")
        return config
    load_config()  # Reject unsafe output paths before creating any output file.
    writer = DashboardWriter(args.logdir)
    try:
        while True:
            # Reload allows the owner to append a reviewed continuation run.
            config = load_config()
            snapshot = collect(config)
            writer.publish(snapshot)
            if args.once or time.monotonic() - started + args.poll_seconds >= args.max_seconds:
                break
            time.sleep(args.poll_seconds)
    finally:
        writer.close()


if __name__ == "__main__":
    main()
