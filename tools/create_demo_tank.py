"""Create an original, low-poly demonstration vehicle for pipeline testing."""

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def material(name, color):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, 1)
    result.use_nodes = True
    result.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (*color, 1)
    return result


def block(name, position, size, surface, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=position)
    obj = bpy.context.object
    obj.name = name
    obj.data.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(surface)
    if parent is not None:
        world = obj.matrix_world.copy()
        obj.parent = parent
        obj.matrix_world = world
    return obj


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)

    armor = material("sage armor", (0.22, 0.43, 0.31))
    dark = material("graphite tracks", (0.07, 0.09, 0.11))
    accent = material("amber accent", (0.93, 0.48, 0.13))
    hull = block("hull", (0, 0, 0.55), (2.8, 4.2, 0.8), armor)
    block("left_track", (-1.35, 0, 0.35), (0.5, 4.3, 0.7), dark, hull)
    block("right_track", (1.35, 0, 0.35), (0.5, 4.3, 0.7), dark, hull)
    block("front_plate", (0, -1.9, 0.85), (2.4, 0.35, 0.3), accent, hull)

    pivot = Vector((0, -0.15, 1.05))
    turret = bpy.data.objects.new("turret_pivot", None)
    bpy.context.collection.objects.link(turret)
    turret.location = pivot
    block("turret", (0, -0.15, 1.35), (1.85, 1.8, 0.55), armor, turret)
    block("barrel", (0, -1.8, 1.35), (0.28, 2.1, 0.28), dark, turret)
    block("barrel_tip", (0, -2.8, 1.35), (0.44, 0.18, 0.44), accent, turret)

    camera_data = bpy.data.cameras.new("preview camera")
    camera = bpy.data.objects.new("preview camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (6, -7, 5)
    camera.rotation_euler = (Vector((0, 0, 0.7)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 7.5
    bpy.context.scene.camera = camera
    light_data = bpy.data.lights.new("preview light", type="AREA")
    light = bpy.data.objects.new("preview light", light_data)
    bpy.context.collection.objects.link(light)
    light.location = (4, -3, 7)
    light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat("-Z", "Y").to_euler()
    light_data.energy = 1000
    light_data.size = 5
    bpy.context.scene.render.resolution_x = 800
    bpy.context.scene.render.resolution_y = 600

    bpy.ops.wm.save_as_mainfile(filepath=str((args.output / "scout-01.blend").resolve()))
    bpy.ops.object.select_all(action="DESELECT")
    selected = [hull, turret, *[obj for obj in bpy.data.objects if obj.type == "MESH"]]
    for obj in selected:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str((args.output / "scout-01.glb").resolve()),
        export_format="GLB", use_selection=True,
    )
    bpy.context.scene.render.engine = "BLENDER_WORKBENCH"
    bpy.context.scene.render.filepath = str((args.output / "scout-01.png").resolve())
    bpy.ops.render.render(write_still=True)
    manifest = {
        "contract_version": 1, "name": "Scout-01", "model_id": "SCOUT-01",
        "origin": "independently authored procedural demonstration",
        "authorship": "independent", "format": "glb",
        "units": "Blender units", "game_units_per_source_unit": 100.0,
        "scale_status": "provisional; calibrate against target vehicle in-game",
        "axis": "Z up; turret and barrel point toward -Y",
        "coordinate_system": {"up": "+Z", "forward": "-Y", "handedness": "right"},
        "turret_pivot_xyz": list(pivot),
        "components": ["hull", "left_track", "right_track", "front_plate", "turret", "barrel", "barrel_tip"],
        "hierarchy": {"hull": ["left_track", "right_track", "front_plate"],
                      "turret_pivot": ["turret", "barrel", "barrel_tip"]},
        "health_states": ["healthy"], "lods": [0],
        "materials": ["base_color"], "fallback": "original_on_error",
        "native_replacement_status": "reference artwork only; no native renderer adapter",
    }
    (args.output / "scout-01.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
