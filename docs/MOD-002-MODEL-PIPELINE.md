# MOD-002 model pipeline

This workflow uses a verified, owner-supplied USA Rev 0 ROM locally. Extracted meshes, textures, inspection projects, and GLBs made from retail geometry are private reference material. The repository contains only code, documentation, and a synthetic test fixture.

## M1A1 association

The reconstructed gameplay definition bank identifies M1A1 as the first tank. Its healthy and damaged part lists each contain seven `(part type, model slot)` pairs. The common-world loader obtains a 263-entry slot-to-model table from its first placement's object definition at byte offset `+2`. A model selects a range of parts, and each part selects geometry, state, and texture references. `tools/export_tank_model.py` follows this chain using `worlds/common_world/world.json`, `reports/geometry.json`, and `reports/world-textures.json` from the existing extractor. It matches geometry chunks by exact pool offset and size and matches texture previews by texture and state ranges. The exporter leaves unresolved references in its manifest warnings.

Healthy and damaged model lists share some source model slots. Each output mesh name includes health state, part position, rough component class, and reference index. Part types 1, 11, 12, and 18 use the turret transform in the recovered draw routine. Types 2 and 3 use left and right scrolling texture commands consistent with tracks. Other types include hull and attachments; their precise names and animations require local review. The tank definition also holds turret and barrel offsets, dimensions, and radius. The exporter does not apply those runtime transforms to the raw mesh.

OBJ positions and normals come from the existing F3DEX2 geometry inventory. The exporter writes texture coordinates as signed ST divided by 32 and, when a single exact texture preview exists, by the decoded image dimensions. N64 tile origins, wrapping, animated palettes, and render state can change the final appearance. OBJ and GLB inspection results need comparison with gameplay before the UVs or materials are treated as final.

## Local commands

Run from the repository root. Replace the ROM path with the owner's local verified file.

```bash
BTGA_ROM=/absolute/path/to/verified-USA-Rev-0.z64
BTGA_PRIVATE="$HOME/Projects/BattleTanx-Modernized/private-original-assets"
mkdir -p "$BTGA_PRIVATE"
python3 tools/verify_rom.py "$BTGA_ROM"
python3 tools/extract_resources.py "$BTGA_ROM" --output "$BTGA_PRIVATE/extracted"
python3 tools/export_tank_model.py "$BTGA_PRIVATE/extracted" \
  --model M1A1 --output "$BTGA_PRIVATE/models/M1A1"
blender --background --python tools/blender_inspect_tank.py -- \
  --input "$BTGA_PRIVATE/models/M1A1/M1A1.obj" \
  --output "$BTGA_PRIVATE/models/M1A1/M1A1-inspection.blend" \
  --glb "$BTGA_PRIVATE/models/M1A1/M1A1-original-reference.glb"
```

The extractor produces raw and structured files under `extracted/`. The model exporter produces `M1A1.obj`, `M1A1.mtl`, `M1A1.json`, and copied PNG previews under `models/M1A1/`. Blender saves a project with separately named mesh objects and component parents, an inspection camera, and lighting. The optional GLB includes the healthy model state for private inspection. It is derived from original commercial geometry. A BrowserTanx asset intended for distribution needs independently created replacement artwork.

The combined `world-geometry.obj` includes thousands of world chunks from multiple models and can appear overlapped in Blender. The M1A1 exporter selects referenced chunks for its source-defined parts. The inspection project hides the damaged state by default so the two states do not overlap in the initial view. The owner should inspect `M1A1.json` warnings, compare healthy and damaged states, and verify orientation, scale, pivots, UVs, and texture appearance against the running game. A synthetic mesh completed the Blender 4.3.2 import, project save, and GLB export in the cloud. ROM-derived output has not been validated there.

## Native replacement boundary

The translated runtime supplies emulated display lists to RT64 through `Context::send_dl` in `port/pc/recomp/rt64_context.cpp`. The recovered tank draw routine `src/code/unknown/8009299C.c` selects the model parts, while `src/code/render/800AE184_model_lod_draw.c` draws world models. A model-specific visual hook at that boundary is the likely smallest native replacement route. The existing RT64 texture-pack path handles texture replacements only. No native geometry replacement is implemented in this batch. A safe prototype requires locally verified M1A1 model slot identities, transform and pivot conventions, a renderer-compatible geometry submission route, and an original-model fallback. Keep collision, gameplay dimensions, and tank definitions untouched when implementing that prototype.

## BrowserTanx archive

Place technical notes, source references, coordinate conversion findings, and independently created replacement models or GLBs in `~/Projects/BattleTanx-Modernized/browsertanx-reference/`. Keep ROM-derived OBJ, PNG, BLEND, GLB, and raw manifests under `private-original-assets/`. The repository's GPL-3.0 code and the original game's commercial artwork have different rights; do not treat the source license as permission to redistribute extracted artwork.
