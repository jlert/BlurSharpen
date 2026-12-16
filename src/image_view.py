"""The image view: fit in window or a chosen zoom, with scroll bars and a hand to drag the image.

Zoom percent counts screen pixels, as Photoshop does: at 100% one image pixel is one screen
pixel (on a Retina screen that is half a point). Fit, and anything under 100%, is drawn smooth;
zooms of 100% and over show the pixels as square blocks. Only the visible part is drawn, so
large images at high zoom stay quick.

Markers: small rings over the image (the start dots) that can be dragged to a new place.
"""
import math

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QScrollArea, QWidget

from sections import is_dark

ZOOM_LEVELS = [6.25, 12.5, 25, 33.33, 50, 66.67, 100, 150, 200, 300, 400, 800, 1600]
RING = 8.0      # marker radius in points
GRAB = 12.0     # how near a click must be to pick up a marker, in points
SPREAD = 10.0   # markers with a direction sit at least this far (points) from their spot
SURROUND, SURROUND_DARK = "#444444", "#262626"   # the gray around the picture


class _Canvas(QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.cache = None   # the image smooth-scaled to the canvas, for fit and zooms under 100%
        self.drag = None    # (mouse position, scroll positions) while dragging
        self.moving = None  # (marker index, grab offset) while dragging a marker
        self.setMouseTracking(True)

    def paintEvent(self, e):
        img = self.view.qimg
        if img is None:
            return
        p = QPainter(self)
        dpr = self.devicePixelRatioF()
        s = self.width() / img.width()   # points per image pixel
        if self.view.fit or s * dpr < 0.999:
            pw, ph = round(self.width() * dpr), round(self.height() * dpr)
            if self.cache is None or (self.cache.width(), self.cache.height()) != (pw, ph):
                self.cache = img.scaled(pw, ph, Qt.AspectRatioMode.IgnoreAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
                self.cache.setDevicePixelRatio(dpr)
            p.drawImage(QPointF(0, 0), self.cache)
            self._paint_markers(p)
            return
        r = e.rect()   # draw only the part that is showing
        x0, y0 = max(0, math.floor(r.left() / s)), max(0, math.floor(r.top() / s))
        x1 = min(img.width(), math.ceil((r.right() + 1) / s))
        y1 = min(img.height(), math.ceil((r.bottom() + 1) / s))
        if x1 > x0 and y1 > y0:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawImage(QRectF(x0 * s, y0 * s, (x1 - x0) * s, (y1 - y0) * s), img,
                        QRectF(x0, y0, x1 - x0, y1 - y0))
        self._paint_markers(p)

    # ---------- markers ----------
    def _spot_offset(self, m):
        """Screen offset (points) from a marker's spot to where it is drawn."""
        _x, _y, _c, ux, uy, d = m
        if not d:
            return QPointF(0, 0)
        k = max(d * self.width() / self.view.qimg.width(), SPREAD)
        return QPointF(ux * k, uy * k)

    def _marker_center(self, m):
        return QPointF(m[0] * self.width(), m[1] * self.height()) + self._spot_offset(m)

    def _paint_markers(self, p):
        if not self.view.markers:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for m in self.view.markers:
            c = self._marker_center(m)
            p.setPen(QPen(QColor(0, 0, 0, 170), 5))
            p.drawEllipse(c, RING, RING)
            p.setPen(QPen(QColor(m[2]), 2.5))
            p.drawEllipse(c, RING, RING)

    def _marker_at(self, pos):
        """The marker under pos (canvas points), the nearest if several, or None."""
        best, best_d = None, GRAB
        for i, m in enumerate(self.view.markers):
            v = self._marker_center(m) - pos
            dist = math.hypot(v.x(), v.y())
            if dist <= best_d:
                best, best_d = i, dist
        return best

    # hand tool: drag the image when it is bigger than the window
    def mousePressEvent(self, e):
        i = self._marker_at(e.position()) if e.button() == Qt.MouseButton.LeftButton else None
        if i is not None:
            self.moving = (i, e.position() - self._marker_center(self.view.markers[i]))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif e.button() == Qt.MouseButton.LeftButton and self.view.scrollable():
            h, v = self.view.horizontalScrollBar(), self.view.verticalScrollBar()
            self.drag = (e.globalPosition(), h.value(), v.value())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.moving:
            i, grab = self.moving
            m = self.view.markers[i]
            c = e.position() - grab - self._spot_offset(m)
            x = min(max(c.x() / self.width(), 0.0), 1.0)
            y = min(max(c.y() / self.height(), 0.0), 1.0)
            self.view.markers[i] = (x, y) + tuple(m[2:])
            self.update()
            self.view.marker_moved.emit(i, x, y)
        elif self.drag:
            start, h0, v0 = self.drag
            d = e.globalPosition() - start
            self.view.horizontalScrollBar().setValue(round(h0 - d.x()))
            self.view.verticalScrollBar().setValue(round(v0 - d.y()))
        elif not e.buttons():
            over = self._marker_at(e.position()) is not None
            self.setCursor(Qt.CursorShape.PointingHandCursor if over else self.view.idle_cursor())

    def mouseReleaseEvent(self, e):
        if self.moving:
            self.moving = None
            self.view.marker_dropped.emit()
        self.drag = None
        self.view.update_cursor()
        super().mouseReleaseEvent(e)


class ImageView(QScrollArea):
    zoom_changed = pyqtSignal(float, bool)   # percent shown, and whether it is Fit
    marker_moved = pyqtSignal(int, float, float)   # which marker, new x and y as fractions of the image
    marker_dropped = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.qimg = None
        self.fit = True
        self.percent = 100.0
        # markers: (x, y, color, ux, uy, d). x, y: the spot, as fractions of the image. The ring is
        # drawn d image pixels away in direction (ux, uy), but at least SPREAD points, so that
        # markers on the same spot can still be told apart and picked up.
        self.markers = []
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWidgetResizable(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._color_surround()
        self.viewport().setAutoFillBackground(True)
        self.canvas = _Canvas(self)
        self.setWidget(self.canvas)

    def _color_surround(self):
        """The gray around the picture: darker than the panel, but not so dark that a black edge is lost."""
        pal = self.viewport().palette()
        pal.setColor(QPalette.ColorRole.Window, QColor(SURROUND_DARK if is_dark() else SURROUND))
        self.viewport().setPalette(pal)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.PaletteChange:   # the app turned light or dark
            self._color_surround()
        super().changeEvent(e)

    def set_image(self, qimg):
        same_size = self.qimg is not None and qimg.size() == self.qimg.size()
        self.qimg = qimg
        self.canvas.cache = None
        if same_size:
            self.canvas.update()
        else:
            self._layout()
            self.zoom_changed.emit(self.shown_percent(), self.fit)

    def _scale(self):
        """Points per image pixel."""
        if self.fit:
            vp = self.viewport().size()
            return min(vp.width() / self.qimg.width(), vp.height() / self.qimg.height())
        return self.percent / 100.0 / self.devicePixelRatioF()

    def shown_percent(self):
        return 100.0 if self.qimg is None else self._scale() * self.devicePixelRatioF() * 100.0

    def scrollable(self):
        vp = self.viewport().size()
        return self.canvas.width() > vp.width() or self.canvas.height() > vp.height()

    def idle_cursor(self):
        return Qt.CursorShape.OpenHandCursor if self.scrollable() else Qt.CursorShape.ArrowCursor

    def update_cursor(self):
        self.canvas.setCursor(self.idle_cursor())

    def set_markers(self, markers):
        if self.canvas.moving:   # the marker being dragged follows the mouse, not the boxes
            return
        if markers != self.markers:
            self.markers = list(markers)
            self.canvas.update()

    def set_zoom(self, percent=None):
        """percent None means Fit in window."""
        center = self._center()
        self.fit = percent is None
        if percent is not None:
            self.percent = min(max(percent, 1.0), 3200.0)
        self._layout(center)
        self.zoom_changed.emit(self.shown_percent(), self.fit)

    def zoom_step(self, direction):
        cur = self.shown_percent()
        if direction > 0:
            nxt = next((z for z in ZOOM_LEVELS if z > cur * 1.001), ZOOM_LEVELS[-1])
        else:
            nxt = next((z for z in reversed(ZOOM_LEVELS) if z < cur / 1.001), ZOOM_LEVELS[0])
        self.set_zoom(nxt)

    def _center(self):
        """The image point at the middle of the window, as fractions of the image (to keep it there)."""
        c, vp = self.canvas, self.viewport().size()
        if c.width() <= 1:
            return None
        fx = (self.horizontalScrollBar().value() + vp.width() / 2) / c.width() if c.width() > vp.width() else 0.5
        fy = (self.verticalScrollBar().value() + vp.height() / 2) / c.height() if c.height() > vp.height() else 0.5
        return fx, fy

    def _layout(self, center=None):
        if self.qimg is None:
            return
        off, need = Qt.ScrollBarPolicy.ScrollBarAlwaysOff, Qt.ScrollBarPolicy.ScrollBarAsNeeded
        self.setHorizontalScrollBarPolicy(off if self.fit else need)
        self.setVerticalScrollBarPolicy(off if self.fit else need)
        s = self._scale()
        self.canvas.cache = None
        self.canvas.resize(max(1, round(self.qimg.width() * s)), max(1, round(self.qimg.height() * s)))
        if center:
            vp = self.viewport().size()
            self.horizontalScrollBar().setValue(round(center[0] * self.canvas.width() - vp.width() / 2))
            self.verticalScrollBar().setValue(round(center[1] * self.canvas.height() - vp.height() / 2))
        self.update_cursor()
        self.canvas.update()

    def resizeEvent(self, e):
        center = self._center()
        super().resizeEvent(e)
        if self.qimg is not None:
            self._layout(center)
            if self.fit:
                self.zoom_changed.emit(self.shown_percent(), True)
