#!/usr/bin/env python3
"""Fit independent hull geometry into a native component's local bounds."""

import argparse
import math
import sys
from pathlib import Path

M1A1_BOUNDS = ((-33, 0, -73), (33, 30, 71))


def fit_bounds(vertices, bounds=M1A1_BOUNDS):
    """Map each source axis to an explicit target interval, then quantize."""
    if not vertices or any(len(v) != 3 or not all(map(math.isfinite, v)) for v in vertices):
        raise ValueError("Expected finite XYZ vertices")
    source_axes = list(zip(*vertices))
    minimum = [min(axis) for axis in source_axes]
    span = [max(axis) - low for axis, low in zip(source_axes, minimum)]
    if any(width <= 0 for width in span):
        raise ValueError("Hull must occupy all three axes")
    low, high = bounds
    if any(a >= b or a < -4096 or b > 4096 for a, b in zip(low, high)):
        raise ValueError("Target intervals must be increasing and within native coordinate limits")
    return [tuple(round(low[i] + (v[i] - minimum[i]) * (high[i] - low[i]) / span[i])
                  for i in range(3)) for v in vertices]


def make_hull(vertices, triangles, bounds=M1A1_BOUNDS):
    fitted = fit_bounds(vertices, bounds)
    unique = list(dict.fromkeys(fitted))
    indices = {vertex: index for index, vertex in enumerate(unique)}
    faces = [tuple(indices[fitted[i]] for i in triangle) for triangle in triangles]
    if not 3 <= len(unique) <= 32 or not 1 <= len(faces) <= 60:
        raise ValueError("Native hull requires 3–32 distinct vertices and 1–60 triangles")
    for a, b, c in faces:
        p, q, r = unique[a], unique[b], unique[c]
        u, v = [q[i] - p[i] for i in range(3)], [r[i] - p[i] for i in range(3)]
        if all(u[i] * v[j] == u[j] * v[i] for i, j in ((0, 1), (0, 2), (1, 2))):
            raise ValueError("Triangle collapsed during coordinate quantization")
    lines = ["MOD005-HULL 1", f"{len(unique)} {len(faces)}"]
    lines.extend(" ".join(map(str, row)) for row in (*unique, *faces))
    return "\n".join(lines) + "\n"


def read_glb(path, component):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path.resolve()))
    model = bpy.data.objects.get(component)
    if model is None or model.type != "MESH":
        raise ValueError(f"Mesh component {component!r} was not found")
    mesh = model.data
    mesh.calc_loop_triangles()
    # Blender Z-up / -Y-forward to native Y-up / +Z-forward trial mapping.
    # This is a proper rotation, so the original triangle winding is preserved.
    vertices = [(x, z, -y) for x, y, z in
                (model.matrix_world @ vertex.co for vertex in mesh.vertices)]
    faces = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
    return vertices, faces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glb", type=Path)
    parser.add_argument("--component", default="hull")
    parser.add_argument("--minimum", nargs=3, type=int, default=M1A1_BOUNDS[0])
    parser.add_argument("--maximum", nargs=3, type=int, default=M1A1_BOUNDS[1])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None)
    vertices, faces = read_glb(args.glb, args.component)
    output = make_hull(vertices, faces, (args.minimum, args.maximum))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
