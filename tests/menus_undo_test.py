"""Off-screen test of app v4.1: Undo and Redo (settings and the picture, timeline off and on), Copy Image,
the menus and the Help window.  Run: python3 tests/menus_undo_test.py  (under a minute)"""
import os, sys, json, copy, time, traceback
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import FILES, portrait
import numpy as np
from PyQt6.QtCore import QEvent, QSettings, Qt
from PyQt6.QtGui import QImage, QKeyEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit, QMessageBox, QWidget
QMessageBox.information = staticmethod(lambda *a, **k: None)
app = QApplication(sys.argv)
import blur_sharpen_app as A, headless as H, history
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
ok, errors = True, []
sys.excepthook = lambda *a: (errors.append(a), traceback.print_exception(*a))
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
def pump(s=0.02):
    t = time.time()
    while time.time() - t < s or w.target is not None:
        app.processEvents()
def done():
    """Let a change finish, as it does a moment after the last click."""
    pump(0.45)
def img(): return w.sim.img.copy()
def same(a, b): return a.shape == b.shape and np.array_equal(a, b)
def steps(n):
    for _ in range(n): w.step_once()
def undo_name(): return w.undo_act.text()
def cmd(key, shift=False, to=None):
    QTest.keyClick(to or w, key, Qt.KeyboardModifier.ControlModifier | (Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier)); pump()

w = A.MainWindow(); w.resize(1400, 1000); w.show(); w.activateWindow(); pump(0.2)
w.set_boxes(160, 160); w.reset(); w.commit(); w.history.clear(); w.update_undo_menu()

# ---- timeline off: settings and picture ----
check("nothing to undo at first", not w.undo_act.isEnabled() and undo_name() == "Undo")
steps(20); at20 = img()
w.recipe[0]["p"]["radius"] = 5.0; w.refresh_steps(0); w.on_edit(); done()
check(f"named in the menu: {undo_name()}", undo_name() == "Undo Gaussian Blur Radius")
steps(15); at35 = img()
w.undo(); pump()
check("undo: the radius and the picture as they were at step 20", w.recipe[0]["p"]["radius"] == 3.0 and same(img(), at20) and w.sim.steps == 20 and w.frame == 20)
check("redo is offered by name", w.redo_act.text() == "Redo Gaussian Blur Radius" and w.redo_act.isEnabled() and not w.undo_act.isEnabled())
w.redo(); pump()
check("redo: the new radius and the picture at step 35", w.recipe[0]["p"]["radius"] == 5.0 and same(img(), at35) and w.sim.steps == 35)
w.undo(); steps(15); other = img()
w.undo(); check("nothing more to undo does no harm", same(img(), other))
w.go_to(0); w.commit()
check("Reset can be undone", undo_name() == "Undo Reset" and w.sim.steps == 0 and not w.redo_act.isEnabled())
steps(3); w.undo()
check("and brings the lost picture back", same(img(), other) and w.sim.steps == 35)
w.history.clear()
w.rand_box.setValue(7); done(); n7 = img(); steps(4)
w.circle_size.box.setValue(0.5); w.shape_combo.setCurrentText("Circle"); done(); names = [undo_name()]
w.set_boxes(120, 90); w.reset(); done(); names.append(undo_name())
w.color_on.setChecked(True); done(); names.append(undo_name()); steps(3); color3 = img()
w.seed_combo.setCurrentText("Color dot"); done(); names.append(undo_name())
w.plain_on.setChecked(True); done(); names.append(undo_name())
w.add_step("invert"); done(); names.append(undo_name())
w.move_step(-1); done(); names.append(undo_name())
w.step_list.item(0).setCheckState(Qt.CheckState.Unchecked); done(); names.append(undo_name())
w.remove_step(); done(); names.append(undo_name())
w.r_scale.setValue(2.0); done(); names.append(undo_name())
i = w.preset_combo.findText("Ghost spirals (small)"); w.preset_combo.setCurrentIndex(i); w.pick_preset(i); done(); names.append(undo_name())
want = ["Shape", "Size", "Color", "Start From", "Threshold", "Add Step", "Move Step", "Turn Off Invert",
        "Remove Step", "Radius Scale", "Preset"]
check(f"every change has its name {[n[5:] for n in names]}", [n[5:] for n in names] == want)
steps(6); end_state, end = w.doc_state(), img()
for _ in range(8): w.undo()
pump()
check("back through them: color noise at step 3 again", w.seed_combo.currentText() == "Random noise" and w.color_on.isChecked() and same(img(), color3))
while w.history.undo: w.undo()
check("all the way back", w.rand_box.value() == 1 and w.shape_combo.currentText() == "None" and w.w_box.value() == 160 and same(img(), other))
while w.history.redo: w.redo()
pump()
check("and all the way forward: same settings, same picture", w.doc_state() == end_state and same(img(), end))
check("the controls show it", w.preset_combo.currentText() == "Ghost spirals (small)" and w.start_settings()["from"] == "Color dot")
w.undo(); steps(2); before = len(w.history.redo); w.rand_box.setValue(3); done()
check("a new change clears Redo", before == 1 and not w.history.redo and not w.redo_act.isEnabled())

# ---- one drag is one change; the Ghost step's memory comes back too ----
w.history.clear()
for v in (30, 40, 50, 60): w.plain_level.slider.setValue(v); pump(0.03)
done(); check("a slider drag is one Undo", len(w.history.undo) == 1)
for v in (30, 40): w.plain_level.slider.setValue(v); pump(0.03)
w.undo(); check("Undo right after a change doesn't have to wait", w.plain_level.value() == 0.6)
i = w.preset_combo.findText("Ghost waves (rings and spirals)"); w.preset_combo.setCurrentIndex(i); w.pick_preset(i); w.color_on.setChecked(False); done()
steps(30); start = w.sim.snapshot(); steps(10); a = img()
w.sim.restore(start); w.frame = 30; w._tick += 1
w.tile.setChecked(False); done(); steps(5); w.undo(); steps(10)
check("after Undo it grows on exactly as it would have (Ghost)", same(img(), a))

# ---- running ----
w.run_btn.setChecked(True); pump(0.2); w.step_size.setValue(0.5); pump(0.5)
check("a change while running is kept as one", undo_name() == "Undo Step Size" and w.playing)
ran = w.sim.steps; w.undo()
check("Undo pauses and goes back to when it was made", not w.playing and w.sim.steps < ran and w.step_size.value() == 1.0)

# ---- keys ----
w.history.clear(); w.rand_box.setValue(11); done()
box, text = w.rand_box, w.rand_box.findChild(QLineEdit); w.panel.open("start"); w.rand_box.setFocus(); pump()
cmd(Qt.Key.Key_Z, to=box); check("Cmd Z in a number box undoes the change", w.rand_box.value() == 3)
cmd(Qt.Key.Key_Z, shift=True, to=box); check("Shift Cmd Z does it again", w.rand_box.value() == 11)
n = len(w.history.undo); box.selectAll(); QTest.keyClicks(box, "55"); typed = text.text(); cmd(Qt.Key.Key_Z, to=box)
check("Cmd Z while typing undoes only the typing", w.rand_box.value() == 11 and len(w.history.undo) == n and typed == "55" and text.text() != "55")
w.rand_box.setValue(3); done(); zoom = w.zoom_combo; zoom.setFocus(); pump()   # the focus starts in the View box
cmd(Qt.Key.Key_Z, to=zoom); check("Cmd Z in the View box undoes the change", w.rand_box.value() == 11)
cmd(Qt.Key.Key_Z, shift=True, to=zoom); check("Shift Cmd Z in the View box does it again", w.rand_box.value() == 3)
n = len(w.history.undo); zoom.lineEdit().selectAll(); QTest.keyClicks(zoom.lineEdit(), "150"); cmd(Qt.Key.Key_Z, to=zoom)
check("Cmd Z while typing in the View box undoes only the typing", w.rand_box.value() == 3 and len(w.history.undo) == n and zoom.currentText() != "150")
zoom.lineEdit().returnPressed.emit(); pump()
def keeps_cmd_z():
    """Every box or control that can have the focus now, also any added later, must let Cmd Z and
    Shift Cmd Z through to the Edit menu."""
    keep = []
    for wd in w.findChildren(QWidget):
        if wd.isVisible() and wd.isEnabled() and wd.focusPolicy() != Qt.FocusPolicy.NoFocus and wd.focusProxy() is None:
            for mods in (Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                ev = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_Z, mods); ev.ignore()
                app.sendEvent(wd, ev)
                if ev.isAccepted(): keep.append(type(wd).__name__)
    return sorted(set(keep))
for name in ("start", "shape", "recipe", "photo", "finish"): w.panel.open(name)
pump(); check(f"no box or control keeps Cmd Z from the Edit menu {keeps_cmd_z()}", not keeps_cmd_z())
w.view.canvas.setFocus()

# ---- Copy Image ----
w.history.clear(); w.plain_on.setChecked(False); w.color_on.setChecked(False); w.set_boxes(130, 70); w.reset(); steps(5); w.commit()
def clip():
    q = app.clipboard().image().convertToFormat(QImage.Format.Format_RGB888); p = q.constBits(); p.setsize(q.sizeInBytes())
    return np.frombuffer(p, np.uint8).reshape(q.height(), q.bytesPerLine())[:, :3 * q.width()].reshape(q.height(), q.width(), 3)
cmd(Qt.Key.Key_C, shift=True)
check("Shift Cmd C copies the picture at full size", same(clip()[..., 0], w.sim.to_uint8()))
w.color_on.setChecked(True); w.seed_combo.setCurrentText("Color noise"); steps(5); w.copy_image()
check("in color too", same(clip(), w.sim.to_uint8()))

# ---- a photo ----
photo = portrait()
w.color_on.setChecked(False); w.commit(); w.history.clear(); a = img(); size = (w.w_box.value(), w.h_box.value())
w.set_photo(photo); w.set_boxes(*w.photo_fit(100, 100)); w.reset(); done()
check("Load Photo", undo_name() == "Undo Load Photo" and w.guide_act.isEnabled())
w.undo(); check("undone: no photo, the old size and picture", w.photo_path is None and (w.w_box.value(), w.h_box.value()) == size and same(img(), a) and not w.guide_act.isEnabled())
w.redo(); check("redone", w.photo_path == photo and (w.w_box.value(), w.h_box.value()) == (83, 100)); w.undo()

# ---- loading settings ----
old = json.loads((FILES / "color_noise_v2.6.json").read_text())
old.update(width=90, height=90, steps=4); old["start"].update(width=90, height=90, size=90); old.pop("frame", None); old.pop("timeline", None)
w.history.clear(); st = w.doc_state(); a = img()
w.apply_settings(copy.deepcopy(old), "x.json"); done()
check("Load Settings is one change", len(w.history.undo) == 1 and undo_name() == "Undo Load Settings")
w.undo(); check("and comes back whole", w.doc_state() == st and same(img(), a))

# ---- timeline on ----
A.MainWindow.ask_timeline_on = lambda self: choice[0]
choice = ["new"]
i = w.preset_combo.findText("BlurSharpen Small (3 / 6)"); w.preset_combo.setCurrentIndex(i); w.pick_preset(i)
w.set_boxes(100, 100); w.seed_combo.setCurrentText("Random noise"); w.reset(); steps(8); a = img(); w.commit(); w.history.clear()
w.bar.on_box.setChecked(True); done()
check("Timeline On", undo_name() == "Undo Timeline On" and w.timeline_act.isChecked() and w.export_act.isEnabled())
check(f"with the timeline on too {keeps_cmd_z()}", not keeps_cmd_z())
w.undo(); check("undone: free run, with its picture", not w.timeline_on and not w.bar.on_box.isChecked() and same(img(), a) and not w.export_act.isEnabled())
w.redo(); check("redone", w.timeline_on and w.keys.keys() == {0} and w.frame == 0)
w.bar.end_box.setValue(30); done(); check("End Frame", undo_name() == "Undo End Frame")
def frame(f): w.go_to(f); pump(); return w.cache.get_shown(f, 100, 100).copy()
def truth(f): return H.render_timeline(json.loads(json.dumps(w.collect_settings(f))), f).to_uint8()
plain30 = frame(30)
w.go_to(10); pump(); was = w.r_scale.value(); w.r_scale.setValue(1.5); done()
check("an edit at frame 10 makes a key, named for the edit", sorted(w.keys) == [0, 10] and undo_name() == "Undo Radius Scale")
keyed30 = frame(30); w.go_to(12); pump()
w.undo(); pump()
check("undone: the key is gone, at frame 10", sorted(w.keys) == [0] and w.frame == 10 and w.r_scale.value() == was)
check("frame 30 is the old one again", same(frame(30), plain30))
w.redo(); pump(); check("redone: frame 30 with the key", same(frame(30), keyed30) and same(keyed30, truth(30)))
w.go_to(20); pump(); w.add_key_here(); done(); check("Add Key", undo_name() == "Undo Add Key")
w.move_key(20, 25); done(); check("Move Key", undo_name() == "Undo Move Key" and sorted(w.keys) == [0, 10, 25])
w.undo(); check("undone", sorted(w.keys) == [0, 10, 20])
w.delete_key(10); done(); check("Delete Key", undo_name() == "Undo Delete Key" and sorted(w.keys) == [0, 20])
w.undo(); pump(); check("undone, frame 30 right", sorted(w.keys) == [0, 10, 20] and same(frame(30), truth(30)))
keys = copy.deepcopy(w.keys)
w.rand_box.setValue(99); done(); w.undo(); pump()
check("Noise Number undone with the timeline on: same movie", w.rand_box.value() != 99 and same(frame(30), truth(30)) and w.keys == keys)
w.bar.on_box.setChecked(False); done(); steps(2); w.bar.on_box.setChecked(True); done()
check("New movie dropped the keys", sorted(w.keys) == [0])
w.undo(); w.undo(); pump(); check("two Undos bring the movie back", w.timeline_on and w.keys == keys and same(frame(30), truth(30)))
w.run_btn.setChecked(True); pump(0.3); w.run_btn.setChecked(False); n = len(w.history.undo); w.go_to(3); pump(); w.go_to(0); done()
check("playing, scrubbing and Reset on the timeline are not changes", len(w.history.undo) == n)

# ---- limits ----
w.bar.on_box.setChecked(False); w.commit(); w.history.clear()
for k in range(120): w.rand_box.setValue(1000 + k); w.commit()
check("100 changes kept", len(w.history.undo) == 100)
w.history.clear(); real = history.PICTURE_BUDGET
history.PICTURE_BUDGET = 3 * w.sim.width * w.sim.height * 4 + 1
for k in range(6): steps(1); w.rand_box.setValue(2000 + k); w.commit()
have = [e["picture"] is not None for e in w.history.undo]
check(f"pictures stay in the budget, the newest kept {have}", have == [False] * 3 + [True] * 3)
for _ in range(5): w.undo()
check("an entry without its picture still gives back the settings", w.rand_box.value() == 2000 and "too big" in w.statusBar().currentMessage())
A.PICTURE_BUDGET = 100; steps(1); w.rand_box.setValue(5); w.commit(); w.undo()
check("a picture too big to keep: settings only", w.rand_box.value() == 2000 and w.sim.steps == 0)
A.PICTURE_BUDGET = history.PICTURE_BUDGET = real
w.plain_on.setChecked(True); w.commit(); w.plain_level.box.setValue(0.4); w.commit()
check("changes while stopped share one picture", w.history.undo[-1]["picture"] is w.history.undo[-2]["picture"])

# ---- menus ----
menus = {a.text().strip("\u200b"): a.menu() for a in w.menuBar().actions()}
check("File, Edit, View, Help", list(menus) == ["File", "Edit", "View", "Help"])
entries = {k: [a.text() for a in m.actions() if a.text()] for k, m in menus.items()}
check("File", entries["File"] == ["Newspaper Look, Black and White...", "Newspaper Look, Color...", "Load Settings...", "Load Photo...", "Recent Photos", "Save Image...", "Save Settings...", "Save Images as 16-bit PNG", "Export Animation...", "Show Presets and Shapes Folder", "Quit Blur Sharpen"])
check("Help", entries["Help"] == ["User Guide", "Blur Sharpen Help", "About Blur Sharpen"])
keys = [k.toString() for m in menus.values() for a in m.actions() for k in a.shortcuts()] + [s.key().toString() for s in w.findChildren(A.QShortcut)]
check("no key is used twice", len(keys) == len(set(keys)))
menus["View"].aboutToShow.emit()
check("View has a check mark for each open section", {k for k, a in w.section_acts.items() if a.isChecked()} == set(w.panel.open_keys()))
was = w.panel.sections["finish"].is_open; w.section_acts["finish"].trigger(); pump()
check("and opens or closes it", w.panel.sections["finish"].is_open != was)
cmd(Qt.Key.Key_1); check("Cmd 1 is actual pixels", not w.view.fit and abs(w.view.shown_percent() - 100) < 1)
z = w.view.shown_percent(); cmd(Qt.Key.Key_Equal); check("Cmd + zooms in", w.view.shown_percent() > z)
cmd(Qt.Key.Key_0); check("Cmd 0 fits", w.view.fit)
w.bits16.trigger(); check("16-bit in the File menu goes in the settings", w.collect_settings()["bits16"] is True); w.bits16.trigger()
on = w.timeline_on; choice[0] = None; w.timeline_act.trigger(); pump()
check("Timeline in the View menu: Cancel leaves everything as it was", w.timeline_on == on and w.timeline_act.isChecked() == on and w.bar.on_box.isChecked() == on)
choice[0] = "back"; w.timeline_act.trigger(); pump(); check("and turns it on", w.timeline_on and w.bar.on_box.isChecked())
w.show_help(); pump(); t = w.help_window.text.toPlainText()
check("Help window with every section, Timeline, Undo and the keys", w.help_window.isVisible() and all(x in t for x in ("Noise number", "Circle size", "Radius scale", "Midtones", "Strength", "Export animation", "Shift Cmd Z")))
w.close()
check("no errors along the way", not errors)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
