"""Run with Blender to create a private inspection project from an exported OBJ."""

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector
sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview_quality import assess_pixels


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--glb", type=Path, help="optional private GLB inspection export")
    parser.add_argument("--preview", type=Path, help="optional rendered PNG")
    parser.add_argument("--textured-preview", type=Path, help="optional Cycles material PNG")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    manifest = json.loads(args.input.with_suffix(".json").read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(args.input.resolve()))

    roots = {}
    variants = {}
    turret_pivot = Vector(manifest.get("turret_pivot_xyz", [0, 0, 0]))
    for component in manifest["components"]:
        key = (component["state"], component["ordinal"])
        variant = variants.get(component["state"])
        if variant is None:
            variant = bpy.data.objects.new(component["state"], None)
            bpy.context.collection.objects.link(variant)
            variants[component["state"]] = variant
        root = bpy.data.objects.new(
            f"{component['state']}_{component['ordinal']:02d}_{component['component']}", None
        )
        bpy.context.collection.objects.link(root)
        root.parent = variant
        if component.get("runtime_transform") == "turret_yaw":
            root.location = turret_pivot
        roots[key] = root
        for mesh in component["meshes"]:
            obj = bpy.data.objects.get(mesh["name"])
            if obj is not None:
                obj.parent = root
                if component.get("runtime_transform") == "turret_yaw":
                    obj.location -= turret_pivot
                if component["state"] != "healthy" or mesh.get("lod", 0) != 0 or component["type"] in (15, 17, 18):
                    obj.hide_set(True)
                    obj.hide_render = True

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
    camera_data.clip_end = max(extent * 10, 1000000)
    bpy.context.scene.camera = camera
    camera.hide_set(True)

    light_data = bpy.data.lights.new("Inspection light", type="AREA")
    light = bpy.data.objects.new("Inspection light", light_data)
    bpy.context.collection.objects.link(light)
    light.location = center + Vector((extent, -extent * 0.5, extent))
    light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
    light_data.energy = 1500 * max((extent / 5) ** 2, 1)
    light_data.shape = "DISK"
    light_data.size = extent
    light.hide_set(True)
    world = bpy.data.worlds.new("Inspection ambient light")
    world.use_nodes = True
    world.node_tree.nodes.get("Background").inputs["Color"].default_value = (1, 1, 1, 1)
    world.node_tree.nodes.get("Background").inputs["Strength"].default_value = 0.8
    bpy.context.scene.world = world
    bpy.context.scene.render.resolution_x = 900
    bpy.context.scene.render.resolution_y = 700
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.clip_end = max(extent * 10, 1000000)
                area.spaces.active.region_3d.view_location = center
                area.spaces.active.region_3d.view_distance = extent * 1.5
                area.spaces.active.shading.type = "MATERIAL"

    missing_images = [image.filepath for image in bpy.data.images if image.source == "FILE" and not Path(bpy.path.abspath(image.filepath)).is_file()]
    if missing_images:
        print(f"Warning: {len(missing_images)} texture images are unavailable")
    bpy.ops.file.pack_all()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()))
    if args.preview:
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.scene.render.engine = "BLENDER_WORKBENCH"
        bpy.context.scene.render.filepath = str(args.preview.resolve())
        bpy.ops.render.render(write_still=True)
    if args.textured_preview:
        args.textured_preview.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.scene.render.engine = "CYCLES"
        bpy.context.scene.cycles.device = "CPU"
        bpy.context.scene.cycles.samples = 16
        bpy.context.view_layer.cycles.use_denoising = False
        bpy.context.scene.render.filepath = str(args.textured_preview.resolve())
        bpy.ops.render.render(write_still=True)
        rendered = bpy.data.images.load(str(args.textured_preview.resolve()), check_existing=False)
        quality = assess_pixels(rendered.pixels, rendered.size[0], rendered.size[1], rendered.channels)
        bpy.data.images.remove(rendered)
        print(f"Textured preview quality: {quality}")
        if not quality["acceptable"]:
            raise RuntimeError("Textured preview is blank or nearly black")
    if args.glb:
        args.glb.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        for component in manifest["components"]:
            if component["state"] != "healthy":
                continue
            for mesh in component["meshes"]:
                obj = bpy.data.objects.get(mesh["name"])
                if obj is not None and mesh.get("lod", 0) == 0 and component["type"] not in (15, 17, 18):
                    obj.select_set(True)
        bpy.ops.export_scene.gltf(
            filepath=str(args.glb.resolve()), export_format="GLB", use_selection=True
        )


if __name__ == "__main__":
    main()
