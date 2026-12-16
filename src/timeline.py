"""The timeline across the bottom of the window (app v3.0, 13 Dec 2026).

Frame 0 is the start image; frame n is the image after n frames' worth of steps. Keys (amber
diamonds) mark frames where the recipe, guide or finish settings change; a line joins two keys
when the Radius scale blends from one to the next (v3.3). The teal strip shows
the frames already computed: going back over them is instant. The blue line is the current frame.
Modeled on Blender's timeline and its simulation cache.
"""
import math

import numpy as np
from PIL import Image
from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen, QPolygonF
from PyQt6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QPushButton, QSpinBox, QToolTip,
                             QVBoxLayout, QWidget)

from sections import is_dark, quiet

KEY = QColor("#EF9F27")
KEY_EDGE = QColor("#854F0B")
KEY_EDGE_DARK = QColor("#C98A2E")   # on the dark ruler
STRIP = QColor("#1D9E75")
HEAD = QColor("#378ADD")


class FrameCache:
    """Computed frames: the shown image of every frame from 0 up (contiguous), and an exact copy
    of the running state (a snapshot) every few frames, so work can resume from any frame.
    Both stay inside a memory budget: big pictures keep their shown frames smaller (scaled up
    again to show them) and keep fewer snapshots."""
    SHOWN_BUDGET = 2.0e9
    STATE_BUDGET = 3.0e9

    def __init__(self):
        self.clear()

    def clear(self):
        self.shown = []    # uint8 images, frame 0 up
        self.states = {}   # frame -> snapshot
        self.state_bytes = {}
        self.every = 1     # a snapshot every this many frames
        self.scale = 1.0   # size of the kept shown frames

    def plan(self, end, shown_bytes):
        self.scale = min(1.0, math.sqrt(self.SHOWN_BUDGET / max(1, (end + 1) * shown_bytes)))

    @property
    def last(self):
        """The last computed frame (-1 if none)."""
        return len(self.shown) - 1

    def add_shown(self, a):
        if self.scale < 1.0:
            h, w = a.shape[:2]
            size = (max(8, round(w * self.scale)), max(8, round(h * self.scale)))
            a = np.asarray(Image.fromarray(a).resize(size, Image.Resampling.BILINEAR))
        self.shown.append(a)

    def get_shown(self, f, w, h):
        a = self.shown[f]
        if a.shape[1] != w or a.shape[0] != h:
            a = np.asarray(Image.fromarray(a).resize((w, h), Image.Resampling.BILINEAR))
        return np.ascontiguousarray(a)

    def full_size(self, f, w, h):
        a = self.shown[f]
        return a.shape[1] == w and a.shape[0] == h

    def want_state(self, f):
        return f % self.every == 0

    def put_state(self, f, snap):
        self.states[f] = snap
        self.state_bytes[f] = _nbytes(snap)
        while sum(self.state_bytes.values()) > self.STATE_BUDGET and len(self.states) > 1:
            self.every *= 2   # thin out: keep every other snapshot (frame 0 always stays)
            for k in [k for k in self.states if k % self.every and k != 0]:
                del self.states[k], self.state_bytes[k]

    def best_state(self, f):
        return max(k for k in self.states if k <= f)

    def cut(self, k):
        """Frames from k on are no longer right (a key at k changed): forget their shown images
        and the snapshots after k. The snapshot at k stays: it was made before k's key acts."""
        del self.shown[k:]
        for f in [f for f in self.states if f > k]:
            del self.states[f], self.state_bytes[f]


def _nbytes(x):
    if isinstance(x, np.ndarray):
        return x.nbytes
    if isinstance(x, dict):
        return sum(_nbytes(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return sum(_nbytes(v) for v in x)
    return 0


class Ruler(QWidget):
    """Frame numbers, key diamonds, the computed strip and the playhead. Click or drag anywhere
    to move the playhead; drag a diamond to move its key; click a diamond to go to it."""
    scrubbed = pyqtSignal(int)          # move the playhead to this frame
    key_moved = pyqtSignal(int, int)    # a key was dragged from one frame to another
    key_menu = pyqtSignal(int, QPoint)  # right click on a key
    delete_pressed = pyqtSignal()
    released = pyqtSignal()             # a playhead drag ended

    M = 22        # side margin, points
    LABEL_Y = 14  # baseline of the frame numbers
    TICK_Y = 20   # top of the ticks
    LINE_Y = 28   # the ruler line
    KEY_Y = 41    # center of the key diamonds
    KEY_R = 6.5   # half the diamond's height
    STRIP_Y = 53  # the computed strip

    def __init__(self):
        super().__init__()
        self.end = 100
        self.frame = 0
        self.computed = -1
        self.keys = {}       # frame -> tooltip text
        self.blends = set()  # keys whose Radius scale blends from the key before (a line joins them)
        self.drag = None     # ["scrub"] or ["key", from_frame, to_frame]
        self.setMinimumHeight(60)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def set_state(self, end, frame, computed, keys, blends=()):
        self.end, self.frame, self.computed, self.keys = end, frame, computed, keys
        self.blends = set(blends)
        self.update()

    # ---------- geometry ----------
    def _w(self):
        return max(1.0, self.width() - 2 * self.M)

    def x_of(self, f):
        return self.M + f / max(1, self.end) * self._w()

    def frame_at(self, x):
        return int(min(self.end, max(0, round((x - self.M) / self._w() * max(1, self.end)))))

    def _key_at(self, pos):
        if abs(pos.y() - self.KEY_Y) > 11:
            return None
        near = [(abs(self.x_of(f) - pos.x()), f) for f in self.keys if f <= self.end]
        near = [n for n in near if n[0] <= 8]
        return min(near)[1] if near else None

    def _steps(self):
        """Frames between numbered ticks, and between small ticks."""
        px = self._w() / max(1, self.end)   # points per frame
        digits = len(str(self.end))
        for major in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 50000):
            if major * px >= digits * 8 + 18:
                break
        minor = major
        for d in (10, 5, 2):
            if major % d == 0 and major // d * px >= 6:
                minor = major // d
                break
        return major, minor

    # ---------- drawing ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        text = pal.color(QPalette.ColorRole.WindowText)
        faint = QColor(text)
        edge = KEY_EDGE_DARK if is_dark(pal) else KEY_EDGE
        faint.setAlphaF(0.45)
        p.fillRect(self.rect(), pal.color(QPalette.ColorRole.Base))
        major, minor = self._steps()
        f = 0
        while f <= self.end:
            x = self.x_of(f)
            if f % major == 0:
                p.setPen(QPen(faint, 1))
                p.drawLine(QPointF(x, self.TICK_Y), QPointF(x, self.LINE_Y))
                p.setPen(text)
                s = str(f)
                tw = p.fontMetrics().horizontalAdvance(s)
                p.drawText(QPointF(x - tw / 2, self.LABEL_Y), s)
            else:
                p.setPen(QPen(faint, 1))
                p.drawLine(QPointF(x, self.LINE_Y - 4), QPointF(x, self.LINE_Y))
            f += minor
        p.setPen(QPen(faint, 1))
        p.drawLine(QPointF(self.M, self.LINE_Y), QPointF(self.M + self._w(), self.LINE_Y))
        if self.computed >= 0:   # computed frames
            x1 = self.x_of(min(self.computed, self.end))
            p.fillRect(QRectF(self.M - 2, self.STRIP_Y, x1 - self.M + 4, 5), STRIP)
        keys = dict(self.keys)
        blends = set(self.blends)
        if self.drag and self.drag[0] == "key" and self.drag[1] != self.drag[2]:
            keys[self.drag[2]] = keys.pop(self.drag[1])
            if self.drag[1] in blends:
                blends.discard(self.drag[1])
                blends.add(self.drag[2])
        order = sorted(keys)
        p.setPen(QPen(edge, 2))   # Radius scale blends: a line from the key before
        for a, b in zip(order, order[1:]):
            if b in blends and a <= self.end:
                p.drawLine(QPointF(self.x_of(a), self.KEY_Y), QPointF(self.x_of(min(b, self.end)), self.KEY_Y))
        for k in order:
            if k > self.end:
                continue
            x, r = self.x_of(k), self.KEY_R
            poly = QPolygonF([QPointF(x, self.KEY_Y - r), QPointF(x + r, self.KEY_Y),
                              QPointF(x, self.KEY_Y + r), QPointF(x - r, self.KEY_Y)])
            current = k == self.frame
            p.setPen(QPen(HEAD if current else edge, 2 if current else 1))
            p.setBrush(QColor("#FAC775") if current else KEY)
            p.drawPolygon(poly)
        x = self.x_of(self.frame)   # playhead
        p.setPen(QPen(HEAD, 2))
        p.drawLine(QPointF(x, self.LABEL_Y + 4), QPointF(x, self.height()))
        s = str(self.frame)
        tw = p.fontMetrics().horizontalAdvance(s) + 10
        box = QRectF(x - tw / 2, 0, tw, self.LABEL_Y + 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(HEAD)
        p.drawRoundedRect(box, 4, 4)
        p.setPen(QColor("white"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, s)
        p.end()

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        k = self._key_at(e.position())
        if k is not None:
            self.drag = ["key", k, k]
        else:
            self.drag = ["scrub"]
            self.scrubbed.emit(self.frame_at(e.position().x()))

    def mouseMoveEvent(self, e):
        if not self.drag:
            k = self._key_at(e.position())
            if k is not None:
                QToolTip.showText(e.globalPosition().toPoint(), f"Key at frame {k}: {self.keys[k]}\n"
                                  "Click to go to it, drag to move it, right click to delete it.", self)
            else:
                QToolTip.hideText()
            return
        f = self.frame_at(e.position().x())
        if self.drag[0] == "scrub":
            if f != self.frame:
                self.scrubbed.emit(f)
        elif self.drag[1] != 0:   # the key at frame 0 stays put
            f = max(1, f)
            if f == self.drag[1] or f not in self.keys:
                self.drag[2] = f
                self.update()

    def mouseReleaseEvent(self, e):
        d, self.drag = self.drag, None
        if d and d[0] == "key":
            if d[2] != d[1]:
                self.key_moved.emit(d[1], d[2])
            else:
                self.scrubbed.emit(d[1])
        elif d:
            self.released.emit()
        self.update()

    def contextMenuEvent(self, e):
        k = self._key_at(QPointF(e.pos()))
        if k is not None:
            self.key_menu.emit(k, e.globalPos())

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pressed.emit()
        else:
            super().keyPressEvent(e)


class TimelineBar(QWidget):
    """The Timeline switch, then buttons and number boxes above the ruler (shown only when the
    timeline is on). The main window connects them."""

    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        col.setContentsMargins(6, 2, 6, 4)
        col.setSpacing(2)
        top = QHBoxLayout()
        self.on_box = QCheckBox("Timeline")
        self.on_box.setToolTip("On: make a movie. Run goes to the End frame, every change is a key on the timeline,\n"
                               "and you can go back to any frame.\n"
                               "Off: just watch. Run keeps going, changes apply at once, nothing is kept.")
        self.on_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top.addWidget(self.on_box)
        top.addSpacing(10)
        self.off_note = QLabel("Off: Run keeps going and changes apply at once; nothing is recorded. "
                               "Turn it on to make a movie.")
        top.addWidget(quiet(self.off_note), 1)
        self.movie_row = QWidget()
        top.addWidget(self.movie_row, 1)
        row = QHBoxLayout(self.movie_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.first_btn = QPushButton("|<")
        self.prev_btn = QPushButton("<◆")
        self.run_btn = QPushButton("Run")
        self.next_btn = QPushButton("◆>")
        self.last_btn = QPushButton(">|")
        tips = ("Frame 0 (the start image)", "Previous key", "Run from here to the End frame (right arrow)",
                "Next key", "The End frame (computes the frames up to it)")
        for b, tip in zip((self.first_btn, self.prev_btn, self.run_btn, self.next_btn, self.last_btn), tips):
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFixedWidth(64 if b is self.run_btn else 44)
            row.addWidget(b)
        self.frame_box = QSpinBox()
        self.frame_box.setRange(0, 100)
        self.frame_box.setKeyboardTracking(False)
        self.frame_box.setToolTip("The current frame. Type a frame and press Return to go there.")
        self.end_box = QSpinBox()
        self.end_box.setRange(1, 100000)
        self.end_box.setValue(100)
        self.end_box.setKeyboardTracking(False)
        self.end_box.setToolTip("The last frame. Frame 0 is the start image, so End 100 makes 101 frames.\n"
                                "Run stops here.")
        row.addSpacing(12)
        row.addWidget(QLabel("Frame"))
        row.addWidget(self.frame_box)
        row.addSpacing(8)
        row.addWidget(QLabel("End"))
        row.addWidget(self.end_box)
        row.addSpacing(12)
        self.info = QLabel("")
        row.addWidget(quiet(self.info), 1)
        self.delete_btn = QPushButton("Delete key")
        self.delete_btn.setToolTip("Delete the key at the current frame (not the one at frame 0).\n"
                                   "Or click the ruler and press Delete, or right click a key.")
        self.render_btn = QPushButton("Export animation...")
        self.render_btn.setToolTip("Compute frames 0 to End and save each as a numbered PNG in a new folder,\n"
                                   "with settings.json (all settings and keys) beside them.")
        for b in (self.delete_btn, self.render_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)
        col.addLayout(top)
        self.ruler = Ruler()
        col.addWidget(self.ruler)

    def set_on(self, on):
        self.on_box.blockSignals(True)
        self.on_box.setChecked(on)
        self.on_box.blockSignals(False)
        self.movie_row.setVisible(on)
        self.ruler.setVisible(on)
        self.off_note.setVisible(not on)
