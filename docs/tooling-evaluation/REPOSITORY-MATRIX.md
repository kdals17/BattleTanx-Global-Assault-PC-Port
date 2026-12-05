# Required repository evaluation matrix

All 20 requested repositories are represented. Each source link resolves to the evaluated upstream commit. Short SHAs on this page are display labels. Full SHAs, license scope, dates, hardware, cost and dependency evidence are in the [machine-readable inventory](../../config/modernization_tool_inventory.json). Status describes portfolio adoption, and the source review establishes documented or implemented capability.

## Development skills and environments

| Repository | Verified scope at reviewed source | Status | Portfolio decision |
| --- | --- | --- | --- |
| [Claude Code Game Studios · `abc0de79`](https://github.com/Donchitos/Claude-Code-Game-Studios/commit/abc0de79d6ceb0b5d7aa693945849b3937afbe6a) | Provides GDD, ADR, QA and review templates, plus project modes and studio roles. | DEFERRED | Reference GDD and QA templates. Avoid adding the full agent hierarchy. |
| [Awesome GameDev Agent Skills · `523eb36d`](https://github.com/gamedev-skills/awesome-gamedev-agent-skills/commit/523eb36dee00ab9c4c1d7a5eff1406e49ea5bc10) | Routes independent skill sheets across game engines, QA, optimization and production. | HIGH-PRIORITY POC | Compare one narrow QA or asset skill against a project-local baseline. |
| [Godogen · `07eaa1d1`](https://github.com/htdt/godogen/commit/07eaa1d11e82dc15bfdee1fcda994ec09cb6d965) | Provides Godot-oriented game construction and asset skills for Claude Code, Codex and Antigravity. | DEFERRED | Keep as a Godot reference. Documented local authoring stack favors NVIDIA. |
| [OhMyGame · `12f7e671`](https://github.com/WhiteTowerAI/ohmygame/commit/12f7e671c7db48ec2e55f2d1d1e81435d21e82ed) | Includes a desktop studio, project and asset canvas, live browser preview and a publishing flow. | DEFERRED | Archive canvas and live preview ideas. Linux/Intel Mac desktop targets are absent at the reviewed revision. |
| [Three.js Game Skills · `8cbda8bb`](https://github.com/majidmanzarpour/threejs-game-skills/commit/8cbda8bbfeb9b47b4c683bc32edb9bf04e3e16e2) | Includes three.js design and UI guidance, state-aware QA capture manifests and optional media-generation skills. | HIGH-PRIORITY POC | Trial one state-aware screenshot convention after establishing a BrowserTanx baseline. |
| [DSH Game Studio · `0b830dd8`](https://github.com/ZSeven-W/dsh-game-studio/commit/0b830dd81cfede23b9299e732d1f7e525ab8f94e) | Scaffolds browser games, exposes MCP editor and headless playtest tools, supports offline HTML export and versioned project snapshots. | DEFERRED | Reference its offline HTML and playtest ideas. Project format and generator are a separate stack. |

## Engine and modeling integrations

| Repository | Verified scope at reviewed source | Status | Portfolio decision |
| --- | --- | --- | --- |
| [MCP for Blender · `69efd711`](https://github.com/ahujasid/mcp-for-blender/commit/69efd711b98d028424098e6deeb77f0327e2dcd6) | Bridges scene inspection, object and material edits, asset helpers and Blender Python through an add-on and an MCP server. | DEFERRED | Keep Blender background conversion as the reproducible path. Defer live editor writes. |
| [Unity MCP · `19b66ece`](https://github.com/CoplayDev/unity-mcp/commit/19b66ecef4ac3a9be22a7a62ea21accb975c39e7) | Provides Unity Editor scene, asset, script and test operations through its package and MCP bridge. | AVAILABLE WHEN NEEDED | Useful for a Unity source project with editor access. |
| [Godot AI · `dcb4e04c`](https://github.com/hi-godot/godot-ai/commit/dcb4e04c69397024f525f41c9a0b9f89849b2e16) | Runs a Python MCP bridge to a Godot plugin for scene, script and editor operations. Upstream documents authenticated loopback and project confinement. | AVAILABLE WHEN NEEDED | Keep as an option for future Godot work, with editor versions and permissions checked. |
| [Unreal Engine Skills for Claude Code · `0e27bde2`](https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin/commit/0e27bde2b55c5d3f6948532f4296aaa3654d8f4b) | Provides an Unreal MCP skill and project-context hook for tools supplied by the running Unreal Editor. | AVAILABLE WHEN NEEDED | Use only with owned Unreal source projects and reviewed editor permissions. |

## Engines and physics

| Repository | Verified scope at reviewed source | Status | Portfolio decision |
| --- | --- | --- | --- |
| [Godot · `5ba7e0ac`](https://github.com/godotengine/godot/commit/5ba7e0ac415f3c73859c42241a0c4c174f7d29a1) | Provides 2D and 3D editor/runtime, scene import, scripting, headless operation and target-dependent exports. | AVAILABLE WHEN NEEDED | Viable for future projects. Keep current runtime and simulation architecture. |
| [three.js · `2dc98cdb`](https://github.com/mrdoob/three.js/commit/2dc98cdb953018d17da57a1aee527449ae3a36df) | Provides a 3D scene graph, glTF loading and WebGL/WebGPU rendering implementations. | AVAILABLE WHEN NEEDED | Consider at the web rendering or preview boundary. Verify BrowserTanx dependencies first. |
| [Phaser · `b7a2fd61`](https://github.com/phaserjs/phaser/commit/b7a2fd61891e8ee284ef0dea3692a18b68ebe7e7) | Provides 2D browser scenes, input, asset loading and game loop abstractions. | AVAILABLE WHEN NEEDED | Use for a future 2D web title or standalone test scene. |
| [Rapier · `475caa3f`](https://github.com/dimforge/rapier/commit/475caa3ff4646fd9a796b67d14116256f4962bc7) | Provides 2D and 3D rigid bodies, collision, queries and joints. Builds have distinct deterministic options. | DEFERRED | Keep as a future physics option with separate compatibility and determinism tests. |

## Asset generation and creative production

| Repository | Verified scope at reviewed source | Status | Portfolio decision |
| --- | --- | --- | --- |
| [TRELLIS.2 · `75fbf018`](https://github.com/microsoft/TRELLIS.2/commit/75fbf0183001ed9876c8dbb35de6b68552ee08bd) | Image-to-3D with geometry and textured material generation. Published weights have a separate model card. | DEFERRED | Defer on current hardware. Upstream reference requires NVIDIA CUDA and at least 24 GB VRAM. |
| [Blender Skills · `904f095d`](https://github.com/arjun988/blender-skills/commit/904f095d8f36a6e72adaebb08d07f884a074743d) | Provides modeling, materials, animation and export capability references for Blender via skills and an optional MCP workflow. | AVAILABLE WHEN NEEDED | Consider one focused modeling or export skill. Keep Asset Lab checks authoritative. |
| [pixelfx · `5294518c`](https://github.com/patch-gg/pixelfx/commit/5294518ce7c72e48b6100a744596e0acf57f2826) | Provides runnable browser pixel-art effect examples and a skill for authoring new effects with project conventions. | AVAILABLE WHEN NEEDED | Useful as an independently licensed reference for optional browser FX. |
| [ACE-Step 1.5 · `ca1e85fe`](https://github.com/ACE-Music/ACE-Step-1.5/commit/ca1e85fe9430179831e6bc6be790c332190a3866) | Offers locally generated music from text and other music-editing modes with Gradio and API paths. Upstream documents AMD ROCm, Intel XPU and CPU routes. | HIGH-PRIORITY POC | Consider a local benchmark only if appropriate weights are already available and approved. |

## Testing and modernization

| Repository | Verified scope at reviewed source | Status | Portfolio decision |
| --- | --- | --- | --- |
| [Playwright · `2cfa0bc6`](https://github.com/microsoft/playwright/commit/2cfa0bc6777a4b385a39d02c398738c850f03602) | Automates Chromium, Firefox and WebKit with assertions, screenshot baselines, traces and headless runs. | HIGH-PRIORITY POC | Use for a small web-only smoke and screenshot pilot. |
| [Universal Modder · `a34eae75`](https://github.com/rehan-remade/universal-modder/commit/a34eae75732d7fd5e7810abde188063e72829525) | Implements local install fingerprinting, selected format and media tools, backup/diff, Windows capture/input and a publish checker. Engine playbooks route to external tools. | DEFERRED | Archive research patterns. Defer its runtime, Windows automation and hosted AI integration. |

See the [Universal Modder assessment](UNIVERSAL-MODDER.md) for the source-level evaluation, and the [portfolio overview](README.md) for all other capabilities.
