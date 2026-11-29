"""ROM-free preview luminance regression checks."""

import unittest

from tools.preview_quality import assess_pixels


class PreviewQualityTests(unittest.TestCase):
    def test_black_preview_fails(self):
        self.assertFalse(assess_pixels([0, 0, 0, 1] * 16, 4, 4)["acceptable"])

    def test_lit_preview_passes(self):
        pixels = [0.5, 0.4, 0.3, 1] * 8 + [0.8, 0.8, 0.8, 1] * 8
        self.assertTrue(assess_pixels(pixels, 4, 4)["acceptable"])

    def test_blank_white_preview_fails(self):
        self.assertFalse(assess_pixels([1, 1, 1, 1] * 16, 4, 4)["acceptable"])


if __name__ == "__main__":
    unittest.main()
