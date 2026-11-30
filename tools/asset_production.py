#!/usr/bin/env python3
"""Audit local assets and stage a reversible RT64 replacement registry."""

import argparse
import fcntl
import hashlib
import json
import os
import time
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

from verify_rom import EXPECTED_SHA1, EXPECTED_SHA256
from modern_textures import HASH, HASH_VERSION, atomic_write
from remaster_textures import digest, discover, validate_dds

ROOT = Path(__file__).resolve().parents[1]
PACK_BUDGET = 128 * 1024 * 1024


def read_json(path):
    return json.loads(path.read_text())


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def scan_files(root):
    files = {}
    first_seen = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        key = path.relative_to(root).as_posix()
        checksum = sha256(path)
        first = first_seen.setdefault(checksum, key)
        files[key] = {"sha256": checksum, "bytes": path.stat().st_size,
                      "duplicate_of": first if first != key else None}
    return files


def index_image(extracted, entry, files):
    file = entry["file"]
    if file not in files:
        return
    try:
        with Image.open(extracted / file) as image:
            if image.format != "PNG" or list(image.size) != entry["dimensions"]:
                entry["extraction"] = "format or size mismatch"
            else:
                entry["pixel_digest"] = digest(image.convert("RGBA"))
    except (OSError, ValueError):
        entry["extraction"] = "invalid image"


def recognize(extracted, models, files):
    """Use the retail inventory indices as identities. Binary chunks can overlap."""
    report = extracted / "reports"
    entries = {}

    def add(category, index, status, file=None, **metadata):
        key = f"{category}:{index}"
        entries[key] = {"category": category, "decode": status, "file": file, **metadata}
        if file is not None:
            entries[key]["extraction"] = "present" if file in files else "missing"
        return entries[key]

    for row in read_json(extracted / "raw/manifest.json")["regions"]:
        file = f"raw/{row['file']}"
        entry = add("raw_region", row["name"], "lossless bytes", file,
                    rom_kind=row["kind"], rom_offset=row["start"])
        if file in files and files[file]["sha256"] != row["sha256"]:
            entry["extraction"] = "checksum mismatch"

    texture_fields = ("texture_offset", "texture_size", "state_offset", "state_size")
    texture_uses = {}
    for index, row in enumerate(read_json(report / "world-textures.json")["textures"]):
        texture_uses[tuple(row[field] for field in texture_fields)] = f"world_texture_usage:{index}"
        refs = {key: value for key, value in row.items() if key != "status"}
        count = row.get("frame_count", 0)
        add("world_texture_usage", index, row["status"], **refs)
        if row["status"] != "exact":
            continue
        for frame in range(count):
            file = f"world-textures/texture_{index:04d}_frame_{frame:02d}.png"
            entry = add("world_texture_frame", f"{index}:{frame}", "image", file,
                        dimensions=[row["width"], row["height"]], palette_variant=count > 1)
            index_image(extracted, entry, files)
        for frame, offset in enumerate(row["palette_offsets"]):
            add("texture_palette_use", f"{index}:{frame}", "indexed palette reference",
                pool_offset=row["texture_offset"] + offset)

    for row in read_json(extracted / "images/manifest.json")["images"]:
        file = f"images/{row['file']}"
        entry = add("image_table", row["table_index"], "image", file,
                    dimensions=[row["width"], row["height"]], format=row["format"],
                    rom_offset=row["rom_start"], decoded_sha256=row["decoded_sha256"])
        index_image(extracted, entry, files)

    for row in read_json(extracted / "worlds/manifest.json")["worlds"]:
        fields = ("group_count", "placement_count", "model_count", "part_count", "reference_count")
        name = row["name"]
        file = f"worlds/{name}/world.json"
        add("world", name, "structured", file,
            **{field: row[field] for field in fields}, decoded_sha256=row["decoded_sha256"])
        if file in files:
            world = read_json(extracted / file)
            for index, model in enumerate(world["models"]):
                add("world_model", f"{name}:{index}", "model descriptor", descriptor=model)
            for index, placement in enumerate(world["placements"]):
                add("world_placement", f"{name}:{index}", "placement record", placement=placement)
            for index, part in enumerate(world["parts"]):
                first = part["first_reference"]
                refs = world["references"][first:first + part["reference_count"]]
                materials = [texture_uses.get(tuple(ref[field] for field in texture_fields)) for ref in refs]
                add("world_part", f"{name}:{index}", "part descriptor", descriptor=part,
                    texture_usage_refs=materials)

    for row in read_json(report / "geometry.json")["chunks"]:
        fields = ("vertex_count", "triangle_count", "bounds", "pool_offset", "reference_count")
        add("world_geometry_chunk", row["index"], row["status"],
            **{field: row.get(field) for field in fields})
    for row in read_json(report / "display-lists.json")["pools"]:
        for index, chunk in enumerate(row["chunks"]):
            add("display_list_chunk", f"{row['name']}:{index}",
                chunk.get("status", "command inventory"))
    for row in read_json(report / "scripts.json")["scripts"]:
        add("script", row["index"], "structured", stream_count=row["stream_count"])
    for row in read_json(report / "libmus.json")["files"]:
        add("audio_file", row["index"], "container inventory", rom_offset=row["start"],
            source_sha256=row["sha256"])
    for file in files:
        if file.startswith("libmus/waves/") and file.endswith(".adpcm"):
            add("audio_wave", file, "encoded ADPCM", file)
    if models.is_file():
        for row in read_json(models)["vehicles"]:
            add("vehicle", row["name"], row["status"], bounds=row.get("bounds"),
                unresolved_components=row.get("unresolved_components"))
    return entries


def runtime_map(tiles, entries):
    """Map identical decoded pixels, retaining ambiguity and capture conflicts."""
    by_digest = defaultdict(list)
    by_preview = {}
    for key, entry in entries.items():
        if "pixel_digest" in entry:
            by_digest[entry["pixel_digest"]].append(key)
            if entry["category"] == "world_texture_frame":
                by_preview[Path(entry["file"]).name] = key
    mappings = {}
    for key, tile in sorted(tiles.items()):
        candidates = []
        proof = None
        if not tile.conflict:
            candidates = by_digest[tile.digest]
            if candidates:
                proof = "exact RGBA"
            elif tile.metadata.get("match") == "rgba5551" and tile.provenance in by_preview:
                candidates = [by_preview[tile.provenance]]
                proof = "unique world RGBA5551 candidate"
        mappings[key] = {
            "candidates": candidates, "proof": proof, "conflict": tile.conflict,
            "dimensions": tile.image.size, "pixel_digest": tile.digest, "format": tile.metadata,
            "wrap": tile.sampler, "mirror": tile.mirror, "animated_or_palette_variant": tile.animated,
        }
        for candidate in candidates:
            entries[candidate].setdefault("runtime_candidates", []).append(key)
            if proof == "exact RGBA" and len(candidates) == 1:
                entries[candidate].setdefault("runtime_hashes", []).append(key)
    return mappings


def stage_pack(source, manifest, output, registry, mappings=None):
    """Validate each cached entry before atomically updating the active database."""
    config = {"autoPath": "rt64", "hashVersion": HASH_VERSION, "configurationVersion": 3}
    database = {"configuration": config, "textures": []}
    report = {"textures": {}}
    if source is not None:
        report = read_json(manifest)
        database_bytes = (source / "rt64.json").read_bytes()
        if report["database_sha256"] != hashlib.sha256(database_bytes).hexdigest():
            raise ValueError("Existing pack and transformation report are from different runs")
        database = json.loads(database_bytes)
        if any(database["configuration"].get(key) != value for key, value in config.items()):
            raise ValueError("Unsupported RT64 database configuration")
    output.mkdir(parents=True, exist_ok=True)
    mappings = mappings or {}
    seen = set()
    published = {}
    content = set()
    disabled_hashes = set(registry["disable_hashes"])
    disabled_groups = set(registry["disable_groups"])
    statuses = {}
    selected = []
    memory_bytes = 0
    writes = hits = 0
    for binding in database["textures"]:
        key, name = binding["hashes"]["rt64"], binding["path"]
        if not HASH.fullmatch(key) or not int(key, 16) or key in seen:
            raise ValueError("Invalid or duplicate runtime hash in source database")
        seen.add(key)
        record = report["textures"][key]
        group = record["category"]
        status = statuses[key] = {"group": group, "state": "original", "method": record.get("method"),
                                  "source_pixels": record.get("pixel_digest")}
        if not registry["enabled"] or key in disabled_hashes or group in disabled_groups:
            status["fallback"] = "disabled by registry"
            continue
        try:
            if len(name) != 68 or not name.endswith(".dds") or any(c not in "0123456789abcdef" for c in name[:64]):
                raise ValueError("invalid source DDS name")
            if record["status"] != "enhanced" or record["file"] != name:
                raise ValueError("source report does not authorize this binding")
            observed = mappings.get(key)
            if observed and (observed["conflict"] or observed["pixel_digest"] != record["pixel_digest"]):
                raise ValueError("source pixels conflict with saved runtime captures")
            expected = tuple(record["output_size"])
            original_size = record.get("original_size")
            if original_size is not None:
                width, height = original_size
                if not 0 < width <= expected[0] or not 0 < height <= expected[1] or (
                        width * expected[1] != height * expected[0]):
                    raise ValueError("replacement changes source aspect ratio")
            if name not in published:
                source_dds = source / name
                if source_dds.stat().st_size > 4 * 1024 * 1024:
                    raise ValueError("DDS file exceeds supported size")
                dds = source_dds.read_bytes()
                checksum = hashlib.sha256(dds).hexdigest()
                if (record["dds_sha256"] != checksum or
                        source_dds.with_suffix(".sha256").read_text().strip() != checksum):
                    raise ValueError("checksum mismatch")
                dimensions = validate_dds(dds, expected)
                opaque = min(dds[151::4]) == 255
                if record.get("alpha") == "opaque" and not opaque:
                    raise ValueError("opaque source has transparent replacement pixels")
                destination = output / f"{checksum}.dds"
                if checksum not in content:
                    if memory_bytes + len(dds) - 148 > PACK_BUDGET:
                        raise ValueError("texture memory budget")
                    if destination.is_file() and sha256(destination) == checksum:
                        hits += 1
                    else:
                        atomic_write(destination, dds)
                        writes += 1
                    content.add(checksum)
                    memory_bytes += len(dds) - 148
                published[name] = dimensions, destination.name, checksum, opaque
            dimensions, asset, checksum, opaque = published[name]
            if dimensions != expected or record["dds_sha256"] != checksum:
                raise ValueError("binding dimensions or checksum mismatch")
            if record.get("alpha") == "opaque" and not opaque:
                raise ValueError("opaque source has transparent replacement pixels")
        except (OSError, KeyError, TypeError, ValueError) as error:
            status["fallback"] = str(error) if isinstance(error, ValueError) else "missing or invalid cached asset"
            continue
        selected.append({"path": asset, "hashes": {"rt64": key}})
        status.update(state="packaged", dimensions=dimensions, output=asset,
                      compatibility="capture corroborated" if observed else "source manifest",
                      processing=record.get("processing"), recipe_version=report.get("recipe_version"))
    active = json_bytes({**database, "textures": selected})
    for key, record in report["textures"].items():
        statuses.setdefault(key, {"state": "original", "fallback": record.get("reason"),
                                  "group": record["category"]})
    benchmark = {
        "database_sha256": hashlib.sha256(active).hexdigest(),
        "counts": {
            "source_hashes": len(statuses), "enhanced_hashes": len(selected),
            "unique_dds": len(content), "original_fallbacks": len(statuses) - len(selected),
            "estimated_texture_payload_bytes": memory_bytes,
            "pack_bytes": memory_bytes + 148 * len(content),
        },
    }
    atomic_write(output / "transformations.json", json_bytes(benchmark))
    atomic_write(output / "rt64.json", active)
    return statuses, {"source_bindings": len(seen), "packaged_bindings": len(selected),
                      "original_fallbacks": len(statuses) - len(selected), "dds_cache_hits": hits,
                      "dds_staged": writes, "texture_payload_bytes": memory_bytes,
                      "new_artwork_generated": 0, "runtime_consumed": None,
                      "packaged_processing_methods": Counter(
                          s["processing"] for s in statuses.values() if s.get("processing")),
                      "packaged_with_capture_match": sum(
                          s.get("compatibility") == "capture corroborated" for s in statuses.values()),
                      "fallback_reasons": Counter(s["fallback"] for s in statuses.values()
                                                  if s.get("fallback"))}


def run(args):
    started = time.monotonic()
    extracted = args.extracted.resolve()
    out = args.output.resolve()
    if sha256(args.rom) != EXPECTED_SHA256:
        raise ValueError("Unsupported local ROM SHA-256")
    if (read_json(extracted / "rom-layout.json")["rom_sha1"] != EXPECTED_SHA1 or
            read_json(extracted / "raw/manifest.json")["source_image_sha256"] != EXPECTED_SHA256):
        raise ValueError("Extraction manifest is for a different ROM")
    files = scan_files(extracted)
    entries = recognize(extracted, args.models, files)
    tiles, unsupported, count = discover(args.capture, extracted)
    mappings = runtime_map(tiles, entries)
    stats = {"capture_records": count, "decoded_runtime_hashes": len(tiles),
             "unsupported_runtime_hashes": len(unsupported),
             "unique_exact_assets": sum(bool(e.get("runtime_hashes")) for e in entries.values()),
             "unique_exact_hashes": sum(
                 m["proof"] == "exact RGBA" and len(m["candidates"]) == 1 for m in mappings.values()),
             "ambiguous_exact_hashes": sum(
                 m["proof"] == "exact RGBA" and len(m["candidates"]) > 1 for m in mappings.values()),
             "quantized_candidate_hashes": sum(
                 m["proof"] == "unique world RGBA5551 candidate" for m in mappings.values()),
             "capture_conflicts": sum(m["conflict"] for m in mappings.values()),
             "unmatched_hashes": sum(not m["candidates"] and not m["conflict"] for m in mappings.values())}
    aggregate = {"schema": 1, "file_count": len(files),
                 "extraction_bytes": sum(f["bytes"] for f in files.values()),
                 "duplicate_files": sum(f["duplicate_of"] is not None for f in files.values()),
                 "file_extensions": Counter(Path(name).suffix for name in files),
                 "recognized_records": Counter(e["category"] for e in entries.values()),
                 "decode_by_category": {
                     category: Counter(e["decode"] for e in entries.values() if e["category"] == category)
                     for category in sorted({e["category"] for e in entries.values()})},
                 "verified_paths": Counter(e["extraction"] for e in entries.values() if "extraction" in e),
                 "mapping": stats}
    registry_path = out / "registry.json"
    registry = read_json(registry_path) if registry_path.exists() else {
        "enabled": True, "disable_hashes": [], "disable_groups": []}
    if not isinstance(registry.get("enabled"), bool) or any(
        not isinstance(registry.get(field), list) or any(not isinstance(item, str) for item in registry[field])
        for field in ("disable_hashes", "disable_groups")
    ):
        raise ValueError("Invalid replacement registry")
    replacements, aggregate["production"] = stage_pack(
        args.source_pack, args.source_manifest, out / "pack", registry, mappings)
    out.mkdir(parents=True, exist_ok=True)
    if not registry_path.exists():
        atomic_write(registry_path, json_bytes(registry))
    atomic_write(out / "catalog.json", json_bytes({"schema": 1, "files": files, "assets": entries,
                 "runtime_mappings": mappings, "unsupported_captures": unsupported,
                 "replacements": replacements}))
    aggregate["duration_seconds"] = round(time.monotonic() - started, 3)
    atomic_write(out / "aggregate.json", json_bytes(aggregate))
    print(json_bytes(aggregate).decode(), end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rom", "extracted", "models", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--capture", type=Path, action="append", default=[])
    parser.add_argument("--source-pack", type=Path)
    parser.add_argument("--source-manifest", type=Path)
    args = parser.parse_args()
    args.output = args.output.resolve()
    protected = [args.extracted.resolve(), ROOT, args.models.resolve().parent]
    if any(args.output.is_relative_to(path.resolve()) for path in args.capture):
        parser.error("The output directory cannot be inside a texture capture")
    if args.source_pack:
        protected.append(args.source_pack.resolve())
    if args.source_manifest:
        protected.append(args.source_manifest.resolve().parent)
    if any(args.output.is_relative_to(path) or path.is_relative_to(args.output) for path in protected):
        parser.error("Use a private output directory separate from the checkout and all source assets")
    if bool(args.source_pack) != bool(args.source_manifest):
        parser.error("--source-pack and --source-manifest must be supplied together")
    try:
        os.umask(0o077)
        args.output.mkdir(parents=True, exist_ok=True)
        with (args.output / ".production.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            run(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Asset production: {error}\n")


if __name__ == "__main__":
    main()
