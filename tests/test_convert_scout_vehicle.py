import json
import unittest
from pathlib import Path

from tools.convert_scout_vehicle import diagnostic_vehicle, encode, native_axes
from tools.export_tank_model import m1a1_part_lists, tank_turret_pivot


class VehicleConversionTests(unittest.TestCase):
    def test_source_slot_mapping_and_pivot(self):
        lists = m1a1_part_lists()
        self.assertEqual([(p["type"], p["model_slot"]) for p in lists["healthy"][:4]],
                         [(0, 1), (1, 0), (2, 2), (3, 3)])
        self.assertTrue(all(p["model_slot"] >= 4 for p in lists["damaged"]))
        self.assertEqual(tank_turret_pivot("M1A1"), [0, 0, 0])

    def test_axes(self):
        self.assertEqual(native_axes((2, -3, 4)), (2, 4, 3))

    def test_committed_diagnostic_is_reproducible_and_closed(self):
        root = Path(__file__).resolve().parents[1] / "assets/demo/diagnostic-vehicle"
        report = json.loads((root / "vehicle.json").read_text())["components"]
        for name, (vertices, triangles, _) in diagnostic_vehicle().items():
            text, metrics = encode(vertices, triangles)
            self.assertEqual(text, (root / f"{name}.hull").read_text())
            self.assertEqual(metrics["bounds"], report[name]["bounds"])
            with self.assertRaises(ValueError):
                encode(vertices, triangles[:-1])

    def test_rejects_bad_index(self):
        vertices, triangles, _ = diagnostic_vehicle()["hull"]
        with self.assertRaisesRegex(ValueError, "index"):
            encode(vertices, [(-1, 1, 2)] + triangles[1:])
