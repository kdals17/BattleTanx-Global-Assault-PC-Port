# MOD-015 vertical slice remaster

The **Slice** profile is the default for the owner launcher. It retains BattleTanx's original vehicles, environment geometry, controls, scripting and simulation. Its fresh settings target 2560 × 1440 at 60 Hz through RT64 interpolation, with 2× MSAA when supported. The first launch carries forward an existing MOD-014 material profile's settings, including its controls and display preferences.

## Prepare and play

Use the prepared `battletanx-build` Distrobox and the existing private ROM. Set KDE to 2560 × 1440 at 60 Hz or higher.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin feature/mod-015-vertical-slice-remaster
git switch feature/mod-015-vertical-slice-remaster 2>/dev/null ||
  git switch --track origin/feature/mod-015-vertical-slice-remaster

distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh prepare-remaster slice &&
  bash tools/modernized_local.sh play-remastered slice
'
```

Preparation uses earlier private captures and draw evidence. It starts with the deterministic material finish, and a prior MOD-014 pack or stock artwork can be used while gathering materials. The mission-one lighting is built into the runtime. If you need captures, press F8 during gameplay and play through the route. Afterward, run `bash tools/modernized_local.sh remaster-textures slice` from the build container. Build and preparation use the standard [native prerequisites](../port/pc/README.md).

For an A/B, use `play-remastered remastered` for MOD-014 or toggle **Mission one lighting and combat accents** in F10 while using the Slice pack. `play-remastered original`, `performance`, `conservative` and `ultra` remain selectable. The two existing campaign shading sliders control the legacy pass. The Slice checkbox switches active mission one to its new lighting. Other campaign missions continue to use the legacy pass.

For an optionally inferred pack use `BTGA_NEURAL=1` consistently for preparation, review and launch. `BTGA_REALESRGAN_ROOT` can select an existing verified install. The visible finish and lighting are available with the default deterministic workflow.

## Visual changes

- Roads have broad patches of resurfacing and exposed aggregate that survive mip filtering. Grass separates into dry and dense areas, and concrete curbs and slabs carry damp and chalky patches. Stains on brick, worn enamel on panels and props, and tread-face polish follow existing color and shape cues. The changes operate at a wider scale than MOD-014 grain, with original UVs, alpha and strong source edges retained.
- The mission one raster pass adds warmer lit faces, cooler shadow faces and blue-gray airlight farther down the street. It runs on perspective, depth-tested and depth-writing opaque draws during active single-player mission one. The gate observes the same guest campaign configuration lookup used to select the level. Scripted camera sequences, menus, screen-space draws and other mission configurations use the prior presentation.
- A narrower pass brightens the hot cores of qualified warm translucent, depth-tested effects. It keeps the source opacity, depth conditions and duration. Neutral smoke keeps its original presentation. The actual mission uses the existing effect assets.
- The Slice pack skips captured artwork with screen use and requires world evidence for automatically selected material finishes. Existing unsupported, missing, conflicting or animated sources use their normal fallback. RT64 replacement bindings are global, so a shared world texture can still receive the same finish in later missions.

## Physical validation

Start Campaign mission one and revisit the same street in both Slice and Remastered. Check road patches and curb definition while moving, tile seams at shallow angles, texture detail on facades and vehicles, readable enemy silhouettes at distance, the warm cores of impacts, and HUD and scripted transitions. Verify original steering, firing, collision and mission progression.

Once driving, press **F9 once** and continue playing through the automatic 60-second stop. Close normally. Share the printed `MOD-015-slice.*/benchmark.zip` and optionally `private-original-assets/MOD-015/reviews/slice/aggregate.json`. The bundle reports submitted frame rates, internal and output sizes, replacement counts and the percentage of visible samples with fresh mission-one state. Keep captures, detailed reports and the ROM locally.

Use `bash tools/modernized_local.sh remaster-stats slice` for preparation statistics and `bash tools/modernized_local.sh remaster-review slice` for the local preview. The texture cap is 384 pixels per side with a 128 MiB active pack cap. Verify GPU load and sustained 1440p pacing on the RX 7800 XT.

## Independent preview

The synthetic street uses independently authored swatches and geometry. It demonstrates the effects and the RT64 replacement path with a fixed camera, separate from the actual campaign's art and route.

```bash
python3 tools/demo_material_remaster.py /tmp/mod015-preview --packs-only --vertical-slice
cmake --build build-pc-rt64 --target btga_rt64_material_preview
build-pc-rt64/btga_rt64_material_preview \
  /tmp/mod015-preview/atlas.rgba /tmp/mod015-preview/capture -
python3 tools/demo_material_remaster.py /tmp/mod015-preview --packs-only --vertical-slice \
  --rt64-capture /tmp/mod015-preview/capture
build-pc-rt64/btga_rt64_material_preview /tmp/mod015-preview/atlas.rgba - \
  /tmp/mod015-preview/pack-material-remastered scene-old
build-pc-rt64/btga_rt64_material_preview /tmp/mod015-preview/atlas.rgba - \
  /tmp/mod015-preview/pack-vertical-slice scene-slice
```

Use `scene-gate-off` to check the exclusion gate and keep the pack fixed when comparing lighting alone.

[Enlarged MOD-014 and MOD-015 render comparison](media/mod-015-street-comparison.webp)

Software Vulkan rendered 120 successful 1280 × 720 presentations per scene. RT64 sampled nine textures from the ten-binding pack. The lighting-only run changed world pixels with the same pack, while the screen-space witness matched pixel for pixel. The gate-off capture matched the MOD-014-mode frame pixel for pixel. The stock-texture run exercised the built-in lighting without a replacement pack. The owner launcher prepared and validated nine automatic replacements from the independent capture. The ROM-free Release build, nine CTest checks and 47 focused Python tests passed. The native RT64 host also linked with synthetic guest stubs. Real mission texture coverage, gameplay and RX 7800 XT pacing need the private physical pass.
