"""Colours, type and spacing in one place. Everything on screen uses these tokens."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPalette, QPen
from PySide6.QtWidgets import QProxyStyle, QStyle

LIGHT = {"bg": "#F6F7F8", "panel": "#FFFFFF", "raised": "#EEF1F3", "line": "#D9DEE2", "text": "#1B2328", "muted": "#56626B", "accent": "#17616F", "accent_hover": "#114E5A",
         "on_accent": "#FFFFFF", "accent_soft": "#DCEDF0", "warn": "#8A5300", "warn_soft": "#FFF0D1", "bad": "#A6262B", "bad_soft": "#FBE4E4", "good": "#216E3E", "good_soft": "#E0F2E6",
         "select": "#CFE6EA", "focus": "#17616F", "field": "#FFFFFF", "field_line": "#84919A", "mark": "#FFC933"}
DARK = {"bg": "#14191C", "panel": "#1C2327", "raised": "#262F34", "line": "#38434A", "text": "#E8EDEF", "muted": "#A7B3BA", "accent": "#7CC7D4", "accent_hover": "#9AD6E0",
        "on_accent": "#0B2328", "accent_soft": "#21414A", "warn": "#F2C063", "warn_soft": "#43361B", "bad": "#FF9C9C", "bad_soft": "#472628", "good": "#86D3A0", "good_soft": "#1F3D2B",
        "select": "#2A4F59", "focus": "#7CC7D4", "field": "#151B1E", "field_line": "#75838B", "mark": "#FFC933"}
T = dict(LIGHT)

# Symbols from the icon font that is part of Windows 10 and 11.
ICON = {"home": "\uE80F", "add": "\uE710", "split": "\uE8C6", "process": "\uE9F5", "results": "\uE8FD", "export": "\uEDE1", "history": "\uE81C", "settings": "\uE713", "help": "\uE897",
        "warn": "\uE7BA", "ok": "\uE73E", "bad": "\uEA39", "file": "\uE8A5", "folder": "\uE8B7", "delete": "\uE74D", "search": "\uE721", "undo": "\uE7A7", "redo": "\uE7A6", "lock": "\uE72E",
        "pause": "\uE769", "play": "\uE768", "stop": "\uE71A", "up": "\uE74A", "down": "\uE74B", "left": "\uE76B", "right": "\uE76C", "shield": "\uEA18", "copy": "\uE8C8", "zoom_in": "\uE8A3", "zoom_out": "\uE71F",
        "edit": "\uE70F", "chevron": "\uE70D", "person": "\uE77B"}


class Look(QProxyStyle):
    """Draws tick boxes that are easy to see in both themes."""

    def __init__(self):
        super().__init__("Fusion")

    def pixelMetric(self, m, opt=None, w=None):
        return 18 if m in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight) else super().pixelMetric(m, opt, w)

    def drawPrimitive(self, el, opt, p, w=None):
        if el not in (QStyle.PE_IndicatorCheckBox, QStyle.PE_IndicatorItemViewItemCheck):
            super().drawPrimitive(el, opt, p, w)
            return
        on = bool(opt.state & QStyle.State_On)
        s = min(17.0, opt.rect.width() - 1.0, opt.rect.height() - 1.0)
        c = QRectF(opt.rect).center()
        r = QRectF(c.x() - s / 2, c.y() - s / 2, s, s)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["accent"] if on else T["field_line"]), 1.5))
        p.setBrush(QColor(T["accent"] if on else T["field"]))
        p.drawRoundedRect(r, 4, 4)
        if on:
            p.setPen(QPen(QColor(T["on_accent"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(r.x() + s * x, r.y() + s * y) for x, y in ((0.25, 0.52), (0.43, 0.70), (0.76, 0.32))])
        p.restore()


def icon_font(size: int = 12) -> QFont:
    fams = QFontDatabase.families()
    f = QFont("Segoe Fluent Icons" if "Segoe Fluent Icons" in fams else "Segoe MDL2 Assets")
    f.setPointSize(size)
    return f


def ui_font() -> QFont:
    fams = QFontDatabase.families()
    f = QFont(next((x for x in ("Segoe UI Variable Text", "Segoe UI") if x in fams), "Segoe UI"))
    f.setPointSizeF(10)
    return f


def apply(app, dark: bool) -> None:
    T.clear()
    T.update(DARK if dark else LIGHT)
    p = QPalette()
    for role, k in ((QPalette.Window, "bg"), (QPalette.Base, "panel"), (QPalette.AlternateBase, "raised"), (QPalette.Text, "text"), (QPalette.WindowText, "text"), (QPalette.Button, "panel"),
                    (QPalette.ButtonText, "text"), (QPalette.Highlight, "select"), (QPalette.HighlightedText, "text"), (QPalette.ToolTipBase, "raised"), (QPalette.ToolTipText, "text"),
                    (QPalette.PlaceholderText, "muted"), (QPalette.Link, "accent")):
        p.setColor(role, QColor(T[k]))
    app.setPalette(p)
    app.setStyleSheet(qss())


def qss() -> str:
    return """
* { outline: 0; }
QWidget { color: %(text)s; }
QMainWindow, #page, QDialog { background: %(bg)s; }
#rail { background: %(panel)s; border-right: 1px solid %(line)s; }
#rail QToolButton { border: 2px solid transparent; border-radius: 8px; padding: 8px 10px; text-align: left; color: %(muted)s; }
#rail QToolButton:hover { background: %(raised)s; color: %(text)s; }
#rail QToolButton:checked { background: %(accent_soft)s; color: %(accent)s; font-weight: 600; }
#rail QToolButton:focus { border-color: %(focus)s; }
#rail QToolButton:disabled { color: %(line)s; }
#h1 { font-size: 22pt; font-weight: 600; }
#h2 { font-size: 13pt; font-weight: 600; }
#muted { color: %(muted)s; }
#num { font-size: 20pt; font-weight: 600; }
#card { background: %(panel)s; border: 1px solid %(line)s; border-radius: 10px; }
#banner_warn { background: %(warn_soft)s; border-radius: 8px; } #banner_warn QLabel { color: %(warn)s; }
#banner_bad { background: %(bad_soft)s; border-radius: 8px; } #banner_bad QLabel { color: %(bad)s; }
#banner_good { background: %(good_soft)s; border-radius: 8px; } #banner_good QLabel { color: %(good)s; }
#drop { background: %(panel)s; border: 2px dashed %(field_line)s; border-radius: 12px; }
#drop[over="true"] { background: %(accent_soft)s; border-color: %(accent)s; }
QPushButton { background: %(panel)s; border: 1px solid %(field_line)s; border-radius: 7px; padding: 7px 16px; min-height: 18px; }
QPushButton:hover { background: %(raised)s; }
QPushButton:focus { border: 2px solid %(focus)s; padding: 6px 15px; }
QPushButton:disabled { color: %(muted)s; background: %(raised)s; border-color: %(line)s; }
QPushButton#primary { background: %(accent)s; color: %(on_accent)s; border: 1px solid %(accent)s; font-weight: 600; padding: 9px 22px; }
QPushButton#primary:hover { background: %(accent_hover)s; }
QPushButton#primary:focus { border: 2px solid %(text)s; padding: 8px 21px; }
QPushButton#primary:disabled { background: %(raised)s; color: %(muted)s; border-color: %(line)s; }
QPushButton#danger { color: %(bad)s; border-color: %(bad)s; }
QPushButton#danger:hover { background: %(bad_soft)s; }
QPushButton#chip { border-radius: 14px; padding: 4px 12px; border-color: %(line)s; }
QPushButton#chip:checked { background: %(accent_soft)s; color: %(accent)s; border-color: %(accent)s; }
QPushButton#chip:focus { border: 2px solid %(focus)s; padding: 3px 11px; }
QToolButton { border: 2px solid transparent; border-radius: 6px; padding: 5px; }
QToolButton:hover { background: %(raised)s; }
QToolButton:focus { border-color: %(focus)s; }
QToolButton:disabled { color: %(field_line)s; }
QLineEdit, QComboBox { background: %(field)s; border: 1px solid %(field_line)s; border-radius: 6px; padding: 6px 9px; min-height: 18px; selection-background-color: %(accent)s; selection-color: %(on_accent)s; }
QLineEdit:focus, QComboBox:focus { border: 2px solid %(focus)s; padding: 5px 8px; }
QComboBox { padding-right: 30px; } QComboBox:focus { padding-right: 29px; }
QComboBox::drop-down { border: 0; width: 28px; } QComboBox::down-arrow { image: none; }
QComboBox QAbstractItemView { background: %(panel)s; border: 1px solid %(line)s; selection-background-color: %(select)s; selection-color: %(text)s; }
QCheckBox { spacing: 8px; padding: 3px; border: 2px solid transparent; border-radius: 5px; }
QCheckBox:focus { border-color: %(focus)s; }
QTableView, QTableWidget, QListView, QListWidget { background: %(panel)s; border: 1px solid %(line)s; border-radius: 8px; gridline-color: %(line)s; selection-background-color: %(select)s; selection-color: %(text)s; }
QTableView::item { padding: 0 7px; }
QListWidget::item { padding: 4px 3px; }
QTableView:focus, QListView:focus { border: 2px solid %(focus)s; }
QTableView QLineEdit { border-radius: 0; padding: 2px 5px; min-height: 0; }
QHeaderView { background: %(raised)s; }
QHeaderView::section { background: %(raised)s; color: %(muted)s; border: 0; border-right: 1px solid %(line)s; border-bottom: 1px solid %(line)s; padding: 7px 8px; font-weight: 600; }
QTableCornerButton::section { background: %(raised)s; border: 0; }
QProgressBar { background: %(raised)s; border: 0; border-radius: 5px; max-height: 10px; min-height: 10px; }
QProgressBar::chunk { background: %(accent)s; border-radius: 5px; }
QTabBar::tab { padding: 7px 14px; border: 0; border-bottom: 3px solid transparent; color: %(muted)s; }
QTabBar::tab:selected { color: %(accent)s; border-bottom-color: %(accent)s; font-weight: 600; }
QTabBar::tab:focus { background: %(raised)s; }
QTabWidget::pane { border: 0; }
QScrollArea { border: 0; background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; } QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle { background: %(field_line)s; border-radius: 4px; margin: 2px; min-height: 32px; min-width: 32px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QSplitter::handle { background: %(line)s; }
QToolTip { background: %(raised)s; color: %(text)s; border: 1px solid %(line)s; padding: 5px; }
#toast { background: %(text)s; border-radius: 9px; } #toast QLabel { color: %(bg)s; } #toast QPushButton { background: transparent; color: %(bg)s; border: 1px solid %(bg)s; padding: 4px 12px; }
""" % T


def contrast(a: str, b: str) -> float:
    def lum(c: str) -> float:
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)
