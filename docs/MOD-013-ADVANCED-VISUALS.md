# MOD-013 advanced visuals and owner validation

## Prepare and play on Bazzite

The commands use the existing Ubuntu 24.04 Distrobox, prepared native build, private USA Rev 0 ROM and SDL controller database. The launcher invokes MangoHud when installed. Preserve any local edits before switching branches.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin feature/mod-013-advanced-visual-fidelity
git switch --track origin/feature/mod-013-advanced-visual-fidelity
distrobox enter battletanx-build -- sudo apt-get install -y python3-pil
distrobox enter battletanx-build -- bash -lc '
    cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
    bash tools/modernized_local.sh prepare-remaster &&
    bash tools/modernized_local.sh play-remastered
'
```

After the first checkout, run `bash tools/modernized_local.sh sync` from this branch to fast-forward. For a new native build, use the dependency, ROM verification and CMake instructions in the [native build guide](../port/pc/README.md). `BTGA_ROM` and `BTGA_CONTROLLER_MAPPING_FILE` can point the helper at other local paths.

Select Campaign mission one. Press F9 once after you can drive, then keep playing for 60 seconds. The terminal reports arming, start, progress every five seconds and automatic completion. In fixed mode later F9 presses are ignored. For a manual interval set `BTGA_BENCHMARK_SECONDS=0`; press F9 to start and stop. The benchmark labels short or interrupted runs and preserves them. F8 can capture new textures privately in the same run. Texture identities and draw counts are checkpointed privately every ten seconds and on renderer shutdown.

Once the benchmark stops, check firing, pickup, weapon cycling, a pause and a camera transition. Close the window normally. Send the printed `diagnostics/MOD-013-remastered.*/benchmark.zip`. It contains aggregate summaries and allowlisted counters. Raw `frames.csv`, utilization samples and `game.log` stay beside it. Local textures, hashes, per-draw counts, review images and model content are outside the upload bundle.

## Graphics and texture profiles

| Launch preset | Presentation starting point | Texture preparation |
| --- | --- | --- |
| `original` | Original 4:3, guest cadence, no world effects or texture pack | None |
| `performance` | Lower internal scale, 16:9, target 60 Hz, no MSAA or world effects | `balanced`, optional |
| `remastered` | 1440p target on a 1440p display, 16:9 world, 60 Hz target, 2× MSAA, modest haze and surface contrast | `remastered`, default |
| `enhanced` | Same presentation target, stronger haze and surface contrast | `enhanced`, optional local neural reconstruction |

Launch a preset with `bash tools/modernized_local.sh play-remastered PRESET`. F10 → Graphics exposes Campaign aerial haze and Campaign surface contrast. Each control can be set to zero, and settings persist separately for Remastered and Enhanced. The first launch carries forward MOD-012 settings for the matching preset and adds the two new defaults. Internal and output resolution can differ. Confirm both using the recorded presentation sizes.

Original vehicle and environment models remain the default. The existing `play-vehicle` and `play-artwork` commands still expose independent artwork demos. The MOD-012 campaign world collector and original aspect fallback remain in use. Check near-edge world objects and moving actors while turning, then confirm scripted transitions and HUD alignment.

The raster shader uses perspective reciprocal clip W to blend distant opaque 3D surfaces gently toward the guest fog palette or a neutral haze. Surface contrast uses derivatives of approximate view-space geometry. Effects run in the campaign raster pass before presentation, behind an opaque, depth-tested and depth-writing draw predicate. This keeps rectangles, translucent effects and depth decals out of the new shading pass. It leaves the sky artwork and original shadow draw geometry in place. The stock vehicle shadow uses a translucent textured draw. A reviewed binary shadow or decal hash can opt into `soft-mask` if the material benefits from softer alpha coverage. No shadows, smoke, fire or animation frames are preselected.

## Texture workflow

`prepare-remaster` builds the updated native target and discovers MOD-011 and MOD-012 captures plus any later MOD-013 captures and usage reports. MOD-012 packs and reviews stay in their existing directories. If MOD-013 has no pack for a profile, the launcher uses the prepared MOD-012 pack for that profile when available. The updated paths are under `private-original-assets/MOD-013`.

```bash
bash tools/modernized_local.sh remaster-textures
python3 tools/remaster_textures.py validate \
  "$HOME/Projects/BattleTanx-Modernized/private-original-assets/MOD-013/packs/remastered"
```

The legacy corpus may have little runtime classification evidence. A first run records usage against existing captured hashes automatically, and a later preparation reuses it. This also works when the owner captures new textures with F8. The report ranks opaque campaign draw references first, with exact or uniquely quantized local extraction as additional evidence. Repeating world textures are strong candidates. Direct RGBA tiles with verified repeat and mirror axes can qualify from sampler evidence. Remastered may admit direct RGBA textures with one verified repeat axis and sufficient opaque campaign use. Enhanced may also admit clamped direct RGBA with the same corroboration. Font-like strips, shared screen elements, uncertain indexed variants and alpha draws fall back. The exact pixel-to-hash binding survives transformation, deduplication and mipmap generation. Exposure is expressed in draw references and replacement lookups.

Open the private `reviews/PROFILE/review.html` for ranked before/after thumbnails and fallback reasons. The adjacent manifest records sampler, provenance, usage, alpha, checksums and backend. If review identifies an important exception, edit the local `texture-overrides.json` as an object keyed by captured v5 hash. Values are `skip`, `conservative`, `detail`, `alpha`, `mask` or `soft-mask`. `mask` preserves binary base-level coverage, `soft-mask` uses 35% bilinear alpha at edges and `alpha` resamples soft alpha. All paths generate a full mip chain. Hash collisions still use original assets.

## Optional local Real-ESRGAN

Run the following inside `battletanx-build` with working Vulkan. The pinned Linux x86-64 distribution comes from upstream. The NCNN Vulkan runner is MIT licensed and the Real-ESRGAN project provides the x4plus model under the upstream BSD-3-Clause distribution. The pipeline verifies the executable and both model files individually before use. [Upstream release](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0) · [Runner license](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan/blob/master/LICENSE) · [Model project license](https://github.com/xinntao/Real-ESRGAN/blob/v0.2.5.0/LICENSE)

```bash
sudo apt-get install -y curl unzip libvulkan1 mesa-vulkan-drivers
export BTGA_REALESRGAN_ROOT="$HOME/.local/share/btga-realesrgan/20220424"
mkdir -p "$BTGA_REALESRGAN_ROOT"
archive="$BTGA_REALESRGAN_ROOT/upstream.zip"
curl -fL --retry 2 -o "$archive" \
  https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-ubuntu.zip &&
printf '%s  %s\n' e5aa6eb131234b87c0c51f82b89390f5e3e642b7b70f2b9bbe95b6a285a40c96 "$archive" | sha256sum -c - &&
unzip -o -j "$archive" realesrgan-ncnn-vulkan -d "$BTGA_REALESRGAN_ROOT" &&
unzip -o "$archive" 'models/realesrgan-x4plus.*' -d "$BTGA_REALESRGAN_ROOT" &&
chmod +x "$BTGA_REALESRGAN_ROOT/realesrgan-ncnn-vulkan"
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
bash tools/modernized_local.sh prepare-remaster enhanced &&
bash tools/modernized_local.sh play-remastered enhanced
```

The neural path requires opaque, two-axis repeating detail textures observed in qualifying campaign draws. It works locally and uses a bounded luminance residual over the conventional reference. Remastered and Enhanced also have an edge-aware deterministic luminance pass. Optional inference failures use deterministic reconstruction and appear in the private review. Recipe keys include source pixels, sampler, scale, Pillow version, profile and backend. Successful DDS files are verified and reused on the next run. Active pack budgets are 48 MiB Balanced, 128 MiB Remastered and 192 MiB Enhanced as encoded DDS data; driver allocations and peak RAM need separate measurement. A session using Enhanced without the environment variable selects the standard Enhanced pack. Software Vulkan validated inference in the cloud. RX 7800 XT inference speed and visual effect are physical acceptance items.

## Timing and shutdown

Retail `func_80099FE8` computes `D_8021945C` from accumulated OS-counter ticks converted through the guest `D_80126E50` clock rate, then scales by 30. N64ModernRuntime's counter runs at 46,875,000 Hz. The native `osInitialize` replacement is empty, while retail initialization would multiply the stored clock by 3/4. If the ROM-initialized 62,500,000 Hz divisor survives, the expected counter output is 22.5 units/s with independent gameplay updates near 30/s. That agrees with the short MOD-012 sample of 22.31 units/s and 29.91 updates/s. MOD-013 measures the actual divisor to check this explanation. Gameplay time code was left intact.

RT64 now restores its SDL developer event filter before renderer state destruction. ASan reproduced the old heap-use-after-free after destroying a wrapper and dispatching another event. The ordinary owner close path still needs retesting. If it returns 139 again, run this inside the Distrobox, close normally and inspect the local session's `game.log` for the thread backtrace and cleanup markers.

```bash
sudo apt-get install -y gdb
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
bash tools/modernized_local.sh build-debug &&
BTGA_GDB_LAUNCH=1 bash tools/modernized_local.sh play-remastered
```

## Physical acceptance

Complete one sustained mission-one benchmark at 2560 × 1440 internal and output, verify approximately 60 successful presentations/s from approximately 30 game updates/s, and review 1% lows, failed presentations, texture bindings, measured guest divisor and visibility capacity. Check original silhouettes, the HUD and text, legible signs, repeated ground seams, shadows and smoke, edge visibility, controls, load/save and normal close status. Compare F10 values at their preset and zero in a repeatable scene. Run longer gameplay and visit later missions before declaring release readiness. Sustained AMD performance and the owner's corpus are still on the physical acceptance list.
