#!/usr/bin/env python3
"""Convert independent Scout-01 artwork into the four healthy M1A1 draw slots."""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

SLOTS = {"turret": 0, "hull": 1, "left_track": 2, "right_track": 3}
VERTICAL = {"hull": (3, 27), "turret": (26, 43), "left_track": (0, 15), "right_track": (0, 15)}


def native_axes(xyz):
    x, y, z = xyz
    return x, z, -y


def merge(meshes):
    vertices, faces = [], []
    for points, triangles in meshes:
        faces.extend(tuple(len(vertices) + index for index in face) for face in triangles)
        vertices.extend(points)
    return vertices, faces


def encode(vertices, faces):
    if any(len(v) != 3 or not all(math.isfinite(x) and -4096 <= x <= 4096 for x in v)
           for v in vertices):
        raise ValueError("Invalid native vertex coordinates")
    fitted = [tuple(round(x) for x in v) for v in vertices]
    unique = list(dict.fromkeys(fitted))
    indices = {point: index for index, point in enumerate(unique)}
    if not 3 <= len(unique) <= 32 or not 1 <= len(faces) <= 60:
        raise ValueError("Component exceeds one native batch (32 vertices / 60 triangles)")
    triangles, edges = [], Counter()
    volume = 0
    for face in faces:
        if len(face) != 3 or any(not 0 <= i < len(vertices) for i in face):
            raise ValueError("Invalid triangle index")
        a, b, c = (indices[fitted[i]] for i in face)
        p, q, r = (unique[i] for i in (a, b, c))
        u, v = [q[i] - p[i] for i in range(3)], [r[i] - p[i] for i in range(3)]
        if all(u[i] * v[j] == u[j] * v[i] for i, j in ((0, 1), (0, 2), (1, 2))):
            raise ValueError("Degenerate triangle after quantization")
        volume += sum(p[i] * (q[(i+1)%3] * r[(i+2)%3] - q[(i+2)%3] * r[(i+1)%3]) for i in range(3))
        edges.update(((a, b), (b, c), (c, a)))
        triangles.append((a, b, c))
    if volume <= 0 or any(n != 1 or edges[b, a] != 1 for (a, b), n in edges.items()):
        raise ValueError("Expected closed outward-wound geometry")
    solid = [tuple(map(int, point)) for point in unique]
    bounds = [list(map(f, zip(*solid))) for f in (min, max)]
    rows = ["MOD005-HULL 1", f"{len(solid)} {len(triangles)}"]
    rows.extend(" ".join(map(str, item)) for item in (*solid, *triangles))
    return "\n".join(rows) + "\n", {"bounds": bounds, "vertices": len(solid), "triangles": len(triangles)}


def read_scout(glb):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb.resolve()))
    nodes = {}
    for name in ("hull", "front_plate", "turret", "barrel", "barrel_tip", "left_track", "right_track"):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            raise ValueError(f"Missing mesh node {name}")
        obj.data.calc_loop_triangles()
        reverse = obj.matrix_world.determinant() < 0
        nodes[name] = ([native_axes(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices],
                       [tuple(t.vertices)[::-1] if reverse else tuple(t.vertices)
                        for t in obj.data.loop_triangles])
    pivot = bpy.data.objects.get("turret_pivot")
    if pivot is None:
        raise ValueError("Missing turret_pivot node")
    px, _, pz = native_axes(pivot.matrix_world.translation)
    # In the +Z-forward view, +X is the vehicle's left. The original
    # Scout generator labeled the symmetric track nodes by Blender sign.
    positive, negative = sorted(("left_track", "right_track"),
                                key=lambda n: sum(v[0] for v in nodes[n][0]), reverse=True)
    groups = {"hull": ["hull", "front_plate"], "turret": ["turret", "barrel", "barrel_tip"],
              "left_track": [positive], "right_track": [negative]}
    tracks = nodes[positive][0] + nodes[negative][0]
    sx = 33 / max(abs(x) for x, _, _ in tracks)
    sz = 140 / (max(z for _, _, z in tracks) - min(z for _, _, z in tracks))
    result = {}
    for component, names in groups.items():
        coords, faces = merge(nodes[name] for name in names)
        y0, y1 = min(y for _, y, _ in coords), max(y for _, y, _ in coords)
        floor, top = VERTICAL[component]
        sy = (top - floor) / (y1 - y0)
        if component == "turret":
            factor = min(sz, 84 / max(z - pz for _, _, z in coords))
            transformed = [((x-px)*sx, floor+(y-y0)*sy, (z-pz)*factor) for x,y,z in coords]
        else:
            transformed = [(x*sx, floor+(y-y0)*sy, z*sz-3) for x,y,z in coords]
        result[component] = (transformed, faces, names)
    return result


def box(lo, hi):
    x, y, z = lo
    a, b, c = hi
    return ([(x,y,z),(a,y,z),(a,y,c),(x,y,c),(x,b,z),(a,b,z),(a,b,c),(x,b,c)],
            [(0,1,2),(0,2,3),(4,6,5),(4,7,6),(0,4,5),(0,5,1),
             (1,5,6),(1,6,2),(2,6,7),(2,7,3),(3,7,4),(3,4,0)])


def diagnostic_vehicle():
    meshes = {"hull": box((-23, 4, -61), (23, 27, 60)),
              "turret": merge([box((-16, 26, -21), (16, 42, 23)),
                               box((-4, 31, 22), (4, 38, 80))]),
              "left_track": box((20, 0, -69), (32, 14, 65)),
              "right_track": box((-32, 0, -69), (-20, 14, 65))}
    return {name: (*mesh, [name]) for name, mesh in meshes.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--glb", type=Path)
    choice.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
    groups = diagnostic_vehicle() if args.diagnostic else read_scout(args.glb)
    encoded = {name: encode(points, faces) for name, (points, faces, _) in groups.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = {"version": 1, "target": "healthy M1A1", "source": "diagnostic" if args.diagnostic else "Scout-01",
                "axes": {"up": "+Y", "forward": "+Z", "left": "+X"},
                "turret_pivot": [0, 0, 0], "barrel_parent": "turret", "components": {}}
    for name, (source, report) in encoded.items():
        path = args.output / f"{name}.hull"
        path.write_text(source)
        metadata["components"][name] = {**report, "slot": SLOTS[name], "mesh": path.name,
                                        "source_nodes": groups[name][2]}
    (args.output / "vehicle.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (args.output / "vehicle.txt").write_text("BTGA-VEHICLE 1\n")
    print(args.output / "vehicle.json")


if __name__ == "__main__":
    main()
