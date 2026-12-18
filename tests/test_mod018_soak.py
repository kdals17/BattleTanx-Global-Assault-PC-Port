import os
from pathlib import Path
import sys
import tempfile
import unittest

from port.pc.scripts import shutdown_soak as soak


class SoakTests(unittest.TestCase):
    def test_marker_sequence_and_elapsed_time(self):
        self.assertEqual(len(soak.SCENES), 22)
        with tempfile.TemporaryDirectory() as root:
            for i, (markers, status) in enumerate([
                    (soak.MARKERS, 0), (soak.MARKERS[1:], 0),
                    (soak.MARKERS[::-1], 0), (soak.MARKERS, 74),
                    (["window_close", "join_timeout"], 74)]):
                script = (f"for event in {markers!r}: print('BTGA_SHUTDOWN', event, flush=True)\n"
                          f"import time; time.sleep(.02); raise SystemExit({status})")
                result = soak.capture([sys.executable, "-c", script], os.environ, Path(root) / str(i), 5)
                self.assertEqual(result["clean"], i == 0)
                self.assertEqual(result["exit"], status)
                if not i:
                    self.assertGreaterEqual(result["close_to_exit_ms"], 0)

    def test_hang_is_failure(self):
        with tempfile.TemporaryDirectory() as root:
            result = soak.capture([sys.executable, "-c", "import time; time.sleep(10)"],
                                  os.environ, Path(root) / "log", .1)
            self.assertFalse(result["clean"])
            self.assertLess(result["exit"], 0)
