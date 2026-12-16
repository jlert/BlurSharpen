"""Off-screen test of app v4.4: the app's own shapes and icon, your presets and shapes in a folder of yours,
the first save in Pictures, and shapes in someone else's settings files.
Run: python3 tests/folders_test.py  (a few seconds)"""
import os, sys, copy, json, subprocess, time, traceback
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import ROOT, TMP
import numpy as np
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QFileDialog, QInputDialog
app = QApplication(sys.argv)
import blur_sharpen_app as A, folders, headless as H, presets
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
ok, errors = True, []
sys.excepthook = lambda *a: (errors.append(a), traceback.print_exception(*a))
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
def pump(s=0.1):
    t = time.time()
    while time.time() - t < s or w.target is not None: app.processEvents()
def shapes(): return [w.shape_combo.itemText(i) for i in range(w.shape_combo.count())]
def pick(name): w.shape_combo.refresh(); w.shape_combo.setCurrentText(name); pump(); return w.shape_combo.currentData()

# ---- where things are ----
env = {k: v for k, v in os.environ.items() if k != "BLUR_SHARPEN_FOLDER"}
out = subprocess.run([sys.executable, "-c", "import folders as f; print(f.USER_DIR); print(f.SAVE_DIR)"], cwd=ROOT / "src", env=env,
                     capture_output=True, text=True).stdout.splitlines()
if sys.platform == "darwin":
    check(f"on a Mac: presets and shapes in Application Support, the first save in Pictures {out}",
          out == [str(Path.home() / "Library/Application Support/Blur Sharpen"), str(Path.home() / "Pictures")])
check("in the tests: a temporary folder", folders.USER_DIR == TMP / "user" and not folders.USER_DIR.exists())
check("the icon comes with the app", folders.ICON.exists() and folders.APP_DIR == ROOT)

# ---- a new user ----
w = A.MainWindow(); w.resize(1300, 1000); w.show(); pump()
check("starting the app makes no folders", not folders.USER_DIR.exists())
check(f"the app's shapes are in the menu {shapes()}", shapes() == ["None", "Circle", "Rounded triangle", "Star", "Triangle", "Mask image"])
check("no presets of your own yet", not presets.user_presets() and not any(
    w.preset_combo.itemText(i).startswith("My: ") for i in range(w.preset_combo.count())))
check("the first save goes to Pictures", w.save_folder() == (folders.SAVE_DIR if folders.SAVE_DIR.is_dir() else Path.home()))
w.settings.setValue("last_save_dir", str(TMP / "gone")); check("also if the last folder is gone", w.save_folder() != TMP / "gone")
w.settings.setValue("last_save_dir", str(TMP)); check("after that, where you last saved", w.save_folder() == TMP)
w.set_boxes(200, 200); w.reset()
check("a shape works", pick("Star") == str(folders.BUILT_IN_SHAPES / "star.svg") and 0.1 < w.sim.mask.mean() < 0.5)
star = w.sim.mask.copy(); mine = w.collect_settings()

# ---- presets ----
QInputDialog.getText = staticmethod(lambda *a, **k: ("Wavy", True))
w.recipe[0]["p"]["radius"] = 4.5; w.save_preset()
check("a preset is saved in your folder", (folders.PRESET_DIR / "Wavy.json").exists() and list(presets.user_presets()) == ["Wavy"])
check("and is in the menu", w.preset_combo.findText("My: Wavy") >= 0)
was = copy.deepcopy(w.recipe); w.pick_preset(0); w.pick_preset(w.preset_combo.findText("My: Wavy")); pump()
check("and comes back", w.recipe == was and w.recipe_name == "Wavy")

# ---- shapes ----
opened = []
real = folders.QDesktopServices   # for a moment, note the folder in place of opening it
folders.QDesktopServices = type("Note", (), {"openUrl": staticmethod(lambda url: opened.append(url.toLocalFile()))})
next(a for a in w.menuBar().actions()[0].menu().actions() if a.text() == "Show Presets and Shapes Folder").trigger()
folders.QDesktopServices = real
check("the File menu opens your folder, with both folders in it", opened == [str(folders.USER_DIR)] and folders.SHAPES_DIR.is_dir())
svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect x="{}" y="25" width="50" height="50"/></svg>'
(folders.SHAPES_DIR / "small_box.svg").write_text(svg.format(25))
check("a shape of yours joins the menu", pick("Small box") == str(folders.SHAPES_DIR / "small_box.svg") and abs(w.sim.mask.mean() - 0.25) < 0.02)
(folders.SHAPES_DIR / "Star.svg").write_text(svg.format(25))
check("one with the name of the app's takes its place", pick("Star") == str(folders.SHAPES_DIR / "Star.svg") and shapes().count("Star") == 1)
(folders.SHAPES_DIR / "Star.svg").rename(TMP / "Star.svg")
starts = []
QFileDialog.getOpenFileName = staticmethod(lambda p, t, start, *a, **k: (starts.append(start), ("", ""))[1])
w.load_mask(); check("Load mask opens in your shapes folder", starts == [str(folders.SHAPES_DIR)])

# ---- settings files from another computer ----
check("settings name the shape's file", mine["shape"]["shape_file"] == str(folders.BUILT_IN_SHAPES / "star.svg"))
away = copy.deepcopy(mine); away["shape"]["shape_file"] = "/Users/someone/blur_sharpen/shapes/star.svg"
pick("None"); w.apply_settings(away, "away.json"); pump()
check("someone else's star is found by its name", w.shape_combo.currentText() == "Star" and np.array_equal(w.sim.mask, star))
away["shape"].update(shape="Moon", shape_file="/Users/someone/blur_sharpen/shapes/moon.svg")
w.apply_settings(away, "away.json"); pump()
check("a shape that isn't here: none, and the status bar says so", w.shape_combo.currentText() == "None" and "shape not found" in w._note)
check("saved by this version", mine["app"] == f"Blur Sharpen {A.VERSION}" == H.settings([], "x")["app"])
w.close()
check("no errors along the way", not errors)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
