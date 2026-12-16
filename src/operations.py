"""Image operations for recipes, modeled on the Photoshop filters in Joe Lertola's actions.

Images are float32, 0 = black, 1 = white. Each operation takes (img, ctx, params)
and returns a new image. ctx carries the edge mode, the photo guide and a random
generator. Radii follow Photoshop: Gaussian "radius" is the sigma, Median and
Maximum/Minimum use a round neighborhood of that radius.
"""
import numpy as np
from scipy.ndimage import gaussian_filter, grey_dilation, grey_erosion, map_coordinates, sobel
from skimage.filters.rank import median as rank_median
from skimage.morphology import disk


class Ctx:
    def __init__(self, tileable=True, guide=None, rng=None):
        self.tileable = tileable
        self.mode = "wrap" if tileable else "reflect"
        self.guide = guide
        self.rng = rng or np.random.default_rng()
        self.cache = {}
        self.ghost_no = 0   # which Ghost step in the recipe is running (first, second...)


def _clip(a):
    return np.clip(a, 0.0, 1.0, out=a)


def _disk(r):
    r = max(1, int(round(r)))
    return disk(r).astype(bool)


# ---------- blur and sharpen family ----------
def gaussian_blur(a, c, p):
    return gaussian_filter(a, p["radius"], mode=c.mode)


def median(a, c, p):
    r = max(1, int(round(p["radius"])))
    pad = "wrap" if c.tileable else "reflect"
    u8 = (np.pad(_clip(a.copy()), r, mode=pad) * 255 + 0.5).astype(np.uint8)
    return rank_median(u8, disk(r))[r:-r, r:-r].astype(np.float32) / 255.0


def unsharp_mask(a, c, p):
    d = a - gaussian_filter(a, p["radius"], mode=c.mode)
    if p["threshold"] > 0:
        d[np.abs(d) * 255 < p["threshold"]] = 0
    return _clip(a + p["amount"] / 100.0 * d)


# ---------- blur and sharpen whose radius follows the guide ----------
def _extremes(c, start, full):
    """0 in the midtones, rising to 1 in light and dark areas of the guide.

    start and full are distances from mid gray in percent: with 20 and 80, grays
    from 40% to 60% get 0 and tones darker than 10% or lighter than 90% get 1.
    At most two maps are kept (one per step), so dragging a slider doesn't fill memory.
    """
    key = (id(c.guide), start, full)
    maps = c.cache.setdefault("extremes", {})
    if key not in maps:
        if len(maps) >= 2:
            maps.clear()
        e = np.abs(2 * c.guide - 1)
        s = np.clip((e - start / 100) / max((full - start) / 100, 1e-4), 0, 1)
        maps[key] = (s * s * (3 - 2 * s)).astype(np.float32)
    return maps[key]


def _blur_by_guide(a, c, radius, p):
    """Blend of two blurs, full radius in the midtones and a smaller one in the extremes."""
    big = gaussian_filter(a, radius, mode=c.mode)
    if c.guide is None or p["small"] >= 100:
        return big
    s = _extremes(c, p["start"], p["full"])
    small = gaussian_filter(a, radius * p["small"] / 100, mode=c.mode)
    return big + s * (small - big)


def gaussian_blur_by_guide(a, c, p):
    return _blur_by_guide(a, c, p["radius"], p)


def unsharp_mask_by_guide(a, c, p):
    return _clip(a + p["amount"] / 100.0 * (a - _blur_by_guide(a, c, p["radius"], p)))


def threshold_by_guide(a, guide, strength, soften, tileable=True):
    """Finishing step for the shown and saved image only (not part of the repeated recipe).

    Softens the pattern so each dot becomes a soft hill, then cuts it to black and white
    at a level set by the guide: a low level in light areas (only the dark centers of the
    black dots stay black, so the dots shrink) and a high level in dark areas (the white
    dots shrink). Mid gray is cut at 50%, so the midtone lines stay as they are.
    """
    if guide is None or strength <= 0:
        return a
    b = gaussian_filter(a, soften, mode="wrap" if tileable else "reflect") if soften > 0 else a
    level = 0.5 + strength * (0.5 - guide)
    return np.clip((b - level) / 0.08 + 0.5, 0.0, 1.0)


def threshold_plain(a, level, soften, tileable=True):
    """Finishing step like threshold_by_guide, but with one level for the whole image, so it
    needs no photo. Gray below the level goes black, above it white, with a thin smooth edge."""
    b = gaussian_filter(a, soften, mode="wrap" if tileable else "reflect") if soften > 0 else a
    return np.clip((b - level) / 0.08 + 0.5, 0.0, 1.0)


def high_pass(a, c, p):
    return _clip(a - gaussian_filter(a, p["radius"], mode=c.mode) + 0.5)


def maximum(a, c, p):
    return grey_dilation(a, footprint=_disk(p["radius"]), mode=c.mode)


def minimum(a, c, p):
    return grey_erosion(a, footprint=_disk(p["radius"]), mode=c.mode)


# ---------- tone ----------
def auto_levels(a, c, p):
    lo, hi = np.percentile(a, [p["clip"], 100 - p["clip"]])
    return _clip((a - lo) / max(hi - lo, 1e-4))


def levels(a, c, p):
    lo, hi = p["black"] / 255, p["white"] / 255
    x = _clip((a - lo) / max(hi - lo, 1e-4))
    return x ** (1.0 / p["gamma"])


def balance(a, c, p):
    return _clip(a + p["shift"])


def threshold(a, c, p):
    return (a >= p["level"] / 255).astype(np.float32)


def posterize(a, c, p):
    n = max(2, int(p["levels"]))
    return np.round(a * (n - 1)) / (n - 1)


def invert(a, c, p):
    return 1.0 - a


def solarize(a, c, p):
    return np.where(a > 0.5, 1.0 - a, a)


def add_noise(a, c, p):
    n = c.rng.normal(0, p["amount"] / 100 * 0.5, a.shape).astype(np.float32)
    return _clip(a + n)


# ---------- photo guide ----------
def _guide(c):
    return c.guide if c.guide is not None else None


def photo_steer(a, c, p):
    g = _guide(c)
    return a if g is None else _clip(a + p["strength"] * (g - 0.5))


def photo_mix(a, c, p):
    g = _guide(c)
    w = p["opacity"] / 100
    return a if g is None else (1 - w) * a + w * g


def fill_white_through_photo(a, c, p):
    """The newspaper look's light step: the photo as a selection (white = selected), filled with white."""
    g = _guide(c)
    return a if g is None else a + (1 - a) * g * (p["opacity"] / 100)


def fill_black_through_photo(a, c, p):
    """The newspaper look's dark step: the inverted photo as a selection, filled with black."""
    g = _guide(c)
    return a if g is None else a * (1 - (1 - g) * (p["opacity"] / 100))


# ---------- stylize ----------
def emboss(a, c, p):
    t = np.radians(p["angle"])
    h = p["height"]
    dx, dy = h * np.cos(t), -h * np.sin(t)
    fwd = _shift(a, c, dx, dy)
    back = _shift(a, c, -dx, -dy)
    return _clip(0.5 + (p["amount"] / 100) * (fwd - back) / 2)


def find_edges(a, c, p):
    m = np.hypot(sobel(a, 0, mode=c.mode), sobel(a, 1, mode=c.mode))
    return _clip(1.0 - m * p["strength"])


def glowing_edges(a, c, p):
    """Approximation of Photoshop's Glowing Edges: bright lines on black at edges."""
    s = gaussian_filter(a, max(p["smoothness"] / 4, 0.3), mode=c.mode)
    m = np.hypot(sobel(s, 0, mode=c.mode), sobel(s, 1, mode=c.mode))
    m = gaussian_filter(m, max(p["width"] / 3, 0.3), mode=c.mode)
    return _clip(m * p["brightness"])


# ---------- distort (applied a little every step) ----------
def _shift(a, c, dx, dy):
    h, w = a.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return map_coordinates(a, [yy - dy, xx - dx], order=1, mode="grid-wrap" if c.tileable else "reflect")


def _warp(a, c, key, make):
    k = (key, a.shape, c.tileable)
    if k not in c.cache:
        h, w = a.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        c.cache[k] = make(yy, xx, h, w)
    sy, sx = c.cache[k]
    return map_coordinates(a, [sy, sx], order=1, mode="grid-wrap" if c.tileable else "reflect")


def twirl(a, c, p):
    ang = np.radians(p["angle"])

    def make(yy, xx, h, w):
        cy, cx, R = (h - 1) / 2, (w - 1) / 2, min(h, w) / 2
        dy, dx = yy - cy, xx - cx
        r = np.hypot(dx, dy)
        t = np.arctan2(dy, dx) - ang * np.clip(1 - r / R, 0, 1)
        return cy + r * np.sin(t), cx + r * np.cos(t)
    return _warp(a, c, ("twirl", p["angle"]), make)


def pinch(a, c, p):
    k = p["amount"] / 200

    def make(yy, xx, h, w):
        cy, cx, R = (h - 1) / 2, (w - 1) / 2, min(h, w) / 2
        dy, dx = yy - cy, xx - cx
        r = np.hypot(dx, dy)
        rr = np.where(r < R, R * (np.clip(r / R, 1e-6, 1)) ** (1 - k), r)
        s = np.where(r > 0, rr / np.maximum(r, 1e-6), 1)
        return cy + dy * s, cx + dx * s
    return _warp(a, c, ("pinch", p["amount"]), make)


def zoom_rotate(a, c, p):
    z = 1 + p["zoom"] / 100
    ang = np.radians(p["rotate"])

    def make(yy, xx, h, w):
        cy, cx = (h - 1) / 2, (w - 1) / 2
        dy, dx = (yy - cy) / z, (xx - cx) / z
        ca, sa = np.cos(-ang), np.sin(-ang)
        return cy + dx * sa + dy * ca, cx + dx * ca - dy * sa
    return _warp(a, c, ("zoomrot", p["zoom"], p["rotate"]), make)


def offset(a, c, p):
    return _shift(a, c, p["x"], p["y"])


# ---------- registry ----------
# key: (label, function, [(param, label, min, max, default, decimals), ...])
# ---------- ghost: pixels that stay black (or white) too long get tired (13 Dec 2026) ----------
def ghost(a, c, p):
    """Keeps a ghost layer: each step the image is pasted onto it at 'follow' % opacity, so it is a
    faded memory of recent steps. Then the image is lightened where the ghost is dark (black gets
    tired) and darkened where the ghost is light (white gets tired). The ghost lives in the recipe
    context, so Reset clears it; each color channel has its own. It is kept by the step's place
    among the Ghost steps (not by the step itself), so a timeline key that changes its settings
    keeps the memory going."""
    ghosts = c.cache.setdefault("ghosts", {})
    key = c.ghost_no
    c.ghost_no += 1
    g = ghosts.get(key)
    if g is None or g.shape != a.shape:
        if len(ghosts) >= 4:   # steps removed while running leave old ghosts; keep only a few
            ghosts.pop(next(iter(ghosts)))
        g = a.copy()
    g = g + p["follow"] / 100.0 * (a - g)
    ghosts[key] = g
    return _clip(a + p["black"] / 100.0 * (1.0 - g) - p["white"] / 100.0 * g)


OPS = {
    "gaussian_blur": ("Gaussian Blur", gaussian_blur, [("radius", "Radius px", 0.2, 60, 4, 1)]),
    "median": ("Median", median, [("radius", "Radius px", 1, 60, 4, 0)]),
    "unsharp_mask": ("Unsharp Mask", unsharp_mask, [
        ("amount", "Amount %", 1, 5000, 500, 0), ("radius", "Radius px", 0.2, 250, 8, 1),
        ("threshold", "Threshold", 0, 255, 0, 0)]),
    "gaussian_blur_by_guide": ("Gaussian Blur by guide", gaussian_blur_by_guide, [
        ("radius", "Radius px", 0.2, 60, 2, 1), ("small", "Extremes radius %", 10, 100, 50, 0),
        ("start", "Starts at %", 0, 95, 20, 0), ("full", "Full at %", 5, 100, 80, 0)]),
    "unsharp_mask_by_guide": ("Unsharp Mask by guide", unsharp_mask_by_guide, [
        ("amount", "Amount %", 1, 5000, 500, 0), ("radius", "Radius px", 0.2, 250, 4, 1),
        ("small", "Extremes radius %", 10, 100, 50, 0),
        ("start", "Starts at %", 0, 95, 20, 0), ("full", "Full at %", 5, 100, 80, 0)]),
    "high_pass": ("High Pass", high_pass, [("radius", "Radius px", 0.2, 250, 10, 1)]),
    "maximum": ("Maximum (grow white)", maximum, [("radius", "Radius px", 1, 30, 1, 0)]),
    "minimum": ("Minimum (grow black)", minimum, [("radius", "Radius px", 1, 30, 1, 0)]),
    "auto_levels": ("Auto Levels", auto_levels, [("clip", "Clip %", 0, 10, 0.1, 2)]),
    "levels": ("Levels", levels, [
        ("black", "Black in", 0, 254, 0, 0), ("white", "White in", 1, 255, 255, 0),
        ("gamma", "Gamma", 0.1, 9.99, 1, 2)]),
    "balance": ("Balance (+ white)", balance, [("shift", "Shift", -0.5, 0.5, 0, 3)]),
    "threshold": ("Threshold", threshold, [("level", "Level", 1, 255, 128, 0)]),
    "posterize": ("Posterize", posterize, [("levels", "Levels", 2, 32, 4, 0)]),
    "invert": ("Invert", invert, []),
    "solarize": ("Solarize", solarize, []),
    "add_noise": ("Add Noise", add_noise, [("amount", "Amount %", 0, 100, 10, 1)]),
    "photo_steer": ("Photo steer", photo_steer, [("strength", "Strength", 0, 1, 0.3, 3)]),
    "photo_mix": ("Photo mix", photo_mix, [("opacity", "Opacity %", 0, 100, 15, 1)]),
    "fill_white_through_photo": ("Fill white through photo (light areas)", fill_white_through_photo,
                                 [("opacity", "Opacity %", 0, 100, 100, 1)]),
    "fill_black_through_photo": ("Fill black through photo (dark areas)", fill_black_through_photo,
                                 [("opacity", "Opacity %", 0, 100, 100, 1)]),
    "emboss": ("Emboss", emboss, [
        ("angle", "Angle", -180, 180, -45, 0), ("height", "Height px", 1, 20, 3, 0),
        ("amount", "Amount %", 1, 500, 100, 0)]),
    "find_edges": ("Find Edges", find_edges, [("strength", "Strength", 0.1, 20, 4, 1)]),
    "glowing_edges": ("Glowing Edges (approx.)", glowing_edges, [
        ("width", "Edge width", 1, 14, 4, 0), ("brightness", "Brightness", 0.5, 20, 6, 1),
        ("smoothness", "Smoothness", 1, 15, 8, 0)]),
    "twirl": ("Twirl", twirl, [("angle", "Angle", -90, 90, 2, 2)]),
    "pinch": ("Pinch", pinch, [("amount", "Amount", -50, 50, 2, 2)]),
    "zoom_rotate": ("Zoom and rotate", zoom_rotate, [
        ("zoom", "Zoom %", -10, 10, 0.5, 2), ("rotate", "Rotate deg", -10, 10, 0, 2)]),
    "offset": ("Offset (drift)", offset, [("x", "X px", -20, 20, 1, 1), ("y", "Y px", -20, 20, 0, 1)]),
    "ghost": ("Ghost (keep animation going)", ghost, [
        ("follow", "Ghost follows %", 1, 30, 5, 1), ("black", "Tired black %", 0, 100, 50, 0),
        ("white", "Tired white %", 0, 100, 0, 0)]),
}


def default_params(op):
    return {k: d for k, _l, _lo, _hi, d, _dec in OPS[op][2]}


def make_step(op, **params):
    p = default_params(op)
    p.update(params)
    return {"op": op, "on": True, "p": p}


def run_recipe(a, recipe, ctx, radius_scale=1.0):
    """Run each step that is on. radius_scale multiplies every step's radius (the recipe's
    own numbers are not changed): 2 gives the same kind of pattern at twice the size."""
    ctx.ghost_no = 0
    for s in recipe:
        if s.get("on", True):
            p = s["p"]
            if radius_scale != 1.0 and "radius" in p:
                p = dict(p, radius=p["radius"] * radius_scale)
            a = OPS[s["op"]][1](a, ctx, p).astype(np.float32, copy=False)
    return a


# Plain descriptions shown in the app's step settings.
DESCRIPTIONS = {
    "gaussian_blur": "Photoshop's Gaussian Blur. Softens the image; the radius sets how far apart the lines end up.",
    "median": "Photoshop's Median. Rounds off corners and removes specks without softening edges much.",
    "unsharp_mask": "Photoshop's Unsharp Mask. Pushes gray back toward black and white; the radius sets line spacing along with the blur.",
    "gaussian_blur_by_guide": "Gaussian Blur whose radius follows the guide image (the photo): full radius "
                              "in mid grays, smaller in light and dark areas, so the dots there come out "
                              "smaller and closer together. Use it in place of Gaussian Blur, together with "
                              "Unsharp Mask by guide in place of Unsharp Mask, with the same last three "
                              "settings in both. Extremes radius %: the radius in the lightest and darkest "
                              "areas (50 = half). Starts at and Full at: how far from mid gray the radius "
                              "starts to shrink and where it reaches its smallest (20 and 80: grays from 40% "
                              "to 60% keep the full radius, tones darker than 10% or lighter than 90% get the "
                              "smallest). Without a photo it is a plain Gaussian Blur.",
    "unsharp_mask_by_guide": "Unsharp Mask whose radius follows the guide image, the partner of Gaussian "
                             "Blur by guide: full radius in mid grays, smaller in light and dark areas. "
                             "Give it the same Extremes radius, Starts at and Full at as the blur step. "
                             "Without a photo it is a plain Unsharp Mask.",
    "high_pass": "Photoshop's High Pass. Keeps edges and detail, turns flat areas mid gray.",
    "maximum": "Photoshop's Maximum. White areas grow by the radius, black lines get thinner.",
    "minimum": "Photoshop's Minimum. Black areas grow by the radius, black lines get thicker.",
    "auto_levels": "Stretches the darkest gray to black and the lightest to white.",
    "levels": "Photoshop's Levels: black point, white point and midtones.",
    "balance": "Adds a little white (positive) or black (negative) every step. Shifts the pattern toward thin or thick lines.",
    "threshold": "Every pixel becomes pure black or pure white.",
    "posterize": "Reduces the image to a few gray levels.",
    "invert": "Black becomes white and white becomes black.",
    "solarize": "Photoshop's Solarize: light tones are inverted, dark tones kept.",
    "add_noise": "Adds random speckle every step, which keeps the pattern moving.",
    "photo_steer": "Uses the guide image (the photo). Every step, adds a little white where the photo is light "
                   "and a little black where it is dark, then the next sharpen decides each pixel. "
                   "Light areas end up as dots or thin lines, dark areas as thick lines. The pattern stays pure "
                   "black and white. Put it between the blur and the sharpen. Try 0.2 to 0.6. Near 1, large "
                   "dark and light areas go solid black or white.",
    "photo_mix": "Uses the guide image. Blends a little of the photo itself over the pattern every step, like "
                 "pasting the photo on top at low opacity. Gives softer, grayer results than steer.",
    "fill_white_through_photo": "Uses the guide image (the photo) as a selection and fills it with white every "
                                "step. The lighter the photo, the more white, so the pattern shrinks to black "
                                "dots in light areas. Use it with Fill black through photo. Opacity: higher "
                                "keeps the picture closer to the photo.",
    "fill_black_through_photo": "Uses the guide image (the photo), inverted, as a selection and fills it with "
                                "black every step. The darker the photo, the more black, so only white dots are "
                                "left in dark areas. Use it with Fill white through photo. Opacity: higher keeps "
                                "the picture closer to the photo.",
    "emboss": "Photoshop's Emboss. Gives a raised relief look.",
    "find_edges": "Photoshop's Find Edges: dark lines where the image changes, white elsewhere.",
    "glowing_edges": "An approximation of Photoshop's Glowing Edges: bright edge lines on black.",
    "twirl": "Turns the middle of the image a little every step. Gives spiraling growth over time.",
    "pinch": "Pulls the image toward the center (positive) or pushes it out (negative) a little every step.",
    "zoom_rotate": "Zooms and turns the whole image a little every step.",
    "offset": "Slides the image a few pixels every step, so the pattern drifts.",
    "ghost": "Keeps the pattern moving for good. Keeps a ghost layer: every step the image is pasted onto it "
             "at 'Ghost follows' % opacity, so the ghost is a faded memory of the last steps (5% remembers "
             "about 20). Where the ghost is dark the image is lightened by 'Tired black' %, so pixels that "
             "have been black a long time turn white, rest, and can turn black again: black travels in waves, "
             "rings and spirals. 'Tired white' darkens where the ghost is light, so white gets tired too: "
             "stripes that keep flowing, and from a dot a steady pulse of rings. Put it after the sharpen. "
             "Too strong (or with very fine recipes) and the waves cancel out to plain white; Tired white "
             "keeps that from happening. Try follows 5 with black 50, or black 25 and white 25.",
}

# One line for the steps whose description is long; the app shows the full one behind a "?".
SHORT_DESCRIPTIONS = {
    "gaussian_blur_by_guide": "Gaussian Blur with a smaller radius in the photo's light and dark areas, "
                              "for smaller dots there.",
    "unsharp_mask_by_guide": "The partner of Gaussian Blur by guide. Give it the same last three settings.",
    "photo_steer": "Every step, lightens the pattern where the photo is light and darkens it where it is dark.",
    "photo_mix": "Blends a little of the photo over the pattern every step. Softer and grayer than steer.",
    "fill_white_through_photo": "Fills the photo's light areas with white every step, so only black dots are left there.",
    "fill_black_through_photo": "Fills the photo's dark areas with black every step, so only white dots are left there.",
    "ghost": "Keeps the pattern moving for good. Pixels that stay black a long time get tired and turn white.",
}
