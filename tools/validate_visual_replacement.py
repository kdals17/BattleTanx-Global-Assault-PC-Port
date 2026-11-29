#!/usr/bin/env python3
"""ROM-free preflight for independently authored visual replacement packages.

This tool makes no renderer changes. A failed preflight explicitly selects the
original display-list path for a future native adapter.
"""

import argparse
import json
import math
import struct
from pathlib import Path

REQUIRED_COMPONENTS = {"hull", "turret", "barrel", "left_track", "right_track"}


def glb_document(path: Path) -> dict:
    with path.open("rb") as source:
        header = source.read(20)
        if len(header) != 20:
            raise ValueError("GLB header is incomplete")
        magic, version, total, chunk_length, chunk_type = struct.unpack("<4sIIII", header)
        if magic != b"glTF" or version != 2 or total != path.stat().st_size:
            raise ValueError("GLB header is invalid")
        if chunk_type != 0x4E4F534A or chunk_length > total - 20:
            raise ValueError("GLB JSON chunk is invalid")
        return json.loads(source.read(chunk_length))


def validate(manifest: dict, glb: dict) -> dict:
    errors = []
    if manifest.get("contract_version") != 1 or manifest.get("format") != "glb":
        errors.append("replacement contract version or format is unsupported")
    if manifest.get("authorship") != "independent":
        errors.append("package is not marked as independently authored")
    if not isinstance(manifest.get("model_id"), str) or not manifest["model_id"]:
        errors.append("model identifier is missing")
    if manifest.get("coordinate_system") != {"up": "+Z", "forward": "-Y", "handedness": "right"}:
        errors.append("coordinate system is unsupported")
    scale = manifest.get("game_units_per_source_unit")
    if not isinstance(scale, (int, float)) or not math.isfinite(scale) or not 0 < scale <= 100000:
        errors.append("model scale is invalid")
    components = manifest.get("components")
    if not isinstance(components, list) or not all(isinstance(item, str) for item in components) \
            or not REQUIRED_COMPONENTS.issubset(set(components)):
        errors.append("manifest lacks required separable components")
    hierarchy = manifest.get("hierarchy")
    if not isinstance(hierarchy, dict) or not all(
        isinstance(children, list) and all(isinstance(child, str) for child in children)
        for children in hierarchy.values()
    ) or not {"hull", "turret_pivot"}.issubset(hierarchy):
        errors.append("component hierarchy is invalid")
    if manifest.get("health_states") != ["healthy"] or manifest.get("lods") != [0]:
        errors.append("health state or LOD contract is unsupported")
    if manifest.get("materials") != ["base_color"]:
        errors.append("material contract is unsupported")
    pivot = manifest.get("turret_pivot_xyz")
    if not isinstance(pivot, list) or len(pivot) != 3 or not all(
        isinstance(value, (int, float)) and math.isfinite(value) for value in pivot
    ):
        errors.append("turret pivot is invalid")
    nodes = glb.get("nodes", [])
    meshes = glb.get("meshes", [])
    names = {node.get("name") for node in nodes if isinstance(node, dict)}
    if not REQUIRED_COMPONENTS.issubset(names):
        errors.append("GLB lacks required named nodes")
    if manifest.get("fallback") != "original_on_error":
        errors.append("original-model fallback is required")
    if not meshes or not all(isinstance(mesh, dict) and mesh.get("primitives") for mesh in meshes):
        errors.append("GLB has no usable mesh primitives")
    return {
        "valid": not errors,
        "selection": "replacement_candidate" if not errors else "original_fallback",
        "errors": errors,
        "components": sorted(names & REQUIRED_COMPONENTS),
        "native_adapter_available": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("glb", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = validate(json.loads(args.manifest.read_text()), glb_document(args.glb))
    except (OSError, ValueError, json.JSONDecodeError, TypeError) as error:
        report = {"valid": False, "selection": "original_fallback", "errors": [str(error)],
                  "native_adapter_available": False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    if not report["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
