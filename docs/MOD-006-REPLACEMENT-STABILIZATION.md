# MOD-006 replacement stabilization

MOD-005 physically established hull substitution. The four owner screenshots establish the size problem and show why the scaled result needs a controlled retest.

| Evidence | What is visible |
| --- | --- |
| 01 | An oversized foreground hull fills most of the lower view. A wall, turret and HUD remain visible. |
| 02 | A gray surface obscures nearly the whole 3D viewport. The HUD still renders over it. |
| 03 | The owner's coordinate fit yields recognizable cinematic wedges below original turrets. Several hulls have dark faces or gaps. |
| 04 | A broad gray surface extends toward the gameplay camera, with disjoint shapes near the player and another vehicle. A displaced-looking shape at upper left has no established draw identity. |

The original wedge measured 250 × 150 × 340 native units. The measured healthy hull was 66 × 30 × 144. The new bundled wedge reproduces the owner's axis fit exactly, including the Y floor at zero and Z midpoint at −1. The improvement in image 03 confirms that this mismatch matters. Image 04 leaves open which draw produced each apparent stray polygon. Perspective and near-plane clipping, per-LOD bounds, inherited state, matrix differences, and reuse before interpretation remain hypotheses.

## Encoding and draw state

The RT64 source pinned at `23cab603c4f9f4a8b369b38e036f1aa484603878` confirms F3DEX2 fields in `rt64_gbi_f3dex2.cpp` and the 16-byte word-swapped vertex structure in `rt64_rsp.h`. The native writer's XYZ, vertex-load fields, triangle shifts and ENDDL opcode agree with that decoder. ROM-free tests independently unpack bytes with the N64 XOR-3 mapping and compare every authored XYZ and triangle. The shipped wedge has consistently outward faces and paired edges. The tests exercise 8-byte DMA alignment, exact allocation size, bank boundaries, a corrupted index, and a missing state pop. There is no verified triangle-bit or byte-order defect to rewrite.

The adapter keeps the live object's matrix and renderer-selected LOD through the translated draw. It now allocates exactly the required slots in the game's three-bank graphics arena and validates list shape, termination, vertex span, bank association and decoded bounds when logging submissions. Cache keys include the RDRAM instance and graphics generation. The original allocator advances its bank at `func_8007B03C`, and the pinned RT64 HLE path copies vertex data into its workload during display-list interpretation. The owner logs show calls in adjacent banks. Those facts do not establish when the renderer consumed each bank under gameplay load.

MOD-005 supplied the same upward normal for every vertex and inherited each first reference's material. RT64 interprets the last vertex word as RGB or signed normals according to the geometry mode. Texture, lighting and alpha-test differences can therefore change the same geometry's appearance. MOD-006 defaults to a neutral RT64 vertex shade with explicit back-face culling. It disables lighting, texture generation and alpha compare for the wedge, and uses a combiner with no texture input. Scoped state pushes and pops restore combine, geometry and other mode, preserving the original draw's depth, fog and blending setup. The RT64 adapter enables its extended opcode during the task and restores the previous opcode afterward. The game still runs A and B through the original queue. `BTGA_REPLACEMENT_MATERIAL=inherited` provides a controlled comparison using the same calibrated mesh, intentional planar UVs and computed normals. Neither material path changes the simulation matrix.

## Target and artwork

The opt-in draw still checks the runtime slot 1 pointer inside the translated tank draw, so each eligible healthy M1A1 instance can receive the hull. It keeps the original for damaged, translucent, deformed or unsupported draws, bad files and allocation failure. A player-only option would need a verified per-instance owner filter inside that draw scope. The slot lookup alone is shared among instances.

The `MOD005-HULL 1` contract remains compatible with existing files. Native model coordinates use X/Z for the footprint and Y for height. The owner reference bounds define the fit. `tools/calibrate_hull.py` imports an independently authored GLB in Blender, selects one named mesh, applies its object transform and maps Blender `(x,y,z)` to native `(x,z,-y)` before fitting each axis and quantizing. The mapping preserves winding. Native +Z forward is a trial convention to verify with asymmetric artwork. Bounds fitting intentionally normalizes size and placement, so use a component-specific target origin for other models. Scout-01 hull conversion succeeded locally with Blender 4.3.2. Its turret pivot, turret, barrel, tracks and materials remain available in the original GLB and are outside this native substitution. Physical validation of the calibrated wedge comes first.

## Owner validation

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin
git switch --track origin/feature/mod-006-replacement-stabilization
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build
'
bash tools/modernized_local.sh validate-hull
env -u BTGA_REPLACEMENT_HULL bash tools/modernized_local.sh play
bash tools/modernized_local.sh capture-replacement
bash tools/modernized_local.sh analyze-replacement
```

Compare the opening cinematic and first campaign scene. Check hull fit below the turret, visibility while driving away from and toward a building, rotation, transitions through damage, and nearby vehicles. Expect a smaller, neutral gray hull with pixel shading and no retail texture on the wedge. Correct appearance and elimination of stray polygons remain physical tests. Check the neutral and inherited runs at the same camera position if defects recur.

```bash
diagnostics="$HOME/Projects/BattleTanx-Modernized/diagnostics"
BTGA_REPLACEMENT_MATERIAL=inherited BTGA_REPLACEMENT_DIAGNOSTICS=1 \
  BTGA_REPLACEMENT_LOG="$diagnostics/M1A1-inherited.log" \
  bash tools/modernized_local.sh play-replacement
BTGA_REPLACEMENT_LOG="$diagnostics/M1A1-fallback.log" \
  bash tools/modernized_local.sh play-replacement /nonexistent/mod006.hull
bash tools/modernized_local.sh convert-scout-hull
bash tools/modernized_local.sh validate-hull "$diagnostics/scout-01-calibrated.hull"
```

The diagnostic launch writes `M1A1-replacement.log`, `M1A1-replacement-capture.jsonl` and the analyzer's `M1A1-replacement-capture-summary.json` in the diagnostics directory. The log limits validated submission reports to 12 spaced by 300 render generations. It includes arena bank, list and vertex addresses, counts and XYZ bounds. The JSONL includes the selected LOD, object matrix, original descriptor bounds, replacement descriptor address, and a capped scan of original slot-1 vertex loads. The scan follows only direct addresses, stops at branches and reports counts for completed lists and sampled vertices. A zero count means the bounds are unavailable. Set `BTGA_MODEL_CAPTURE_DELAY=300` for another run focused on later gameplay and save prior logs before repeating. Share the relevant screenshot, log and compact summary if the issue persists. The logs contain numeric diagnostics rather than raw geometry.

```bash
bash tools/modernized_local.sh archive
```

The archive receives the independent wedge, Scout-01 GLB, preview and manifest, the generator, converter and documentation. Keep extracted original references and screenshots private. BrowserTanx artwork crossover remains gated by physical confirmation of a stable native replacement.
