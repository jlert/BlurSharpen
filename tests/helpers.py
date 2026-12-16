"""Shared by the tests. Import it before the app: it finds the app's code, and puts a temporary folder in
place of yours for presets and shapes, so the tests never touch your own. No test needs a photo of a real
person or place: portrait() and dark_scene() draw made-up ones."""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parent.parent
FILES = Path(__file__).resolve().parent / "files"   # settings files from older versions of the app
TMP = Path(tempfile.mkdtemp(prefix="blur_sharpen_test_"))
atexit.register(shutil.rmtree, TMP, True)
os.environ["BLUR_SHARPEN_FOLDER"] = str(TMP / "user")
sys.path.insert(0, str(ROOT / "src"))


def _photo(w, h, back, parts, seed):
    """Soft ovals on a plain background, with a little texture. parts: (x, y, half width, half height,
    (red, green, blue)), the first four as a share of the picture."""
    y, x = np.mgrid[0:h, 0:w]
    a = np.empty((h, w, 3), np.float32)
    a[:] = back
    for cx, cy, rx, ry, color in parts:
        inside = np.clip((1 - np.hypot((x / w - cx) / rx, (y / h - cy) / ry)) * 12, 0, 1)[..., None]
        shade = 1.12 - 0.35 * np.clip((x / w - cx) / rx * 0.5 + 0.5, 0, 1)[..., None]   # light from the left
        a = a * (1 - inside) + np.asarray(color, np.float32) * shade * inside
    noise = gaussian_filter(np.random.default_rng(seed).normal(size=(h, w)), 1.5)
    return np.clip(a + (noise / noise.std() * 5)[..., None], 0, 255).astype(np.uint8)


def portrait(name="portrait.tif"):
    """A face and shoulders in front of a plain background, 830 x 1000."""
    skin, hair, dark = (205, 160, 135), (70, 50, 40), (45, 35, 35)
    a = _photo(830, 1000, (150, 155, 165), [
        (0.5, 1.05, 0.48, 0.28, (60, 75, 110)), (0.5, 0.40, 0.31, 0.36, hair), (0.5, 0.48, 0.26, 0.33, skin),
        (0.40, 0.43, 0.050, 0.022, dark), (0.60, 0.43, 0.050, 0.022, dark), (0.40, 0.385, 0.07, 0.014, hair),
        (0.60, 0.385, 0.07, 0.014, hair), (0.5, 0.54, 0.035, 0.05, (175, 125, 105)), (0.5, 0.66, 0.09, 0.022, (150, 70, 70))], 1)
    path = TMP / name
    Image.fromarray(a).save(path)
    return str(path)


def dark_scene(name="dark_scene.jpg"):
    """Two dark shapes with bright eyes on a light floor, 1000 x 752: most of the detail is in the darks."""
    black, eye = (28, 26, 30), (190, 200, 90)
    parts = [(0.5, 0.5, 0.44, 0.40, black)]
    for cx in (0.34, 0.64):
        parts += [(cx, 0.45, 0.15, 0.24, (48, 44, 50)), (cx - 0.05, 0.40, 0.028, 0.028, eye), (cx + 0.05, 0.40, 0.028, 0.028, eye),
                  (cx, 0.52, 0.02, 0.02, (95, 70, 75))]
    path = TMP / name
    Image.fromarray(_photo(1000, 752, (205, 195, 185), parts, 2)).save(path, quality=95)
    return str(path)
