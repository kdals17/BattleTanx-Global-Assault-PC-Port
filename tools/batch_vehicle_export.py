#!/usr/bin/env python3
"""Export source-defined vehicles incrementally from private local extraction."""

import argparse
import hashlib
import json
import shlex
import subprocess
from pathlib import Path

try:
    from .export_tank_model import ROOT, export, tank_part_lists
    from .model_replacement_diagnostic import summarize
except ImportError:
    from export_tank_model import ROOT, export, tank_part_lists
    from model_replacement_diagnostic import summarize


def input_fingerprint(extracted: Path) -> str:
    digest = hashlib.sha256()
    inputs = [
        extracted / "worlds/common_world/world.json",
        extracted / "reports/geometry.json",
        extracted / "reports/world-textures.json",
        extracted / "world-pools/state/pool.bin",
        ROOT / "tools/export_tank_model.py",
        ROOT / "tools/model_replacement_diagnostic.py",
        ROOT / "src/code/gameplay/80122384_gameplay_definition_data.c",
    ]
    inputs.extend(sorted((extracted / "world-textures").glob("*.png")))
    for path in inputs:
        digest.update(str(path.relative_to(extracted) if path.is_relative_to(extracted) else path.name).encode())
        if not path.is_file():
            raise FileNotFoundError(f"Required extraction input is missing: {path}")
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--blender", action="store_true")
    parser.add_argument("--blender-command", default="flatpak run org.blender.Blender")
    args = parser.parse_args()
    fingerprint = input_fingerprint(args.extracted)
    catalog = {"source": "reconstructed tank definitions", "fingerprint": fingerprint, "vehicles": []}
    for name in tank_part_lists():
        destination = args.output / name
        output_manifest = destination / f"{name}.json"
        fingerprint_path = destination / "export-fingerprint.txt"
        record = {"name": name, "directory": str(destination), "status": "pending"}
        try:
            if (output_manifest.is_file() and fingerprint_path.is_file()
                    and fingerprint_path.read_text().strip() == fingerprint):
                record["status"] = "unchanged"
            else:
                manifest = export(args.extracted, destination, name)
                (destination / "replacement-diagnostic.json").write_text(
                    json.dumps(summarize(manifest), indent=2) + "\n")
                record["status"] = "exported"
                record["warning_count"] = len(manifest["warnings"])
                fingerprint_path.write_text(fingerprint + "\n")
            if record["status"] == "unchanged":
                manifest = json.loads(output_manifest.read_text())
                record["warning_count"] = len(manifest["warnings"])
                diagnostic = destination / "replacement-diagnostic.json"
                if not diagnostic.is_file():
                    diagnostic.write_text(json.dumps(summarize(manifest), indent=2) + "\n")
            record["unresolved_components"] = sum(
                component["state"] == "healthy" and not component["meshes"]
                for component in manifest["components"])
            record["bounds"] = [component.get("bounds") for component in manifest["components"]
                                if component["state"] == "healthy" and component.get("bounds")]
            record["turret_pivot_xyz"] = manifest.get("turret_pivot_xyz")
            if args.blender:
                blend = destination / f"{name}-inspection.blend"
                if record["status"] != "unchanged" or not blend.is_file():
                    subprocess.run([
                        *shlex.split(args.blender_command), "--background", "--python",
                        str(ROOT / "tools/blender_inspect_tank.py"), "--",
                        "--input", str(destination / f"{name}.obj"),
                        "--output", str(blend),
                        "--glb", str(destination / f"{name}-original-reference.glb"),
                        "--preview", str(destination / f"{name}-solid.png"),
                        "--textured-preview", str(destination / f"{name}-textured.png"),
                    ], check=True)
        except (ValueError, KeyError, IndexError, OSError, subprocess.CalledProcessError) as error:
            record["status"] = "failed"
            record["error"] = str(error)
        catalog["vehicles"].append(record)
        print(f"{name}: {record['status']}")
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "vehicle-catalog.json").write_text(json.dumps(catalog, indent=2) + "\n")
    if any(item["status"] == "failed" for item in catalog["vehicles"]):
        raise SystemExit("Some vehicle exports failed; inspect vehicle-catalog.json")


if __name__ == "__main__":
    main()
