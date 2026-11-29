# MOD-009 complete vehicle replacement

The complete Scout-01 and diagnostic packages use the MOD-008 late geometry hook. They target the healthy M1A1 within the stock tank draw. The translated code keeps the original descriptor, LOD selection, material prefix, live model-view matrices and queue. Replacement uses original RDRAM bank reservations with a separate cache entry for each component. Gameplay, collision, movement, timing, firing and conditional effects follow the original paths. Support is opt-in. The package must validate with all four meshes present. Invalid packages, disabled components, incompatible passes, ambiguous geometry pointers and arena failures use original geometry for the affected draws. The damaged state remains stock.

| Slot | Component | Matrix and state |
| --- | --- | --- |
| 0 | Turret, barrel and muzzle tip | Part type 1 uses the original turret matrix. The M1A1 definition's turret offset is zero. Its healthy list has no separate barrel slot, so these authored pieces share the live turret rotation. |
| 1 | Hull and front plate | Part type 0 uses the hull matrix. |
| 2 | Left track | Part type 2 uses the hull matrix and `scrollL` in its two-command prefix. |
| 3 | Right track | Part type 3 uses the hull matrix and `scrollR` in its two-command prefix. |

These associations come from the healthy part table in `80122384_gameplay_definition_data.c` and its dispatch in `8009299C.c`. Draw prefixes still carry the stock scroll state. Neutral color ignores the tread texture, so scrolling is not visible on the independent tracks. Neutral shading gives the turret, hull and tracks different gray values and restores the combiner, geometry mode and other mode after the draw. Original depth behavior is retained. Wedge and box comparison modes remain available.

## Artwork and calibration

Native coordinates use signed integer vertex units and a right-handed +Y-up, +Z-forward basis, with +X on the vehicle's left. The original planar movement direction matches the +Z row of the hull yaw rotation. Blender coordinates map through the proper rotation `(x, y, z) → (x, z, -y)`. The Scout generator's symmetric track node labels follow Blender position signs, so the converter binds the actual positive and negative X positions to the game's verified left and right draw slots. The two tracks establish a shared horizontal scale, Z midpoint −3 and floor Y=0. The hull starts at Y=3 and meets the turret across Y=26–27. The turret and barrel share a fitted height and longitudinal scale, with the authored pivot removed in the horizontal plane so the game turns them around its zero-offset pivot. This calibration retains shared alignment while setting component heights appropriate to their roles.

| Scout component | Native bounds XYZ | Vertices / triangles |
| --- | --- | --- |
| Hull | `[-29,3,-71]..[29,27,65]` | 16 / 24 |
| Turret with barrel | `[-19,26,-28]..[19,43,84]` | 24 / 36 |
| Left track | `[23,0,-73]..[33,15,67]` | 8 / 12 |
| Right track | `[-33,0,-73]..[-23,15,67]` | 8 / 12 |

`assets/demo/scout-vehicle` is reproducible from the independent Scout-01 GLB using Blender and `tools/convert_scout_vehicle.py`. `assets/demo/diagnostic-vehicle` is reproduced by the same script with `--diagnostic` and has fewer boxes to make motion and component fit easier to isolate. Both use `BTGA-VEHICLE 1` in `vehicle.txt`, four named `.hull` streams, and a companion `vehicle.json` with bounds, source nodes, pivot and slot mapping. Each stream fits one 32-vertex, 60-triangle batch. The converter validates indices, quantization, closure and winding and rejects larger components. The original independent Scout-01 GLB and preview remain the portable editable-art reference, with the generation script as source. No extracted artwork is part of either package.

## Local build and validation

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin
git switch --track origin/feature/mod-009-complete-vehicle-replacement
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build
'
bash tools/modernized_local.sh validate-vehicle
bash tools/modernized_local.sh capture-vehicle scout all
bash tools/modernized_local.sh analyze-vehicle scout all
```

If a local replacement diagnostic manifest is missing, regenerate it with `bash tools/modernized_local.sh export M1A1` from the existing private extraction, or use `play-vehicle scout all` to play without capture. In the first mission, view the vehicle at several headings, drive and reverse, rotate the turret through a wide sweep, fire, and observe the half-health transition. Expect a neutral gray recognizable vehicle with contrasting tracks and a barrel that moves with the turret. Confirm all four slots submitted, and check turret centering, track side placement, collision and foreground seams before accepting the artwork.

Use `capture-vehicle diagnostic all` if the Scout silhouette makes alignment unclear. Select `hull`, `turret`, `tracks`, `left_track`, or `right_track` to isolate a problem. The original baseline is `compare-hull original none`. Logs under `~/Projects/BattleTanx-Modernized/diagnostics` use `M1A1-mod009-ART-PART-play.log` or `-capture.log`. Capture also produces `-capture.jsonl` and `-summary.json`. The summary distinguishes sampled original draw inputs, prepared routes and actually submitted component geometry. It records per-component bounds, LOD distribution, queue matrices and banks. Runtime stage failures report a bounded fallback reason. Set `BTGA_MODEL_CAPTURE_DELAY=900` if the initial samples end before active gameplay. Queue submission alone cannot establish visual alignment.

`bash tools/modernized_local.sh convert-scout-vehicle` regenerates the package in `~/Projects/BattleTanx-Modernized/independent-art/scout-vehicle`. Pass its directory to `validate-vehicle`, or run it with `BTGA_REPLACEMENT_VEHICLE=/absolute/package/path bash tools/modernized_local.sh play`. `bash tools/modernized_local.sh archive` copies the independent packages, Scout-01 GLB, preview, source, converters and notes into the existing BrowserTanx reference archive. Crossover remains gated on coherent physical rendering.

## RUNTIME-001 window closure

The owner reproduced exit 139 when manually closing the window with original rendering, replacement and capture disabled, as well as in replacement modes. All four reported profiles remained playable. The process exit status belongs in the shutdown result. The review traced `SDL_QUIT` to `ultramodern::quit()`, renderer-thread `Context::shutdown()` to RT64 `Application::end()`, and SDL window/audio cleanup after `recomp::start()` returns. The source and current logs do not locate the fault or establish whether it is inherited. No shutdown patch is justified yet. The MOD-008 `build-debug` and `debug-hull original none` commands remain available for an isolated failing-thread stack.
