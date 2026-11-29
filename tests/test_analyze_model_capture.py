"""ROM-free schema and limit checks for native draw capture reports."""

import json
import unittest

from tools.analyze_model_capture import analyze


class AnalyzeCaptureTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {"model": "M1A1", "healthy_lod0_references": [
            {"model_slot": 1}, {"model_slot": 2}]}
        self.header = json.dumps({"type": "header", "version": 1,
                                  "max_records": 2, "max_frames": 10})
        self.draw = {"type": "draw", "frame": 100, "slot": 1, "model": 123,
                     "selected_lod": 0, "part_count": 1, "part_list": 456,
                     "first_part_a": 10, "first_part_b": 11, "first_part_c": 12,
                     "render_flags": 0, "part_transform": 0, "commands": 0, "command_count": 0,
                     "first_command_w0": 0, "first_command_w1": 0,
                     "matrix": [0] * 16}

    def test_correlates_runtime_slot(self):
        report = analyze([self.header, json.dumps(self.draw)], self.manifest)
        self.assertEqual(report["matched_slots"], [1])
        self.assertEqual(report["missing_slots"], [2])

    def test_rejects_record_overflow(self):
        lines = [self.header] + [json.dumps(self.draw)] * 3
        with self.assertRaisesRegex(ValueError, "limit"):
            analyze(lines, self.manifest)

    def test_rejects_nonfinite_matrix(self):
        self.draw["matrix"][0] = float("nan")
        with self.assertRaisesRegex(ValueError, "transform"):
            analyze([self.header, json.dumps(self.draw)], self.manifest)


if __name__ == "__main__":
    unittest.main()
