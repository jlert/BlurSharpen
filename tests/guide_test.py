"""Off-screen test of the user guide (app v4.5): the window in the Help menu, its pictures, and that the text
(docs/guide.md) keeps up with the app.  Run: python3 tests/guide_test.py  (a few seconds)"""
import os, re, sys, time, traceback
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import portrait
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication
app = QApplication([])
import blur_sharpen_app as A, guide, help_text, newspaper, operations, presets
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
    while time.time() - t < s: app.processEvents()

text = guide.GUIDE.read_text(encoding="utf-8")
w = A.MainWindow(); w.show(); pump()

# ---- the window ----
menu = next(a.menu() for a in w.menuBar().actions() if a.text() == "Help")
entry = next(a for a in menu.actions() if a.text() == "User Guide")
entry.trigger(); pump(); g = w.guide_window
check("User Guide in the Help menu opens it", g.isVisible() and "evenly spaced pattern" in g.text.toPlainText())
g.close(); entry.trigger(); pump()
check("closed and opened again, it is the same window", w.guide_window is g and g.isVisible())
names = [g.chapters.item(i).text() for i in range(g.chapters.count())]
check("a chapter for each section of the panel, in the panel's order", names == ["The newspaper look", *(t for _k, t in A.SECTIONS), "Timeline", "Saving and settings files"])
bar = g.text.verticalScrollBar()
places = []
for i in range(len(names)):
    g.chapters.setCurrentRow(i); g.chapters.itemClicked.emit(g.chapters.item(i)); pump(0.03); places.append(bar.value())
check("a click in the list goes to the chapter", places == sorted(set(places)) and g.chapters.currentRow() == len(names) - 1)
bar.setValue(places[2] + 80); pump(0.03)
check("the list follows the text", g.chapters.currentRow() == 2 and [g.chapters.item(i).font().bold() for i in range(len(names))] == [i == 2 for i in range(len(names))])
check("nothing is cut off at the side", g.text.horizontalScrollBar().maximum() == 0)

# ---- the pictures ----
pictures = re.findall(r"!\[([^\]]*)\]\((guide/[^)]+)\)", text)
folder = guide.GUIDE.parent
check("every picture is there, with words for those who can't see it", pictures and all((folder / p).is_file() and len(words) > 20 for words, p in pictures))
check("no picture is left over", {p for _w, p in pictures} == {f"guide/{f.name}" for f in (folder / "guide").iterdir() if not f.name.startswith(".")})
shown = [g.text.loadResource(2, guide.QUrl(p)) for _w, p in pictures]   # 2: a picture
check("each is sharp and 600 wide", all(isinstance(i, QImage) and i.width() == 1200 and round(i.deviceIndependentSize().width()) == guide.PICTURE_WIDTH for i in shown))

# ---- the text keeps up with the app ----
bold = set(re.findall(r"\*\*(.+?)[.:,]?\*\*", text))
steps = [re.sub(r" \(.*", "", o[0]) for o in operations.OPS.values()]
check(f"every kind of step is explained {[s for s in steps if s not in bold]}", all(s in bold for s in steps))
check("the numbers of presets and steps", f"has {len(presets.BUILT_IN)} recipes" in text and f"has {len(operations.OPS)} kinds of steps" in text)
plain = re.sub(r"[*#]", "", text).lower()
skip = ("The photo", "Dot size", "Lighter or darker", "After a change")   # advice in the newspaper look's "?"
controls = [c for h in (*help_text.HELP.values(), help_text.TIMELINE) for t in re.findall(r"<b>([^<]+)\.</b>", h) for c in re.sub(r" \(.*", "", t).split(", ")]
controls = [c for c in controls if c not in skip and c != "Move or delete a key"]
check(f"every control with a help text is in the guide {[c for c in controls if c.lower() not in plain]}", len(controls) > 25 and all(c.lower() in plain for c in controls))
s = newspaper.newspaper_settings(portrait())
check("the newspaper look as the guide describes it", s["radius_scale"] == 1 and "It starts at 1." in text and newspaper.STEPS == 300 and s["finish"]["strength"] == 0.84)
check("plain writing: no long dashes", not re.search("[–—]", text))
check("no folders of this Mac in it", "/Users/" not in text)

w.close()
check("no errors along the way", not errors)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
