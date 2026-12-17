"""The one-click newspaper look (app v4.3): a photo as a drawing in dots and lines, like the portraits
some newspapers print.

newspaper_settings(photo, color) is everything the look needs, as a settings dict like the ones the app
saves. The values are from one of Joe Lertola's own portraits, except the guide's black and white
points, which come from the photo's own tones, and Tileable, which is off so the pattern doesn't wrap
around and leave marks at the edges. His Radius scale of 1.2 is built into the two radii (2.4 and 4.8),
so the look starts at Radius scale 1, like everything else in the app.
"""
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from engine import open_image
from operations import make_step

NAME = "Newspaper look"       # the recipe's name
STEPS = 300                   # Run stops each time it has gone this many steps
LONG_SIDE = 1250              # every photo is made this size, so the dots suit it
LEAST_RANGE = 85              # the black and white points are never closer than this


def photo_tones(path, channel="Gray"):
    """Black and white points for the guide, from the tones in the photo's detail: flat areas, such as
    a plain wall or a clear sky, count very little, and the middle of the photo counts most."""
    im = open_image(path)
    im = im.convert("RGB").getchannel(channel[0]) if channel in ("Red", "Green", "Blue") else im.convert("L")
    k = 400 / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    a = np.asarray(im, dtype=float)
    mean = gaussian_filter(a, 6)
    detail = np.sqrt(np.maximum(gaussian_filter(a * a, 6) - mean * mean, 0))
    h, w = a.shape
    y, x = np.mgrid[0:h, 0:w]
    middle = np.exp(-(((y / h - 0.5) / 0.35) ** 2 + ((x / w - 0.5) / 0.35) ** 2) / 2)
    weight = np.clip(detail / 12, 0.02, 1) * middle
    order = np.argsort(a, axis=None)
    share = np.cumsum(weight.ravel()[order])
    black, white = np.interp([0.18 * share[-1], 0.78 * share[-1]], share, a.ravel()[order])
    if white - black < LEAST_RANGE:
        half = LEAST_RANGE / 2
        mid = min(max((black + white) / 2, half), 255 - half)
        black, white = mid - half, mid + half
    return float(round(black)), float(round(white))


def newspaper_settings(photo, color=False):
    black, white = photo_tones(photo)
    return {
        "recipe_name": NAME,
        "recipe": [make_step("fill_black_through_photo", opacity=60.7),
                   make_step("fill_white_through_photo", opacity=60.7),
                   make_step("gaussian_blur_by_guide", radius=2.4, small=50, start=20, full=80),
                   make_step("unsharp_mask", amount=500, radius=4.8, threshold=0)],
        "steps_per_frame": 3, "step_size": 1.0, "radius_scale": 1.0, "tileable": False,
        "start": {"from": "Photo", "color": color, "photo": str(photo), "width": LONG_SIDE, "height": LONG_SIDE},
        "guide": {"channel": "Gray", "black": black, "white": white, "gamma": 1.0, "blur": 0.0, "invert": False},
        "finish": {"on": True, "strength": 0.84, "soften": 1.0, "plain_on": False},
        "shape": {"shape": "None"},
    }


def fit_points(d, photo):
    """Settings made with one photo, about to be used with another: set the guide's black and white points
    from the new photo's tones, in the settings d. Points left at 0 and 255 were never set, so they stay.
    In a movie whose keys have different points, the others move along with the first ones.
    Returns the new points, or None if there were none to set."""
    guides = [g for g in [d.get("guide"), *(k.get("guide") for k in (d.get("timeline") or {}).get("keys", []))]
              if g and (g.get("black", 0), g.get("white", 255)) != (0, 255)]
    if not guides:
        return None
    b0, w0 = guides[0].get("black", 0), guides[0].get("white", 255)
    channel = "Gray" if (d.get("start") or {}).get("color") else guides[0].get("channel", "Gray")
    b1, w1 = photo_tones(photo, channel)
    k = (w1 - b1) / max(w0 - b0, 1)
    for g in guides:
        black, white = (round(b1 + (g.get(n, v) - b0) * k) for n, v in (("black", 0), ("white", 255)))
        g["black"] = float(min(max(black, 0), 254))
        g["white"] = float(min(max(white, g["black"] + 1), 255))
    return b1, w1
