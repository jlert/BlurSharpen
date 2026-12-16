"""Off-screen test of app v3.4: Run at the End starts again from 0, space bar runs, Return makes a
key (a copy of the key before), Radius scale up to 1000, Save settings, and Timeline on with
"Add as key at frame N". Run: python3 tests/keys_test.py  (under a minute)"""
import os, sys, json, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import TMP
import numpy as np
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: print("  [message]", a[2][:90]))
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtTest import QTest
app = QApplication(sys.argv)
import blur_sharpen_app as A, headless as H
from engine import key_scale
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

w = A.MainWindow(); w.resize(1300, 1000); w.show(); w.activateWindow(); app.processEvents()
w.bar.on_box.setChecked(True); app.processEvents()
w.set_boxes(200, 200); w.reset()
w.bar.end_box.setValue(40); app.processEvents()

# ---- Run at the End starts again from frame 0 ----
w.run_btn.setChecked(True); wait(w)
check("ran to End", w.frame == 40 and not w.playing)
seen = []
w.timer.timeout.connect(lambda: seen.append(w.frame))
w.run_btn.setChecked(True); wait(w)
check("Run at End: back to 0 and plays to End again", seen and seen[0] <= 2 and w.frame == 40)

# ---- space bar = right arrow ----
spaces = [s for s in w.findChildren(A.QShortcut) if s.key().toString() == "Space"]
check("space bar shortcut runs", len(spaces) == 1)
w.go_to(10); app.processEvents()
spaces[0].activated.emit(); app.processEvents()
check("space: playing", w.playing)
spaces[0].activated.emit(); app.processEvents()
check("space again: paused", not w.playing)

# ---- Return: a key here, a copy of the key before; nothing recomputed ----
w.go_to(10); wait(w)
w.r_scale.setValue(2.0); app.processEvents()          # key at 10, blending from 1 to 2
w.go_to(40); wait(w)
w.go_to(25); wait(w)
last = w.cache.last
w.bar.ruler.setFocus(); app.processEvents()
QTest.keyClick(w.bar.ruler, Qt.Key.Key_Return); app.processEvents()
check("Return on the timeline: key at 25", 25 in w.keys)
k25, k10 = w.keys.get(25, {}), w.keys[10]
check("... a copy of the key at 10", all(k25.get(n) == k10[n] for n in k10 if n not in ("radius_scale", "blend_scale")))
check("... with the scale at 25 (2.0, after the blend)", k25.get("radius_scale") == 2.0)
check("... nothing recomputed", w.cache.last == last)
check("... blend box on, changeable", w.r_blend.isEnabled() and w.r_blend.isChecked())
w.go_to(40); wait(w)
check("... frame 40 = headless", np.array_equal(shown(w), headless_frame(w, 40)))
# inside a blend: Return keeps the blend exactly
w.go_to(5); wait(w)
QTest.keyClick(w.bar.ruler, Qt.Key.Key_Return); app.processEvents()
check("Return mid-blend: key at 5 with scale 1.41", 5 in w.keys and abs(w.keys[5]["radius_scale"] - 2 ** 0.5) < 1e-12)
check("... the scale at 7 is unchanged", abs(key_scale(w.keys, 7) - 2 ** 0.7) < 1e-9)
n = len(w.keys)
QTest.keyClick(w.bar.ruler, Qt.Key.Key_Return); app.processEvents()
check("Return on a key: no second key", len(w.keys) == n)
# Return while typing in a box makes no key
w.go_to(15); wait(w)
w.r_scale.setFocus(); app.processEvents()
check("(the scale box has focus)", isinstance(QApplication.focusWidget(), A.QAbstractSpinBox))
QTest.keyClick(w.r_scale, Qt.Key.Key_Return); app.processEvents()
check("Return in the Radius scale box: no key", 15 not in w.keys)

# ---- Radius scale: big values; typing makes one change ----
w.r_scale.setValue(20.0); app.processEvents()
check("Radius scale 20 accepted", w.r_scale.value() == 20.0 and w.keys[15]["radius_scale"] == 20.0)
w.r_scale.setValue(1000.0); app.processEvents()
check("Radius scale 1000 accepted", w.r_scale.value() == 1000.0)
check("typing waits for Return", not w.r_scale.keyboardTracking())
w.r_scale.setValue(20.0); app.processEvents()
w.go_to(18); wait(w)
check("frame 18 at scale 20 = headless", np.array_equal(shown(w), headless_frame(w, 18)))

# ---- Save settings: the .json alone ----
js = OUT / "only.json"
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(js), ""))
w.save_settings_only()
d = json.loads(js.read_text())
check("Save settings: .json with keys, no image", js.exists() and not js.with_suffix(".png").exists()
      and len(d["timeline"]["keys"]) == len(w.keys) and "image" not in d)

# ---- Timeline off to try settings, back on with "Add as key at frame N" ----
w.go_to(30); wait(w)
before = w.cache.get_shown(25, 200, 200).copy()   # key 30 blends from key 25
w.bar.on_box.setChecked(False); app.processEvents()
i = w.preset_combo.findText("BlurSharpen Tiny (2 / 4)"); w.preset_combo.setCurrentIndex(i); w.pick_preset(i); app.processEvents()
w.r_scale.setValue(3.0); app.processEvents()
w.step_once(); w.step_once(); app.processEvents()
w.ask_timeline_on = lambda: "key"
w.bar.on_box.setChecked(True); app.processEvents(); wait(w)
k30 = w.keys.get(30, {})
check("on, add as key: key at 30 with the recipe and scale tried", k30.get("recipe_name", "").startswith("BlurSharpen Tiny")
      and k30.get("radius_scale") == 3.0 and k30.get("blend_scale") is True)
check("... at frame 30, frames to 25 kept", w.frame == 30 and np.array_equal(w.cache.get_shown(25, 200, 200), before))
w.go_to(40); wait(w)
check("... frame 40 = headless", np.array_equal(shown(w), headless_frame(w, 40)))

QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
