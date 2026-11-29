"""Small dependency-free luminance check for generated Blender previews."""


def assess_pixels(pixels, width: int, height: int, channels: int = 4) -> dict:
    if width <= 0 or height <= 0 or channels < 3:
        raise ValueError("Invalid image shape")
    stride = max(1, (width * height) // 20000)
    total = 0.0
    lit = 0
    count = 0
    minimum = 1.0
    maximum = 0.0
    for pixel in range(0, width * height, stride):
        offset = pixel * channels
        red, green, blue = pixels[offset : offset + 3]
        luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        total += luminance
        lit += luminance > 0.16
        count += 1
        minimum = min(minimum, luminance)
        maximum = max(maximum, luminance)
    mean = total / count
    lit_fraction = lit / count
    contrast = maximum - minimum
    return {"mean_luminance": round(mean, 4), "lit_fraction": round(lit_fraction, 4),
            "luminance_range": round(contrast, 4),
            "acceptable": mean >= 0.055 and lit_fraction >= 0.01 and contrast >= 0.08}
