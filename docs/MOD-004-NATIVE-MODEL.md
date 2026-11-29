# MOD-004 native model capture and replacement boundary

## Current result

This branch implements **actual translated-runtime instrumentation** at `func_800AE184`, the tank model draw entry. It is opt-in and inactive unless `BTGA_MODEL_CAPTURE_PATH` is set. The capture writer and RDRAM decoder passed ROM-free tests. The hook still needs regeneration and a native build with the owner's verified ROM, followed by physical gameplay validation. No replacement geometry is displayed by this branch. There is no `play-replacement` command because a functioning native adapter has not been established.

## Rendering architecture

`src/code/unknown/8009299C.c` chooses healthy or damaged tank parts from `D_80122E28`, obtains each model through `D_803A53A0[part.tex]`, and supplies hull, turret, barrel, or track transforms to `func_800AE184`. The latter chooses one of up to four LODs per view using positions in `D_80219498`. Each selected part passes its key, sort state, display-list pointer, and object matrix to `func_8007B1F0`. That routine queues the draw and converts the matrix. Later the renderer submits emulated display lists to RT64 through `Context::send_dl` in `port/pc/recomp/rt64_context.cpp`. The RT64 callback sees a frame task, not the tank identity needed for safe substitution.

The shortest plausible native adapter is a **translated-function hook at the tank model draw boundary**, with renderer-compatible geometry submitted through the existing draw queue. The current hook observes the model before modifying anything. A later adapter could substitute a validated per-part display list or a verified RT64 geometry command at this boundary, keeping the original call on failure. Direct RT64 frame-task replacement loses tank and component identity. Recompiling the recovered C files alone does not change the translated game executable; `port/pc/recomp/btga.toml` supplies the actual N64Recomp hook. ROM patching would couple the feature to commercial data and complicate fallback. No geometry submission route has yet been verified against a live capture, so no substitution is attempted.

## Capture data

`BTGA_MODEL_CAPTURE_PATH` enables JSONL output. `BTGA_MODEL_CAPTURE_MAX_RECORDS` defaults to 128 and clamps to 256. `BTGA_MODEL_CAPTURE_FRAMES` defaults to 300 after the first accepted draw and clamps to 1800. `BTGA_MODEL_CAPTURE_SLOTS` is an optional comma-separated model-slot filter. The helper derives it from the local M1A1 diagnostic so menu draws do not consume the limit. The writer emits one header and at most the configured number of draw records. It flushes records as they arrive, so the file remains readable after an interrupted game session. The default path is unset and does no file I/O.

Each draw records the emulated model address, matching `D_803A53A0` slot or an unresolved marker, view index, LOD computed from the same distance thresholds used in `func_800AE184`, selected LOD part count and list address, first part's three raw pointers, the object matrix, display command pointer and first two command words, command count, override pointer, and render arguments. The decoder bounds-checks guest pointers. The capture does not yet identify which individual game tank instance owns every draw. The raw part pointers are evidence for correlating display-list geometry, not proof that any one pointer is a vertex address. `tools/analyze_model_capture.py` validates limits and correlates captured slots with `replacement-diagnostic.json`.

The static M1A1 diagnostic reports 27 healthy LOD 0 references. The owner reported 84 total M1A1 meshes across variants. Those counts have not been reproduced in the cloud because the private extraction is unavailable. The capture should reveal whether the predicted slots and transforms match live gameplay. If it is empty, first confirm a regenerated binary and a visible M1A1, then inspect the JSONL header and configured slot list. If records are malformed or slot matches fail, stop before attempting replacement and share the compact JSONL and summary.

## Replacement asset contract version 1

The current independently authored package is `assets/demo/scout-01.glb` plus `scout-01.json`. The manifest declares a stable `model_id`, `contract_version`, GLB format, independent authorship, right-handed Blender coordinates with +Z up and -Y forward, source scale, turret pivot, component names and hierarchy, health states, LODs, material features, and `original_on_error` fallback. Required nodes are `hull`, `turret`, `barrel`, `left_track`, and `right_track`. Other named nodes are permitted. A valid package has finite numeric pivot and scale, a GLB 2.0 JSON chunk with mesh primitives, and matching named nodes. The preflight selects `original_fallback` on invalid data.

Scout-01 uses a provisional 100 game units per Blender unit. That number is a test-scale choice, not a verified fit for M1A1. The N64 world-axis mapping, target slot selection, component transform transfer, turret pivot alignment, tank damage presentation, alternate LODs, transparency, and N64 material conversion still need physical validation. The demo supplies one healthy state and LOD 0 with base-color materials. A future adapter must keep the original model whenever an unsupported state, LOD, component, or material is encountered. Gameplay definitions, movement, collision, and simulation timing remain unchanged.

## Owner commands

Run the build in the already working Ubuntu Distrobox, from the repository checkout. `build` reruns N64Recomp preparation when `btga.toml` changed, so the new hook reaches the generated runtime. The local verified ROM and existing N64Recomp dependencies must already be in their established paths.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
bash tools/modernized_local.sh build
bash tools/modernized_local.sh validate-replacement
bash tools/modernized_local.sh capture-model M1A1
```

Drive an M1A1 into a visible gameplay scene, rotate the turret, move, and allow a few seconds of model draws. Then exit the game and analyze:

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
bash tools/modernized_local.sh analyze-model M1A1
```

Expected local files are `~/Projects/BattleTanx-Modernized/diagnostics/M1A1-capture.jsonl`, `M1A1-capture-summary.json`, and `replacement-preflight.json`. The capture contains addresses and matrices, not retail geometry bytes. Review matched and missing slots, LOD counts, per-part pointers, matrix translations during movement, turret matrices during rotation, and the first display command words. Confirm the game still plays normally with capture disabled. Physical proof of native visual replacement remains blocked until this evidence supports a safe geometry submission and fallback path.

## Blender fixes and BrowserTanx transfer

`tools/modernized_local.sh` now passes absolute Python script paths to Flatpak Blender. The inspection script scales its area light with model size, adds world illumination, and rejects previews whose sampled luminance is nearly black or flat. It retains raw source coordinates in OBJ and GLB data. The owner should compare the textured PNG with Blender's interactive material view and inspect any remaining dark surfaces separately.

Transfer `assets/demo/scout-01.glb`, its manifest and PNG, `tools/create_demo_tank.py`, the replacement preflight, and this contract to BrowserTanx's reference archive. `bash tools/modernized_local.sh archive` copies only eligible independent artwork, source tooling, and documentation. Keep all ROM-derived models, textures, GLBs, BLEND files, and extracted manifests under `private-original-assets`. The formal BrowserTanx artwork return point remains a physically verified in-game replacement.
