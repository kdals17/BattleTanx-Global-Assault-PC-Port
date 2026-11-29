#!/usr/bin/env python3
"""Validate bounded native draw capture and correlate slots with an exported model."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path


def representative_draws(draws):
    hulls = [draw for draw in draws if draw["slot"] == 1] or draws
    frames = sorted({draw["frame"] for draw in hulls})
    result = []
    for label, start, end in (
        ("early", 0, (len(frames) + 2) // 3),
        ("middle", (len(frames) + 2) // 3, (2 * len(frames) + 2) // 3),
        ("late", (2 * len(frames) + 2) // 3, len(frames)),
    ):
        selected = set(frames[start:end])
        seen = set()
        count = 0
        phase_draws = [draw for draw in hulls if draw["frame"] in selected]
        if label == "late":
            phase_draws.reverse()
        for draw in phase_draws:
            identity = (draw["selected_lod"], tuple(draw["matrix"]))
            if identity in seen:
                continue
            seen.add(identity)
            result.append({"sample_phase": label, **draw})
            count += 1
            if count == 3:
                break
    return result


def queue_samples(lines):
    samples = []
    by_slot = Counter()
    for line in lines:
        if line.startswith("BTGA_QUEUE "):
            sample = json.loads(line.removeprefix("BTGA_QUEUE "))
            slot = sample.get("slot", 1)
            by_slot[slot] += 1
            if slot not in range(4) or by_slot[slot] > 12:
                raise ValueError("Queue sample limit exceeded or invalid slot")
            samples.append(sample)
    return samples


def analyze(lines: list[str], manifest: dict, submissions=()) -> dict:
    if not lines:
        raise ValueError("Capture is empty")
    header = json.loads(lines[0])
    if header.get("type") != "header" or header.get("version") != 1:
        raise ValueError("Capture header is unsupported")
    limit = header.get("max_records")
    if not isinstance(limit, int) or not 1 <= limit <= 256 or len(lines) - 1 > limit:
        raise ValueError("Capture record limit is invalid or exceeded")
    frames = header.get("max_frames")
    if not isinstance(frames, int) or not 1 <= frames <= 1800:
        raise ValueError("Capture frame limit is invalid")
    expected_slots = {entry["model_slot"] for entry in manifest["healthy_lod0_references"]}
    draws = []
    for line in lines[1:]:
        draw = json.loads(line)
        if draw.get("type") != "draw" or not isinstance(draw.get("frame"), int):
            raise ValueError("Malformed draw record")
        matrix = draw.get("matrix")
        if not isinstance(matrix, list) or len(matrix) != 16 or not all(
            isinstance(value, (int, float)) and math.isfinite(value) for value in matrix
        ):
            raise ValueError("Draw transform is invalid")
        if not isinstance(draw.get("slot"), int) or not (0 <= draw["slot"] < 263
                                                       or draw["slot"] == 0xFFFFFFFF):
            raise ValueError("Draw slot is invalid")
        if not isinstance(draw.get("selected_lod"), int) or not 0 <= draw["selected_lod"] <= 3:
            raise ValueError("Draw LOD is invalid")
        draws.append(draw)
    if draws and draws[-1]["frame"] - draws[0]["frame"] >= frames:
        raise ValueError("Capture frame limit was exceeded")
    frame_counts = Counter(draw["frame"] for draw in draws)
    per_frame = header.get("per_frame", limit)
    if not isinstance(per_frame, int) or not 1 <= per_frame <= 256 or any(
        count > per_frame for count in frame_counts.values()
    ):
        raise ValueError("Capture per-frame limit is invalid or exceeded")
    slot_counts = Counter(draw["slot"] for draw in draws if draw["slot"] != 0xFFFFFFFF)
    lod_counts = Counter(draw["selected_lod"] for draw in draws)
    hulls = [draw for draw in draws if draw["slot"] == 1]
    observed_bounds = {}
    for lod in sorted({draw["selected_lod"] for draw in hulls}):
        bounds = [tuple(draw["original_vertex_bounds"]) for draw in hulls
                  if draw["selected_lod"] == lod and draw.get("original_vertices_read")]
        if bounds:
            observed_bounds[lod] = sorted(set(bounds))[:4]
    submissions = list(submissions)
    components = {}
    for slot, name in enumerate(("turret", "hull", "left_track", "right_track")):
        items = [draw for draw in draws if draw["slot"] == slot]
        queued = [sample for sample in submissions if sample.get("slot", 1) == slot and "geometry" in sample]
        components[name] = {
            "draws_observed": len(items),
            "routes_prepared": sum(bool(d.get("routed_arena") or d.get("replacement_model")) for d in items),
            "submissions_sampled": len(queued),
            "lod_counts": dict(Counter(d["selected_lod"] for d in items)),
            "original_bounds": sorted({tuple(d["original_vertex_bounds"]) for d in items
                                       if d.get("original_vertices_read")})[:4],
            "submission_samples": queued,
            "draw_samples": representative_draws(items) if header.get("mode") == "vehicle" else [],
        }
    return {
        "model": manifest["model"],
        "mode": header.get("mode", "unspecified"),
        "components": components,
        "status": "captured" if draws else "empty_capture",
        "draw_count": len(draws),
        "replacement_draw_count": sum(bool(draw.get("replacement_model") or draw.get("routed_arena")) for draw in draws),
        "sampled_frame_count": len(frame_counts),
        "frame_source": header.get("frame_source", "legacy_game_counter"),
        "commands_scope": header.get("commands_scope", "prefix_only"),
        "matched_slots": sorted(expected_slots & slot_counts.keys()),
        "missing_slots": sorted(expected_slots - slot_counts.keys()),
        "unexpected_slots": sorted(slot_counts.keys() - expected_slots),
        "unresolved_draws": sum(draw["slot"] == 0xFFFFFFFF for draw in draws),
        "slot_counts": dict(sorted(slot_counts.items())),
        "lod_counts": dict(sorted(lod_counts.items())),
        "hull_lod_counts": dict(sorted(Counter(draw["selected_lod"] for draw in hulls).items())),
        "original_bounds_by_lod": observed_bounds,
        "unique_model_addresses": len({draw["model"] for draw in draws}),
        "first_frame": draws[0]["frame"] if draws else None,
        "last_frame": draws[-1]["frame"] if draws else None,
        "distinct_hull_matrices": len({tuple(draw["matrix"]) for draw in hulls}),
        "queue_samples": list(submissions),
        "sample": representative_draws(draws),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("diagnostic", type=Path)
    parser.add_argument("--submission-log", type=Path)
    parser.add_argument("--mode", default="unspecified")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    lines = args.capture.read_text().splitlines() if args.capture.is_file() else []
    samples = []
    if args.submission_log:
        with args.submission_log.open() as source:
            samples = queue_samples(source)
    if lines:
        report = analyze(lines, json.loads(args.diagnostic.read_text()), samples)
    else:
        report = {"mode": args.mode, "status": "empty_capture", "draw_count": 0,
                  "capture_file_created": args.capture.is_file(), "queue_samples": samples}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    if not report["draw_count"]:
        parser.exit(2, "Capture contains zero draw records. Check the launch log and try zero delay.\n")
    print(f"{report['draw_count']} draw records; {len(report['matched_slots'])} expected slots seen")


if __name__ == "__main__":
    main()
