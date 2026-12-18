# Rampart MBT-9 delivery and acceptance

**Status** — Awaiting a reviewed, independently authored design from Claude's Tripo-Asset-Lab. This checkpoint authorizes documentation only. Keep originals and intermediate files in the private lab. No generation, service calls, uploads or replacement deployment are part of this change.

## Delivery

Provide a self-contained, uncompressed GLB, its SHA-256, editable source revision, exporter and validator versions, validation report, author and rights record, a scale and orientation note, and reviewed neutral front, side, rear, top and three-quarter views. Include an articulation preview and record the source of every material. Exclude commercial game extracts, collision proxies, cameras, lights and unrelated geometry from the delivery mesh. Keep the original scene separately.

Use the existing [vehicle importer](../tools/import_vehicle_artwork.py) and [enhanced converter](../tools/convert_vehicle_artwork.py). A single static mesh cannot satisfy this contract. Supply four separately addressable mesh roles and a reviewed `turret_pivot` transform. With different mesh names, provide a JSON sidecar with exactly the four role keys under `roles`. Each value is a mesh node name or nonempty list of names. Assign each mesh once. Optional `forward` accepts `-Y`, `+Y`, `-X` or `+X` in Blender space. Optional `pivot` is a finite three-number Blender world position. Require explicit pivot review even when the importer can infer a bounds center.

| Native slot | Role | Required fit in existing calibration |
| --- | --- | --- |
| 0 | `turret` | Separate rotation about the supplied center, fitted height 26–43 and forward limit 84 |
| 1 | `hull` | Body follows the existing chassis transform, fitted height 3–27 |
| 2 | `left_track` | Entirely on native positive X, height 0–15 |
| 3 | `right_track` | Entirely on native negative X, height 0–15 |

Blender +Z up and −Y forward map to native +Y up and +Z forward. Native left is +X. The [existing profile](../assets/profiles/m1a1.json) fits both track groups to outer X magnitude 33, length 140 and longitudinal center −3. The converter uses horizontal pivot offsets for the turret and separate height fits for each component. Review final proportions after calibration.

## Import and review gates

1. Run glTF validation and inspect the node inventory, axes, finite transforms, winding, UVs, material assignment and pivot. Reject missing roles, reversed tracks, thin open shells, non-finite geometry and unreviewed extras. Review any decimation above 320 source triangles per role. Embedded base color becomes opaque quantized RGB. PBR, alpha blending, normal maps and live texture sampling are outside this route.
2. After integer rounding and color splits, require closed outward-wound geometry, nonzero volume, valid indices and surviving triangles. Inspect removed degenerate faces and bounds. Each role is limited to 256 unique position/color vertices, 384 triangles, 32 batches of up to 32 vertices and 16 KiB of staging. Combined staging must fit 32 KiB. Verify the actual converter reports.
3. After delivery approval, use `bash tools/modernized_local.sh import-artwork FILE.glb ROLES.json ISOLATED_CACHE` in a dedicated private cache. The importer updates that cache's `current` link. Inspect `import.json`, `vehicle.json`, the `BTGA-VEHICLE 1` marker in `vehicle.txt` and the four `BTGA-MESH 2` role files named `ROLE.hull`. Verify hashes and require `build-pc-rt64/BattleTanxGA --validate-vehicle ISOLATED_CACHE/current` to exit 0. An importer pass alone gives no retail approval.
4. Only after integration review, compare stock and candidate at matching camera poses and headings. Confirm all four actual submissions, ground contact, turret sweep, track alignment, seams, colors, depth, edge visibility at 4:3 and 16:9, LOD transitions and the existing damaged-state fallback. Check original handling, collision boundaries, hit detection, damage, objectives and simulation timing. Restrict the change to the existing visual substitution path. Require no unrelated substitutions or arena violations.
5. Repeat the [shutdown and performance gates](BT-MOD-018.md) and obtain owner visual and gameplay approval. Keep the default launch on original geometry. Revert the test by selecting `original` with no replacement environment overrides. Any persistent difference in gameplay or unexplained pacing loss blocks promotion.
