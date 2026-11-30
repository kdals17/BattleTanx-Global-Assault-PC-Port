"""Prepare an independently authored static GLB for the existing BTGA mesh writer."""

import argparse
from array import array
import hashlib
import json
import math
import os
import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from convert_scout_vehicle import native_axes
from convert_vehicle_artwork import encode, image_sampler, linear_rgb
from modern_textures import atomic_write


def native_mesh(meshes, extent, yaw):
    vertices, faces = [], []
    image_pixels = {}
    angle = math.radians(yaw)
    cosine, sine = math.cos(angle), math.sin(angle)
    for obj, _ in meshes:
        points = []
        for vertex in obj.data.vertices:
            x, y, z = native_axes(obj.matrix_world @ vertex.co)
            points.append((x * cosine + z * sine, y, z * cosine - x * sine))
        mesh = obj.data
        mesh.calc_loop_triangles()
        uv = mesh.uv_layers.active
        reverse = obj.matrix_world.determinant() < 0
        for polygon in mesh.loop_triangles:
            material = obj.material_slots[polygon.material_index].material if obj.material_slots else None
            image = image_sampler(material)
            color = material.diffuse_color[:3] if material is not None else (.6, .6, .6)
            if material is not None and material.use_nodes:
                shader = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
                if shader is not None:
                    color = shader.inputs["Base Color"].default_value[:3]
            loops = tuple(polygon.loops)
            if reverse:
                loops = loops[::-1]
            faces.append(tuple(range(len(vertices), len(vertices) + 3)))
            if image is not None:
                width, height = image.size
                if uv is None or not 0 < min(width, height) <= max(width, height) <= 2048:
                    raise ValueError("Base Color needs UV coordinates and a supported image size")
                if image not in image_pixels:
                    pixels = array("f", [0.0]) * (width * height * 4)
                    image.pixels.foreach_get(pixels)
                    image_pixels[image] = pixels
            for loop in loops:
                if image is not None:
                    u, v = uv.data[loop].uv
                    if not math.isfinite(u) or not math.isfinite(v):
                        raise ValueError("Non-finite UV coordinate")
                    index = 4 * (int((v % 1) * height) * width + int((u % 1) * width))
                    color = image_pixels[image][index:index + 3]
                rgb = linear_rgb(color, 8)
                vertices.append((points[mesh.loops[loop].vertex_index], rgb))
    axes = list(zip(*(point for point, color in vertices)))
    lows, highs = tuple(map(min, axes)), tuple(map(max, axes))
    if not all(math.isfinite(coordinate) for coordinate in (*lows, *highs)):
        raise ValueError("Non-finite mesh bounds")
    span = max(upper - lower for lower, upper in zip(lows, highs))
    if span <= 0:
        raise ValueError("Mesh has no spatial extent")
    origin = ((lows[0] + highs[0]) / 2, lows[1], (lows[2] + highs[2]) / 2)
    scale = extent / span
    fitted = [(tuple((coordinate - offset) * scale for coordinate, offset in zip(point, origin)), color)
              for point, color in vertices]
    text, result = encode(fitted, faces, "enhanced", require_closed=False)
    return text, {**result, "embedded_base_color_images": len(image_pixels)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glb", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--shared", type=Path, required=True)
    parser.add_argument("--extent", type=int, required=True, help="Longest axis in native units")
    parser.add_argument("--yaw", type=float, default=0, help="Native degrees about +Y")
    parser.add_argument("--triangles", type=int, default=96)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if not 8 <= args.extent <= 4096 or not math.isfinite(args.yaw) or not 4 <= args.triangles <= 384:
        parser.error("Expected extent 8–4096, finite yaw and triangle budget 4–384")
    source = args.glb.resolve()
    output = args.output.resolve()
    shared = args.shared.resolve()
    repo = Path(__file__).resolve().parents[1]
    if any(output.is_relative_to(path) or path.is_relative_to(output)
           for path in (shared, source, repo)):
        parser.error("Use an output folder separate from the shared lab, source directory and checkout")
    if source.suffix.lower() != ".glb" or source.stat().st_size > 64 * 1024 * 1024:
        parser.error("Use a self-contained GLB of at most 64 MiB")

    sys.path.insert(1, str(shared))
    from benchmark_glb import inspect_container
    from optimize_glb import import_static_meshes, simplify_meshes
    from validate_glb import inspect_scene

    container = inspect_container(source)
    if container["uses_mesh_compression"] or container["external_or_data_uris"]:
        raise ValueError("Use an uncompressed GLB with embedded textures and buffers")
    if container["image_count"] > 8:
        raise ValueError("The native preflight accepts at most eight embedded images")

    os.umask(0o077)
    output.mkdir(parents=True, exist_ok=True)
    identity = {"schema": 1, "source_sha256": container["sha256"], "extent": args.extent,
                "yaw": args.yaw, "triangle_target": args.triangles, "blender": bpy.app.version_string}
    dependencies = [Path(__file__), repo / "tools/convert_vehicle_artwork.py", repo / "tools/convert_scout_vehicle.py",
                    *(shared / f"{name}.py" for name in ("benchmark_glb", "optimize_glb", "validate_glb"))]
    identity["converter_sha256"] = hashlib.sha256(b"".join(path.read_bytes() for path in dependencies)).hexdigest()
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    package = output / key
    mesh_file, report_file = package / "prop.hull", package / "prop.json"
    if mesh_file.is_file() and report_file.is_file():
        try:
            prior = json.loads(report_file.read_text())
            if (prior["identity"] == identity and prior["mesh_sha256"] ==
                    hashlib.sha256(mesh_file.read_bytes()).hexdigest()):
                print(f"Reused native static package {package}")
                return
        except (OSError, KeyError, TypeError, ValueError):
            pass  # Incomplete cache entries are recreated.
    meshes = import_static_meshes(source)
    triangle_count = sum(count for _, count in meshes)
    if triangle_count > 20000:
        raise ValueError("Prepare a shared gameplay LOD with at most 20,000 triangles first")
    metrics = inspect_scene()
    if any(max(image["resolution_px"]) > 2048 for material in metrics["materials"] for image in material["textures"]):
        raise ValueError("Prepare textures at 2,048 pixels or below in the shared pipeline first")
    reduced = simplify_meshes(meshes, args.triangles)
    if reduced > args.triangles:
        raise ValueError("Shared optimizer did not reach the requested triangle budget")
    text, conversion = native_mesh(meshes, args.extent, args.yaw)
    data = text.encode()
    report = {"identity": identity, "mesh_sha256": hashlib.sha256(data).hexdigest(),
              "source_triangles": triangle_count, "has_uvs": metrics["has_uvs"],
              "simplified_triangles": reduced, "native": conversion,
              "material": "Opaque vertex color sampled from Base Color at source UVs",
              "placement": "Unbound static mesh preflight"}
    package.mkdir(exist_ok=True)
    atomic_write(mesh_file, data)
    atomic_write(report_file, (json.dumps(report, indent=2) + "\n").encode())
    print(f"Prepared native static package {package}")


if __name__ == "__main__":
    main()
