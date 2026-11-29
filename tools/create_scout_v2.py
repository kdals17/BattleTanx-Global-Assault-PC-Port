"""Generate original Scout-01 V2 source scene, portable GLB and preview in Blender."""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from create_demo_tank import block, material


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)

    teal = material("Lagoon armor", (0.05, 0.42, 0.47))
    navy = material("Deep slate", (0.04, 0.09, 0.17))
    amber = material("Apricot identification", (0.95, 0.35, 0.08))
    ivory = material("Ivory ceramic", (0.74, 0.77, 0.73))
    rubber = material("Graphite rubber", (0.08, 0.10, 0.12))

    def plate(name, pos, size, mat, parent=None, bevel=0):
        obj = block(name, pos, size, mat, parent)
        if bevel:
            bpy.context.view_layer.objects.active = obj
            mod = obj.modifiers.new("Armor chamfer", "BEVEL")
            mod.width = bevel
            mod.segments = 1
            bpy.ops.object.modifier_apply(modifier=mod.name)
        return obj

    hull = plate("hull", (0, 0.03, 0.55), (2.64, 4.16, 0.80), teal, bevel=0.17)
    plate("hull__standard_nose", (0,-1.99,0.57), (1.65,0.21,0.38), ivory, hull, 0.045)
    plate("hull__standard_deck", (0,1.21,0.97), (1.46,1.07,0.19), navy, hull, 0.055)
    plate("hull__enhanced_stripe", (0,0.73,1.074), (0.42,0.44,0.065), amber, hull)
    for x in (-0.86, 0.86):
        plate(f"hull__enhanced_lamp_{x}", (x,-1.94,0.75), (0.23,0.25,0.12), amber, hull)
    for y in (1.05, 1.22, 1.39, 1.56, 1.73):
        plate(f"portable_grille_{y}", (0,y,1.082), (1.18,0.065,0.024), ivory, hull)

    pivot = bpy.data.objects.new("turret_pivot", None)
    bpy.context.collection.objects.link(pivot)
    pivot.parent = hull
    pivot.location = Vector((0, -0.20, 1.08)) - hull.location
    bpy.context.view_layer.update()
    turret = plate("turret", (0,-0.20,1.36), (1.76,1.58,0.55), teal, pivot, 0.135)
    plate("barrel", (0,-1.70,1.38), (0.29,1.92,0.29), navy, pivot, 0.065)
    plate("barrel_tip", (0,-2.69,1.38), (0.40,0.26,0.37), amber, pivot, 0.04)
    plate("turret__enhanced_hatch", (0,0.13,1.66), (0.61,0.53,0.12), ivory, pivot, 0.04)
    plate("portable_antenna", (0.54,0.34,1.87), (0.035,0.035,0.58), navy, pivot)

    for sign, name in ((1, "left_track"),(-1,"right_track")):
        track = plate(name, (sign*1.38,0,0.36), (0.54,4.25,0.69), rubber, hull, 0.14)
        plate(f"{name}__standard_rail", (sign*1.66,0,0.43), (0.10,2.99,0.22), navy, track, 0.04)
        for i, y in enumerate((-1.42, -0.70, 0.02, 0.74, 1.46)):
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.20, depth=0.20,
                                              location=(sign*1.70,y,0.34),
                                              rotation=(0,math.pi/2,0))
            wheel = bpy.context.object
            wheel.name = f"{name}__enhanced_wheel_{i}"
            wheel.data.name = wheel.name
            wheel.data.materials.append(ivory)
            saved = wheel.matrix_world.copy()
            wheel.parent = track
            wheel.matrix_world = saved
            plate(f"portable_{name}_hub_{i}", (sign*1.77,y,0.34), (0.037,0.11,0.11), amber, track)
        for i in range(14):
            plate(f"portable_{name}_cleat_{i}", (sign*1.38,-1.90+i*0.29,0.709),
                  (0.42,0.087,0.036), navy, track)

    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [pivot, *meshes]:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(out / "scout-01-v2.glb"), export_format="GLB", use_selection=True)
    scene = bpy.context.scene
    camera_data = bpy.data.cameras.new("Preview camera")
    camera = bpy.data.objects.new("Preview camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (6,-8,5)
    camera.rotation_euler = (Vector((0,-0.12,0.85)) - camera.location).to_track_quat("-Z","Y").to_euler()
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 7.1
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "BOTH"
    scene.render.resolution_x, scene.render.resolution_y = 1000, 750
    scene.render.filepath = str(out / "scout-01-v2.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "scout-01-v2.blend"))
    bpy.ops.render.render(write_still=True)
    for obj in meshes:
        obj.data.calc_loop_triangles()
    manifest = {
        "name": "Scout-01 V2", "provenance": "Original procedural artwork created for MOD-010",
        "license": "GPL-3.0-only, same terms as the repository",
        "file": "scout-01-v2.glb", "preview": "scout-01-v2.png",
        "source": "tools/create_scout_v2.py", "units": "Blender authoring units",
        "authoring_axes": {"up": "+Z", "forward": "-Y", "handedness": "right"},
        "glb_axes": {"up": "+Y", "forward": "+Z", "handedness": "right"},
        "turret_pivot_blender_world": [0, -0.20, 1.08],
        "hierarchy": {obj.name: obj.parent.name if obj.parent else None for obj in [pivot, *meshes]},
        "materials": {m.name: list(m.diffuse_color) for m in (teal, navy, amber, ivory, rubber)},
        "textures": [],
        "geometry": {"source_vertices": sum(len(o.data.vertices) for o in meshes),
                     "triangles": sum(len(o.data.loop_triangles) for o in meshes)},
    }
    (out / "scout-01-v2.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
