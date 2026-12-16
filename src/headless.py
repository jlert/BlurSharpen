"""Run the app's engine without the window, from the same settings the app saves.

render(settings) does what the app does on Start over and then Run for settings["steps"]
steps, so every image made here can be opened again in the app with Load settings.
save(sim, png_path, settings) writes the PNG and its settings .json side by side.
"""
import copy
import json
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

from engine import ColorSim, Sim, finish_for, key_scale, load_gray, load_rgb, load_shape
from version import VERSION


def settings(recipe, name, width=800, height=800, steps=300, start="Random noise", color=False,
             noise_number=1, dot_radius=3, photo=None, guide=None, finish=None, shape="None",
             circle_size=0.9, mask=None, tileable=True, step_size=1.0, dots=None, outside_black=False, shape_file=None,
             radius_scale=1.0):
    """A settings dict in the app's own format (see collect_settings in blur_sharpen_app.py)."""
    g = {"channel": "Gray", "black": 0.0, "white": 255.0, "gamma": 1.0, "blur": 0.0, "invert": False}
    g.update(guide or {})
    f = {"on": False, "strength": 0.64, "soften": 0.8,
         "plain_on": False, "level": 0.5, "plain_soften": 2.0}
    f.update(finish or {})
    return {
        "app": f"Blur Sharpen {VERSION}", "saved": "", "steps": steps, "width": width, "height": height,
        "recipe_name": name, "recipe": copy.deepcopy(recipe), "steps_per_frame": 1, "step_size": step_size,
        "radius_scale": radius_scale, "tileable": tileable,
        "start": {"from": start, "color": color, "width": width, "height": height,
                  "noise_number": noise_number, "dot_radius": dot_radius, "photo": photo,
                  "dots": dots or [[50.0, 50.0]] * 3},
        "guide": g, "finish": f,
        "shape": {"shape": shape, "circle_size": circle_size, "mask": mask, "outside_black": outside_black,
                  "shape_file": shape_file},
        "bits16": False,
    }


def _dots(st):
    """Dot positions as (x, y) fractions; settings files store percent (files before v2.10: center)."""
    return [(x / 100.0, y / 100.0) for x, y in st.get("dots", [[50.0, 50.0]] * 3)]


def make_sim(s):
    """A new sim set up as the app's reset() does, before any steps."""
    w, h = s["width"], s["height"]
    st, gd_set = s["start"], s["guide"]
    color = st.get("color", False)
    sim = ColorSim(w, h) if color else Sim(w, h)
    sim.tileable = s.get("tileable", True)
    sim.step_size = s.get("step_size", 1.0)   # files from before v2.8 ran full steps
    sim.radius_scale = s.get("radius_scale", 1.0)   # files from before v3.2 had no scale
    sim.recipe = copy.deepcopy(s["recipe"])
    sim.finish = finish_for(s["finish"])
    photo = None
    if st.get("photo"):
        photo = load_rgb(st["photo"], (w, h)) if color else load_gray(st["photo"], (w, h))
        sim.guide = guide_image(st["photo"], w, h, color, gd_set)
    shape = s["shape"]
    sim.outside = 0.0 if shape.get("outside_black") else 1.0   # before seeding: seeds apply the shape
    if shape["shape"] == "Circle":
        sim.circle_mask(shape["circle_size"])
    elif shape.get("shape_file"):   # a shape from the shapes folder
        sim.mask = load_shape(shape["shape_file"], (w, h))
    elif shape["shape"] == "Mask image" and shape.get("mask"):
        sim.mask = load_shape(shape["mask"], (w, h))
    start = st["from"]
    if start == "Color dot":
        sim.seed_dot(st["dot_radius"], color=True, positions=_dots(st))
    elif start == "Single dot":
        dot = _dots(st)[0]
        sim.seed_dot(st["dot_radius"], positions=[dot]) if color else sim.seed_dot(st["dot_radius"], pos=dot)
    elif start == "Photo" and photo is not None:
        sim.seed_image(photo)
    elif start == "Color noise":
        sim.seed_noise(st["noise_number"], color=True)
    else:
        sim.seed_noise(st["noise_number"])
    sim.seed_random(st["noise_number"])   # as the app: Add noise steps are the same on every rerun
    return sim


def guide_image(photo, w, h, color, g):
    """The guide made from the untouched photo with guide settings g (as the app's guide_for)."""
    raw = load_rgb(photo, (w, h)) if color else load_gray(photo, (w, h), g["channel"])
    lo, hi = g["black"] / 255, g["white"] / 255
    gd = np.clip((raw - lo) / max(hi - lo, 1e-4), 0, 1) ** (1.0 / g["gamma"])
    if g["blur"] > 0:
        gd = gaussian_filter(gd, (g["blur"], g["blur"], 0) if color else g["blur"], mode="reflect")
    if g["invert"]:
        gd = 1.0 - gd
    return gd.astype(np.float32)


def render_timeline(s, frame=None, each_frame=None):
    """Run a settings file with timeline keys (app v3.0) to a frame (default: the saved one).
    each_frame(f, sim), if given, is called at every frame from 0 on, e.g. to save movie frames."""
    sim = make_sim(s)
    keys = {int(k["frame"]): k for k in s["timeline"]["keys"]}
    frame = s.get("frame", 0) if frame is None else frame
    st = s["start"]
    guides = {}

    def use(f):
        key = keys[max(k for k in keys if k <= f)]
        sim.recipe = key["recipe"]
        sim.step_size = key.get("step_size", 1.0)
        sim.radius_scale = key_scale(keys, f)   # blends toward the next key if it says so (v3.3)
        sim.tileable = key.get("tileable", True)
        if st.get("photo"):
            gk = json.dumps(key["guide"], sort_keys=True)
            if gk not in guides:
                guides[gk] = guide_image(st["photo"], s["width"], s["height"], st.get("color", False), key["guide"])
            if sim.guide is not guides[gk]:
                sim.guide = guides[gk]
        sim.finish = finish_for(key["finish"])
        return key

    for f in range(frame + 1):
        if f:
            key = use(f - 1)
            sim.step(key.get("steps_per_frame", 1))
        use(f)
        if each_frame:
            each_frame(f, sim)
    return sim


def render(s, snapshots=None):
    """Run to s["steps"]. With snapshots (a list of step counts), also return the shown image at each.
    Settings with timeline keys (app v3.0) run frame by frame through the keys instead."""
    if s.get("timeline") and not snapshots:
        return render_timeline(s)
    sim = make_sim(s)
    shots = {}
    for n in sorted(set(snapshots or [])):
        if n > sim.steps:
            sim.step(n - sim.steps)
        shots[n] = np.clip(sim.output(), 0, 1)
    if s["steps"] > sim.steps:
        sim.step(s["steps"] - sim.steps)
    return (sim, shots) if snapshots else sim


def save(sim, png_path, s):
    png_path = Path(png_path)
    sim.save(png_path, s.get("bits16", False))
    d = copy.deepcopy(s)
    d["saved"] = time.strftime("%Y-%m-%d %H:%M:%S")
    d["steps"] = sim.steps
    d["image"] = png_path.name
    png_path.with_suffix(".json").write_text(json.dumps(d, indent=1))
