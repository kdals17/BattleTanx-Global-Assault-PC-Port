# MOD-014 material remaster

## Prepare and compare on Bazzite

Use the prepared Ubuntu 24.04 Distrobox, local ROM and installed controller database from MOD-013. Configure KDE for 2560 × 1440 at 60 Hz or higher. Keep the same profile and backend environment for preparation, review and launch so they select the same pack.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin feature/mod-014-material-remaster
git switch feature/mod-014-material-remaster 2>/dev/null ||
  git switch --track origin/feature/mod-014-material-remaster
git rev-parse HEAD

export BTGA_REALESRGAN_ROOT="$HOME/.local/share/btga-realesrgan/20220424"
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh prepare-remaster remastered
'
bash tools/modernized_local.sh remaster-stats remastered
bash tools/modernized_local.sh remaster-review remastered
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh play-remastered remastered
'
```

Preparation builds the native target with the local guest output, discovers F8 captures and usage logs from MOD-011 through MOD-014, builds the selected pack and validates its hashes, checksums and mip chains. The helper detects the pinned Real-ESRGAN install at the path above or accepts the environment override. Use `BTGA_NEURAL=0` for a separate deterministic pack and set it on all three commands. Pillow is needed in the build container. The host review opens the local HTML with `xdg-open` and only needs Python's standard library for the statistics. Run `bash tools/modernized_local.sh sync` for later fast-forward updates. [Native setup](../port/pc/README.md)

| Profile | Default presentation | Artwork |
| --- | --- | --- |
| Original | Original aspect, scale, filtering and cadence | Stock. No pack |
| Performance | 720p target, 60 Hz, no MSAA or campaign shading | Optional MOD-012/013 Balanced-style 2× pack |
| Conservative | MOD-013 Enhanced presentation and settings | MOD-013 eligibility and detail. Reuses the older Enhanced pack when available |
| Remastered | 1440p target, 60 Hz, 2× MSAA. Haze 0.68, surface contrast 0.80 | Up to 4×, long side up to 384 px, moderate material detail, optional RGB inference |
| Ultra | Same resolution and cadence targets. Haze 0.85, surface contrast 0.95 | Up to 6×, long side up to 512 px, stronger detail and neural residual, with eligible cutouts |

Use `play-remastered original`, `play-remastered conservative` and `play-remastered ultra` with the same helper for comparison. Launch alias `enhanced` selects Conservative. F10 independently persists the new presets. Remastered and Ultra use original vehicle models and environment geometry. The shader still applies the existing depth haze and derivative-based surface contrast to qualifying opaque campaign geometry. The new presets tune the balance of surface contrast, distance haze and tone. The renderer retains original fog inputs, shadow draws, effects and guest simulation.

The recommended `remastered-ai` pack and review live under `private-original-assets/MOD-014/packs/remastered-ai` and `private-original-assets/MOD-014/reviews/remastered-ai`. The review lists treatments, recipe descriptions, large ranked before-and-after previews, fallbacks and the exact report path. `remaster-stats` checks the report against the active pack database. `aggregate.json` includes totals and generated vocabulary only. Use it to share coverage and performance of the preparation workflow. A custom `BTGA_TEXTURE_PACK` directory can be reviewed by setting `BTGA_REMASTER_MANIFEST` to its corresponding `transformations.json`.

## Collect usage and run the physical benchmark

The launcher writes private usage snapshots every ten seconds and at renderer exit. The new format adds alpha-tested and decal draws, and the preparation tool merges both versions. F8 starts and stops a bounded capture of source TMEM and tile metadata during ordinary gameplay. An optional `BTGA_CAPTURE_ON_START=1` starts capture early in a dedicated gathering session. Play later missions to reach new materials and regenerate the same profile. A repeated preparation validates and reuses matching DDS files. Earlier packs stay in their original version directories.

For the performance pass, enter Campaign mission one. Press F9 once after gaining control and drive, turn and fire through the automatic 60-second stop. Visually check ground seams at oblique angles, facade detail, vehicle markings, nearby and far contrast, fonts, HUD, transparent edges and scripted sequences. Note any texture that appears different in the HUD when reviewing the shared-texture route. Close the game and share the printed `diagnostics/MOD-014-remastered.*/benchmark.zip` and optionally the preparation `aggregate.json`. These carry the resolution, presentation and gameplay cadence, replacement consumption, texture counts and other aggregate performance metrics. Keep raw logs, captures, local review HTML and replacement packs private.

Verify roughly 60 successful presentations/s from roughly 30 game updates/s at 2560 × 1440 internal and output, with frame-time lows near MOD-013, working gameplay and zero widened-world capacity violations. The owner's MOD-013 reference was 59.98 FPS, 58.98 FPS 1% low, 19.42% GPU utilization and 2× MSAA during an interrupted 57.54-second run. A complete sustained test, later missions and an owner comparison of world and mixed-use art remain required. RUNTIME-001 is tracked separately.

## Treatment policies

| Input and evidence | Default route |
| --- | --- |
| Opaque direct RGBA in solid campaign draws, including other blended use | Treat pixel opacity separately. Qualify from corroborating draws, sampler or static extraction and retain source chroma |
| Low-palette opaque tiles | Static signs get conventional upscale. Larger, varied direct RGBA can qualify with strong opaque world evidence |
| Mixed-use opaque tiles | Globally bound RT64 hash. Conservative 2× RGB upscale only with tiled axes, at least 128 opaque world references, at least half opaque world references and no more than 0.5% screen references. Neural and material noise stay off |
| Binary alpha | Depth-writing alpha-test evidence admits cutouts. Nearest base mask, RGB edge extension and coverage-aware mips preserve cutout silhouettes |
| Continuous alpha and decals | Standard soft alpha sampling with independently filtered RGB. Automatic treatment requires a static extraction match and predominant depth-tested decal usage. Ambiguous effects remain stock unless reviewed |
| Repeat, clamp and mirror | Per-axis image extension and material field sampling follow the recorded sampler. Unknown or conflicting sampler axes use clamping |
| Animated, palette variants, hash conflicts and unsupported layouts | Stock fallback. Exact/quantized provenance and shared palette-index families guard known variants |
| Font, HUD, strips and unknown context | Stock unless evidence qualifies for the rare shared route or a private override is reviewed |

The owner's reported 32 × 64 shared source with 10,380 opaque world, 3,607 other world and 28 screen references meets the numerical gates. Direct RGBA encoding and other safeguards still need to be confirmed by the private preparation run. RT64's database applies a replacement everywhere the hash occurs. The current route keeps its global change small.

Recipes add bounded luminance detail to the material's reference colors. Asphalt gets angular aggregate, grass gets elongated vegetation variation, and concrete gets pores and weathering. Painted metal and vehicle panels preserve rivets, markings and panel boundaries while adding grain. Running gear adds directional steel or rubber grain inside source tread shapes. Facades and industrial recipes preserve original window, door, panel and grille edges. Automatic recipe selection uses sampler, source colors and extraction provenance. A confirmed vehicle or track identity can be assigned via a private `texture-overrides.json` entry such as `"0123456789abcdef": "material:vehicle"`. The hash shown here is illustrative. Other recipe names are `asphalt`, `grass`, `concrete`, `painted-metal`, `running-gear`, `facade`, `industrial` and `neutral`. Supported treatment overrides include `skip`, `conservative`, `detail`, `alpha`, `mask` and `soft-mask`.

Real-ESRGAN NCNN Vulkan is optional and locally verified before use. Moderately stronger high-frequency neural luminance residuals can treat clamped, mirrored and other world materials when corroborated. Ultra also permits RGB-only inference on eligible binary cutouts. Alpha never comes from neural output. Review reports distinguish execution, cached neural DDS, conventional processing, procedural detail, neural processing, hybrid detail and stock fallback. Set `BTGA_DETAIL_STRENGTH` or `BTGA_NEURAL_STRENGTH` to a multiplier in 0–1.5 before preparing. A missing or failed backend uses the deterministic path.

## Texture memory and reusable toolkit

Active preload budgets are 48 MiB Performance, 128 MiB Remastered and 192 MiB Ultra or legacy Enhanced. The pack report gives the actual encoded DDS size and the mip pixel payload as an estimate of texture data. Driver allocations, alignment, source textures and other graphics memory are additional. The runtime benchmark reports registered, resident and sampled replacement counts. Prepare and compare with the same settings on the RX 7800 XT to measure presentation and material differences. MOD-014 adds a few predicates to the optional usage tracker and keeps MOD-013's existing shader arithmetic.

The general sampling, color bleed, mip coverage and detail routines are usable with independently decoded RGBA images and verified sampler modes. The decoder and mapping layer translates RT64 captures to stable v5 identities for pinned RT64. The game-specific campaign gate and private paths live in the native bridge and owner launcher. Generate the independent example with the following command.

```bash
python3 tools/demo_material_remaster.py /tmp/mod014-example \
  --neural-directory "$HOME/.local/share/btga-realesrgan/20220424"
```

The example generates the source atlas, the comparison image, synthetic capture records, validated DDS packs and aggregate reports. Omit the backend option to run the deterministic path. It exercises the same pack path as the owner's private data. The gallery uses 220-pixel swatches and includes a deterministic MOD-013 comparison route, stronger neural RGB, material reconstruction, hybrid detail and Ultra. The example fixtures are independently authored. [Toolkit index](MODERNIZATION-TOOLKIT.md)

## Cloud verification

[Enlarged material, neural and hybrid comparison](media/mod-014-comparison.webp) · [Software Vulkan render comparisons](media/mod-014-rt64.webp)

The Vulkan preview captured ten independently authored source tiles and used their RT64 v5 hashes to load the generated replacement database. It drew the same source art through the stock path, an explicitly selected MOD-013 reconstruction example, deterministic Remastered, Remastered with AI and Ultra. RT64 sampled 8 of 8 bindings for the MOD-013 example and 10 of 10 for each of the three new replacement packs. The Remastered hybrid preview made 120 successful submissions at 960 × 720 while alternating two guest framebuffers. The rendered asphalt, grass, metal, concrete, and building swatches showed visible detail gains while retaining their low-frequency colors and outlines. The alpha-tested fence and softly blended decal retained their silhouettes. The fixed swatches exercise texture loading and output. The campaign benchmark measures physical gameplay pacing.

The automatic synthetic preparation, using legacy and new usage formats through the owner helper, selected 9 of 10 sources and retained the ambiguous soft decal. The fixture that explicitly reviewed that decal and assigned all material names processed all ten. Remastered used 809,744 bytes and ran eight verified Real-ESRGAN inferences in 27.14 seconds total on software Vulkan. Its pack generation took 27.30 seconds. Ultra used 1,792,724 bytes and ran nine inferences, including one cutout. The next preparation reused all ten DDS files in each profile, including the eight and nine neural DDS files respectively. These sample counts come from the synthetic corpus.

The ROM-free Release build and 9 CTest checks passed. A separate full native build linked the runtime and RT64 using independently authored empty guest entry stubs. It verified host linkage and leaves retail execution for the owner. Focused Python coverage includes policy, alpha, packs and mips, render settings and reporting. The repository-wide Python run reproduced the starting workspace's decompilation and missing-asset failures.

To repeat the render preview from a configured native build on Linux, generate the atlas and capture real RT64 hashes first.

```bash
python3 tools/demo_material_remaster.py /tmp/mod014-example --packs-only
cmake --build build-pc-rt64 --target btga_rt64_material_preview
build-pc-rt64/btga_rt64_material_preview \
  /tmp/mod014-example/atlas.rgba /tmp/mod014-example/rt64-capture -
python3 tools/demo_material_remaster.py /tmp/mod014-example \
  --rt64-capture /tmp/mod014-example/rt64-capture --packs-only
build-pc-rt64/btga_rt64_material_preview \
  /tmp/mod014-example/atlas.rgba - /tmp/mod014-example/pack-material-remastered
```

Each preview opens a Vulkan window and prints resident DDS, sampled hashes and successful presentations. Add the backend option to the second preparation command for a hybrid pack. Use `pack-conservative-example` for the explicitly reviewed MOD-013 reproduction and `pack-ultra` for Ultra.
