# Reusing the native modernization toolkit

Start with a legal, local copy of the title and document the exact region, revision and source provenance. Keep original assets, decompiled output obtained from the user's source data, and all derivative packs in a private directory outside publication. Use independently authored fixtures for automated tests and shared previews.

| Phase | Reusable approach in this repository | What the new port supplies |
| --- | --- | --- |
| Evaluate a native port | ROM-free build and CTest, headless runtime smoke, controller enumeration/mapping and hardware validation | Build pin, asset validation, guest boot and input bindings |
| Inspect renderer and presentation | RT64 renderer capability mapping, selectable resolutions, MSAA and interpolation configuration, accurate present telemetry | Device capabilities, source cadence, viewport semantics and presentation events |
| Extract and identify textures | Private extractor and Runtime RT64 v5 tile/TMEM capture, decoded image matching and draw-reference counts | Legal source, asset table, pixel/byte layout, sampler and stable runtime IDs |
| Classify and reconstruct | Conservative provenance, format, sampler, repetition, alpha, usage and variant gates. Generic Pillow reconstruction and optional pinned x4plus Vulkan backend | Rules for UI, effects, transient framebuffers, material classes, animation and any title-specific overrides |
| Package and review | Checksummed RGBA8 DDS, mip chain validation, deduplication, recipe cache, ranked local review and original fallback | Pack manifest format, binding hook and GPU residency limits |
| Improve world rendering | Scope changes before presentation by projection, depth behavior and gameplay draw evidence. Verify reset, bypass and output using synthetic draws | Depth units, coordinate conventions, culling math, fog palette and effect-safe draw boundaries |
| Integrate original replacement art | Blender generators, GLB handoff, native mesh conversion and bounds checks, component pivots and isolated demonstration launch | Model slot, coordinates, handedness, transform chain, gameplay/render separation and texture UV conventions |
| Validate a release | Separate output interpolation from simulation cadence. Track successful presents, frame times, texture uptake, capacity, input, save/load and shutdown | Physical target devices, representative routes, visible comparisons, acceptance thresholds and regressions |

## Entry points and fixtures

- `tools/texture_reconstruction.py` is renderer independent. It combines a reference image with edge-aware luminance detail and can run a verified offline NCNN Vulkan backend. The caller owns sampler padding, limits, content protection and cache identity.
- `tools/remaster_textures.py` handles RT64 capture discovery, reporting, packaging and cache orchestration. `tools/modern_textures.py` decodes RT64 v5 capture sidecars and uses the N64 formats in `tools/n64_texture.py`. `tools/extract_resources.py` is a title-specific extractor. Use the target renderer's native hashes for bindings.
- `port/pc/recomp/patches/rt64-advanced-visuals.patch` shows the integration from a draw classifier in RT64 HLE to shared workload configuration and raster push constants. `port/pc/src/campaign_presentation.cpp` is BattleTanx-specific. Keep CPU gameplay or AI predicates out of presentation widening.
- `tools/modern_benchmark.py` produces allowlisted summaries from presentation CSV and local hardware samples. The portable fields are output dimensions, submit result, timestamps, refresh and residency. Campaign and guest clock fields require per-title hooks.
- `tools/create_demo_tank.py`, `tools/create_scout_v2.py` and `tools/create_cinder.py` generate independent models. The conversion scripts keep the portable GLBs separate from native geometry and materials. [Vehicle and Blender pipeline](MOD-002-MODEL-PIPELINE.md)
- `tests/test_remaster_textures.py` constructs synthetic TMEM tiles, alpha, palette variants and captures. `tests/test_modernized_alpha.py` exercises synthetic benchmark windows. Use these tests for a ROM-free example.

```bash
PYTHONPATH=tests python3 -m unittest -v test_remaster_textures test_modernized_alpha
cmake -S port/pc -B build-pc -DCMAKE_BUILD_TYPE=Release
cmake --build build-pc --parallel 4
ctest --test-dir build-pc --output-on-failure
python3 tools/check_repository.py
```

## BrowserTanx transfer

Run `bash tools/modernized_local.sh archive-remaster` from the published checkout. It copies only the tracked, approved paths to `~/Projects/BattleTanx-Modernized/browsertanx-reference/12-technical-research/MOD-013` by default. It preserves previous archives.

The archive contains Scout-01 V1 and V2, Cinder, portable GLBs and previews, component meshes and definitions, independent asphalt, concrete, facade and painted steel masters, generators, conversion and texture code, selected renderer patches, this toolkit, the owner workflow and handoff. Independent assets and project code ship with the repository's GPL-3.0 terms. The patches target RT64 and carry the applicable upstream terms where used. Real-ESRGAN binaries and weights stay local to the optional install. Original commercial artwork, exact captures and the owner's processed packs stay private. Use the portable artwork with its provenance and license intact. BrowserTanx itself is maintained independently.


## Material reconstruction and review

The MOD-014 pipeline takes decoded RGBA and per-axis repeat, clamp or mirror metadata. The material module generates deterministic detail at several scales, preserves reference chroma and reduces the new contrast around existing edges. The same application path can take a verified local neural RGB signal. Cutouts use a separate base mask and coverage-aware mips. Soft alpha and RGB bleed handling also work without a renderer. How textures are identified and how draw evidence is collected still depends on each game's runtime.

- Decode and identity mapping live in `tools/modern_textures.py` and the capture reader in `tools/remaster_textures.py`.
- Policy, deduplication, DDS mip generation and validation live in `tools/remaster_textures.py`.
- Reusable RGB edge extension, sampling and procedural detail live in `tools/material_detail.py`. The local inference adapter and bounded luminance residual live in `tools/texture_reconstruction.py`.
- Verification starts with the independent materials in `tools/demo_material_remaster.py`, the pack and alpha tests in `tests/test_material_remaster.py`, and the private statistics in `tools/texture_review.py`.
- Keep source images, derivatives and per-texture usage and identity data on the owner's machine. Use the generated aggregate and native benchmark bundle for cross-machine comparisons. [MOD-014 guide](MOD-014-MATERIAL-REMASTER.md)
