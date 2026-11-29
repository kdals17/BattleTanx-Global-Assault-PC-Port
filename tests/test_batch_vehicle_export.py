"""ROM-free checks for the source-defined vehicle inventory."""

import unittest
import tempfile
from pathlib import Path

from tools.export_tank_model import tank_part_lists
from tools.batch_vehicle_export import input_fingerprint


class BatchVehicleExportTests(unittest.TestCase):
    def test_all_source_defined_vehicles_have_both_states(self):
        vehicles = tank_part_lists()
        self.assertEqual(len(vehicles), 15)
        for name, states in vehicles.items():
            with self.subTest(name=name):
                self.assertTrue(states["healthy"])
                self.assertTrue(states["damaged"])
                self.assertTrue(all(part["model_slot"] >= 0 for parts in states.values()
                                    for part in parts))

    def test_fingerprint_changes_with_extracted_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("worlds/common_world/world.json", "reports/geometry.json",
                         "reports/world-textures.json", "world-pools/state/pool.bin"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"original")
            first = input_fingerprint(root)
            (root / "world-pools/state/pool.bin").write_bytes(b"modified")
            self.assertNotEqual(first, input_fingerprint(root))


if __name__ == "__main__":
    unittest.main()
