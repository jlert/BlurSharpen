"""Off-screen test of app v3.6: Finish "Threshold (no photo needed)". Without a photo, in color, on the
timeline, saved and loaded, and old files unchanged. Run: python3 tests/threshold_test.py"""
import os, sys, json, copy
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import FILES
import numpy as np
from PyQt6.QtWidgets import QApplication, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
from PyQt6.QtCore import QSettings
app = QApplication(sys.argv)
import blur_sharpen_app as A, headless as H
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
def gray(u8):
    return ((u8 > 12) & (u8 < 243)).mean()
def wait():
    while w.target is not None or w.playing:
        app.processEvents()
    app.processEvents()

old = json.loads((FILES / "color_noise_v2.6.json").read_text())
old.update(width=300, height=300, steps=60); old["start"]["size"] = 300
w = A.MainWindow(); w.resize(1300, 1000); w.show(); app.processEvents()
w.apply_settings(copy.deepcopy(old), "x.json"); app.processEvents()
check("old file loads with the new box off", not w.plain_on.isChecked() and w.sim.finish is None)
check("color, no photo", isinstance(w.sim, A.ColorSim) and w.photo_path is None)
wait()   # loading runs on to the file's step count by itself
print("  steps after loading:", w.sim.steps)
before, n = w.sim.img.copy(), w.sim.steps; soft = w.sim.to_uint8()
w.plain_on.setChecked(True); app.processEvents()
print("  steps after ticking:", w.sim.steps)
hard = w.sim.to_uint8()
print(f"  in-between values: {100*gray(soft):.1f}% -> {100*gray(hard):.1f}%")
check("ticking it makes crisp edges at once", gray(hard) < 0.25 * gray(soft))
check("the pattern itself is untouched", n == w.sim.steps and np.array_equal(before, w.sim.img))
w.plain_level.box.setValue(0.3); lo = w.sim.to_uint8().mean()
w.plain_level.box.setValue(0.7); hi = w.sim.to_uint8().mean()
check("lower level whiter, higher blacker", lo > hard.mean() > hi)
w.plain_level.box.setValue(0.5)
w.finish_on.setChecked(True)
check("by guide on turns the new one off", not w.plain_on.isChecked() and "strength" in w.sim.finish)
w.plain_on.setChecked(True)
check("and the other way round", not w.finish_on.isChecked() and w.sim.finish["level"] == 0.5)
w.plain_soften.box.setValue(1.5); w.plain_level.box.setValue(0.45)
d = json.loads(json.dumps(w.collect_settings()))
w.plain_on.setChecked(False); w.plain_level.box.setValue(0.9)
w.apply_settings(d, "y.json"); app.processEvents()
check("saved and loaded back", w.plain_on.isChecked() and w.plain_level.value() == 0.45 and w.plain_soften.value() == 1.5)
w.apply_settings(copy.deepcopy(old), "x.json")
check("an old file then turns it off", not w.plain_on.isChecked())

w.bar.on_box.setChecked(True); app.processEvents()
w.keys = {0: w.keys[0]}; w.reset(); w.bar.end_box.setValue(20); app.processEvents()
w.go_to(10); wait()
w.plain_on.setChecked(True); app.processEvents()
check("timeline: one key at 10", sorted(w.keys) == [0, 10] and w.keys[10]["finish"]["plain_on"])
w.go_to(20); wait()
d = json.loads(json.dumps(w.collect_settings(20)))
sim = H.render_timeline(d, 20)
check("frame 20 = headless", np.array_equal(w.cache.get_shown(20, 300, 300), sim.to_uint8()))
w.go_to(5); wait()
check("box off at frame 5", not w.plain_on.isChecked())
w.close()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
