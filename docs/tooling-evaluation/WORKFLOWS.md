# Reusable modernization workflows

Use the title-owned test runner and stable fixtures as the initial baseline. Each stage has an input gate, an artifact and a decision. A rejected stage leaves the earlier baseline usable. Engine-specific commands belong behind adapters with the same result fields. These are templates for later approved work.

| ID and workflow | Prerequisites and tools | Procedure and expected output | Human review gate |
| --- | --- | --- | --- |
| W01 · Original game feasibility | Lawfully obtained local edition, stated rights and offline test scope. Inspector appropriate to platform, such as Ghidra, ImHex or verified title documentation. | Record title, edition, architecture, host APIs, version identifiers, asset containers, original behavior oracle, performance target and likely runtime gaps. Mark observed facts separately from candidate formats or engines. Produce a go/hold memo and decision record. | Confirm scope, rights and target versions. Choose matching, static recompilation, source port or reference-only study. |
| W02 · Recompilation or native port | W01 baseline, covered guest ISA, symbols/boundaries, host compiler, isolated runner and pinned tool versions. N64Recomp/RT64, dtk and title tools, PS2Recomp or XenonRecomp where supported. | Inventory executable regions, overlays, runtime/SDK calls and unsupported instructions. Build a small boot/proof fixture. Record entry/exit, guest exceptions, subsystem coverage, data provenance and byte-match evidence where relevant. | Accept repeatable boot and explicit missing runtime capabilities before expanding. An emulator trace is a comparison artifact and a successful translation is an intermediate result. |
| W03 · Original asset inventory | Private verified input, authorized access, known formats or a bounded analysis plan. Existing title extractors, Kaitai, ImHex, vgmstream, or licensed format tools. | Enumerate file sizes, private digests, offsets, format versions, linkage, public-safe counts, unsupported entries and rights labels. Read into a private staging directory from a read-only copy. Build synthetic fixtures for unknown formats and compare exact bytes for any tested round trip. | Approve which assets may leave the private workspace and review unsupported format cases before enabling extraction or writes. |
| W04 · Asset modernization and optimization | Independently authored or cleared inputs, reference GLB/audio asset, consumer budget, approved Blender/Asset Lab pipeline. Optional glTF Validator, meshoptimizer, glTF Transform, KTX2 and FFmpeg. | Keep editable masters and neutral interchange. Produce bounded LODs, collider, pivot/rig maps, material/UV/mip settings, downstream variants and reproducible import report. Record visual pairs, load/decode/storage metrics, and change in geometry/material bounds. | Review silhouette, UV seams, alpha, normal maps, collision scale, animation and provenance. Import into each target before promotion. |
| W05 · Rendering modernization | Known-good authored fixture, original fallback, fixed camera, portable settings, verified shader compiler and target drivers. Existing RT64 fixture, RenderDoc or engine frame debugger. | Replay the same cameras for baseline/candidate across aspect ratios and layers, including depth, translucency, HUD, fallback and streaming. Count submitted draws and consumed assets independently from exported files. Capture timings and signed-off differences. | Confirm intended look, stock simulation continuity and supported settings before enabling the feature by default. |
| W06 · Input and controller integration | Input action manifest, existing device mappings, platform backends, device permission for hardware only. SDL virtual gamepads, pinned mapping DB and optional scoped Linux uinput. | Script reconnect, remap, drift/deadzone, analog range, conflicting input and save/reload checks. Log normalized action snapshots and expected state transitions. Compare virtual tests with a wired and owner physical mapping where relevant. | Verify actual hardware/controller ergonomics on target systems and document capture or permission boundaries. |
| W07 · Automated gameplay testing | Stable scene checkpoint, specified seed and tick timing, synthetic input or local source-owned harness. Playwright for web, CTest/app CLI for native, optional screenshots and watchdog process. | Run headless smoke and a separate rendered scenario. Replay tick-indexed inputs, record wins/fails and intentional regressions, capture progress checkpoints, heartbeat, exit code, logs and screenshot reference state. Restart with isolated save/settings. | Review the baseline, one known-failing mutation or intentionally bad expectation and tolerance. Confirm that the watchdog detects both crashes and lack of game progress. |
| W08 · Performance benchmarking | Hardware/OS/driver label, same route and build settings, pinned workload, realistic warm and cold trials. F9, MangoHud, PresentMon, optional Tracy/RenderDoc/perf. | Run at least three comparable passes per variant and device. Record raw frames locally, aggregate timing percentiles, failed presentations, active ticks, memory and asset consumption. Use a separate run for heavy profiler instrumentation. | Confirm repeatability and threshold success on AMD and an identified Intel device. Explicitly mark missing counters and any inconclusive run. |
| W09 · Cross-platform validation | Platform support matrix, identical source/artifact input checksums, separate settings/saves, native Windows and Linux test runners and supported browser engines. | Cover native D3D/Vulkan, Wayland/X11 where applicable, SDL device mapping, install/removal, suspend/resume, saves and ordinary window closure. Compare Proton separately when supporting Windows binaries on Linux. Export result matrix for each target and architecture. | Review platform-specific compromises and regressions. Software Vulkan is a test lane distinct from AMD/Intel devices. |
| W10 · Release packaging | Approved artifact allowlist, verified component licenses, offline dependency manifest and save schema. CPack or existing portable Windows scripts, Linux AppImage/Flatpak pilot, static browser bundle. | Package in local staging. Include dependency versions, hashes, license notices, target compatibility, and data-folder instructions. Test offline from a clean profile, verify save import/export and repeat build from the same pin. Record archive and unpacked file hashes. Optional future automation consumes this same interface. | Approve distribution and routes individually. Inspect file list and rights, test a rollback to an earlier package with a compatible copy of save data. |

## Shared evidence interface

A runner should emit one record per build and route with these fields. Keep private paths, raw captures, save/profile files and game-specific input fingerprints in private evidence where required.

```json
{
  "schema_version": 1,
  "revision": "<full source commit>",
  "fixture_id": "original-cargo-street-v1",
  "platform": {"os": "Linux", "arch": "x86_64", "gpu": "<model>", "driver": "<version>"},
  "scenario": {"seed": 17, "start_tick": 0, "end_tick": 1800, "resolution": [1280, 720]},
  "execution": {"backend": "Vulkan", "mode": "rendered", "exit_code": 0},
  "assertions": [{"id": "checkpoint-3", "expected": "ready", "observed": "ready"}],
  "timing": {"unit": "ms", "frame_p50": null, "frame_p99": null},
  "artifacts": [{"path": "summary.json", "sha256": "<checksum>"}]
}
```

For deterministic replays, store tick rate and logical actions, use stable time/seed initialization and compare curated state checkpoints after each bounded sequence. Match input quantization and order across backends. Use a heartbeat plus progress assertions and individual test timeouts. If render snapshots are necessary, use fixed graphics settings and record tolerance assumptions per browser/backend; use broad mask or region checks only where justified. For web gamepads, browser synthetic input can test the game’s action interface. OS/device pairing and browser Gamepad API behavior require a separate physical check. [Playwright visual comparisons](https://playwright.dev/docs/test-snapshots) · [SDL virtual joystick API](https://wiki.libsdl.org/SDL2/SDL_JoystickAttachVirtual) · [Linux uinput](https://docs.kernel.org/input/uinput.html)

## Command references for approved local trials

These inputs are examples for original fixtures and tools already provisioned inside a project workspace. Pin the tools in a task-specific manifest. For NPM-based toolchains, `npm ci --offline --ignore-scripts` can stage the dependency tree from a reviewed lock and pre-seeded cache. Use it in a disposable project only after the lock is reviewed. For Playwright, use the matching cached browser revision and an isolated test profile. For Python, use `python3 -m venv .venv` in the scratch project and `.venv/bin/python -m pip install --no-index --find-links ./wheelhouse --require-hashes -r requirements.lock` with approved cached wheels and a complete pinned lock. Check the exact executable and options for the pinned distribution before use.

```bash
# Existing BattleTanx ROM-free build and regression suite
cmake -S port/pc -B build-pc -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-pc
ctest --test-dir build-pc --output-on-failure

# Existing project-local asset and benchmark tooling
python3 tools/check_repository.py
bash tools/modernized_local.sh remaster-stats geometry

# Reviewed GLB inspection tools on a rights-cleared fixture
gltf_validator original-prop.glb
./node_modules/.bin/gltf-transform inspect original-prop.glb

# Owned audio-fixture inspection for games or VideoEngine
ffprobe -v error -show_format -show_streams -of json original-loop.wav
ffmpeg -hide_banner -nostdin -i original-loop.wav -af loudnorm=print_format=json -f null -
```

The FFmpeg loudness command reports input measurements in its log without writing replacement audio. Define loop points as integer samples in the fixture manifest and compare decoded boundaries in both the target runtime and edited waveform. Archive the effective build/config for redistribution decisions. Probe and comparison steps are reversible. For Windows, reuse the repository’s documented portable packaging path. For Linux, retain the dependency manifest as a reference package input. Record supported glibc baseline for AppImage and exact runtimes and permissions for Flatpak. For web, serve the built folder locally with correct asset URLs and check a cold load without vendor calls. Choose stable timestamps and paths where the toolchain supports them, compare unpacked hashes, and document nondeterministic signatures or archive metadata. [Native packaging](../../port/pc/README.md) · [Flatpak builder](https://github.com/flatpak/flatpak-builder) · [AppImageKit](https://github.com/AppImage/AppImageKit) · [SOURCE_DATE_EPOCH specification](https://reproducible-builds.org/docs/source-date-epoch/)

## Instructions and change ownership

Keep project instructions short and tie each rule to a path, engine, target or test command. An architecture decision record should name the decision, alternatives considered, constraints, expected tradeoffs, measurements and reversal trigger. A skill can load the relevant reference or validation steps when needed. Audit any upstream script, hook, environment variable access, background listener or write method before enabling it. Keep the default tool scope to the relevant project and files. Separate read-only review and write ownership where an approved multi-agent workflow materially helps. Use explicit handoff artifacts, path-scoped ownership and one integrator. Do not assume different agents share the same tools, working trees or permission boundaries. [AGENTS.md specification](https://agents.md/) · [Agent Skills specification](https://agentskills.io/specification) · [Model Context Protocol security guidance](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices)
