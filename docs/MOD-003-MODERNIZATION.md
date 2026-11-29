# MOD-003 modernization infrastructure

## Status and boundary

This branch adds source-defined batch export, separate solid and textured Blender previews, an original demonstration tank, SDL2 controller diagnostics, a replacement package preflight, and an owner-side command helper. It does not install a native GLB renderer adapter. `replacement_candidate` in the preflight report means the package is structurally usable; `native_adapter_available` remains false. The game continues to draw its original display lists.

The translated tank draw path selects healthy or damaged parts, LODs, and conditional overlays in `src/code/unknown/8009299C.c` and `src/code/render/800AE184_model_lod_draw.c`. The PC runtime passes those display lists to RT64 through `Context::send_dl` in `port/pc/recomp/rt64_context.cpp`. Neither a stable per-tank draw-call identity nor a verified runtime transform has been captured in this cloud environment. A native geometry hook needs both. Hooking all display lists by model slot alone could replace unrelated instances or lose effects. Collision and simulation data stay in the gameplay code and can remain separate from a future visual hook.

The owner should capture a repeatable M1A1 scene with the current runtime and compare it with `private-original-assets/models/M1A1/replacement-diagnostic.json`. The missing facts are the healthy LOD 0 draw-call identity, RT64 model/view matrix at each part, turret rotation pivot, track motion, damage transition, and the appropriate GPU geometry submission path. An opt-in bounded runtime capture tool is still needed before implementing the native adapter. There is no runtime switch for replacement geometry yet. `tools/validate_visual_replacement.py` is a file preflight only and fails safely with `original_fallback` for malformed input.

## Vehicle and Blender pipeline

`tools/batch_vehicle_export.py` parses all 15 tank records in `src/code/gameplay/80122384_gameplay_definition_data.c`. It fingerprints the local extracted common world, geometry inventory, texture inventory, state pool, decoded textures, and exporter source. It skips unchanged OBJ exports, writes `vehicle-catalog.json`, and generates a `replacement-diagnostic.json` for every successful vehicle. Each vehicle's JSON retains state, component class, LOD, model slot, render condition, raw N64 coordinates, turret pivot, bounds, tile state, alpha range, and texture preview links. Missing references appear in `warnings` and the catalog's unresolved count. The 15 definitions have ROM-free source validation, but only M1A1 has owner visual confirmation. The full batch still needs local extraction data.

The previous `--preview` uses Blender Workbench, which displays a solid model without textures. `--textured-preview` uses Cycles and image materials from the OBJ/MTL import. The Blender project packs available external images so it can be reopened away from the extraction directory. A GLB export selects the visible healthy, LOD 0 base pieces. Damaged, other LODs, shield, and player-color overlays remain hidden but inspectable in the BLEND file. Texture transparency follows Blender's OBJ import and may differ from N64 combiner or palette behavior. The manifests retain unresolved tile and alpha data rather than asserting an exact material match. Synthetic cloud Blender 4.3.2 generation verified the two PNG paths and GLB export. Owner-side comparison with gameplay remains required.

## Original demonstration art

`tools/create_demo_tank.py` defines the fictional Scout-01 in Blender. It has separate hull, left and right tracks, front plate, turret, barrel, and muzzle tip. Z is up, forward is negative Y, and the turret parent origin is `(0, -0.15, 1.05)` in arbitrary Blender units. The script creates editable `scout-01.blend`, browser-compatible `scout-01.glb`, preview PNG, and JSON manifest. The GLB, PNG, and JSON under `assets/demo/` are independently authored and safe to transfer as demonstration artwork. The generated image is a solid preview. This is pipeline art, not a production asset or an exact replica. Run `tools/validate_visual_replacement.py` on the package before testing a future native adapter.

## Controller and presentation

The native runtime already supports `right_trigger` as the Z/primary-fire binding in `port/pc/recomp/runtime_probe.cpp`. F10 → Controllers → Player 1 → Controller bindings → Z trigger can capture the owner's right trigger. `port/pc/src/pc_settings.cpp` also accepts `controller1.z=right_trigger` in `settings.ini`. No new gameplay binding is required. Controller slot labels in F10 remain generic; `tools/controller_diagnostic.py` now reports the actual SDL2 joystick and mapped controller names, whether SDL recognizes each device, and mapping load errors. `tools/modernized_local.sh play` sets `SDL_GAMECONTROLLERCONFIG_FILE` to the owner's existing wootbeer database and launches through MangoHud when installed. A future F10 UI change needs RT64 build and physical validation.

F10 → Video already exposes original 4:3, match-window expansion, 16:9, 16:10, 21:9, and 32:9. RT64 configuration in `port/pc/recomp/rt64_context.cpp` also exposes render scale, MSAA, VSync, and a presentation frame limit. The frame limit does not by itself raise gameplay simulation rate. HUD alignment, camera coverage, and interpolation quality across widescreen and higher refresh rates remain unverified. No timing or renderer defaults changed in this branch.

## Owner workflow

Run from `~/Projects/BattleTanx-Modernized/evaluation/ghostship` after synchronization. Override `BTGA_PROJECT_ROOT`, `BTGA_PRIVATE_ROOT`, `BTGA_ARCHIVE_ROOT`, `BTGA_ROM`, or `BTGA_CONTROLLER_MAPPING_FILE` as needed. `extract`, `export`, and `batch` write commercial derivatives only under `private-original-assets`. `demo` writes independent art under `independent-art`. The archive command copies only the independently authored demo and documentation. Run the owner's existing `scripts/archive-browsertanx.sh` separately for other established references.

```bash
bash tools/modernized_local.sh controller
bash tools/modernized_local.sh validate-demo
bash tools/modernized_local.sh extract
bash tools/modernized_local.sh export M1A1
bash tools/modernized_local.sh blender M1A1
bash tools/modernized_local.sh batch
bash tools/modernized_local.sh archive
```

For a direct preview of an already extracted model, run:

```bash
PRIVATE="$HOME/Projects/BattleTanx-Modernized/private-original-assets"
flatpak run org.blender.Blender --background --python tools/blender_inspect_tank.py -- \
  --input "$PRIVATE/models/M1A1/M1A1.obj" \
  --output "$PRIVATE/models/M1A1/M1A1-inspection.blend" \
  --glb "$PRIVATE/models/M1A1/M1A1-original-reference.glb" \
  --preview "$PRIVATE/models/M1A1/M1A1-solid.png" \
  --textured-preview "$PRIVATE/models/M1A1/M1A1-textured.png"
```

## Next milestone

Capture M1A1 draw identities and transforms in a bounded owner-side RT64 session. Build a narrow, opt-in renderer adapter that consumes a validated replacement manifest, draws original geometry when loading fails, and leaves gameplay collision and timing unchanged. Then validate the independent Scout-01 package in-game before scaling replacement to other vehicles. The batch and GLB exports need owner visual inspection and catalog warning review first.

Original commercial assets and all ROM-derived OBJ, PNG, BLEND, GLB, and metadata remain private. GPL source availability does not grant redistribution rights to those assets.
