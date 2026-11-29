"""Build Cinder, an original heavy tracked vehicle, in Blender."""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from create_demo_tank import block, material


def loft(name, section, rings, surfaces, parent=None, track=False):
    """Close a counterclockwise section around its length axis."""
    count = len(section)
    points = [(x * sx, y * sy + shift, z)
              for z, sx, sy, shift in rings for x, y in section]
    if track:
        points = [(z, x, y) for x, y, z in points]
    faces = [tuple(reversed(range(count)))]
    for ring in range(len(rings) - 1):
        base = ring * count
        for i in range(count):
            a, b = base + i, base + (i + 1) % count
            faces.append((a, b, b + count, a + count))
    faces.append(tuple(range(len(points) - count, len(points))))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    for surface in surfaces:
        mesh.materials.append(surface)
    if len(surfaces) > 1:
        for face in mesh.polygons:
            face.material_index = 1 if 0 < face.index <= count else 0
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        world = obj.matrix_world.copy()
        obj.parent = parent
        obj.matrix_world = world
    return obj


def cylinder(name, position, radius, length, rotation, surface, parent, sides=10):
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=radius, depth=length,
                                      location=position, rotation=rotation)
    obj = bpy.context.object
    obj.name = obj.data.name = name
    obj.data.materials.append(surface)
    world = obj.matrix_world.copy()
    obj.parent = parent
    obj.matrix_world = world
    return obj


def build(output, preview):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    oxide = material("Burnt orange ceramic", (0.43, 0.085, 0.036))
    slate = material("Blue-black steel", (0.035, 0.068, 0.091))
    sand = material("Slate sand composite", (0.32, 0.30, 0.23))
    cream = material("Warm identification enamel", (0.79, 0.57, 0.32))
    rubber = material("Track rubber", (0.045, 0.056, 0.061))
    optics = material("Mint optical glass", (0.16, 0.64, 0.55))
    for surface, roughness, metallic in ((oxide, .56, .3), (slate, .46, .6), (sand, .66, .18),
                                         (cream, .53, .12), (rubber, .89, 0), (optics, .23, .25)):
        inputs = surface.node_tree.nodes["Principled BSDF"].inputs
        inputs["Roughness"].default_value = roughness
        inputs["Metallic"].default_value = metallic

    hull = loft("hull", [(-.89,-2.22), (.89,-2.22), (1.24,-1.56), (1.32,1.61),
                         (1.06,2.14), (-1.06,2.14), (-1.32,1.61), (-1.24,-1.56)],
                [(0.20,.78,.92,.06), (.57,1,1,0), (1.03,.92,.91,.11)], [sand, slate])
    block("hull__standard_deck", (0,1.31,1.04), (1.98,1.07,.16), slate, hull)
    block("hull__standard_rear_id", (0,1.87,.91), (1.15,.19,.34), oxide, hull)
    for sign in (-1, 1):
        block(f"hull__standard_fender_{sign}", (sign*1.17,-.16,.87), (.38,3.64,.22), sand, hull)
        block(f"hull__enhanced_optic_{sign}", (sign*.70,-1.91,.8), (.32,.22,.16), optics, hull)
        block(f"hull__enhanced_rear_lamp_{sign}", (sign*.77,1.97,.71), (.21,.18,.23), cream, hull)
    for i in range(7):
        block(f"portable_rear_grille_{i}", (0,.92 + i*.13,1.138), (1.46,.058,.035), sand, hull)

    pivot = bpy.data.objects.new("turret_pivot", None)
    bpy.context.collection.objects.link(pivot)
    pivot.location = (0,-.34,1.04)
    pivot.parent = hull
    bpy.context.view_layer.update()
    turret = loft("turret", [(-.49,-1.57), (.48,-1.57), (1.02,-.73), (1.02,.21),
                             (.47,.62), (-.81,.62), (-1.06,.23), (-1.02,-.72)],
                 [(1.03,.77,.78,0), (1.27,1,1,0), (1.58,.85,.77,.10)], [oxide, slate], pivot)
    barrel_axis = (math.pi / 2, 0, 0)
    cylinder("barrel", (0,-2.23,1.30), .137, 2.04, barrel_axis, slate, pivot, sides=6)
    cylinder("barrel_tip", (0,-3.02,1.30), .201, .49, barrel_axis, sand, pivot, sides=6)
    block("turret__standard_mantlet", (0,-1.40,1.31), (.57,.50,.40), sand, turret)
    cylinder("turret__enhanced_hatch", (-.31,-.13,1.59), .25, .11, (0,0,0), slate, turret)
    block("turret__enhanced_optics", (.45,-.52,1.59), (.29,.48,.16), optics, turret)
    for i in range(3):
        block(f"portable_turret_id_{i}", (.30 + i*.123,.21,1.589), (.074,.25,.015), cream, turret)

    section = [(-2.13,.22), (-1.72,.03), (1.55,.03), (2.15,.26), (2.11,.58),
               (1.62,.76), (-1.74,.76), (-2.15,.54)]
    for sign, name in ((1, "left_track"), (-1, "right_track")):
        track = loft(name, section, [(sign*1.34-.27,1,1,0), (sign*1.34+.27,1,1,0)],
                     [rubber], hull, track=True)
        block(f"{name}__standard_guard", (sign*1.58,.08,.62), (.18,2.86,.22), oxide, track)
        for i, y in enumerate((-1.51, -.78, -.05, .68, 1.41)):
            detail = "standard" if i in (0, 4) else "enhanced"
            cylinder(f"{name}__{detail}_wheel_{i}", (sign*1.63,y,.30), .24, .16,
                     (0,math.pi/2,0), slate, track, sides=8)
            cylinder(f"portable_{name}_hub_{i}", (sign*1.73,y,.30), .096, .06,
                     (0,math.pi/2,0), sand, track, sides=8)
        for i in range(12):
            block(f"portable_{name}_shoe_{i}", (sign*1.35,-1.53 + i*.27,.775),
                  (.46,.073,.04), slate, track)

    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [pivot, *meshes]:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(output / "cinder.glb"), export_format="GLB", use_selection=True)

    scene = bpy.context.scene
    camera_data = bpy.data.cameras.new("Cinder preview")
    camera = bpy.data.objects.new("Cinder preview", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (6.7,-8.5,5.8)
    camera.rotation_euler = (Vector((0,-.35,.68)) - camera.location).to_track_quat("-Z","Y").to_euler()
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 6.2
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.color_type = "MATERIAL"
    shading.show_shadows = True
    shading.show_cavity = True
    shading.cavity_type = "BOTH"
    shading.background_type = "WORLD"
    scene.world = bpy.data.worlds.new("Cinder preview background")
    scene.world.color = (.05, .05, .05)
    scene.render.resolution_x, scene.render.resolution_y = 1000, 750
    scene.render.filepath = str(output / "cinder.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "cinder.blend"))
    if preview:
        bpy.ops.render.render(write_still=True)
    for obj in meshes:
        obj.data.calc_loop_triangles()
    manifest = {
        "name": "Cinder", "file": "cinder.glb", "license": "GPL-3.0-only",
        "provenance": "Independent procedural design. No ROM-derived geometry or images.",
        "authoring_axes": {"up": "+Z", "forward": "-Y"},
        "glb_axes": {"up": "+Y", "forward": "+Z"},
        "turret_pivot_blender": list(pivot.location),
        "components": {obj.name: obj.parent.name if obj.parent else None for obj in [pivot, *meshes]},
        "triangles": sum(len(obj.data.loop_triangles) for obj in meshes),
        "materials": [surface.name for surface in (oxide, slate, sand, cream, rubber, optics)],
    }
    (output / "cinder.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-preview", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    build(output, not args.skip_preview)


if __name__ == "__main__":
    main()
