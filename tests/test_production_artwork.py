import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.analyze_model_capture import compact_summary, log_status
from tools.bundle_artwork_diagnostics import bundle
from tools.convert_vehicle_artwork import batches, encode, role


class ProductionArtworkTests(unittest.TestCase):
    def test_partition_boundary_and_shared_vertices(self):
        self.assertEqual(batches(32, [(0, 1, 31)]), (32, 1))
        triangles = [(0, i, i + 1) for i in range(1, 32)]
        self.assertEqual(batches(33, triangles), (35, 2))

    def test_profiles_and_color_validation(self):
        self.assertIsNone(role("hull__enhanced_detail", "standard"))
        self.assertEqual(role("hull__enhanced_detail", "enhanced"), "hull")
        self.assertIsNone(role("portable_tread", "enhanced"))
        with self.assertRaisesRegex(ValueError, "RGB"):
            encode([((0, 0, 0), (256, 0, 0))], [], "enhanced")

    def test_compact_summary_separates_exit_and_bounded_fallbacks(self):
        stats = log_status(["BTGA_HULL fallback frame=1 slot=0 reason=arena_cursor_or_budget",
                            "Process exit status 139. Log: /tmp/a.log"])
        self.assertEqual(stats["logged_fallbacks"], {"arena_cursor_or_budget": 1})
        report = {"status": "captured", "draw_count": 128, **stats}
        text = compact_summary(report)
        self.assertIn("Process exit status: 139", text)
        self.assertIn("Process exit and visual results are separate.", text)
        self.assertLessEqual(len(text.splitlines()), 40)

    def test_bundle_contains_only_expected_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            label = "M1A1-mod010-v2-enhanced-all"
            for suffix in ("-capture.log", "-summary.json", "-summary.txt", ".z64", "-capture.jsonl"):
                (root / (label + suffix)).write_text("fixture")
            output = root / "reports.zip"
            bundle(root, label, output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(set(archive.namelist()),
                                 {label + s for s in ("-capture.log", "-summary.json", "-summary.txt")})
            with self.assertRaises(FileExistsError):
                bundle(root, label, output)
