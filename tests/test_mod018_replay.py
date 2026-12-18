import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from port.pc.scripts import campaign_qa as qa


class ReplayTests(unittest.TestCase):
    def test_first_missing_or_changed_checkpoint(self):
        rows = qa.checkpoints("1 1 1 99 0 0 0 1 1\n2 2 2 98 0 0 0 2 2")
        self.assertIsNone(qa.divergence(rows, rows))
        self.assertEqual(qa.divergence(rows, rows[:1])["tick"], 2)
        self.assertEqual(qa.divergence(rows, rows[1:])["tick"], 1)
        with self.assertRaises(ValueError):
            qa.checkpoints("1 1 1 2 3 4 5 6 7\n1 2 3 4 5 6 7 8 9")

    def test_incompatible_fixture_never_launches(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(qa, "launch") as launch:
            root = Path(tmp)
            args = SimpleNamespace(binary=Path(sys.executable), action="verify", rom=root / "local")
            self.assertEqual(qa.run(args, root)["outcome"], "blocked")
            args.rom.touch()
            (root / "manifest.json").write_text(json.dumps({"version": 100}))
            (root / "qa.inputs").touch()
            (root / "qa.states").touch()
            self.assertEqual(qa.run(args, root)["outcome"], "blocked")
            launch.assert_not_called()

    def test_watchdog_and_cleanup_required(self):
        for command, expected in (("import time; time.sleep(5)", "inconclusive"), ("pass", "fail")):
            with tempfile.TemporaryDirectory() as tmp:
                result = qa.launch([sys.executable, "-c", command], Path(tmp), "verify", False, .3)
                self.assertEqual(result["outcome"], expected)
