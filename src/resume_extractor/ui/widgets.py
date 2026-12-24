"""Small building blocks shared by the screens."""
from __future__ import annotations

import html
import zlib

from PySide6.QtCore import QByteArray, QEvent, QMimeData, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import theme
from .theme import ICON, T


def label(text: str = "", name: str = "", wrap: bool = True) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)  # file names and resume text are never treated as formatting
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def icon(name: str, size: int = 12, colour: str = "") -> QLabel:
    w = QLabel(ICON[name])
    w.setFont(theme.icon_font(size))
    if colour:
        w.setStyleSheet(f"color: {T[colour]};")
        w.setProperty("tint", colour)
    w.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
    return w


def button(text: str, on_click=None, kind: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    if tip:
        b.setToolTip(tip)
    if on_click:
        b.clicked.connect(lambda *_: on_click())
    return b


def tool(name: str, tip: str, on_click=None) -> QToolButton:
    b = QToolButton()
    b.setText(ICON[name])
    b.setFont(theme.icon_font(12))
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setFocusPolicy(Qt.StrongFocus)
    b.setFixedSize(36, 34)
    if on_click:
        b.clicked.connect(lambda *_: on_click())
    return b


class Pick(QComboBox):
    """A drop-down list with a clear arrow. The wheel scrolls the page instead of changing the choice by accident."""

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setFont(theme.icon_font(8))
        p.setPen(QColor(T["text"] if self.isEnabled() else T["field_line"]))
        p.drawText(self.rect().adjusted(0, 0, -11, 0), Qt.AlignRight | Qt.AlignVCenter, ICON["chevron"])

    def wheelEvent(self, e):
        e.ignore()


def scroller(inner: QWidget) -> QScrollArea:
    a = QScrollArea()
    a.setWidgetResizable(True)
    a.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    a.setWidget(inner)
    return a


def row(*items, gap: int = 8, stretch: int | None = None) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(gap)
    h.setContentsMargins(0, 0, 0, 0)
    for i, x in enumerate(items):
        if x is None:
            h.addStretch(1)
        elif isinstance(x, QWidget):
            h.addWidget(x, 1 if i == stretch else 0)
        else:
            h.addLayout(x, 1 if i == stretch else 0)
    return h


class Card(QFrame):
    def __init__(self, *items, gap: int = 8, pad: int = 20):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setSpacing(gap)
        self.box.setContentsMargins(pad, pad, pad, pad)
        for x in items:
            self.box.addWidget(x) if isinstance(x, QWidget) else self.box.addLayout(x)


def plain_tip(text: str) -> str:
    """Tooltips show text that looks like HTML as HTML, and would load pictures named in it, even from another computer.
    Escaping it first makes any text from a resume or a file name appear exactly as it is."""
    return f'<p style="white-space: pre-wrap">{html.escape(text)}</p>' if text else ""


def copy_safely(text: str) -> None:
    """Copied details stay on this PC: Windows is told to keep them out of clipboard history and cloud sync."""
    m = QMimeData()
    m.setText(text)
    m.setProperty("local_only", True)
    for name, val in (("ExcludeClipboardContentFromMonitorProcessing", b"\0"), ("CanIncludeInClipboardHistory", b"\0\0\0\0"), ("CanUploadToCloudClipboard", b"\0\0\0\0")):
        m.setData(f'application/x-qt-windows-mime;value="{name}"', QByteArray(val))
    QApplication.clipboard().setMimeData(m)


class Banner(QFrame):
    """A message in the page: what happened, and what to do next."""

    def __init__(self, kind: str = "warn"):
        super().__init__()
        self.text = label()
        self.pic = icon("warn", 13)
        self.pic.setAlignment(Qt.AlignTop)
        self.action = button("")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(10)
        h.addWidget(self.pic)
        h.addWidget(self.text, 1)
        h.addWidget(self.action)
        self.action.hide()
        self._go = None
        self.action.clicked.connect(lambda: self._go and self._go())
        self.kind(kind)
        self.hide()

    def kind(self, k: str) -> None:
        self.setObjectName("banner_" + k)
        self.pic.setText(ICON[{"warn": "warn", "bad": "bad", "good": "ok"}[k]])
        for w in (self, self.pic, self.text):  # the colours of the parts depend on the banner's kind
            w.style().unpolish(w)
            w.style().polish(w)

    def say(self, text: str, kind: str = "warn", action: str = "", go=None) -> None:
        self.kind(kind)
        self.text.setText(text)
        self.action.setVisible(bool(action))
        self.action.setText(action)
        self._go = go
        self.show()


class Page(QWidget):
    """A screen: title, one line of help, content, and a bar at the bottom with the one main action."""

    def __init__(self, title: str, help_text: str = ""):
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground)
        self.title = label(title, "h1")
        self.help = label(help_text, "muted")
        self.help.setVisible(bool(help_text))
        self.banner = Banner()
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(28, 22, 28, 20)
        self.box.setSpacing(12)
        for w in (self.title, self.help, self.banner):
            self.box.addWidget(w)

    def shown(self) -> None:
        """Called every time the screen comes up."""


class Empty(QWidget):
    def __init__(self, pic: str, title: str, text: str, action: QPushButton | None = None):
        super().__init__()
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(8)
        i = icon(pic, 30, "accent")
        i.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        t, d = label(title, "h2"), label(text, "muted")
        for w in (i, t, d):
            w.setAlignment(Qt.AlignCenter)
            v.addWidget(w)
        d.setMaximumWidth(460)
        if action:
            v.addSpacing(8)
            v.addWidget(action, 0, Qt.AlignCenter)


class Toast(QFrame):
    """A short note that fades by itself, optionally with Undo."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.text = label(wrap=False)
        self.act = button("Undo")
        self.setLayout(row(self.text, self.act, gap=14))
        self.layout().setContentsMargins(16, 10, 12, 10)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide)
        self._go = None
        self.act.clicked.connect(self._clicked)
        parent.installEventFilter(self)
        self.hide()

    def _clicked(self) -> None:
        self.hide()
        if self._go:
            self._go()

    def say(self, text: str, action: str = "", go=None, seconds: int = 5) -> None:
        self.text.setText(text)
        self.act.setText(action)
        self.act.setVisible(bool(action))
        self._go = go
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self.timer.start(seconds * 1000)

    def _place(self) -> None:
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 24)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize and self.isVisible():
            self._place()
        return False


class Ask(QDialog):
    """A confirmation that names the action on its buttons and starts on the safe one."""

    def __init__(self, parent, title: str, text: str, yes: str, danger: bool = False, no: str = "Cancel", extra: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 18)
        v.setSpacing(12)
        v.addWidget(label(title, "h2"))
        v.addWidget(label(text))
        if extra:
            v.addWidget(extra)
        self.yes = button(yes, self.accept, "danger" if danger else "primary")
        self.no = button(no, self.reject)
        v.addSpacing(6)
        v.addLayout(row(None, self.no, self.yes))
        (self.no if danger else self.yes).setFocus()
        self.no.setDefault(danger)
        self.yes.setDefault(not danger)

    @classmethod
    def confirm(cls, *a, **k) -> bool:
        return cls(*a, **k).exec() == QDialog.Accepted


def to_image(meta: dict, blob: bytes | None) -> QImage | None:
    """Raw pixels only: no picture format from a resume is ever decoded in the main program."""
    if not blob:
        return None
    w, h, ch = int(meta["w"]), int(meta["h"]), int(meta["ch"])
    want = w * h * ch
    d = zlib.decompressobj()
    try:
        raw = d.decompress(blob, want + 1)
    except zlib.error:
        return None
    if len(raw) != want or not (0 < w <= 1600 and 0 < h <= 1600):
        return None
    return QImage(raw, w, h, w * ch, QImage.Format_RGB888 if ch == 3 else QImage.Format_Grayscale8).copy()


class PageView(QScrollArea):
    """Shows one page of a resume and marks where a value came from."""
    zoomed = Signal(float)

    def __init__(self):
        super().__init__()
        self.canvas = _Canvas()
        self.setWidget(self.canvas)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Original page")
        self.zoom = 1.0

    def set_page(self, img: QImage | None, marks: list[tuple[float, float, float, float]]) -> None:
        self.canvas.img, self.canvas.marks = img, marks
        self.fit()
        if marks and img:
            QTimer.singleShot(0, self._reveal)

    def _reveal(self) -> None:
        if self.canvas.marks:
            x0, y0, x1, y1 = self.canvas.marks[0]
            c = self.canvas
            self.ensureVisible(int((x0 + x1) / 2 * c.width()), int((y0 + y1) / 2 * c.height()), 40, self.viewport().height() // 3)

    def fit(self) -> None:
        img = self.canvas.img
        if img is None:
            self.canvas.resize(self.viewport().size())
        else:
            w = max(120, int((self.viewport().width() - 4) * self.zoom))
            self.canvas.resize(w, round(w * img.height() / img.width()))
        self.canvas.update()

    def set_zoom(self, z: float) -> None:
        self.zoom = max(0.5, min(4.0, z))
        self.fit()
        self._reveal()
        self.zoomed.emit(self.zoom)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.set_zoom(self.zoom * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15))
            e.accept()
        else:
            super().wheelEvent(e)


class _Canvas(QWidget):
    def __init__(self):
        super().__init__()
        self.img: QImage | None = None
        self.marks: list = []

    def paintEvent(self, _):
        p = QPainter(self)
        if self.img is None:
            p.setPen(QColor(T["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, "Select a value in the table to see where it came from.")
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(self.rect()), self.img)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        for x0, y0, x1, y1 in self.marks:
            r = QRectF(QPointF(x0 * w - 3, y0 * h - 2), QPointF(x1 * w + 3, y1 * h + 2))
            c = QColor(T["mark"])
            c.setAlpha(95)
            p.setBrush(c)
            p.setPen(QPen(QColor("#B26A00"), 2))
            p.drawRoundedRect(r, 3, 3)
