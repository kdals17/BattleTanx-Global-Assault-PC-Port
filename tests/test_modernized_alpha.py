import contextlib
import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import modern_benchmark
import modern_textures


class ModernizedTextureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.hash = "0123456789abcdef"
        self.tile = {"width": 2, "height": 2, "tlut": "None",
                     "tile": {"line": 1, "tmem": 0, "fmt": 0, "siz": 2, "palette": 0}}
        self.tmem = bytearray(4096)
        # Logical green, blue for row 2 are in its swapped word.
        self.tmem[:4] = b"\xf8\x01\xff\xff"
        self.tmem[12:16] = b"\x07\xc1\x00\x3f"

    def save_fixture(self, hash_id, data=None, tmem=None):
        stem = f"{hash_id}.v5"
        (self.directory / f"{stem}.tile.json").write_text(json.dumps(self.tile if data is None else data))
        (self.directory / f"{stem}.tmem").write_bytes(self.tmem if tmem is None else tmem)

    def test_preview_unswizzles_words_and_builds_local_contact_sheet(self):
        self.save_fixture(self.hash)
        width, height, doc, tmem = modern_textures.read_tile(self.directory, self.hash)
        self.assertEqual(modern_textures.preview_tile(width, height, doc, tmem),
                         bytes((255,0,0,255, 255,255,255,255, 0,255,0,255, 0,0,255,255)))
        html = self.directory / "local.html"
        self.assertEqual(modern_textures.make_sheet(self.directory, html), (1, 0))
        self.assertIn(self.hash, html.read_text())
        self.assertIn("data:image/png;base64,", html.read_text())

    def test_ci_preview_uses_palette_index_and_bank(self):
        self.tile.update(width=2, height=1, tlut="RGBA16")
        self.tile["tile"].update(fmt=2, siz=0, palette=2)
        self.tmem[0] = 0x3f
        self.tmem[0x800 + 0x23 * 8 : 0x802 + 0x23 * 8] = b"\xf8\x01"
        self.tmem[0x800 + 0x2f * 8 : 0x802 + 0x2f * 8] = b"\x07\xc1"
        self.assertEqual(modern_textures.preview_tile(2, 1, self.tile, self.tmem),
                         bytes((255,0,0,255, 0,255,0,255)))

    def test_pack_bind_and_mip_chain(self):
        self.save_fixture(self.hash)
        second = "fedcba9876543210"
        self.save_fixture(second)
        output = self.directory / "pack"
        bindings = [f"asphalt=0x{self.hash}", f"asphalt={second.upper()}"]
        self.assertEqual(modern_textures.build_pack(self.directory, output, bindings), 2)
        db = json.loads((output / "rt64.json").read_text())
        self.assertEqual(db["configuration"]["hashVersion"], 5)
        self.assertEqual([entry["hashes"]["rt64"] for entry in db["textures"]], [self.hash, second])
        data = (output / db["textures"][0]["path"]).read_bytes()
        self.assertEqual(list(output.glob("*.dds")), [output / db["textures"][1]["path"]])
        self.assertEqual(data[:4], b"DDS ")
        self.assertEqual(struct.unpack_from("<III", data, 12), (32, 32, 128))
        self.assertEqual(struct.unpack_from("<5I", data, 128), (28, 3, 0, 1, 0))
        self.assertEqual(len(data), 148 + 4 * sum(n*n for n in (32,16,8,4,2,1)))
        saved_db = (output / "rt64.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            modern_textures.build_pack(self.directory, output, [bindings[0], bindings[0]])
        self.assertEqual((output / "rt64.json").read_bytes(), saved_db)

    def test_alpha_and_missing_capture_fail_without_writing_pack(self):
        self.tmem[1] = 0
        self.save_fixture(self.hash)
        output = self.directory / "pack"
        with self.assertRaisesRegex(ValueError, "choose an opaque surface"):
            modern_textures.build_pack(self.directory, output, [f"concrete={self.hash}"])
        with self.assertRaises(FileNotFoundError):
            modern_textures.build_pack(self.directory, output, ["facade=123456789abcdef0"])
        self.assertFalse(output.exists())


class ModernBenchmarkTests(unittest.TestCase):
    def test_scopes_rates_and_removes_raw_artifacts_and_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            header = ("time_us,output_w,output_h,source_w,source_h,input_hz,target_hz,"
                      "msaa,extra,submitted,vi,game_updates,replacement_uses")
            samples = [f"{1_000_000+i*16667},2560,1440,2560,1440,30,60,2,{i%2},1,"
                       f"{i},{i//2},{i*2}" for i in range(61)]
            (path / "frames.csv").write_text("\n".join([header, *samples, "incomplete"]))
            (path / "utilization.csv").write_text(
                "time_us,cpu_total,cpu_busy,0000:03:00.0\n"
                "900000,1,1,99\n1000000,20,4,16\n1500000,60,12,24\n"
                "3000000,300,120,99\n"
            )
            (path / "game.log").write_text(
                "path information should stay private\n"
                "BTGA_VIDEO settings scale=6 aspect=16:9 target=60 requested_msaa=2 vsync=1 "
                "grade=0.65 filter=1 three_point=0 tone=0.45 wide_world=1 mission_one_look=1 atmosphere=0.68 surface=0.8\n"
                'BTGA_QUEUE {"slot":1,"frame":50}\n'
                "BTGA_HULL fallback frame=31 slot=0 reason=invalid_graphics_bank\n"
                "BTGA_VIDEO benchmark stopped\n"
            )
            (path / "thumbnail.png").write_text("synthetic but excluded")
            with contextlib.redirect_stdout(io.StringIO()):
                result = modern_benchmark.bundle(path, "modern", "cinder-enhanced", 139)
            self.assertEqual(result["render"]["presentation_fps"], 60)
            self.assertEqual(result["render"]["guest_update_calls_per_second"], 30)
            self.assertEqual(result["render"]["replacement_texture_lookups"], 120)
            self.assertEqual(result["render"]["extra_presents"], 30)
            self.assertEqual(result["utilization"]["system_cpu_busy_percent"], 20)
            self.assertEqual(result["utilization"]["amd_gpu_busy_percent_by_pci"]["0000:03:00.0"], 20)
            self.assertEqual(result["sampled_vehicle_components"], ["hull"])
            self.assertEqual(result["settings"][0]["mission_one_look"], "1")
            with zipfile.ZipFile(path / "benchmark.zip") as bundle:
                self.assertEqual(bundle.namelist(), ["summary.json", "summary.txt"])
                self.assertNotIn(b"should stay private", bundle.read("summary.json"))

    def test_no_playing_window_cannot_report_fps(self):
        result, bounds = modern_benchmark.describe_frames([])
        self.assertNotIn("presentation_fps", result)
        self.assertIsNone(bounds)

    def test_campaign_timing_separates_clock_from_presentations(self):
        frames = [{"time_us": 1_000_000 + n * 50000, "output_w": 2560, "output_h": 1440,
                   "source_w": 2560, "source_h": 1440, "input_hz": 30, "target_hz": 60,
                   "msaa": 2, "extra": 0, "submitted": 1, "vi": n * 3, "game_updates": n,
                   "replacement_uses": n * 2, "active_updates": n, "guest_clock": 100 + (n * 3) // 2,
                   "gameplay": 1, "world_draws": n, "visibility_cap_hits": 0,
                   "resident_dds": 5, "consumed_hashes": 3,
                   "guest_clock_rate_hz": 62500000, "mission_one": int(n > 10)} for n in range(201)]
        render, _ = modern_benchmark.describe_frames(frames)
        self.assertEqual(render["simulation_timing"], "measured")
        self.assertEqual(render["guest_clock_ticks_per_second"], 30)
        self.assertEqual(render["expected_guest_clock_ticks_per_second"], 22.5)
        self.assertEqual(render["active_guest_updates_per_second"], 20)
        self.assertEqual(render["presentation_fps"], 20)
        self.assertEqual(render["distinct_replacement_hashes_used_this_launch"], 3)
        self.assertEqual(render["mission_one_present_percent"], 94.53)
        frames[80]["guest_clock"] = 0
        self.assertNotEqual(modern_benchmark.describe_frames(frames)[0]["simulation_timing"], "measured")
        self.assertNotEqual(modern_benchmark.describe_frames(frames[:50])[0]["simulation_timing"], "measured")


if __name__ == "__main__":
    unittest.main()
