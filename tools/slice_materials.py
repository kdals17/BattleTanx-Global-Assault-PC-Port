"""The opening mission's material finishes, applied to owner-local references."""

from random import Random

from PIL import Image, ImageChops, ImageFilter

from material_detail import band_field, padded

# RGB offsets for worn and intact portions of each finish. The cell extents
# are fractions of the tile, so the larger features survive mip reduction.
FINISHES = {
    "asphalt": ((0.28, 0.15), (-26, -23, -17), (20, 18, 14), "Road resurfacing and exposed aggregate"),
    "grass": ((0.22, 0.26), (-23, -20, -15), (35, 23, 4), "Dry turf patches and cooler dense grass"),
    "concrete": ((0.28, 0.42), (-26, -22, -18), (18, 17, 13), "Damp patches and chalky casting variation"),
    "facade": ((0.16, 0.42), (-24, -22, -20), (17, 13, 9), "Vertical masonry stains and faded faces"),
    "industrial": ((0.17, 0.35), (-19, -22, -24), (27, 13, 4), "Oxidation and chipped industrial paint"),
    "painted-metal": ((0.26, 0.19), (-19, -22, -24), (25, 22, 17), "Scuffed enamel with a warm exposed finish"),
    "vehicle": ((0.24, 0.22), (-18, -21, -20), (26, 20, 12), "Paint wear between panel edges and markings"),
    "running-gear": ((0.15, 0.32), (-20, -19, -16), (27, 23, 16), "Dark recess weathering and worn tread faces"),
}


def apply_finish(base, material, sampler, mirror, seed, strength):
    """Lay individual patches of finish over the source image's own structure."""
    finish = FINISHES.get(material)
    if not finish or not strength:
        return base
    cell, worn, intact, _ = finish
    rgb = base.convert("RGB")
    luma = rgb.convert("L")
    rng = Random(seed ^ 0x58BDA31C)
    broad_cell = tuple(max(4, round(length * fraction)) for length, fraction in zip(base.size, cell))
    broad = band_field(base.size, broad_cell, rng, sampler, mirror)
    breakup = band_field(base.size, tuple(max(3, step // 3) for step in broad_cell), rng, sampler, mirror)
    # Use the middle band to break up the larger marks rather than merely
    # brightening individual grains. Smooth transitions avoid tiled borders.
    weather = Image.blend(broad, breakup, 0.24)
    dark = weather.point(lambda v: round(255 * min(1, max(0, (128 - v) / 48)) ** 1.35))
    light = weather.point(lambda v: round(255 * min(1, max(0, (v - 128) / 47)) ** 1.25))
    padded_luma = padded(luma, sampler, 3, mirror)
    edges = ImageChops.difference(padded_luma.filter(ImageFilter.MaxFilter(7)),
                                 padded_luma.filter(ImageFilter.MinFilter(7)))
    edges = edges.crop((3, 3, 3 + base.width, 3 + base.height))
    # Existing mortar, markings and panel joints carry more weight than the finish.
    gate = edges.point(lambda v: max(28, 255 - 5 * v))
    dark, light = (ImageChops.multiply(mask, gate) for mask in (dark, light))
    channels = []
    for channel, shadow, exposed in zip(rgb.split(), worn, intact):
        shade = dark.point(lambda v: round(v * -shadow * strength / 255))
        highlight = light.point(lambda v: round(v * exposed * strength / 255))
        channels.append(ImageChops.add(ImageChops.subtract(channel, shade), highlight))
    return Image.merge("RGBA", (*channels, base.getchannel("A")))
