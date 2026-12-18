# MOD-017 asset production and REVIVAL-001

## Prepare and play

Run this block from Bazzite after syncing `feature/mod-017-automated-asset-remaster` into the existing checkout. The host runs the Blender Flatpak. Distrobox runs preparation, the native build and the launcher.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh import-static-artwork &&
  distrobox enter battletanx-build -- bash tools/modernized_local.sh production
```

**Geometry** is the recommended profile. The production launcher stages its own registered texture pack, uses the Vertical Slice render preset and keeps the MOD-016 peripheral visibility corrections. It defaults to original vehicle geometry. Pass `breakwater` or `imported` to `production` or `play-production` to use the compatible existing vehicle packages. Earlier profiles remain available through `play-remastered`. Check 2560 × 1440, 60 Hz and peripheral visibility in F10 because existing settings can override those defaults.

Use `prepare-production` to refresh the catalog, repeat validation and stage bindings without building or launching. It consumes the existing private extraction and available F8 capture folders. If there is no Geometry pack, it stages an empty database and the game uses stock textures. If the extraction or a required source manifest is missing, preparation identifies the failing path. `BTGA_PRODUCTION_SOURCE_PACK` and `BTGA_PRODUCTION_SOURCE_MANIFEST` can point to a compatible, already prepared Geometry pack and matching transformation report. `BTGA_NEURAL=0` selects the deterministic source pack when it is available. Processing method and artist overrides travel with the existing source pack.

### Registry and diagnostics

The private output is `$BTGA_PRIVATE_ROOT/MOD-017`, where `BTGA_PRIVATE_ROOT` defaults to `$HOME/Projects/BattleTanx-Modernized/private-original-assets`.

- `catalog.json` contains inventory, file digests, duplicates, parse and extraction status, candidate runtime mappings and per-hash packaging decisions. Keep it private.
- `registry.json` defaults to `{"enabled":true,"disable_hashes":[],"disable_groups":[]}`. Edit it and run `prepare-production` to apply changes. Use category values from the catalog for `disable_groups`. Setting `enabled` to `false` stages an empty texture database. Restore the setting and prepare again to reuse validated assets.
- `pack/rt64.json` is the active binding list. The launcher points RT64 to that directory. DDS files are content-addressed. A completed DDS remains available after interruption or a registry change. Updating the database uses an atomic rename. Close the game and relaunch after preparing.
- `aggregate.json` contains counts, processing methods, fallback reasons, timing and a texture payload estimate. It excludes paths, hashes, raw captures and images.
- Press F9 while driving Campaign mission one and continue through the automatic 60-second stop. Close normally and share the printed `diagnostics/MOD-017-geometry.*/benchmark.zip`. F8 toggles local TMEM capture. Rerun preparation after capturing additional scenes to refresh the mapping catalog.

Preparation checks the source manifest and database digest, corroborates captures where available, validates dimensions, RGBA8 DX10 DDS data and the complete mip chain, checks opacity for originally opaque art, and caps active pixel payloads at 128 MiB. Invalid, disabled and over-budget bindings fall back to original artwork. This stage preserves existing texture alpha, UV and sampler decisions. Visual seam inspection and material reassignment remain in the owner’s review workflow.

## Inventory and runtime identity

The supported ROM verification covered all 8,388,608 bytes in 584 regions, including 271 individually re-encoded LZARI streams. The private extraction contained 10,576 files and 131,365,955 bytes, including 8,412 BIN, 1,751 PNG, 307 ADPCM, 105 JSON and one OBJ. The audit found 2,091 duplicate file instances after the first byte-identical copy.

| Family | Observed |
| --- | --- |
| Worlds, model descriptors and placements | 75 worlds, 4,635 descriptors, 43,939 placements |
| World texture usages | 1,347 exact, 3 short payloads, 1 missing texture-state commands |
| Decoded images and palette uses | 1,556 world texture frames, 195 image-table PNGs, 317 palette-use records |
| Geometry | 4,637 exact chunks and 1 vertex-command overlap |
| Display list inventory | 5,783 chunks |
| Vehicles | 15 exported types |
| Scripts and audio | 17 script files, 26 LibMus files, 307 encoded ADPCM waves |

Recognized records overlap across container, source, decoded and placement categories. The catalog does not give unknown records a building, terrain, HUD or effects classification. Static world offsets link parts to texture usage records. Placement-to-live-draw identity, retail vehicle LOD binding and unsupported or unresolved render classes require more evidence.

The catalog compared all 293 saved RT64 v5 hashes. It found 285 decodable hashes, 54 unique exact extracted-image associations, 50 exact associations with multiple possible sources, 181 unmatched and eight unsupported. RGBA5551 near matches are reported as candidates. A duplicate image can legitimately appear under different RT64 bindings. RT64 v5 uses the loaded TMEM bytes, row layout, used TLUT entries and draw dimensions, format and bit size. An extracted PNG lacks the full state needed to compute that hash. A capture-free route would replay supported texture and state display-list commands into TMEM and cross-check the result against saved captures before enabling bindings.

The staging run packaged 45 existing Geometry DDS replacements, including 23 hybrid and 22 conventional, with 248 stock fallbacks and 4,281,716 estimated texture payload bytes. All 45 agreed with saved runtime source pixels. Repeating staging reused all 45 DDS files. No new commercial artwork was generated. These are packaging totals. Runtime consumption is measured separately by the benchmark.

## Shared static GLB import

Use the shared `asset-pipeline` to produce a self-contained, uncompressed, independently authored GLB. The BattleTanx adapter reuses the lab’s container inspection, scene validation, static import and decimation modules. The lab owns general artwork preparation and profile budgets. This adapter owns the native conversion and its constraints. The default demonstrates the existing optimized `low-spec-gameplay` crate from TRIPO-006. Set `BTGA_SHARED_ASSET_LAB` for a different lab checkout.

```bash
bash tools/modernized_local.sh import-static-artwork /absolute/path/prop.glb 128 --yaw 0
```

The extent is the longest axis in native units. The adapter converts Blender axes to native +Y up and +Z forward for models prepared facing Blender −Y, rotates about native +Y, uniformly scales, and places the horizontal bounds center at the origin with the base at Y=0. It writes a cached `BTGA-MESH 2` render package and an import report. Native staging is limited to 256 unique position/color vertices, 384 triangles, 32 batches of 32 vertices and 16 KiB. The default 96-triangle simplification is intended to leave space for UV seams and color splits. Change `--triangles` for a different budget within the same renderer limits. Keep licensing and provenance for authored source art with the source GLB.

REVIVAL-001 converted the existing 998-triangle, 512 px crate LOD into 95 triangles and 204 vertices, using seven batches and an estimated 4,544 staging bytes. The retail executable’s `--validate-hull` accepted the package. Base Color is sampled at source UV corners into opaque native vertex colors. Full-resolution texture sampling would require native UV coordinates, texture loads or scoped RT64 binding, and material-state restoration. Normal maps, roughness, metallic and PBR remain unavailable in this native route. TRIPO-007’s existing EGL measurements cover its isolated textured renderer.

Retail crate placement and collision verification remain open. The static prop renderer already carries placement, orientation and original LOD selection into its draw path. The next step is to identify one mission-one instance with a stable placement and descriptor match, then scope substitution to its geometry submission. Validate with the same camera, path and 1440p settings for stock and replacement runs. Check edge visibility, grounding, material appearance, depth, collision, objectives and shutdown, and compare F9 benchmark summaries.

## Verification

The existing native executable completed a five-second private ROM boot with 300 VI events and 149 display lists. Interactive launch failed to acquire an SDL video device. That session could not verify retail registration, consumption, before-and-after screenshots or performance. The prior MOD-016 owner benchmark measured 59.89 FPS average and consumed 40 textures. Its two gaps above 20 ms, including the 81.66 ms worst gap, occurred during intervals flagged inactive. The trace lacks recording software event timestamps. RUNTIME-001 stays separately tracked.

The [independent review](https://github.com/kdals17/BattleTanx-Global-Assault-PC-Port/pull/1#issuecomment-7849551228) identified a separate, uncontrolled owner MOD-017 capture with the same binary as MOD-016. The 1% low fell, active-play gaps increased and system-wide CPU was much higher. Concurrent work was not ruled out. Raw figures remain private. Lookup counts cannot establish the cause. Follow the [controlled protocol](BT-MOD-018.md#performance-protocol) for two complete qualifying 60-second samples and a same-binary pack comparison if the decline persists.
