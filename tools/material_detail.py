"""Deterministic, sampler-aware surface detail for reference artwork."""

from collections import deque
from dataclasses import dataclass
from random import Random

from PIL import Image, ImageChops, ImageFilter


@dataclass(frozen=True)
class Recipe:
    description: str
    # Fine, middle and broad feature sizes in output pixels, with signed-luma amplitudes.
    bands: tuple[tuple[int, int, int], ...]


RECIPES = {
    "asphalt": Recipe("Angular aggregate, compacted grit and subdued wear",
                      ((2, 2, 18), (5, 4, 12), (19, 13, 7))),
    "grass": Recipe("Slender vegetation grain over clustered turf variation",
                    ((2, 5, 22), (5, 8, 14), (17, 13, 10))),
    "concrete": Recipe("Mineral flecks, small pores and broad weathering",
                       ((2, 2, 10), (6, 4, 17), (27, 21, 9))),
    "painted-metal": Recipe("Directional metal grain, enamel stipple and wear",
                            ((5, 2, 12), (3, 3, 10), (24, 17, 8))),
    "vehicle": Recipe("Fine enamel grain and soft panel-scale variation",
                      ((4, 2, 12), (4, 5, 10), (25, 20, 7))),
    "running-gear": Recipe("Steel or rubber grain within the source tread pattern",
                           ((2, 4, 17), (7, 3, 15), (16, 12, 8))),
    "facade": Recipe("Fine mineral detail and subtle directional masonry variation",
                     ((3, 2, 13), (9, 4, 13), (21, 10, 8))),
    "industrial": Recipe("Directional machinery grain, pitting and mild oxidation",
                         ((2, 6, 17), (6, 3, 13), (17, 21, 8))),
    "neutral": Recipe("Gentle grain in source colors for an uncertain opaque material",
                      ((2, 2, 7), (5, 4, 5), (19, 15, 4))),
}


def padded(image, periodic, pad, mirror=(False, False)):
    """Extend each axis with native repeat, reflection or edge clamping."""
    width, height = image.size
    result = Image.new(image.mode, (width + 2 * pad, height + 2 * pad))
    result.paste(image, (pad, pad))
    for left in (True, False):
        span = pad if periodic[0] or mirror[0] else 1
        start = 0 if left != periodic[0] else width - span
        strip = image.crop((start, 0, start + span, height))
        if mirror[0]:
            strip = strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        result.paste(strip.resize((pad, height), Image.Resampling.NEAREST),
                     (0 if left else pad + width, pad))
    for top in (True, False):
        span = pad if periodic[1] or mirror[1] else 1
        start = 0 if top != periodic[1] else height - span
        strip = result.crop((0, pad + start, result.width, pad + start + span))
        if mirror[1]:
            strip = strip.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        result.paste(strip.resize((result.width, pad), Image.Resampling.NEAREST),
                     (0, 0 if top else pad + height))
    return result


def band_field(size, cell, rng, periodic, mirror):
    """Interpolate a seeded lattice across the tile boundaries."""
    width, height = (max(2, round(length / step)) for length, step in zip(size, cell))
    lattice = Image.frombytes("L", (width, height), rng.randbytes(width * height))
    lattice = padded(lattice, periodic, 2, mirror)
    return lattice.resize(size, Image.Resampling.BICUBIC, box=(2, 2, width + 2, height + 2))


def add_detail(base, material, sampler, mirror, seed, strength):
    """Add bounded, edge-aware signed luminance while retaining source chroma."""
    rgb = base.convert("RGB")
    luma = rgb.convert("L")
    border = padded(luma, sampler, 2, mirror)
    edges = ImageChops.difference(border.filter(ImageFilter.MaxFilter(5)),
                                 border.filter(ImageFilter.MinFilter(5)))
    edges = edges.crop((2, 2, 2 + luma.width, 2 + luma.height))
    gate = edges.point(lambda v: max(35, 255 - 4 * v))
    gate = ImageChops.multiply(gate, base.getchannel("A"))
    rng = Random(seed)
    relief = Image.new("L", base.size, 128)
    for x, y, amplitude in RECIPES[material].bands:
        field = band_field(base.size, (x, y), rng, sampler, mirror)
        # Bias sparse aggregate and pores toward the tails of the fine pattern.
        if material in {"asphalt", "concrete", "industrial"} and x <= 6 and y <= 6:
            field = field.point(lambda v: 128 + round((v - 128) * abs(v - 128) / 128))
        field = field.point(lambda v: 128 + round((v - 128) * amplitude * strength / 128))
        relief = ImageChops.add(relief, field, offset=-128)
    positive = ImageChops.multiply(relief.point(lambda v: max(0, v - 128)), gate)
    negative = ImageChops.multiply(relief.point(lambda v: max(0, 128 - v)), gate)
    channels = [ImageChops.subtract(ImageChops.add(c, positive), negative) for c in rgb.split()]
    return Image.merge("RGBA", (*channels, base.getchannel("A")))


def bleed_rgb(source):
    """Extend covered colors into hidden texels before RGB-only resampling or inference."""
    rgb = source.convert("RGB")
    alpha = source.getchannel("A")
    if alpha.getextrema()[0] == 255:
        return rgb
    # Propagate exact covered colors over transparent texels. A quantized
    # premultiplied blur could skew hue when very little coverage is present.
    colors = bytearray(rgb.tobytes())
    weights = bytearray(alpha.tobytes())
    width, height = source.size
    pending = deque(i for i, a in enumerate(weights) if a)
    while pending:
        index = pending.popleft()
        y, x = divmod(index, width)
        for neighbor, valid in ((index - 1, x > 0), (index + 1, x + 1 < width),
                                (index - width, y > 0), (index + width, y + 1 < height)):
            if valid and not weights[neighbor]:
                colors[3 * neighbor:3 * neighbor + 3] = colors[3 * index:3 * index + 3]
                weights[neighbor] = 1
                pending.append(neighbor)
    return Image.frombytes("RGB", source.size, bytes(colors))


def preserve_cutout_coverage(alpha, coverage):
    """Find the alpha gain with the closest representable 0.5-test coverage."""
    target = coverage * alpha.width * alpha.height
    histogram = alpha.histogram()
    candidates = [128] + [level for level, count in enumerate(histogram) if level and count]
    tail = [0] * 256
    tail[-1] = histogram[-1]
    for level in range(254, -1, -1):
        tail[level] = tail[level + 1] + histogram[level]
    threshold = min(candidates, key=lambda level: (abs(target - tail[level]), abs(level - 128)))
    return alpha.point(lambda v: min(255, int(v * 128 / threshold)))
