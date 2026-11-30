#!/usr/bin/env python3
"""Author original urban texture tiles and build owner-local RT64 bindings."""

import argparse
import base64
import hashlib
import json
import math
import random
import re
import struct
import tempfile
from pathlib import Path

from n64_texture import encode_png_rgba, rgba16

HASH_VERSION = 5  # Pinned RT64 TMEMHasher::CurrentHashVersion.
HASH = re.compile(r"[0-9a-f]{16}")
MATERIALS = ("asphalt", "concrete", "facade", "painted-steel")


def periodic_field(size, rng):
    values = [rng.uniform(-1, 1) for _ in range(size * size)]

    def sample(u, v):
        x, y = u * size, v * size
        ix, iy = math.floor(x), math.floor(y)
        dx, dy = x - ix, y - iy
        dx, dy = dx * dx * (3 - 2 * dx), dy * dy * (3 - 2 * dy)
        a, b = ix % size, (ix + 1) % size
        c, d = iy % size * size, (iy + 1) % size * size
        return (values[c+a] * (1-dx) + values[c+b] * dx) * (1-dy) + (
            values[d+a] * (1-dx) + values[d+b] * dx) * dy

    return sample


def render_tile(material, width, height):
    rng = random.Random(67413 + MATERIALS.index(material))
    macro = periodic_field(5, rng)
    wear = periodic_field(23, rng)
    texture = periodic_field(83, rng)
    pixels = bytearray()
    for y in range(height):
        v = (y + .5) / height
        for x in range(width):
            u = (x + .5) / width
            grain = texture(u, v)
            variation = macro(u, v)
            wear_sample = wear(u, v)
            if material == "asphalt":
                value = 58 + 12 * variation + 11 * wear_sample + 20 * grain
                if wear_sample < -.56 and grain > .23:
                    value += 25 * grain
                rgb = (value * .99, value * 1.02, value * 1.08)
            elif material == "concrete":
                seam = min(abs(u * 2 - round(u * 2)), abs(v * 2 - round(v * 2)))
                value = 116 + 21 * variation + 10 * wear_sample + 12 * grain
                value -= max(0, .018 - seam) * 2900
                if grain < -.68:
                    value -= 23
                rgb = (value * 1.05, value * 1.00, value * .91)
            elif material == "facade":
                pane_x, pane_y = (u * 3) % 1, (v * 3) % 1
                border = min(pane_x, pane_y, 1 - pane_x, 1 - pane_y)
                if border < .079 or abs(pane_x - .5) < .021:
                    value = 108 + wear_sample * 14 + grain * 11
                    rgb = (value * 1.06, value * 1.03, value)
                else:
                    value = 46 + 25 * (1 - pane_y) + 25 * variation + 9 * grain
                    value += max(0, .14 - abs(pane_y - .27 - .21 * pane_x)) * 57
                    rgb = (value * .65, value, value * 1.19)
            else:
                rib = .5 + .5 * math.cos(u * math.tau * 8)
                value = 1 + .18 * variation + .14 * wear_sample + .13 * grain
                value *= .7 + .23 * rib + .13 * (.5 + .5 * math.sin(u * math.tau * 8))
                rgb = (146 * value, 103 * value, 51 * value)
                if wear_sample > .4 and grain < -.27:
                    rgb = (74 * value, 67 * value, 58 * value)
            pixels.extend((*[round(max(0, min(channel, 255))) for channel in rgb], 255))
    return bytes(pixels)


def dds_rgba8(width, height, pixels):
    """Encode an opaque DDS DX10 RGBA8 texture and its complete box-filtered mip chain."""
    levels = [pixels]
    w, h = width, height
    while w > 1 or h > 1:
        nw, nh = max(1, w // 2), max(1, h // 2)
        mip = bytearray()
        for y in range(nh):
            for x in range(nw):
                offsets = [4 * (sy * w + sx)
                           for sy in range(y * h // nh, (y + 1) * h // nh)
                           for sx in range(x * w // nw, (x + 1) * w // nw)]
                mip.extend(sum(pixels[i + c] for i in offsets) // len(offsets) for c in range(4))
        pixels = bytes(mip)
        levels.append(pixels)
        w, h = nw, nh
    return pack_rgba8_dds(width, height, levels)


def pack_rgba8_dds(width, height, levels):
    """Write the common DDS header around a caller-supplied RGBA mip chain."""
    header = (124, 0x2100F, height, width, width * 4, 0, len(levels), *(0,) * 11,
              32, 4, 0x30315844, 0, 0, 0, 0, 0, 0x401008, 0, 0, 0, 0)
    dx10 = (28, 3, 0, 1, 0)  # DXGI_FORMAT_R8G8B8A8_UNORM, 2D, one surface.
    return b"DDS " + struct.pack("<31I5I", *header, *dx10) + b"".join(levels)


def read_tile(directory, hash_id):
    stem = f"{hash_id}.v{HASH_VERSION}"
    if not HASH.fullmatch(hash_id) or int(hash_id, 16) == 0:
        raise ValueError(f"Invalid RT64 texture hash: {hash_id}")
    data = json.loads((directory / f"{stem}.tile.json").read_text())
    width, height = data["width"], data["height"]
    if type(width) is not int or type(height) is not int or not 1 <= width <= 256 or not 1 <= height <= 256:
        raise ValueError(f"{hash_id}: texture dimensions outside the authoring range")
    tmem = (directory / f"{stem}.tmem").read_bytes()
    if len(tmem) != 4096:
        raise ValueError(f"{hash_id}: expected 4096-byte TMEM snapshot")
    return width, height, data, tmem


def preview_tile(width, height, data, tmem):
    """Preview common pinned RT64 tile layouts for manual identification."""
    tile, tlut = data["tile"], data["tlut"]
    fmt, size = tile["fmt"], tile["siz"]
    stride, start, palette = tile["line"] * 8, tile["tmem"] * 8, tile["palette"]
    rgba32 = (fmt, size) == (0, 3)
    if tlut not in ("None", "RGBA16", "IA16") or stride <= 0 or size not in range(4):
        raise ValueError("Unsupported tile layout")
    if tlut == "None" and (fmt, size) not in (
        (0, 2), (0, 3), (3, 0), (3, 1), (3, 2), (4, 0), (4, 1),
    ):
        raise ValueError("Unsupported texture format")
    if tlut != "None" and size > 1:
        raise ValueError("Unsupported palette format")
    mask = 0x7FF if rgba32 or tlut != "None" else 0xFFF
    shift = 2 if rgba32 else size

    def read(addr, y, bank=0):
        if y % 2:
            row, offset = divmod(addr, stride)
            addr = row * stride + (offset ^ 4)
        return tmem[((start + addr) & mask) | bank]

    def ia(intensity, alpha):
        return bytes((intensity, intensity, intensity, alpha))

    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            addr = y * stride + ((x << shift) >> 1)
            a = read(addr, y)
            nibble = (a >> (0 if x % 2 else 4)) & 15
            if tlut != "None":
                index = (palette << 4) + nibble if size == 0 else a
                pos = 0x800 + index * 8
                if tlut == "RGBA16":
                    pixels.extend(rgba16((tmem[pos] << 8) | tmem[pos + 1]))
                else:
                    pixels.extend(ia(tmem[pos], tmem[pos + 1]))
            elif rgba32:
                pixels.extend((a, read(addr + 1, y), read(addr, y, 0x800), read(addr + 1, y, 0x800)))
            elif fmt == 0:
                pixels.extend(rgba16((a << 8) | read(addr + 1, y)))
            elif fmt == 3:
                if size == 0:
                    pixels.extend(ia(round((nibble >> 1) * 255 / 7), (nibble & 1) * 255))
                elif size == 1:
                    pixels.extend(ia((a >> 4) * 17, (a & 15) * 17))
                else:
                    pixels.extend(ia(a, read(addr + 1, y)))
            else:
                intensity = nibble * 17 if size == 0 else a
                pixels.extend(ia(intensity, intensity))
    return bytes(pixels)


def make_sheet(capture, output):
    cards = []
    skipped = 0
    for file in sorted(capture.glob(f"*.v{HASH_VERSION}.tile.json")):
        hash_id = file.name.split(".", 1)[0]
        try:
            width, height, data, tmem = read_tile(capture, hash_id)
            pixels = preview_tile(width, height, data, tmem)
        except (ValueError, OSError, KeyError, IndexError, TypeError):
            skipped += 1
            continue
        image = base64.b64encode(encode_png_rgba(width, height, pixels)).decode()
        opaque = min(pixels[3::4]) == 255
        cards.append(f'<figure class="{"opaque" if opaque else "alpha"}"><img alt="" '
                     f'src="data:image/png;base64,{image}"><figcaption><code>{hash_id}</code><br>'
                     f'{width} × {height} · {"opaque" if opaque else "alpha"}</figcaption></figure>')
    if not cards:
        raise ValueError("No supported texture previews. Capture gameplay with F8 first.")
    markup = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Private texture contact sheet</title><style>
body{background:#141b20;color:#e6edf2;font:16px system-ui;margin:2em}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px}
figure{margin:0;padding:10px;background:#263039;text-align:center;border:1px solid #44555e}
.alpha{opacity:.67} img{width:100%;height:80px;object-fit:contain;image-rendering:pixelated;
background:repeating-conic-gradient(#576570 0% 25%,#47515d 0% 50%) 50% / 12px 12px}
</style><h1>Private texture contact sheet</h1>
<p>Use opaque world surfaces you recognize. Keep this file with the local capture.</p>"""
    output.write_text(markup + f"<p>{len(cards)} previews · {skipped} skipped</p><main>" +
                      "\n".join(cards) + "</main></html>\n", encoding="utf-8")
    return len(cards), skipped


def atomic_write(destination, data):
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        path = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            path.replace(destination)
        finally:
            path.unlink(missing_ok=True)


def build_pack(capture, output, bindings):
    selected = {}
    for binding in bindings:
        material, sep, hash_id = binding.partition("=")
        hash_id = hash_id.lower().removeprefix("0x")
        if not sep or material not in MATERIALS:
            raise ValueError(f"Use MATERIAL=HASH, with materials from {', '.join(MATERIALS)}")
        if hash_id in selected:
            raise ValueError(f"Duplicate RT64 texture hash: {hash_id}")
        width, height, data, tmem = read_tile(capture, hash_id)
        if min(preview_tile(width, height, data, tmem)[3::4]) != 255:
            raise ValueError(f"{hash_id}: choose an opaque surface; the new tiles are opaque")
        multiplier = min(16, 512 // max(width, height))
        selected[hash_id] = material, width * multiplier, height * multiplier

    output.mkdir(parents=True, exist_ok=True)
    paths = {}
    for material, width, height in sorted(set(selected.values())):
        dds = dds_rgba8(width, height, render_tile(material, width, height))
        identity = hashlib.sha256(dds).hexdigest()[:12]
        name = f"{material}-{width}x{height}-{identity}.dds"
        atomic_write(output / name, dds)
        paths[material, width, height] = name
    database = {
        "configuration": {"configurationVersion": 3, "hashVersion": HASH_VERSION,
                          "autoPath": "rt64", "defaultOperation": "preload", "defaultShift": "half"},
        "textures": [{"path": paths[settings], "hashes": {"rt64": hash_id}}
                     for hash_id, settings in selected.items()],
    }
    atomic_write(output / "rt64.json", (json.dumps(database, indent=2) + "\n").encode())
    return len(selected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("sheet", "bind"):
        command = sub.add_parser(name)
        command.add_argument("capture", type=Path)
        command.add_argument("output", type=Path)
        if name == "bind":
            command.add_argument("bindings", metavar="MATERIAL=HASH", nargs="+")
    art = sub.add_parser("artwork")
    art.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "sheet":
            count, skipped = make_sheet(args.capture, args.output)
            print(f"Private contact sheet · {count} previews, {skipped} skipped · {args.output}")
        elif args.command == "bind":
            count = build_pack(args.capture, args.output, args.bindings)
            print(f"RT64 texture pack · {count} bindings · {args.output}")
        else:
            args.output.mkdir(parents=True, exist_ok=True)
            for name in MATERIALS:
                pixels = render_tile(name, 512, 512)
                (args.output / f"{name}.png").write_bytes(encode_png_rgba(512, 512, pixels))
    except (OSError, ValueError, IndexError, KeyError, TypeError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
