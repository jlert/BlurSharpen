"""Off-screen test of Radius scale (app v3.2): the engine, timeline keys, save and load,
free run and old files.
Run: python3 tests/radius_scale_test.py  (about a minute; saves into a temporary folder)"""
import os, sys, json, time, copy
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import TMP
import numpy as np
from PIL import Image
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: print("  [message]", a[2][:90]))
QMessageBox.warning = staticmethod(lambda *a, **k: print("  [warning]", a[2][:90]))
from PyQt6.QtCore import QSettings
app = QApplication(sys.argv)
import blur_sharpen_app as A, headless as H
from engine import Sim, ColorSim
from presets import BUILT_IN
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
OUT = TMP

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)

def wait(w, limit=120):
    t = time.time()
    while (w.target is not None or w.playing) and time.time() - t < limit:
        app.processEvents()
    app.processEvents()

def shown(w):
    return w.cache.get_shown(w.frame, w.sim.width, w.sim.height)

def headless_frame(w, f):
    d = json.loads(json.dumps(w.collect_settings(f)))
    return (np.clip(H.render_timeline(d, f).output(), 0, 1) * 255 + 0.5).astype(np.uint8)

# ---- engine: a scale is the same as the recipe with every radius multiplied ----
def scaled(recipe, k):
    r = copy.deepcopy(recipe)
    for s in r:
        if "radius" in s["p"]:
            s["p"]["radius"] *= k
    return r

for cls, name in ((Sim, "gray"), (ColorSim, "color")):
    for preset in ("BlurSharpen Small (3 / 6)", "Ghost waves (rings and spirals)"):
        a, b = cls(160, 160), cls(160, 160)
        a.recipe = copy.deepcopy(BUILT_IN[preset]); a.radius_scale = 1.7
        b.recipe = scaled(BUILT_IN[preset], 1.7)
        for s in (a, b):
            if cls is ColorSim:
                s.seed_noise(5, color=True)
            else:
                s.seed_noise(5)
            s.seed_random(5)
            s.step(15)
        check(f"engine {name}, {preset[:14]}: scale 1.7 = radii x 1.7", np.array_equal(a.output(), b.output()))
        check(f"engine {name}: recipe numbers unchanged", a.recipe == BUILT_IN[preset])

# ---- the app, timeline on ----
w = A.MainWindow(); w.resize(1300, 1000); w.show(); app.processEvents()
w.bar.on_box.setChecked(True); app.processEvents()
w.set_boxes(200, 200); w.reset()
w.bar.end_box.setValue(40); app.processEvents()
check("starts at scale 1", w.r_scale.value() == 1.0 and w.keys[0]["radius_scale"] == 1.0)
w.go_to(10); wait(w)
w.r_scale.setValue(2.0); app.processEvents()
check("scale change makes a key at 10", sorted(w.keys) == [0, 10] and w.keys[10]["radius_scale"] == 2.0
      and w.sim.radius_scale == 2.0 and w.cache.last == 10)
w.run_btn.setChecked(True); wait(w)
check("run to End", w.frame == 40)
check("frame 40 = headless with the scale key", np.array_equal(shown(w), headless_frame(w, 40)))
w.go_to(5); app.processEvents()
check("controls show the blended 1.41 at frame 5 (v3.3: new keys blend)", w.r_scale.value() == 1.41)
w.go_to(15); app.processEvents()
check("controls show 2.0 at frame 15", w.r_scale.value() == 2.0)

# save this image at frame 15, then load it back
png = OUT / "scaled.png"
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(png), ""))
w.save_one()
d = json.loads(png.with_suffix(".json").read_text())
check("saved file has the scale, top and in keys", d["radius_scale"] == 2.0
      and [k["radius_scale"] for k in d["timeline"]["keys"]] == [1.0, 2.0])
w.keys = {0: w.keys[0]}; w.r_scale.setValue(1.0); w.reset()
w.ask_load_mode = lambda name: "replace"
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(png.with_suffix(".json")), ""))
w.load_settings(); wait(w)
check("load: keys and frame back", sorted(w.keys) == [0, 10] and w.frame == 15 and w.r_scale.value() == 2.0)
check("loaded frame 15 = saved image", np.array_equal(shown(w), np.asarray(Image.open(png))))

# a file from before v3.2 (no scale anywhere) loads at 1.0
old = copy.deepcopy(d); old.pop("radius_scale")
for k in old["timeline"]["keys"]:
    k.pop("radius_scale")
oldp = OUT / "old.json"; oldp.write_text(json.dumps(old))
w.r_scale.setValue(3.0)
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(oldp), ""))
w.load_settings(); wait(w)
check("old file: every key at scale 1.0", w.r_scale.value() == 1.0
      and all(k["radius_scale"] == 1.0 for k in w.keys.values()))

# load a file as a key: its scale comes with it
w.go_to(20); wait(w)
w.ask_load_mode = lambda name: "key"
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(png.with_suffix(".json")), ""))
w.load_settings(); wait(w)
check("load as key at 20 brings scale 2.0", w.keys[20]["radius_scale"] == 2.0 and w.r_scale.value() == 2.0)
w.go_to(25); wait(w)
check("frame 25 = headless", np.array_equal(shown(w), headless_frame(w, 25)))

# ---- timeline off: the change reaches the running sim, no keys ----
w.bar.on_box.setChecked(False); app.processEvents()
n = len(w.keys)
w.r_scale.setValue(1.5); app.processEvents()
check("off: scale reaches the sim, no key made", w.sim.radius_scale == 1.5 and len(w.keys) == n)
s0 = w.sim.steps; w.step_once(); app.processEvents()
check("off: Step works", w.sim.steps > s0)
d = w.collect_settings()
check("off: saved settings have the scale", d["radius_scale"] == 1.5 and "timeline" not in d)

QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
