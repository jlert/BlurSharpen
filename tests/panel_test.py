"""Off-screen test of app v4.0: the control panel's sections (open, close, making room, help, what each
shows), Noise number and Circle size acting at once, and settings files as before.
Run: python3 tests/panel_test.py  (under a minute)"""
import os, sys, json, copy, time, traceback
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import FILES
import numpy as np
from PyQt6.QtCore import QPoint, QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton
QMessageBox.information = staticmethod(lambda *a, **k: None)
app = QApplication(sys.argv)
import blur_sharpen_app as A
from help_text import HELP
from operations import DESCRIPTIONS, OPS, SHORT_DESCRIPTIONS
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
ok, errors = True, []
sys.excepthook = lambda *a: (errors.append(a), traceback.print_exception(*a))
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
def pump(s=0.15):
    t = time.time()
    while time.time() - t < s:
        app.processEvents()
def img(w):
    return w.sim.img.copy()
def click(w, key):
    QTest.mouseClick(w.panel.sections[key].header, Qt.MouseButton.LeftButton, pos=QPoint(60, 14)); pump()
def is_open(w, *keys):
    return set(w.panel.open_keys()) == set(keys)
def inside(w):
    """Every section is inside the column, in order, none over another."""
    y = 0
    for s in w.panel.sections.values():
        if s.y() < y:
            return False
        y = s.y() + s.height()
    return y <= w.panel.height()
def scrolls(w):
    return [k for k, s in w.panel.sections.items() if s.is_open and s.scroll.verticalScrollBar().maximum() > 0]

w = A.MainWindow(); w.resize(1500, 890); w.show(); pump()

# ---- sections ----
check("five sections in order", list(w.panel.sections) == ["start", "shape", "recipe", "photo", "finish"])
check("first time: Start and Recipe open", is_open(w, "start", "recipe"))
check("nothing scrolls, all inside the window", not scrolls(w) and inside(w))
click(w, "start"); check("a click closes a section", is_open(w, "recipe"))
click(w, "start"); check("and opens it again", is_open(w, "start", "recipe"))
w.resize(1500, 660); pump()
check("a shorter window closes the one used longest ago", is_open(w, "start") and inside(w))
click(w, "recipe"); click(w, "finish")
check("opening Finish made room", "finish" in w.panel.open_keys() and not scrolls(w) and inside(w))
w.resize(1500, 1400); pump()
for k in ("start", "shape", "recipe", "photo", "finish"):
    if not w.panel.sections[k].is_open: click(w, k)
check("a tall window holds all five open", len(w.panel.open_keys()) == 5 and not scrolls(w) and inside(w))
QTest.mouseClick(w.seed_combo.parentWidget(), Qt.MouseButton.LeftButton); w.panel.used("photo")
QTest.mousePress(w.step_list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(60, 10))
QTest.mouseRelease(w.step_list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(60, 10))
check("a click on a control counts as using its section", w.panel.recent[0] == "recipe")
w.resize(1500, 640); pump()
check("a low window keeps one open, scrolling inside itself at most", len(w.panel.open_keys()) >= 1 and inside(w))
kept = w.panel.open_keys()
w2 = A.MainWindow(); w2.resize(1500, 640); w2.show(); pump()
check("the open sections are remembered", w2.panel.open_keys() == kept)
w2.close(); w2.deleteLater(); pump()
n = [0]; real = w.panel.relayout
def counted(): n[0] += 1; real()
w.panel._tidy.timeout.connect(counted); pump(0.5)
check("idle: the panel does no work", n[0] == 0)

# ---- every step shows completely, and the sections below stay put ----
w.resize(1500, 890); pump()
w.panel.restore(["recipe"]); pump()
w.recipe[:] = [A.make_step(k) for k in OPS]; w.refresh_steps(0); pump()
bad, places = [], set()
for i, k in enumerate(OPS):
    w.step_list.setCurrentRow(i); pump(0.03)
    if scrolls(w) or not inside(w): bad.append(k)
    if len(OPS[k][2]) <= 3: places.add(w.panel.sections["photo"].y())
    about = w.editor_box.findChildren(QLabel)
    if any(l.wordWrap() and l.height() < l.heightForWidth(l.width()) for l in about): bad.append("text " + k)
check(f"all {len(OPS)} steps fit without scrolling {bad or ''}", not bad)
check("clicking through them doesn't move the sections below", len(places) == 1)
long = {k for k, v in DESCRIPTIONS.items() if len(v) > 130}
check("every long description has a short one", long <= set(SHORT_DESCRIPTIONS) <= set(OPS))
w.step_list.setCurrentRow(list(OPS).index("ghost")); pump()
check("the step's ? has the full description", w.editor_help.isVisible() and DESCRIPTIONS["ghost"] in w.editor_help.text_shown)
w.recipe[:] = copy.deepcopy(A.BUILT_IN["BlurSharpen Small (3 / 6)"]); w.refresh_steps(0); w.on_edit(); pump()
for k, s in w.panel.sections.items():
    s.help.click(); pump(0.03)
    p = s.help.popup
    check(f"help for {k}", p is not None and p.isVisible() and p.label.text() == HELP[k])
    p.close(); pump(0.03)

menus = {}
for b in w.findChildren(QPushButton):
    if b.menu():
        b.menu().aboutToShow.emit()
        menus[b.text()] = [x.text() for x in b.menu().actions()]
check("the menus fill", set(menus) == {"Sizes", "Presets", "Add step", "Recent"} and all(menus.values())
      and len(menus["Add step"]) == len(OPS))

# ---- only the controls that matter ----
w.panel.restore(["start", "shape", "finish"]); pump()
vis = lambda x: x.isVisible()
w.seed_combo.setCurrentText("Random noise"); pump()
check("noise: the noise number, no dots", vis(w.rand_box) and not vis(w.dot_box) and not any(vis(r) for _l, r, _b in w.dot_rows))
w.seed_combo.setCurrentText("Single dot"); pump()
check("single dot: radius and one position", vis(w.dot_box) and not vis(w.rand_box) and [vis(r) for _l, r, _b in w.dot_rows] == [True, False, False])
w.add_step("add_noise"); pump()
check("an Add Noise step brings the noise number back", vis(w.rand_box))
w.remove_step(); pump()
check("and removing it hides it", not vis(w.rand_box))
w.seed_combo.setCurrentText("Color dot"); pump()
check("color dot: three positions, Color on", all(vis(r) for _l, r, _b in w.dot_rows) and w.color_on.isChecked())
w.seed_combo.setCurrentText("Photo"); pump()
check("Photo with none loaded opens Photo and guide", w.panel.sections["photo"].is_open and "No photo yet" in w.start_photo.text())
check("no photo: no guide controls", not vis(w.guide_rows) and not vis(w.show_guide))
w.seed_combo.setCurrentText("Random noise"); w.color_on.setChecked(False)
w.panel.restore(["start", "shape", "finish"]); pump()
w.shape_combo.setCurrentText("None"); pump()
check("no shape: only the menu", not (vis(w.circle_size) or vis(w.mask_label) or vis(w.outside_black)))
w.shape_combo.setCurrentText("Circle"); pump()
check("circle: its size and the outside", vis(w.circle_size) and vis(w.outside_black) and not vis(w.mask_label))
check("thresholds off: no sliders", not vis(w.plain_level) and not vis(w.finish_strength))
w.plain_on.setChecked(True); pump()
check("threshold on: its two sliders", vis(w.plain_level) and vis(w.plain_soften) and not vis(w.finish_strength))
w.finish_on.setChecked(True); pump()
check("by guide instead: the other two", not vis(w.plain_level) and vis(w.finish_strength) and vis(w.finish_soften))
w.finish_on.setChecked(False); w.shape_combo.setCurrentText("None"); pump()

# ---- Noise number and Circle size act at once, timeline off and on ----
w.set_boxes(240, 240); w.reset()
for on in (False, True):
    w.bar.on_box.setChecked(on); pump()
    t = "timeline on" if on else "timeline off"
    w.seed_combo.setCurrentText("Random noise"); w.shape_combo.setCurrentText("None"); w.reset()
    w.rand_box.setValue(1); a = img(w)
    w.rand_box.setValue(2); b = img(w)
    check(f"{t}: the noise number changes the picture at once", not np.array_equal(a, b))
    w.rand_box.setValue(1)
    check(f"{t}: the same number gives the same picture", np.array_equal(a, img(w)))
    w.shape_combo.setCurrentText("Circle"); w.circle_size.box.setValue(0.9); full = w.sim.mask.sum()
    w.circle_size.slider.setValue(45)
    check(f"{t}: circle size 0.45 is a quarter of the area at once", abs(w.sim.mask.sum() / full - 0.25) < 0.01)
    if on:
        check("timeline: frame 0 shows the smaller circle", (w.cache.get_shown(0, 240, 240) < 250).sum() <= w.sim.mask.sum())
    w.step_once(); w.step_once(); pump()
    w.circle_size.box.setValue(0.6)
    check(f"{t}: changing it later starts over", w.frame == 0)
w.bar.on_box.setChecked(False); pump()
w.shape_combo.setCurrentText("None"); a = w.sim
w.circle_size.box.setValue(0.9)
check("circle size without a circle restarts nothing", w.sim is a)

# ---- a playing movie never closes sections ----
w.resize(1500, 890); w.panel.restore(["recipe", "start", "finish"]); pump()
before = w.panel.open_keys()
w._applying = True
w.recipe[:] = [A.make_step("unsharp_mask_by_guide")]; w.refresh_steps(0); pump()
w._applying = False
check("a key that makes the Recipe taller closes nothing", w.panel.open_keys() == before and inside(w))

# ---- settings files ----
old = json.loads((FILES / "color_noise_v2.6.json").read_text())
old.update(width=200, height=200, steps=5); old["start"].update(width=200, height=200, size=200)
w.apply_settings(copy.deepcopy(old), "x.json")
while w.target is not None: app.processEvents()
pump()
d = json.loads(json.dumps(w.collect_settings()))
check("a v3.6 file has the same entries when saved again", set(d) >= set(old) - {"image"} and set(d["start"]) >= {"noise_number", "dot_radius"})
check("and the same recipe, start and finish", d["recipe"] == old["recipe"] and d["start"]["noise_number"] == old["start"]["noise_number"])
check("saved by this version, with the 16-bit choice", d["app"].endswith(A.VERSION) and d["bits16"] == w.bits16.isChecked())
w.bits16.setChecked(True); check("16-bit is kept in the settings", w.collect_settings()["bits16"] is True); w.bits16.setChecked(False)

w.close()
check("no errors along the way", not errors)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
