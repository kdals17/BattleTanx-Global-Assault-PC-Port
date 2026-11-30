# BattleTanx Modernized project handoff

## Project state

The project maintains a native BattleTanx Global Assault port using the owner's private USA Rev 0 ROM. The game retains its original mission, simulation, vehicle and environment geometry. Modern host presentation adds high internal resolution, widescreen, interpolated display frames, local texture enhancements and controller support. Independent artwork is available for BrowserTanx and explicit native demonstrations.

- Fork `kdals17/BattleTanx-Global-Assault-PC-Port`
- Current development branch `feature/mod-012-faithful-remaster`
- MOD-012 implementation checkpoint `e96beb9905e674f47530479562545003ce032cdd`. Run `git rev-parse HEAD` for the exact checkout including this handoff and any follow-up.
- MOD-011 base `1015a022d9360d287918fa6a84a35470a3f1373b`
- RT64 pin `23cab603c4f9f4a8b369b38e036f1aa484603878`
- Foundation evaluated at `3c074c3bd9e20e81c32a37b588a70ecd2073e128`

## Architecture and milestones

The PC target uses N64Recomp and RSPRecomp for locally generated code, pinned N64ModernRuntime for guest services, SDL2 for input, audio and windowing, and RT64 for display lists, texture replacement and presentation. The Linux renderer uses Vulkan. CMake and CTest cover the ROM-free library and test harness. Prepared native builds use their existing `build-pc-rt64` directory. Build scripts repatch the RT64 checkout and detect a stale guest hook fingerprint.

| Milestone | Result |
| --- | --- |
| MOD-001 | Accepted native foundation, Linux runtime validation and physical 8BitDo control through an SDL2 mapping database |
| MOD-002 to MOD-004 | Local ROM extraction, vehicle geometry and Blender inspection, independently authored demo art and GLBs |
| MOD-005 to MOD-008 | Geometry adapter, isolation diagnostics, graphics-bank lifecycle and scoped RT64 material state |
| MOD-009 | Owner confirmed native replacement of hull, turret and both tracks |
| MOD-010 | Batched colored native meshes, V2 art, portable and native quality profiles |
| MOD-011 | 1440p, RT64 interpolation, tone grading, Cinder demonstration, texture pack and diagnostic workflows |
| MOD-012 | Original render slot defaults, bulk private texture enhancement, scoped world culling, tone shaping, shared timing linkage and an active-gameplay benchmark |

MOD-011 owner evidence includes 108 seconds of recorded gameplay that felt smooth and a separate **2.68-second** benchmark at native 2560 × 1440. The interval reported 59.98 FPS, 58.95 FPS 1% low, 16.67 ms median, 17.02 ms worst, 81 extra frames out of 162 successful presents, 2× MSAA, 19.55% GPU busy and 4.19% CPU busy. Guest counter output was zero. MOD-012's actual mission run and sustained performance still need physical validation.

## Owner environment and paths

Bazzite Linux with KDE/Wayland. Ubuntu 24.04 Distrobox `battletanx-build`. Blender via Flatpak `org.blender.Blender`. Ryzen 5 7600, Radeon RX 7800 XT, 32 GB RAM, 8BitDo Ultimate 2 Wireless and a 2560 × 1440 display.

Paths below are relative to `~/Projects/BattleTanx-Modernized`.

| Purpose | Local path |
| --- | --- |
| Repository | `evaluation/ghostship` |
| Native build, inside repository | `build-pc-rt64` |
| Private extraction | `private-original-assets/extracted` |
| MOD-011 texture capture | `private-original-assets/MOD-011/texture-capture` |
| Later private captures | `private-original-assets/MOD-012/texture-captures` |
| Remaster packs and review | `private-original-assets/MOD-012/packs` and `private-original-assets/MOD-012/reviews` |
| Compact and raw diagnostics | `diagnostics` |
| Independent transfer archive | `browsertanx-reference/12-technical-research/MOD-012` |

The existing MOD-011 contact sheet contained 285 previews and 8 skipped entries. MOD-012 cloud validation used synthetic assets. ROMs, game-generated C/C++, extracted art, private texture transformations, controller mappings from third-party distributions and raw diagnostic files remain owner-side.

## Build, launch and verify

Preserve the owner's previous uncommitted linker edit before switching branches. The guide contains a path-scoped stash and synchronization sequence. [MOD-012 guide](docs/MOD-012-FAITHFUL-REMASTER.md)

```bash
distrobox enter battletanx-build -- sudo apt-get install -y python3-pil
distrobox enter battletanx-build -- bash -lc '
    cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
    bash tools/modernized_local.sh prepare-remaster &&
    bash tools/modernized_local.sh play-remastered
'
```

Select campaign mission one. F9 arms a 60-second capture. Wait for automatic stop, then close the game and use the printed `benchmark.zip`. F8 captures a private set of texture IDs for later `remaster-textures` runs. The owner can use a different profile or turn the 16:9 world correction off in F10 for comparison.

The cloud passed 9 CTest checks, 38 focused Python tests, ASan/UBSan for campaign timing and culling, a full native link with synthetic guest stubs, and software Vulkan for 1440p interpolation, tone output and DDS consumption. Twelve synthetic renderer closes with queued work returned normally. These close checks exercise RT64 in isolation. Local validation checks sustained presentation, guest clock behavior, widened geometry, HUD and camera transitions, controller, save flow and RUNTIME-001 in the guest runtime.

## Reusable tools and next sprint

- `tools/remaster_textures.py` discovers v5 textures, filters opaque surfaces, tracks transparency and candidate animation, generates mipmapped DDS, validates bindings and reports transformations. Reuse requires the target game's runtime capture format and texture identifiers.
- `tools/modern_benchmark.py` summarizes presentation and system utilization without private captured payloads. The guest cadence instrumentation is specific to BattleTanx.
- The Blender generators, Scout V1/V2 and Cinder GLBs, independent urban texture masters, component hierarchy, pivots, conversion tools and docs are archived by `bash tools/modernized_local.sh archive-remaster`. Code and independently authored assets follow GPL-3.0. Private commercial references and derivative packs are kept outside this archive. BrowserTanx is a separate project.

Next, run one full 60-second MOD-012 first-mission route with the prepared pack and assess the screen edges while turning. Use its counters to check actual texture consumption, camera culling and timing. Compare one repeatable section under Original if a visual regression appears. Acquire a native matching-executable backtrace for any RUNTIME-001 status 139. Establish sustained timing and visual evidence before wider release or further asset expansion. The key areas still needing evidence are world edge coverage outside the first mission, dynamic actor clipping in widescreen, material and effect pack classification on the real corpus, and long-session stability.
