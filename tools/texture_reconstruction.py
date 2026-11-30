"""Tile-aware, offline RGB reconstruction. Requires Pillow and optionally ncnn Vulkan."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
import time

from PIL import Image, ImageChops, ImageFilter

MODEL = "realesrgan-x4plus"
PINNED = {
    "realesrgan-ncnn-vulkan": "22c2296a39b40cc43ac92615c827ab6d4b60b7142e8cee59f718e3f8e2cdbda9",
    "models/realesrgan-x4plus.bin": "713ee713b0353afaa27976f0563a64a5043bd70b9bd8936c2e26e25ebcdbcddf",
    "models/realesrgan-x4plus.param": "35330ececcea33b6c397a72548e788d5d53becee4734c50b7fada36e89f10a86",
}


class VulkanReconstruction:
    """Verify the pinned upstream Linux distribution before running inference."""

    def __init__(self, directory):
        self.directory = directory.resolve()
        self.error = ""
        self.inference_seconds = 0.0
        for relative, expected in PINNED.items():
            try:
                with (self.directory / relative).open("rb") as file:
                    actual = hashlib.file_digest(file, "sha256").hexdigest()
            except OSError:
                actual = ""
            if actual != expected:
                self.error = f"Missing or unverified Real-ESRGAN file: {relative}"
                break
        self.identity = f"ncnn-20220424-{PINNED['models/realesrgan-x4plus.bin']}"

    def reconstruct(self, source):
        if self.error:
            return None
        try:
            with tempfile.TemporaryDirectory(prefix="texture-reconstruction-") as temporary:
                input_path, output = (Path(temporary) / name for name in ("input.png", "output.png"))
                source.convert("RGB").save(input_path)
                begin = time.monotonic()
                try:
                    subprocess.run(
                        [str(self.directory / "realesrgan-ncnn-vulkan"), "-i", str(input_path),
                         "-o", str(output), "-m", str(self.directory / "models"), "-n", MODEL,
                         "-s", "4", "-t", "64", "-j", "1:1:1"],
                        check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                finally:
                    self.inference_seconds += time.monotonic() - begin
                with Image.open(output) as result:
                    if result.size != (source.width * 4, source.height * 4):
                        raise ValueError("Unexpected neural output size")
                    return result.convert("RGB")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.error = f"Real-ESRGAN inference failed ({type(exc).__name__}); using local reconstruction"
            return None


def reconstruct_luminance(base, neural=None, strong=False, neural_strength=None):
    """Keep the base hue and low-frequency structure, bounding any added detail."""
    rgb = base.convert("RGB")
    luma = rgb.convert("L")
    if neural is None:
        signal = luma
        strength, cap = (0.65, 8) if strong else (0.45, 5)
    else:
        signal = neural.resize(base.size, Image.Resampling.LANCZOS).convert("L")
        strength, cap = neural_strength or (0.55, 8)
    # A high-frequency residual changes all RGB channels by the same amount.
    # Soften the residual at strong source edges to avoid signs/geometry halos.
    residual = ImageChops.subtract(signal, signal.filter(ImageFilter.GaussianBlur(1.25)), offset=128)
    edges = ImageChops.difference(luma.filter(ImageFilter.MaxFilter(3)), luma.filter(ImageFilter.MinFilter(3)))
    attenuation = edges.point(lambda value: max(0, 255 - value * 5))
    positive = residual.point(lambda value: min(cap, round(max(0, value - 128) * strength)))
    negative = residual.point(lambda value: min(cap, round(max(0, 128 - value) * strength)))
    channels = [ImageChops.subtract(ImageChops.add(channel, ImageChops.multiply(positive, attenuation)),
                                   ImageChops.multiply(negative, attenuation)) for channel in rgb.split()]
    return Image.merge("RGBA", (*channels, base.getchannel("A")))
