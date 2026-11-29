#!/usr/bin/env python3
"""Export an inspection OBJ for M1A1 from locally extracted retail resources."""

from __future__ import annotations

import argparse
import json
import re
import shutil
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


def m1a1_part_lists() -> dict[str, list[dict]]:
    source = (ROOT / "src/code/gameplay/80122384_gameplay_definition_data.c").read_text()
    lookup = source.split("gEffectCodeLookupWords[537] = {", 1)[1].split("};", 1)[0]
    words = [int(value, 16) for value in re.findall(r"0x[0-9A-Fa-f]+", lookup)]
    definition = source.split("gGameplayDefinitionBankWords[1030] = {", 1)[1].split("};", 1)[0]
    match = re.search(
        r"0x([0-9A-Fa-f]{8}), 0x([0-9A-Fa-f]{8}), "
        r"0x([0-9A-Fa-f]{8}), 0x([0-9A-Fa-f]{8}), \(u32\)\"M1A1\"",
        definition,
    )
    if match is None:
        raise ValueError("M1A1 definition was not found in the pinned source")

    result = {}
    for name, count_text, address_text in (
        ("healthy", match[1], match[2]),
        ("damaged", match[3], match[4]),
    ):
        count = int(count_text, 16)
        address = int(address_text, 16)
        if (address - LOOKUP_BASE) % 4:
            raise ValueError(f"Unaligned {name} part-list address")
        start = (address - LOOKUP_BASE) // 4
        values = words[start : start + count * 2]
        if len(values) != count * 2:
            raise ValueError(f"Incomplete {name} part list")
        result[name] = [
            {"type": values[index], "model_slot": values[index + 1]}
            for index in range(0, len(values), 2)
        ]
    return result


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


def export(extracted: Path, output: Path) -> dict:
    world = load_json(extracted / "worlds/common_world/world.json")
    geometry = load_json(extracted / "reports/geometry.json")
    textures = load_json(extracted / "reports/world-textures.json")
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
    lines = ["mtllib M1A1.mtl"]
    materials = []
    components = []
    warnings = []
    vertex_base = 1
    for state, part_list in m1a1_part_lists().items():
        for ordinal, part in enumerate(part_list):
            slot = part["model_slot"]
            model_index = model_table[slot] if slot < len(model_table) else None
            component = {
                "state": state, "ordinal": ordinal, "type": part["type"],
                "component": component_type(part["type"]),
                "model_slot": slot, "common_world_model_index": model_index,
                "meshes": [],
            }
            components.append(component)
            if model_index is None or model_index >= len(world["models"]):
                warnings.append(f"{state} part {ordinal}: model slot {slot} is unresolved")
                continue
            model = world["models"][model_index]
            component["bounds"] = {key: value for key, value in model.items() if key.startswith(("min_", "max_"))}
            for part_index in range(model["first_part"], model["first_part"] + model["part_count"]):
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
                    name = f"{state}_{ordinal:02d}_{component['component']}_{reference_index:04d}"
                    texture_key = (
                        reference["texture_offset"], reference["texture_size"],
                        reference["state_offset"], reference["state_size"],
                    )
                    texture_entry = texture_by_range.get(texture_key)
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
                        lines.append(f"v {x} {y} {z}")
                        lines.append(f"vt {s / (32 * width):.6f} {-t / (32 * height):.6f}")
                        lines.append(f"vn {nx / 127:.6f} {ny / 127:.6f} {nz / 127:.6f}")
                        vertex_base += 1
                    for triangle in chunk["triangles"]:
                        indices = [offset_to_index[value] for value in triangle]
                        lines.append("f " + " ".join(f"{index}/{index}/{index}" for index in indices))
                    component["meshes"].append({
                        "name": name, "geometry_offset": reference["geometry_offset"],
                        "reference_index": reference_index, "texture": texture_path,
                        "vertex_count": len(chunk["vertices"]),
                        "triangle_count": len(chunk["triangles"]),
                    })
    if not any(component["meshes"] for component in components):
        raise ValueError("No M1A1 geometry resolved; check common-world model slots and inventory reports")
    manifest = {
        "name": "M1A1", "source": "retail ROM extraction", "components": components,
        "warnings": warnings,
        "conventions": "Raw signed N64 XYZ. OBJ UVs use ST/32 divided by texture dimensions where a preview exists; tile offsets, wrapping, pivots, and runtime transforms need local validation.",
    }
    (output / "M1A1.obj").write_text("\n".join(lines) + "\n")
    (output / "M1A1.mtl").write_text("\n".join(materials) + "\n")
    (output / "M1A1.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted", type=Path, help="directory produced by extract_resources.py")
    parser.add_argument("--model", choices=["M1A1"], default="M1A1")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        manifest = export(args.extracted, args.output)
    except (ValueError, KeyError, IndexError) as error:
        parser.exit(1, f"Model export failed: {error}\n")
    mesh_count = sum(len(item["meshes"]) for item in manifest["components"])
    print(f"Exported {mesh_count} M1A1 meshes to {args.output}")
    for warning in manifest["warnings"]:
        print(f"Warning: {warning}")


if __name__ == "__main__":
    main()
