"""Convert a named independent GLB using an explicit native calibration profile."""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from convert_scout_vehicle import SLOTS, native_axes

PROFILES = {"standard": (128, 160, 12), "enhanced": (256, 384, 32)}


def batches(vertex_count, triangles):
    if vertex_count <= 32:
        return vertex_count, 1
    seen = set()
    uploaded, count = 0, 1
    for face in triangles:
        if len(seen.union(face)) > 32:
            uploaded += len(seen)
            seen.clear()
            count += 1
        seen.update(face)
    return uploaded + len(seen), count


def encode(vertices, faces, profile, *, require_closed=True):
    if any(len(p) != 3 or any(not math.isfinite(x) or abs(x) > 4096 for x in p) for p, _ in vertices):
        raise ValueError("Invalid vertex position")
    if any(len(color) != 3 or any(not isinstance(x, int) or not 0 <= x <= 255 for x in color)
           for _, color in vertices):
        raise ValueError("Invalid RGB color")
    packed = [(*map(round, point), *color) for point, color in vertices]
    unique = list(dict.fromkeys(packed))
    indices = {v: i for i, v in enumerate(unique)}
    triangles = []
    edges = Counter()
    volume = 0
    collapsed = 0
    for face in faces:
        if len(face) != 3 or any(i < 0 or i >= len(vertices) for i in face):
            raise ValueError("Invalid triangle index")
        p, q, r = [packed[i][:3] for i in face]
        u, v = [q[i] - p[i] for i in range(3)], [r[i] - p[i] for i in range(3)]
        if all(u[i]*v[j] == u[j]*v[i] for i, j in ((0, 1), (0, 2), (1, 2))):
            collapsed += 1
            continue
        triangles.append(tuple(indices[packed[i]] for i in face))
        if require_closed:
            volume += sum(p[i] * (q[(i+1)%3] * r[(i+2)%3] - q[(i+2)%3] * r[(i+1)%3]) for i in range(3))
            edges.update(((p, q), (q, r), (r, p)))
    if not triangles:
        raise ValueError("No triangles survived quantization")
    if require_closed and (volume <= 0 or any(n != edges[b, a] for (a, b), n in edges.items())):
        raise ValueError("Expected closed outward-wound geometry")
    used = sorted({i for face in triangles for i in face})
    remap = {index: ordinal for ordinal, index in enumerate(used)}
    triangles = [tuple(remap[i] for i in face) for face in triangles]
    unique = [unique[i] for i in used]
    slots_uploaded, loads = batches(len(unique), triangles)
    v_max, t_max, batch_max = PROFILES[profile]
    if len(unique) > v_max or len(triangles) > t_max or loads > batch_max:
        raise ValueError(f"{profile} budget exceeded: {len(unique)} vertices / {len(triangles)} triangles / {loads} batches")
    # 10 staging slots, marker/end, 11 state commands, per-batch loads,
    # one triangle per slot, 2 slots per uploaded vertex, and one empty list.
    arena_bytes = 8 * (24 + loads + len(triangles) + 2 * slots_uploaded)
    if arena_bytes > 16384:
        raise ValueError("Component arena budget exceeded")
    xyz = list(zip(*(v[:3] for v in unique)))
    report = {"bounds": [[min(axis) for axis in xyz], [max(axis) for axis in xyz]],
              "vertices": len(unique), "triangles": len(triangles), "batches": loads,
              "uploaded_vertices": slots_uploaded, "arena_bytes": arena_bytes,
              "colors": len({v[3:] for v in unique}), "collapsed_triangles": collapsed}
    rows = ["BTGA-MESH 2", f"{len(unique)} {len(triangles)}"]
    rows.extend(" ".join(map(str, row)) for row in (*unique, *triangles))
    return "\n".join(rows) + "\n", report


def role(name, profile):
    if name in SLOTS:
        return name
    if name == "front_plate":
        return "hull"
    if name in ("barrel", "barrel_tip"):
        return "turret"
    prefix, _, detail = name.partition("__")
    if prefix in SLOTS and (detail.startswith("standard_") or
                            (profile == "enhanced" and detail.startswith("enhanced_"))):
        return prefix
    return None


def image_sampler(material):
    if not material or not material.use_nodes:
        return None
    shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not shader or not shader.inputs["Base Color"].is_linked:
        return None
    node = shader.inputs["Base Color"].links[0].from_node
    return node.image if node.type == "TEX_IMAGE" else None


def linear_rgb(color, bits):
    return tuple(round((2**bits - 1) * min(max(float(channel), 0), 1)**(1/2.2)) * 255 // (2**bits - 1)
                 for channel in color)


def export(glb, calibration, profile, output, prepare=None, sample_textures=False):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb.resolve()))
    if prepare:
        prepare()
    groups = {name: ([], [], set()) for name in SLOTS}
    warnings = set()
    bases = {}
    for obj in bpy.data.objects:
        component = role(obj.name, profile)
        if obj.type != "MESH" or component is None:
            continue
        points = [native_axes(obj.matrix_world @ v.co) for v in obj.data.vertices]
        if obj.name in SLOTS:
            bases[obj.name] = points
        obj.data.calc_loop_triangles()
        verts, faces, materials = groups[component]
        reverse = obj.matrix_world.determinant() < 0
        layers = obj.data.uv_layers.active
        for tri in obj.data.loop_triangles:
            material = obj.data.materials[tri.material_index] if obj.data.materials else None
            color = material.diffuse_color[:3] if material else (0.6, 0.6, 0.6)
            if material:
                materials.add(material.name)
                if material.use_nodes and any(n.type == "TEX_IMAGE" for n in material.node_tree.nodes):
                    if not sample_textures:
                        warnings.add("Native maps use base color only; image textures were omitted")
                shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if material.use_nodes else None
                if shader is not None:
                    color = shader.inputs["Base Color"].default_value[:3]
            image = image_sampler(material) if sample_textures else None
            if image:
                if layers is None or not all(image.size) or len(image.pixels) < image.size[0] * image.size[1] * 4:
                    raise ValueError(f"{obj.name}: image needs a usable UV map and embedded pixels")
                uvs = [layers.data[i].uv for i in tri.loops]
                if not all(math.isfinite(c) for uv in uvs for c in uv):
                    raise ValueError(f"{obj.name}: non-finite UV coordinate")
                u, v = (sum(uv[axis] for uv in uvs) / 3 % 1.0 for axis in range(2))
                width, height = image.size
                index = 4 * (int(v * height) * width + int(u * width))
                color = image.pixels[index:index + 3]
                warnings.add("Embedded base-color images sampled into opaque RGB; native textures remain off")
            rgb = linear_rgb(color, 4 if image else 8)
            order = tuple(tri.vertices)[::-1] if reverse else tri.vertices
            faces.append(tuple(range(len(verts), len(verts) + 3)))
            verts.extend((points[i], rgb) for i in order)
    pivot = bpy.data.objects.get("turret_pivot")
    if pivot is None or bases.keys() != SLOTS.keys():
        raise ValueError("Expected named hull, turret, left_track, right_track and turret_pivot nodes")
    px, _, pz = native_axes(pivot.matrix_world.translation)
    if min(p[0] for p in bases["left_track"]) <= 0 or max(p[0] for p in bases["right_track"]) >= 0:
        raise ValueError("Tracks must be correctly named with left at native +X")
    tracks = bases["left_track"] + bases["right_track"]
    sx = calibration["track_outer_x"] / max(abs(x) for x, _, _ in tracks)
    low_z, high_z = min(p[2] for p in tracks), max(p[2] for p in tracks)
    if high_z - low_z < 1e-5:
        raise ValueError("Track groups have no usable fore-aft extent")
    sz = calibration["track_length"] / (high_z - low_z)
    shift = calibration["track_z_center"] - sz * (low_z + high_z) / 2
    result = {}
    for component, (verts, faces, materials) in groups.items():
        low, high = calibration["vertical"][component]
        low_y = min(p[1] for p, _ in verts)
        high_y = max(p[1] for p, _ in verts)
        if high_y - low_y < 1e-5:
            raise ValueError(f"{component}: no usable vertical extent")
        sy = (high - low) / (high_y - low_y)
        if component == "turret":
            extent = max(p[2] - pz for p, _ in verts)
            scale = min(sz, calibration["turret_forward_limit"] / extent) if extent > 0 else sz
            fitted = [(((x-px)*sx, low+(y-low_y)*sy, (z-pz)*scale), rgb) for (x,y,z),rgb in verts]
        else:
            fitted = [((x*sx, low+(y-low_y)*sy, z*sz+shift), rgb) for (x,y,z),rgb in verts]
        try:
            text, report = encode(fitted, faces, profile)
        except ValueError as error:
            raise ValueError(f"{component}: {error}") from error
        if report["collapsed_triangles"]:
            warnings.add(f"{component}: removed {report['collapsed_triangles']} quantized zero-area faces")
        result[component] = (text, {**report, "slot": SLOTS[component], "materials": sorted(materials)})
    total = sum(report["arena_bytes"] for _, report in result.values())
    if total > 32768:
        raise ValueError("Vehicle arena budget exceeded")
    output.mkdir(parents=True, exist_ok=True)
    for component, (text, _) in result.items():
        (output / f"{component}.hull").write_text(text)
    (output / "vehicle.txt").write_text("BTGA-VEHICLE 1\n")
    metadata = {"format": "BTGA-MESH 2", "source": glb.name, "profile": profile, "target": calibration["name"],
                "axes": {"up": "+Y", "forward": "+Z", "left": "+X"}, "turret_runtime_pivot": [0,0,0],
                "source_pivot_blender": list(pivot.matrix_world.translation), "arena_bytes": total,
                "textures": [], "warnings": sorted(warnings),
                "components": {name: report for name, (_, report) in result.items()}}
    (output / "vehicle.json").write_text(json.dumps(metadata, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glb", type=Path)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, default="standard")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
    export(args.glb, json.loads(args.calibration.read_text()), args.profile, args.output)


if __name__ == "__main__":
    main()
