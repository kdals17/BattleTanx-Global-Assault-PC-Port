"""ROM-free checks for the local M1A1 inspection exporter."""

import json
import struct
import tempfile
import unittest
from pathlib import Path

from tools.export_tank_model import common_model_table, export, m1a1_part_lists


class ExportTankModelTests(unittest.TestCase):
    def test_source_part_lists(self):
        parts = m1a1_part_lists()
        self.assertEqual(len(parts["healthy"]), 7)
        self.assertEqual(len(parts["damaged"]), 7)
        self.assertEqual(parts["healthy"][0], {"type": 0, "model_slot": 1})
        self.assertEqual(parts["damaged"][0], {"type": 0, "model_slot": 15})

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
                "models": [{"first_part": 0, "part_count": 1, "min_x": 0, "max_x": 10}],
                "parts": [{"first_reference": 0, "reference_count": 1}],
                "references": [{
                    "geometry_offset": 32, "geometry_size": 88,
                    "state_offset": 4, "state_size": 16,
                    "texture_offset": -1, "texture_size": -1,
                }],
            }
            geometry = {"chunks": [{
                "pool_offset": 32, "size": 88, "status": "exact",
                "vertices": [
                    {"offset": 0, "position": [0, 0, 0], "st": [0, 0], "normal": [0, 0, 127]},
                    {"offset": 16, "position": [10, 0, 0], "st": [32, 0], "normal": [0, 0, 127]},
                    {"offset": 32, "position": [0, 10, 0], "st": [0, 32], "normal": [0, 0, 127]},
                ],
                "triangles": [[0, 16, 32]],
            }]}
            (extracted / "worlds/common_world/world.json").write_text(json.dumps(world))
            (extracted / "reports/geometry.json").write_text(json.dumps(geometry))
            (extracted / "reports/world-textures.json").write_text(json.dumps({"textures": []}))

            self.assertEqual(common_model_table(world)[1], 0)
            result = export(extracted, root / "output")
            self.assertEqual(result["components"][0]["component"], "hull_or_attachment")
            self.assertEqual(len(result["components"][0]["meshes"]), 1)
            self.assertTrue(result["warnings"])
            self.assertIn("f 1/1/1 2/2/2 3/3/3", (root / "output/M1A1.obj").read_text())


if __name__ == "__main__":
    unittest.main()
