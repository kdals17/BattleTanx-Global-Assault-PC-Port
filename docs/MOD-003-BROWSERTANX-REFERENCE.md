# BrowserTanx gameplay and model reference

This is a source-backed reference catalog for an independent browser implementation. Names, proportions, and behaviors from the original game are reference information; original geometry, textures, audio, and other commercial assets stay private.

The source-defined records are M1A1, MOTOTANK, GOLIATH, FLP-E TANK, HOVERTANK, RATTLER, RHINO, M-2 HYDRA, INFERNO, MARKSMAN, HORNET, ATTACK BOAT, TANK_BOSS_A, TANK_BOSS_B, and TANK_BOSS_C. These are source labels. Their player-facing names and class semantics need separate verification.

| Topic | Source | Current finding | Confidence |
| --- | --- | --- | --- |
| Vehicle inventory | `src/code/gameplay/80122384_gameplay_definition_data.c` via `tools/export_tank_model.py` | Fifteen source-defined vehicle records, each with healthy and damaged part lists | Verified structure |
| Model association | `tools/export_tank_model.py` and extracted common-world metadata | Part type and model slot link to a common-world model, LOD parts, and draw references | Source-backed; individual results need local export |
| Turret hierarchy | `src/code/unknown/8009299C.c` | Part types 1, 11, 12, and 18 use turret yaw; other types use the hull transform | Source-backed interpretation |
| Track presentation | `src/code/unknown/8009299C.c` | Part types 2 and 3 use track scrolling commands | Source-backed interpretation |
| Damage presentation | `src/code/gameplay/80122384_gameplay_definition_data.c` | Separate healthy and damaged component lists | Verified structure; transition timing unresolved |
| Conditional effects | `src/code/unknown/8009299C.c` | Shield or flash and player-color overlays use separate parts | Source-backed interpretation |
| Camera | `src/code/gameplay/80121CC0_gameplay_camera_data.c`, `src/code/gameplay/800A8A78_camera_view_select.c` | Preset banks and per-unit camera state exist | Verified structure; exact tuning unresolved |
| Movement | `src/code/gameplay/800DB6F0_track_angle_unit.c` | Position update uses speed, yaw, pitch and a shared time factor | Source-backed; vehicle tuning unresolved |
| Pickups, HUD, radar, health | gameplay and frontend source under `src/code/` | Values and behavior have not yet been normalized into portable specifications | Unresolved |

The private `vehicle-catalog.json` records each vehicle's associated model bounds, turret pivot, warnings, and unresolved count after local batch export. Transfer only measurements and independently authored replacement assets after reviewing rights. `assets/demo/scout-01.glb` and its manifest are immediate BrowserTanx transfer candidates. Its scale is arbitrary and does not establish original tank dimensions.
