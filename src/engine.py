"""Blur/sharpen reaction diffusion engine.

Image values run 0 (black) to 1 (white). Each step runs the recipe (a list of
operations from operations.py, like a Photoshop action), then the optional
shape mask forces everything outside the shape to white.

Color mode (ColorSim) runs three of these, one per channel (red, green, blue),
each guided by its own channel of the photo, and shows and saves them as one
color image.
"""
import copy
import struct
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageOps

from operations import Ctx, run_recipe, threshold_by_guide, threshold_plain
from presets import BUILT_IN


def open_image(path):
    """An image file as a Pillow image, the right way up: phones store some photos sideways with a note
    to turn them. HEIC, the iPhone's own format, is read by Qt, since Pillow can't."""
    if str(path).lower().endswith((".heic", ".heif")):
        from PyQt6.QtGui import QImage, QImageReader
        QImageReader.setAllocationLimit(1024)   # megabytes; enough for the largest phone photos
        r = QImageReader(str(path))
        r.setAutoTransform(True)
        q = r.read()
        if q.isNull():
            raise OSError(f"can't read {path}: {r.errorString()}")
        q = q.convertToFormat(QImage.Format.Format_RGB888)
        return Image.frombytes("RGB", (q.width(), q.height()), q.constBits().asstring(q.sizeInBytes()),
                               "raw", "RGB", q.bytesPerLine())
    im = Image.open(path)
    return im if im.getexif().get(0x0112, 1) == 1 else ImageOps.exif_transpose(im)


def load_gray(path, size, channel="Gray"):
    """Load an image as 0..1, fitted to size (width, height). channel: Gray, Red, Green or Blue."""
    im = open_image(path)
    if channel in ("Red", "Green", "Blue"):
        im = im.convert("RGB").getchannel("RGB".index(channel[0]))
    else:
        im = im.convert("L")
    im = im.resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


_shape_cache = {}


def load_shape(path, size):
    """A shape file as a mask of size (width, height): 1 where the pattern may grow, 0 outside.
    SVG, or a PNG with a see-through background: the filled part is the shape, kept in proportion
    and centered. Any other image: white is the shape, stretched to the size (as before)."""
    path = str(path)
    w, h = size
    try:
        from os.path import getmtime
        key = (path, getmtime(path), w, h)
    except OSError:
        key = None
    if key in _shape_cache:
        return _shape_cache[key].copy()
    if path.lower().endswith(".svg"):
        m = _svg_alpha(path, w, h) > 127
    else:
        im = Image.open(path)
        a = im.convert("RGBA").getchannel("A") if "A" in im.getbands() or "transparency" in im.info else None
        if a is not None and a.getextrema()[0] < 255:   # has see-through parts
            s = min(w / im.width, h / im.height)
            nw, nh = max(1, round(im.width * s)), max(1, round(im.height * s))
            canvas = Image.new("L", (w, h), 0)
            canvas.paste(a.resize((nw, nh), Image.LANCZOS), ((w - nw) // 2, (h - nh) // 2))
            m = np.asarray(canvas) > 127
        else:
            m = load_gray(path, size) > 0.5
    m = m.astype(np.float32)
    if key:
        if len(_shape_cache) >= 4:
            _shape_cache.pop(next(iter(_shape_cache)))
        _shape_cache[key] = m
    return m.copy()


def _svg_alpha(path, w, h):
    """Draw an SVG fitted inside w x h (in proportion, centered); return its opacity, 0..255."""
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer
    r = QSvgRenderer(path)
    if not r.isValid():
        raise ValueError(f"can't read the SVG file {path}")
    vb = r.viewBoxF()
    s = min(w / vb.width(), h / vb.height())
    sw, sh = vb.width() * s, vb.height() * s
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF((w - sw) / 2, (h - sh) / 2, sw, sh))
    p.end()
    a = np.frombuffer(img.constBits().asstring(img.sizeInBytes()), np.uint8)
    return a.reshape(h, img.bytesPerLine() // 4, 4)[:, :w, 3]   # blue, green, red, alpha in memory


def load_rgb(path, size):
    """Load an image as 0..1 red, green and blue, shape (height, width, 3), fitted to size."""
    im = open_image(path).convert("RGB").resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def save_png16(path, a):
    """Write a 16-bit PNG (gray or RGB) from 0..1 floats. Pillow can't write 16-bit RGB."""
    a = (np.clip(a, 0, 1) * 65535 + 0.5).astype(">u2")
    h, w = a.shape[:2]
    color = 2 if a.ndim == 3 else 0
    rows = np.zeros((h, 1 + a[0].size * 2), np.uint8)   # filter byte 0, then the row
    rows[:, 1:] = a.reshape(h, -1).view(np.uint8)
    z = zlib.compressobj(6)
    idat = b"".join(z.compress(rows[i:i + 256].tobytes()) for i in range(0, h, 256)) + z.flush()

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, color, 0, 0, 0))
                + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


def fit_size(path, long_side):
    """Width, height for an image scaled so its long side is long_side."""
    w, h = open_image(path).size
    s = long_side / max(w, h)
    return max(8, round(w * s)), max(8, round(h * s))


def key_scale(keys, f):
    """Radius scale at frame f of a timeline (the scale that carries frame f to f + 1).
    keys: frame -> key. A key with blend_scale on is reached gradually from the key before it,
    growing (or shrinking) by the same percent each frame; otherwise the scale jumps at the key.
    Keys from before v3.3 have no blend_scale and jump."""
    k0 = max(k for k in keys if k <= f)
    s0 = keys[k0].get("radius_scale", 1.0)
    later = [k for k in keys if k > f]
    if not later:
        return s0
    k1 = min(later)
    if not keys[k1].get("blend_scale", False):
        return s0
    s1 = keys[k1].get("radius_scale", 1.0)
    return s0 * (s1 / s0) ** ((f - k0) / (k1 - k0))


def finish_for(fin):
    """What Sim.finish should be for a settings file's or key's finish entry. Files from before
    v3.6 have no plain threshold, so theirs is off. Only one runs; by guide wins if both are on."""
    if fin.get("on"):
        return {"strength": fin["strength"], "soften": fin["soften"]}
    if fin.get("plain_on"):
        return {"level": fin.get("level", 0.5), "soften": fin.get("plain_soften", 2.0)}
    return None


class Sim:
    def __init__(self, width=800, height=800):
        self.width, self.height = width, height
        self.recipe = copy.deepcopy(BUILT_IN["BlurSharpen Small (3 / 6)"])
        self.tileable = True
        self.step_size = 1.0   # how far each step goes toward the recipe's result (1 = all the way)
        self.radius_scale = 1.0   # multiplies every radius in the recipe (bigger or smaller pattern)
        self.guide = None   # photo, 0..1
        self.mask = None    # 1 inside the shape, 0 outside
        self.outside = 1.0  # the value outside the shape: 1 white (as before), 0 black
        self.finish = None  # see finish_for: a threshold on the shown and saved image only
        self.steps = 0
        self.img = np.ones((height, width), np.float32)
        self.ctx = Ctx()

    # ---- seeds ----
    def seed_noise(self, rng_seed=None):
        rng = np.random.default_rng(rng_seed)
        self.img = rng.random((self.height, self.width), dtype=np.float32)
        self._apply_mask()
        self.steps = 0

    def seed_dot(self, radius=3, offset=(0, 0), pos=(0.5, 0.5)):
        """A black dot on white. pos: where, as fractions of width and height from the top left
        (0.5, 0.5 is the center); offset: a further shift in pixels (y, x)."""
        self.img = np.ones((self.height, self.width), np.float32)
        yy, xx = np.ogrid[:self.height, :self.width]
        cy, cx = self.height * pos[1] + offset[0], self.width * pos[0] + offset[1]
        self.img[(yy - cy) ** 2 + (xx - cx) ** 2 <= radius ** 2] = 0.0
        self._apply_mask()
        self.steps = 0

    def seed_image(self, arr):
        self.img = arr.astype(np.float32).copy()
        self._apply_mask()
        self.steps = 0

    # ---- masks ----
    def circle_mask(self, fraction=0.9):
        yy, xx = np.ogrid[:self.height, :self.width]
        cy, cx = self.height / 2, self.width / 2
        r = fraction * min(self.width, self.height) / 2
        self.mask = ((yy - cy) ** 2 + (xx - cx) ** 2 <= r ** 2).astype(np.float32)

    def _apply_mask(self):
        if self.mask is not None:
            self.img = self.img * self.mask + (1.0 - self.mask) * self.outside

    # ---- the process ----
    def step(self, n=1):
        if self.ctx.tileable != self.tileable or self.ctx.guide is not self.guide:
            ghosts = self.ctx.cache.get("ghosts")
            self.ctx = Ctx(self.tileable, self.guide, self.ctx.rng)
            if ghosts:   # a key that changes the guide keeps the Ghost step's memory going
                self.ctx.cache["ghosts"] = ghosts
        for _ in range(n):
            new = run_recipe(self.img, self.recipe, self.ctx, self.radius_scale)
            if self.step_size < 1.0:   # go only part of the way: smaller changes, smoother animation
                new = self.img + self.step_size * (new - self.img)
            self.img = new
            self._apply_mask()
            self.steps += 1

    # ---- timeline: exact copies of the running state ----
    def seed_random(self, n):
        """Fixed random numbers for recipe steps that add noise, so a rerun gives the same frames."""
        self.ctx.rng = np.random.default_rng(n)

    def snapshot(self):
        """Everything needed to carry on exactly from here: the image, the step count, the
        random generator's place and the Ghost step's memory."""
        return {"img": self.img.copy(), "steps": self.steps,
                "rng": copy.deepcopy(self.ctx.rng.bit_generator.state),
                "ghosts": {k: g.copy() for k, g in self.ctx.cache.get("ghosts", {}).items()}}

    def restore(self, snap):
        self.img = snap["img"].copy()
        self.steps = snap["steps"]
        self.ctx.rng.bit_generator.state = copy.deepcopy(snap["rng"])
        self.ctx.cache["ghosts"] = {k: g.copy() for k, g in snap["ghosts"].items()}

    # ---- output ----
    def output(self):
        """The image as shown and saved: the pattern, plus the finish if it is on.
        The finish never changes the pattern itself, so the next step is unaffected."""
        a = self.img
        fin = self.finish
        if fin and ("level" in fin or self.guide is not None):
            if "level" in fin:
                a = threshold_plain(a, fin["level"], fin["soften"], self.tileable)
            else:
                a = threshold_by_guide(a, self.guide, fin["strength"], fin["soften"], self.tileable)
            if self.mask is not None:
                a = a * self.mask + (1.0 - self.mask) * self.outside
        return a

    def to_uint8(self):
        return (np.clip(self.output(), 0, 1) * 255 + 0.5).astype(np.uint8)

    def save(self, path, bits16=False):
        a = self.output()
        if bits16 and a.ndim == 3:
            save_png16(path, a)
        elif bits16:
            Image.fromarray((np.clip(a, 0, 1) * 65535 + 0.5).astype(np.uint16)).save(path)
        else:
            Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


def _shared(name):
    """A setting that is the same for all three channels."""
    def get(self):
        return getattr(self.chans[0], name)

    def put(self, v):
        for c in self.chans:
            setattr(c, name, v)
    return property(get, put)


class ColorSim(Sim):
    """Color mode: red, green and blue each run alone as their own Sim, each guided by its
    own channel of the photo, then shown and saved together as one color image."""
    recipe = _shared("recipe")
    tileable = _shared("tileable")
    step_size = _shared("step_size")
    radius_scale = _shared("radius_scale")
    finish = _shared("finish")
    mask = _shared("mask")
    outside = _shared("outside")
    _pool = None

    def __init__(self, width=800, height=800):
        self.chans = [Sim(width, height) for _ in range(3)]
        self.width, self.height = width, height
        self._guide = None

    @property
    def guide(self):
        """The color guide, shape (height, width, 3); each channel gets its own copy."""
        return self._guide

    @guide.setter
    def guide(self, g):
        self._guide = g
        for i, c in enumerate(self.chans):
            c.guide = None if g is None else np.ascontiguousarray(g[..., i], dtype=np.float32)

    @property
    def steps(self):
        return self.chans[0].steps

    @property
    def img(self):
        return np.stack([c.img for c in self.chans], axis=-1)

    def seed_noise(self, rng_seed=None, color=False):
        """color=False: the same noise in all three channels. color=True: a different noise in each
        (this number and the next two)."""
        if rng_seed is None:
            rng_seed = int(np.random.default_rng().integers(1 << 30))
        for i, c in enumerate(self.chans):
            c.seed_noise(rng_seed + (i if color else 0))

    def seed_dot(self, radius=3, color=False, positions=None):
        """color=True: three dots, one per channel, each a few pixels off its position (a small
        triangle) so that three dots at the same place don't sit on top of each other.
        positions: (x, y) fractions per dot (red, green, blue); default all at the center.
        color=False: one dot at positions[0] in all three channels."""
        positions = list(positions or [(0.5, 0.5)] * 3)
        d = max(3.0, 1.3 * radius) if color else 0.0
        for i, (c, ang) in enumerate(zip(self.chans, (-90, 30, 150))):
            t = np.radians(ang)
            c.seed_dot(radius, (d * np.sin(t), d * np.cos(t)), positions[i] if color else positions[0])

    def seed_image(self, arr):
        for i, c in enumerate(self.chans):
            c.seed_image(arr[..., i] if arr.ndim == 3 else arr)

    def circle_mask(self, fraction=0.9):
        self.chans[0].circle_mask(fraction)
        self.mask = self.chans[0].mask

    def seed_random(self, n):
        for i, c in enumerate(self.chans):
            c.seed_random(n + i)

    def snapshot(self):
        return [c.snapshot() for c in self.chans]

    def restore(self, snap):
        for c, s in zip(self.chans, snap):
            c.restore(s)

    def step(self, n=1):
        if ColorSim._pool is None:
            ColorSim._pool = ThreadPoolExecutor(3)
        list(ColorSim._pool.map(lambda c: c.step(n), self.chans))

    def output(self):
        return np.stack([c.output() for c in self.chans], axis=-1)
