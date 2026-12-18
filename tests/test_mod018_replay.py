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
        rows = qa.checkpoints("1 1 1 99 0 0 0 1 1 0 1\n2 2 2 98 0 0 0 2 2 0 1")
        self.assertIsNone(qa.divergence(rows, rows))
        self.assertEqual(qa.divergence(rows, rows[:1])["tick"], 2)
        self.assertEqual(qa.divergence(rows, rows[1:])["tick"], 1)
        with self.assertRaises(ValueError):
            qa.checkpoints("1 1 1 2 3 4 5 6 7 0 1\n1 2 3 4 5 6 7 8 9 0 1")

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

    def test_mutation_requires_observed_gameplay_change_after_consumption(self):
        rows = [(i, 0, 0, 0, 0, 0, i, 0, 0, 0, 1) for i in range(1, 91)]

        def altered(tick, field):
            copy = list(rows)
            values = list(copy[tick - 1])
            values[qa.FIELDS.index(field)] += 1
            copy[tick - 1] = tuple(values)
            return copy

        self.assertEqual(qa.mutation_result(rows, rows, 30)[0], "fail")
        self.assertEqual(qa.mutation_result(rows, rows[:-1], 30)[0], "inconclusive")
        self.assertEqual(qa.mutation_result(rows, altered(29, "campaign"), 30)[0], "fail")
        self.assertEqual(qa.mutation_result(rows, altered(30, "objects"), 31)[0], "fail")
        self.assertEqual(qa.mutation_result(rows, altered(32, "seed"), 30)[0], "fail")
        self.assertEqual(qa.mutation_result(rows, altered(32, "campaign"), None)[0], "inconclusive")
        self.assertEqual(qa.mutation_result(rows, altered(32, "campaign"), 30), ("pass", 32))
        self.assertFalse(qa.complete([(*row[:-1], 0) for row in rows]))

    def test_retail_runner_checks_three_clean_runs_then_mutates_only_the_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / "private"
            args = SimpleNamespace(binary=Path(sys.executable), action="record", rom=root / "local", timeout=5)
            args.rom.touch()
            golden = "0 30 0 0 0\n" + "".join(f"1 {i} 0 0 0\n" for i in range(1, 91))
            attempts = []

            def fake_launch(command, work, mode, synthetic, timeout):
                self.assertFalse(synthetic)
                self.assertNotIn(work, attempts)
                attempts.append(work)
                if mode == "record":
                    (work / "qa.inputs").write_text(golden)
                inputs = (work / "qa.inputs").read_text()
                changed = [i for i, (a, b) in enumerate(zip(golden.splitlines(), inputs.splitlines())) if a != b]
                self.assertEqual(changed, list(range(30, 38)) if len(attempts) == 5 else [])
                (work / "qa.trace").write_text("1 0 30 70 10\n1 0 31 71 11\n")
                (work / "qa.states").write_text("".join(
                    f"{i} 1 1 {int(i in changed)} 1 2 {i} 1 1 1 1\n" for i in range(1, 91)))
                return {"outcome": "pass", "mutation_window_read": 30}

            with patch.object(qa, "launch", side_effect=fake_launch):
                self.assertEqual(qa.run(args, fixture)["outcome"], "pass")
                args.action = "verify"
                result = qa.run(args, fixture)
                self.assertEqual(result["outcome"], "pass")
                self.assertEqual(result["equivalent"], 3)
                self.assertEqual(result["runs"][-1]["first_gameplay_divergence"], 30)
                self.assertEqual((fixture / "qa.inputs").read_text(), golden)
                self.assertEqual(len(attempts), 5)
                (fixture / "qa.states").write_text("changed")
                self.assertEqual(qa.run(args, fixture)["outcome"], "blocked")

    def test_input_timing_is_inconclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = ("print('BTGA_QA stopped tick=3 poll=7 reason=input_timing'); "
                    "print('BTGA_SHUTDOWN workers_joined'); print('BTGA_SHUTDOWN host_cleanup_complete'); exit(3)")
            result = qa.launch([sys.executable, "-c", code], Path(tmp), "verify", False, 2)
            self.assertEqual(result["outcome"], "inconclusive")
            self.assertEqual(result["reason"], "input_timing")
