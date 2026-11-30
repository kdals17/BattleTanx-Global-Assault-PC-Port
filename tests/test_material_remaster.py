import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    from PIL import Image, ImageChops, ImageStat
except ImportError:
    Image = None

if Image:
    import demo_material_remaster as demo
    import material_detail as detail
    import remaster_textures as remaster


@unittest.skipUnless(Image, "Pillow is used by the owner-local remaster")
class MaterialRemasterTests(unittest.TestCase):
    def tile(self, name, **kwargs):
        source = demo.source_art(name)
        return remaster.Tile("0000000000000001", source, (name in demo.WRAPPED,) * 2,
                             remaster.digest(source), metadata={"fmt": 0, "tlut": "None"}, **kwargs)

    def test_blended_draws_are_independent_of_pixel_alpha(self):
        tile = self.tile("vehicle", usage=Counter(opaque_world=70, other_world=130))
        self.assertEqual(remaster.classify(tile, "material-remastered")[1], "material")
        self.assertTrue(remaster.neural_eligible(tile, "material-remastered", "material"))
        tile.usage = Counter(other_world=130)
        self.assertEqual(remaster.classify(tile, "ultra")[1], "skip")

    def test_rare_shared_world_use_gets_gentle_global_treatment(self):
        tile = self.tile("asphalt", usage=Counter(opaque_world=10380, other_world=3607, screen=28))
        self.assertEqual(remaster.classify(tile, "material-remastered")[:2], ("shared-world", "shared"))
        self.assertFalse(remaster.neural_eligible(tile, "ultra", "shared"))
        tile.usage["screen"] = 240
        self.assertEqual(remaster.classify(tile, "ultra")[1], "skip")
        tile.usage = Counter(screen=100)
        self.assertEqual(remaster.classify(tile, "ultra")[1], "skip")

    def test_cutout_and_decal_need_different_evidence(self):
        cutout = self.tile("cutout", usage=Counter(alpha_test_world=35, other_world=9))
        self.assertEqual(remaster.classify(cutout, "material-remastered")[1], "cutout")
        self.assertFalse(remaster.neural_eligible(cutout, "material-remastered", "cutout"))
        self.assertTrue(remaster.neural_eligible(cutout, "ultra", "cutout"))
        cutout.usage["screen"] = 1
        self.assertEqual(remaster.classify(cutout, "ultra")[1], "skip")
        decal = self.tile("decal", usage=Counter(decal_world=50))
        self.assertEqual(remaster.classify(decal, "ultra")[1], "skip")
        decal.provenance = "synthetic exact match"
        self.assertEqual(remaster.classify(decal, "ultra")[1], "decal")
        self.assertFalse(remaster.neural_eligible(decal, "ultra", "decal"))
        decal.animated = True
        self.assertEqual(remaster.classify(decal, "ultra")[0], "possible-animation")

    def test_cutout_alpha_and_transparent_edges_stay_clean(self):
        tile = self.tile("cutout")
        tile.image = Image.new("RGBA", (16, 16), (0, 255, 250, 0))
        tile.image.paste((170, 30, 20, 255), (4, 4, 11, 11))
        result = remaster.material_enhance(tile, 4, "cutout", "ultra")
        self.assertEqual(result.getchannel("A").tobytes(),
                         tile.image.getchannel("A").resize((64, 64), Image.Resampling.NEAREST).tobytes())
        self.assertEqual(set(result.getchannel("G").tobytes()), {30})
        encoded = remaster.encode_dds(result, cutout=True)
        self.assertEqual(remaster.validate_dds(encoded), (64, 64))
        alpha = encoded[148 + (64 * 64 + 32 * 32) * 4 + 3:148 + (64 * 64 + 32 * 32 + 16 * 16) * 4:4]
        self.assertEqual(sum(a >= 128 for a in alpha), 49)

    def test_continuous_alpha_is_bilinear_and_preserves_coverage(self):
        tile = self.tile("decal")
        image = remaster.material_enhance(tile, 4, "decal", "ultra")
        expected = tile.image.getchannel("A").resize(image.size, Image.Resampling.BILINEAR)
        self.assertEqual(image.getchannel("A").tobytes(), expected.tobytes())
        self.assertGreater(len(set(expected.tobytes())), 16)
        self.assertLess(max(expected.tobytes()), 255)

    def test_distinct_vehicle_and_running_gear_heuristics(self):
        use = Counter(opaque_world=120)
        self.assertEqual(remaster.infer_material(self.tile("vehicle", usage=use)), "vehicle")
        self.assertEqual(remaster.infer_material(self.tile("running-gear", usage=use)), "running-gear")
        self.assertEqual(remaster.infer_material(self.tile("grass", usage=use)), "grass")

    def test_recipes_have_distinct_visible_detail_and_preserve_palette(self):
        tile = self.tile("asphalt")
        plain = remaster.material_enhance(tile, 4, "material", "material-remastered")
        asphalt = remaster.material_enhance(tile, 4, "material", "material-remastered", "asphalt")
        metal = remaster.material_enhance(tile, 4, "material", "material-remastered", "painted-metal")
        self.assertEqual(asphalt.tobytes(), remaster.material_enhance(
            tile, 4, "material", "material-remastered", "asphalt").tobytes())
        self.assertNotEqual(asphalt.tobytes(), metal.tobytes())
        diff = ImageChops.difference(plain.convert("RGB"), asphalt.convert("RGB"))
        self.assertGreater(ImageStat.Stat(diff).mean[0], 2)
        self.assertTrue(all(abs(a - b) < 2 for a, b in zip(
            ImageStat.Stat(plain).mean, ImageStat.Stat(asphalt).mean)))

    def test_periodic_material_edges_avoid_artificial_seams(self):
        tile = self.tile("grass")
        tile.image = Image.new("RGBA", (32, 32), (60, 90, 55, 255))
        result = remaster.material_enhance(tile, 4, "material", "ultra", "grass")
        luma = result.convert("L")
        seam = [abs(luma.getpixel((0, y)) - luma.getpixel((127, y))) for y in range(128)]
        interior = [abs(luma.getpixel((x, y)) - luma.getpixel((x - 1, y)))
                    for y in range(128) for x in range(1, 128)]
        self.assertLess(sum(seam) / len(seam), 1.6 * sum(interior) / len(interior))
        mirror = detail.padded(luma, (False, False), 2, (True, True))
        self.assertEqual(mirror.getpixel((1, 2)), mirror.getpixel((2, 2)))

    def test_slice_weathering_survives_mip_reduction(self):
        tile = self.tile("grass")
        mip = (24, 24)
        base = remaster.material_enhance(tile, 6, "material", "material-remastered", "grass")
        slice_image = remaster.material_enhance(tile, 6, "material", "vertical-slice", "grass")
        old = base.convert("RGB").resize(mip, Image.Resampling.BOX)
        current = slice_image.convert("RGB").resize(mip, Image.Resampling.BOX)
        self.assertGreater(ImageStat.Stat(ImageChops.difference(old, current)).mean[0], 4)
        chroma = ImageChops.difference(current.getchannel("R"), current.getchannel("B"))
        self.assertGreater(ImageStat.Stat(chroma).stddev[0], 2)
        self.assertEqual(base.getchannel("A").tobytes(), slice_image.getchannel("A").tobytes())

    def test_slice_runtime_pack_keeps_ui_safe_and_reuses_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = {name: demo.source_art(name) for name in ("asphalt", "concrete", "decal")}
            keys = {name: f"{i:016x}" for i, name in enumerate(source, 1)}
            capture, usage, overrides = demo.make_capture(root, source, keys)
            evidence = json.loads(usage.read_text())
            evidence["textures"][keys["decal"]]["screen"] = 1
            usage.write_text(json.dumps(evidence))
            pack = root / "pack"
            first = remaster.generate([capture], None, pack, "vertical-slice", overrides,
                                      usage_paths=[usage], sheet=False)
            self.assertEqual((first["generated"], first["enhanced_hashes"]), (2, 2))
            database = json.loads((pack / "rt64.json").read_text())
            self.assertEqual(remaster.validate_pack(pack, database), (2, 2))
            manifest = json.loads((pack / "transformations.json").read_text())
            self.assertEqual(manifest["textures"][keys["decal"]]["status"], "skipped")
            self.assertEqual(manifest["textures"][keys["asphalt"]]["output_size"], [192, 192])
            self.assertIn("Road resurfacing", manifest["textures"][keys["asphalt"]]["recipe_description"])
            second = remaster.generate([capture], None, pack, "vertical-slice", overrides,
                                       usage_paths=[usage], sheet=False)
            self.assertEqual((second["generated"], second["reused"]), (0, 2))

    def test_combined_profile_restores_shared_coverage_without_treating_ui(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources = {name: demo.source_art(name) for name in ("asphalt", "grass", "decal")}
            keys = {name: f"{i:016x}" for i, name in enumerate(sources, 1)}
            captured, usage, _ = demo.make_capture(root, sources, keys)
            evidence = json.loads(usage.read_text())
            evidence["textures"][keys["asphalt"]] = {"opaque_world": 10380, "other_world": 3607, "screen": 28}
            evidence["textures"][keys["decal"]] = {"screen": 1000}
            usage.write_text(json.dumps(evidence))
            base = remaster.generate([captured], None, root / "slice", "vertical-slice",
                                     usage_paths=[usage], sheet=False)
            pack = root / "geometry"
            result = remaster.generate([captured], None, pack, "geometry", usage_paths=[usage], sheet=False)
            self.assertGreater(result["enhanced_hashes"], base["enhanced_hashes"])
            report = json.loads((pack / "transformations.json").read_text())["textures"]
            self.assertEqual(report[keys["asphalt"]]["method"], "shared")
            self.assertEqual(report[keys["asphalt"]]["output_size"], [64, 64])
            self.assertEqual(report[keys["decal"]]["status"], "skipped")
            self.assertEqual(report[keys["grass"]]["category"], "grass")

    def test_pack_expansion_cache_aggregate_and_original(self):
        class Backend:
            error = ""
            identity = "independent-test-backend"

            def reconstruct(self, source):
                self.assert_rgb(source)
                return source.resize((source.width * 4, source.height * 4))

            @staticmethod
            def assert_rgb(source):
                if source.mode != "RGB":
                    raise AssertionError("Expected RGB-only inference")

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = {name: demo.source_art(name) for name in demo.NAMES}
            keys = {name: f"{i:016x}" for i, name in enumerate(source, 1)}
            capture, usage, overrides = demo.make_capture(root, source, keys)
            baseline = remaster.generate([capture], None, root / "legacy", "enhanced", sheet=False,
                                         usage_paths=[usage])
            pack = root / "ultra"
            with patch.object(remaster, "VulkanReconstruction", return_value=Backend()):
                first = remaster.generate([capture], None, pack, "ultra", overrides,
                                          usage_paths=[usage, usage], neural_directory=root)
                again = remaster.generate([capture], None, pack, "ultra", overrides,
                                          usage_paths=[usage], neural_directory=root)
            self.assertGreater(first["enhanced_hashes"], baseline["enhanced_hashes"])
            self.assertEqual(first["enhanced_hashes"], len(source))
            self.assertEqual(first["observed_draw_references"], 1200)
            self.assertEqual((first["neural_inferences"], first["neural_cache_hits"]), (9, 0))
            self.assertEqual((again["neural_inferences"], again["neural_cache_hits"], again["generated"]), (0, 9, 0))
            aggregate = json.loads((pack / "aggregate.json").read_text())
            self.assertEqual(aggregate["processing"], {"conventional": 1, "neural": 1, "hybrid": 8,
                                                      "procedural": 0, "original_fallback": 0})
            self.assertNotIn(keys["asphalt"], (pack / "aggregate.json").read_text())
            self.assertIn("Neural executions 0", remaster.format_stats(json.loads(
                (pack / "transformations.json").read_text())))
            self.assertIn("Before", (pack / "review.html").read_text())
            stock = remaster.generate([capture], None, root / "original", "original", sheet=False)
            self.assertEqual(stock["enhanced_hashes"], 0)
            self.assertEqual(remaster.validate_pack(pack, json.loads((pack / "rt64.json").read_text())),
                             (len(source), len(source)))


if __name__ == "__main__":
    unittest.main()
