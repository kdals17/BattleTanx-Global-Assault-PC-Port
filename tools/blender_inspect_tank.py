"""Run with Blender to create a private inspection project from an exported OBJ."""

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--glb", type=Path, help="optional private GLB inspection export")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    manifest = json.loads(args.input.with_suffix(".json").read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(args.input.resolve()))

    roots = {}
    for component in manifest["components"]:
        key = (component["state"], component["ordinal"])
        root = bpy.data.objects.new(
            f"{component['state']}_{component['ordinal']:02d}_{component['component']}", None
        )
        bpy.context.collection.objects.link(root)
        roots[key] = root
        if component["state"] == "damaged":
            root.hide_set(True)
            root.hide_render = True
        for mesh in component["meshes"]:
            obj = bpy.data.objects.get(mesh["name"])
            if obj is not None:
                obj.parent = root

    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError("The extracted model contains no exportable meshes")
    corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    minimum = Vector(tuple(min(c[axis] for c in corners) for axis in range(3)))
    maximum = Vector(tuple(max(c[axis] for c in corners) for axis in range(3)))
    center = (minimum + maximum) / 2
    extent = max((maximum - minimum).length, 1.0)

    camera_data = bpy.data.cameras.new("Inspection camera")
    camera = bpy.data.objects.new("Inspection camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = center + Vector((extent, -extent, extent * 0.7))
    direction = center - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = extent * 1.5
    bpy.context.scene.camera = camera

    light_data = bpy.data.lights.new("Inspection light", type="AREA")
    light = bpy.data.objects.new("Inspection light", light_data)
    bpy.context.collection.objects.link(light)
    light.location = center + Vector((extent, -extent * 0.5, extent))
    light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
    light_data.energy = 1500
    light_data.shape = "DISK"
    light_data.size = extent
    bpy.context.scene.render.resolution_x = 900
    bpy.context.scene.render.resolution_y = 700

    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()))
    if args.glb:
        args.glb.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        for component in manifest["components"]:
            if component["state"] != "healthy":
                continue
            roots[(component["state"], component["ordinal"])].select_set(True)
            for mesh in component["meshes"]:
                obj = bpy.data.objects.get(mesh["name"])
                if obj is not None:
                    obj.select_set(True)
        bpy.ops.export_scene.gltf(
            filepath=str(args.glb.resolve()), export_format="GLB", use_selection=True
        )


if __name__ == "__main__":
    main()
