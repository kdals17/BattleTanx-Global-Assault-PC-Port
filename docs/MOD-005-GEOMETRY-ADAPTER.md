# MOD-005 native hull replacement

The opt-in adapter substitutes the independently authored Scout Wedge for the opaque healthy M1A1 hull. The owner verified the MOD-004 capture hook in the first campaign mission and observed M1A1 slots 0 through 3 at LOD 2. MOD-005 uses slot 1, which occurs only in the healthy M1A1 part list in the pinned vehicle definitions. The actual replacement image still requires a local run with the ROM-generated executable.

## Draw path

The common-world loader constructs each part as A (material display list), B (texture display list), and C (geometry display list). It relocates vertex-load addresses in the geometry pool. The capture's FB prefix is an environment color command. The full draw also needs the material and texture lists, the queued object matrix, and the geometry list. See `800BA6C0_world_loader.c`, `800AE184_model_lod_draw.c`, `8007B0E4.c`, and `8007B65C_render_submit.c`.

The N64Recomp hooks scope substitution to the translated tank renderer at `func_80092C38` and resolve slot 1 through the live table at `func_800AE184` on every eligible call. The owner capture addresses were session values and are absent from the adapter. The adapter asks the game's graphics allocator for a temporary descriptor in the current graphics bank. It keeps the LOD mode, uses the first reference's A and B for each LOD, and supplies one original F3DEX2 geometry list for C. The original routine chooses LOD per view and supplies its object transform, environment color and draw queue arguments. The temporary descriptor leaves the gameplay and persistent model data untouched. The marker is recognized at `func_8007ACF8` when the game appends the display-list call, including when the game wraps it in the original prefix. RT64 reads the resulting game display list through the normal graphics task.

Replacement is inactive unless `BTGA_REPLACEMENT_HULL` names an asset. Missing or invalid files log one fallback message. Incompatible draw flags, view mask, palette, prefix count, override or deformation, unsupported LOD layout, and the graphics allocator returning no usable space all keep the original draw path. A compatible model uses the same wedge mesh across available LODs. Original turret, barrel, tracks, damage-state geometry and effects keep their normal draw paths. The first reference's original material applies to the wedge, so appearance and UV sampling can differ from the Scout-01 GLB.

## Native asset and Scout-01

The `.hull` text format contains `MOD005-HULL 1`, the vertex and triangle counts, three signed integer coordinates per vertex, then zero-based triangle triples. Whitespace separates tokens. The file limit is 8192 bytes, with 3–32 vertices, 1–60 triangles, coordinates from −4096 to 4096, no degenerate faces and no trailing tokens. The game builds the display list from the data. The file carries no addresses, instructions, material definitions or pivot overrides.

Scout Wedge is original proof-of-concept artwork authored directly in native units around the hull's local origin. Local Y is height and X/Z span the hull footprint. Wedge dimensions and fit are provisional until viewed in-game. The adapter supplies planar X/Z texture coordinates and a uniform upward normal for the inherited material. The full Scout-01 contract remains the independent GLB plus its version 1 manifest. Its Blender authoring space is right-handed with +Z up and −Y forward, with a separate turret pivot. A full conversion needs calibrated scale, forward-axis mapping, scoped native slot bindings, per-component origins and material handling. The wedge requires no conversion of the full Scout-01 model. Its source text is editable, while `tools/create_demo_tank.py` remains the reproducible browser GLB route for Scout-01.

## Local run

From the established checkout on Bazzite:

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin
git switch --track origin/feature/mod-005-native-geometry-adapter
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build
'
bash tools/modernized_local.sh validate-replacement
bash tools/modernized_local.sh validate-hull
env -u BTGA_REPLACEMENT_HULL bash tools/modernized_local.sh play
bash tools/modernized_local.sh play-replacement
```

`build` regenerates the translated code when the hook configuration changes, using the existing verified ROM setup. Run the same opening campaign scene in both launches. Compare the hull silhouette from two angles, then drive, turn the turret, fire, take damage, and check that nearby models and rendering remain correct. Keep a screenshot or short local recording and check the first twelve `BTGA_HULL submitted slot=1` lines in `diagnostics/M1A1-replacement.log`. A submission line confirms a display-list call was appended. Visual confirmation requires inspecting the running game. Exercise file fallback with:

```bash
bash tools/modernized_local.sh play-replacement /nonexistent/mod005.hull
```

Expect the original hull and one invalid/missing fallback message. This command overwrites the previous replacement log, so copy any successful log you want to keep first.

Capture uses graphics-pool resets as render generations instead of the gameplay word that stayed at zero. It defaults to a sample every 30 generations, up to 8 records per generation, 128 total records and a 1200-generation window. An optional delay starts from the first slot-matching draw. Capture still reports the original input to the model function, including its LOD and matrix, and labels captured commands as the prefix. The separate submission log records replacement calls.

```bash
BTGA_MODEL_CAPTURE_DELAY=300 BTGA_MODEL_CAPTURE_INTERVAL=30 \
  bash tools/modernized_local.sh capture-model M1A1
bash tools/modernized_local.sh analyze-model M1A1
```

This yields `M1A1-capture.jsonl` and `M1A1-capture-summary.json` in the diagnostics directory. Adjust delay to skip early draws if needed. Compare sampled frame and LOD counts and matrices with the MOD-004 observations. A particular run can only report LODs and transforms encountered in its sampling window.

## BrowserTanx archive

```bash
bash tools/modernized_local.sh archive
```

The archive receives the independent Scout-01 GLB, preview, manifest, Scout Wedge source, Scout-01 generation script and native integration notes. Commercial resources and their derivatives stay under the private-original-assets directory. Physical confirmation of the in-game replacement remains the milestone gate. After that check, calibrate the Scout-01 hull against the local reference, then extend the adapter to the turret and tracks without changing their live transforms.
