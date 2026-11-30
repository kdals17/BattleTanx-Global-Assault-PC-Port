#!/usr/bin/env python3
"""Build and audit a local RT64 texture pack from the user's v5 TMEM captures."""

import argparse
import base64
import hashlib
import html
import io
import json
import re
import struct
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

try:
    from PIL import Image, ImageFilter, ImageStat, __version__ as PIL_VERSION
except ImportError:
    raise SystemExit("Install Pillow in the build container (sudo apt install python3-pil).")

from modern_textures import HASH, HASH_VERSION, atomic_write, pack_rgba8_dds, preview_tile, read_tile

RECIPE = 1
PROFILES = {"balanced": (2, 256, 48), "remastered": (4, 512, 128), "enhanced": (8, 768, 192)}
MiB = 1024 * 1024
MAX_SOURCES = 8192
FILE = re.compile(r"([0-9a-f]{16})\.v5\.tile\.json")
WORLD_PNG = re.compile(r"texture_(\d+)_frame_(\d+)\.png")


@dataclass
class Tile:
    key: str
    image: Image.Image
    sampler: tuple[bool, bool]
    digest: str
    provenance: str = ""
    animated: bool = False
    conflict: bool = False
    origins: int = 1
    metadata: dict = field(default_factory=dict)


def digest(image):
    return hashlib.sha256(struct.pack("<II", *image.size) + image.tobytes()).hexdigest()


def world_library(extracted):
    if not extracted:
        return {}
    groups = {}
    for path in sorted((extracted / "world-textures").glob("texture_*_frame_*.png")):
        match = WORLD_PNG.fullmatch(path.name)
        if match:
            groups.setdefault(match[1], []).append(path)
    by_digest = {}
    for images in groups.values():
        for path in images:
            try:
                with Image.open(path) as original:
                    if max(original.size) > 256:
                        continue
                    key = digest(original.convert("RGBA"))
            except (OSError, ValueError):
                continue
            prior = by_digest.get(key, ("", False))
            by_digest[key] = (prior[0] or path.name, prior[1] or len(images) > 1)
    return by_digest


def wraps(tile, side, size):
    mask = tile.get("mask" + side, 0)
    clamp = tile.get("cm" + side, 2)
    # Mirror is another sampling mode. Treat it as clamped for reconstruction.
    return type(mask) is int and 1 <= mask <= 8 and (1 << mask) == size and clamp == 0


def discover(roots, extracted):
    discovered = {}
    unsupported = {}
    library = world_library(extracted)
    index_groups = {}
    records = 0
    for root in sorted({path.resolve() for path in roots}):
        for path in sorted(root.glob(f"*.v{HASH_VERSION}.tile.json")):
            m = FILE.fullmatch(path.name)
            if not m:
                continue
            records += 1
            if records > MAX_SOURCES:
                raise ValueError(f"Capture limit of {MAX_SOURCES} records exceeded")
            key = m[1]
            try:
                width, height, metadata, raw = read_tile(root, key)
                pixels = preview_tile(width, height, metadata, raw)
            except (OSError, ValueError, IndexError, KeyError, TypeError):
                unsupported[key] = "missing, invalid or unsupported TMEM/tile layout"
                continue
            image = Image.frombytes("RGBA", (width, height), pixels)
            signature = digest(image)
            sampler = (wraps(metadata["tile"], "s", width), wraps(metadata["tile"], "t", height))
            if key in discovered:
                prior = discovered[key]
                prior.origins += 1
                prior.conflict |= prior.digest != signature
                prior.sampler = tuple(a and b for a, b in zip(prior.sampler, sampler))
                continue
            provenance, animated = library.get(signature, ("", False))
            discovered[key] = Tile(key, image, sampler, signature, provenance, animated,
                                   metadata={"fmt": metadata["tile"]["fmt"], "siz": metadata["tile"]["siz"],
                                             "tlut": metadata["tlut"]})
            if metadata["tlut"] != "None" and metadata["tile"]["siz"] < 2:
                # Same indices with changing RGBA can be palette animation or a
                # shared palette variant. Either benefits from staying original.
                indices = preview_tile(width, height, {"tile": {**metadata["tile"], "fmt": 4},
                                                        "tlut": "None"}, raw)
                group = (width, height, hashlib.sha256(indices[::4]).digest())
                index_groups.setdefault(group, []).append(key)
    for keys in index_groups.values():
        if len({discovered[key].digest for key in keys}) > 1:
            for key in keys:
                discovered[key].animated = True
    return discovered, {k: v for k, v in unsupported.items() if k not in discovered}, records


def classify(tile):
    image = tile.image
    alpha = image.getchannel("A").histogram()
    if tile.conflict:
        return "hash-conflict", "skip", "same hash decoded to different pixels"
    if tile.animated:
        return "possible-animation", "skip", "multi-frame extraction match or shared indices with palette changes"
    if alpha[255] == 0 and alpha[0] == image.width * image.height:
        return "transparent", "skip", "fully transparent"
    if alpha[255] != image.width * image.height:
        category = "hud-font-or-decal" if sum(alpha[1:255]) == 0 else "effects-or-transparent"
        return category, "skip", "alpha or blend semantics require review"
    if min(image.size) < 8 or max(image.size) > 4 * min(image.size):
        return "ui-strip-or-unknown", "skip", "small or strip-shaped"
    rgb = image.convert("RGB")
    palette = rgb.getcolors(16)
    if palette is not None or max(ImageStat.Stat(rgb).stddev) < 2:
        return "sign-decal-or-flat", "skip", "limited palette or flat colors"
    if not tile.provenance and not all(tile.sampler):
        return "vehicle-prop-or-unknown", "skip", "no exact world match or complete repeat metadata"
    means = ImageStat.Stat(rgb).mean
    if max(means) - min(means) < 26 and sum(means) / 3 < 135:
        category = "road-terrain-or-industrial"
    else:
        category = "building-prop-or-world"
    route = "detail" if all(tile.sampler) else "conservative"
    evidence = "exact extracted world match" if tile.provenance else "opaque tile with two repeat axes"
    return category, route, evidence


def padded(image, periodic, pad):
    """Extend each axis according to its native sampler before resampling."""
    width, height = image.size
    result = Image.new("RGBA", (width + 2 * pad, height + 2 * pad))
    result.paste(image, (pad, pad))
    for left in (True, False):
        column = ((0, pad) if not left else (width - pad, width)) if periodic[0] else (
            (0, 1) if left else (width - 1, width))
        strip = image.crop((column[0], 0, column[1], height))
        result.paste(strip.resize((pad, height)), (0 if left else pad + width, pad))
    for top in (True, False):
        row = ((0, pad) if not top else (height - pad, height)) if periodic[1] else (
            (0, 1) if top else (height - 1, height))
        strip = result.crop((0, pad + row[0], result.width, pad + row[1]))
        result.paste(strip.resize((result.width, pad)), (0, 0 if top else pad + height))
    return result


def enhance(tile, factor, method):
    width, height = tile.image.size
    pad = min(3, width, height)
    expanded = padded(tile.image, tile.sampler, pad)
    resampler = Image.Resampling.LANCZOS if method == "detail" else Image.Resampling.BICUBIC
    high = expanded.resize((expanded.width * factor, expanded.height * factor), resampler)
    if method == "detail":
        # The sharpening is intentionally small and applied across the padded seam.
        rgb = high.convert("RGB")
        detail = rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=18, threshold=5))
        rgb = Image.blend(rgb, detail, 0.55)
        rgb.putalpha(high.getchannel("A"))
        high = rgb
    margin = pad * factor
    high = high.crop((margin, margin, margin + width * factor, margin + height * factor))
    if method == "mask":
        high.putalpha(tile.image.getchannel("A").resize(high.size, Image.Resampling.NEAREST))
    return high


def mip_sizes(width, height):
    while True:
        yield width, height
        if width == height == 1:
            break
        width, height = max(1, width // 2), max(1, height // 2)


def encode_dds(image):
    sizes = list(mip_sizes(*image.size))
    width, height = image.size
    levels = [image.tobytes()]
    level = image
    for size in sizes[1:]:
        # Pillow RGBA box resizing filters premultiplied data, preserving soft
        # transparency and preventing transparent RGB from bleeding into edges.
        level = level.resize(size, Image.Resampling.BOX)
        levels.append(level.tobytes())
    return pack_rgba8_dds(width, height, levels)


def validate_dds(data, expected=None):
    if len(data) < 148 or data[:4] != b"DDS ":
        raise ValueError("Missing DDS header")
    header = struct.unpack_from("<36I", data, 4)
    width, height = header[3], header[2]
    if not 1 <= width <= 768 or not 1 <= height <= 768 or (expected and (width, height) != expected):
        raise ValueError("Unexpected DDS dimensions")
    if (header[0], header[1], header[4], header[18:21], header[31:]) != (
        124, 0x2100F, width * 4, (32, 4, 0x30315844), (28, 3, 0, 1, 0)
    ):
        raise ValueError("Expected RGBA8 DDS DX10 layout")
    sizes = list(mip_sizes(width, height))
    if header[6] != len(sizes) or len(data) != 148 + sum(w*h*4 for w, h in sizes):
        raise ValueError("Invalid DDS mip chain")
    return width, height


def validate_pack(output, database, dimensions=None):
    config = database["configuration"]
    if config["hashVersion"] != HASH_VERSION or config["autoPath"] != "rt64":
        raise ValueError("Wrong database format or hash version")
    validated = {}
    ids = set()
    for item in database["textures"]:
        key, name = item["hashes"]["rt64"], item["path"]
        if not HASH.fullmatch(key) or int(key, 16) == 0 or key in ids:
            raise ValueError("Invalid or duplicate RT64 hash")
        if not re.fullmatch(r"[a-f0-9]{64}\.dds", name):
            raise ValueError("Invalid DDS asset name")
        ids.add(key)
        if name not in validated:
            file = output / name
            data = file.read_bytes()
            if file.with_suffix(".sha256").read_text().strip() != hashlib.sha256(data).hexdigest():
                raise ValueError("DDS checksum differs")
            validated[name] = validate_dds(data)
        if dimensions is not None and validated[name] != dimensions[key]:
            raise ValueError("Pack replaced a hash with the wrong dimensions")
    return len(ids), len(validated)


def thumbnail(image):
    preview = image.copy()
    if min(preview.size) < 64:
        multiplier = max(1, 70 // max(preview.size))
        preview = preview.resize((preview.width * multiplier, preview.height * multiplier),
                                 Image.Resampling.NEAREST)
    preview.thumbnail((128, 96))
    output = io.BytesIO()
    preview.save(output, "PNG")
    return base64.b64encode(output.getbuffer()).decode()


def make_sheet(path, entries, tiles, output):
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8"><title>Private texture review</title>
<style>body{background:#151d24;color:#e6eef3;font:15px system-ui;margin:24px}
article{display:inline-block;vertical-align:top;background:#242f39;padding:12px;margin:4px;width:285px}
img{height:84px;width:132px;object-fit:contain;image-rendering:auto;background:#111820}
code{overflow-wrap:anywhere}summary{cursor:pointer}</style>
<h1>Private texture review</h1><p>Before and after use the same display size.</p>"""]
    for transformed in (True, False):
        title = "Enhanced textures" if transformed else "Original fallbacks and review"
        parts.append(f'<details {"open" if transformed else ""}><summary>{title}</summary>')
        for key, entry in entries.items():
            if (entry["status"] == "enhanced") != transformed:
                continue
            left = thumbnail(tiles[key].image) if key in tiles else ""
            right = ""
            if transformed:
                data = (output / entry["file"]).read_bytes()
                size = tuple(entry["output_size"])
                after = Image.frombytes("RGBA", size, data[148:148 + size[0] * size[1] * 4])
                right = thumbnail(after)
            previews = "".join(f'<img alt="{label}" loading="lazy" src="data:image/png;base64,{src}">'
                              for label, src in (("Before", left), ("After", right)) if src)
            parts.append(f'<article><code>{key}</code> · {html.escape(entry["category"])}<br>{previews}'
                         f'<br>{html.escape(entry["reason"])}</article>')
        parts.append("</details>")
    parts.append("</html>")
    atomic_write(path, "\n".join(parts).encode())


def generate(roots, extracted, output, quality, overrides=None, sheet=True, report_dir=None):
    maximum, max_size, budget = PROFILES[quality]
    tiles, unsupported, records = discover(roots, extracted)
    if records == 0:
        raise ValueError("No v5 capture records found. Enter the game and capture textures with F8.")
    overrides = overrides or {}
    valid_methods = {"skip", "conservative", "detail", "alpha", "mask"}
    for key, method in overrides.items():
        if key not in tiles or method not in valid_methods:
            raise ValueError(f"Override expects a decoded hash and one of {', '.join(sorted(valid_methods))}")
    output.mkdir(parents=True, exist_ok=True)
    report_dir = report_dir or output
    report_dir.mkdir(parents=True, exist_ok=True)
    selected, entries, unique, dimensions = [], {}, set(), {}
    cache_hits = new_files = pack_bytes = 0
    checksums = {}
    disk_bytes = sum(p.stat().st_size for p in output.glob("*.dds")
                     if re.fullmatch(r"[a-f0-9]{64}\.dds", p.name))
    for key, tile in sorted(tiles.items(), key=lambda kv: (not bool(kv[1].provenance), kv[0])):
        category, method, reason = classify(tile)
        alpha = tile.image.getchannel("A").histogram()
        opaque = alpha[255] == tile.image.width * tile.image.height
        if key in overrides and not tile.conflict:
            method, reason = overrides[key], "manual override"
        if not opaque and method in {"detail", "conservative"}:
            method, reason = "skip", "alpha textures need an explicit alpha or mask override"
        if method == "mask" and sum(alpha[1:255]):
            method, reason = "skip", "binary-mask override requires binary alpha"
        factor = min(maximum if method == "detail" else min(2, maximum), max_size // max(tile.image.size))
        entry = {"status": "skipped", "category": category, "reason": reason,
                 "original_size": tile.image.size, "sampler_wrap": tile.sampler,
                 "alpha": "opaque" if opaque else ("binary" if not sum(alpha[1:255]) else "smooth"),
                 "origin_count": tile.origins, "pixel_digest": tile.digest, "format": tile.metadata}
        if tile.provenance:
            entry["exact_world_preview"] = tile.provenance
        entries[key] = entry
        if method == "skip" or factor < 2:
            if method != "skip":
                entry["reason"] = "source reaches this profile's size limit"
            continue
        size = tuple(extent * factor for extent in tile.image.size)
        cost = 148 + sum(w*h*4 for w, h in mip_sizes(*size))
        recipe = (RECIPE, PIL_VERSION, tile.digest, tile.sampler, factor, method)
        name = hashlib.sha256(json.dumps(recipe).encode()).hexdigest() + ".dds"
        file = output / name
        duplicate = name in unique
        if not duplicate and pack_bytes + cost > budget * MiB:
            entry["reason"] = "active pack budget exhausted"
            continue
        if not duplicate:
            current_bytes = file.stat().st_size if file.is_file() else 0
            try:
                if current_bytes != cost:
                    raise ValueError("cache size differs")
                dds = file.read_bytes()
                validate_dds(dds, size)
                checksum = hashlib.sha256(dds).hexdigest()
                if file.with_suffix(".sha256").read_text().strip() != checksum:
                    raise ValueError("cache checksum differs")
                cache_hits += 1
            except (OSError, ValueError):
                if disk_bytes - current_bytes + cost > 2 * budget * MiB:
                    entry["reason"] = "persistent cache budget exhausted"
                    continue
                dds = encode_dds(enhance(tile, factor, method))
                validate_dds(dds, size)
                atomic_write(file, dds)
                checksum = hashlib.sha256(dds).hexdigest()
                atomic_write(file.with_suffix(".sha256"), (checksum + "\n").encode())
                disk_bytes += cost - current_bytes
                new_files += 1
            unique.add(name)
            checksums[name] = checksum
            pack_bytes += cost
        dimensions[key] = size
        selected.append({"path": name, "hashes": {"rt64": key}})
        entry.update(status="enhanced", method=method, output_size=size, file=name,
                     dds_sha256=checksums[name], deduplicated=duplicate)
    for key, reason in sorted(unsupported.items()):
        entries[key] = {"status": "unsupported", "category": "unsupported", "reason": reason}
    database = {"configuration": {"configurationVersion": 3, "hashVersion": HASH_VERSION, "autoPath": "rt64",
                                  "defaultOperation": "preload", "defaultShift": "half"},
                "textures": selected}
    validate_pack(output, database, dimensions)
    counts = {"records": records, "source_hashes": len(entries), "enhanced_hashes": len(selected),
              "unique_dds": len(unique), "original_fallbacks": len(entries) - len(selected),
              "unsupported": len(unsupported), "possible_animation": sum(t.animated for t in tiles.values()),
              "deduplicated_replacements": len(selected) - len(unique), "pack_bytes": pack_bytes,
              "reused": cache_hits, "generated": new_files}
    if sheet:
        make_sheet(report_dir / "review.html", entries, tiles, output)
    database_bytes = (json.dumps(database, indent=2) + "\n").encode()
    manifest = {"format": "private RT64 transformation manifest 1", "profile": quality, "recipe_version": RECIPE,
                "database_sha256": hashlib.sha256(database_bytes).hexdigest(),
                "counts": counts, "categories": dict(Counter(v["category"] for v in entries.values())),
                "textures": entries}
    atomic_write(report_dir / "transformations.json", (json.dumps(manifest, indent=2) + "\n").encode())
    atomic_write(output / "rt64.json", database_bytes)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    build = sub.add_parser("build")
    build.add_argument("output", type=Path)
    build.add_argument("captures", type=Path, nargs="+")
    build.add_argument("--profile", choices=PROFILES, default="remastered")
    build.add_argument("--extracted", type=Path)
    build.add_argument("--overrides", type=Path)
    build.add_argument("--report-dir", type=Path)
    build.add_argument("--no-sheet", action="store_true")
    validate = sub.add_parser("validate")
    validate.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            overrides = json.loads(args.overrides.read_text()) if args.overrides else None
            if overrides is not None and not isinstance(overrides, dict):
                raise ValueError("Overrides must be an object keyed by RT64 hash")
            counts = generate(args.captures, args.extracted, args.output, args.profile,
                              overrides, not args.no_sheet, args.report_dir)
            print(f"{args.profile.capitalize()} pack · {counts['source_hashes']} hashes · "
                  f"{counts['enhanced_hashes']} enhanced · {counts['original_fallbacks']} original · "
                  f"{counts['reused']} cached DDS files")
        else:
            ids, files = validate_pack(args.output, json.loads((args.output / "rt64.json").read_text()))
            print(f"Pack validated · {ids} RT64 bindings · {files} unique DDS files")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
