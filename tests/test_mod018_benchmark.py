import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import modern_benchmark as bench


class BenchmarkTests(unittest.TestCase):
    def test_pid_and_pack_identity(self):
        exe = Path(sys.executable)
        self.assertIsInstance(bench.process_ticks(os.getpid(), exe), int)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, BTGA_TEXTURE_PACK=directory):
            root = Path(directory)
            (root / "rt64.json").write_text("{}")
            texture = root / "private.dds"
            texture.write_bytes(b"a")
            first = bench.identity(exe)
            texture.write_bytes(b"b")
            self.assertNotEqual(first["pack"], bench.identity(exe)["pack"])
            self.assertNotIn(directory, str(first))
            self.assertEqual(first["binary_sha256"], bench.sha256(exe))

    def test_strict_window_gap_states_and_cpu(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, BTGA_BENCHMARK_SECONDS="60"):
            root = Path(directory)
            header = ("time_us,output_w,output_h,source_w,source_h,input_hz,target_hz,msaa,extra,"
                      "submitted,vi,game_updates,replacement_uses,active_updates,guest_clock,gameplay,"
                      "world_draws,visibility_cap_hits,resident_dds,consumed_hashes,mission_one")
            (root / "game.log").write_text("BTGA_VIDEO benchmark stopped automatically after 60 s\n"
                                           "BTGA_VIDEO settings scale=6 aspect=16:9 target=60 requested_msaa=2 "
                                           "vsync=1 grade=1 filter=1 three_point=0\n"
                                           "BTGA_VIDEO texture_packs_loaded=1\n"
                                           "BTGA_VIDEO texture_bindings_registered=10\n"
                                           "BTGA_SHUTDOWN workers_joined\n"
                                           "BTGA_SHUTDOWN host_cleanup_complete\n")
            (root / "utilization.csv").write_text(
                f"time_us,process_ticks\n0,0\n59000000,{118 * os.sysconf('SC_CLK_TCK')}\n")
            def sample(end, spikes):
                rows = [header]
                for i in range(3601):
                    time = end if i == 3600 else i * 1_000_000 // 60
                    if i in spikes:
                        time += 10000
                    rows.append(f"{time},2560,1440,2560,1440,30,60,2,0,1,{i},{i//2},0,"
                                f"{i//2},{i//2},{int(i != 0)},0,0,0,0,1")
                (root / "frames.csv").write_text("\n".join(rows))
                with contextlib.redirect_stdout(io.StringIO()):
                    return bench.bundle(root, "geometry", "original", 0, {"binary_sha256": "a"*64, "pack": "b"*64})

            self.assertEqual(sample(59_999_999, [])["outcome"], "inconclusive")
            result = sample(60_000_000, [1])
            self.assertEqual(result["outcome"], "pass")
            self.assertEqual(result["utilization"]["process_cpu_percent_one_core"], 200)
            self.assertEqual(result["render"]["inactive"]["intervals"], 1)
            self.assertEqual(result["render"]["gaps_over_20_ms"], [
                {"start_us": 0, "duration_ms": 26.666, "active_start": 0, "active_end": 1}])
            slow = sample(60_000_000, range(1, 90, 2))
            self.assertEqual(slow["outcome"], "fail")
            other = sample(60_000_001, [])
            self.assertEqual(bench.qualify_pair(result, other), "pass")
            self.assertEqual(bench.qualify_pair(result, result), "inconclusive")
            self.assertEqual(bench.qualify_pair(result, slow), "fail")
            self.assertEqual(bench.qualify_pair(result, sample(59_999_999, [])), "inconclusive")
            other["identity"]["pack"] = "c"*64
            self.assertEqual(bench.qualify_pair(result, other), "inconclusive")
            with (root / "game.log").open("a") as log:
                log.write("BTGA_SHUTDOWN join_timeout\n")
            self.assertEqual(sample(60_000_000, [])["outcome"], "inconclusive")
