# MOD-011 playable modernization alpha

The native port starts with 16:9 presentation, a sharper raster image, a warm-highlight/cool-shadow color grade and the Cinder vehicle in the healthy M1A1 render slots. The first campaign mission is the validation route. The same program can run the original presentation, and the campaign still starts through the game's menu.

## Owner workflow on Bazzite

Select 2560 × 1440 in KDE display settings and use a mode of at least 60 Hz. Borderless uses the desktop mode of its current display. The commands use the existing Ubuntu Distrobox and previously prepared native checkout.

```bash
cd ~/Projects/BattleTanx-Modernized/evaluation/ghostship
git fetch origin feature/mod-011-modernized-playable-alpha
git switch --track origin/feature/mod-011-modernized-playable-alpha
distrobox enter battletanx-build -- bash -lc 'cd ~/Projects/BattleTanx-Modernized/evaluation/ghostship && bash tools/modernized_local.sh build && bash tools/modernized_local.sh play-modern'
```

For subsequent updates use `bash tools/modernized_local.sh sync` on this branch. The build helper applies the presentation patch to the existing pinned RT64 checkout. Use `bash port/pc/recomp/bootstrap_rt64.sh` to prepare a missing RT64 checkout. `BTGA_ROM` and `BTGA_CONTROLLER_MAPPING_FILE` override the existing owner-side paths. The launch helper uses MangoHud when installed in the container and clears its FPS limiter for these sessions. The working SDL2 mapping database is reused where available. F10 shows connected controller names, and a new modern or performance profile maps primary fire to the right trigger when inheriting the legacy left-trigger default. The Controllers tab can rebind either trigger.

Choose **Campaign** and start mission one. Press **F9** after gaining control, drive and turn the camera for 30–60 seconds, then press **F9** again. Wait for the stop confirmation and another rendered frame before closing. The launch helper creates a timestamp-independent unique session directory under `~/Projects/BattleTanx-Modernized/diagnostics/` and prints the location of `benchmark.zip` after exit. Upload that compact ZIP. The archive contains only summary JSON and plain text. Raw frame and utilization CSV files and the game log stay in the session directory. Record campaign progression and the appearance of the HUD, vehicle, camera cuts and surfaces separately from a possible RUNTIME-001 exit status of 139 on manual close.

| Preset | Nominal internal target | Presentation | Vehicle |
| --- | --- | --- | --- |
| `play-modern modern` | 2560 × 1440 for a 320 × 240 source at 16:9 and 6× vertical scale | 60 FPS target, modern grade, bilinear texture filtering, 2× MSAA where supported | Cinder enhanced |
| `play-modern performance` | 1280 × 720 for the same source at 3× | 60 FPS target, modern grade, bilinear filtering, MSAA off | Cinder standard |
| `play-modern original` | Original 4:3 at 1× | RT64 original cadence, original three-point filtering, color grade off | Original guest models |

The F10 Video tab persists per-preset changes in `settings-modern.ini`, `settings-performance.ini` or `settings-original.ini` beside the existing `settings.ini`. Both modern presets use the same settings controls and keep optional gameplay mods off when initially created. Save data lives in the same per-user directory. The original preset defaults texture packs off.

## Urban artwork and local bindings

Four original 512 × 512 repeatable materials cover blue-gray asphalt, poured concrete, a blue-green glazed facade and ribbed ochre steel for industrial props. Their PNG masters can be used in browser art development. The native texture binding workflow preserves captured aspect ratios and writes a full mip chain. It matches RT64's exact v5 hashes, so it needs the owner's first-mission texture IDs. A pristine install enables the presentation changes and vehicle immediately. Environment artwork appears when locally bound.

1. In the same first-mission session, press **F8** after the timed F9 drive. Route past the roads, buildings and props of interest, press **F8** again and wait for the stop confirmation. The bounded capture writes TMEM and tile metadata only under `private-original-assets/MOD-011/texture-capture`.
2. Generate and open the private contact sheet on the host.

   ```bash
   bash tools/modernized_local.sh texture-sheet
   xdg-open ~/Projects/BattleTanx-Modernized/private-original-assets/MOD-011/texture-sheet.html
   ```

3. Copy the 16-digit IDs of the opaque surfaces you recognize. The same hash may be used in multiple scenes. Select a material for each ID and build the pack. Supply any subset of the four materials, and include prior choices in subsequent rebuilds.

   ```bash
   read -r -p 'Road hash: ' road
   read -r -p 'Concrete hash: ' concrete
   read -r -p 'Building facade hash: ' facade
   read -r -p 'Industrial prop hash: ' steel
   bash tools/modernized_local.sh bind-modern-textures \
     "asphalt=$road" "concrete=$concrete" "facade=$facade" "painted-steel=$steel"
   ```

4. Relaunch `play-modern` to load the generated pack at startup. A nonzero texture-use count in the next F9 interval shows that RT64 consumed replacements. Inspect UV scale and overlap in motion. Animated, transparent and shared UI textures need separate artwork and a mapping review. Keep the raw capture, contact sheet and game-specific bindings private.

The pack uses the same RT64 directory loader as the F10 Textures tab. `BTGA_TEXTURE_PACK` can point to an alternate unpacked pack or `.rtz` file. The local pack entry is loaded after the user texture directory, where it takes priority for the hashes it defines.

## Renderer design and validation

- **Internal resolution and aspect.** The bridge sets RT64's manual render scale and aspect settings. RT64 expands the 3D projection and selects a texture size from the native render target and mode. Its VI pass samples the rendered color target and crops to the output viewport. The trace reports the texture dimensions used in presentation and the actual swapchain size. Menus, interlaced buffers or alternate source resolutions can differ. Individual HUD, intro, effects and screen-edge culling still need a gameplay pass.
- **Presentation rate.** The pinned RT64 revision derives render workload rate from VI changes, then matches frame transforms and decides whether a framebuffer is eligible for interpolation. A host setting requests 60 FPS on eligible workloads, clamped to the detected display rate. RT64 can skip extra frames under load or while cadence is unstable. The bridge leaves guest simulation, audio, physics, input polling and mission timers on their existing clock paths. Benchmark counters track VI events and completed calls to the existing guest update hook. Menus, pauses and transitions can change what the counters represent.
- **Shading and textures.** Cinder uses material-derived RGB colors and the existing baked face lighting in the native geometry encoder. Its portable GLB additionally stores Blender metallic and roughness values. The new VI shader adds a tunable color grade after original VI gamma and before the developer overlay. RT64 supports linear or original three-point texture filtering and already configures anisotropic sampling on its native linear sampler path. Tiles using emulated sampling follow RT64's own rules. This alpha uses raster rendering and color grading. True per-pixel vehicle materials, dynamic relighting, additional fog effects and full PBR are outside this pipeline.
- **Discontinuities.** RT64's matching is heuristic. Camera cuts, HUD movement, rapid changes to projection or visibility, and LOD or damage swaps need physical observation. There are no new game-specific interpolation tags or camera hooks in this alpha. Use the original presentation target to isolate an interpolation issue.
- **Benchmark readings.** Presentation FPS and frame times are sampled at successful RT64 swapchain submissions. Frame pacing reflects submits observed by the application. The 1% low is the reciprocal of the mean of the slowest 1% of intervals. Extra presentations and RT64's inferred input and chosen target rates are reported separately. CPU use is system-wide from `/proc/stat`. Where exposed, AMD GPU busy counters are reported per PCI device, so a system with an integrated GPU and RX 7800 XT can distinguish them. The bundle also reports effective MSAA, profile settings, loaded pack count, replacement texture lookups, sampled component submissions, and recognized error or fallback messages.

The cloud built the pinned RT64 Vulkan library and tested a synthetic scene on Mesa lavapipe at 2560 × 1440 internal and output resolution. RT64 inferred 30 Hz from the VI changes and submitted 194 presentations from 100 synthetic source frames with a 60 FPS target. A pixel comparison verified that enabling the grade changes the presented image, and a synthetic tile resolved to a generated mipmapped DDS at 16× the input size. Mission playback, owner GPU frame pacing and controller hardware require local validation.

## Artwork provenance and BrowserTanx archive

Cinder is an independently designed tracked vehicle calibrated to the existing turret, hull and track render slots. The healthy M1A1 entry routes geometry for both player and world instances. Damaged states and other vehicles use their guest artwork. Hull and turret origins, collision and gameplay remain tied to the original actor. Standard carries 380 native triangles and enhanced carries 644. The portable GLB has 1,332 triangles and uses separate wheel, grille and tread details.

`bash tools/modernized_local.sh generate-cinder` recreates its Blender source and portable output in the local independent-art directory. `convert-artwork` accepts this GLB or other original art using the same four named mesh groups and pivot. Supply `BTGA_ARTWORK_PACKAGE` with the absolute package directory to test an owner-authored vehicle in either modern preset. `python3 tools/modern_textures.py artwork DIRECTORY` regenerates the independent urban PNGs without a ROM.

Run `bash tools/modernized_local.sh archive-modern` on the owner machine to populate `browsertanx-reference/12-technical-research/MOD-011/`. The versioned archive packages the independently authored GLB, PNGs, calibration and conversion inputs, texture authoring workflow, RT64 patch, benchmark utility and this handoff. The GLB, texture masters, coordinate conversion and measurements are transferable under the repository's GPL-3.0 terms. Native draw hooks and RT64 integration are specific to this port. Extracted original art, raw captures, the private hash database, ROMs and generated game code stay outside the transfer. BrowserTanx itself is outside this branch.
