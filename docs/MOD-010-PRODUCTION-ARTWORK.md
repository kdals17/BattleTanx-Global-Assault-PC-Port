# MOD-010 production artwork

The owner physically observed all four MOD-009 components during gameplay. The supplied capture observed 128 draws and prepared 128 routes, with 16 sampled submissions across 25 render generations. It showed independent turret rotation, shared track and hull transforms, and all three graphics banks. Those samples establish the architecture used here. Scout-01 V2 still needs owner validation for precise fit, damage fallback and longer play.

## Runtime geometry and materials

The pinned RT64 F3DEX2 handler decodes the vertex count and end slot in each VTX command. RT64's RSP storage can hold more vertices than the stock geometry inventory uses. This implementation retains the established 32-slot load size and reloads slots starting at zero between batches. It partitions in original triangle order, remaps indices locally and duplicates an edge vertex when another batch needs it. The writer and a separate ROM-free decoding test check the position and index order of every triangle. The runtime validates the generated list before publishing the graphics arena cursor, including load spans and alignment, triangle words, batch state, restores and termination.

The opt-in adapter still uses the original descriptor, LOD, component matrices and late geometry hook. The header and four required streams load as a unit before a package can activate. Version 1 position-only files continue to load. Version 2 files start with `BTGA-MESH 2`, followed by vertex and triangle counts, signed integer XYZ and RGB8 per vertex, then zero-based triples. Hard bounds are 256 source vertices, 384 triangles, 32 loads and 16 KiB of staged geometry per component. The whole package can reserve up to 32 KiB including empty guard lists, within the stock 64 KiB bank. The converter applies lower configurable profiles. Pressure from other draws can still cause individual component fallback. Neither gameplay nor the stock damage path depends on artwork loading.

The colored route uses the existing scoped shade combiner. Blender base colors are baked to RGB8. The writer modulates them with deterministic shading derived from area-weighted normals and the component lightness. A material boundary splits vertices where necessary. The portable profile keeps separate Blender materials, while native material regions become per-vertex colors. The orange details are authored accents. There is no live faction color remapping. Native texture binding requires reliable restoration of tile, texture and TMEM state across the original material queue. No new native texture, PBR, metallic, or normal-map path is shipped. Inherited shading remains available for the legacy comparison.

## Profiles and shipped artwork

| Asset or profile | Geometry | Batches | Shared arena use |
| --- | --- | --- | --- |
| Diagnostic | Existing explicit box vehicle, for isolation | One per component | Small stock diagnostic budget |
| Scout-01 V1 | 56 vertices, 84 triangles | 4 | Existing single-batch baseline |
| V2 standard | 224 source vertices, 408 triangles | 10 | 8,464 bytes |
| V2 enhanced | 432 source vertices, 768 triangles | 16 | 14,976 bytes |
| V2 portable | 800 Blender mesh vertices, 1,328 triangles and five materials | Portable GLB | Native budget does not apply |

Standard caps each component at 128 vertices, 160 triangles and 12 batches. Enhanced uses the hard source/index caps. Counts are geometry measurements, and frame rates require physical measurement. GLB accessor counts may be higher because the exporter splits normals and material boundaries. Both native reports record uploads including duplicate batch vertices, exact per-component bytes, colors and bounds. Some bevel faces collapse at integer resolution on both tracks. The converter removes only zero-area faces, revalidates closure and reports the counts. The production paths retain the known coordinate basis and separately configured M1A1 fit. Runtime materials and geometry use the same four slots as MOD-009.

The independent V2 design adds teal chamfered armor, contrasting ceramic and orange identification panels, a shaped turret, hatch, rail and wheel details. Its GLB also contains the grille, antenna, hub caps and tread cleats. The portable manifest records hierarchy, pivot, axes, palette and provenance. The Blender generator produces an editable scene, GLB and color preview. The versioned archive ships the generation source and GPL-3.0 terms in COPYING.

## Generic conversion contract

An independent GLB must have `hull`, `turret`, `left_track`, `right_track` and `turret_pivot` nodes. The axes after Blender import are +Z up and −Y forward. The native map is `(x,y,z) → (x,z,-y)`, with +X left. The two named base tracks define the horizontal scale and center. Use `front_plate`, `barrel`, and `barrel_tip` for optional attachments. Use `ROLE__standard_*` or `ROLE__enhanced_*` for extra native geometry. The barrel and turret attachments are baked from world space relative to the authored horizontal pivot and then driven by the original runtime turret matrix. Keep portable-only meshes outside those names. Keep components closed and outward-wound. The converter rejects degenerate inputs that fail closure after quantization and rejects profiles that exceed the configured budgets. Portable materials may have textures. Native output bakes base colors and reports ignored image textures. The dimensions in `assets/profiles/m1a1.json` are integration settings. The runtime replacement target remains the healthy M1A1.

## Owner workflow

From Bazzite:

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin
git switch --track origin/feature/mod-010-production-artwork-pipeline
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build
'
bash tools/modernized_local.sh preview-artwork
bash tools/modernized_local.sh validate-artwork
bash tools/modernized_local.sh capture-artwork enhanced all
bash tools/modernized_local.sh summarize-artwork enhanced all
bash tools/modernized_local.sh bundle-diagnostics enhanced all
```

Use `standard` for a lower-complexity comparison or `play-artwork enhanced all` to launch without capture. Start with the bundled files. Check the first mission at several headings, sweep the turret, verify each wheel set follows the hull, and reach the damaged state. Expect teal armor, cream and orange accents, and dark tracks. Compare V1 if you see a regression. RUNTIME-001 remains a separate window-close fault. Record process exit independently of the visual result.

Compact text prints by default. The diagnostic directory receives `M1A1-mod010-v2-PROFILE-PART-summary.txt` and `-summary.json`, plus the log and capture. `summarize-artwork enhanced all --verbose` prints detailed JSON on demand. Upload the generated ZIP directly for review. The bundle admits only the matching UTF-8 log and summaries. It leaves out the raw capture, screenshots, cores, ROM and artwork files.

To regenerate and validate independently, or convert another compatible GLB:

```bash
art="$HOME/Projects/BattleTanx-Modernized/independent-art"
bash tools/modernized_local.sh generate-artwork "$art/scout-v2"
bash tools/modernized_local.sh convert-artwork "$art/scout-v2/scout-01-v2.glb" enhanced "$art/scout-v2-enhanced"
bash tools/modernized_local.sh validate-artwork "$art/scout-v2-enhanced"
BTGA_ARTWORK_PACKAGE="$art/scout-v2-enhanced" bash tools/modernized_local.sh play-artwork enhanced all
bash tools/modernized_local.sh archive-artwork
```

The converter accepts an optional fifth positional argument for a different calibration JSON. The archive writes `browsertanx-reference/01-models/MOD-010` once, including V1 and V2 GLBs and previews, V2 native profiles, manifests, calibration, converters, generation source, and provenance. Existing archived versions remain available. Formal BrowserTanx crossover still requires owner and ChatGPT review after physical validation.
