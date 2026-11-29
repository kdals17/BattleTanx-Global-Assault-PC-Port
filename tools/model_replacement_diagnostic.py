#!/usr/bin/env python3
"""Summarize the local evidence needed for a visual-only native model hook."""

import argparse
import json
from pathlib import Path


def summarize(manifest: dict) -> dict:
    entries = []
    for component in manifest["components"]:
        if component["state"] != "healthy":
            continue
        for mesh in component["meshes"]:
            if mesh["lod"] != 0:
                continue
            entries.append({
                "component": component["component"],
                "part_type": component["type"],
                "render_condition": component["render_condition"],
                "runtime_transform": component["runtime_transform"],
                "model_slot": component["model_slot"],
                "model_index": component["common_world_model_index"],
                "reference_index": mesh["reference_index"],
                "geometry_offset": mesh["geometry_offset"],
                "state_offset": mesh["state_offset"],
                "texture_preview": mesh["texture"],
            })
    return {
        "model": manifest["name"],
        "turret_pivot_xyz": manifest["turret_pivot_xyz"],
        "healthy_lod0_references": entries,
        "remaining_evidence": [
            "Confirm displayed healthy LOD 0 parts and conditional effects against gameplay.",
            "Confirm tank-specific draw-call identities and component transforms in a local runtime capture.",
            "Choose a renderer-compatible visual submission and preserve the original path on load failure.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="exported model JSON")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = summarize(json.loads(args.manifest.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Wrote {len(report['healthy_lod0_references'])} base references to {args.output}")


if __name__ == "__main__":
    main()
