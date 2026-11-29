"""ROM-free checks for the local M1A1 inspection exporter."""

import json
import struct
import tempfile
import unittest
from pathlib import Path

from tools.export_tank_model import common_model_table, export, m1a1_part_lists, tank_part_lists, tile_state, shifted_coordinate
from tools.model_replacement_diagnostic import summarize


class ExportTankModelTests(unittest.TestCase):
    def test_source_part_lists(self):
        parts = m1a1_part_lists()
        self.assertEqual(len(parts["healthy"]), 7)
        self.assertEqual(len(parts["damaged"]), 7)
        self.assertEqual(parts["healthy"][0], {"type": 0, "model_slot": 1})
        self.assertEqual(parts["damaged"][0], {"type": 0, "model_slot": 15})
        self.assertIn("MOTOTANK", tank_part_lists())

    def test_render_tile_origin_and_shift(self):
        set_tile = (0xF5000000, (1 << 24) | 2)
        set_size = (0xF2000000 | (8 << 12) | 4, (1 << 24) | (124 << 12) | 124)
        pool = struct.pack(">IIII", *set_tile, *set_size)
        tile = tile_state(pool, 0, len(pool))
        self.assertEqual(tile["uls"], 2)
        self.assertEqual(tile["ult"], 1)
        self.assertEqual(tile["shift_s"], 2)
        self.assertEqual(shifted_coordinate(8, tile["shift_s"]) - tile["uls"], 0)

    def test_export_preserves_components_and_reports_missing_slots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            extracted = root / "extracted"
            (extracted / "worlds/common_world").mkdir(parents=True)
            (extracted / "reports").mkdir()
            table = [0xFFFF] * 0x107
            table[1] = 0
            definition = b"\x00\x00" + struct.pack(">263H", *table)
            world = {
                "placements": [{"definition_offset": 0}],
                "definitions": [{"offset": 0, "raw_hex": definition.hex()}],
                "models": [{"first_part": 0, "part_count": 2, "min_x": 0, "max_x": 10}],
                "parts": [
                    {"first_reference": 0, "reference_count": 1},
                    {"first_reference": 1, "reference_count": 1},
                ],
                "references": [{
                    "geometry_offset": 32, "geometry_size": 88,
                    "state_offset": 4, "state_size": 16,
                    "texture_offset": -1, "texture_size": -1,
                }] * 2,
            }
            geometry = {"chunks": [{
                "pool_offset": 32, "size": 88, "status": "exact",
                "vertices": [
                    {"offset": 0, "position": [0, 0, 0], "st": [0, 0], "normal": [0, 0, 127], "alpha": 255},
                    {"offset": 16, "position": [10, 0, 0], "st": [32, 0], "normal": [0, 0, 127], "alpha": 255},
                    {"offset": 32, "position": [0, 10, 0], "st": [0, 32], "normal": [0, 0, 127], "alpha": 255},
                ],
                "triangles": [[0, 16, 32]],
            }]}
            (extracted / "worlds/common_world/world.json").write_text(json.dumps(world))
            (extracted / "reports/geometry.json").write_text(json.dumps(geometry))
            (extracted / "reports/world-textures.json").write_text(json.dumps({"textures": []}))

            self.assertEqual(common_model_table(world)[1], 0)
            result = export(extracted, root / "output")
            self.assertEqual(result["components"][0]["component"], "hull_or_attachment")
            self.assertEqual([mesh["lod"] for mesh in result["components"][0]["meshes"]], [0, 1])
            self.assertTrue(result["warnings"])
            self.assertIn("f 1/1/1 2/2/2 3/3/3", (root / "output/M1A1.obj").read_text())
            evidence = summarize(result)
            self.assertEqual(len(evidence["healthy_lod0_references"]), 1)
            self.assertEqual(evidence["healthy_lod0_references"][0]["model_slot"], 1)


if __name__ == "__main__":
    unittest.main()
