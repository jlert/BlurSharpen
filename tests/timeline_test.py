"""Off-screen test of the timeline (app v3.0): seek, keys, play to End, move and delete keys,
guide and finish keys, budgets, Render frames, Load settings. Compares frames with headless.py.
Run: python3 tests/timeline_test.py  (about a minute; exports into a temporary folder)"""
import os, sys, json, time, shutil, copy
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import FILES, TMP, portrait
import numpy as np
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: print("  [message]", a[2][:90]))
QMessageBox.warning = staticmethod(lambda *a, **k: print("  [warning]", a[2][:90]))
from PyQt6.QtCore import QSettings
app = QApplication(sys.argv)
import blur_sharpen_app as A, headless as H
# Keep the test away from your own app preferences (recent photos, last save folder, timeline switch).
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")
QSettings("JoeLertola", "BlurSharpenTest").clear()
OUT = TMP

def wait(w, limit=120):
    t = time.time()
    while (w.target is not None or w.playing) and time.time() - t < limit:
        app.processEvents()
    app.processEvents()

def shown(w):
    return w.cache.get_shown(w.frame, w.sim.width, w.sim.height)

def headless_frame(w, f):
    d = json.loads(json.dumps(w.collect_settings(f)))
    sim = H.render_timeline(d, f)
    return (np.clip(sim.output(), 0, 1) * 255 + 0.5).astype(np.uint8)

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)

w = A.MainWindow(); w.resize(1300, 1000); w.show(); app.processEvents()
check("timeline off at first (new preferences)", not w.timeline_on and not w.bar.ruler.isVisible())
w.bar.on_box.setChecked(True); app.processEvents()
check("timeline on", w.timeline_on and w.bar.ruler.isVisible())
w.set_boxes(300, 300); w.reset()
check("start: frame 0, one key, computed 0", w.frame == 0 and list(w.keys) == [0] and w.cache.last == 0)
w.bar.end_box.setValue(60); app.processEvents()
check("end 60", w.end == 60)
w.go_to(30); wait(w)
check("seek to 30", w.frame == 30 and w.cache.last == 30)
check("frame 30 = headless", np.array_equal(shown(w), headless_frame(w, 30)))
w.go_to(20); app.processEvents()
check("back to 20 instant (cached)", w.frame == 20 and w.cache.last == 30)
# edit a step setting at frame 20 through its slider box
w.step_list.setCurrentRow(0); app.processEvents()
box = [x for x in w.editor_box.findChildren(A.QDoubleSpinBox)][0]
box.setValue(box.value() + 1.0); app.processEvents()
check("edit makes key at 20 and clears after", sorted(w.keys) == [0, 20] and w.cache.last == 20)
w.run_btn.setChecked(True); wait(w)
check("run stops at End", w.frame == 60 and not w.playing and w.cache.last == 60)
check("frame 60 = headless with key", np.array_equal(shown(w), headless_frame(w, 60)))
w.go_to(10); app.processEvents()
check("controls show key 0 at frame 10", w.recipe == w.keys[0]["recipe"])
w.go_to(25); app.processEvents()
check("controls show key 20 at frame 25", w.recipe == w.keys[20]["recipe"])
w.go_to(60); app.processEvents(); w.run_btn.setChecked(True); app.processEvents()
check("run at End plays again from 0 (v3.4)", w.playing and w.frame <= 2)
wait(w)
# move key 20 -> 35
w.move_key(20, 35); wait(w)
check("move key 20->35", sorted(w.keys) == [0, 35] and w.frame == 35 and w.cache.last == 35)
check("frame 35 = headless after move", np.array_equal(shown(w), headless_frame(w, 35)))
w.delete_key(35); wait(w)
check("delete key 35", sorted(w.keys) == [0] and w.frame == 35)
w.delete_key(0)
check("key 0 stays", 0 in w.keys)
# pick a preset at frame 40
w.go_to(40); wait(w)
i = w.preset_combo.findText("Ghost waves (rings and spirals)")
w.preset_combo.setCurrentIndex(i); w.pick_preset(i); app.processEvents()
check("preset makes key at 40", sorted(w.keys) == [0, 40] and w.keys[40]["recipe_name"].startswith("Ghost"))
w.go_to(60); wait(w)
check("ghost key frame 60 = headless", np.array_equal(shown(w), headless_frame(w, 60)))
# steps per frame key
w.go_to(50); app.processEvents(); w.per_frame.setValue(3); app.processEvents()
w.go_to(60); wait(w)
check("steps per frame key", w.steps_at(60) == 50 + 10 * 3 and np.array_equal(shown(w), headless_frame(w, 60)))

# ---- photo: guide and finish keys ----
photo = portrait()
w.open_photo(photo); w.set_boxes(*w.photo_fit(320, 320)); w.reset(); app.processEvents()
w.keys = {0: w.keys[0]}; w.reset()
i = w.preset_combo.findText("Photo dots, small (needs photo)"); w.pick_preset(i); app.processEvents()
w.go_to(15); wait(w)
w.g_gamma.box.setValue(2.0); app.processEvents()
w.go_to(25); wait(w)
w.finish_on.setChecked(True); app.processEvents()
check("guide key 15 and finish key 25", sorted(w.keys) == [0, 15, 25] and w.keys[25]["finish"]["on"] and w.keys[15]["guide"]["gamma"] == 2.0)
w.go_to(40); wait(w)
check("guide+finish frame 40 = headless", np.array_equal(shown(w), headless_frame(w, 40)))
w.go_to(20); app.processEvents()
check("finish off at 20 (controls)", not w.finish_on.isChecked() and w.g_gamma.value() == 2.0)
w.go_to(10); app.processEvents()
check("gamma 1 at 10 (controls)", w.g_gamma.value() == 1.0)

# ---- color and big-picture budgets ----
w.go_to(0); app.processEvents()
w.color_on.setChecked(True); app.processEvents()
A.FrameCache.SHOWN_BUDGET = 2e6; A.FrameCache.STATE_BUDGET = 6e6
w.reset(); w.go_to(30); wait(w)
check("small budget: shown frames scaled", w.cache.scale < 1.0 and not w.cache.full_size(5, w.sim.width, w.sim.height))
check("small budget: snapshots thinned", w.cache.every > 1)
w.go_to(23); w.settle(); app.processEvents()
ref = headless_frame(w, 23)
live = np.ascontiguousarray(w.sim.to_uint8())
check("color, thinned snapshots: frame 23 = headless", np.array_equal(live, ref) and w.sim_frame == 23)
A.FrameCache.SHOWN_BUDGET = 2e9; A.FrameCache.STATE_BUDGET = 3e9
w.color_on.setChecked(False); app.processEvents()

# ---- render frames, then load from a frame ----
w.bar.end_box.setValue(30); app.processEvents()
dest = OUT / "render_test"
if dest.exists(): shutil.rmtree(dest)
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(dest), ""))
w.render_frames(); app.processEvents()
files = sorted(dest.glob("render_test_*.png"))   # v3.5: frames named after the folder
check("render 31 frames + settings", len(files) == 31 and (dest / "settings.json").exists())
from PIL import Image
f12 = np.asarray(Image.open(dest / "render_test_00012.png"))
check("rendered frame 12 = headless", np.array_equal(f12, headless_frame(w, 12)))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(dest), ""))
w.render_frames()
check("render refuses existing folder", len(sorted(dest.glob("render_test_*.png"))) == 31)
nkeys = len(w.keys)
w.keys = {0: w.keys[0]}; w.reset()
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(dest / "render_test_00012.png"), ""))
w.load_settings(); wait(w)
check("load from frame 12 png: keys back, at frame 12", len(w.keys) == nkeys and w.frame == 12)
check("loaded frame 12 = rendered", np.array_equal(shown(w), f12))
# old (pre-3.0) settings file still loads
old = FILES / "gray_noise_v2.7.json"   # and its picture, saved by app v4.3
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(old), ""))
d_old = json.loads(old.read_text())
w.ask_load_mode = lambda name: "replace"   # the movie has keys: answer the "as a key or replace" question
w.load_settings(); wait(w, 600); w.settle(); app.processEvents()
check(f"old file {old.name}: one key, frame = steps", list(w.keys) == [0] and w.frame == d_old["steps"])
img = np.asarray(Image.open(old.with_suffix(".png")))
# On another kind of computer the last digit may differ, so the picture may be a hair off.
off = np.abs(w.sim.to_uint8().astype(int) - img.astype(int)).mean()
check(f"old file image (full size, after stopping) matches its PNG (off by {off:.3f} of 255)", off < 0.5)

# ---- timeline off: free run, as before v3.0 ----
def run_for(w, frames):
    w.run_btn.setChecked(True)
    while w.frame < frames:
        app.processEvents()
    w.run_btn.setChecked(False); app.processEvents()

w.keys = {0: w.keys[0]}; w.set_boxes(300, 300); w.reset()
w.bar.end_box.setValue(40); w.go_to(12); wait(w)
w.step_list.setCurrentRow(0); app.processEvents()
box = w.editor_box.findChildren(A.QDoubleSpinBox)[0]; box.setValue(box.value() + 0.5); app.processEvents()
check("timeline: key at 12", sorted(w.keys) == [0, 12])
at12 = shown(w).copy(); keys_before = {k: json.dumps(v, sort_keys=True) for k, v in w.keys.items()}
w.bar.on_box.setChecked(False); app.processEvents()
check("off: same picture, bar hidden", not w.timeline_on and np.array_equal(np.ascontiguousarray(w.sim.to_uint8()), at12)
      and not w.bar.ruler.isVisible() and w.bar.off_note.isVisible())
run_for(w, 60)
check("off: Run goes past End (40)", w.frame >= 60 and not w.playing)
box = w.editor_box.findChildren(A.QDoubleSpinBox)[0]; box.setValue(box.value() + 1.0); app.processEvents()
check("off: a change makes no key", {k: json.dumps(v, sort_keys=True) for k, v in w.keys.items()} == keys_before)
check("off: the change reaches the sim", w.sim.recipe == w.free_key["recipe"] and w.free_key["recipe"] == w.recipe)
steps = w.sim.steps; w.step_once(); app.processEvents()
check("off: Step goes one frame", w.sim.steps == steps + w.per_frame.value())
check("off: status shows the step", w.statusBar().currentMessage().startswith(f"Step {w.sim.steps}"))
# Save this image while off: no timeline in the file; it loads like an old file
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(OUT / "free_save.png"), ""))
w.save_one()
d = json.loads((OUT / "free_save.json").read_text())
check("off: saved settings have no timeline, steps = sim steps", "timeline" not in d and d["steps"] == w.sim.steps)
# back on, choose "back to my movie"
w.ask_timeline_on = lambda: "back"
w.bar.on_box.setChecked(True); app.processEvents(); wait(w)
check("on, back: keys kept, at frame 12, same picture", {k: json.dumps(v, sort_keys=True) for k, v in w.keys.items()} == keys_before
      and w.frame == 12 and np.array_equal(shown(w), at12))
check("on, back: controls show key 12", w.recipe == w.keys[12]["recipe"])
w.run_btn.setChecked(True); wait(w)
check("on, back: Run stops at End 40, frame 40 = headless", w.frame == 40 and np.array_equal(shown(w), headless_frame(w, 40)))
# off, change recipe, on with "new movie"
w.bar.on_box.setChecked(False); app.processEvents()
i = w.preset_combo.findText("BlurSharpen Tiny (2 / 4)"); w.preset_combo.setCurrentIndex(i); w.pick_preset(i); app.processEvents()
w.ask_timeline_on = lambda: "new"
w.bar.on_box.setChecked(True); app.processEvents(); wait(w)
check("on, new: one key with the current recipe, frame 0", list(w.keys) == [0] and w.keys[0]["recipe_name"].startswith("BlurSharpen Tiny")
      and w.frame == 0 and w.cache.last == 0)
w.go_to(20); wait(w)
check("on, new: frame 20 = headless", np.array_equal(shown(w), headless_frame(w, 20)))
w.ask_timeline_on = lambda: None
w.bar.on_box.setChecked(False); app.processEvents()
w.step_list.setCurrentRow(0); app.processEvents()
box = w.editor_box.findChildren(A.QDoubleSpinBox)[0]; box.setValue(box.value() + 1.0); app.processEvents()
w.go_to(0); app.processEvents()
check("off: Reset starts over (step 0)", w.sim.steps == 0 and w.frame == 0)
w.keys = {0: w.keys[0], 5: copy.deepcopy(w.keys[0])}
w.bar.on_box.setChecked(True); app.processEvents()
check("on, cancel (2 keys): stays off", not w.timeline_on and not w.bar.on_box.isChecked())

# ---- Load settings while making a movie: as a key, or replace ----
w.ask_timeline_on = lambda: "back"
w.bar.on_box.setChecked(True); app.processEvents(); wait(w)
w.go_to(15); wait(w)
gal = old
size = (w.sim.width, w.sim.height); nk = len(w.keys)
w.ask_load_mode = lambda name: "key"
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(gal), ""))
w.load_settings(); app.processEvents()
gd = json.loads(gal.read_text())
check("load as key at 15: one more key, file's recipe, size kept", len(w.keys) == nk + 1 and w.frame == 15
      and w.keys[15]["recipe_name"] == gd["recipe_name"] and (w.sim.width, w.sim.height) == size)
w.go_to(25); wait(w)
check("load as key: frame 25 = headless", np.array_equal(shown(w), headless_frame(w, 25)))
w.ask_load_mode = lambda name: "replace"
w.load_settings(); wait(w, 300)
check("load, replace: one key, file's size", list(w.keys) == [0] and (w.sim.width, w.sim.height) == (gd["width"], gd["height"]))
# free run: a file with several keys turns the timeline on
w.bar.on_box.setChecked(False); app.processEvents()
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(dest / "settings.json"), ""))
w.load_settings(); wait(w)
check("off, load a movie file: timeline turns on with its keys", w.timeline_on and w.bar.ruler.isVisible() and len(w.keys) == nkeys)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
