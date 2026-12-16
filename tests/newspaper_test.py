"""Off-screen test of app v4.3: the one-click newspaper look, Load Settings when the file's photo isn't on
this Mac, sideways and HEIC photos, and the renamed presets.  Run: python3 tests/newspaper_test.py  (under a minute)"""
import os, sys, copy, json, subprocess, time, traceback
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from helpers import FILES, TMP, dark_scene, portrait
import numpy as np
from PIL import Image
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox
app = QApplication(sys.argv)
import blur_sharpen_app as A, engine, headless as H, help_text, newspaper, operations, presets
A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenTest")   # not your own preferences
QSettings("JoeLertola", "BlurSharpenTest").clear()
FACE, FACE2, DARK = portrait(), portrait("portrait_2.png"), dark_scene()
ok, errors = True, []
sys.excepthook = lambda *a: (errors.append(a), traceback.print_exception(*a))
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)
def pump(s=0.02):
    t = time.time()
    while time.time() - t < s or w.target is not None: app.processEvents()
def run_out(most=60):
    """Let Run go until it stops by itself."""
    t = time.time()
    while w.playing and time.time() - t < most: app.processEvents()
    pump(0.45)   # and the change is on the Undo list
    return not w.playing
def status(): return w.statusBar().currentMessage()
def state(): return {k: v for k, v in w.collect_settings().items() if k != "saved"}
# The dialogs: files to pick, in order ("" is Cancel), and the warnings shown.
picks, shown = [], []
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (picks.pop(0), ""))
QMessageBox.warning = staticmethod(lambda *a, **k: shown.append(a[2]))

# ---- black and white points from the photo ----
b, wh = newspaper.photo_tones(FACE)
check(f"a portrait: near the 82 and 169 set by hand for a real one ({b:.0f}, {wh:.0f})", abs(b - 82) < 15 and abs(wh - 169) < 15)
b3, w3_ = newspaper.photo_tones(DARK)
check(f"a dark scene: a lower black point, so its detail shows ({b3:.0f}, {w3_:.0f})", b3 < 50 and w3_ > 150)
good = True
for v in (0, 12, 128, 250, 255):
    Image.new("RGB", (300, 200), (v,) * 3).save(TMP / "flat.png")
    x, y = newspaper.photo_tones(TMP / "flat.png")
    good &= 0 <= x < y <= 255 and y - x >= 80
check("plain black, gray and white pictures give usable points", good)

# ---- one click ----
newspaper.LONG_SIDE = 300   # quick
w = A.MainWindow(); w.resize(1400, 1000); w.show(); pump(0.2)
w.commit(); w.history.clear()
before = state(); picks[:] = [""]; w.make_newspaper(False); pump(0.4)
check("Cancel in the photo dialog changes nothing", state() == before and not w.playing and not w.history.undo)
(TMP / "not_a_photo.jpg").write_text("hello"); picks[:] = [str(TMP / "not_a_photo.jpg")]; w.make_newspaper(False)
check(f"a file that isn't a photo: says so, changes nothing", len(shown) == 1 and "not_a_photo.jpg" in shown[0] and state() == before)
check("no advice before it is used", not w.newspaper_tip.isVisible())

picks[:] = [FACE]; w.make_newspaper(False)
check("it runs at once", w.playing and w.run_btn.text() == "Pause")
check("and stops by itself at 300 steps", run_out() and w.sim.steps == 300 and w.run_btn.text() == "Run")
check(f"the status bar says so: {status()}", "ready" in status() and "300" in status())
s = w.collect_settings()
check("starts from the photo, in black and white, at its own shape", s["start"]["from"] == "Photo" and not s["start"]["color"] and (s["width"], s["height"]) == (249, 300))
check("guide points from the photo, Radius scale 1.2, Threshold by guide", (s["guide"]["black"], s["guide"]["white"]) == (b, wh) and s["radius_scale"] == 1.2 and s["finish"]["on"] and s["finish"]["strength"] == 0.84 and not s["finish"]["plain_on"])
a = w.sim.to_uint8()
check("nearly all black or white, as ink is", np.mean((a > 40) & (a < 215)) < 0.25 and 0.1 < np.mean(a < 128) < 0.7)
check("the same picture from its settings file without the window", np.array_equal(H.render(s).to_uint8(), a))
check("the advice shows, and the controls it names are in view", w.newspaper_tip.isVisible() and w.r_scale.isVisible() and w.g_black.isVisible() and w.g_white.isVisible())

w.r_scale.setValue(1.6); w.run_btn.setChecked(True)
check("change the dot size, Run again: 300 more steps, then it stops", run_out() and w.sim.steps == 600 and not np.array_equal(a, w.sim.to_uint8()))
w.g_black.box.setValue(b - 30); w.g_white.box.setValue(wh - 30); w.run_btn.setChecked(True); run_out(); lighter = w.sim.to_uint8().mean()
w.g_black.box.setValue(b + 30); w.g_white.box.setValue(wh + 30); w.run_btn.setChecked(True); run_out()
check("both points lower is lighter, both higher is darker, as the help says", lighter > w.sim.to_uint8().mean() + 20)
w.go_to(0); w.run_btn.setChecked(True); pump(0.1); w.run_btn.setChecked(False); n = w.sim.steps
check("it can be paused", 0 < n < 300)
w.run_btn.setChecked(True); run_out(); check("and goes on to 300", w.sim.steps == 300)
w.newspaper_link("photo"); check("a link in the advice goes to its control", w.panel.sections["photo"].is_open and w.g_black.box.hasFocus())
w.newspaper_link("recipe"); check("and the other", w.panel.sections["recipe"].is_open and w.r_scale.hasFocus())
w.newspaper_link("hide"); check("Hide this", not w.newspaper_tip.isVisible())

picks[:] = [FACE2]; w.make_newspaper(True); run_out()
check("color", w.sim.steps == 300 and w.color_on.isChecked() and w.sim.to_uint8().ndim == 3 and np.ptp(w.sim.to_uint8().astype(int), axis=2).max() > 100)
check("the advice is back for a new picture", w.newspaper_tip.isVisible())
was = w.sim.to_uint8(); mine = state()
w.save_folder = lambda: TMP
(TMP / "mine.json").write_text(json.dumps(w.collect_settings())); picks[:] = [str(TMP / "mine.json")]; w.load_settings(); pump(0.2)
check("its settings file gives the same picture", np.array_equal(w.sim.to_uint8(), was) and state()["guide"] == mine["guide"] and w.newspaper_tip.isVisible())

w.pick_preset(w.preset_combo.findText("BlurSharpen Tiny (2 / 4)")); pump(0.4)
check("another recipe: no more advice", not w.newspaper_tip.isVisible())
w.go_to(0); w.per_frame.setValue(50); w.run_btn.setChecked(True)
t = time.time()
while w.sim.steps < 450 and time.time() - t < 40: app.processEvents()
check("and Run keeps going past 300, as before", w.playing and w.sim.steps >= 450)
w.run_btn.setChecked(False); pump(0.4)

# ---- with a movie on the timeline ----
w.bar.on_box.setChecked(True); pump(0.1); w.go_to(5); pump(); w.r_scale.setValue(2.0); pump(0.4)
check("(a movie with two keys)", len(w.keys) == 2 and w.timeline_on)
w.commit(); w.history.clear(); movie = copy.deepcopy(w.keys)
asked = []; w.ask_drop_movie = lambda: (asked.append(1), False)[1]
picks[:] = [FACE]; w.make_newspaper(False); pump(0.4)
check("asks before replacing it; Cancel keeps it", len(asked) == 1 and w.keys == movie and w.timeline_on and not w.playing)
w.ask_drop_movie = lambda: True
picks[:] = [FACE]; w.make_newspaper(False); run_out()
check("goes on with the timeline off", not w.timeline_on and not w.bar.on_box.isChecked() and w.sim.steps == 300 and len(w.keys) == 1)
check(f"named in the Edit menu: {w.undo_act.text()}", w.undo_act.text() == "Undo Newspaper look")
w.undo(); pump()
check("Undo brings the movie back", w.keys == movie and w.timeline_on and w.bar.on_box.isChecked() and not w.newspaper_tip.isVisible())
w.bar.on_box.setChecked(False); pump(0.4)

# ---- Load Settings when the photo isn't here ----
file = json.loads((FILES / "portrait_v4.2.json").read_text()); file["start"]["photo"] = FACE
small = dict(file, frame=2, steps=12, width=208, height=250, start=dict(file["start"], width=208, height=250))
def load(d, answer, *files):
    """Load these settings; answer: what is clicked when it asks. Returns the photo names it asked about."""
    asked = []
    w.ask_own_photo = lambda name: (asked.append(name), answer)[1]
    (TMP / "web.json").write_text(json.dumps(d)); picks[:] = [str(TMP / "web.json"), *files]
    w.load_settings(); pump(0.45)
    return asked
check("photo here: no question", load(small, True) == [] and w.photo_path == FACE)
away = dict(small, start=dict(small["start"], photo="/Users/someone/Pictures/gone_01.tif"))
check("photo not here: asks, by the photo's name", load(away, True, DARK) == ["gone_01.tif"])
s = w.collect_settings()
check("uses yours, in its own shape, at the file's longer side", s["start"]["photo"] == DARK and (s["width"], s["height"]) == (250, 188) and s["start"]["from"] == "Photo")
pts = newspaper.photo_tones(DARK)
check(f"the guide's points come from your photo ({s['guide']['black']:.0f}, {s['guide']['white']:.0f}), and the status bar says so",
      (s["guide"]["black"], s["guide"]["white"]) == pts != (82, 169) and "set from your photo" in w._note)
check("the rest of the guide is the file's", {**s["guide"], "black": 82.0, "white": 169.0} == file["guide"])
same = ("recipe", "finish", "radius_scale", "step_size", "tileable", "steps_per_frame")
check("every other setting is the file's", all(s[k] == (file[k]) for k in same) and s["start"]["color"])
check("and runs to the saved frame", w.frame == 2 and w.sim.steps == 12)
check(f"no complaint about the photo: {status()[-60:]}", "not found" not in w._note)
check("the guide is made from your photo", w.sim.guide.shape[:2] == (188, 250) and w.sim.guide.std() > 0.1)
w.undo(); asked = []; w.ask_own_photo = lambda n: asked.append(n); w.redo(); pump()
check("Undo and Redo never ask", not asked and w.photo_path == DARK)
load(away, True, FACE2); full = dict(away, guide=dict(file["guide"], black=0.0, white=255.0)); load(full, True, DARK)
check("points the file left at 0 and 255 stay, and nothing is said about them", (w.g_black.value(), w.g_white.value()) == (0, 255) and "set from your photo" not in w._note)
load(dict(away, start=dict(away["start"], color=False), guide=dict(file["guide"], channel="Blue")), True, DARK)
check("a guide on one color uses that color's tones", (w.g_black.value(), w.g_white.value()) == newspaper.photo_tones(DARK, "Blue") != pts)
def key(f, b, wh): return dict(frame=f, recipe_name="Mine", recipe=file["recipe"], guide=dict(file["guide"], black=b, white=wh), finish=file["finish"])
film = dict(away, frame=0, timeline={"end": 9, "keys": [key(0, 82.0, 169.0), key(3, 82.0, 169.0), key(5, 92.0, 189.0), key(7, 0.0, 255.0)]})
load(film, True, DARK); got = [(w.keys[k]["guide"]["black"], w.keys[k]["guide"]["white"]) for k in (0, 3, 5, 7)]; k = (pts[1] - pts[0]) / 87
check(f"a movie's keys: the same points, or moved along with them {got}", got == [pts, pts, (round(pts[0] + 10 * k), round(pts[0] + 107 * k)), (0, 255)])
w.bar.on_box.setChecked(False); pump(0.4)
check("photo here: the file's own points", load(small, True) == [] and (w.g_black.value(), w.g_white.value()) == (82, 169) and "set from your photo" not in w._note)
load(away, False)
check("going on without: from noise, and the status bar says the photo was not found", w.photo_path is None and "photo not found" in w._note and (w.sim.width, w.sim.height) == (208, 250) and (w.g_black.value(), w.g_white.value()) == (82, 169))
load(away, True, "")
check("Cancel in the photo dialog: the same", w.photo_path is None and "photo not found" in w._note)
bare = dict(small, start=dict(small["start"], photo="portrait.tif"))
check("a file for the web, with only the photo's name, asks too", load(bare, True, FACE2) == ["portrait.tif"] and w.photo_path == FACE2)
check("settings without a photo: no question", load(dict(small, start={"from": "Random noise", "photo": None, "width": 100, "height": 100}), True) == [])

# ---- photos from a phone ----
Image.fromarray(np.vstack([np.full((60, 80, 3), 255, np.uint8), np.zeros((60, 80, 3), np.uint8)])).save(TMP / "up.png")   # white on top
im = Image.open(TMP / "up.png"); ex = Image.Exif(); ex[0x0112] = 6
im.transpose(Image.Transpose.ROTATE_90).save(TMP / "side.jpg", exif=ex, quality=95)
a = engine.load_gray(TMP / "side.jpg", (80, 120)); c = engine.load_rgb(TMP / "side.jpg", (80, 120))
check("a photo stored sideways comes in upright", engine.open_image(TMP / "side.jpg").size == (80, 120) and a[:50].mean() > 0.95 and a[70:].mean() < 0.05 and c[:50].mean() > 0.95)
w.open_photo(str(TMP / "side.jpg")); check("and the size follows", (w.w_box.value(), w.h_box.value()) == (80, 120))
subprocess.run(["sips", "-s", "format", "heic", str(TMP / "up.png"), "--out", str(TMP / "up.heic")], capture_output=True)
a = engine.load_gray(TMP / "up.heic", (80, 120)); c = engine.load_rgb(TMP / "up.heic", (80, 120))
check("HEIC, the iPhone's own format", c.shape == (120, 80, 3) and a[:50].mean() > 0.95 and a[70:].mean() < 0.05)
p = DARK; plain = np.asarray(Image.open(p).convert("L").resize((200, 150), Image.LANCZOS), dtype=np.float32) / 255
check("other photos exactly as before", np.array_equal(engine.load_gray(p, (200, 150)), plain))

# ---- names ----
check("every old preset name still finds its preset", all(presets.BUILT_IN[n] is presets.BUILT_IN[new] for n, new in presets.RENAMED.items()))
good = True
for n in [*presets.BUILT_IN, *presets.RENAMED]:
    r = presets.BUILT_IN[n]
    d = dict(small, recipe_name=n, recipe=r, frame=0, start=dict(small["start"], photo=None)); load(d, False)
    good &= w.recipe == r and w.preset_combo.currentText() == w.recipe_name == presets.current_name(n)
check("old settings files load, and show the preset by its new name", good)
d = dict(small, frame=0, start=dict(small["start"], photo=None), timeline={"end": 9, "keys": [
    dict(frame=0, recipe_name="WSJ light (needs photo)", recipe=presets.BUILT_IN["WSJ light (needs photo)"]), dict(frame=4, recipe_name="Mine", recipe=presets.BUILT_IN["PillowUp"])]}); load(d, False)
check("also in a movie's keys", [w.keys[k]["recipe_name"] for k in (0, 4)] == ["Photo dots, light areas (needs photo)", "Mine"])
words = [*presets.BUILT_IN, *(o[0] for o in operations.OPS.values()), *operations.DESCRIPTIONS.values(), *operations.SHORT_DESCRIPTIONS.values(), help_text.HELP_WINDOW, *help_text.HELP.values()]
check("no text in the app says WSJ or speaks to Joe", not [x for x in words if "WSJ" in x or "Joe" in x or "Your " in x.replace("from your", "")])
check("the new texts are in the Help window", help_text.HELP["newspaper"] in help_text.HELP_WINDOW and help_text.FILES in help_text.HELP_WINDOW)
w.close(); pump()
check("no errors along the way", not errors)
QSettings("JoeLertola", "BlurSharpenTest").clear()
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
