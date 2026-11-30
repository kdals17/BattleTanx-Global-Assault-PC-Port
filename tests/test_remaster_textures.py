import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    from PIL import Image
except ImportError:
    Image = None

if Image:
    import remaster_textures as remaster


@unittest.skipUnless(Image, "Pillow is used by the owner-local remaster")
class RemasterTexturesTests(unittest.TestCase):
    def setUp(self):
        ctx = tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.base = Path(ctx.name)
        self.capture = self.base / "capture"
        self.capture.mkdir()
        self.pack = self.base / "pack"

    def capture_rgba16(self, texture_id, *, transparent=False, periodic=True, source=None, bias=0):
        source = source or self.capture
        source.mkdir(exist_ok=True)
        dim = 16
        raw = bytearray(4096)
        for y in range(dim):
            for x in range(dim):
                r = (x * 2 + bias) % 32
                g = (y * 2 + bias) % 32
                b = (x + y + bias) % 32
                a = int(not transparent or x < 8)
                offset = y * dim * 2 + ((x * 2) ^ (4 if y % 2 else 0))
                struct.pack_into(">H", raw, offset, r << 11 | g << 6 | b << 1 | a)
        meta = {"width": dim, "height": dim, "tlut": "None", "tile": {
            "fmt": 0, "siz": 2, "line": dim // 4, "tmem": 0, "palette": 0,
            "masks": 4 if periodic else 0, "maskt": 4 if periodic else 0,
            "cms": 0 if periodic else 2, "cmt": 0 if periodic else 2,
        }}
        (source / f"{texture_id}.v5.tmem").write_bytes(raw)
        (source / f"{texture_id}.v5.tile.json").write_text(json.dumps(meta))

    def test_bulk_pack_hashes_dedup_and_cache(self):
        keys = ["a1b1c1d1e1f10000", "a1b1c1d1e1f10001", "a1b1c1d1e1f10002"]
        self.capture_rgba16(keys[0])
        self.capture_rgba16(keys[1])
        self.capture_rgba16(keys[2], periodic=False)
        first = remaster.generate([self.capture], None, self.pack, "remastered")
        db = json.loads((self.pack / "rt64.json").read_text())
        self.assertEqual([r["hashes"]["rt64"] for r in db["textures"]], keys[:2])
        self.assertEqual(first["deduplicated_replacements"], 1)
        self.assertEqual(first["original_fallbacks"], 1)
        self.assertEqual(remaster.validate_pack(self.pack, db), (2, 1))
        self.assertIn('alt="After"', (self.pack / "review.html").read_text())
        saved = (self.pack / db["textures"][0]["path"]).read_bytes()
        self.assertEqual(remaster.validate_dds(saved), (64, 64))
        with self.assertRaisesRegex(ValueError, "mip"):
            remaster.validate_dds(saved[:-1])
        again = remaster.generate([self.capture], None, self.pack, "remastered", sheet=False)
        self.assertEqual((again["generated"], again["reused"]), (0, 1))
        self.assertEqual((self.pack / db["textures"][0]["path"]).read_bytes(), saved)

    def test_binary_mask_requires_override_and_preserves_cutout(self):
        key = "a1b1c1d1e1f10000"
        self.capture_rgba16(key, transparent=True)
        counts = remaster.generate([self.capture], None, self.pack, "remastered", sheet=False)
        self.assertEqual(counts["enhanced_hashes"], 0)
        counts = remaster.generate([self.capture], None, self.pack, "remastered", {key: "mask"}, sheet=False)
        self.assertEqual(counts["enhanced_hashes"], 1)
        dds = next(self.pack.glob("*.dds")).read_bytes()
        alpha = dds[148 + 3:148 + 32 * 32 * 4:4]
        self.assertEqual(alpha[:32], bytes([255] * 16 + [0] * 16))
        self.assertEqual(set(alpha), {0, 255})
        self.assertTrue(110 <= dds[-1] <= 145)  # Full mip averages coverage.

    def test_world_provenance_and_multi_frame_fallback(self):
        key = "a1b1c1d1e1f10000"
        self.capture_rgba16(key, periodic=False)
        extracted = self.base / "extracted"
        world = extracted / "world-textures"
        world.mkdir(parents=True)
        tile = remaster.discover([self.capture], None)[0][key]
        tile.image.save(world / "texture_0003_frame_00.png")
        known = remaster.generate([self.capture], extracted, self.pack, "balanced", sheet=False)
        self.assertEqual(known["enhanced_hashes"], 1)
        tile.image.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(world / "texture_0003_frame_01.png")
        animated = remaster.generate([self.capture], extracted, self.pack, "balanced", sheet=False)
        self.assertEqual(animated["possible_animation"], 1)
        self.assertEqual(animated["enhanced_hashes"], 0)

    def test_conflicting_capture_keeps_original(self):
        key = "a1b1c1d1e1f10000"
        self.capture_rgba16(key)
        other = self.base / "later"
        self.capture_rgba16(key, bias=2, source=other)
        counts = remaster.generate([self.capture, other], None, self.pack, "remastered", {key: "detail"}, sheet=False)
        self.assertEqual(counts["enhanced_hashes"], 0)
        self.assertEqual(counts["records"], 2)

    def test_indexed_palette_variants_are_flagged_without_extraction(self):
        for n, pixel in enumerate((0xF801, 0x07C1)):
            key = f"{n + 1:016x}"
            meta = {"width": 8, "height": 8, "tlut": "RGBA16",
                    "tile": {"fmt": 2, "siz": 1, "line": 1, "tmem": 0, "palette": 0,
                             "masks": 3, "maskt": 3, "cms": 0, "cmt": 0}}
            raw = bytearray(4096)
            struct.pack_into(">H", raw, 2048, pixel)
            (self.capture / f"{key}.v5.tmem").write_bytes(raw)
            (self.capture / f"{key}.v5.tile.json").write_text(json.dumps(meta))
        counts = remaster.generate([self.capture], None, self.pack, "remastered", sheet=False)
        self.assertEqual((counts["possible_animation"], counts["enhanced_hashes"]), (2, 0))

    def test_sampler_padding_wraps_opposite_edges_and_clamps_other_axis(self):
        image = Image.new("RGBA", (3, 2))
        image.putdata([(1, 0, 0, 255), (2, 0, 0, 255), (3, 0, 0, 255),
                       (4, 0, 0, 255), (5, 0, 0, 255), (6, 0, 0, 255)])
        padded = remaster.padded(image, (True, False), 1)
        self.assertEqual(list(padded.getchannel("R").tobytes()),
                         [3, 1, 2, 3, 1, 3, 1, 2, 3, 1, 6, 4, 5, 6, 4, 6, 4, 5, 6, 4])
