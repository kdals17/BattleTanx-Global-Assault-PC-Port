"""Author an independent arcade utility vehicle and a folding freight pod."""

import argparse
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from create_cinder import block, cylinder, loft, material
from convert_vehicle_artwork import encode, linear_rgb, native_axes


def build(output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    basalt = material("Basalt ceramic", (.065, .098, .124))
    cobalt = material("Ocean blue enamel", (.075, .26, .34))
    dune = material("Pale sand armor", (.51, .45, .31))
    copper = material("Signal vermilion", (.63, .14, .034))
    rubber = material("Charcoal tread", (.034, .04, .047))
    hub = material("Forged titanium", (.26, .29, .32))
    glass = material("Amber optic", (.77, .48, .092))
    for surface, roughness, metal in ((basalt, .57, .24), (cobalt, .45, .28), (hub, .46, .51),
                                       (dune, .65, .17), (copper, .4, .18), (glass, .29, .21)):
        inputs = surface.node_tree.nodes["Principled BSDF"].inputs
        inputs["Roughness"].default_value = roughness
        inputs["Metallic"].default_value = metal

    hull = loft("hull", [(-.70,-2.19), (.70,-2.19), (1.08,-1.77), (1.29,-.75),
                        (1.27,1.43), (1.07,2.12), (-1.07,2.12), (-1.27,1.43),
                        (-1.29,-.75), (-1.08,-1.77)],
                [(.21,.78,.90,.08), (.48,.96,1,0), (.79,1,1,0), (1.03,.82,.88,.12)],
                [cobalt, basalt])
    for sign in (-1, 1):
        block(f"hull__standard_sill_{sign}", (sign*1.04,.08,.80), (.36,3.28,.22), dune, hull)
        block(f"hull__standard_bumper_{sign}", (sign*.47,-2.04,.55), (.54,.32,.23), basalt, hull)
        block(f"hull__enhanced_light_{sign}", (sign*.75,-1.81,.79), (.27,.23,.14), glass, hull)
        block(f"hull__enhanced_hook_{sign}", (sign*.58,1.94,.51), (.28,.31,.26), copper, hull)
    block("hull__standard_rear_baffle", (0,1.59,.95), (1.47,.58,.23), basalt, hull)
    for i in range(5):
        block(f"hull__enhanced_baffle_fin_{i}", (0,1.38+i*.09,1.078), (1.32,.042,.028), hub, hull)
    block("hull__enhanced_rear_warning", (0,1.96,.79), (.51,.17,.19), copper, hull)

    pivot = bpy.data.objects.new("turret_pivot", None)
    bpy.context.collection.objects.link(pivot)
    pivot.location = (0,-.34,1.03)
    bpy.context.view_layer.update()
    turret = loft("turret", [(-.43,-1.54), (.46,-1.54), (.89,-.95), (1.05,-.28), (.97,.38),
                             (.61,.66), (-.65,.66), (-1.01,.33), (-1.02,-.30), (-.88,-.98)],
                  [(1.03,.72,.79,0), (1.20,1,1,0), (1.46,.99,.94,.06), (1.63,.76,.71,.14)],
                  [dune, basalt], pivot)
    axis = (math.pi/2,0,0)
    cylinder("barrel", (0,-2.19,1.32), .15, 1.93, axis, basalt, pivot, sides=8)
    cylinder("barrel_tip", (0,-3.02,1.32), .22, .31, axis, hub, pivot, sides=8)
    cylinder("turret__enhanced_origin_collar", (0,-1.62,1.32), .25, .28, axis, copper, pivot, sides=8)
    block("turret__standard_visor", (.37,-.96,1.59), (.57,.37,.22), basalt, turret)
    block("turret__enhanced_visor_glass", (.37,-1.15,1.62), (.40,.09,.12), glass, turret)
    cylinder("turret__enhanced_offset_hatch", (-.39,.02,1.64), .24, .13, (0,0,0), cobalt, turret, sides=10)
    block("turret__enhanced_counterweight", (0,.52,1.38), (.63,.31,.24), cobalt, turret)
    for sign in (-1, 1):
        block(f"turret__enhanced_shoulder_{sign}", (sign*.83,-.12,1.38), (.25,.67,.14), copper, turret)

    section = [(-2.15,.24), (-1.85,.07), (-1.53,.02), (1.60,.02), (1.99,.14), (2.15,.34),
               (2.04,.62), (1.72,.74), (-1.68,.74), (-2.05,.55)]
    for sign, name in ((1, "left_track"), (-1, "right_track")):
        center = sign * 1.29
        track = loft(name, section, [(center-.31,1,1,0), (center,1,1,0), (center+.31,1,1,0)],
                     [rubber], hull, track=True)
        block(f"{name}__standard_skirt", (sign*1.55,.04,.62), (.23,2.78,.19), cobalt, track)
        for i, y in enumerate((-1.60,-.94,-.30,.34,.98,1.62)):
            band = "standard" if i in (0,5) else "enhanced"
            cylinder(f"{name}__{band}_wheel_{i}", (sign*1.62,y,.30), .22, .18, (0,math.pi/2,0),
                     hub if i in (0,5) else basalt, track, sides=8)
        for i,y in enumerate((-1.39,-.77,-.15,.47,1.09)):
            block(f"{name}__enhanced_shoe_{i}", (sign*1.50,y,.19), (.24,.16,.11), hub, track)
    bpy.ops.export_scene.gltf(filepath=str(output / "breakwater.glb"), export_format="GLB")
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "breakwater.blend"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    shell = material("Freight blue enamel", (.075,.26,.34))
    brace = material("Freight corner stainless", (.23,.32,.36))
    seal = material("Freight caution orange", (.71,.24,.05))
    block("freight_pod", (0,0,.88), (2.15,3.62,1.68), shell)
    for x in (-1.08,1.08):
        for i in range(7):
            block(f"rib_{x}_{i}", (x,-1.45+i*.48,.88), (.09,.12,1.56), brace)
    for x in (-.65,.65):
        block(f"door_latch_{x}", (x,1.84,.87), (.11,.12,1.50), brace)
        block(f"door_marker_{x}", (x,1.91,.53), (.34,.06,.17), seal)
    bpy.ops.export_scene.gltf(filepath=str(output / "freight-pod.glb"), export_format="GLB")
    bpy.context.view_layer.update()
    vertices, faces = [], []
    for obj in sorted(bpy.data.objects, key=lambda node: node.name):
        if obj.type != "MESH":
            continue
        obj.data.calc_loop_triangles()
        rgb = linear_rgb(obj.data.materials[0].diffuse_color[:3], 8)
        start = len(vertices)
        vertices.extend((tuple(value * 29 for value in native_axes(obj.matrix_world @ vertex.co)), rgb)
                        for vertex in obj.data.vertices)
        faces.extend(tuple(start + index for index in triangle.vertices) for triangle in obj.data.loop_triangles)
    payload, _ = encode(vertices, faces, "enhanced")
    (output / "freight-pod.hull").write_text(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.output.mkdir(parents=True, exist_ok=True)
    build(args.output.resolve())


if __name__ == "__main__":
    main()
