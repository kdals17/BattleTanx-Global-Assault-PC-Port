#!/usr/bin/env python3
"""Export an inspection OBJ for M1A1 from locally extracted retail resources."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOOKUP_BASE = 0x801225C4
MODEL_TABLE_SIZE = 0x107
TURRET_TYPES = {1, 11, 12, 18}
TRACK_TYPES = {2, 3}


def load_json(path: Path) -> dict:
    if not path.is_file():
        raise ValueError(f"Missing extracted resource: {path}")
    return json.loads(path.read_text())


def tank_part_lists() -> dict[str, dict[str, list[dict]]]:
    source = (ROOT / "src/code/gameplay/80122384_gameplay_definition_data.c").read_text()
    lookup = source.split("gEffectCodeLookupWords[537] = {", 1)[1].split("};", 1)[0]
    words = [int(value, 16) for value in re.findall(r"0x[0-9A-Fa-f]+", lookup)]
    definition = source.split("gGameplayDefinitionBankWords[1030] = {", 1)[1].split("};", 1)[0]
    record = re.compile(
        r"0x([0-9A-Fa-f]{8}),\s*0x([0-9A-Fa-f]{8}),\s*"
        r"0x([0-9A-Fa-f]{8}),\s*0x([0-9A-Fa-f]{8}),\s*\(u32\)\"([^\"]+)\""
    )
    result = {}
    for match in record.finditer(definition):
        states = {}
        for state, count_text, address_text in (
            ("healthy", match[1], match[2]),
            ("damaged", match[3], match[4]),
        ):
            count = int(count_text, 16)
            address = int(address_text, 16)
            if not 0 < count <= 32 or address < LOOKUP_BASE or (address - LOOKUP_BASE) % 4:
                raise ValueError(f"Invalid {match[5]} {state} part list")
            start = (address - LOOKUP_BASE) // 4
            values = words[start : start + count * 2]
            if len(values) != count * 2:
                raise ValueError(f"Incomplete {match[5]} {state} part list")
            states[state] = [
                {"type": values[index], "model_slot": values[index + 1]}
                for index in range(0, len(values), 2)
            ]
        result[match[5]] = states
    if "M1A1" not in result:
        raise ValueError("M1A1 definition was not found in the pinned source")
    return result


def m1a1_part_lists() -> dict[str, list[dict]]:
    return tank_part_lists()["M1A1"]


def common_model_table(world: dict) -> list[int | None]:
    if not world["placements"]:
        raise ValueError("The common world has no placement for its model table")
    offset = world["placements"][0]["definition_offset"]
    definition = next(
        (item for item in world["definitions"] if item["offset"] == offset), None
    )
    if definition is None:
        raise ValueError("The common-world model-table definition is absent")
    data = bytes.fromhex(definition["raw_hex"])
    end = 2 + MODEL_TABLE_SIZE * 2
    if len(data) < end:
        raise ValueError("The common-world model table is too short")
    return [
        None if value == 0xFFFF else value
        for value in (
            int.from_bytes(data[index : index + 2], "big")
            for index in range(2, end, 2)
        )
    ]


def component_type(part_type: int) -> str:
    if part_type in TURRET_TYPES:
        return "turret"
    if part_type in TRACK_TYPES:
        return "track"
    return "hull_or_attachment"


def tile_state(pool: bytes, offset: int, size: int) -> dict | None:
    """Read the render tile selected by the last G_SETTILESIZE command."""
    if offset < 0 or size < 8 or offset + size > len(pool):
        return None
    commands = [struct.unpack_from(">II", pool, position) for position in range(offset, offset + size - 7, 8)]
    sizes = [(w0, w1) for w0, w1 in commands if w0 >> 24 == 0xF2]
    if not sizes:
        return None
    size_w0, size_w1 = sizes[-1]
    tile_index = (size_w1 >> 24) & 7
    tiles = [(w0, w1) for w0, w1 in commands if w0 >> 24 == 0xF5 and (w1 >> 24) & 7 == tile_index]
    if not tiles:
        return None
    _, tile_w1 = tiles[-1]
    return {
        "tile": tile_index,
        "uls": ((size_w0 >> 12) & 0xFFF) / 4,
        "ult": (size_w0 & 0xFFF) / 4,
        "shift_s": tile_w1 & 15,
        "shift_t": (tile_w1 >> 10) & 15,
        "mask_s": (tile_w1 >> 4) & 15,
        "mask_t": (tile_w1 >> 14) & 15,
        "wrap_s": (tile_w1 >> 8) & 3,
        "wrap_t": (tile_w1 >> 18) & 3,
    }


def shifted_coordinate(value: float, shift: int) -> float:
    return value / (1 << shift) if shift <= 10 else value * (1 << (16 - shift))


def tank_turret_pivot(model_name: str) -> list[float]:
    source = (ROOT / "src/code/gameplay/80122384_gameplay_definition_data.c").read_text()
    marker = f'(u32)"{model_name}"'
    if marker not in source:
        raise ValueError(f"Tank definition absent: {model_name}")
    words = [int(value, 16) for value in re.findall(r"0x[0-9A-Fa-f]+", source.split(marker, 1)[1])]
    if len(words) < (0x9C - 0x14) // 4 + 1:
        raise ValueError(f"Tank definition truncated: {model_name}")
    def field(offset: int) -> float:
        return struct.unpack(">f", struct.pack(">I", words[(offset - 0x14) // 4]))[0]
    return [field(0x94), field(0x9C), field(0x98)]


def export(extracted: Path, output: Path, model_name: str = "M1A1") -> dict:
    part_lists = tank_part_lists()
    if model_name not in part_lists:
        raise ValueError(f"Unsupported tank: {model_name}")
    world = load_json(extracted / "worlds/common_world/world.json")
    geometry = load_json(extracted / "reports/geometry.json")
    textures = load_json(extracted / "reports/world-textures.json")
    state_pool_path = extracted / "world-pools/state/pool.bin"
    state_pool = state_pool_path.read_bytes() if state_pool_path.is_file() else b""
    model_table = common_model_table(world)
    geometry_by_range = {
        (chunk["pool_offset"], chunk["size"]): chunk
        for chunk in geometry["chunks"]
    }
    texture_by_range = {
        (
            item["texture_offset"], item["texture_size"],
            item["state_offset"], item["state_size"],
        ): (index, item)
        for index, item in enumerate(textures["textures"])
    }
    output.mkdir(parents=True, exist_ok=True)
    lines = [f"mtllib {model_name}.mtl"]
    materials = []
    components = []
    warnings = []
    vertex_base = 1
    for state, part_list in part_lists[model_name].items():
        for ordinal, part in enumerate(part_list):
            slot = part["model_slot"]
            model_index = model_table[slot] if slot < len(model_table) else None
            component = {
                "state": state, "ordinal": ordinal, "type": part["type"],
                "component": component_type(part["type"]),
                "model_slot": slot, "common_world_model_index": model_index,
                "render_condition": (
                    "shield_or_flash_active" if part["type"] == 15 else
                    "player_color_overlay" if part["type"] in (17, 18) else
                    "normal"
                ),
                "runtime_transform": "turret_yaw" if part["type"] in TURRET_TYPES else "hull",
                "meshes": [],
            }
            components.append(component)
            if model_index is None or model_index >= len(world["models"]):
                warnings.append(f"{state} part {ordinal}: model slot {slot} is unresolved")
                continue
            model = world["models"][model_index]
            component["lod_count"] = model["part_count"]
            component["bounds"] = {key: value for key, value in model.items() if key.startswith(("min_", "max_"))}
            for lod_index, part_index in enumerate(range(model["first_part"], model["first_part"] + model["part_count"])):
                model_part = world["parts"][part_index]
                for reference_index in range(
                    model_part["first_reference"],
                    model_part["first_reference"] + model_part["reference_count"],
                ):
                    reference = world["references"][reference_index]
                    chunk = geometry_by_range.get(
                        (reference["geometry_offset"], reference["geometry_size"])
                    )
                    if chunk is None or chunk["status"] != "exact":
                        warnings.append(f"{state} part {ordinal}: geometry reference {reference_index} is unresolved")
                        continue
                    name = f"{state}_{ordinal:02d}_{component['component']}_lod{lod_index}_{reference_index:04d}"
                    texture_key = (
                        reference["texture_offset"], reference["texture_size"],
                        reference["state_offset"], reference["state_size"],
                    )
                    texture_entry = texture_by_range.get(texture_key)
                    tile = tile_state(state_pool, reference["state_offset"], reference["state_size"])
                    texture_path = None
                    width = height = 1
                    if texture_entry is not None:
                        texture_index, texture = texture_entry
                        if texture.get("status") == "exact" and texture.get("frame_count") == 1:
                            source = extracted / "world-textures" / f"texture_{texture_index:04d}_frame_00.png"
                            if source.is_file():
                                texture_path = f"texture_{texture_index:04d}_frame_00.png"
                                shutil.copy2(source, output / texture_path)
                                width, height = texture["width"], texture["height"]
                    if texture_key[0] >= 0 and texture_path is None:
                        warnings.append(f"{name}: texture preview unavailable or animated")
                    if texture_path and tile is None:
                        warnings.append(f"{name}: render tile unavailable; UV origin and shifts are unverified")
                    materials.extend((f"newmtl {name}", "Kd 1 1 1"))
                    if texture_path:
                        materials.append(f"map_Kd {texture_path}")
                    lines.extend((f"o {name}", f"usemtl {name}"))
                    offset_to_index = {}
                    for vertex in chunk["vertices"]:
                        offset_to_index[vertex["offset"]] = vertex_base
                        x, y, z = vertex["position"]
                        s, t = vertex["st"]
                        nx, ny, nz = vertex["normal"]
                        u = s / 32
                        v = t / 32
                        if tile is not None:
                            u = shifted_coordinate(u, tile["shift_s"]) - tile["uls"]
                            v = shifted_coordinate(v, tile["shift_t"]) - tile["ult"]
                        lines.append(f"v {x} {y} {z}")
                        lines.append(f"vt {u / width:.6f} {-v / height:.6f}")
                        lines.append(f"vn {nx / 127:.6f} {ny / 127:.6f} {nz / 127:.6f}")
                        vertex_base += 1
                    for triangle in chunk["triangles"]:
                        indices = [offset_to_index[value] for value in triangle]
                        lines.append("f " + " ".join(f"{index}/{index}/{index}" for index in indices))
                    component["meshes"].append({
                        "name": name, "lod": lod_index,
                        "geometry_offset": reference["geometry_offset"],
                        "reference_index": reference_index, "texture": texture_path,
                        "state_offset": reference["state_offset"], "tile": tile,
                        "alpha_range": [min(v["alpha"] for v in chunk["vertices"]), max(v["alpha"] for v in chunk["vertices"])],
                        "vertex_count": len(chunk["vertices"]),
                        "triangle_count": len(chunk["triangles"]),
                    })
    if not any(component["meshes"] for component in components):
        raise ValueError(f"No {model_name} geometry resolved; check common-world model slots and inventory reports")
    manifest = {
        "name": model_name, "source": "retail ROM extraction", "components": components,
        "turret_pivot_xyz": tank_turret_pivot(model_name),
        "default_inspection": "healthy state, LOD 0, excluding shield and player-color overlays",
        "warnings": warnings,
        "conventions": "Raw signed N64 XYZ. OBJ UVs account for ST/32, resolved render-tile origin and shift, and decoded texture dimensions. Wrap modes, LOD behavior, dynamic state, pivots, and runtime transforms still need local validation.",
    }
    (output / f"{model_name}.obj").write_text("\n".join(lines) + "\n")
    (output / f"{model_name}.mtl").write_text("\n".join(materials) + "\n")
    (output / f"{model_name}.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted", nargs="?", type=Path, help="directory produced by extract_resources.py")
    parser.add_argument("--model", default="M1A1")
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--all", action="store_true", help="export every source-defined tank")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.list_models:
        print("\n".join(tank_part_lists()))
        return
    if args.extracted is None or args.output is None:
        parser.error("extracted and --output are required for export")
    try:
        names = tank_part_lists() if args.all else [args.model]
        for name in names:
            destination = args.output / name if args.all else args.output
            manifest = export(args.extracted, destination, name)
            mesh_count = sum(len(item["meshes"]) for item in manifest["components"])
            print(f"Exported {mesh_count} {name} meshes to {destination}")
            for warning in manifest["warnings"]:
                print(f"Warning: {warning}")
    except (ValueError, KeyError, IndexError) as error:
        parser.exit(1, f"Model export failed: {error}\n")


if __name__ == "__main__":
    main()
