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

from texture_reconstruction import VulkanReconstruction, reconstruct_luminance
from modern_textures import HASH, HASH_VERSION, atomic_write, pack_rgba8_dds, preview_tile, read_tile

RECIPE = 2
PROFILES = {"original": (1, 256, 0), "balanced": (2, 256, 48), "remastered": (4, 512, 128), "enhanced": (8, 768, 192)}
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
    usage: Counter = field(default_factory=Counter)
    mirror: tuple[bool, bool] = (False, False)


def digest(image):
    return hashlib.sha256(struct.pack("<II", *image.size) + image.tobytes()).hexdigest()


def five_bit_digest(image):
    rgb = image.convert("RGB").point(lambda value: value >> 3)
    return digest(Image.merge("RGBA", (*rgb.split(), image.getchannel("A"))))


def world_library(extracted):
    if not extracted:
        return {}, {}
    groups = {}
    for path in sorted((extracted / "world-textures").glob("texture_*_frame_*.png")):
        match = WORLD_PNG.fullmatch(path.name)
        if match:
            groups.setdefault(match[1], []).append(path)
    by_digest = {}
    by_five_bit = {}
    for images in groups.values():
        for path in images:
            try:
                with Image.open(path) as original:
                    if max(original.size) > 256:
                        continue
                    original = original.convert("RGBA")
                    key = digest(original)
                    quantized = five_bit_digest(original)
                    alpha = original.getchannel("A").histogram()
                    can_quantize = sum(alpha[1:255]) == 0
            except (OSError, ValueError):
                continue
            prior = by_digest.get(key, ("", False))
            by_digest[key] = (prior[0] or path.name, prior[1] or len(images) > 1)
            if can_quantize:
                by_five_bit.setdefault(quantized, []).append((path.name, len(images) > 1))
    return by_digest, by_five_bit


def masked_axis(tile, side, size, mode):
    mask = tile.get("mask" + side, 0)
    clamp = tile.get("cm" + side, 2)
    return type(mask) is int and 1 <= mask <= 8 and (1 << mask) == size and clamp == mode


def discover(roots, extracted):
    discovered = {}
    unsupported = {}
    library, quantized_library = world_library(extracted)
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
            sampler = tuple(masked_axis(metadata["tile"], axis, extent, 0)
                            for axis, extent in zip("st", image.size))
            mirror = tuple(masked_axis(metadata["tile"], axis, extent, 1)
                           for axis, extent in zip("st", image.size))
            if key in discovered:
                prior = discovered[key]
                prior.origins += 1
                prior.conflict |= prior.digest != signature
                prior.sampler = tuple(a and b for a, b in zip(prior.sampler, sampler))
                prior.mirror = tuple(a and b for a, b in zip(prior.mirror, mirror))
                continue
            provenance, animated = library.get(signature, ("", False))
            format_id, size_id, tlut = metadata["tile"]["fmt"], metadata["tile"]["siz"], metadata["tlut"]
            provenance_kind = "exact" if provenance else ""
            if (format_id, size_id, tlut) == (0, 2, "None"):
                candidates = quantized_library.get(five_bit_digest(image), ())
                animated |= any(variant for _, variant in candidates)
                if not provenance and len(candidates) == 1:
                    provenance, provenance_kind = candidates[0][0], "rgba5551"
            discovered[key] = Tile(key, image, sampler, signature, provenance, animated,
                                   metadata={"fmt": format_id, "siz": size_id, "tlut": tlut,
                                             "match": provenance_kind}, mirror=mirror)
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


def usage_counts(paths):
    result = {}
    for path in paths:
        data = json.loads(path.read_text())
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("textures"), dict):
            raise ValueError("Invalid private texture usage format")
        for key, counts in data["textures"].items():
            if not HASH.fullmatch(key) or not isinstance(counts, dict):
                raise ValueError("Invalid hash or counts in private texture usage")
            for kind in ("opaque_world", "other_world", "screen"):
                value = counts.get(kind, 0)
                if type(value) is not int or value < 0:
                    raise ValueError("Invalid private draw-reference count")
                result.setdefault(key, Counter())[kind] += value
    return result


def classify(tile, quality="remastered"):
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
    if tile.usage["screen"]:
        return "screen-or-shared", "skip", "used by screen-space or orthographic draws"
    if min(image.size) < 8 or max(image.size) > 4 * min(image.size):
        return "ui-strip-or-unknown", "skip", "small or strip-shaped"
    rgb = image.convert("RGB")
    palette = rgb.getcolors(16)
    if palette is not None or max(ImageStat.Stat(rgb).stddev) < 2:
        if tile.provenance and tile.usage["opaque_world"] >= 8 and not tile.usage["other_world"]:
            return "sign-or-flat-world", "conservative", "proven static world match and opaque campaign use"
        return "sign-decal-or-flat", "skip", "limited palette or flat colors"
    # IA/I/TLUT can hide cycling coverage, palettes and fonts. Expanded
    # routes require direct RGBA and one corroborating world-use signal.
    rgba = tile.metadata.get("fmt") == 0 and tile.metadata.get("tlut") == "None"
    world_only = tile.usage["opaque_world"] >= 8 and not tile.usage["other_world"]
    one_axis = any(tile.sampler) and rgba and min(image.size) >= 16 and max(image.size) <= 128
    if tile.provenance:
        evidence = ("unique RGBA5551 extracted world match" if tile.metadata.get("match") == "rgba5551"
                    else "exact extracted world match")
    elif all(tile.sampler):
        evidence = "opaque tile with two repeat axes"
    elif quality != "balanced" and rgba and one_axis and all(wrap or mirror for wrap, mirror in
                                                            zip(tile.sampler, tile.mirror)):
        evidence = "opaque direct RGBA with verified repeat and mirror axes"
    elif quality != "balanced" and world_only and rgba and (one_axis or quality == "enhanced"):
        evidence = "observed opaque campaign 3D draws with direct RGBA"
    else:
        return "vehicle-prop-or-unknown", "skip", "needs an exact world match or corroborating world draw evidence"
    means = ImageStat.Stat(rgb).mean
    if max(means) - min(means) < 26 and sum(means) / 3 < 135:
        category = "road-terrain-or-industrial"
    else:
        category = "building-prop-or-world"
    route = "detail" if all(tile.sampler) else "conservative"
    return category, route, evidence


def padded(image, periodic, pad, mirror=(False, False)):
    """Extend each axis according to its native sampler before resampling."""
    width, height = image.size
    result = Image.new("RGBA", (width + 2 * pad, height + 2 * pad))
    result.paste(image, (pad, pad))
    for left in (True, False):
        span = pad if periodic[0] or mirror[0] else 1
        start = 0 if left != periodic[0] else width - span
        strip = image.crop((start, 0, start + span, height))
        if mirror[0]:
            strip = strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        result.paste(strip.resize((pad, height)), (0 if left else pad + width, pad))
    for top in (True, False):
        span = pad if periodic[1] or mirror[1] else 1
        start = 0 if top != periodic[1] else height - span
        strip = result.crop((0, pad + start, result.width, pad + start + span))
        if mirror[1]:
            strip = strip.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        result.paste(strip.resize((result.width, pad)), (0, 0 if top else pad + height))
    return result


def enhance(tile, factor, method, quality="balanced", backend=None):
    width, height = tile.image.size
    pad = min(8 if backend else 3, width, height)
    expanded = padded(tile.image, tile.sampler, pad, tile.mirror)
    resampler = Image.Resampling.LANCZOS if method == "detail" else Image.Resampling.BICUBIC
    high = expanded.resize((expanded.width * factor, expanded.height * factor), resampler)
    if method == "detail" and quality != "balanced":
        neural = backend.reconstruct(expanded) if backend else None
        if backend and neural is None:
            return None
        high = reconstruct_luminance(high, neural, strong=quality == "enhanced")
    elif method == "detail":
        # The sharpening is intentionally small and applied across the padded seam.
        rgb = high.convert("RGB")
        detail = rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=18, threshold=5))
        rgb = Image.blend(rgb, detail, 0.55)
        rgb.putalpha(high.getchannel("A"))
        high = rgb
    margin = pad * factor
    high = high.crop((margin, margin, margin + width * factor, margin + height * factor))
    if method in {"mask", "soft-mask"}:
        alpha = tile.image.getchannel("A")
        sharp = alpha.resize(high.size, Image.Resampling.NEAREST)
        if method == "soft-mask":
            filtered = expanded.getchannel("A").resize(
                (expanded.width * factor, expanded.height * factor), Image.Resampling.BILINEAR)
            filtered = filtered.crop((margin, margin, margin + width * factor, margin + height * factor))
            sharp = Image.blend(sharp, filtered, 0.35)
        high.putalpha(sharp)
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
                         f'<br>{entry.get("draw_references", 0)} observed draws · {html.escape(entry["reason"])}</article>')
        parts.append("</details>")
    parts.append("</html>")
    atomic_write(path, "\n".join(parts).encode())


def generate(roots, extracted, output, quality, overrides=None, sheet=True, report_dir=None,
             usage_paths=(), neural_directory=None):
    maximum, max_size, budget = PROFILES[quality]
    tiles, unsupported, records = discover(roots, extracted)
    if records == 0:
        raise ValueError("No v5 capture records found. Enter the game and capture textures with F8.")
    for key, counts in usage_counts(usage_paths).items():
        if key in tiles:
            tiles[key].usage = counts
    backend = VulkanReconstruction(neural_directory) if neural_directory else None
    overrides = overrides or {}
    valid_methods = {"skip", "conservative", "detail", "alpha", "mask", "soft-mask"}
    for key, method in overrides.items():
        if key not in tiles or method not in valid_methods:
            raise ValueError(f"Override expects a decoded hash and one of {', '.join(sorted(valid_methods))}")
    output.mkdir(parents=True, exist_ok=True)
    report_dir = report_dir or output
    report_dir.mkdir(parents=True, exist_ok=True)
    selected, entries, unique, dimensions = [], {}, set(), {}
    cache_hits = new_files = pack_bytes = 0
    checksums = {}
    reconstruction_counts = Counter()
    disk_bytes = sum(p.stat().st_size for p in output.glob("*.dds")
                     if re.fullmatch(r"[a-f0-9]{64}\.dds", p.name))
    ranked_tiles = sorted(tiles.values(), key=lambda tile: (
        -tile.usage["opaque_world"], -tile.usage.total(), not bool(tile.provenance), tile.key))
    for tile in ranked_tiles:
        key = tile.key
        category, method, reason = classify(tile, quality)
        alpha = tile.image.getchannel("A").histogram()
        opaque = alpha[255] == tile.image.width * tile.image.height
        if key in overrides and not tile.conflict:
            method, reason = overrides[key], "manual override"
        if quality == "original":
            method, reason = "skip", "original profile"
        if not opaque and method in {"detail", "conservative"}:
            method, reason = "skip", "alpha textures need an explicit alpha or mask override"
        if method in {"mask", "soft-mask"} and sum(alpha[1:255]):
            method, reason = "skip", "binary-mask override requires binary alpha"
        factor = min(maximum if method == "detail" else min(2, maximum), max_size // max(tile.image.size))
        entry = {"status": "skipped", "category": category, "reason": reason,
                 "original_size": tile.image.size, "sampler_wrap": tile.sampler, "sampler_mirror": tile.mirror,
                 "alpha": "opaque" if opaque else ("binary" if not sum(alpha[1:255]) else "smooth"),
                 "draw_references": tile.usage.total(), "draw_usage": dict(tile.usage),
                 "confidence": ("high" if tile.provenance or all(tile.sampler) else "medium")
                 if method != "skip" else "protected",
                 "origin_count": tile.origins, "pixel_digest": tile.digest, "format": tile.metadata}
        if tile.provenance:
            entry["world_preview"] = tile.provenance
            if tile.metadata["match"] == "exact":
                entry["exact_world_preview"] = tile.provenance
        entries[key] = entry
        if method == "skip" or factor < 2:
            if method != "skip":
                entry["reason"] = "source reaches this profile's size limit"
            continue
        size = tuple(extent * factor for extent in tile.image.size)
        cost = 148 + sum(w*h*4 for w, h in mip_sizes(*size))
        use_neural = (backend and not backend.error and quality == "enhanced" and opaque
                      and method == "detail" and key not in overrides and all(tile.sampler)
                      and tile.usage["opaque_world"] >= 8 and not tile.usage["other_world"])
        name = None
        for reconstructor in ([backend, None] if use_neural else [None]):
            mode = reconstructor.identity if reconstructor else "local"
            recipe = (RECIPE, PIL_VERSION, tile.digest, tile.sampler, tile.mirror, factor, method, quality, mode)
            candidate = hashlib.sha256(json.dumps(recipe).encode()).hexdigest() + ".dds"
            file = output / candidate
            duplicate = candidate in unique
            if duplicate:
                name = candidate
                break
            if pack_bytes + cost > budget * MiB:
                entry["reason"] = "active pack budget exhausted"
                break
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
                if reconstructor:
                    reconstruction_counts["neural_cache_hits"] += 1
            except (OSError, ValueError):
                if disk_bytes - current_bytes + cost > 3 * budget * MiB:
                    entry["reason"] = "persistent cache budget exhausted"
                    break
                image = enhance(tile, factor, method, quality, reconstructor)
                if image is None:
                    reconstruction_counts["neural_fallbacks"] += 1
                    continue
                dds = encode_dds(image)
                validate_dds(dds, size)
                atomic_write(file, dds)
                checksum = hashlib.sha256(dds).hexdigest()
                atomic_write(file.with_suffix(".sha256"), (checksum + "\n").encode())
                disk_bytes += cost - current_bytes
                new_files += 1
                if reconstructor:
                    reconstruction_counts["neural_inferences"] += 1
            name = candidate
            unique.add(name)
            checksums[name] = checksum
            pack_bytes += cost
            break
        if name is None:
            continue
        dimensions[key] = size
        selected.append({"path": name, "hashes": {"rt64": key}})
        entry.update(status="enhanced", method=method, output_size=size, file=name,
                     dds_sha256=checksums[name], deduplicated=duplicate, reconstruction=mode)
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
              "reused": cache_hits, "generated": new_files,
              "observed_draw_references": sum(t.usage.total() for t in tiles.values()),
              "enhanced_draw_references": sum(e.get("draw_references", 0) for e in entries.values()
                                              if e["status"] == "enhanced"),
              **reconstruction_counts}
    if backend and backend.error:
        print(f"Warning: {backend.error}")
    if sheet:
        make_sheet(report_dir / "review.html", entries, tiles, output)
    database_bytes = (json.dumps(database, indent=2) + "\n").encode()
    manifest = {"format": "private RT64 transformation manifest 1", "profile": quality, "recipe_version": RECIPE,
                "database_sha256": hashlib.sha256(database_bytes).hexdigest(),
                "counts": counts, "categories": dict(Counter(v["category"] for v in entries.values())),
                "fallback_reasons": dict(Counter(e["reason"] for e in entries.values() if e["status"] != "enhanced")),
                "warnings": [backend.error] if backend and backend.error else [],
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
    build.add_argument("--usage", action="append", type=Path, default=[])
    build.add_argument("--neural-directory", type=Path)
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
                              overrides, not args.no_sheet, args.report_dir, args.usage, args.neural_directory)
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
