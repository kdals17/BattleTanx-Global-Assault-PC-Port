# BattleTanx Modernized project handoff

## Project state and published checkpoints

The native port boots the owner's private USA Rev 0 ROM through local N64Recomp/RSPRecomp output. N64ModernRuntime provides guest services, SDL2 handles input, audio and the window, and RT64 consumes display lists, applies replacement textures and presents through Vulkan on Linux. MOD-013 adds campaign raster shading and private texture usage tracking on top of MOD-012 widescreen world visibility. MOD-014 adds material recipes, alpha-sensitive reconstruction, broader optional neural detail, versioned profile packs and a local artwork review. MOD-015 adds the mission-one Slice profile with coarse material weathering, directional lighting and warm combat accents. MOD-016 expands single-player widescreen visibility at the render entry points, combines the strongest previous graphics options in Geometry and adds the optional articulated Breakwater artwork and a playable GLB importer. The default launch uses original vehicle and environment geometry.

- Fork `kdals17/BattleTanx-Global-Assault-PC-Port`
- Current development branch `feature/bt-mod-018-native-stabilization`. Use `git rev-parse HEAD` for the published checkout including this handoff.
- MOD-017 production checkpoint `e154662321a6fd60e6f8aefc08a62fb3b8df497b`
- MOD-016 geometry checkpoint `a3601c8304484c591eeaf0aba99ac84b19bcf070`
- MOD-015 vertical slice checkpoint `69f86d6d0ac36c931e9240f5e348b61282ff93fe`
- MOD-014 material remaster checkpoint `e270b43a29aadcf3fe908577ac97096dda8c792b`
- MOD-013 visual checkpoint `2a44357206348f79b76ea233de65f1e398951f2d`
- MOD-012 faithful remaster checkpoint `a7bf5ba8c9db59aa8a21ba6f90e5f302aa0f91a0`
- MOD-011 base `1015a022d9360d287918fa6a84a35470a3f1373b`
- Selected foundation `3c074c3bd9e20e81c32a37b588a70ecd2073e128`
- Pinned RT64 `23cab603c4f9f4a8b369b38e036f1aa484603878`
- Pinned N64ModernRuntime `cdf5abbd5026fef5c364c676e4667c45e42b6863`

| Milestone | Result |
| --- | --- |
| MOD-001 | Accepted native foundation and physical 8BitDo control through an SDL2 mapping database |
| MOD-002 to MOD-004 | Private ROM extraction, vehicle geometry and Blender inspection, independent art and GLBs |
| MOD-005 to MOD-008 | Geometry adapter, isolation diagnostics, graphics-bank lifetime and scoped RT64 materials |
| MOD-009 | Owner confirmed native replacement of hull, turret and both tracks |
| MOD-010 | Batched colored native meshes, V2 art, portable and native quality profiles |
| MOD-011 | 1440p, RT64 interpolation, tone grading, Cinder demo, texture packs and diagnostics |
| MOD-012 | Original render assets by default, bulk private texture reconstruction, scoped widescreen world collector and active-campaign benchmark |
| MOD-013 | Private usage ranking, expanded reconstruction eligibility, optional verified local Vulkan inference, configurable geometry-derived contrast and distance haze, fixed-duration capture, and RT64 SDL event-filter lifetime fix |
| MOD-014 | Procedural and hybrid materials, guarded cutouts and decals, rare shared-texture treatment, review and aggregate stats, versioned Remastered and Ultra packs |
| MOD-015 | Mission-one Slice preset, coarse material finishes, scoped lighting and warm combat cores, and a reproducible RT64 street comparison |
| MOD-016 | Scoped 16:9 vehicle and related draw recovery, consolidated Geometry pack, optional four-part Breakwater vehicle, native freight pod preview and Tripo-compatible GLB workflow |
| MOD-017 | Private asset inventory, capture-backed mappings, resumable RT64 staging and reversible registry, and static Tripo GLB conversion |
| BT-MOD-018 | Linux shutdown barrier, benchmark format 4, offline replay feasibility probe and Rampart delivery criteria |

## BT-MOD-018A independent review

Use the [Linux acceptance guide](docs/BT-MOD-018.md) and [Rampart contract](docs/BT-MOD-018-RAMPART.md). Keep [PR #1](https://github.com/kdals17/BattleTanx-Global-Assault-PC-Port/pull/1) in draft. Linux RUNTIME-001 blocks merge pending 20 physical closes plus loading and transition checks and a clean host core history. Windows remains open and deferred. The uncontrolled MOD-017 slowdown needs two qualifying 60-second samples and a pack comparison if sustained. Synthetic checks passed. Retail still needs three equivalent seeded replays, a fourth run showing a gameplay change, profile reload and original-geometry checks. Keep artwork external.

## MOD-017 production workflow

Use the [MOD-017 owner guide](docs/MOD-017-ASSET-PRODUCTION.md) for the consolidated Bazzite and Distrobox commands. The Geometry production profile stages the existing validated pack beside the private catalog. The audit found 54 unambiguous extracted-image associations and staged 45 runtime bindings. A repeat reused all 45 DDS files. The independent crate passed native mesh ingestion at 95 triangles. Its retail placement and physical acceptance remain open.

The owner confirmed the MOD-016 vehicle and peripheral widescreen corrections in retail gameplay. The capture ran at 2560 × 1440 with 59.89 average FPS, 51.59 FPS in the slowest 1%, zero failed presentations and 2,599 recovered peripheral vehicle draws. The two frame gaps above 20 ms occurred while gameplay was flagged inactive. RUNTIME-001 remains separate.

## MOD-016 owner workflow

Use the [MOD-016 owner guide](docs/MOD-016-GEOMETRY-MODERNIZATION.md) for the complete branch sync, Distrobox build, Geometry pack preparation, Breakwater launch and Tripo GLB import. In mission one, verify both screen edges in 16:9, repeat at 4:3, and press F9 for an active 60-second benchmark. Share the printed `diagnostics/MOD-016-geometry.*/benchmark.zip`. For original vehicle geometry, run `bash tools/modernized_local.sh play-remastered geometry`.

Software Vulkan exercised the native mesh writer and RT64 interpreter on independent vehicle and cargo art. The owner’s private ROM and RX 7800 XT are required to confirm retail behavior, asset placement, capture coverage and sustained 1440p pacing. RUNTIME-001 remains open for a status 139 on normal window closure.

## MOD-015 owner workflow

Build and play from the existing native checkout in `battletanx-build`.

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

Use F9 once during active driving in the first mission. Continue through the automatic stop and share the printed benchmark ZIP. The [MOD-015 owner guide](docs/MOD-015-VERTICAL-SLICE.md) includes preparation, comparison and physical acceptance commands. Running the real mission still requires the owner's private data and hardware.

## MOD-014 owner workflow

Use the existing Distrobox and local Real-ESRGAN install. The recommended playable preset is Remastered.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin feature/mod-014-material-remaster
git switch feature/mod-014-material-remaster 2>/dev/null ||
  git switch --track origin/feature/mod-014-material-remaster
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

Play mission one and press F9 once after gaining control. Keep playing through the automatic stop and share the printed `benchmark.zip` plus the optional preparation `aggregate.json`. F8 can collect new textures in later missions. Preparation merges new private sessions with earlier captures and only regenerates changed recipes. Review paths and summary files are printed by the helper. The visual comparison, profile matrix and physical acceptance criteria are in the [MOD-014 owner guide](docs/MOD-014-MATERIAL-REMASTER.md).

The ROM-free native tests passed. The RT64 Vulkan preview sampled 10 of 10 Remastered bindings using real v5 hashes from the independent fixture and presented 120 visible frames in the hybrid run. The [enlarged comparison](docs/media/mod-014-comparison.webp) and [RT64 captures](docs/media/mod-014-rt64.webp) show the new material treatments. Owner corpus coverage, on-device quality and sustained 1440p pacing remain open.

## Actual owner experience from MOD-012

Approximately 91 seconds of recorded campaign footage showed smooth play, original tanks and environment, improved widescreen coverage and a functional HUD. No active gameplay crash was reported. A separate manually stopped **6.19-second** capture presented 372 frames at 2560 × 1440 internal and output, including 186 interpolated, with zero failed. It measured 59.98 FPS, 59.02 FPS 1% low, 16.67 ms median and 16.96 ms worst, at 30/60 Hz and 2× MSAA. It recorded 185 active guest updates and widened world passes with zero capacity violations, GPU busy 20.24% and system CPU busy 4.58%. Gameplay updates were 29.91/s and the derived retail clock advanced 22.31 units/s. The capture was fully active gameplay. Physical sustained verification remains open.

The same local texture corpus had 293 hashes, 38 enhanced/registered/resident DDS, 255 original fallbacks, zero unregistered bindings, 30 used replacement hashes and 15,730 replacement lookups during the benchmark. The 13% figure is hash coverage. MOD-013 prioritizes draw references and conservatively protects HUD, variants and effects. Actual updated texture coverage needs the owner's private corpus.

The owner reported status 139 after manual window close. The log reached `runtime_returned`, after RT64 teardown. MOD-013 fixes a separately reproduced developer-filter use-after-free and adds host cleanup markers. The owner still needs to retest normal close and collect a matching GDB trace if the crash recurs. The older trigger mapping can be changed in F10. The owner's RX 7800 XT is the target for physical driver and performance validation.

## Owner environment

Bazzite KDE/Wayland, Ubuntu 24.04 Distrobox `battletanx-build`, Blender Flatpak `org.blender.Blender`, Ryzen 5 7600, Radeon RX 7800 XT, 32 GB RAM, 8BitDo Ultimate 2 Wireless and a 2560 × 1440 display.

All paths below are relative to `~/Projects/BattleTanx-Modernized`.

| Purpose | Path |
| --- | --- |
| Repository | `evaluation/ghostship` |
| Native build inside the repository | `build-pc-rt64` |
| Private extraction | `private-original-assets/extracted` |
| First capture | `private-original-assets/MOD-011/texture-capture` |
| Later captures | `private-original-assets/MOD-012/texture-captures` and `private-original-assets/MOD-013/texture-captures` |
| New private usage, packs and reviews | `private-original-assets/MOD-013/texture-usage`, `packs` and `reviews` |
| Previous private packs | `private-original-assets/MOD-012/packs` |
| Diagnostics and compact ZIPs | `diagnostics/MOD-013-*` |
| Independent BrowserTanx reference archive | `browsertanx-reference/12-technical-research/MOD-013` |

## Archived MOD-013 build, launch and benchmark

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

Preserve any local changes before switching. Use `git switch feature/mod-013-advanced-visual-fidelity` if it already exists locally. Play Campaign mission one and press F9 once. Keep playing until the terminal reports the automatic stop, then close the window. The launcher prints the compact `benchmark.zip` and keeps full local diagnostics. F8 optionally records private captures. The integrated helper defaults to Remastered and supports Original, Performance and Enhanced. F10 stores individual controls. Enhanced with `BTGA_REALESRGAN_ROOT` enables the optional pinned local inference pack. [Full owner guide, backend install and GDB command](docs/MOD-013-ADVANCED-VISUALS.md)

## Cloud validation for MOD-013

The ROM-free Release build, 9 CTest checks and 43 focused Python tests passed. Full native linkage used synthetic guest stubs. Software Vulkan rendered synthetic opaque triangles at 2560 × 1440. Distance haze changed the far triangle, geometric contrast changed surface pixels and the inactive campaign gate produced pixel-identical output. A second synthetic run produced extra presentations at 30/60 Hz and sampled a mipmapped DDS created by the pinned Real-ESRGAN Vulkan backend. A rerun reused the checked neural DDS cache. ASan/UBSan covered campaign timing and the SDL filter lifetime case.

## Release acceptance and reusable work

- Confirm a full mission-one capture at 1440p with 60 FPS presentation, representative frame-time lows, working inputs and save/load, near-30 gameplay updates, and zero widescreen capacity violations. Use the recorded `D_80126E50` conversion divisor to explain the independent retail game clock counter.
- Inspect F10 enabled and zero effects at the same scene. Review distance separation, near visibility, original silhouettes, signs, HUD, edges, smoke and shadow coverage against original assets. Review highly exposed fallback textures after collection.
- Check later missions, a longer play session and ordinary shutdown on Bazzite. Preserve private raw diagnostics and share the compact summary. Release acceptance still needs the owner-side results.
- The reusable toolkit covers native evaluation, renderer and fps modeling, private extraction, texture decoding and transformation, GPU integration, GLB and native model conversion, performance and release safety. The versioned archive includes independently authored Scout-01 V1/V2, Cinder, materials, Blender generators, GLBs and relevant code with licenses. BrowserTanx stays separately maintained. [Modernization toolkit](docs/MODERNIZATION-TOOLKIT.md)

The ROM, generated guest code, commercial source and derivative image packs, raw textures and third-party controller mappings remain owner-side.
