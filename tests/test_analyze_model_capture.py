"""ROM-free schema and limit checks for native draw capture reports."""

import json
import unittest

from tools.analyze_model_capture import analyze, queue_samples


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

    def test_distributes_hull_samples_and_preserves_queue_matrix(self):
        header = json.dumps({"type": "header", "version": 1, "max_records": 16,
                             "max_frames": 1800, "mode": "descriptor"})
        frames = (1, 2, 3, 5, 300, 301, 600, 900, 1200)
        draws = [{**self.draw, "frame": frame, "matrix": [frame] * 16,
                  "replacement_model": 88, "selected_lod": 0 if frame >= 600 else 2}
                 for frame in frames]
        queue = queue_samples(['BTGA_QUEUE {"frame":1200,"bank":2,"queue_matrix":[1,2,3]}'])
        report = analyze([header, *(json.dumps(draw) for draw in draws)], self.manifest, queue)
        self.assertEqual(report["mode"], "descriptor")
        self.assertEqual(report["hull_lod_counts"], {0: 3, 2: 6})
        self.assertEqual(report["distinct_hull_matrices"], 9)
        self.assertEqual(report["queue_samples"][0]["bank"], 2)
        self.assertIn(("late", 1200), [(d["sample_phase"], d["frame"]) for d in report["sample"]])

    def test_caps_queue_samples(self):
        with self.assertRaisesRegex(ValueError, "Queue sample limit"):
            queue_samples(['BTGA_QUEUE {"frame":1}'] * 13)

    def test_header_only_capture_is_explicitly_empty(self):
        report = analyze([self.header], self.manifest)
        self.assertEqual(report["status"], "empty_capture")
        self.assertEqual(report["draw_count"], 0)

    def test_counts_late_geometry_route_without_descriptor_replacement(self):
        draw = {**self.draw, "replacement_model": 0, "routed_arena": 0x8017CEE0}
        report = analyze([self.header, json.dumps(draw)], self.manifest)
        self.assertEqual(report["replacement_draw_count"], 1)

    def test_vehicle_summary_separates_preparation_from_submission(self):
        draw = {**self.draw, "slot": 2, "routed_arena": 0x8017CEE0}
        captures = [self.header, json.dumps(draw)]
        report = analyze(captures, self.manifest, [{"slot": 3, "geometry": 100}])
        self.assertEqual(report["components"]["left_track"]["routes_prepared"], 1)
        self.assertEqual(report["components"]["left_track"]["submissions_sampled"], 0)
        self.assertEqual(report["components"]["right_track"]["submissions_sampled"], 1)


if __name__ == "__main__":
    unittest.main()
