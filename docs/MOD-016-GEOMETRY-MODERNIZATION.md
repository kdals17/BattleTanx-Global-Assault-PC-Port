# MOD-016 geometry modernization

**Geometry** is the recommended playable profile. It combines the MOD-015 mission-one look with MOD-014’s broader material eligibility and optional local Real-ESRGAN. **Breakwater** is the optional vehicle showcase. The original artwork is available by omitting the artwork argument. Fresh native settings target 2560 × 1440 and 60 FPS through RT64 interpolation, with 2× MSAA where supported. Check F10 on an existing installation, which can retain saved display settings.

## Prepare, drive and compare

Use the prepared Ubuntu 24.04 Distrobox on Bazzite and the existing [native prerequisites](../port/pc/README.md). The ROM, private texture captures, generated recompilation output and replacement texture packs stay local.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin feature/mod-016-geometry-modernization
git switch feature/mod-016-geometry-modernization 2>/dev/null ||
  git switch -c feature/mod-016-geometry-modernization FETCH_HEAD
git merge --ff-only FETCH_HEAD
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh prepare-remaster geometry &&
  bash tools/modernized_local.sh prepare-artwork &&
  bash tools/modernized_local.sh play-remastered geometry breakwater
'
```

In F10, confirm 16:9, 1440p, 60 Hz and **16:9 campaign world and peripheral visibility**. Start Campaign mission one. Once you have control, hold position with a nearby vehicle in view and turn both ways so it crosses the outer part of the display. Repeat with moving friendly and enemy vehicles, at close range and at a distance. Look for complete hulls, tracks and turrets, early disappearances and original distance-based LOD changes. Check projectile and mesh-effect visibility at the edges, then compare by switching the visibility setting off and repeating at 4:3. Use `play-remastered geometry` for original vehicle artwork. Use `play-remastered slice` or `play-remastered remastered` to compare past profiles. Check steering, collision, objectives and scripted transitions on the same route.

Start a separate 16:9 run with the visibility setting enabled. Press F9 once after gaining control, continue driving for the automatic 60-second stop and close normally. Share the printed `diagnostics/MOD-016-geometry.*/benchmark.zip` and optionally `private-original-assets/MOD-016/reviews/geometry*/aggregate.json`. The benchmark reports successful frame submissions, pacing, actual resolutions, active mission, consumed textures, recovered draw tests and RT64 triangle-command counts by component. A zero peripheral count can mean the route failed to cross a recoverable edge. A zero artwork count warrants checking that a supported healthy M1A1 was submitted during capture. Keep full logs, captures, review sheets and hash-level reports locally. If normal close returns 139, the existing RUNTIME-001 instructions apply.

Preparation reuses earlier captures. F8 collects more private captures while driving and `bash tools/modernized_local.sh remaster-textures geometry` builds them. The launcher can fall back to a prior usable MOD-014 pack or stock textures when a new pack is unavailable. It uses a detected local Real-ESRGAN backend or the supplied `BTGA_REALESRGAN_ROOT`. Pass `BTGA_NEURAL=0` consistently to preparation, review and launch for the deterministic pack. Earlier profiles remain selectable.

## Visibility and artwork

The tank render entry shares a radius test and a four-corner collision-footprint test with other subsystems. Both tests use the original horizontal view basis and can reject a tank before its components reach RT64. The MOD-012 world collector only widened its own pass. MOD-016 recovers lateral rejects at 16:9 in scoped rendering calls for tanks, vehicle-model actors and rotating attachments, projectile and shell models, static props and mesh effects. It retains the stock radius distance gate, original near and region gates, existing LOD selection and original 4:3 path. The recovery predicate reads camera parameters and never writes guest state. Shared visibility calls from spawn, AI, sound and effect activation still use the stock decision. Scripted camera, split-screen and other unsupported view modes keep their existing path. The pickup path uses a separate visibility route and has no new override.

Breakwater is an independently authored industrial tracked vehicle with shaped armor, optical housings, running gear and surface colors. The four native lists have 1,104 triangles and use 22,416 bytes of existing staging storage per complete set. The healthy M1A1 renderer uses its usual component transforms and LOD selection to place the optional artwork. Collision, controls, damage logic and stock shadow geometry keep their existing data. Unsupported, damaged or unstaged artwork uses the existing stock fallback. The authored freight pod is an independent ribbed and latched cargo prop. It uses the same native mesh writer and RT64 renderer in the synthetic street fixture. Retail cargo identity, transforms and safe substitution require an owner-side mapping, so the current playable showcase changes vehicles.

Geometry inherits the scoped MOD-015 directional light, cool ambient shading, distance haze and warm combat cores. The authored bevels and color regions improve separation under that pass. The native artwork uses vertex colors and the existing depth buffer. Retail contact shadows are the existing ones.

[RT64 comparison with fixed texture pack and two turret poses](media/mod-016-geometry-comparison.webp)

Both artwork poses used the same component lists. RT64 processed 30,720 turret, 58,080 hull-slot, and 35,520 commands for each track over 120 frames per pose. The hull-slot figure contains the freight pod’s 228 triangles per frame. The stock-geometry proxy and both artwork runs each presented 120 frames at 1280 × 720 on software Vulkan. The proxy sampled eight Geometry bindings and each artwork run sampled five. The two artwork captures differ in the turret and its immediate occlusion region. These are original synthetic scenes. Physical retail placement, the owner corpus and RX 7800 XT performance still need a local run. The MOD-015 physical reference is 59.98 FPS average, 58.99 FPS 1% low, 21.95% GPU and 7.06% CPU utilization, zero failed presentations and 29 textures consumed over 60.01 seconds at 1440p.

## Persistent private material assignments

The geometry pack merges earlier private material overrides and gives MOD-016 entries precedence. Use the local review sheet to find the 16-digit RT64 hashes for the three affected surfaces. Supply their actual hashes as shell variables before these commands.

```bash
bash tools/modernized_local.sh remaster-review geometry
bash tools/modernized_local.sh set-material "$INDUSTRIAL_PANEL_HASH" industrial
bash tools/modernized_local.sh set-material "$TRAILER_SIDING_HASH" industrial
bash tools/modernized_local.sh set-material "$TRAILER_DOOR_HASH" painted-metal
bash tools/modernized_local.sh remaster-textures geometry
```

Use `painted-metal` for enamel and `industrial` for worn or bare siding. Use `reset` to remove the MOD-016 assignment. The file is `private-original-assets/MOD-016/texture-overrides.json`. Metal recipes use a lower weathering strength to retain panel outlines and door detail. Mixed screen/world textures can take the guarded 2× shared-texture route only when world use dominates and the existing protections pass. Other known screen-use bindings stay stock. The deterministic and local neural builds both validated nine bindings from the independent ten-hash fixture. The neural run produced eight hybrid replacements. These fixture counts are independent of the owner’s 45-hash MOD-014 and 29-hash MOD-015 datasets.

## Import a Tripo-compatible GLB

Export a self-contained GLB from an independently authored vehicle. The script uses an installed Blender or the Bazzite Blender Flatpak and works offline with the resulting file.

```bash
bash tools/modernized_local.sh import-artwork /absolute/path/to/vehicle.glb
```

Supply the optional second argument if the four movable objects use other names. An example role map follows. Use the source node names shown in the import report.

```json
{
  "roles": {
    "hull": "Chassis",
    "turret": ["Turret", "Barrel"],
    "left_track": "Left Track",
    "right_track": "Right Track"
  },
  "forward": "+Y",
  "pivot": [0, 0, 1.4]
}
```

Supported forward values are `+Y`, `-Y`, `+X` and `-X` in Blender coordinates after glTF import. Left is positive X after normalization. The pivot defaults to the turret’s bottom center or an existing `turret_pivot` marker. In Blender, separate fused models into closed, outward-wound shells for each component. Keep the UVs and bake procedural Base Color into embedded images when applicable. A directly connected Base Color image is sampled through the active UV layer and baked into quantized face colors for the native renderer. Other mapped surfaces can use material color. Check `import.json` for source and prepared mesh counts, object names, UV sets and materials, and `vehicle.json` for converter output. Use Blender to correct failed geometry, placement or pivot validation.

The cache key covers the GLB, role map, converter, calibration and Blender version. Repeated import checks the existing package and refreshes the local `current` link. Launch from the build container with `bash tools/modernized_local.sh play-remastered geometry imported`. Compare the same route with `breakwater` or original artwork. The GLB sources and independent Blender generator are in [the asset folder](../assets/modernized/breakwater) and [create_breakwater.py](../tools/create_breakwater.py). The original demonstration art and generator are available under [GPL-3.0](../COPYING). The same four-part conversion is reusable for independently authored models in other projects.

## Reproduce the render

Use the MOD-015 synthetic street atlas and RT64 texture capture described in the [MOD-015 guide](MOD-015-VERTICAL-SLICE.md). Build the preview target against the pinned and patched RT64 checkout and use a Geometry pack prepared from that capture.

```bash
cmake --build build-pc-rt64 --target btga_rt64_material_preview
build-pc-rt64/btga_rt64_material_preview "$ATLAS" - "$PACK" scene-slice
build-pc-rt64/btga_rt64_material_preview "$ATLAS" - "$PACK" scene-geometry \
  assets/modernized/breakwater-native assets/modernized/breakwater/freight-pod.hull
build-pc-rt64/btga_rt64_material_preview "$ATLAS" - "$PACK" scene-geometry-turn \
  assets/modernized/breakwater-native assets/modernized/breakwater/freight-pod.hull
```
