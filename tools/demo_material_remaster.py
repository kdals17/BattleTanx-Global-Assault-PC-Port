#!/usr/bin/env python3
"""Generate an independent material atlas, RT64 capture fixtures and comparison gallery."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from modern_textures import atomic_write
from remaster_textures import Tile, digest, discover, enhance, generate, material_enhance
from texture_reconstruction import VulkanReconstruction

NAMES = ("asphalt", "grass", "concrete", "painted-metal", "vehicle", "running-gear",
         "facade", "industrial", "cutout", "decal")
WRAPPED = {"asphalt", "grass", "concrete", "painted-metal", "running-gear", "industrial"}
PALETTE = {
    "asphalt": (59, 62, 64), "grass": (69, 100, 46), "concrete": (137, 128, 112),
    "painted-metal": (54, 98, 110), "vehicle": (114, 122, 63), "running-gear": (77, 78, 75),
    "facade": (155, 109, 81), "industrial": (114, 92, 64), "cutout": (0, 0, 0), "decal": (0, 0, 0),
}


def source_art(name):
    image = Image.new("RGBA", (32, 32), PALETTE[name] + (0 if name in {"cutout", "decal"} else 255,))
    d = ImageDraw.Draw(image)
    if name == "asphalt":
        d.polygon([(0, 6), (31, 6), (31, 12), (21, 15), (9, 12), (0, 12)], fill=(65, 66, 67))
        d.line([(2, 22), (10, 21), (16, 23), (26, 20)], fill=(51, 53, 55))
    elif name == "grass":
        for x, y, color in ((4, 5, (58, 89, 39)), (15, 14, (78, 109, 52)), (23, 23, (58, 87, 38))):
            d.ellipse((x, y, x + 7, y + 7), fill=color)
    elif name == "concrete":
        d.line((0, 16, 31, 16), fill=(96, 90, 80), width=2)
        d.line((0, 18, 31, 18), fill=(149, 141, 125))
        d.line([(12, 0), (12, 10), (13, 15)], fill=(119, 111, 99))
    elif name in {"painted-metal", "vehicle"}:
        c = PALETTE[name]
        shadow, light = tuple(v - 25 for v in c), tuple(v + 24 for v in c)
        d.rounded_rectangle((2, 3, 29, 28), radius=3, fill=light, outline=shadow, width=2)
        d.rectangle((5, 6, 26, 25), fill=c)
        d.line((8, 19, 23, 19), fill=shadow, width=2)
        for x in (6, 25):
            d.point([(x, 7), (x, 24)], fill=shadow)
        if name == "vehicle":
            d.polygon([(15, 8), (19, 11), (15, 14), (11, 11)], fill=(207, 192, 141))
            d.line((14, 11, 16, 11), fill=(69, 79, 44))
    elif name == "running-gear":
        for y in range(0, 32, 8):
            d.rectangle((0, y, 31, y + 5), fill=(65, 68, 67), outline=(43, 46, 46))
            d.line((5, y + 1, 26, y + 1), fill=(104, 108, 106))
            d.line((6, y + 5, 9, y + 3), fill=(118, 122, 119))
            d.line((24, y + 5, 27, y + 3), fill=(118, 122, 119))
    elif name == "facade":
        for y in range(1, 31, 5):
            d.line((0, y, 31, y), fill=(115, 78, 61))
            for x in range((y % 2) * 6, 32, 12):
                d.line((x, y, x, y + 4), fill=(115, 78, 61))
        for x in (4, 18):
            d.rectangle((x, 4, x + 9, 17), fill=(200, 170, 126))
            d.rectangle((x + 2, 6, x + 7, 14), fill=(53, 72, 77))
            d.line((x + 4, 6, x + 4, 14), fill=(134, 146, 141))
        d.rectangle((12, 22, 20, 31), fill=(71, 49, 46))
    elif name == "industrial":
        d.rectangle((2, 2, 29, 29), fill=(160, 128, 74), outline=(75, 61, 45), width=2)
        d.rectangle((5, 6, 26, 25), fill=(47, 49, 45))
        for x in range(7, 27, 4):
            d.line((x, 7, x, 24), fill=(119, 112, 88), width=2)
    elif name == "cutout":
        d.rectangle((3, 6, 28, 26), outline=(113, 147, 81, 255), width=2)
        for x in range(7, 29, 5):
            d.polygon([(x - 2, 25), (x, 8), (x + 2, 6), (x + 1, 24)], fill=(98, 139, 65, 255))
    elif name == "decal":
        for y in range(32):
            for x in range(32):
                distance = (((x - 15.5) / 13) ** 2 + ((y - 15.5) / 9) ** 2) ** 0.5
                red = 188 + (x % 4)
                alpha = round(190 * max(0, 1 - distance) ** 0.8)
                image.putpixel((x, y), (red, 109, 40, alpha))
    return image


def make_capture(output, images, keys):
    capture = output / "texture-captures" / "synthetic"
    capture.mkdir(parents=True, exist_ok=True)
    usage = {}
    overrides = {}
    for name, source in images.items():
        key = keys[name]
        raw = bytearray(4096)
        for y in range(32):
            for x in range(32):
                offset = y * 64 + ((x * 2) ^ (4 if y % 2 else 0))
                r, g, b, a = source.getpixel((x, y))
                raw[offset:offset + 2] = bytes((r, g))
                raw[2048 + offset:2050 + offset] = bytes((b, a))
        wraps = name in WRAPPED
        tile = {"width": 32, "height": 32, "tlut": "None", "tile": {
            "fmt": 0, "siz": 3, "line": 8, "tmem": 0, "palette": 0,
            "masks": 5 if wraps else 0, "maskt": 5 if wraps else 0,
            "cms": 0 if wraps else 2, "cmt": 0 if wraps else 2}}
        atomic_write(capture / f"{key}.v5.tmem", raw)
        atomic_write(capture / f"{key}.v5.tile.json", json.dumps(tile).encode())
        counter = "alpha_test_world" if name == "cutout" else "decal_world" if name == "decal" else "opaque_world"
        usage[key] = {counter: 120}
        if name == "decal":
            overrides[key] = "alpha"
        elif name != "cutout":
            overrides[key] = f"material:{name}"
    evidence = output / "synthetic-usage.json"
    atomic_write(evidence, json.dumps({"version": 2, "textures": usage}).encode())
    return capture, evidence, overrides


def authored_tiles(images, backend):
    for name, source in images.items():
        sampler = (name in WRAPPED,) * 2
        tile = Tile(name, source, sampler, digest(source))
        material = name if name not in {"cutout", "decal"} else None
        method = name if not material else "material"
        baseline = source
        if material:
            baseline = enhance(tile, 4 if name in WRAPPED else 2,
                               "detail" if name in WRAPPED else "conservative", "enhanced")
        procedural = material_enhance(tile, 4, method, "material-remastered", material)
        neural = material_enhance(tile, 4, method, "ultra", None, backend) if backend and name != "decal" else None
        hybrid = material_enhance(tile, 4, method, "material-remastered", material, backend) if neural else None
        ultra = material_enhance(tile, 6, method, "ultra", material, backend if neural else None)
        yield name, (source, baseline, procedural, neural, hybrid, ultra)


def gallery(output, rows):
    cell = 220
    destination = Image.new("RGB", (6 * (cell + 14) + 24, 54 + len(rows) * (cell + 42)), (23, 29, 33))
    draw = ImageDraw.Draw(destination)
    label = ImageFont.load_default(size=19)
    small = ImageFont.load_default(size=15)
    headers = ("Synthetic source", "MOD-013 deterministic", "Material reconstruction",
               "Stronger neural", "Remastered hybrid", "Ultra")
    for i, name in enumerate(headers):
        draw.text((12 + i * (cell + 14), 14), name, font=label, fill="#edf3f6")
    checker = Image.new("RGBA", (cell, cell), "#28343c")
    grid = ImageDraw.Draw(checker)
    for y in range(0, cell, 20):
        for x in range(0, cell, 20):
            if (x + y) // 20 % 2 == 0:
                grid.rectangle((x, y, x + 19, y + 19), fill="#3c4b50")
    for j, (name, images) in enumerate(rows):
        y = 54 + j * (cell + 42)
        draw.text((12, y - 22), name.replace("-", " ").title(), font=small, fill="#c6d0d5")
        for i, preview in enumerate(images):
            x = 12 + i * (cell + 14)
            if preview is None:
                draw.text((x + 10, y + 90), "Neural route inactive", font=small, fill="#a8b4bc")
                continue
            sampling = Image.Resampling.NEAREST if i == 0 else Image.Resampling.LANCZOS
            cell_img = Image.alpha_composite(checker, preview.resize((cell, cell), sampling))
            destination.paste(cell_img, (x, y))
    destination.save(output / "comparison.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--neural-directory", type=Path)
    parser.add_argument("--rt64-capture", type=Path, help="Use actual hashes from the synthetic RT64 preview")
    parser.add_argument("--vertical-slice", action="store_true", help="Also build the mission-one finish pack")
    parser.add_argument("--packs-only", action="store_true", help="Skip the swatch comparison image")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    images = {name: source_art(name) for name in NAMES}
    for name, image in images.items():
        image.save(args.output / f"source-{name}.png")
    atomic_write(args.output / "atlas.rgba", b"".join(image.tobytes() for image in images.values()))
    keys = {name: f"{i:016x}" for i, name in enumerate(NAMES, 1)}
    if args.rt64_capture:
        tiles = discover([args.rt64_capture], None)[0]
        captured_keys = {tile.digest: key for key, tile in tiles.items()}
        keys = {name: captured_keys.get(digest(image)) for name, image in images.items()}
        if any(key is None for key in keys.values()):
            parser.error("RT64 capture must contain every independently authored fixture")
    capture, evidence, overrides = make_capture(args.output, images, keys)
    capture = args.rt64_capture or capture
    if not args.packs_only:
        backend = VulkanReconstruction(args.neural_directory) if args.neural_directory else None
        gallery(args.output, list(authored_tiles(images, backend)))
        if backend and backend.error:
            raise SystemExit(backend.error)
    conservative = generate([capture], None, args.output / "pack-conservative", "enhanced",
                            report_dir=args.output / "conservative", usage_paths=[evidence])
    print("conservative", json.dumps(conservative), flush=True)
    if args.rt64_capture:
        # The small palette of some synthetic sources triggers the legacy
        # safeguard. Exercise its actual algorithms explicitly for the preview.
        legacy = {keys[name]: "detail" if name in WRAPPED else "conservative"
                  for name in NAMES if name not in {"cutout", "decal"}}
        generate([capture], None, args.output / "pack-conservative-example", "enhanced",
                 legacy, report_dir=args.output / "conservative-example", usage_paths=[evidence])
    qualities = ("material-remastered", "ultra")
    if args.vertical_slice:
        qualities += ("vertical-slice",)
    for quality in qualities:
        pack = args.output / f"pack-{quality}"
        report = args.output / quality
        for attempt in ("initial", "reuse"):
            result = generate([capture], None, pack, quality, overrides, report_dir=report,
                              usage_paths=[evidence], neural_directory=args.neural_directory)
            print(quality, attempt, json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
