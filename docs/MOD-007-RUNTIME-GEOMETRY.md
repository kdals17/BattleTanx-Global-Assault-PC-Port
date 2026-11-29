# MOD-007 runtime geometry isolation

The cinematic screenshot shows neutral white wedges beneath the original turrets, with dark breaks along the lower sides. The gameplay screenshot shows the near wedge stretching down the view, with irregular seams on it and another replacement vehicle. The large background object has no confirmed association with replacement geometry. Compare the same scene in original rendering before attributing it.

The owner's completed original geometry lists span `[-33,0,-74]..[33,31,68]`. The replacement spans `[-33,0,-73]..[33,30,71]` and produced 8 vertices and 12 triangles in the supplied queue logs. These measurements make another global scale change unjustified. The supplied identity matrices and translations are early cinematic observations. Later owner-side captures must establish what's happening during active play.

## Comparison modes

| Mode | What changes | How to read a visual difference |
| --- | --- | --- |
| `original` | Stock rendering with read-only capture | Establishes the camera, tracks, overlays, background objects and precise problem view. |
| `descriptor` | Copies the original 16-byte hull descriptor to the graphics arena. All original LOD and part pointers are retained. | A difference implicates the substitution hook or descriptor handling before geometry encoding. |
| `relocated` | Rebuilds supported original VTX/TRI1/ENDDL streams in the arena, including vertex data and rebased VTX pointers. Preserves every original part and material pointer. | If the descriptor looks clean and relocation does not, investigate relocation and arena consumption. If relocation also looks clean, focus on authored geometry and per-part state. |
| `inherited` | Uses the calibrated wedge with the original first reference's material per LOD. | Compare with neutral using the same geometry and camera. |
| `neutral` | Uses that wedge with MOD-006's scoped neutral state. | A state-dependent difference narrows the investigation to shading, culling or alpha. Shared defects warrant checking the authored shape against the tracks, overlays and camera. |
| `box` | Uses a closed independent 48 × 26 × 94 box with neutral state and extra track clearance. | A clean box narrows the defect to wedge shape or fit. The box changes both topology and clearance, so it cannot distinguish those by itself. |

The relocated control reads only live resources. It keeps its plan in process memory, copies into the active arena, and records addresses and matrices only. The leaf-list whitelist matches the repository's geometry inventory. Segment-dependent vertex pointers, nested lists, unsupported commands, bad indices, or a plan over the budget keep original rendering. Check for a nonzero `replacement_draw_count` plus `relocated_geometry` queue samples before interpreting this comparison. No authored mesh was rescaled.

## Transforms and lifetime

`func_800AE184` receives the original floating object matrix and selects LOD per view. The descriptor substitution changes the model argument, with the matrix and view mask passed through. `func_8007B1F0` converts and caches the object matrix as split signed 16.16 words in the graphics buffer. `func_8007B65C` selects the viewport and projection, emits the model-view load as needed, then queues texture, palette and geometry calls. The queue sample decodes the last same-generation model-view load emitted by `func_8007AC34` for a recognized geometry pointer. It may associate a shared original C pointer with another draw. It does not read the final RT64 projection, detect subsequent nested-list overrides, or identify the player tank.

The allocator resets the cursor and rotates three banks in `func_8007B03C`. A stride of 300 visits the same bank phase, explaining the owner log's repeating bank without implying an overwrite. Queue sampling now uses a minimum stride of 301 and reports the bank. Within one generation the authored replacement shares its immutable vertex bytes across eligible instances, and each queue item supplies its own matrix. RT64 interprets the display list in `send_dl`, copies vertex data at `RSP::setVertex` and signals SP completion afterward. A CPU submission record establishes what was queued. It cannot prove that no bank write happened between queueing and interpretation. There was no source-proven stale-data or transform defect to patch.

The wedge is closed with outward winding. Its seam positions can be compared to original tracks and other retained passes using the box and relocation controls. Neutral state still saves and restores geometry, combiner and other mode around the authored draw. The box does not change that path. Depth and model transforms still follow the original render setup.

## Owner run

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin
git switch --track origin/feature/mod-007-runtime-geometry-isolation
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build
'
```

The build regenerates translated code because MOD-007 adds the queue matrix hook. Run the same short first-mission route after each launch. Leave the introductory scene at a similar time on each run. The capture delay is measured from the first matching draw and applies to both capture stages. Adjust it based on how long it takes to enter the mission.

```bash
for mode in original descriptor neutral; do
  BTGA_MODEL_CAPTURE_DELAY=900 bash tools/modernized_local.sh compare-hull "$mode" || break
  bash tools/modernized_local.sh analyze-hull "$mode" || break
done
```

If the descriptor matches original and neutral still shows the issue, run the remaining controls. If the descriptor already differs, capture that mismatch first and skip the alternate authored materials for now.

```bash
for mode in relocated inherited box; do
  BTGA_MODEL_CAPTURE_DELAY=900 bash tools/modernized_local.sh compare-hull "$mode" || break
  bash tools/modernized_local.sh analyze-hull "$mode" || break
done
```

The helper uses the existing local M1A1 `replacement-diagnostic.json`. If it is absent, `bash tools/modernized_local.sh export M1A1` regenerates it from the owner's established private extraction. Each mode writes `M1A1-mod007-MODE.log`, `M1A1-mod007-MODE-capture.jsonl` and `M1A1-mod007-MODE-summary.json` in the diagnostics directory. The summary includes distinct early, middle and late hull matrices where available, observed LOD bounds, and up to 12 queue samples. For a short follow-up share the compact summaries and comparable screenshots only. Keep the ROM, extracted and relocated assets private.

`bash tools/modernized_local.sh archive` copies the original Scout-01 artwork, wedge and box, conversion tooling and integration notes to the BrowserTanx reference archive. Physical stability still gates transfer into BrowserTanx.
