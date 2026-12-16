"""Off-screen test of app v3.5: Save dialogs offer one past the last name saved (my_file_01 then
my_file_02), rendered frames are named after their folder, Load settings finds a frame's number in the
new names, and the mask label stays on one line. Run: python3 tests/save_names_test.py  (under a minute)"""
import os, sys, json
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import TMP
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: print("  [message]", a[2][:90]))
from PyQt6.QtCore import QSettings
app = QApplication(sys.argv)
import blur_sharpen_app as A
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
OUT = TMP

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)

# ---- bump_name by itself ----
d = OUT / "bump"; d.mkdir()
check("my_file_01 -> my_file_02", A.bump_name(d, "my_file_01") == "my_file_02")
check("cap_v009 -> cap_v010", A.bump_name(d, "cap_v009") == "cap_v010")
check("my_file_99 -> my_file_100", A.bump_name(d, "my_file_99") == "my_file_100")
check("spiral -> spiral_01", A.bump_name(d, "spiral") == "spiral_01")
for n in ("my_file_05.png", "my_file_05.json", "my_file_03.png", "other_09.png"):
    (d / n).write_text("x")
(d / "my_file_07").mkdir()   # a frames folder
check("skips past files and frames folders already there", A.bump_name(d, "my_file_02") == "my_file_08")

# ---- Save image: recipe name first, then the typed name bumped ----
w = A.MainWindow(); w.resize(1300, 1000); w.show(); app.processEvents()
w.set_boxes(120, 120); w.reset()
img = OUT / "img"; img.mkdir()
w.settings.setValue("last_save_dir", str(img))
offered = []
def answer(name):
    def dlg(parent, title, start, *a, **k):
        offered.append(Path(start).name)
        return (str(img / name) if name else "", "")
    return staticmethod(dlg)
QFileDialog.getSaveFileName = answer("my_file_01.png")
w.save_one()
check("first save offers the recipe name", offered[-1] == A.next_name(img, A.file_stem(w.recipe_name)))
check("my_file_01.png and .json saved", (img / "my_file_01.png").exists() and (img / "my_file_01.json").exists())
QFileDialog.getSaveFileName = answer("my_file_02.png")
w.save_one()
check("next image save offers my_file_02.png", offered[-1] == "my_file_02.png")
QFileDialog.getSaveFileName = answer("")
w.save_settings_only()
check("Save settings offers my_file_03.json", offered[-1] == "my_file_03.json")
w.close()

# ---- remembered between runs; render frames named after the folder ----
w = A.MainWindow(); w.resize(1300, 1000); w.show(); app.processEvents()
w.bar.on_box.setChecked(True); app.processEvents()
w.set_boxes(120, 120); w.reset()
w.bar.end_box.setValue(5); app.processEvents()
QFileDialog.getSaveFileName = answer("")
w.save_one()
check("after a restart the image dialog still offers my_file_03.png", offered[-1] == "my_file_03.png")
QFileDialog.getSaveFileName = answer("my_file_03")
w.render_frames(); app.processEvents()
check("render offered my_file_03", offered[-1] == "my_file_03")
movie = img / "my_file_03"
frames = sorted(p.name for p in movie.glob("*.png"))
check("frames named my_file_03_00000.png to my_file_03_00005.png",
      frames == [f"my_file_03_{f:05d}.png" for f in range(6)])
s = json.loads((movie / "settings.json").read_text())
check("settings.json names the last frame", s.get("image") == "my_file_03_00005.png" or "my_file_03_00005.png" in json.dumps(s))
QFileDialog.getSaveFileName = answer("")
w.save_one()
check("after the render the image dialog offers my_file_04.png", offered[-1] == "my_file_04.png")

# ---- Load settings from a frame with the new name goes to that frame ----
w.keys = {0: w.keys[0]}; w.reset()
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(movie / "my_file_03_00004.png"), ""))
w.ask_load_choice = lambda *a, **k: "replace"
w.load_settings()
for _ in range(2000):
    if w.target is None:
        break
    app.processEvents()
check("load from my_file_03_00004.png goes to frame 4", w.frame == 4)

# ---- mask label: one line, long names cut short ----
check("mask label does not wrap", not w.mask_label.wordWrap())
w.set_mask_label("/some/folder/" + "a_very_long_mask_file_name_" * 4 + ".png")
check("long mask name cut short to one line", "…" in w.mask_label.text() and w.mask_label.toolTip().endswith(".png"))
w.set_mask_label(None)
check("no mask: the hint", w.mask_label.text().startswith("White grows"))
w.close()

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
