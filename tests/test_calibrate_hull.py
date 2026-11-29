import unittest

from tools.calibrate_hull import fit_bounds, make_hull


class HullCalibrationTest(unittest.TestCase):
    def test_matches_owner_calibration(self):
        vertices = [(-125, 5, -170), (125, 155, 170), (-90, 70, -135)]
        self.assertEqual(fit_bounds(vertices), [(-33, 0, -73), (33, 30, 71), (-24, 13, -58)])

    def test_rejects_collapsed_triangle_after_rounding(self):
        with self.assertRaisesRegex(ValueError, "collapsed"):
            make_hull([(0, 0, 0), (0.001, 0.001, 0.001), (1, 2, 3), (2, 4, 6)],
                      [(0, 1, 2)])
