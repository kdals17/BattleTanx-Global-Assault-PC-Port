"""Prepare an independently authored GLB for the native vehicle showcase."""

import argparse
import errno
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from convert_vehicle_artwork import SLOTS, export, role


def mesh_inventory():
    result = []
    for obj in sorted(bpy.data.objects, key=lambda item: item.name):
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            result.append({"node": obj.name, "triangles": len(obj.data.loop_triangles),
                           "uv_sets": len(obj.data.uv_layers),
                           "materials": [material.name for material in obj.data.materials if material]})
    return result


def prepare_import(mapping, report):
    report["source_meshes"] = mesh_inventory()
    forward = mapping.get("forward", "-Y")
    turns = {"-Y": 0, "+X": -math.pi / 2, "+Y": math.pi, "-X": math.pi / 2}
    if forward not in turns:
        raise ValueError("forward must be -Y, +Y, -X or +X in Blender coordinates")
    roles = mapping.get("roles")
    if roles is not None:
        if not isinstance(roles, dict) or set(roles) != set(SLOTS):
            raise ValueError("roles must map hull, turret, left_track and right_track to mesh node names")
        assignments = []
        for component, names in roles.items():
            if isinstance(names, str):
                names = [names]
            if not isinstance(names, list) or not names or any(not isinstance(name, str) for name in names):
                raise ValueError(f"{component} needs a nonempty mesh node list")
            for name in names:
                obj = bpy.data.objects.get(name)
                if not obj or obj.type != "MESH" or obj in [entry[0] for entry in assignments]:
                    raise ValueError(f"Mesh node missing or assigned twice: {name}")
                assignments.append((obj, component))
        # Use distinct temporary names to avoid Blender's automatic suffixes.
        for i, obj in enumerate(list(bpy.data.objects)):
            if obj.type == "MESH":
                obj.name = f"unused_import_{i}"
        for i, (obj, component) in enumerate(assignments):
            obj.name = component if bpy.data.objects.get(component) is None else f"{component}__standard_{i}"
    elif any(bpy.data.objects.get(component) is None for component in SLOTS):
        names = ", ".join(item["node"] for item in report["source_meshes"])
        raise ValueError(f"Separate the four movable parts and pass a role map. Available mesh nodes: {names}")

    angle = Matrix.Rotation(turns[forward], 4, "Z")
    pivot = bpy.data.objects.get("turret_pivot")
    if "pivot" in mapping or pivot is None:
        if pivot is None:
            pivot = bpy.data.objects.new("turret_pivot", None)
            bpy.context.collection.objects.link(pivot)
        if "pivot" in mapping:
            if (not isinstance(mapping["pivot"], list) or len(mapping["pivot"]) != 3 or
                    any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in mapping["pivot"])):
                raise ValueError("pivot must contain three Blender-space coordinates")
            pivot.matrix_world.translation = Vector(mapping["pivot"])
        else:
            turret = bpy.data.objects["turret"]
            corners = [turret.matrix_world @ Vector(v) for v in turret.bound_box]
            pivot.matrix_world.translation = ((min(v.x for v in corners) + max(v.x for v in corners)) / 2,
                              (min(v.y for v in corners) + max(v.y for v in corners)) / 2,
                              min(v.z for v in corners))
    bpy.context.view_layer.update()
    for obj in list(bpy.data.objects):
        if obj.parent is None:
            obj.matrix_world = angle @ obj.matrix_world
    bpy.context.view_layer.update()

    for component in SLOTS:
        objects = [obj for obj in bpy.data.objects if obj.type == "MESH" and role(obj.name, "enhanced") == component]
        for obj in objects:
            obj.data.calc_loop_triangles()
        total = sum(len(obj.data.loop_triangles) for obj in objects)
        if total <= 320:
            continue
        for obj in objects:
            triangles = len(obj.data.loop_triangles)
            if triangles <= 12:
                continue
            mesh = bmesh.new()
            mesh.from_mesh(obj.data)
            bmesh.ops.remove_doubles(mesh, verts=list(mesh.verts), dist=1e-6)
            bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
            mesh.to_mesh(obj.data)
            mesh.free()
            modifier = obj.modifiers.new("Native triangle budget", "DECIMATE")
            modifier.ratio = min(1.0, 245 / total)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=modifier.name)
    report["prepared_meshes"] = mesh_inventory()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def importer_key(glb, calibration, config):
    root = Path(__file__).parent
    parts = [digest(glb), digest(calibration), bpy.app.version_string, config,
             *(digest(root / name) for name in ("import_vehicle_artwork.py", "convert_vehicle_artwork.py",
                                                "convert_scout_vehicle.py"))]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


def prepare_package(glb, calibration, mapping, output):
    if glb.suffix.lower() != ".glb":
        raise ValueError("Expected a self-contained binary GLB")
    if not isinstance(mapping, dict) or set(mapping) - {"roles", "forward", "pivot"}:
        raise ValueError("Mapping supports roles, forward and pivot")
    key = importer_key(glb, calibration, mapping)
    destination = output / key
    names = ("vehicle.txt", "vehicle.json", *(f"{name}.hull" for name in SLOTS))
    try:
        prior = json.loads((destination / "import.json").read_text())
        if prior["files"] == {name: digest(destination / name) for name in names}:
            return destination
        raise ValueError(f"Cached package failed validation: {destination}")
    except FileNotFoundError:
        if destination.exists():
            raise ValueError(f"Incomplete cached package: {destination}")

    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".artwork-", dir=output) as workspace:
        staged = Path(workspace) / "package"
        report = {}
        export(glb, json.loads(calibration.read_text()), "enhanced", staged,
               prepare=lambda: prepare_import(mapping, report), sample_textures=True)
        report["files"] = {name: digest(staged / name) for name in names}
        (staged / "import.json").write_text(json.dumps(report, indent=2) + "\n")
        try:
            os.rename(staged, destination)
        except OSError as error:
            if error.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                raise
            if report["files"] != {name: digest(destination / name) for name in names}:
                raise ValueError(f"Outputs differ from the concurrent cached package: {destination}") from error
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glb", type=Path)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    mapping = json.loads(args.map.read_text()) if args.map else {}
    try:
        package = prepare_package(args.glb.resolve(), args.calibration, mapping, args.output.resolve())
        with tempfile.TemporaryDirectory(prefix=".selection-", dir=package.parent) as temporary:
            link = Path(temporary) / "current"
            link.symlink_to(package.name, target_is_directory=True)
            os.replace(link, package.parent / "current")
        print(f"Artwork package {package}")
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.exit(2, str(error) + "\n")


if __name__ == "__main__":
    main()
