"""Test of app v4.2: light, dark and Match Mac. Uses the Mac's own look, in windows that are never shown,
since the off-screen look has no dark version.  Run: python3 tests/appearance_test.py  (about 10 seconds)"""
import os, sys, time, traceback
os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"   # no Dock icon
import helpers
import numpy as np
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication, QLabel, QWidget
app = QApplication([sys.argv[0], "-ApplePersistenceIgnoreState", "YES"])   # no "reopen windows?" question
import blur_sharpen_app as A
from sections import HelpPopup, HelpWindow, is_dark, shades
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
ok, errors = True, []
sys.excepthook = lambda *a: (errors.append(a), traceback.print_exception(*a))
R = QPalette.ColorRole
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
def pump(s=0.15):
    t = time.time()
    while time.time() - t < s: app.processEvents()
def hidden(w):
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen); w.show(); pump(); return w
def light_of(c):
    """Relative brightness of a color, as in the rules for readable text."""
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (c.redF(), c.greenF(), c.blueF())]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
def contrast(text, back):
    a = text.alphaF()
    mixed = type(text).fromRgbF(*(a * t + (1 - a) * b for t, b in zip(text.getRgbF()[:3], back.getRgbF()[:3])))
    x, y = sorted((light_of(mixed), light_of(back)))
    return (y + 0.05) / (x + 0.05)
def poor():
    """Labels whose text is hard to read on the panel."""
    back = shades(app.palette())["body"]
    return [l.text()[:30] for l in w.findChildren(QLabel) if l.isEnabled() and contrast(l.palette().color(l.foregroundRole()), back) < 4.5]
def colors():
    return [(type(x).__name__, [x.palette().color(r).name() for r in (R.Window, R.WindowText, R.Base, R.Text, R.Button)])
            for x in w.findChildren(QWidget) if x.parentWidget() is not None]
def surround(): return w.view.viewport().palette().color(R.Window).name()

mac_dark = is_dark()
w = hidden(A.MainWindow()); w.resize(1400, 900)
for _ in range(5): w.step_once()
check("at first it matches the Mac", w.look_acts["mac"].isChecked() and is_dark() == mac_dark)
w.look_acts["light"].trigger(); pump()
check("Light", not is_dark() and surround() == "#444444" and not poor())
first = colors()

w.look_acts["dark"].trigger(); app.processEvents()   # the windows follow on the next screen update
check("Dark, at once", is_dark() and is_dark(w.palette()) and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
pump()
check("the gray around the picture is darker too", surround() == "#262626")
check(f"every label can be read {poor()}", not poor())
w.add_step("invert"); pump(); check("also in a step chosen later", not poor()); w.remove_step(); pump(0.5)
w.go_to(0); w.bar.on_box.setChecked(True); pump(0.3); check("and on the timeline", not poor())
w.bar.on_box.setChecked(False); pump()
g = w.grab().toImage(); pix = g.pixelColor(g.width() - 6, 6)
check(f"the window is drawn dark {pix.name()}", pix.lightness() < 70)
pop = HelpPopup("<b>Text</b> about this", w.panel.sections["start"].help); hw = HelpWindow("Help", A.HELP_WINDOW, w)
check("the help is dark", is_dark(pop.palette()) and hw.text.palette().color(R.Base).lightness() < 60 and hw.text.palette().color(R.Text).lightness() > 200)
from guide import GuideWindow
gw = hidden(GuideWindow(w)); gw.go_to(3); pump()
check("the user guide is dark", gw.text.palette().color(R.Base).lightness() < 60 and contrast(gw.text.palette().color(R.Text), gw.text.palette().color(R.Base)) > 7)
check("and its list of chapters can be read", contrast(gw.chapters.palette().color(R.Text), gw.chapters.viewport().palette().color(R.Window)) > 4.5)
w.look_acts["light"].trigger(); pump()
check("back to light with the guide open: it stays at its place", gw.text.palette().color(R.Base).lightness() > 200 and gw.chapters.currentRow() == 3)
w.look_acts["dark"].trigger(); pump()
pop.deleteLater(); hw.deleteLater(); gw.deleteLater()

w2 = A.MainWindow()
check("remembered the next time it opens", w2.look_acts["dark"].isChecked() and is_dark()); w2.close()
w.look_acts["light"].trigger(); pump()
check("back to Light: every color as it was", not is_dark() and surround() == "#444444" and colors()[:len(first)] == first)
w.look_acts["dark"].trigger(); w.look_acts["mac"].trigger(); pump()
check("Match Mac", is_dark() == mac_dark and w.settings.value("look") == "mac")
check("only one is checked", [k for k, a in w.look_acts.items() if a.isChecked()] == ["mac"])

w.go_to(0); w.commit(); w.history.clear(); a = w.sim.to_uint8()
def settings(): return {k: v for k, v in w.collect_settings().items() if k != "saved"}   # the time of day
s = settings()
w.set_look("dark"); pump(0.5)
check("the picture and its settings don't change, nothing to undo", np.array_equal(a, w.sim.to_uint8()) and settings() == s and not w.history.undo and "look" not in str(sorted(s)))
w.settings.setValue("look", "purple"); w3 = A.MainWindow()
check("an unknown choice in the preferences is ignored", w3.look_acts["mac"].isChecked()); w3.close()
w.close(); pump()
check("no errors along the way", not errors)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
