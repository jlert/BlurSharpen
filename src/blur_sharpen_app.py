"""Blur Sharpen: a reaction diffusion image and animation maker. The window and everything in it.

Run blur_sharpen.py, in the folder above, to start it.
"""
import copy
import json
import math
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter
from PyQt6.QtCore import QEvent, QSettings, Qt, QTimer
from PyQt6.QtGui import QAction, QActionGroup, QIcon, QImage, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QMainWindow, QMenu, QProgressDialog, QPushButton, QSlider, QSpinBox,
    QVBoxLayout, QWidget,
)

from engine import ColorSim, Sim, finish_for, key_scale, load_gray, load_rgb, load_shape, open_image
from folders import (BUILT_IN_SHAPES, ICON, PRESET_DIR, SAVE_DIR, SHAPES_DIR, USER_DIR, shape_files,
                     shape_name, show_folder)
from guide import GuideWindow
from help_text import HELP, HELP_WINDOW
from history import PICTURE_BUDGET, History, describe
from image_view import ImageView
from mac_app import set_app_name
from newspaper import NAME as NEWSPAPER, STEPS as NEWSPAPER_STEPS, fit_points, newspaper_settings
from operations import DESCRIPTIONS, OPS, SHORT_DESCRIPTIONS, make_step
from presets import BUILT_IN, current_name, save_user_preset, user_presets
from sections import HelpButton, HelpWindow, LinkLabel, Section, SectionPanel, quiet
from timeline import FrameCache, TimelineBar
from version import VERSION

PLAY_FPS = 30      # how fast Run plays frames that are already computed
DEFAULT_END = 250  # the End frame when the app opens
MAX_SIDE = 12000
PANEL_W = 440     # the control panel
LIST_ROWS = 4     # the recipe list never shows fewer steps than this
LOOKS = {"light": ("Light", Qt.ColorScheme.Light), "dark": ("Dark", Qt.ColorScheme.Dark),
         "mac": ("Match Mac", Qt.ColorScheme.Unknown)}
SECTIONS = (("start", "Start"), ("shape", "Shape"), ("recipe", "Recipe"), ("photo", "Photo and guide"),
            ("finish", "Finish"))
STANDARD_SIZES = [(500, 500), (800, 800), (1000, 1000), (2000, 2000), None, (640, 480), (600, 800),
                  (1280, 1024), (1920, 1080), (3840, 2160)]
PERCENTS = [12.5, 25, 50, 100, 200, 400]


def file_stem(name):
    """A recipe name made safe for a file name: 'BlurSharpen Small (3 / 6)' -> 'BlurSharpen_Small_3_6'."""
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "blur_sharpen"


def next_name(folder, stem):
    """stem_001.png, or one past the highest stem_NNN already in the folder."""
    pat = re.compile(re.escape(stem) + r"_(\d{3,})\.(png|json)$", re.IGNORECASE)
    nums = [int(m.group(1)) for f in Path(folder).glob(stem + "_*") if (m := pat.match(f.name))]
    return f"{stem}_{max(nums, default=0) + 1:03d}.png"


def bump_name(folder, name):
    """The name to offer after `name` was saved: my_file_01 -> my_file_02, cap_v009 -> cap_v010,
    spiral -> spiral_01. Never one already in the folder (image, settings or frames folder)."""
    m = re.fullmatch(r"(.*?)(\d+)", name)
    head, width, n = (m.group(1), len(m.group(2)), int(m.group(2))) if m else (name + "_", 2, 0)
    pat = re.compile(re.escape(head) + r"(\d+)", re.IGNORECASE)
    try:
        here = list(Path(folder).iterdir())
    except OSError:
        here = []
    for p in here:
        if p.is_dir() or p.suffix.lower() in (".png", ".json"):
            if hit := pat.fullmatch(p.name if p.is_dir() else p.stem):
                n = max(n, int(hit.group(1)))
    return f"{head}{n + 1:0{width}d}"


def form_in(widget):
    """A form layout as used in the sections: fields fill the width, on every style."""
    f = QFormLayout(widget)
    f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    f.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    f.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    f.setContentsMargins(10, 9, 10, 10)
    f.setHorizontalSpacing(8)
    f.setVerticalSpacing(6)
    return f


def row_of(*items, stretch=None):
    """Widgets side by side. Strings become labels; the one at index `stretch` gets the spare width
    (by default the spare width stays empty, at the right)."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    for i, x in enumerate(items):
        lay.addWidget(QLabel(x) if isinstance(x, str) else x, 1 if i == stretch else 0)
    if stretch is None:
        lay.addStretch()
    return w


def menu_button(text, tip, fill):
    """A button that opens a menu, filled by `fill(menu)` each time it opens."""
    b = QPushButton(text)
    b.setToolTip(tip)
    m = QMenu(b)
    m.setToolTipsVisible(True)
    m.aboutToShow.connect(lambda: (m.clear(), fill(m)))
    b.setMenu(m)
    return b


class ShapeCombo(QComboBox):
    """The Shape menu: None, Circle, the app's shapes and those in your shapes folder, then Mask image.
    Looks in the folders again each time it opens, so new files show up without a restart."""

    FIXED_TOP, FIXED_END = ["None", "Circle"], "Mask image"

    def __init__(self):
        super().__init__()
        self.refresh()

    def refresh(self):
        cur, cur_file = self.currentText(), self.currentData()
        self.blockSignals(True)
        self.clear()
        for n in self.FIXED_TOP:
            self.addItem(n)
        for p in shape_files():
            if shape_name(p) not in self.FIXED_TOP + [self.FIXED_END]:
                self.addItem(shape_name(p), str(p))
        self.addItem(self.FIXED_END)
        i = self.findData(cur_file) if cur_file else self.findText(cur)
        self.setCurrentIndex(max(i, 0))
        self.blockSignals(False)
        if cur and self.currentText() != cur:   # its file was removed
            self.currentIndexChanged.emit(self.currentIndex())

    def showPopup(self):
        self.refresh()
        super().showPopup()


class SliderRow(QWidget):
    """A slider with a number box, kept in step."""

    def __init__(self, lo, hi, value, decimals=2, on_change=None):
        super().__init__()
        self.scale = 10 ** decimals
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(int(round(lo * self.scale)), int(round(hi * self.scale)))
        self.box = QDoubleSpinBox()
        self.box.setRange(lo, hi)
        self.box.setDecimals(decimals)
        self.box.setSingleStep(1 / self.scale if decimals else 1)
        self.box.setFixedWidth(80)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.slider)
        lay.addWidget(self.box)
        self.slider.valueChanged.connect(lambda v: self.box.setValue(v / self.scale))
        self.box.valueChanged.connect(lambda v: self.slider.setValue(round(v * self.scale)))
        self.box.setValue(value)
        if on_change:
            self.box.valueChanged.connect(lambda _v: on_change())

    def value(self):
        return self.box.value()


def typing_in(w):
    """True if w is a number box or text field holding something typed but not entered yet."""
    if isinstance(w, QComboBox) and w.isEditable():   # the View box
        w = w.lineEdit()
    if isinstance(w, QLineEdit) and isinstance(w.parentWidget(), QAbstractSpinBox):
        w = w.parentWidget()
    if isinstance(w, (QSpinBox, QDoubleSpinBox)):
        return w.cleanText() != w.textFromValue(w.value())
    return isinstance(w, QLineEdit) and w.isModified()


def step_text(s):
    label, _f, params = OPS[s["op"]]
    vals = []
    for k, _l, _lo, _hi, _d, dec in params:
        v = s["p"][k]
        vals.append(f"{v:.{dec}f}")
    return label + ("   " + " / ".join(vals) if vals else "")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blur Sharpen")
        self.photo_path = None
        self.mask_path = None
        self.sim = None
        # Timeline (v3.0). keys: frame -> the Recipe, Guide and Finish settings from that frame on.
        self.keys = {}
        self.end = DEFAULT_END
        self.cache = FrameCache()   # computed frames
        self.frame = 0              # the current frame (the playhead)
        self.sim_frame = 0          # the frame the running sim is at
        self.live_ok = False        # False when a change made the running sim's frame wrong
        self.playing = False
        self.target = None          # a frame being computed up to (after a jump forward)
        self._applying = False      # True while a key sets the controls (no new key then)
        self._shown_key = None      # the key the controls show
        self._exact_scale = None    # the unrounded Radius scale the box was last set to (blends, v3.3)
        self._guides = {}           # guide images for guide settings, for quick key changes
        self._ms = 0.0
        self._note = ""             # shown after the frame in the status bar (notes from Load settings)
        # Timeline off (free run, as before v3.0): Run keeps going and changes apply at once, with
        # free_key; the timeline's keys and computed frames wait unchanged until it is turned on.
        self.timeline_on = False    # read from the preferences once the window is built
        self.free_key = None
        self.tl_frame = 0           # where the timeline was when it was turned off
        self.recipe = copy.deepcopy(BUILT_IN["BlurSharpen Small (3 / 6)"])
        self.recipe_name = "BlurSharpen Small (3 / 6)"   # names saved images
        self.photo_size = None   # the photo's own pixel size
        self._loading = False   # True while Load settings sets the controls
        self.settings = QSettings("JoeLertola", "BlurSharpen")
        # Undo (v4.1), see the undo methods below.
        self.history = History()
        self._now = None         # the settings as of the last finished change (None: not recording yet)
        self._before = None      # how things were before the change being made now
        self._restoring = False  # True while Undo or Redo puts settings back
        self._picture = None     # the last picture kept, shared by entries while it doesn't move on
        self._tick = 0           # goes up each time the picture moves on
        self._commit_timer = QTimer(self)   # a change is finished when nothing more happens for a moment
        self._commit_timer.setSingleShot(True)
        self._commit_timer.setInterval(350)
        self._commit_timer.timeout.connect(self.commit_when_idle)

        self._make_menus()
        self.set_look(self.settings.value("look", "mac"))
        self.view = ImageView()
        self.view.setMinimumSize(500, 500)
        self.view.zoom_changed.connect(self.show_zoom)
        self.view.marker_moved.connect(self.marker_moved)
        self.view.marker_dropped.connect(self.update_markers)

        # The control panel (v4.0): a fixed row of buttons, then sections that open and close.
        # Start and Shape start the picture over; Recipe, Photo and guide, and Finish apply as it runs.
        self.panel = SectionPanel()
        for (key, title), make in zip(SECTIONS, (self._start_group, self._shape_group, self._recipe_group,
                                                 self._guide_group, self._finish_group)):
            self.panel.add(Section(key, title, make(), HELP[key],
                                   self.recipe_room if key == "recipe" else None))
        opened = self.settings.value("open_sections", "recipe,start", str)   # the one used last first
        self.panel.restore(opened.split(","))
        self.panel.changed.connect(
            lambda: self.settings.setValue("open_sections", ",".join(self.panel.open_keys())))
        right = QWidget()
        right.setFixedWidth(PANEL_W)
        rcol = QVBoxLayout(right)
        rcol.setContentsMargins(0, 0, 0, 0)
        rcol.setSpacing(8)
        rcol.addWidget(self._run_group())
        rcol.addWidget(self._newspaper_group())
        rcol.addWidget(self.panel, 1)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(6, 6, 6, 2)
        row = QHBoxLayout()
        row.addWidget(self._view_column(), 1)
        row.addWidget(right)
        outer.addLayout(row, 1)
        outer.addWidget(self._timeline_bar())
        self.setCentralWidget(central)

        self.view.canvas.setFocusPolicy(Qt.FocusPolicy.ClickFocus)   # a click on the image frees the arrow keys
        for key, fn in ((Qt.Key.Key_Right, self.run_btn.toggle), (Qt.Key.Key_Space, self.run_btn.toggle),
                        (Qt.Key.Key_Up, self.step_once),
                        (Qt.Key.Key_Left, lambda: self.go_to(0))):   # the other keys are in the menus
            QShortcut(QKeySequence(key), self, fn)
        QApplication.instance().installEventFilter(self)   # Cmd Z reaches Undo from every box (eventFilter)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.work)
        self.refresh_steps()
        self.keys = {0: self.capture_key()}
        self.free_key = self.capture_key()
        self.timeline_on = self.settings.value("timeline_on", False, bool)
        self.show_timeline_switch()
        self.update_blend_box()
        self.reset()
        self._now = self.doc_state()   # from here on changes can be undone
        self.update_undo_menu()

    # ---------- menus ----------
    def _make_menus(self):
        """File, Edit, View and Help. macOS moves About and Quit to the Blur Sharpen menu."""
        def act(menu, text, fn, keys=None, check=False, role=QAction.MenuRole.NoRole):
            a = QAction(text, self)
            a.setMenuRole(role)   # else macOS may move an entry with "settings" in its name
            a.setCheckable(check)
            if keys:
                a.setShortcuts([QKeySequence(k) for k in (keys if isinstance(keys, list) else [keys])])
            if fn:
                a.triggered.connect(lambda _on=False: fn())
            menu.addAction(a)
            return a
        Role = QAction.MenuRole   # in the key names, Ctrl is the Mac's Cmd
        bar = self.menuBar()

        m = bar.addMenu("File")
        act(m, "Newspaper Look, Black and White...", lambda: self.make_newspaper(False))
        act(m, "Newspaper Look, Color...", lambda: self.make_newspaper(True))
        m.addSeparator()
        act(m, "Load Settings...", self.load_settings, "Ctrl+O")
        act(m, "Load Photo...", self.load_photo, "Ctrl+Shift+O")
        recent = m.addMenu("Recent Photos")
        recent.setToolTipsVisible(True)
        recent.aboutToShow.connect(lambda: (recent.clear(), self.fill_recent(recent)))
        self.fill_recent(recent)   # a Mac menu that starts empty can't be opened
        m.addSeparator()
        act(m, "Save Image...", self.save_one, "Ctrl+S")
        act(m, "Save Settings...", self.save_settings_only, "Ctrl+Shift+S")
        self.bits16 = act(m, "Save Images as 16-bit PNG", None, check=True)   # also for exported frames
        m.addSeparator()
        self.export_act = act(m, "Export Animation...", self.render_frames, "Ctrl+E")
        m.addSeparator()
        act(m, "Show Presets and Shapes Folder", lambda: show_folder(USER_DIR))
        act(m, "Quit Blur Sharpen", self.close, "Ctrl+Q", role=Role.QuitRole)

        # macOS adds Writing Tools, AutoFill, Dictation and Emoji to a menu called exactly "Edit". The
        # invisible character at the end keeps them out; none of them are any use here.
        m = bar.addMenu("Edit\u200b")
        self.undo_act = act(m, "Undo", self.undo, "Ctrl+Z")
        self.redo_act = act(m, "Redo", self.redo, "Ctrl+Shift+Z")
        m.addSeparator()
        act(m, "Copy Image", self.copy_image, "Ctrl+Shift+C")   # Cmd C stays with the text in a box

        m = bar.addMenu("View")
        act(m, "Zoom In", lambda: self.view.zoom_step(1), ["Ctrl++", "Ctrl+="])
        act(m, "Zoom Out", lambda: self.view.zoom_step(-1), "Ctrl+-")
        act(m, "Fit in Window", lambda: self.view.set_zoom(None), "Ctrl+0")
        act(m, "Actual Pixels", lambda: self.view.set_zoom(100), "Ctrl+1")
        m.addSeparator()
        self.guide_act = act(m, "Show Guide", lambda: self.show_guide.toggle(), "Ctrl+G", check=True)
        self.timeline_act = act(m, "Timeline", lambda: self.bar.on_box.toggle(), "Ctrl+T", check=True)
        m.addSeparator()
        self.section_acts = {k: act(m, title, lambda k=k: self.panel.toggle(k), check=True) for k, title in SECTIONS}
        m.addSeparator()
        looks = m.addMenu("Appearance")
        group = QActionGroup(self)   # one at a time
        self.look_acts = {}
        for look, (title, _scheme) in LOOKS.items():
            self.look_acts[look] = act(looks, title, lambda look=look: self.set_look(look), check=True)
            group.addAction(self.look_acts[look])
        m.aboutToShow.connect(self.update_view_menu)

        m = bar.addMenu("Help")
        act(m, "User Guide", self.show_guide_window)
        act(m, "Blur Sharpen Help", self.show_help, "Ctrl+?")
        act(m, "About Blur Sharpen", self.show_about, role=Role.AboutRole)

    def set_look(self, look):
        """Light, dark, or whichever the Mac is set to. Remembered; not part of a picture's settings."""
        look = look if look in LOOKS else "mac"
        self.look_acts[look].setChecked(True)
        self.settings.setValue("look", look)
        QApplication.styleHints().setColorScheme(LOOKS[look][1])

    def update_view_menu(self):
        """The check marks, as things are now."""
        self.guide_act.setChecked(self.show_guide.isChecked())
        self.timeline_act.setChecked(self.timeline_on)
        for k, a in self.section_acts.items():
            a.setChecked(self.panel.sections[k].is_open)

    def show_guide_window(self):
        if getattr(self, "guide_window", None) is None:
            self.guide_window = GuideWindow(self)
        self.guide_window.show()
        self.guide_window.raise_()
        self.guide_window.activateWindow()

    def show_help(self):
        if getattr(self, "help_window", None) is None:
            self.help_window = HelpWindow("Blur Sharpen Help", HELP_WINDOW, self)
        self.help_window.show()
        self.help_window.raise_()
        self.help_window.activateWindow()

    def show_about(self):
        QMessageBox.about(self, "About Blur Sharpen", f"<b>Blur Sharpen {VERSION}</b><p>Reaction diffusion images "
                          "and animations, grown by blurring and sharpening a picture over and over.</p>"
                          "<p>By Joe Lertola</p>")

    def eventFilter(self, obj, e):
        """A box with text in it (a number box, the View box) would keep Cmd Z and Shift Cmd Z to itself.
        Unless something typed in it is not entered yet, let the Edit menu have them, to undo the last
        change. It watches every box in this window, also those made later, so none is missed: the focus
        starts in the View box and stays there, as a click on a button or slider doesn't take it."""
        if (e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Z
                and e.modifiers() & Qt.KeyboardModifier.ControlModifier
                and isinstance(obj, QWidget) and obj.window() is self and not typing_in(obj)):
            e.ignore()
            return True
        return super().eventFilter(obj, e)

    # ---------- image view ----------
    ZOOM_ITEMS = ["Fit in window", "25%", "50%", "100% (actual pixels)", "200%", "400%"]

    def _view_column(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        bar = QHBoxLayout()
        self.zoom_combo = QComboBox()
        self.zoom_combo.setEditable(True)
        self.zoom_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.zoom_combo.addItems(self.ZOOM_ITEMS)
        self.zoom_combo.setMinimumContentsLength(18)
        self.zoom_combo.setToolTip("View size. Pick one or type any percent and press Return.\n"
                                   "Keys: Cmd + and Cmd - zoom, Cmd 0 fits the window, Cmd 1 is 100%.\n"
                                   "Drag the image to move around when it is bigger than the window.")
        self.zoom_combo.activated.connect(lambda i: self.zoom_typed(self.zoom_combo.itemText(i)))
        self.zoom_combo.lineEdit().returnPressed.connect(lambda: self.zoom_typed(self.zoom_combo.currentText()))
        minus, plus = QPushButton("\u2212"), QPushButton("+")
        for b, d in ((minus, -1), (plus, 1)):
            b.setFixedWidth(36)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _, d=d: self.view.zoom_step(d))
        bar.addWidget(QLabel("View"))
        bar.addWidget(self.zoom_combo)
        bar.addWidget(minus)
        bar.addWidget(plus)
        bar.addStretch()
        col.addLayout(bar)
        col.addWidget(self.view, 1)
        return w

    def zoom_typed(self, text):
        if text.strip().lower().startswith("fit"):
            self.view.set_zoom(None)
            return
        m = re.search(r"\d+(\.\d+)?", text)
        if m:
            self.view.set_zoom(float(m.group()))
        else:
            self.show_zoom(self.view.shown_percent(), self.view.fit)

    def show_zoom(self, percent, fit):
        pct = f"{percent:.0f}%" if percent >= 10 else f"{percent:.1f}%"
        self.zoom_combo.setEditText(f"Fit in window ({pct})" if fit else pct)

    # ---------- control groups ----------
    def _run_group(self):
        """Always in view above the sections: Run, Step, Reset and Save image."""
        self.run_btn = QPushButton("Run")
        self.run_btn.setCheckable(True)
        self.run_btn.setToolTip("Run or pause (right arrow or space bar). With the timeline on, it runs to the\n"
                                "End frame set there.")
        self.run_btn.toggled.connect(self.toggle_run)
        step_btn = QPushButton("Step")
        step_btn.setToolTip("One frame on (up arrow).")
        step_btn.clicked.connect(self.step_once)
        reset_btn = QPushButton("Reset")
        reset_btn.setToolTip("Back to frame 0, the start image (left arrow). With the timeline on, computed\n"
                             "frames are kept.")
        reset_btn.clicked.connect(lambda: self.go_to(0))
        save_btn = QPushButton("Save image...")
        save_btn.setToolTip("Saves the image and, beside it, a .json file with every setting.\n"
                            "For a movie: Export animation, on the timeline or in the File menu.\n"
                            "For 16-bit images: the File menu.")
        save_btn.clicked.connect(self.save_one)
        row = row_of(self.run_btn, step_btn, reset_btn, save_btn, stretch=0)
        row.layout().setContentsMargins(0, 3, 0, 0)
        return row

    def _newspaper_group(self):
        """The one-click newspaper look (v4.3), and under it, once it is used, what to adjust."""
        g = QWidget()
        col = QVBoxLayout(g)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        buttons = []
        for text, color in (("Black and white...", False), ("Color...", True)):
            b = QPushButton(text)
            b.setToolTip("Pick a photo. The rest is set for you, and it runs for a few seconds and stops.")
            b.clicked.connect(lambda _on, c=color: self.make_newspaper(c))
            buttons.append(b)
        row = row_of("Newspaper look", *buttons, HelpButton(HELP["newspaper"]), stretch=1)
        row.layout().setStretch(2, 1)
        row.layout().setContentsMargins(4, 0, 7, 0)
        col.addWidget(row)
        self.newspaper_tip = LinkLabel(
            "To adjust the look, change one of these, then press Run again:<br>"
            "Dot size: <a href='recipe'>Radius scale</a><br>"
            "Lighter or darker: <a href='photo'>Black point and White point</a>"
            "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href='hide'>Hide this</a>")
        self.newspaper_tip.setContentsMargins(4, 0, 0, 2)
        self.newspaper_tip.linkActivated.connect(self.newspaper_link)
        self.newspaper_tip.hide()
        self.tip_hidden = False
        col.addWidget(self.newspaper_tip)
        return g

    def is_newspaper(self):
        """The newspaper look on the free run: Run stops every 300 steps, and the tip shows."""
        return self.recipe_name == NEWSPAPER and not self.timeline_on

    def newspaper_link(self, link):
        """A click in the tip: show the control it names."""
        if link == "hide":
            self.tip_hidden = True
            self.newspaper_tip.hide()
            return
        self.panel.open(link)
        box = self.r_scale if link == "recipe" else self.g_black.box
        box.setFocus()
        box.selectAll()

    def make_newspaper(self, color):
        """Ask for a photo, set everything for the newspaper look, and run. Nothing else to know."""
        p = self.choose_photo(self.photo_path or "")
        if not p or (len(self.keys) > 1 and not self.ask_drop_movie()):
            return
        self.stop()
        self.note(NEWSPAPER)
        if self.timeline_on:   # one picture, not a movie, so a change and Run again just carry on
            self.timeline_on = False
            self.settings.setValue("timeline_on", False)
            self.update_blend_box()
        self.tl_frame = 0
        self.tip_hidden = False
        self.apply_settings(newspaper_settings(p, color), NEWSPAPER)
        self._note = ""
        self.show_timeline_switch()
        self.panel.open("photo")    # where the controls in the tip are
        self.panel.open("recipe")
        self.run_btn.setChecked(True)

    def ask_drop_movie(self):
        n = len(self.keys)
        box = QMessageBox(self)
        box.setWindowTitle(NEWSPAPER)
        box.setText(f"Your movie has {n} keys. The newspaper look replaces it. Go on?")
        box.setInformativeText("Undo brings the movie back.")
        go = box.addButton("Replace the Movie", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is go

    def _recipe_group(self):
        g = QWidget()
        v = QVBoxLayout(g)
        v.setContentsMargins(10, 9, 10, 10)
        v.setSpacing(6)

        self.preset_combo = QComboBox()
        # Long preset names must not widen the side panel; the open menu still shows them in full.
        self.preset_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset_combo.setMinimumContentsLength(20)
        self.fill_presets()
        self.preset_combo.activated.connect(self.pick_preset)

        def preset_menu(m):
            m.addAction("Save this recipe as a preset...", self.save_preset)
            m.addAction("Delete a preset...", self.delete_preset).setToolTip(
                "Moves one of your saved presets to the Trash")
            m.addAction("Show the presets folder", lambda: show_folder(PRESET_DIR)).setToolTip(
                f"Your presets are saved in {PRESET_DIR}")
        v.addWidget(row_of(self.preset_combo, menu_button("Presets", "Save, delete or find your presets",
                                                          preset_menu), stretch=0))

        self.step_list = QListWidget()
        self.step_list.currentRowChanged.connect(self.show_step_editor)
        self.step_list.itemChanged.connect(self.step_toggled)
        v.addWidget(self.step_list, 1)   # takes the section's spare height, and has its own scroll bar

        add = QPushButton("Add step")
        menu = QMenu(add)
        for key, (label, _f, _p) in OPS.items():
            menu.addAction(label, lambda k=key: self.add_step(k))
        add.setMenu(menu)
        btns = [add]
        for text, fn in (("Remove", self.remove_step), ("Copy", self.copy_step),
                         ("Up", lambda: self.move_step(-1)), ("Down", lambda: self.move_step(1))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.append(b)
        v.addWidget(row_of(*btns))

        # The settings of the step picked in the list.
        self.editor_box = QFrame()
        self.editor_box.setFrameShape(QFrame.Shape.StyledPanel)
        ev = QVBoxLayout(self.editor_box)
        ev.setContentsMargins(10, 7, 10, 8)
        ev.setSpacing(4)
        self.editor_title = QLabel("Step settings")
        bold = self.editor_title.font()
        bold.setBold(True)
        self.editor_title.setFont(bold)
        self.editor_help = HelpButton()
        ev.addWidget(row_of(self.editor_title, self.editor_help, stretch=0))
        fields = QWidget()
        self.editor = form_in(fields)
        self.editor.setContentsMargins(0, 0, 0, 0)
        ev.addWidget(fields)
        v.addWidget(self.editor_box)

        self.per_frame = QSpinBox()
        self.per_frame.setRange(1, 200)
        self.per_frame.setKeyboardTracking(False)
        self.per_frame.setValue(1)
        self.per_frame.setToolTip("Steps from one frame to the next. Part of the timeline keys, so it can "
                                  "change during a movie (more steps per frame = faster growth).")
        self.per_frame.valueChanged.connect(self.on_edit)
        self.step_size = QDoubleSpinBox()
        self.step_size.setRange(0.02, 1.0)
        self.step_size.setKeyboardTracking(False)
        self.step_size.setSingleStep(0.05)
        self.step_size.setDecimals(2)
        self.step_size.setValue(1.0)
        self.step_size.setToolTip(
            "How far each step goes toward the recipe's result. 1 = all the way.\n"
            "0.25 = a quarter of the way: smaller changes per step for smoother animation,\n"
            "so it takes about four times as many steps to grow the same pattern.")
        self.step_size.valueChanged.connect(self.on_edit)
        self.r_scale = QDoubleSpinBox()
        self.r_scale.setRange(0.01, 1000.0)
        self.r_scale.setKeyboardTracking(False)   # typing 20 makes one change, not 2 then 20
        self.r_scale.setSingleStep(0.1)
        self.r_scale.setDecimals(2)
        self.r_scale.setValue(1.0)
        self.r_scale.setToolTip(
            "Multiplies the radius of every step that has one (blurs, sharpens, Median,\n"
            "High Pass, Maximum, Minimum). 2 = the same kind of pattern at twice the size.\n"
            "The recipe's own numbers don't change. Part of the timeline keys.\n"
            "Median, Maximum and Minimum use whole pixels, so small changes may not show there,\n"
            "and big scales are slow with them.\n"
            "Between keys that blend, it shows the scale at the current frame.")
        self.r_scale.valueChanged.connect(self.on_edit)
        self.r_blend = QCheckBox("Blend from previous key")
        self.r_blend.setChecked(True)
        self.r_blend.setEnabled(False)
        self.r_blend.setToolTip(
            "On: the Radius scale changes gradually from the previous key to this one\n"
            "(the same percent each frame), so the pattern grows or shrinks smoothly.\n"
            "Off: the scale jumps when this key arrives, and the pattern re-forms.\n"
            "New keys start on. Go to a key (a diamond) to change it; between keys it\n"
            "shows whether the stretch you are in is blending. Timeline only.")
        self.r_blend.toggled.connect(self.on_edit)
        self.tile = QCheckBox("Tileable")
        self.tile.setToolTip("The pattern wraps around at the edges, so copies of the picture fit side by side.")
        self.tile.setChecked(True)
        self.tile.toggled.connect(self.on_edit)
        v.addWidget(row_of("Radius scale", self.r_scale, self.r_blend))
        v.addWidget(row_of("Step size", self.step_size, "Steps per frame", self.per_frame, self.tile))
        return g

    def recipe_room(self):
        """Extra height the Recipe section likes when there is room: the list then shows 7 steps (or all
        of a longer recipe) with space kept for a step with three sliders, so clicking from step to step
        doesn't move the sections below."""
        row = max(self.step_list.sizeHintForRow(0), 18)
        more = (max(7, len(self.recipe)) - LIST_ROWS) * row
        return more + max(0, 185 - self.editor_box.minimumSizeHint().height())

    def _start_group(self):
        g = QWidget()
        f = self.start_form = form_in(g)
        self.seed_combo = QComboBox()
        self.seed_combo.addItems(["Random noise", "Color noise", "Single dot", "Color dot", "Photo"])
        self.seed_combo.setToolTip("Color noise: a different noise in red, green and blue. Color dot: three "
                                   "dots a little apart, one per channel. Both turn Color on.")
        self.seed_combo.currentIndexChanged.connect(self.start_changed)
        self.color_on = QCheckBox("Color")
        self.color_on.setToolTip("Runs the recipe on red, green and blue separately, each guided by its own "
                                 "color of the photo, and shows and saves color. About 2x slower. "
                                 "Random noise and Single dot start the same in all three, so the picture "
                                 "stays mostly black and white with color where the photo has it.")
        self.color_on.toggled.connect(self.color_toggled)
        f.addRow("Start from", row_of(self.seed_combo, self.color_on, stretch=0))
        self.start_photo = QLabel("No photo yet. Load one in Photo and guide.")
        f.addRow("Photo", self.start_photo)
        tip = ("Width and height in pixels. With a photo the two are linked to the photo's shape. "
               "Loading a photo sets them to its own size. Changing the size starts over.")
        self.w_box, self.h_box = QSpinBox(), QSpinBox()
        for box, other in ((self.w_box, False), (self.h_box, True)):
            box.setRange(8, MAX_SIDE)
            box.setSingleStep(100)
            box.setValue(800)
            box.setToolTip(tip)
            box.setKeyboardTracking(False)
            box.valueChanged.connect(lambda v, o=other: self.size_typed(v, o))
        size_menu = QPushButton("Sizes")
        self.size_menu = QMenu(size_menu)
        self.size_menu.aboutToShow.connect(self.fill_size_menu)
        size_menu.setMenu(self.size_menu)
        size_row = row_of(self.w_box, "x", self.h_box, size_menu, stretch=0)
        size_row.layout().setStretch(2, 1)
        f.addRow("Size (pixels)", size_row)
        self.rand_box = QSpinBox()
        self.rand_box.setRange(0, 99999)
        self.rand_box.setKeyboardTracking(False)   # typing 25 makes one change, not 2 then 25
        self.rand_box.setValue(1)
        self.rand_box.setToolTip("Picks which random noise to start from. The same number gives the same "
                                 "start again. Color noise uses this number and the next two. "
                                 "Changing it starts over.")
        self.rand_box.valueChanged.connect(self.reset)
        self.rand_box.setFixedWidth(100)
        self.rand_row = row_of(self.rand_box)
        f.addRow("Noise number", self.rand_row)
        self.dot_box = QSpinBox()
        self.dot_box.setRange(1, 200)
        self.dot_box.setValue(3)
        self.dot_box.setToolTip("The size of the starting dot, in pixels. Changing it starts over.")
        self.dot_box.valueChanged.connect(self.dot_moved)
        self.dot_box.setFixedWidth(100)
        self.dot_row = row_of(self.dot_box)
        f.addRow("Dot radius", self.dot_row)
        # Dot positions in percent of width and height from the top left: one row for Single dot,
        # three (red, green, blue) for Color dot. Changing one starts over so the dot moves at once.
        self.dot_rows = []
        for name in ("Red", "Green", "Blue"):
            row = QWidget()
            hl = QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 0)
            boxes = []
            for axis in ("X", "Y"):
                b = QDoubleSpinBox()
                b.setRange(0, 100)
                b.setDecimals(1)
                b.setSingleStep(1)
                b.setValue(50)
                b.setSuffix(" %")
                b.setToolTip("Where the dot starts, in percent of the width (X) and height (Y) from the top "
                             "left: 50 and 50 is the middle. Or drag the dot's ring on the image (shown while "
                             "stopped). In color each dot sits a few pixels off its spot, so three dots at "
                             "the same place don't cover each other.")
                b.valueChanged.connect(self.dot_moved)
                hl.addWidget(QLabel(axis))
                hl.addWidget(b, 1)
                boxes.append(b)
            label = QLabel(f"{name} dot")
            f.addRow(label, row)
            self.dot_rows.append((label, row, boxes))
        self.update_start_rows()
        return g

    def photo_fit(self, w, h):
        """The largest size with the photo's shape that fits inside w x h."""
        pw, ph = self.photo_size
        k = min(w / pw, h / ph)
        return max(8, round(pw * k)), max(8, round(ph * k))

    def capped(self, w, h):
        """w x h scaled down (same shape) if a side is over the limit."""
        k = min(1.0, MAX_SIDE / max(w, h))
        return max(8, round(w * k)), max(8, round(h * k))

    def set_boxes(self, w, h):
        for box, v in ((self.w_box, w), (self.h_box, h)):
            box.blockSignals(True)
            box.setValue(int(v))
            box.blockSignals(False)

    def set_size(self, w, h):
        """New size from the menu. A photo keeps its shape and fits inside w x h. Starts over."""
        self.set_boxes(*(self.photo_fit(w, h) if self.photo_path else self.capped(w, h)))
        self.reset()

    def size_typed(self, v, height):
        """One box was typed in. With a photo the other follows the photo's shape."""
        w, h = self.w_box.value(), self.h_box.value()
        if self.photo_path:
            pw, ph = self.photo_size
            w, h = self.capped(round(v * pw / ph), v) if height else self.capped(v, round(v * ph / pw))
        self.set_boxes(w, h)
        self.reset()

    def percent_size(self, pct):
        """pct of the photo's own size, or of the current size without a photo."""
        w, h = self.photo_size if self.photo_path else (self.w_box.value(), self.h_box.value())
        return self.capped(w * pct / 100, h * pct / 100)

    def fill_size_menu(self):
        """Built each time it opens, so the percent items show the size they give."""
        m = self.size_menu
        m.clear()
        for wh in STANDARD_SIZES:
            if wh is None:
                m.addSeparator()
            else:
                w, h = wh
                fit = self.photo_fit(w, h) if self.photo_path else (w, h)
                text = f"{w} x {h}" + (f"   (photo: {fit[0]} x {fit[1]})" if fit != (w, h) else "")
                m.addAction(text, lambda w=w, h=h: self.set_size(w, h))
        swap = m.addAction("Swap width and height",
                           lambda: self.set_size(self.h_box.value(), self.w_box.value()))
        swap.setEnabled(not self.photo_path)
        m.addSeparator()
        m.addAction("Percent of the photo's own size:" if self.photo_path
                    else "Percent of the current size:").setEnabled(False)
        for pct in PERCENTS:
            w, h = self.percent_size(pct)
            m.addAction(f"{pct:g}%   ({w} x {h})", lambda w=w, h=h: (self.set_boxes(w, h), self.reset()))

    def dot_positions(self):
        """(x, y) fractions for the red, green and blue dots (the first is the Single dot)."""
        return [(bx.value() / 100.0, by.value() / 100.0) for _l, _r, (bx, by) in self.dot_rows]

    def update_start_rows(self):
        """Show only the Start controls that matter for this start."""
        f, start = self.start_form, self.seed_combo.currentText()
        for i, (label, row, _b) in enumerate(self.dot_rows):
            show = start == "Color dot" or (start == "Single dot" and i == 0)
            f.setRowVisible(row, show)
            label.setText(("Red", "Green", "Blue")[i] + " dot" if start == "Color dot" else "Dot position")
        f.setRowVisible(self.dot_row, start in ("Single dot", "Color dot"))
        f.setRowVisible(self.start_photo, start == "Photo")
        self.start_photo.setText(self.photo_name(300) if self.photo_path
                                 else "No photo yet. Load one in Photo and guide.")
        # The noise number also drives Add Noise steps, in this recipe or any key's.
        recipes = [self.recipe] + [k["recipe"] for k in self.keys.values()]
        noisy = any(st["op"] == "add_noise" for r in recipes for st in r)
        f.setRowVisible(self.rand_row, noisy or start in ("Random noise", "Color noise")
                        or (start == "Photo" and not self.photo_path))   # without a photo it starts from noise

    def photo_name(self, width):
        """The photo's name and size, cut short in the middle to fit."""
        text = f"{Path(self.photo_path).name}  ({self.photo_size[0]} x {self.photo_size[1]})"
        return self.start_photo.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, width)

    def make_room(self):
        """A control was changed in a way that can make its section taller: close other sections if it
        no longer fits. Not while a key or a settings file sets the controls."""
        if not (self._applying or self._loading):
            self.panel.fit_soon()

    def dot_moved(self, *_):
        if self.seed_combo.currentText() in ("Single dot", "Color dot"):
            self.reset()

    def marker_moved(self, i, x, y):
        """A dot's ring was dragged on the image: set its boxes and start over from there."""
        bx, by = self.dot_rows[i][2]
        for b, v in ((bx, x), (by, y)):
            b.blockSignals(True)
            b.setValue(round(v * 100, 1))
            b.blockSignals(False)
        self.reset()

    def update_markers(self):
        """Rings on the image for the start dots, to drag them; shown only while stopped at frame 0."""
        start = self.seed_combo.currentText()
        if start not in ("Single dot", "Color dot") or self.playing or self.frame != 0:
            self.view.set_markers([])
            return
        pos = self.dot_positions()
        if start == "Single dot":
            self.view.set_markers([(pos[0][0], pos[0][1], "#ffcc00", 0.0, 0.0, 0.0)])
            return
        d = max(3.0, 1.3 * self.dot_box.value())   # as ColorSim.seed_dot places them
        self.view.set_markers([(x, y, c, math.cos(math.radians(a)), math.sin(math.radians(a)), d)
                               for (x, y), c, a in zip(pos, ("#ff3333", "#33dd33", "#3377ff"), (-90, 30, 150))])

    def start_changed(self, *_):
        self.update_start_rows()
        if self.seed_combo.currentText() == "Photo" and not self.photo_path and not self._loading:
            self.panel.open("photo")   # where Load photo is
        self.make_room()
        if self.seed_combo.currentText().startswith("Color") and not self.color_on.isChecked():
            self.color_on.setChecked(True)   # starts over in color
        else:
            self.reset()

    def color_toggled(self, on):
        self.channel_combo.setEnabled(not on)
        start = self.seed_combo.currentText()
        if not on and start.startswith("Color"):
            self.seed_combo.blockSignals(True)
            self.seed_combo.setCurrentText("Random noise" if start == "Color noise" else "Single dot")
            self.seed_combo.blockSignals(False)
        self.reset()

    def _guide_group(self):
        g = QWidget()
        col = QVBoxLayout(g)
        col.setContentsMargins(10, 9, 10, 10)
        col.setSpacing(6)
        b = QPushButton("Load photo...")
        b.clicked.connect(self.load_photo)
        recent = menu_button("Recent", "Photos you loaded before", self.fill_recent)
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setToolTip("Stop using the photo. The picture keeps its size.")
        self.clear_btn.clicked.connect(self.clear_photo)
        self.show_guide = QCheckBox("Show guide")
        self.show_guide.setToolTip("Show the guide image instead of the pattern")
        self.show_guide.toggled.connect(lambda _v: self.show_image())
        col.addWidget(row_of(b, recent, self.clear_btn, self.show_guide))
        self.photo_label = QLabel("No photo")
        col.addWidget(self.photo_label)

        # The guide: an untouched copy of the photo. Shown only with a photo, since it does nothing without.
        self.guide_rows = QWidget()
        f = form_in(self.guide_rows)
        f.setContentsMargins(0, 2, 0, 0)
        self.channel_combo = QComboBox()
        self.channel_combo.addItems(["Gray", "Red", "Green", "Blue"])
        self.channel_combo.setToolTip("In Color mode each channel is guided by its own color, so this is not used.")
        self.channel_combo.currentIndexChanged.connect(self.update_guide)
        self.g_black = SliderRow(0, 254, 0, 0, self.update_guide)
        self.g_white = SliderRow(1, 255, 255, 0, self.update_guide)
        self.g_gamma = SliderRow(0.1, 5, 1.0, 2, self.update_guide)
        self.g_blur = SliderRow(0, 30, 0, 1, self.update_guide)
        self.g_invert = QCheckBox("Invert")
        self.g_invert.toggled.connect(self.update_guide)
        f.addRow("Channel", row_of(self.channel_combo, self.g_invert))
        f.addRow("Black point", self.g_black)
        f.addRow("White point", self.g_white)
        f.addRow("Midtones", self.g_gamma)
        f.addRow("Blur", self.g_blur)
        col.addWidget(self.guide_rows)
        col.addStretch()
        self.show_photo()
        return g

    def show_photo(self):
        """The photo's name, and the guide controls only when there is a photo."""
        has = bool(self.photo_path)
        self.photo_label.setText(self.photo_name(PANEL_W - 40) if has else "No photo")
        self.photo_label.setToolTip(self.photo_path if has else "")
        self.clear_btn.setVisible(has)
        self.show_guide.setVisible(has)
        self.guide_act.setEnabled(has)
        self.guide_rows.setVisible(has)
        self.update_start_rows()
        self.make_room()

    def guide_params(self):
        return {"channel": self.channel_combo.currentText(), "black": self.g_black.value(),
                "white": self.g_white.value(), "gamma": self.g_gamma.value(),
                "blur": self.g_blur.value(), "invert": self.g_invert.isChecked()}

    def guide_for(self, g):
        """The guide image for these guide settings, made from the untouched photo. A few are kept,
        so keys that switch between guide settings stay quick."""
        if self.sim is None or not self.photo_path:
            return None
        color = isinstance(self.sim, ColorSim)
        size = (self.sim.width, self.sim.height)
        gkey = (self.photo_path, size, color, json.dumps(g, sort_keys=True))
        if gkey in self._guides:
            return self._guides[gkey]
        raw_key = (self.photo_path, size, "RGB" if color else g["channel"])
        if getattr(self, "_raw_key", None) != raw_key:
            self._raw = load_rgb(self.photo_path, size) if color else load_gray(self.photo_path, size, raw_key[2])
            self._raw_key = raw_key
        lo, hi = g["black"] / 255, g["white"] / 255
        gd = np.clip((self._raw - lo) / max(hi - lo, 1e-4), 0, 1) ** (1.0 / g["gamma"])
        if g["blur"] > 0:
            gd = gaussian_filter(gd, (g["blur"], g["blur"], 0) if color else g["blur"], mode="reflect")
        if g["invert"]:
            gd = 1.0 - gd
        if len(self._guides) >= 8:
            self._guides.pop(next(iter(self._guides)))
        self._guides[gkey] = gd = gd.astype(np.float32)
        return gd

    def update_guide(self, *_):
        """A guide control changed: a key at the current frame."""
        self.on_edit()
        if self.show_guide.isChecked() and self.sim is not None:
            self.show_image()

    def _finish_group(self):
        g = QWidget()
        f = self.finish_form = form_in(g)
        self.plain_on = QCheckBox("Threshold (no photo needed)")
        self.plain_on.setToolTip("Crisp edges: cuts the picture to black and white at one level. In Color mode red, "
                                 "green and blue are each cut, giving solid flat colors.")
        self.plain_on.toggled.connect(lambda v: self.pick_finish(v, self.finish_on))
        self.plain_level = SliderRow(0.05, 0.95, 0.5, 2, self.update_finish)
        self.plain_soften = SliderRow(0, 5, 2, 1, self.update_finish)
        self.finish_on = QCheckBox("Threshold by guide (needs a photo)")
        self.finish_on.setToolTip("Smaller dots in the photo's light and dark areas. Mid grays are unchanged.")
        self.finish_on.toggled.connect(lambda v: self.pick_finish(v, self.plain_on))
        self.finish_strength = SliderRow(0, 1, 0.5, 2, self.update_finish)
        self.finish_soften = SliderRow(0, 5, 2, 1, self.update_finish)
        f.addRow(self.plain_on)
        f.addRow("Level", self.plain_level)
        f.addRow("Soften", self.plain_soften)
        f.addRow(self.finish_on)
        f.addRow("Strength", self.finish_strength)
        f.addRow("Soften", self.finish_soften)
        self.update_finish_rows()
        return g

    def update_finish_rows(self):
        """Each threshold's sliders show only while it is on."""
        for box, rows in ((self.plain_on, (self.plain_level, self.plain_soften)),
                          (self.finish_on, (self.finish_strength, self.finish_soften))):
            for r in rows:
                self.finish_form.setRowVisible(r, box.isChecked())
        self.make_room()

    def pick_finish(self, on, other):
        """A Finish checkbox changed. Ticking one unticks the other."""
        if on and other.isChecked():
            other.blockSignals(True)
            other.setChecked(False)
            other.blockSignals(False)
        self.update_finish_rows()
        self.update_finish()

    def finish_params(self):
        return {"on": self.finish_on.isChecked(), "strength": self.finish_strength.value(),
                "soften": self.finish_soften.value(), "plain_on": self.plain_on.isChecked(),
                "level": self.plain_level.value(), "plain_soften": self.plain_soften.value()}

    def set_finish(self, fin):
        """Set the Finish controls. Missing entries keep their value, except the plain
        threshold, which files from before v3.6 don't have: off."""
        for k, row in (("strength", self.finish_strength), ("soften", self.finish_soften),
                       ("level", self.plain_level), ("plain_soften", self.plain_soften)):
            row.box.setValue(fin.get(k, row.value()))
        on = fin.get("on", self.finish_on.isChecked())
        self.finish_on.setChecked(on)
        self.plain_on.setChecked(fin.get("plain_on", False) and not on)

    def update_finish(self, *_):
        self.on_edit()

    def _shape_group(self):
        g = QWidget()
        f = self.shape_form = form_in(g)
        self.shape_combo = ShapeCombo()
        self.shape_combo.setToolTip("Circle, one of the app's shapes or your own (any SVG, or PNG with a see-through "
                                    "background, in your shapes folder: see the File menu), or Mask image (any "
                                    "file you load). "
                                    "In an SVG or see-through PNG the filled part grows, and the shape keeps "
                                    "its proportions, centered. In any other image white grows, and the image "
                                    "is stretched to the picture size.")
        self.shape_combo.currentIndexChanged.connect(self.shape_changed)
        self.circle_size = SliderRow(0.05, 1.0, 0.9, 2, self.circle_changed)
        self.circle_size.box.setKeyboardTracking(False)
        b = QPushButton("Load mask...")
        b.clicked.connect(self.load_mask)
        self.mask_label = QLabel()
        self.set_mask_label(None)
        self.outside_black = QCheckBox("Black outside the shape")
        self.outside_black.setToolTip("Off: outside the shape is white, and black lines tend to run "
                                      "into the edge. On: outside is black, so the edge acts like a black line "
                                      "and the pattern keeps a white gap from it.")
        self.outside_black.toggled.connect(self.reset)
        f.addRow("Shape", row_of(self.shape_combo, b, stretch=0))
        f.addRow("Circle size", self.circle_size)
        f.addRow("Mask", self.mask_label)
        f.addRow(self.outside_black)
        self.update_shape_rows()
        return g

    def update_shape_rows(self):
        """Show only the Shape controls that matter for this shape."""
        shape = self.shape_combo.currentText()
        self.shape_form.setRowVisible(self.circle_size, shape == "Circle")
        self.shape_form.setRowVisible(self.mask_label, shape == "Mask image")
        self.shape_form.setRowVisible(self.outside_black, shape != "None")

    def shape_changed(self, *_):
        self.update_shape_rows()
        self.make_room()
        self.reset()

    def circle_changed(self):
        if self.shape_combo.currentText() == "Circle":
            self.reset()

    # ---------- recipe editing ----------
    def fill_presets(self):
        self.preset_combo.clear()
        self.preset_combo.addItem("Choose a preset...")
        for name in BUILT_IN:
            self.preset_combo.addItem(name)
        mine = user_presets()
        if mine:
            self.preset_combo.insertSeparator(self.preset_combo.count())
            for name in mine:
                self.preset_combo.addItem("My: " + name)

    def pick_preset(self, index):
        name = self.preset_combo.itemText(index)
        if name.startswith("My: "):
            rec = user_presets().get(name[4:])
        else:
            rec = BUILT_IN.get(name)
        if rec:
            self.note("Preset")
            self.recipe[:] = copy.deepcopy(rec)
            self.recipe_name = name[4:] if name.startswith("My: ") else name
            self.refresh_steps()
            self.on_edit()
            msg = f"Recipe: {name}, from frame {self.frame} on (a key there)."
            if self.frame:
                msg += " To use it from the start, press Reset (frame 0) first, then pick it."
            self.statusBar().showMessage(msg)

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "Save recipe", "Name:")
        if ok and name.strip():
            path = save_user_preset(name.strip(), self.recipe)
            self.fill_presets()
            self.statusBar().showMessage(f"Saved {path.name}")

    def delete_preset(self):
        mine = list(user_presets())
        if not mine:
            QMessageBox.information(self, "Delete preset", "You have no saved presets. Built-in presets can't be deleted.")
            return
        name, ok = QInputDialog.getItem(self, "Delete preset", "Move this saved preset to the Trash:", mine, 0, False)
        if ok and name:
            src = PRESET_DIR / f"{name}.json"
            dest = Path.home() / ".Trash" / f"blur_sharpen preset {name} {time.strftime('%Y%m%d-%H%M%S')}.json"
            where = "the Trash"
            try:
                shutil.move(str(src), str(dest))
            except OSError:
                (PRESET_DIR / "_deleted").mkdir(exist_ok=True)
                shutil.move(str(src), str(PRESET_DIR / "_deleted" / src.name))
                where = "presets/_deleted"
            self.fill_presets()
            self.statusBar().showMessage(f"Moved preset '{name}' to {where}")

    def refresh_steps(self, select=None):
        if select is None:
            select = max(0, self.step_list.currentRow())
        self.step_list.blockSignals(True)
        self.step_list.clear()
        for s in self.recipe:
            it = QListWidgetItem(step_text(s))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if s.get("on", True) else Qt.CheckState.Unchecked)
            self.step_list.addItem(it)
        self.step_list.blockSignals(False)
        if self.recipe:
            self.step_list.setCurrentRow(min(select, len(self.recipe) - 1))
        self.step_list.setMinimumHeight(LIST_ROWS * max(self.step_list.sizeHintForRow(0), 18) + 6)
        self.show_step_editor(self.step_list.currentRow())
        self.update_start_rows()   # the Noise number shows when a step uses it
        self.newspaper_tip.setVisible(self.is_newspaper() and not self.tip_hidden)

    def show_step_editor(self, row):
        while self.editor.rowCount():
            self.editor.removeRow(0)
        if row < 0 or row >= len(self.recipe):
            self.editor_title.setText("No step picked")
            self.editor_help.hide()
            return
        s = self.recipe[row]
        label, _f, params = OPS[s["op"]]
        self.editor_title.setText(f"Step {row + 1}: {label}")
        full = DESCRIPTIONS.get(s["op"], "")
        short = SHORT_DESCRIPTIONS.get(s["op"])   # long descriptions: one line here, the rest behind "?"
        self.editor_help.text_shown = f"<b>{label}</b><br>{full}"
        self.editor_help.setVisible(short is not None)
        about = quiet(QLabel(short or full))
        about.setWordWrap(True)
        # A fixed height, so the form layout cannot place the sliders over the text. Measured for the
        # panel's width less the margins around it and room for a scroll bar.
        about.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        about.setFixedHeight(about.heightForWidth(PANEL_W - 64) + 2)
        policy = about.sizePolicy()
        policy.setHeightForWidth(False)   # its height is set; else the section asks for too much
        about.setSizePolicy(policy)
        self.editor.addRow(about)
        if not params:
            self.editor.addRow(QLabel("No settings"))
        widgets = {}

        def changed(k, r=row):
            self.recipe[r]["p"][k] = widgets[k].value()
            self.step_list.blockSignals(True)
            self.step_list.item(r).setText(step_text(self.recipe[r]))
            self.step_list.blockSignals(False)
            self.on_edit()

        for key, plabel, lo, hi, _d, dec in params:
            widgets[key] = SliderRow(lo, hi, s["p"][key], dec, lambda k=key: changed(k))
            self.editor.addRow(plabel, widgets[key])
        if "recipe" in self.panel.sections:
            self.panel.watch(self.panel.sections["recipe"])
        self.make_room()

    def step_toggled(self, item):
        r = self.step_list.row(item)
        self.recipe[r]["on"] = item.checkState() == Qt.CheckState.Checked
        self.on_edit()

    def add_step(self, key):
        r = self.step_list.currentRow() + 1 if self.recipe else 0
        self.recipe.insert(r, make_step(key))
        self.refresh_steps(r)
        self.on_edit()

    def remove_step(self):
        r = self.step_list.currentRow()
        if 0 <= r < len(self.recipe):
            del self.recipe[r]
            self.refresh_steps(max(0, r - 1))
            self.on_edit()

    def copy_step(self):
        r = self.step_list.currentRow()
        if 0 <= r < len(self.recipe):
            self.recipe.insert(r + 1, copy.deepcopy(self.recipe[r]))
            self.refresh_steps(r + 1)
            self.on_edit()

    def move_step(self, d):
        r = self.step_list.currentRow()
        t = r + d
        if 0 <= r < len(self.recipe) and 0 <= t < len(self.recipe):
            self.recipe[r], self.recipe[t] = self.recipe[t], self.recipe[r]
            self.refresh_steps(t)
            self.on_edit()

    # ---------- run ----------
    def reset(self, *_):
        """Start over: a new start image (frame 0) from the Start, Size and Shape settings. The keys
        stay; all computed frames are cleared."""
        if self._loading or not self.keys:
            return
        self.note(over=True)
        self._tick += 1
        self.stop()
        if hasattr(self, "show_guide"):
            self.show_guide.setChecked(False)
        seed = self.seed_combo.currentText()
        w, h = self.w_box.value(), self.h_box.value()
        color = self.color_on.isChecked()
        self.sim = ColorSim(w, h) if color else Sim(w, h)
        self.sim.outside = 0.0 if self.outside_black.isChecked() else 1.0   # before seeding
        photo = None
        if self.photo_path:
            photo = load_rgb(self.photo_path, (w, h)) if color else load_gray(self.photo_path, (w, h))
        shape = self.shape_combo.currentText()
        shape_file = self.shape_combo.currentData()   # a shape from the shapes folder
        try:
            if shape == "Circle":
                self.sim.circle_mask(self.circle_size.value())
            elif shape_file:
                self.sim.mask = load_shape(shape_file, (w, h))
            elif shape == "Mask image" and self.mask_path:
                self.sim.mask = load_shape(self.mask_path, (w, h))
        except Exception as ex:
            self.sim.mask = None
            self.statusBar().showMessage(f"Can't use the shape: {ex}")
        if seed == "Color dot":
            self.sim.seed_dot(self.dot_box.value(), color=True, positions=self.dot_positions())
        elif seed == "Single dot":
            dot = self.dot_positions()[0]
            if color:
                self.sim.seed_dot(self.dot_box.value(), positions=[dot])
            else:
                self.sim.seed_dot(self.dot_box.value(), pos=dot)
        elif seed == "Photo" and photo is not None:
            self.sim.seed_image(photo)
        elif seed == "Color noise":
            self.sim.seed_noise(self.rand_box.value(), color=True)
        else:
            self.sim.seed_noise(self.rand_box.value())
        self.sim.seed_random(self.rand_box.value())   # Add noise steps: the same on every rerun
        self._note = ""
        self.cache.clear()
        self.cache.plan(self.end, w * h * (3 if color else 1))
        self.sim_frame, self.live_ok = 0, True
        self.cache.put_state(0, self.sim.snapshot())
        if self.timeline_on:
            self._fill()
            self._shown_key = None
            self.set_frame(0)
        else:
            self.frame = 0
            self.live_ok = False   # the free run moves the sim on; the timeline restores frame 0 when needed
            self.use_key(self.free_key)
            self.show_image()
            self.update_markers()
            self.free_status()

    def stop(self):
        """Stop running and any computing toward a frame."""
        self.target = None
        if self.playing:
            self.run_btn.setChecked(False)
        self.timer.stop()

    def toggle_run(self, on):
        self.show_guide.setChecked(False)
        if on and self.timeline_on and self.frame >= self.end:
            self.go_to(0)   # at the End frame: play again from the start (v3.4)
        self.playing = on
        self.target = None
        for b in (self.run_btn, self.bar.run_btn):
            b.setText("Pause" if on else "Run")
        if on:
            self.timer.setInterval(0)
            self.timer.start()
        else:
            self.timer.stop()
            self.settle()
        self.update_markers()

    def step_once(self):
        """One frame on (computed if it isn't yet)."""
        if self.playing:
            return
        if not self.timeline_on:
            self.free_advance()
            return
        if self.frame >= self.end:
            self.statusBar().showMessage(f"At the End frame ({self.end}). Raise End to go further.")
            return
        self.go_to(self.frame + 1)

    def free_advance(self):
        """Timeline off: the sim goes one frame on with the current settings, as before v3.0."""
        key = self.free_key
        self.use_key(key)
        self._tick += 1
        t = time.perf_counter()
        self.sim.step(key["steps_per_frame"])
        self._ms = (time.perf_counter() - t) * 1000 / key["steps_per_frame"]
        self.frame += 1
        self.show_image()
        self.update_markers()
        self.free_status()

    def free_status(self):
        ms = f"   {self._ms:.0f} ms per step" if self._ms else ""
        self.statusBar().showMessage(f"Step {self.sim.steps}{ms}   {self.sim.width} x {self.sim.height}"
                                     f"   (timeline off){self._note}")

    def work(self):
        """The timer: one frame on, while running or computing up to a frame."""
        if not self.timeline_on:
            if self.playing or (self.target is not None and self.frame < self.target):
                before = self.sim.steps
                self.free_advance()
                if self.playing and self.is_newspaper() and self.sim.steps // NEWSPAPER_STEPS > before // NEWSPAPER_STEPS:
                    self.run_btn.setChecked(False)
                    self.statusBar().showMessage(f"The newspaper look is ready, {self.sim.steps} steps.")
            else:
                self.target = None
                self.timer.stop()
            return
        goal = self.end if self.playing else self.target
        if goal is None or self.frame >= goal:
            self.target = None
            self.timer.stop()
            if self.playing:
                self.run_btn.setChecked(False)   # stops at the End frame
            else:
                self.settle()
            return
        nxt = self.frame + 1
        if nxt <= self.cache.last:   # already computed: play it at movie speed
            self.timer.setInterval(round(1000 / PLAY_FPS) if self.playing else 0)
        else:
            self.timer.setInterval(0)
            t = time.perf_counter()
            self.bring_live(nxt)
            self._ms = (time.perf_counter() - t) * 1000 / self.keys[self.key_frame(nxt - 1)]["steps_per_frame"]
        self.set_frame(nxt)

    def show_image(self, a=None):
        w, h = self.sim.width, self.sim.height
        if self.show_guide.isChecked() and self.photo_path:
            g = self.guide_for(self.guide_params())
            a = np.ascontiguousarray((g * 255 + 0.5).astype(np.uint8))
        elif a is None:
            if self.timeline_on and self.frame <= self.cache.last:
                a = self.cache.get_shown(self.frame, w, h)
            else:
                a = np.ascontiguousarray(self.sim.to_uint8())
            m = self.sim.mask
            if (m is not None and self.sim.outside == 1.0 and self.frame == 0
                    and self.seed_combo.currentText() in ("Single dot", "Color dot")):
                # Placing dots in a shape with white outside: shade the outside on screen only,
                # so the shape shows. Saved images are not changed, and it goes once it runs.
                a = np.ascontiguousarray(np.where((m if a.ndim == 2 else m[..., None]) > 0, a, np.uint8(215)))
        self.view.set_image(self.to_qimage(a))

    @staticmethod
    def to_qimage(a):
        h, w = a.shape[:2]
        if a.ndim == 3:
            return QImage(a.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        return QImage(a.data, w, h, w, QImage.Format.Format_Grayscale8).copy()

    # ---------- timeline ----------
    def _timeline_bar(self):
        self.bar = bar = TimelineBar()
        bar.end_box.setValue(self.end)
        bar.frame_box.setRange(0, self.end)
        bar.run_btn.clicked.connect(self.run_btn.toggle)
        bar.first_btn.clicked.connect(lambda: self.go_to(0))
        bar.last_btn.clicked.connect(lambda: self.go_to(self.end))
        bar.prev_btn.clicked.connect(lambda: self.go_to(max([k for k in self.keys if k < self.frame], default=0)))
        bar.next_btn.clicked.connect(lambda: self.go_to(min([k for k in self.keys if self.frame < k <= self.end],
                                                            default=self.frame)))
        bar.frame_box.valueChanged.connect(self.go_to)
        bar.end_box.valueChanged.connect(self.set_end)
        bar.delete_btn.clicked.connect(lambda: self.delete_key())
        bar.render_btn.clicked.connect(self.render_frames)
        bar.on_box.toggled.connect(self.set_timeline)
        r = bar.ruler
        r.scrubbed.connect(self.scrub)
        r.released.connect(self.settle)
        r.key_moved.connect(self.move_key)
        r.delete_pressed.connect(lambda: self.delete_key())
        r.key_menu.connect(self.key_menu)
        return bar

    def set_timeline(self, on):
        """The Timeline checkbox. Off: keep watching from this frame, as before v3.0; the movie's
        keys wait. On: back to the movie, or a new movie starting with the current settings."""
        if on == self.timeline_on:
            return
        self.stop()
        if not on:
            self.note()
            self.bring_live(self.frame)
            self.tl_frame = self.frame
            self.free_key = self.capture_key()
            self.live_ok = False   # the free run moves the sim on; the timeline restores from snapshots
            self.timeline_on = False
            self.update_blend_box()
            self.free_status()
        else:
            current = self.capture_key()
            choice = "new"
            if len(self.keys) > 1 or self.tl_frame > 0:
                choice = self.ask_timeline_on()
                if choice is None:
                    self.show_timeline_switch()
                    return
            self.note()
            self.timeline_on = True
            self.live_ok = False
            self._shown_key = None
            if choice == "key":   # the settings tried with the timeline off, as a key where it was left
                f = min(self.tl_frame, self.end)
                current["blend_scale"] = self.keys[f].get("blend_scale", False) if f in self.keys else True
                old = dict(self.keys)
                self.keys[f] = current
                self.invalidate(self.changed_from(old, f))
                self.go_to(f)
                self.statusBar().showMessage(f"Timeline on: your settings are now the key at frame {f}.")
            elif choice == "new":
                if self.keys != {0: current}:
                    self.keys = {0: current}
                    self.invalidate(0)
                self.go_to(0)
                self.statusBar().showMessage("Timeline on: the current settings are the key at frame 0. "
                                             "Press Run to make the movie.")
            else:
                self.go_to(min(self.tl_frame, self.end))
        self.show_timeline_switch()
        self.settings.setValue("timeline_on", self.timeline_on)
        self.update_markers()

    def show_timeline_switch(self):
        """The Timeline checkbox, its menu entry and Export animation follow self.timeline_on."""
        self.bar.set_on(self.timeline_on)
        self.timeline_act.setChecked(self.timeline_on)
        self.export_act.setEnabled(self.timeline_on)
        self.newspaper_tip.setVisible(self.is_newspaper() and not self.tip_hidden)

    def ask_timeline_on(self):
        """'back', 'key' (the current settings as a key where the timeline was left), 'new' or None (cancel)."""
        n = len(self.keys)
        f = min(self.tl_frame, self.end)
        keys = f"{n} key{'s' if n > 1 else ''}"
        box = QMessageBox(self)
        box.setWindowTitle("Timeline on")
        box.setText(f"Your movie has {keys}. Go back to it as it was, go back with the settings you have "
                    f"now as a key at frame {f}, or start a new movie with them?")
        box.setInformativeText(f"Back to my movie: changes made with the timeline off are dropped.\n"
                               f"Add as key: the movie, with your recipe, guide and finish from frame {f} on.\n"
                               f"New movie: one key at frame 0; the {keys} go.")
        back = box.addButton("Back to my movie", QMessageBox.ButtonRole.AcceptRole)
        add = box.addButton(f"Add as key at frame {f}", QMessageBox.ButtonRole.AcceptRole)
        new = box.addButton("New movie", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(add)
        box.exec()
        return {back: "back", add: "key", new: "new"}.get(box.clickedButton())

    def key_frame(self, f):
        """The frame of the key in effect at frame f."""
        return max(k for k in self.keys if k <= f)

    def steps_at(self, f):
        """Steps from the start image to frame f."""
        n = 0
        for i in range(f):
            n += self.keys[self.key_frame(i)]["steps_per_frame"]
        return n

    def capture_key(self):
        """The Recipe, Guide and Finish settings as they are now."""
        return {"recipe_name": self.recipe_name, "recipe": copy.deepcopy(self.recipe),
                "steps_per_frame": self.per_frame.value(), "step_size": self.step_size.value(),
                "radius_scale": self.scale_value(), "blend_scale": self.r_blend.isChecked(),
                "tileable": self.tile.isChecked(), "guide": self.guide_params(),
                "finish": self.finish_params()}

    def scale_value(self):
        """The Radius scale box's value, unrounded when it is the value the app put there (a blend
        between keys shows 1.93 for 1.9332...), so a key made mid-blend keeps the blend exactly."""
        v = self.r_scale.value()
        e = self._exact_scale
        if e is not None and abs(v - round(e, 2)) < 1e-9:
            return e
        return v

    def set_scale_box(self, v):
        """Show a scale without making a key."""
        self._exact_scale = v
        if abs(self.r_scale.value() - round(v, 2)) > 1e-9:
            was = self._applying
            self._applying = True
            try:
                self.r_scale.setValue(v)
            finally:
                self._applying = was

    def update_blend_box(self):
        """Blend from previous key: changeable on a key (not frame 0) with the timeline on. On a key it
        shows that key; between keys, whether the stretch ahead blends."""
        f = self.frame
        on_key = self.timeline_on and f in self.keys and f != 0
        self.r_blend.setEnabled(on_key)
        self.r_blend.setVisible(self.timeline_on)
        if not self.timeline_on:
            return
        if f in self.keys:
            k = f
        else:
            k = min([k for k in self.keys if k > f], default=None)
        was = self._applying
        self._applying = True
        try:
            self.r_blend.setChecked(k is not None and k != 0 and self.keys[k].get("blend_scale", False))
        finally:
            self._applying = was

    def scales(self, keys):
        return [key_scale(keys, f) for f in range(self.end + 1)]

    def changed_from(self, old_keys, k):
        """The first frame that changes when the keys go from old_keys to self.keys with a change at
        frame k: k itself, or earlier when a blend into a changed key changes the scale before it."""
        a, b = self.scales(old_keys), self.scales(self.keys)
        for f in range(min(k, len(a))):
            if abs(a[f] - b[f]) > 1e-9:
                return f   # the scale at f carries f to f + 1: frame f's snapshot is still right
        return k

    def show_key(self, key):
        """Set the Recipe, Guide and Finish controls from a key (no new key is made)."""
        self._applying = True
        try:
            self.recipe[:] = copy.deepcopy(key["recipe"])
            self.recipe_name = key["recipe_name"]
            i = max(self.preset_combo.findText(self.recipe_name),
                    self.preset_combo.findText("My: " + self.recipe_name), 0)
            self.preset_combo.setCurrentIndex(i)
            self.refresh_steps()
            self.per_frame.setValue(key["steps_per_frame"])
            self.step_size.setValue(key["step_size"])
            self.r_scale.setValue(key.get("radius_scale", 1.0))
            self._exact_scale = key.get("radius_scale", 1.0)
            self.tile.setChecked(key["tileable"])
            g = key["guide"]
            self.channel_combo.setCurrentText(g["channel"])
            for k, row in (("black", self.g_black), ("white", self.g_white),
                           ("gamma", self.g_gamma), ("blur", self.g_blur)):
                row.box.setValue(g[k])
            self.g_invert.setChecked(g["invert"])
            self.set_finish(key["finish"])
        finally:
            self._applying = False

    def sync_controls(self):
        """The controls show the key in effect at the current frame."""
        if not self.timeline_on:
            return
        key = self.keys[self.key_frame(self.frame)]
        if self._shown_key is not key:
            self.show_key(key)
            self._shown_key = key
        self.set_scale_box(key_scale(self.keys, self.frame))
        self.update_blend_box()

    def use_key(self, key, f=None):
        """Give the running sim a key's settings; with frame f, the Radius scale at f (blends)."""
        sim = self.sim
        sim.recipe = key["recipe"]
        sim.step_size = key["step_size"]
        sim.radius_scale = key.get("radius_scale", 1.0) if f is None else key_scale(self.keys, f)
        sim.tileable = key["tileable"]
        g = self.guide_for(key["guide"])
        if sim.guide is not g:
            sim.guide = g
        sim.finish = finish_for(key["finish"])

    def _fill(self):
        """Keep the shown image of the sim's frame if it is the next one the cache needs."""
        if self.sim_frame == len(self.cache.shown):
            self.use_key(self.keys[self.key_frame(self.sim_frame)])
            self.cache.add_shown(np.ascontiguousarray(self.sim.to_uint8()))

    def advance(self):
        """The running sim goes one frame on, with the key in effect."""
        key = self.keys[self.key_frame(self.sim_frame)]
        self.use_key(key, self.sim_frame)
        self._tick += 1
        self.sim.step(key["steps_per_frame"])
        self.sim_frame += 1
        if self.cache.want_state(self.sim_frame):
            self.cache.put_state(self.sim_frame, self.sim.snapshot())
        self._fill()

    def bring_live(self, f):
        """Put the running sim at frame f: on from where it is, or from the nearest snapshot."""
        s0 = self.cache.best_state(f)
        if not (self.live_ok and s0 <= self.sim_frame <= f):
            self._tick += 1
            self.sim.restore(self.cache.states[s0])
            self.sim_frame, self.live_ok = s0, True
        self._fill()
        while self.sim_frame < f:
            self.advance()
        self.use_key(self.keys[self.key_frame(f)], f)   # its finish, for showing and saving

    def invalidate(self, k):
        """Frames from k on are no longer right (a key at k changed)."""
        self.cache.cut(k)
        if self.sim_frame > k:
            self.live_ok = False

    def set_frame(self, f):
        """Show frame f (already computed)."""
        self.frame = f
        self.sync_controls()
        self.show_image()
        self.update_timeline()
        self.update_markers()
        ms = f"   {self._ms:.0f} ms per step" if self._ms else ""
        self.statusBar().showMessage(f"Frame {f} of {self.end}   step {self.steps_at(f)}{ms}   "
                                     f"{self.sim.width} x {self.sim.height}{self._note}")

    def go_to(self, f):
        """Make f the current frame. Frames not computed yet are computed on the way, shown as they come."""
        if not self.timeline_on:   # free run: frame 0 starts over; later frames are run up to
            f = int(f)
            if f < self.frame or f <= 0:
                self.reset()
            if f > self.frame:
                self.target = f
                self.timer.setInterval(0)
                self.timer.start()
            return
        f = max(0, min(self.end, int(f)))
        if self.cache.last < 0:   # nothing computed yet (frame 0's key changed while off)
            self.bring_live(0)
        if self.playing and f > self.cache.last:
            self.stop()
        if f <= self.cache.last:
            if not self.playing:
                self.target = None
                self.timer.stop()
            self.set_frame(f)
        else:
            if self.frame > self.cache.last:
                self.set_frame(self.cache.last)
            self.target = f
            self.timer.setInterval(0)
            self.timer.start()

    def scrub(self, f):
        """The playhead was clicked or dragged on the ruler."""
        self.go_to(f)
        if not self.bar.ruler.drag:
            self.settle()

    def settle(self):
        """Stopped: show the current frame at full size (big pictures keep smaller copies of frames)."""
        if self.sim is None or not self.timeline_on or self.frame > self.cache.last:
            return
        if not self.cache.full_size(self.frame, self.sim.width, self.sim.height):
            self.bring_live(self.frame)
            self.show_image(np.ascontiguousarray(self.sim.to_uint8()))

    def set_end(self, n):
        self.note()
        self.end = n
        self.bar.frame_box.setRange(0, n)
        self.cache.plan(n, self.sim.width * self.sim.height * (3 if isinstance(self.sim, ColorSim) else 1))
        if self.frame > n:
            self.stop()
            self.go_to(n)
        self.update_timeline()

    def on_edit(self, *_):
        """A Recipe, Guide or Finish control changed: a key at the current frame (or the key there
        is updated). Frames after it are cleared, to be computed again with the change."""
        if self._applying or self._loading or self.sim is None:
            return
        self.note()
        if not self.timeline_on:   # free run: the change applies from the next step, no key
            self.free_key = self.capture_key()
            if not self.playing:
                self.use_key(self.free_key)
                self.show_image()
            return
        f = self.frame
        key = self.capture_key()
        if f not in self.keys:
            key["blend_scale"] = True   # new keys blend from the key before
        old = dict(self.keys)
        self.keys[f] = key
        self._shown_key = key
        self.invalidate(self.changed_from(old, f))
        self.update_blend_box()
        if not self.playing:
            self.target = None
            self.timer.stop()
            self.bring_live(f)
            self.show_image()
        self.update_timeline()

    def keyPressEvent(self, e):
        """Return or Enter (not while typing in a box): a key at the current frame."""
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not isinstance(
                QApplication.focusWidget(), (QAbstractSpinBox, QLineEdit, QComboBox)):
            self.add_key_here()
            return
        super().keyPressEvent(e)

    def add_key_here(self):
        """A key at the current frame, a copy of the key before it (with the Radius scale at this
        frame, so a blend carries on unchanged). Nothing changes until it is edited."""
        if not self.timeline_on:
            self.statusBar().showMessage("Keys are made with the Timeline on.")
            return
        f = self.frame
        if f in self.keys:
            self.statusBar().showMessage(f"There is already a key at frame {f}.")
            return
        self.note("Add Key")
        p = self.key_frame(f)
        key = copy.deepcopy(self.keys[p])
        key["radius_scale"] = key_scale(self.keys, f)
        key["blend_scale"] = True
        old = dict(self.keys)
        self.keys[f] = key
        self._shown_key = key
        k = self.changed_from(old, self.end + 1)
        if k <= self.end:   # only if a scale changed (it shouldn't)
            self.invalidate(k)
            if not self.playing:
                self.bring_live(f)
        self.update_blend_box()
        self.update_timeline()
        self.statusBar().showMessage(f"Key at frame {f}, a copy of the key at frame {p}.")

    def delete_key(self, f=None):
        f = self.frame if f is None else f
        if f == 0:
            self.statusBar().showMessage("The key at frame 0 holds the starting settings, so it can't be deleted.")
            return
        if f not in self.keys:
            self.statusBar().showMessage(f"No key at frame {f}. Click a key (a diamond) to go to it, then Delete key.")
            return
        self.stop()
        self.note()
        old = dict(self.keys)
        del self.keys[f]
        self.invalidate(self.changed_from(old, f))
        self.go_to(self.frame)
        self.statusBar().showMessage(f"Deleted the key at frame {f}.")

    def move_key(self, a, b):
        if a == 0 or b in self.keys or a not in self.keys:
            return
        self.stop()
        self.note()
        old = dict(self.keys)
        self.keys[b] = self.keys.pop(a)
        self.invalidate(self.changed_from(old, min(a, b)))
        self.go_to(b)

    def key_menu(self, f, pos):
        m = QMenu(self)
        m.addAction(f"Go to frame {f}", lambda: self.go_to(f))
        if f:
            m.addAction(f"Delete the key at frame {f}", lambda: self.delete_key(f))
        m.exec(pos)

    def update_timeline(self):
        if not hasattr(self, "bar"):
            return
        tips, blends, prev = {}, set(), None
        for k in sorted(self.keys):
            v = self.keys[k]
            s = v.get("radius_scale", 1.0)
            glide = (prev is not None and v.get("blend_scale", False)
                     and abs(s - self.keys[prev].get("radius_scale", 1.0)) > 1e-9)
            if glide:
                blends.add(k)
            tips[k] = f"{v['recipe_name']}, radius scale {s:.2f}" + (", blended from the key before" if glide else "")
            prev = k
        self.bar.ruler.set_state(self.end, self.frame, self.cache.last, tips, blends)
        self.bar.frame_box.blockSignals(True)
        self.bar.frame_box.setValue(self.frame)
        self.bar.frame_box.blockSignals(False)
        n = len(self.keys)
        self.bar.info.setText(f"{n} key{'s' if n > 1 else ''}   computed 0 to {self.cache.last}")

    def render_frames(self):
        """Compute frames 0 to End and save each one in a new folder, with settings.json."""
        self.stop()
        folder = self.save_folder()
        stem = file_stem(self.keys[0]["recipe_name"]) + "_frames"
        n = 1
        while (folder / f"{stem}_{n:03d}").exists():
            n += 1
        start = self.save_start(folder, f"{stem}_{n:03d}")
        p, _ = QFileDialog.getSaveFileName(self, "Export animation frames into a new folder", str(folder / start))
        if not p:
            return
        out = Path(p)
        if out.exists():
            QMessageBox.information(self, "Export animation", f"{out.name} already exists. Choose a new name, "
                                    "so no frames are replaced.")
            return
        out.mkdir(parents=True)
        self.remember_save(out.parent, out.name)
        name = out.name   # each frame is the folder's name and the frame number: my_movie_03_00012.png
        bits16 = self.bits16.isChecked()
        dlg = QProgressDialog(f"Exporting frames 0 to {self.end} into {out.name}", "Stop", 0, self.end + 1, self)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        done = 0
        for f in range(self.end + 1):
            if dlg.wasCanceled():
                break
            self.bring_live(f)
            self.sim.save(out / f"{name}_{f:05d}.png", bits16)
            done = f + 1
            self.frame = f
            self.show_image()
            self.update_timeline()
            dlg.setValue(done)
            QApplication.processEvents()
        dlg.close()
        last = max(0, done - 1)
        self.set_frame(last)
        self.write_settings(out / "settings.json", f"{name}_{last:05d}.png", frame=last)
        stopped = "" if done == self.end + 1 else " (stopped early)"
        self.statusBar().showMessage(f"Saved {done} frames{stopped}, {name}_00000.png to {name}_{last:05d}.png, "
                                     f"and settings.json in {out}")

    # ---------- undo ----------
    # note() is called just before anything changes. When things have been quiet for a moment (so a
    # slider drag is one change), commit() compares the settings with the last ones and adds an entry.
    def doc_state(self):
        """Every setting Undo can put back."""
        return {"timeline_on": self.timeline_on, "start": self.start_settings(), "shape": self.shape_settings(),
                "end": self.end, "keys": copy.deepcopy(self.keys), "free_key": copy.deepcopy(self.free_key),
                "tl_frame": self.tl_frame}

    def note(self, name=None, over=False):
        """Something is about to change. over: the picture starts over, so it would be lost."""
        if self._now is None or self._restoring:
            return
        if self._before is None:
            self._before = {"name": name, "frame": self.frame, "picture": self.keep_picture(), "over": False}
            self.undo_act.setEnabled(True)
        self._before["over"] |= over
        self._commit_timer.start()

    def keep_picture(self):
        """The picture as it is now (timeline off only), or None if it is too big to keep."""
        if self.timeline_on or self.sim is None:
            return None
        if self._picture is None or self._picture["tick"] != self._tick:
            self._picture = None
            size = self.sim.width * self.sim.height * 4 * (3 if isinstance(self.sim, ColorSim) else 1)
            if size > PICTURE_BUDGET:
                return None
            self._picture = {"tick": self._tick, "snap": self.sim.snapshot(), "frame": self.frame,
                             "steps": self.sim.steps, "bytes": size}
        return self._picture

    def commit_when_idle(self):
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:   # still dragging
            self._commit_timer.start()
        else:
            self.commit()

    def commit(self):
        """The change is finished: add it to the Undo list, if anything is different."""
        self._commit_timer.stop()
        before, self._before = self._before, None
        if before is None:
            return
        now = self.doc_state()
        pic = before["picture"]
        if now != self._now:
            name = before["name"] or describe(self._now, now) or "Change"
        elif before["over"] and pic and pic["steps"]:
            name = before["name"] or "Reset"   # the same settings, but the picture started over
        else:
            name = None
        if name:
            self.history.add({"name": name, "state": self._now, "frame": before["frame"], "picture": pic})
        self._now = now
        self.update_undo_menu()

    def update_undo_menu(self):
        for act, word, todo in ((self.undo_act, "Undo", self.history.undo), (self.redo_act, "Redo", self.history.redo)):
            act.setText(f"{word} {todo[-1]['name']}" if todo else word)
            act.setEnabled(bool(todo))

    def undo(self):
        box = QApplication.focusWidget()   # for a number box, the box itself, not the text field in it
        if typing_in(box):
            (box if isinstance(box, QLineEdit) else box.findChild(QLineEdit)).undo()   # only the typing
            return
        self.commit()
        self.travel(self.history.undo, self.history.redo, "Undid")

    def redo(self):
        self.commit()
        self.travel(self.history.redo, self.history.undo, "Redid")

    def travel(self, source, other, word):
        """Undo or Redo: go to the last entry of source; how things are now goes on the other list."""
        if not source:
            self.statusBar().showMessage("Nothing to undo." if word == "Undid" else "Nothing to redo.")
            return
        self.stop()
        e = source.pop()
        other.append({"name": e["name"], "state": self._now, "frame": self.frame, "picture": self.keep_picture()})
        had_picture = e["picture"] is not None
        notes = self.restore_state(e)
        self._now = self.doc_state()
        self.history.trim()
        self.update_undo_menu()
        msg = f"{word}: {e['name']}."
        if not self.timeline_on:
            msg += f" Step {self.sim.steps}."
            if not had_picture:
                msg += " The settings are back; the picture itself was too big to keep."
        self.statusBar().showMessage(" ".join([msg] + [n[:1].upper() + n[1:] + "." for n in notes]))

    def restore_state(self, e):
        """Put back an entry's settings, frame and picture. Returns notes about anything not found."""
        st, now, notes = e["state"], self._now, []
        self._restoring = True
        try:
            over = st["start"] != now["start"] or st["shape"] != now["shape"]
            if over:
                self._loading = True
                try:
                    self.load_start(st["start"], notes)
                    self.load_shape(st["shape"], notes)
                finally:
                    self._loading = False
            old, self.keys = self.keys, copy.deepcopy(st["keys"])
            self.free_key = copy.deepcopy(st["free_key"])
            self.tl_frame = st["tl_frame"]
            if st["end"] != self.end:
                self.end = st["end"]
                self.bar.end_box.blockSignals(True)
                self.bar.end_box.setValue(self.end)
                self.bar.end_box.blockSignals(False)
                self.bar.frame_box.setRange(0, self.end)
                self.cache.plan(self.end, self.sim.width * self.sim.height * (3 if isinstance(self.sim, ColorSim) else 1))
            if st["timeline_on"] != self.timeline_on:
                self.timeline_on = st["timeline_on"]
                self.show_timeline_switch()
                self.settings.setValue("timeline_on", self.timeline_on)
                self.update_blend_box()
            self.live_ok = False
            if over:
                self.update_start_rows()
                self.update_shape_rows()
                self.reset()
            else:
                changed = [f for f in set(old) | set(self.keys) if old.get(f) != self.keys.get(f)]
                if changed:
                    self.invalidate(self.changed_from(old, min(changed)))
            self._note = ""
            if self.timeline_on:   # its frames are computed again where needed, shown as they come
                self._shown_key = None
                self.go_to(min(e["frame"], self.end))
                self.update_timeline()
            else:
                self.show_key(self.free_key)
                pic = e["picture"]
                if pic:
                    self.sim.restore(pic["snap"])
                    self.frame = pic["frame"]
                    self._tick += 1
                    pic["tick"] = self._tick
                    self._picture = pic
                self.use_key(self.free_key)
                self.show_image()
                self.update_markers()
                self.free_status()
        finally:
            self._restoring = False
        self.make_room()
        return notes

    def copy_image(self):
        """The picture at full size on the clipboard, as Save image would save it (8-bit)."""
        if self.timeline_on:
            self.bring_live(self.frame)
        QApplication.clipboard().setImage(self.to_qimage(np.ascontiguousarray(self.sim.to_uint8())))
        self.statusBar().showMessage(f"Copied the picture, {self.sim.width} x {self.sim.height} pixels.")

    # ---------- files ----------
    def choose_photo(self, start=""):
        """Ask for a photo. None if Cancel was pressed or the file can't be read."""
        p, _ = QFileDialog.getOpenFileName(self, "Choose a photo", start,
                                           "Images (*.png *.jpg *.jpeg *.heic *.heif *.tif *.tiff *.bmp)")
        if not p:
            return None
        try:
            open_image(p).load()
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Choose a photo", f"Could not read {Path(p).name}:\n{e}")
            return None
        return p

    def load_photo(self):
        p = self.choose_photo()
        if p:
            self.open_photo(p)

    def open_photo(self, p):
        if not Path(p).exists():
            self.statusBar().showMessage(f"Not found: {p}")
            return
        self.set_boxes(*self.capped(*self.set_photo(p)))
        self.reset()

    def set_photo(self, p):
        """Use p as the photo (label and recent list); returns its pixel size."""
        self.photo_path = p
        w, h = self.photo_size = open_image(p).size
        self.show_photo()
        recent = [x for x in self.settings.value("recent_photos", [], list) if x != p]
        self.settings.setValue("recent_photos", ([p] + recent)[:15])
        return w, h

    def fill_recent(self, menu):
        """The Recent menu, filled each time it opens."""
        for x in self.settings.value("recent_photos", [], list):
            menu.addAction(Path(x).name, lambda p=x: self.open_photo(p)).setToolTip(x)
        if menu.isEmpty():
            menu.addAction("No photos yet").setEnabled(False)

    def clear_photo(self):
        """Keeps the current size."""
        self.photo_path = None
        self.show_photo()
        self.reset()

    def load_mask(self):
        start = str(SHAPES_DIR if SHAPES_DIR.is_dir() and any(SHAPES_DIR.iterdir()) else BUILT_IN_SHAPES)
        p, _ = QFileDialog.getOpenFileName(self, "Load mask", start,
                                           "Shapes and images (*.svg *.png *.jpg *.jpeg *.tif *.tiff *.bmp)")
        if not p:
            return
        self.shape_combo.refresh()
        i = self.shape_combo.findData(str(Path(p)))
        if i >= 0:   # a file from a shapes folder: pick it in the menu
            self.shape_combo.setCurrentIndex(i)
            return
        self.mask_path = p
        self.set_mask_label(p)
        if self.shape_combo.currentText() == "Mask image":
            self.reset()
        else:
            self.shape_combo.setCurrentText("Mask image")

    def set_mask_label(self, path):
        """One line beside Load mask: the file name (cut short in the middle if long), or a hint."""
        if not path:
            self.mask_label.setText("White grows, or the filled part of an SVG")
            self.mask_label.setToolTip("")
            return
        fm = self.mask_label.fontMetrics()
        self.mask_label.setText(fm.elidedText(Path(path).name, Qt.TextElideMode.ElideMiddle, 260))
        self.mask_label.setToolTip(str(path))

    # ---------- saving and loading settings ----------
    def save_folder(self):
        """The folder of the last saved image (remembered between runs)."""
        d = Path(self.settings.value("last_save_dir", str(SAVE_DIR)))
        return d if d.is_dir() else (SAVE_DIR if SAVE_DIR.is_dir() else Path.home())

    def save_start(self, folder, first):
        """The name a Save dialog offers: one past the last name saved (my_file_01, then my_file_02),
        or `first`, from the recipe, until something has been saved."""
        last = self.settings.value("last_save_name", "", str)
        return bump_name(folder, last) if last else first

    def remember_save(self, folder, name):
        """Keep the folder and the name as saved (no .png or .json) for the next Save dialog."""
        self.settings.setValue("last_save_dir", str(folder))
        self.settings.setValue("last_save_name", name)

    def save_one(self):
        folder = self.save_folder()
        start = self.save_start(folder, Path(next_name(folder, file_stem(self.recipe_name))).stem) + ".png"
        p, _ = QFileDialog.getSaveFileName(self, "Save image", str(folder / start), "PNG (*.png)")
        if not p:
            return
        p = Path(p)
        if p.suffix.lower() != ".png":
            p = p.with_name(p.name + ".png")
        if self.timeline_on:
            self.bring_live(self.frame)
        self.sim.save(p, self.bits16.isChecked())
        self.write_settings(p.with_suffix(".json"), p.name)
        self.remember_save(p.parent, p.stem)
        self.statusBar().showMessage(f"Saved {p.name} and its settings {p.with_suffix('.json').name} in {p.parent}")

    def save_settings_only(self):
        """Save settings...: the .json alone."""
        folder = self.save_folder()
        start = self.save_start(folder, Path(next_name(folder, file_stem(self.recipe_name))).stem) + ".json"
        p, _ = QFileDialog.getSaveFileName(self, "Save settings", str(folder / start), "Settings (*.json)")
        if not p:
            return
        p = Path(p)
        if p.suffix.lower() != ".json":
            p = p.with_name(p.name + ".json")
        Path(p).write_text(json.dumps(self.collect_settings(), indent=1))
        self.remember_save(p.parent, p.stem)
        self.statusBar().showMessage(f"Saved the settings {p.name} in {p.parent}")

    def start_settings(self):
        return {"from": self.seed_combo.currentText(), "color": self.color_on.isChecked(),
                "width": self.w_box.value(), "height": self.h_box.value(),
                "noise_number": self.rand_box.value(),
                "dot_radius": self.dot_box.value(), "photo": self.photo_path,
                "dots": [[bx.value(), by.value()] for _l, _r, (bx, by) in self.dot_rows]}

    def shape_settings(self):
        return {"shape": self.shape_combo.currentText(), "circle_size": self.circle_size.value(),
                "shape_file": self.shape_combo.currentData(),
                "outside_black": self.outside_black.isChecked(),
                "mask": self.mask_path}

    def collect_settings(self, frame=None):
        """Every control, as saved beside images and in frames folders. The recipe, guide and finish
        at the top are the ones in effect at the frame; "timeline" holds every key."""
        frame = self.frame if frame is None else frame
        d = {
            "app": f"Blur Sharpen {VERSION}",
            "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
            "frame": frame,
            "steps": self.steps_at(frame) if self.timeline_on else self.sim.steps,
            "width": self.sim.width,
            "height": self.sim.height,
            "recipe_name": self.recipe_name,
            "recipe": copy.deepcopy(self.recipe),
            "steps_per_frame": self.per_frame.value(),
            "step_size": self.step_size.value(),
            "radius_scale": self.scale_value(),
            "tileable": self.tile.isChecked(),
            "start": self.start_settings(),
            "guide": {"channel": self.channel_combo.currentText(), "black": self.g_black.value(),
                      "white": self.g_white.value(), "gamma": self.g_gamma.value(),
                      "blur": self.g_blur.value(), "invert": self.g_invert.isChecked()},
            "finish": self.finish_params(),
            "shape": self.shape_settings(),
            "bits16": self.bits16.isChecked(),
            "timeline": {"end": self.end,
                         "keys": [dict(frame=k, **copy.deepcopy(self.keys[k])) for k in sorted(self.keys)]},
        }
        if not self.timeline_on:   # a free run is not a movie: loads like a file from before v3.0
            del d["timeline"]
            d["frame"] = self.sim.steps // max(1, self.per_frame.value())
        return d

    def write_settings(self, path, image_name, frame=None):
        d = self.collect_settings(frame)
        d["image"] = image_name
        Path(path).write_text(json.dumps(d, indent=1))

    def load_settings(self):
        p, _ = QFileDialog.getOpenFileName(self, "Load settings", str(self.save_folder()),
                                           "Settings or saved images (*.json *.png)")
        if not p:
            return
        p = Path(p)
        frame = None
        if p.suffix.lower() == ".png":   # the .json beside an image, or a frames folder's settings.json
            m = re.fullmatch(r".*_(\d+)", p.stem)   # my_movie_03_00012 (v3.5), frame_00012 before
            q = next((q for q in (p.with_suffix(".json"), p.parent / "settings.json") if q.exists()), None)
            if q is None:
                QMessageBox.information(self, "Load settings", "No settings file was found beside that image.")
                return
            if m and q.name == "settings.json":   # a rendered frame: go to that frame
                frame = int(m.group(1))
            p = q
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Load settings", f"Could not read {p.name}:\n{e}")
            return
        if frame is not None:
            d["frame"] = frame
        if self.timeline_on and (len(self.keys) > 1 or self.frame > 0):
            choice = self.ask_load_mode(p.name)
            if choice is None:
                return
            if choice == "key":
                self.add_key_from(d, p)
                return
        points = self.offer_own_photo(d)
        self.apply_settings(d, p, points and "Black point and White point are set from your photo")

    def offer_own_photo(self, d):
        """The file's photo isn't on this Mac (settings from someone else, or a photo that moved): offer
        to use another, at the file's longer side and in its own shape, with the guide's black and white
        points set from its tones. Without one, the pattern starts from noise and the status bar says the
        photo was not found. Returns the points it set, or None."""
        st = d.get("start") or {}
        photo = st.get("photo")
        if not photo or Path(photo).exists() or not self.ask_own_photo(Path(photo).name):
            return None
        p = self.choose_photo()
        if not p:
            return None
        st["photo"] = p
        if "width" in st and "height" in st:
            st["width"] = st["height"] = max(st["width"], st["height"])   # load_start fits it inside
        return fit_points(d, p)

    def ask_own_photo(self, name):
        """True to choose a photo, False to go on without."""
        box = QMessageBox(self)
        box.setWindowTitle("Load settings")
        box.setText("These settings use a photo. Choose one of yours?")
        box.setInformativeText(f"The photo they were made with, {name}, isn't on this Mac. Yours takes its place, "
                               "and the guide's black and white points are set to suit it if needed. The other "
                               "settings stay as they were.")
        choose = box.addButton("Choose Photo...", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Go On Without", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(choose)
        box.exec()
        return box.clickedButton() is choose

    def ask_load_mode(self, name):
        """'key', 'replace' or None (cancel)."""
        box = QMessageBox(self)
        box.setWindowTitle("Load settings")
        box.setText(f"Use {name} as a key at frame {self.frame}, or replace the movie with it?")
        box.setInformativeText("As a key: its recipe, guide and finish take over from this frame; your other "
                               "keys and the start, size, photo and shape stay.\n"
                               f"Replace: everything comes from the file, and your {len(self.keys)} "
                               f"key{'s' if len(self.keys) > 1 else ''} go.")
        key = box.addButton(f"As a key at frame {self.frame}", QMessageBox.ButtonRole.AcceptRole)
        rep = box.addButton("Replace the movie", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(key)
        box.exec()
        return {key: "key", rep: "replace"}.get(box.clickedButton())

    def add_key_from(self, d, path):
        """A settings file's recipe, guide and finish as a key at the current frame."""
        notes = []
        key = self.capture_key()
        if isinstance(d.get("recipe"), list):
            key["recipe"] = self.clean_recipe(d["recipe"], notes)
            key["recipe_name"] = current_name(d.get("recipe_name")) or Path(path).stem
        key["step_size"] = d.get("step_size", 1.0)   # files from before v2.8 ran full steps
        key["radius_scale"] = d.get("radius_scale", 1.0)   # files from before v3.2 had no scale
        for k in ("steps_per_frame", "tileable"):
            key[k] = d.get(k, key[k])
        key["guide"] = dict(key["guide"], **d.get("guide", {}))
        key["finish"] = dict(key["finish"], **{"plain_on": False, **d.get("finish", {})})
        self.stop()
        self.note("Load Settings as Key")
        f = self.frame
        key["blend_scale"] = self.keys[f].get("blend_scale", False) if f in self.keys else True
        old = dict(self.keys)
        self.keys[f] = key
        self.invalidate(self.changed_from(old, f))
        self._shown_key = None
        self.bring_live(f)
        self.set_frame(f)
        msg = (f"Key at frame {f} from {Path(path).name}: its recipe, guide and finish. "
               "Its start, size, photo and shape are not used.")
        if notes:
            msg += " Note: " + "; ".join(notes) + "."
        self.statusBar().showMessage(msg)

    def clean_recipe(self, steps, notes):
        """A recipe from a file: unknown steps left out, missing settings get their defaults."""
        rec = []
        for st in steps:
            if st.get("op") in OPS:
                step = make_step(st["op"])
                step["p"].update(st.get("p", {}))
                step["on"] = st.get("on", True)
                rec.append(step)
            else:
                notes.append(f"unknown step {st.get('op')} left out")
        return rec

    def load_start(self, st, notes):
        """Set the Start controls and the photo. Missing entries keep their value; problems go in notes."""
        self.color_on.setChecked(st.get("color", self.color_on.isChecked()))
        self.seed_combo.setCurrentText(st.get("from", self.seed_combo.currentText()))
        self.rand_box.setValue(st.get("noise_number", self.rand_box.value()))
        self.dot_box.setValue(st.get("dot_radius", self.dot_box.value()))
        for (_l, _r, boxes), xy in zip(self.dot_rows, st.get("dots", [[50.0, 50.0]] * 3)):  # older: center
            for b, v in zip(boxes, xy):
                b.setValue(v)
        if "photo" in st:
            photo = st["photo"]
            if photo and Path(photo).exists():
                self.set_photo(photo)
            else:
                if photo:
                    notes.append(f"photo not found: {photo}")
                self.photo_path = None
                self.show_photo()
        if "width" in st and "height" in st:
            w, h = st["width"], st["height"]
        elif "size" in st:   # files from app v2.6: long side only
            w = h = st["size"]
        else:
            w, h = self.w_box.value(), self.h_box.value()
        self.set_boxes(*(self.photo_fit(w, h) if self.photo_path else self.capped(w, h)))

    def load_shape(self, sh, notes):
        """Set the Shape controls, as load_start does."""
        self.circle_size.box.setValue(sh.get("circle_size", self.circle_size.value()))
        self.outside_black.setChecked(sh.get("outside_black", False))   # older files: white outside
        if "mask" in sh:
            m = sh["mask"]
            if m and not Path(m).exists():
                notes.append(f"mask not found: {m}")
                m = None
            self.mask_path = m
            self.set_mask_label(m)
        shape = sh.get("shape", self.shape_combo.currentText())
        self.shape_combo.refresh()
        sf = sh.get("shape_file")
        if sf:   # a shape from a shapes folder; if it isn't there (someone else's file), find it by name
            i = self.shape_combo.findData(str(Path(sf)))
            if i < 0:
                i = self.shape_combo.findText(shape)
            if i >= 0:
                self.shape_combo.setCurrentIndex(i)
            elif Path(sf).exists():   # no longer in the folder: use the file as a mask
                self.mask_path = sf
                self.set_mask_label(sf)
                self.shape_combo.setCurrentText("Mask image")
            else:
                notes.append(f"shape not found: {sf}")
                self.shape_combo.setCurrentText("None")
        else:
            self.shape_combo.setCurrentText("None" if shape == "Mask image" and not self.mask_path
                                            else shape)

    def apply_settings(self, d, path, extra=None):
        """Set every control from a settings dict, then start over. Missing entries keep their value.
        extra: something more to say in the status bar."""
        self.run_btn.setChecked(False)
        self.note("Load Settings")
        notes = [extra] if extra else []
        self._loading = True
        try:
            if isinstance(d.get("recipe"), list):
                self.recipe[:] = self.clean_recipe(d["recipe"], notes)
                self.recipe_name = current_name(d.get("recipe_name")) or Path(path).stem
                i = max(self.preset_combo.findText(self.recipe_name),
                        self.preset_combo.findText("My: " + self.recipe_name), 0)
                self.preset_combo.setCurrentIndex(i)
                self.refresh_steps(0)
            self.per_frame.setValue(d.get("steps_per_frame", self.per_frame.value()))
            self.step_size.setValue(d.get("step_size", 1.0))   # files from before v2.8 ran full steps
            self.r_scale.setValue(d.get("radius_scale", 1.0))   # files from before v3.2 had no scale
            self.tile.setChecked(d.get("tileable", self.tile.isChecked()))
            self.load_start(d.get("start", {}), notes)
            g = d.get("guide", {})
            self.channel_combo.setCurrentText(g.get("channel", self.channel_combo.currentText()))
            for key, row in (("black", self.g_black), ("white", self.g_white),
                             ("gamma", self.g_gamma), ("blur", self.g_blur)):
                row.box.setValue(g.get(key, row.value()))
            self.g_invert.setChecked(g.get("invert", self.g_invert.isChecked()))
            self.set_finish(d.get("finish", {}))
            self.load_shape(d.get("shape", {}), notes)
            self.bits16.setChecked(d.get("bits16", self.bits16.isChecked()))
            # Timeline keys. Files from before v3.0 have none: their settings become the key at frame 0.
            template = self.capture_key()
            keys = {}
            for kd in (d.get("timeline") or {}).get("keys", []):
                key = copy.deepcopy(template)
                key.update({k: copy.deepcopy(v) for k, v in kd.items() if k in template})
                key["blend_scale"] = bool(kd.get("blend_scale", False))   # before v3.3 the scale jumped
                key["recipe"] = self.clean_recipe(kd.get("recipe", []), notes)
                key["recipe_name"] = current_name(key["recipe_name"])
                key["guide"] = dict(template["guide"], **kd.get("guide", {}))
                key["finish"] = dict(template["finish"], **{"plain_on": False, **kd.get("finish", {})})
                keys[int(kd.get("frame", 0))] = key
            keys.setdefault(0, template)
            self.keys = keys
            self.free_key = copy.deepcopy(keys[0])
            if len(keys) > 1 and not self.timeline_on:   # a movie: show it on the timeline
                self.timeline_on = True
                self.show_timeline_switch()
                self.settings.setValue("timeline_on", True)
                notes.append("the file has timeline keys, so the timeline is on")
            frame = d.get("frame")
            if frame is None:   # before v3.0: the step count
                frame = d.get("steps", 0) // max(1, d.get("steps_per_frame", 1))
            end = max((d.get("timeline") or {}).get("end", self.end), frame)
            self.end = end
            self.bar.end_box.blockSignals(True)
            self.bar.end_box.setValue(end)
            self.bar.end_box.blockSignals(False)
            self.bar.frame_box.setRange(0, end)
        finally:
            self._loading = False
        self.update_start_rows()
        self.update_shape_rows()
        self.make_room()
        self.reset()
        msg = f"Loaded settings from {Path(path).name}"
        msg += f" ({len(self.keys)} keys)." if len(self.keys) > 1 else "."
        if notes:
            msg += " Note: " + "; ".join(notes) + "."
        self._note = "   " + msg
        if frame:
            self._note += f" Frame {frame} is where the saved image was made."
            self.go_to(frame)
        self.statusBar().showMessage(msg)


def main():
    set_app_name("Blur Sharpen")   # in the Mac menu bar
    app = QApplication(sys.argv)
    app.setApplicationName("Blur Sharpen")
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    w = MainWindow()
    w.resize(1300, 1000)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
