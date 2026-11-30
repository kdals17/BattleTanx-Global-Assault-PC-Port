import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
if Image:
    from asset_production import recognize, runtime_map, scan_files, stage_pack
    from remaster_textures import Tile, digest, encode_dds


@unittest.skipUnless(Image, "Pillow is used by the owner-local asset pipeline")
class AssetProductionTests(unittest.TestCase):
    def test_byte_duplicates_and_distinct_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.bin").write_bytes(b"same")
            (root / "b.bin").write_bytes(b"same")
            (root / "c.bin").write_bytes(b"distinct")
            (root / "link").symlink_to(root / "a.bin")
            files = scan_files(root)
            self.assertEqual(set(files), {"a.bin", "b.bin", "c.bin"})
            self.assertEqual(files["b.bin"]["duplicate_of"], "a.bin")
            self.assertIsNone(files["c.bin"]["duplicate_of"])

    def test_inventory_reports_missing_corrupt_and_valid_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def write(relative, data):
                file = root / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(json.dumps(data))

            write("raw/manifest.json", {"regions": [
                {"file": "missing.bin", "name": "missing", "kind": "test", "start": 0, "sha256": ""},
                {"file": "corrupt.bin", "name": "corrupt", "kind": "test", "start": 2, "sha256": ""},
            ]})
            (root / "raw/corrupt.bin").write_bytes(b"unexpected")
            write("images/manifest.json", {"images": [{
                "table_index": 2, "file": "image.png", "width": 3, "height": 2,
                "format": 0, "rom_start": 4, "decoded_sha256": "",
            }]})
            Image.new("RGBA", (3, 2)).save(root / "images/image.png")
            for relative, key in (("reports/world-textures.json", "textures"),
                                  ("worlds/manifest.json", "worlds"),
                                  ("reports/geometry.json", "chunks"),
                                  ("reports/display-lists.json", "pools"),
                                  ("reports/scripts.json", "scripts"),
                                  ("reports/libmus.json", "files")):
                write(relative, {key: []})
            entries = recognize(root, root / "missing-models.json", scan_files(root))
            self.assertEqual(entries["raw_region:missing"]["extraction"], "missing")
            self.assertEqual(entries["raw_region:corrupt"]["extraction"], "checksum mismatch")
            self.assertIn("pixel_digest", entries["image_table:2"])

    def test_exact_identity_preserves_ambiguity_and_conflicts(self):
        image = Image.new("RGBA", (8, 4), (128, 96, 32, 255))
        wanted = digest(image)
        tile = Tile("hash", image, (True, True), wanted)
        entries = {"a": {"category": "image_table", "pixel_digest": wanted},
                   "b": {"category": "image_table", "pixel_digest": wanted}}
        result = runtime_map({"hash": tile}, entries)["hash"]
        self.assertEqual(result["proof"], "exact RGBA")
        self.assertEqual(result["candidates"], ["a", "b"])
        self.assertNotIn("runtime_hashes", entries["a"])
        fresh = {"a": {"category": "image_table", "pixel_digest": wanted}}
        runtime_map({"hash": tile}, fresh)
        self.assertEqual(fresh["a"]["runtime_hashes"], ["hash"])
        tile.conflict = True
        self.assertFalse(runtime_map({"hash": tile}, fresh)["hash"]["candidates"])

    def test_pack_cache_fallback_and_reversible_registry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source", root / "output"
            source.mkdir()
            key = "5" * 16
            name = "a" * 64 + ".dds"
            dds = encode_dds(Image.new("RGBA", (8, 4), (128, 96, 32, 255)))
            checksum = hashlib.sha256(dds).hexdigest()
            (source / name).write_bytes(dds)
            (source / name).with_suffix(".sha256").write_text(checksum)
            database = {"configuration": {"hashVersion": 5, "autoPath": "rt64", "configurationVersion": 3},
                        "textures": [{"path": name, "hashes": {"rt64": key}}]}
            serialized = json.dumps(database).encode()
            (source / "rt64.json").write_bytes(serialized)
            manifest = source / "transformations.json"
            manifest.write_text(json.dumps({
                "database_sha256": hashlib.sha256(serialized).hexdigest(),
                "textures": {key: {"category": "road", "status": "enhanced",
                                   "output_size": [8, 4], "file": name, "dds_sha256": checksum}},
            }))
            enabled = {"enabled": True, "disable_groups": [], "disable_hashes": []}
            self.assertEqual(stage_pack(source, manifest, output, enabled)[1]["dds_staged"], 1)
            self.assertEqual(stage_pack(source, manifest, output, enabled)[1]["dds_cache_hits"], 1)
            disabled = {**enabled, "disable_groups": ["road"]}
            self.assertEqual(stage_pack(source, manifest, output, disabled)[0][key]["fallback"],
                             "disabled by registry")
            self.assertEqual(json.loads((output / "rt64.json").read_text())["textures"], [])
            self.assertEqual(stage_pack(source, manifest, output, enabled)[1]["packaged_bindings"], 1)
            (source / name).write_bytes(b"corrupt")
            self.assertEqual(stage_pack(source, manifest, output, enabled)[1]["packaged_bindings"], 0)
            self.assertEqual(stage_pack(None, None, output, enabled)[1]["packaged_bindings"], 0)


if __name__ == "__main__":
    unittest.main()
