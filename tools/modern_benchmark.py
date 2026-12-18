#!/usr/bin/env python3
"""Run a local benchmark and package a path-free summary."""

import argparse
import csv
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import zipfile
from collections import Counter
from pathlib import Path


def number(path):
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def cpu_ticks():
    try:
        fields = Path("/proc/stat").read_text().splitlines()[0].split()
        # guest and guest_nice are already part of the first eight fields.
        ticks = list(map(int, fields[1:9]))
        return sum(ticks), sum(ticks) - ticks[3] - ticks[4]
    except (OSError, IndexError, ValueError):
        return None, None


def process_ticks(pid, executable):
    # Count the game itself, excluding the launcher and unrelated processes.
    try:
        proc = Path("/proc") / str(pid)
        if not (proc / "exe").samefile(executable):
            return None
        fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        return int(fields[11]) + int(fields[12])  # utime + stime, thread group
    except (OSError, IndexError, ValueError):
        return None


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def identity(executable):
    # Do all reads before launching. Two packs can share the same rt64.json.
    result = {}
    try:
        result["binary_sha256"] = sha256(executable)
        result["checkout"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parent, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    pack = os.getenv("BTGA_TEXTURE_PACK")
    if not pack:
        result["pack"] = "original" if os.getenv("BTGA_TEXTURE_PACK_ONLY") == "1" else "unknown"
        return result
    try:
        root = Path(pack)
        if root.is_file():
            result["pack"] = sha256(root)
        else:
            files = [root / "rt64.json"] + sorted(
                f for f in root.rglob("*") if f.suffix.lower() in {".dds", ".png"})
            digest = hashlib.sha256()
            for file in files:
                digest.update(str(file.relative_to(root)).encode() + b"\0" + bytes.fromhex(sha256(file)))
            result["pack"] = digest.hexdigest()
    except OSError:
        result["pack"] = "unknown"
    return result


def gpu_counters():
    result = {}
    for busy in Path("/sys/class/drm").glob("card*/device/gpu_busy_percent"):
        if re.fullmatch(r"card[0-9]+", busy.parent.parent.name):
            identity = busy.parent.resolve().name
            if re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]", identity):
                result[identity] = busy
    return result


def collect(output, launch, executable):
    gpu_paths = gpu_counters()
    with (output / "game.log").open("w", encoding="utf-8") as log, (
        output / "utilization.csv"
    ).open("w", newline="", encoding="utf-8") as metrics:
        writer = csv.writer(metrics)
        writer.writerow(("time_us", "cpu_total", "cpu_busy", "process_ticks", *gpu_paths))
        with subprocess.Popen(launch, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace") as process:
            def read_log():
                for line in process.stdout:
                    log.write(line)
                    if line.startswith(("BTGA_VIDEO benchmark ", "BTGA_VIDEO texture capture ")):
                        print(line.removeprefix("BTGA_VIDEO ").strip().capitalize(), flush=True)

            reader = threading.Thread(target=read_log)
            reader.start()
            try:
                while process.poll() is None:
                    now = time.monotonic_ns() // 1000
                    writer.writerow((now, *cpu_ticks(), process_ticks(process.pid, executable),
                                     *(number(p) for p in gpu_paths.values())))
                    try:
                        process.wait(timeout=0.25)
                    except subprocess.TimeoutExpired:
                        continue
            except KeyboardInterrupt:
                process.terminate()
                process.wait()
            finally:
                reader.join()
    return process.returncode if process.returncode >= 0 else 128 - process.returncode


VEHICLE_COMPONENTS = ("turret", "hull", "left_track", "right_track")
AUTHORED_COLUMNS = tuple(f"authored_{part}" for part in VEHICLE_COMPONENTS)


def rows(path, columns):
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as stream:
        parsed = []
        reader = csv.DictReader(stream)
        campaign_columns = ("active_updates", "guest_clock", "gameplay", "world_draws",
                            "visibility_cap_hits", "resident_dds", "consumed_hashes")
        fields = set(reader.fieldnames or ())
        extension = campaign_columns if set(campaign_columns) <= fields else ()
        extension += tuple(name for name in ("guest_clock_rate_hz", "mission_one", "peripheral_vehicle_draws",
                                               "peripheral_other_draws", *AUTHORED_COLUMNS) if name in fields)
        for row in reader:
            try:
                parsed.append({key: int(row[key]) for key in (*columns, *extension)})
            except (ValueError, KeyError, TypeError):
                continue  # A forcibly closed process can leave a partial row.
    return parsed


def distribution(intervals):
    ordered = sorted(intervals)
    if not ordered:
        return {"intervals": 0}
    result = {"intervals": len(ordered), "duration_ms": round(sum(ordered), 3)}
    for percentile in (50, 90, 95, 99):
        result[f"p{percentile}_ms"] = ordered[math.ceil(len(ordered) * percentile / 100) - 1]
    result["max_ms"] = ordered[-1]
    result["slowest_1_percent_fps"] = round(1000 / statistics.mean(
        ordered[-math.ceil(len(ordered) / 100):]), 2)
    return result


def describe_frames(frames):
    visible = [f for f in frames if f["submitted"] and f["source_w"] and f["source_h"]]
    summary = {"successful_visible_presents": len(visible),
               "unsuccessful_presents": sum(not f["submitted"] for f in frames),
               "extra_presents": sum(f["extra"] for f in visible)}
    if len(visible) < 2:
        return summary, None
    first, last = visible[0], visible[-1]
    intervals = [(b["time_us"] - a["time_us"]) / 1000 for a, b in zip(visible, visible[1:])]
    elapsed = (last["time_us"] - first["time_us"]) / 1e6
    if elapsed <= 0 or min(intervals) <= 0:
        return summary, None
    slow = sorted(intervals, reverse=True)[:math.ceil(len(intervals) * .01)]
    sizes = Counter((x["source_w"], x["source_h"], x["output_w"], x["output_h"]) for x in visible)
    summary.update({
        "duration_seconds": elapsed,
        "frametimes": distribution(intervals),
        "gaps_over_20_ms": [
            {"start_us": a["time_us"] - first["time_us"], "duration_ms": delta,
             "active_start": a.get("gameplay"), "active_end": b.get("gameplay")}
            for a, b, delta in zip(visible, visible[1:], intervals) if delta > 20
        ],
        "low_target_met": statistics.mean(slow) <= 1000 / 55,
        "presentation_fps": round(len(intervals) / elapsed, 2),
        "mean_frametime_ms": round(statistics.mean(intervals), 2),
        "median_frametime_ms": round(statistics.median(intervals), 2),
        "slowest_1_percent_fps": round(1000 / statistics.mean(slow), 2),
        "worst_frametime_ms": round(max(intervals), 2),
        "vi_events_per_second": round(((last["vi"] - first["vi"]) % 2**32) / elapsed, 2),
        "guest_update_calls_per_second": round(((last["game_updates"] - first["game_updates"]) % 2**32) / elapsed, 2),
        "replacement_texture_lookups": last["replacement_uses"] - first["replacement_uses"],
        "rt64_input_rates_hz": dict(Counter(x["input_hz"] for x in visible)),
        "rt64_target_rates_hz": dict(Counter(x["target_hz"] for x in visible)),
        "effective_msaa_samples": dict(Counter(x["msaa"] for x in visible)),
        "presented_textures": [
            {"source": [sw, sh], "output": [ow, oh], "frames": count}
            for (sw, sh, ow, oh), count in sizes.most_common(8)
        ],
    })
    if "gameplay" in first:
        # Attribute intervals to their starting frame, retaining both endpoints for gaps.
        for flag, name in ((1, "active"), (0, "inactive")):
            summary[name] = distribution([d for f, d in zip(visible, intervals) if f["gameplay"] == flag])
        active_ms = sum(delta for f, delta in zip(visible, intervals) if f["gameplay"])
        active_updates = last["active_updates"] - first["active_updates"]
        clock_steps = [(b["guest_clock"] - a["guest_clock"]) % 2**32
                       for a, b in zip(visible, visible[1:])]
        clock_delta = sum(clock_steps)
        summary.update({
            "active_gameplay_percent": round(100 * active_ms / (elapsed * 1000), 2),
            "active_guest_updates": active_updates,
            "wide_world_draws": last["world_draws"] - first["world_draws"],
            "visibility_cap_hits": last["visibility_cap_hits"] - first["visibility_cap_hits"],
            "peak_resident_replacement_files": max(f["resident_dds"] for f in visible),
            "distinct_replacement_hashes_used_this_launch": max(f["consumed_hashes"] for f in visible),
        })
        for name in ("peripheral_vehicle_draws", "peripheral_other_draws"):
            if name in first:
                summary[name] = last[name] - first[name]
        if all(name in first for name in AUTHORED_COLUMNS):
            summary["rt64_authored_triangles"] = {
                part: last[name] - first[name] for part, name in zip(VEHICLE_COMPONENTS, AUTHORED_COLUMNS)
            }
        if "mission_one" in first:
            summary["mission_one_present_percent"] = round(100 * sum(f["mission_one"] for f in visible) / len(visible), 2)
        divisors = {f.get("guest_clock_rate_hz") for f in visible if f.get("guest_clock_rate_hz")}
        if len(divisors) == 1:
            divisor = divisors.pop()
            # N64ModernRuntime pinned timer.cpp uses 46,875 counts/ms.
            summary["guest_clock_conversion_rate_hz"] = divisor
            summary["runtime_os_counter_rate_hz"] = 46875000
            summary["expected_guest_clock_ticks_per_second"] = round(30 * 46875000 / divisor, 2)
        if active_ms >= max(5000, 900 * elapsed) and active_updates > 0 and 0 < clock_delta <= 120 * elapsed:
            summary["simulation_timing"] = "measured"
            summary["active_guest_updates_per_second"] = round(1000 * active_updates / active_ms, 2)
            summary["guest_clock_ticks_per_second"] = round(clock_delta / elapsed, 2)
        else:
            summary["simulation_timing"] = "insufficient gameplay or discontinuous game clock"
    else:
        summary["simulation_timing"] = "legacy capture without gameplay evidence"
    return summary, (first["time_us"], last["time_us"])


def describe_utilization(path, bounds):
    if not path.is_file() or bounds is None:
        return {}
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        devices = [key for key in reader.fieldnames or () if re.fullmatch(r"[0-9a-f:.]+", key)]
        try:
            scoped = [row for row in reader if bounds[0] <= int(row["time_us"]) <= bounds[1]]
        except (KeyError, ValueError, TypeError):
            return {}
    gpu = {device: [int(row[device]) for row in scoped if (row.get(device) or "").isdigit()]
           for device in devices}
    usage = {"amd_gpu_busy_percent_by_pci": {device: round(statistics.mean(samples), 2)
                                             for device, samples in gpu.items() if samples}}
    cpu = [(int(r["cpu_total"]), int(r["cpu_busy"])) for r in scoped
           if (r.get("cpu_total") or "").isdigit() and (r.get("cpu_busy") or "").isdigit()]
    if len(cpu) > 1 and cpu[-1][0] > cpu[0][0]:
        usage["system_cpu_busy_percent"] = round(100 * (cpu[-1][1] - cpu[0][1]) /
                                                 (cpu[-1][0] - cpu[0][0]), 2)
    samples = [(int(r["time_us"]), int(r["process_ticks"])) for r in scoped
               if (r.get("process_ticks") or "").isdigit()]
    if len(samples) >= 2:
        span = samples[-1][0] - samples[0][0]
        ticks = samples[-1][1] - samples[0][1]
        if span > 0 and ticks >= 0:
            usage["process_cpu_percent_one_core"] = round(1e8 * ticks / os.sysconf("SC_CLK_TCK") / span, 2)
            usage["process_sample_seconds"] = span / 1e6
    return usage


def describe_log(path):
    counts = Counter()
    settings = []
    sampled_components = set()
    stopped = None
    if path.is_file():
        with path.open(encoding="utf-8", errors="replace") as log:
            for line in log:
                if line.startswith("BTGA_QUEUE "):
                    try:
                        event = json.loads(line.removeprefix("BTGA_QUEUE "))
                        if event.get("slot") in range(4):
                            sampled_components.add(("turret", "hull", "left_track", "right_track")[event["slot"]])
                    except (ValueError, TypeError):
                        pass
                elif match := re.fullmatch(r"BTGA_VIDEO settings (scale=[0-9.]+ aspect=[0-9a-z_:]+ target=\d+ "
                                           r"requested_msaa=\d+ vsync=[01] grade=[0-9.]+ filter=[0-2] three_point=[01]"
                                           r"(?: tone=[0-9.]+ wide_world=[01])?(?: mission_one_look=[01])?(?: atmosphere=[0-9.]+ surface=[0-9.]+)?)\s*", line):
                    settings.append(dict(kv.split("=") for kv in match[1].split()))
                elif match := re.fullmatch(r"BTGA_VIDEO texture_packs_loaded=(\d+)\s*", line):
                    counts["last_reported_pack_count"] = int(match[1])
                elif match := re.fullmatch(r"BTGA_VIDEO texture_bindings_registered=(\d+)\s*", line):
                    counts["last_registered_bindings"] = int(match[1])
                elif "fallback" in line and line.startswith(("BTGA_HULL ", "BTGA_VEHICLE ")):
                    counts["sampled_vehicle_fallbacks"] += 1
                    if match := re.search(r"\breason=([a-z_]+)\s*$", line):
                        counts[f"fallback_{match[1]}"] += 1
                elif line.startswith(("BTGA_VIDEO texture pack load failed", "BTGA_VIDEO launch texture pack missing",
                                      "JSON parsing error:", "Failed to load file system as")):
                    counts["texture_pack_errors"] += 1
                elif line.startswith("BTGA_VIDEO benchmark stopped"):
                    stopped = "automatic" if " automatically " in line else "manual"
                elif re.match(r"^(RT64 renderer setup failed|Failed to create swap chain|Vulkan error:)", line):
                    counts["renderer_errors"] += 1
                elif match := re.fullmatch(r"BTGA_SHUTDOWN (window_close|renderer_begin|renderer_end|"
                                           r"join_timeout|workers_joined|runtime_returned|controllers_closed|audio_closed|window_destroyed|sdl_quit|host_cleanup_complete)\s*", line):
                    counts[f"shutdown_{match[1]}"] += 1
    return settings, sorted(sampled_components), dict(counts), stopped


def pack_counts():
    manifest = os.environ.get("BTGA_REMASTER_MANIFEST")
    pack = os.environ.get("BTGA_TEXTURE_PACK")
    if not manifest or not pack:
        return {}
    try:
        report = json.loads(Path(manifest).read_text())
        database = (Path(pack) / "rt64.json").read_bytes()
        if report["database_sha256"] != hashlib.sha256(database).hexdigest():
            return {}
        counts = report["counts"]
        limits = dict.fromkeys(("source_hashes", "enhanced_hashes", "unique_dds", "original_fallbacks",
                                "neural_cache_hits", "neural_inferences", "neural_fallbacks"), 8192)
        limits["pack_bytes"] = limits["estimated_texture_payload_bytes"] = 192 * 1024 * 1024
        for name in ("observed_draw_references", "enhanced_draw_references", "uncaptured_draw_references"):
            limits[name] = 2**63 - 1
        return {key: counts[key] for key, limit in limits.items()
                if key in counts and type(counts[key]) is int and 0 <= counts[key] <= limit}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def bundle(directory, preset, vehicle, status, build=None):
    frames = rows(directory / "frames.csv",
                  ("time_us", "output_w", "output_h", "source_w", "source_h", "input_hz", "target_hz",
                   "msaa", "extra", "submitted", "vi", "game_updates", "replacement_uses"))
    render, bounds = describe_frames(frames)
    settings, sampled, events, stopped = describe_log(directory / "game.log")
    utilization = describe_utilization(directory / "utilization.csv", bounds)
    textures = pack_counts()
    if "enhanced_hashes" in textures:
        textures["unregistered_pack_bindings"] = max(0, textures["enhanced_hashes"] -
                                                    events.get("last_registered_bindings", 0))
    try:
        requested = int(os.environ.get("BTGA_BENCHMARK_SECONDS", "60"))
    except ValueError:
        requested = 60
    complete = bool(bounds and requested == 60 and bounds[1] - bounds[0] >= 60_000_000
                    and stopped == "automatic")
    sufficient = complete and render.get("active_gameplay_percent", 0) >= 90
    build = build or {}
    checks = {
        "complete_60s": complete,
        "active_campaign": sufficient and render.get("mission_one_present_percent", 0) >= 90,
        "presentation": bool(frames) and all(
            (f["source_w"], f["source_h"], f["output_w"], f["output_h"],
             f["target_hz"], f["msaa"]) == (2560, 1440, 2560, 1440, 60, 2) for f in frames),
        "simulation": 29 <= render.get("active_guest_updates_per_second", 0) <= 31,
        "identity": bool(build.get("binary_sha256") and build.get("pack", "unknown") != "unknown"),
        "process_sample": utilization.get("process_sample_seconds", 0) >= 59,
        "clean_exit": (status == 0 and not events.get("shutdown_join_timeout")
                       and events.get("shutdown_workers_joined") == 1
                       and events.get("shutdown_host_cleanup_complete") == 1),
        "render_ok": not (events.get("renderer_errors") or events.get("texture_pack_errors")
                          or render["unsuccessful_presents"]),
    }
    outcome = "inconclusive"
    if all(checks.values()):
        outcome = "pass" if render["low_target_met"] else "fail"
    summary = {"format": "BTGA benchmark 4", "preset": preset, "requested_vehicle": vehicle,
               "frames_sha256": sha256(directory / "frames.csv") if (directory / "frames.csv").is_file() else None,
               "identity": build, "checks": checks, "low_target_fps": 55, "outcome": outcome,
               "process_exit_status": status, "capture_stop": stopped, "capture_target_seconds": requested,
               "sustained_gameplay_interval": sufficient,
               "render": render, "utilization": utilization,
               "settings": settings, "texture_pack": textures, "sampled_vehicle_components": sampled, "events": events}
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    label = os.environ.get("BTGA_BENCHMARK_LABEL", "")
    if label not in {"MOD-014", "MOD-015", "MOD-016", "MOD-017", "MOD-018"}:
        label = "MOD-013"
    lines = [f"{label} · {preset} · process exit {status}"]
    if bounds:
        mode = render["presented_textures"][0]
        source, output = ("×".join(map(str, mode[key])) for key in ("source", "output"))
        lines.extend([
            f"{render['duration_seconds']} s · {render['presentation_fps']} FPS · "
            f"1% low {render['slowest_1_percent_fps']} FPS · "
            f"{render['median_frametime_ms']} ms median",
            f"Most frequent internal texture {source} · output {output} · "
            f"{render['extra_presents']} extra presents",
            f"{render['vi_events_per_second']} VI/s",
            f"Texture replacement uses {render['replacement_texture_lookups']} · "
            f"vehicle samples {', '.join(sampled) or 'none'}",
        ])
        if render["simulation_timing"] == "measured":
            lines.append(f"{render['active_guest_updates_per_second']} gameplay updates/s · "
                         f"{render['guest_clock_ticks_per_second']} guest clock ticks/s")
            if "expected_guest_clock_ticks_per_second" in render:
                lines.append(f"Guest conversion {render['guest_clock_conversion_rate_hz']} Hz · "
                             f"expected retail clock {render['expected_guest_clock_ticks_per_second']} units/s")
        else:
            lines.append("Simulation timing unavailable for this capture.")
        if not sufficient:
            lines.append("Short or interrupted capture. Keep playing until the automatic stop for a sustained sample.")
    else:
        lines.append("No timed gameplay interval. Press F9 once during active campaign play.")
    if bounds and not stopped:
        lines.append("The session ended before the capture stop.")
    lines.append(f"60 s qualification {outcome} · 1% low target 55 FPS")
    lines.extend(f"Missing or failed check {key}" for key, value in checks.items() if not value)
    if "process_cpu_percent_one_core" in utilization:
        lines.append(f"Game CPU {utilization['process_cpu_percent_one_core']}% (100% per core)")
    if "system_cpu_busy_percent" in utilization:
        lines.append(f"System CPU busy {utilization['system_cpu_busy_percent']}%")
    for device, percent in utilization.get("amd_gpu_busy_percent_by_pci", {}).items():
        lines.append(f"GPU {device} busy {percent}%")
    (directory / "summary.txt").write_text("\n".join(lines) + "\n")
    destination = directory / "benchmark.zip"
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for filename in ("summary.json", "summary.txt"):
            archive.write(directory / filename, filename)
    print("\n".join(lines))
    print(f"Bundle {destination}")
    return summary


def qualify_pair(first, second):
    """Screen two independent captures of the same original-geometry pack."""
    required = ("complete_60s", "active_campaign", "presentation", "simulation",
                "identity", "process_sample", "clean_exit", "render_ok")
    for sample in (first, second):
        if (sample["format"] != "BTGA benchmark 4" or sample["low_target_fps"] != 55
                or sample["preset"] != "geometry" or sample["requested_vehicle"] != "original"
                or not all(sample["checks"][key] is True for key in required)
                or not sample["settings"] or sample["events"].get("last_reported_pack_count") != 1
                or sample["events"].get("last_registered_bindings", 0) <= 0
                or type(sample["render"]["low_target_met"]) is not bool
                or not all(re.fullmatch("[0-9a-f]{64}", value or "") for value in
                           (sample["frames_sha256"], sample["identity"]["binary_sha256"], sample["identity"]["pack"]))):
            return "inconclusive"
    if (first["frames_sha256"] == second["frames_sha256"]
            or first["identity"] != second["identity"] or first["settings"] != second["settings"]):
        return "inconclusive"
    return "pass" if all(s["render"]["low_target_met"] for s in (first, second)) else "fail"


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Use --qualify-pair FIRST.json SECOND.json to check two summaries.")
    if sys.argv[1:2] == ["--qualify-pair"]:
        parser.add_argument("--qualify-pair", nargs=2, type=Path, required=True)
        paths = parser.parse_args().qualify_pair
        try:
            outcome = qualify_pair(*(json.loads(path.read_text()) for path in paths))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            outcome = "inconclusive"
        print(f"Two 60 s samples at 55 FPS 1% low or higher · {outcome}")
        raise SystemExit({"pass": 0, "fail": 1, "inconclusive": 3}[outcome])
    parser.add_argument("directory", type=Path)
    parser.add_argument("preset", choices=("modern", "geometry", "slice", "remastered", "enhanced", "conservative", "ultra", "performance", "original"))
    parser.add_argument("vehicle", choices=("cinder-enhanced", "cinder-standard", "custom", "original", "breakwater", "imported"))
    parser.add_argument("launch", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.launch:
        parser.error("missing game launch command")
    executable = Path(os.getenv("BTGA_BENCHMARK_BINARY", args.launch[0])).resolve()
    build = identity(executable)
    status = collect(args.directory, args.launch, executable)
    bundle(args.directory, args.preset, args.vehicle, status, build)
    raise SystemExit(status)


if __name__ == "__main__":
    main()
