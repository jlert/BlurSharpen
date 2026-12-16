"""Off-screen test of Radius scale blending between keys (app v3.3): the checkbox, the scale shown
between keys, recomputing the right frames, app = headless, save and load, old files, timeline
lines.
Run: python3 tests/scale_blend_test.py  (about a minute)"""
import os, sys, json, time, copy
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import TMP
import numpy as np
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: print("  [message]", a[2][:90]))
from PyQt6.QtCore import QSettings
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

# ---- engine ----
keys = {0: {"radius_scale": 1.0}, 10: {"radius_scale": 4.0, "blend_scale": True}, 20: {"radius_scale": 2.0}}
check("key_scale: blends by the same percent each frame",
      abs(key_scale(keys, 5) - 2.0) < 1e-12 and key_scale(keys, 0) == 1.0 and key_scale(keys, 10) == 4.0)
check("key_scale: jumps at a key without blend, and old keys jump",
      key_scale(keys, 19) == 4.0 and key_scale(keys, 20) == 2.0 and key_scale(keys, 25) == 2.0)

# ---- the app ----
w = A.MainWindow(); w.resize(1300, 1000); w.show(); app.processEvents()
w.bar.on_box.setChecked(True); app.processEvents()
w.set_boxes(200, 200); w.reset()
w.bar.end_box.setValue(60); app.processEvents()
check("frame 0: blend box greyed", not w.r_blend.isEnabled())
w.run_btn.setChecked(True); wait(w)
w.go_to(40); wait(w)
w.r_scale.setValue(3.0); app.processEvents()
check("new key at 40 blends", w.keys[40]["blend_scale"] is True and w.r_blend.isChecked() and w.r_blend.isEnabled())
check("blend into 40 recomputes from frame 0 (scale changes from frame 1)", w.cache.last == 40)
w.run_btn.setChecked(True); wait(w)
check("ran to End", w.frame == 60)
w.go_to(20); app.processEvents()
check("between keys: box shows the blended scale 1.73", w.r_scale.value() == 1.73)
check("between keys: blend box greyed and checked", not w.r_blend.isEnabled() and w.r_blend.isChecked())
check("frame 20 = headless", np.array_equal(shown(w), headless_frame(w, 20)))
w.go_to(60); app.processEvents()
check("frame 60 = headless", np.array_equal(shown(w), headless_frame(w, 60)))
check("after the last key: greyed, unchecked", not w.r_blend.isEnabled() and not w.r_blend.isChecked())
check("timeline draws a line into key 40", w.bar.ruler.blends == {40})

# a key made mid-blend by another control keeps the blend: frames before it are not recomputed
w.go_to(20); app.processEvents()
before = w.cache.get_shown(19, 200, 200).copy()
w.step_size.setValue(0.8); app.processEvents()
check("mid-blend key at 20 keeps the exact scale", abs(w.keys[20]["radius_scale"] - 3 ** 0.5) < 1e-12
      and w.keys[20]["blend_scale"])
check("... frames before 20 kept", w.cache.last == 20 and np.array_equal(w.cache.get_shown(19, 200, 200), before))
check("... the scale at frame 30 is unchanged", abs(key_scale(w.keys, 30) - 3 ** 0.75) < 1e-9)
w.go_to(50); wait(w)
check("frame 50 = headless", np.array_equal(shown(w), headless_frame(w, 50)))

# uncheck blend on key 40: a jump; frames from 20 (the key before) are recomputed
w.go_to(40); wait(w)
f30 = w.cache.get_shown(30, 200, 200).copy()
w.r_blend.setChecked(False); app.processEvents()
check("unchecked: key 40 jumps", w.keys[40]["blend_scale"] is False)
check("unchecked: frame 30 recomputed and changed", w.cache.last >= 30
      and not np.array_equal(w.cache.get_shown(30, 200, 200), f30))
w.go_to(30); wait(w)
check("unchecked: frame 30 shows the scale of key 20 (1.73)", w.r_scale.value() == 1.73)
check("unchecked: frame 30 = headless", np.array_equal(shown(w), headless_frame(w, 30)))
check("no line into 40 now; line into 20", w.bar.ruler.blends == {20})

# save and load keep the blend flags; a file from before v3.3 jumps
w.go_to(45); wait(w)
png = OUT / "blend.png"
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(png), ""))
w.save_one()
d = json.loads(png.with_suffix(".json").read_text())
check("saved keys have blend flags", [k.get("blend_scale") for k in d["timeline"]["keys"]] == [True, True, False])
saved45 = shown(w).copy()
w.keys = {0: w.keys[0]}; w.reset()
w.ask_load_mode = lambda name: "replace"
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(png.with_suffix(".json")), ""))
w.load_settings(); wait(w)
check("load: flags back", [w.keys[k]["blend_scale"] for k in sorted(w.keys)][1:] == [True, False])
check("load: frame 45 = saved image", w.frame == 45 and np.array_equal(shown(w), saved45))
old = copy.deepcopy(d)
for k in old["timeline"]["keys"]:
    k.pop("blend_scale")
oldp = OUT / "old.json"; oldp.write_text(json.dumps(old))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(oldp), ""))
w.load_settings(); wait(w)
check("old file: no key blends", not any(w.keys[k]["blend_scale"] for k in w.keys if k))

# delete a blended key: frames from where the scale changes are recomputed and still match
# put key 20 back to blending, then delete it
w.go_to(20); wait(w)
w.r_blend.setChecked(True); app.processEvents()
w.go_to(60); wait(w)
w.delete_key(20); wait(w)
w.go_to(35); wait(w)
check("deleted key 20: frame 35 = headless", np.array_equal(shown(w), headless_frame(w, 35)))

# move a key: frame after = headless
w.go_to(40); wait(w); w.r_blend.setChecked(True); app.processEvents()
w.move_key(40, 30); wait(w)
w.go_to(50); wait(w)
check("moved key 40 to 30: frame 50 = headless", np.array_equal(shown(w), headless_frame(w, 50)))

# timeline off: greyed
w.bar.on_box.setChecked(False); app.processEvents()
check("timeline off: blend box greyed", not w.r_blend.isEnabled())
w.ask_timeline_on = lambda: "back"   # the dialog can't be answered off-screen
w.bar.on_box.setChecked(True); app.processEvents()

QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
