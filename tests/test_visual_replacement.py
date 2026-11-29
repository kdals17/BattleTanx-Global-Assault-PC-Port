"""ROM-free checks for replacement package preflight and fallback."""

import json
import unittest
from pathlib import Path

from tools.validate_visual_replacement import glb_document, validate


ROOT = Path(__file__).resolve().parents[1]


class VisualReplacementTests(unittest.TestCase):
    def test_original_demo_package(self):
        directory = ROOT / "assets/demo"
        manifest = json.loads((directory / "scout-01.json").read_text())
        report = validate(manifest, glb_document(directory / "scout-01.glb"))
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["selection"], "replacement_candidate")
        self.assertFalse(report["native_adapter_available"])

    def test_bad_pivot_chooses_original(self):
        directory = ROOT / "assets/demo"
        manifest = json.loads((directory / "scout-01.json").read_text())
        manifest["turret_pivot_xyz"] = [0, 0, float("nan")]
        report = validate(manifest, glb_document(directory / "scout-01.glb"))
        self.assertEqual(report["selection"], "original_fallback")

    def test_bad_scale_chooses_original(self):
        directory = ROOT / "assets/demo"
        manifest = json.loads((directory / "scout-01.json").read_text())
        manifest["game_units_per_source_unit"] = -1
        report = validate(manifest, glb_document(directory / "scout-01.glb"))
        self.assertEqual(report["selection"], "original_fallback")

    def test_bad_hierarchy_chooses_original(self):
        directory = ROOT / "assets/demo"
        manifest = json.loads((directory / "scout-01.json").read_text())
        manifest["hierarchy"].pop("turret_pivot")
        report = validate(manifest, glb_document(directory / "scout-01.glb"))
        self.assertEqual(report["selection"], "original_fallback")

    def test_bad_glb_header(self):
        with self.assertRaises(ValueError):
            glb_document(ROOT / "assets/demo/scout-01.json")


if __name__ == "__main__":
    unittest.main()
