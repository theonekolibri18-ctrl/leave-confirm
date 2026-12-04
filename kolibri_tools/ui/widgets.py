"""Eigene Widgets: Karten, Schalter, Sparklines, Balken, Banner, Hintergrund-Jobs."""

from __future__ import annotations

from collections import deque
from typing import Callable

from PySide6.QtCore import (Property, QEasingCurve, QObject, QPointF, QPropertyAnimation, QRectF,
                            QRunnable, QSize, Qt, QThreadPool, Signal, Slot)
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import theme as T


def label(text: str = "", obj: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")


def page_header(title: str, subtitle: str) -> QVBoxLayout:
    v = QVBoxLayout()
    v.setSpacing(2)
    v.addWidget(label(title, "h1"))
    v.addWidget(label(subtitle, "muted", wrap=True))
    return v


def scroll_list() -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 6, 0)
    lay.setSpacing(10)
    lay.addStretch(1)
    area.setWidget(inner)
    return area, lay


def clear_list(lay: QVBoxLayout) -> None:
    while lay.count() > 1:  # Stretch am Ende behalten
        item = lay.takeAt(0)
        w = item.widget()
        if w:
            w.deleteLater()


def add_to_list(lay: QVBoxLayout, w: QWidget) -> None:
    lay.insertWidget(lay.count() - 1, w)


class Banner(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("banner")
        self.setWordWrap(True)
        self.hide()

    def show_msg(self, text: str, kind: str = "ok") -> None:
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(text)
        self.show()


class Toggle(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._knob = 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._knob)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def set_silent(self, on: bool) -> None:
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._anim.stop()
        self._knob = 1.0 if on else 0.0
        self.update()

    def _get(self) -> float:
        return self._knob

    def _set(self, v: float) -> None:
        self._knob = v
        self.update()

    knob = Property(float, _get, _set)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a2e3b"))
        p.drawRoundedRect(r, rad, rad)
        if self._knob > 0:
            g = QLinearGradient(r.topLeft(), r.topRight())
            c1, c2 = QColor(T.ACC1), QColor(T.ACC2)
            a = self._knob if self.isEnabled() else self._knob * 0.4
            c1.setAlphaF(a)
            c2.setAlphaF(a)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.setBrush(g)
            p.drawRoundedRect(r, rad, rad)
        d = r.height() - 6
        x = r.left() + 3 + (r.width() - 6 - d) * self._knob
        p.setBrush(QColor("#ffffff" if self.isEnabled() else "#6b7080"))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class Sparkline(QWidget):
    def __init__(self, maxv: float | None = 100, n: int = 60, color1: str = T.ACC1, color2: str = T.ACC2):
        super().__init__()
        self.vals: deque = deque(maxlen=n)
        self.n = n
        self.maxv = maxv
        self.c1, self.c2 = color1, color2
        self.setMinimumHeight(56)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def push(self, v: float) -> None:
        self.vals.append(max(float(v or 0), 0.0))
        self.update()

    def paintEvent(self, _e) -> None:
        if len(self.vals) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 3
        mx = self.maxv or max(max(self.vals) * 1.25, 1.0)
        step = w / (self.n - 1)
        x0 = w - step * (len(self.vals) - 1)
        pts = [QPointF(x0 + i * step, 2 + h - min(v / mx, 1.0) * (h - 2)) for i, v in enumerate(self.vals)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        fill = QPainterPath(line)
        fill.lineTo(pts[-1].x(), h + 3)
        fill.lineTo(pts[0].x(), h + 3)
        fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        c = QColor(self.c1)
        c.setAlphaF(0.28)
        g.setColorAt(0, c)
        c2 = QColor(self.c2)
        c2.setAlphaF(0.0)
        g.setColorAt(1, c2)
        p.fillPath(fill, g)
        lg = QLinearGradient(0, 0, w, 0)
        lg.setColorAt(0, QColor(self.c1))
        lg.setColorAt(1, QColor(self.c2))
        p.setPen(QPen(lg, 2))
        p.drawPath(line)


class Bar(QWidget):
    def __init__(self, height: int = 8):
        super().__init__()
        self.value = 0.0
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set(self, v: float) -> None:
        self.value = max(0.0, min(float(v or 0), 1.0))
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#242836"))
        p.drawRoundedRect(r, rad, rad)
        if self.value <= 0:
            return
        fr = QRectF(0, 0, max(r.width() * self.value, r.height()), r.height())
        g = QLinearGradient(fr.topLeft(), fr.topRight())
        if self.value >= 0.9:
            g.setColorAt(0, QColor(T.WARN))
            g.setColorAt(1, QColor(T.BAD))
        else:
            g.setColorAt(0, QColor(T.ACC1))
            g.setColorAt(1, QColor(T.ACC2))
        p.setBrush(g)
        p.drawRoundedRect(fr, rad, rad)


def badge(text: str, accent: bool = False) -> QLabel:
    return label(text, "badgeacc" if accent else "badge")


def hrow(*widgets, spacing: int = 8, stretch_end: bool = True) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(spacing)
    for w in widgets:
        h.addWidget(w)
    if stretch_end:
        h.addStretch(1)
    return h


# --- Icons ---------------------------------------------------------------------------

def _icon_pixmap(kind: str, color: str, size: int = 40) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 20.0
    pen = QPen(QColor(color), 1.8 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if kind == "monitor":
        pts = [(2, 11), (6, 11), (8, 6), (11, 15), (13, 9), (15, 11), (18, 11)]
        path = QPainterPath(QPointF(pts[0][0] * s, pts[0][1] * s))
        for x, y in pts[1:]:
            path.lineTo(x * s, y * s)
        p.drawPath(path)
    elif kind == "optimizer":
        poly = QPolygonF([QPointF(x * s, y * s) for x, y in
                          [(11.5, 2), (4.5, 11.5), (9.5, 11.5), (8.5, 18), (15.5, 8.5), (10.5, 8.5)]])
        p.drawPolygon(poly)
    elif kind == "cleaner":
        def star(cx, cy, r):
            path = QPainterPath(QPointF(cx * s, (cy - r) * s))
            k = r * 0.28
            for x, y in [(cx + k, cy - k), (cx + r, cy), (cx + k, cy + k), (cx, cy + r),
                         (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k), (cx, cy - r)]:
                path.lineTo(x * s, y * s)
            p.drawPath(path)
        star(9, 11, 7)
        star(16, 4.5, 2.6)
    p.end()
    return pm


def nav_icon(kind: str) -> QIcon:
    ic = QIcon()
    ic.addPixmap(_icon_pixmap(kind, T.MUTED), QIcon.Normal, QIcon.Off)
    ic.addPixmap(_icon_pixmap(kind, T.ACC1), QIcon.Normal, QIcon.On)
    ic.addPixmap(_icon_pixmap(kind, T.TEXT), QIcon.Active, QIcon.Off)
    ic.addPixmap(_icon_pixmap(kind, T.ACC1), QIcon.Active, QIcon.On)
    return ic


# --- Hintergrund-Jobs -----------------------------------------------------------------

class _Sig(QObject):
    done = Signal(object, object)


class _Recv(QObject):
    def __init__(self, cb: Callable):
        super().__init__()
        self.cb = cb

    @Slot(object, object)
    def on_done(self, result, error) -> None:
        _LIVE.discard(self)
        self.cb(result, error)


class _Job(QRunnable):
    def __init__(self, fn: Callable, sig: _Sig):
        super().__init__()
        self.fn = fn
        self.sig = sig

    def run(self) -> None:
        try:
            r = self.fn()
        except Exception as e:  # noqa: BLE001
            self.sig.done.emit(None, e)
            return
        self.sig.done.emit(r, None)


_LIVE: set = set()


def run_bg(fn: Callable, cb: Callable) -> None:
    """Führt fn im Hintergrund aus und ruft cb(result, error) im UI-Thread auf."""
    sig, recv = _Sig(), _Recv(cb)
    sig.done.connect(recv.on_done)
    recv._sig = sig  # Referenz halten
    _LIVE.add(recv)
    QThreadPool.globalInstance().start(_Job(fn, sig))


def pending_jobs() -> int:
    return len(_LIVE)
