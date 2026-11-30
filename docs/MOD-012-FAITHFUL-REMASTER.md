# MOD-012 faithful remaster

The Remastered launch uses the original vehicle and environment geometry, a private RT64 texture pack derived from the owner's local references, a 1440p rendering target and 60 FPS interpolated presentation. The first campaign mission is the validation route. Original gameplay, audio, control timing and guest physics use the existing code paths.

## Sync, prepare and launch on Bazzite

The published fix replaces the MOD-011 translation-unit-local counter getter. The owner applied a temporary edit to `runtime_patches.cpp` on MOD-011. Save that file's local changes while switching, and retain the stash as a reference. Changes in other tracked files stay in the worktree. Git may stop the switch if an unrelated change also conflicts with the new branch.

```bash
cd ~/Projects/BattleTanx-Modernized/evaluation/ghostship
git fetch origin feature/mod-012-faithful-remaster
file=port/pc/recomp/runtime_patches.cpp
if ! git diff --quiet -- "$file" || ! git diff --cached --quiet -- "$file"; then
    git stash push -m "Owner MOD-011 linker fix and any edits to runtime_patches.cpp" -- "$file"
fi
git switch --track origin/feature/mod-012-faithful-remaster
```

The linker change is already in the new branch. Use `git stash list` and `git stash show -p 'stash@{0}'` to review the saved file if it contained other work. Apply only those unrelated edits when needed. Use `bash tools/modernized_local.sh sync` for subsequent fast-forward updates on MOD-012.

Pillow is the only new owner dependency. Install it in the Ubuntu 24.04 build container if `python3 -c 'from PIL import Image'` fails there.

```bash
distrobox enter battletanx-build -- sudo apt-get install -y python3-pil
distrobox enter battletanx-build -- bash -lc '
    cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
    bash tools/modernized_local.sh prepare-remaster &&
    bash tools/modernized_local.sh play-remastered
'
```

The preparation command rebuilds the existing native target, re-translates the local ROM because the guest hook configuration changed, and builds and validates the texture pack. It discovers the previous MOD-011 capture and any MOD-012 capture sessions. The compilation uses the existing verified ROM path `baseroms/us/baserom.z64` by default, or `BTGA_ROM` if set. Launch uses the previously configured owner ROM lookup and SDL controller database. Configure KDE for 2560 × 1440 at 60 Hz or higher. The launcher uses MangoHud when available and clears its FPS limiter.

Start campaign mission one. Press **F9 once** during active play. The terminal shows armed, started, active progress every five seconds, and automatic stop at 60 seconds. Keep driving and turning through the stop notification. F9 can also stop early, and `BTGA_BENCHMARK_SECONDS=0` enables a manual interval. Every session writes to a new directory under `diagnostics` and generates a path-free `benchmark.zip` after exit. Supply that ZIP and your visual assessment.

| Launch | Native presentation target | Texture profile and visual defaults |
| --- | --- | --- |
| `play-remastered` | 2560 × 1440 at 16:9 and 60 FPS interpolation target | Selective 2×–4× texture enhancement, 2× MSAA when supported, subtle tonal correction |
| `play-remastered enhanced` | 2560 × 1440 by default. F10 scale 9× targets 3840 × 2160 for 320 × 240 sources at 16:9 | More pronounced tone shaping, up to 8× for eligible textures |
| `play-remastered performance` | 1280 × 720 internally at 16:9 and 60 FPS target | Up to 2× textures, MSAA off |
| `play-remastered original` | 4:3, original internal scale and cadence | Original texture sampling, tone and color grade, stock models |

For alternate texture profiles run `bash tools/modernized_local.sh remaster-textures enhanced` or `remaster-textures balanced` once. F10 saves each preset's settings independently. The MOD-011 `play-modern` command aliases the faithful launch. The explicit `play-artwork` and `play-vehicle` commands still run independent geometry demonstrations.

## Private texture production

The existing capture is `private-original-assets/MOD-011/texture-capture`. `remaster-textures` also discovers later F8 captures under `private-original-assets/MOD-012/texture-captures`. Use F8 to start and stop only when gathering new assets, outside a timed benchmark. Each capture is bounded and stores the native v5 TMEM snapshot and tile metadata. The tool optionally indexes PNGs in `private-original-assets/extracted/world-textures` for exact decoded RGBA matches. Matching identifies world provenance and possible multi-frame groups. It does not infer an RT64 hash from a PNG or from a filename.

The decoder supports captured RGBA16/32, common IA and intensity tiles, and CI4/CI8 with RGBA16 or IA16 palettes. Records keep their capture hash. Identical pixels with the same sampler treatment and enhancement recipe share one DDS. Conflicting decodes of the same hash use the original. Reports distinguish known world matches, likely opaque repeat surfaces, mask-like HUD/font/decal candidates, translucent effects, small or strip-shaped textures, signs and flat colors, unidentified vehicle or prop candidates, and possible animation. Exact semantic identification of a vehicle, road or building is unavailable from TMEM metadata alone.

The default eligibility is an opaque surface with exact extracted world provenance or two confirmed repeat axes. Dense repeat textures use padded Lanczos resampling and restrained sharpening. Known clamped or mixed-axis world textures use conservative bicubic resampling. Each axis wraps or clamps independently during filtering. Original dimensions remain proportional, including non-square tiles. Low-palette, ambiguous, transparent and recognized animated inputs default to the stock texture. Shared palette indices with differing palettes are flagged as possible variants or animation. Non-indexed animation cannot always be recognized from a static capture.

The tool uses deterministic offline interpolation and limited edge contrast. It can make existing shapes easier to read. It cannot recover source detail absent from the original pixels. It produces RGBA8 DDS files with complete alpha-aware mipmaps and exact v5 bindings. Private optional overrides live in `private-original-assets/MOD-012/texture-overrides.json`, keyed by the 16-digit hash with a value of `skip`, `conservative`, `detail`, `alpha`, or `mask`. Use `mask` only for reviewed binary cutouts. It preserves the upscaled base mask with nearest sampling and area-filters lower levels. Use `alpha` for reviewed soft transparency. Keep unverified effect sequences on stock so their frame ordering and blending stay intact.

The Balanced, Remastered and Enhanced profiles cap dimensions at 256, 512 and 768 pixels and active DDS data at 48, 128 and 192 MiB respectively. The persistent DDS cache has twice the active budget. Resumable generation validates cached geometry and checksums. DDS files are written before the binding database, which is validated and published atomically. Still-unbound hashes resolve to stock during gameplay.

```bash
xdg-open ~/Projects/BattleTanx-Modernized/private-original-assets/MOD-012/reviews/remastered/review.html
```

The review compares decoded source and enhanced thumbnails and explains original fallbacks. The transformation manifest, hashes, thumbnails, and derivative DDS files remain local. The diagnostic ZIP reports only counts. It distinguishes generated bindings, registered bindings, resident replacement files, distinct consumed hashes and total replacement uses. Multiple hashes can share a file. A registered binding that stays unused during capture may belong to a surface outside the route.

## Renderer and visibility

The stock game builds a CPU-side view basis in `func_800AC9E8`. `func_800B0268` then runs the world draw through `func_800AF978`. The `func_800AAEA0` visibility test requires the absolute lateral coordinate to be smaller than depth and maps surviving edges to a 100-column visibility table. RT64 widens the projection later. It cannot recover objects dropped from the display list.

In active single-player 16:9 gameplay the hook temporarily multiplies the lateral basis by `(4/3)/(16/9) = 0.75` during the world pass. The stock clipped-edge and nearest-column logic still runs. The original coefficients are restored before subsequent drawing. Original draw distance, fog, projection source and shared actor visibility predicates keep their existing behavior. The separate extended visibility mod changes a distance global also read by AI and is not used or enabled by this preset. The 300-column collector writes at most the 256 indices its original caller reserves. The benchmark counts widened passes and cap hits.

The new correction is scoped to the static world pass and does not widen the shared actor, spawner, audio or HUD visibility tests. Split-screen, alternate aspect ratios, scripted cameras and non-gameplay use the original CPU visibility path. Camera cuts, occlusion, edge completeness and any missed actor effects require physical verification. For isolation, toggle **16:9 campaign world visibility** in F10. If a scene requires the original projection as well, use 4:3 in F10 or start the Original preset.

The new tonal shader shapes midtones and near-highlights in the existing RT64 VI pass. It leaves the original black level and full-white values alone and has an independent F10 intensity slider. It affects original fog and particle pixels at presentation, while particle animation, alpha ordering and blending still come from the guest. It provides no depth-aware lighting, ambient occlusion, bloom, normal mapping or PBR. Brittle or unrecognized effect textures remain stock by default.

## Linkage, benchmark and shutdown

MOD-011 declared `btga_completed_game_updates()` in the renderer but defined it inside an anonymous namespace. MOD-012 shares a public C++ timing interface in the linked PC core. It observes the beginning of `func_80099FE8`, the stock clock update called by the normal gameplay tick, independently of the replay probe's particular exit address. Its gameplay gate accepts a single human player and checks for an active world and the normal gameplay update state. Rendering records the observation, the native 30-unit clock and VI events independently. The summary flags stale or non-gameplay samples, discontinuous clocks and short intervals. Presentation FPS is based on successful swapchain submissions.

The owner measured **59.98 FPS**, **58.95 FPS 1% low**, **16.67 ms median**, **17.02 ms worst**, and **81 extra presentations out of 162** in a **2.68-second** MOD-011 capture at true 1440p with 2× MSAA. GPU and system CPU utilization were 19.55% and 4.19% during that interval. Approximately 108 seconds of recorded gameplay felt smooth to the owner. The short benchmark's guest tick count was zero. It establishes a short presentation result while the new 60-second benchmark is needed for sustained measurement.

RUNTIME-001 remains open. Manual window close has returned status 139 in stock and modified modes. Pinned N64ModernRuntime joins its game-start, event, cleanup and save threads before unmapping RDRAM. RT64 separately stops its workload and present queues, which can wait on one another. The supplied evidence contains no faulting thread or matching native stack. MOD-012 records window-close, RT64 teardown, runtime return and SDL cleanup markers without changing thread ownership. If status 139 recurs, retain the matching local executable and collect a native thread backtrace using the MOD-008 GDB/core workflow.

## Reuse and verification

The cloud uses independent synthetic captures. The owner needs to run the preparation command to process the real 285-preview contact sheet corpus. Software Vulkan verified the new tone at the pixel level, RT64 use of a generated mipmapped DDS, and 195 native 1440p submissions including 95 extra frames from 100 synthetic source frames. The Linux native executable linked against the pinned dependencies with synthetic translated entry stubs. Those stubs have no retail code and were not published. The ROM-free CTest includes a standalone link caller for timing and visibility, including byte-for-byte basis restoration and a guarded 256-result cap.

Use `bash tools/modernized_local.sh archive-remaster` from the owner checkout to collect Scout-01 V1, Scout-01 V2, Cinder, independently authored texture masters, generation sources, model manifests, previews, conversion profiles, render patches and reference documentation under `browsertanx-reference/12-technical-research/MOD-012/`. Portable GLBs keep the full art profiles. The counted native geometry budgets apply only to this port. Eligible code and independent art use the repository's GPL-3.0 terms. The archive excludes commercial textures and models, owner-derived texture packs and diagnostic payloads. BrowserTanx files are outside the repository changes.

The enhancement and DDS code can be reused with another title's valid source-image decoder, sampler metadata and replacement IDs. The v5 hash database targets pinned RT64. The culling, camera-mode checks and clock offsets target BattleTanx's USA Rev 0 executable.
