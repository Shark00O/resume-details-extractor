"""Starts the window. Heavy parts (AI, Excel, PDF) are loaded only when they are first needed."""
from __future__ import annotations

import os
import sys


def main() -> int:
    from PySide6.QtCore import QLockFile, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .. import config
    from . import theme
    from .state import App
    from .window import Window
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    q = QApplication(sys.argv[:1])
    q.setApplicationName(config.APP)
    q.setStyle(theme.Look())
    q.setFont(theme.ui_font())
    ico = config.program_folder() / ("app.ico" if config.frozen() else "assets/app.ico")
    q.setWindowIcon(QIcon(str(ico)))
    folder = config.data_folder()
    folder.mkdir(parents=True, exist_ok=True)
    one = QLockFile(str(folder / "app.lock"))
    one.setStaleLockTime(0)
    if not one.tryLock(300):
        QMessageBox.information(None, config.APP, "The app is already open. Look for it on the taskbar.")
        return 0
    a = App()

    def note(kind, _value, tb):  # an unexpected error: keep where it happened, never the message, which could quote a resume
        while tb and tb.tb_next:
            tb = tb.tb_next
        a.log.write("problem", kind=kind.__name__, where=f"{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}" if tb else "")
        if not config.frozen():
            sys.__excepthook__(kind, _value, tb)
    sys.excepthook = note
    w = Window(a)
    w.show()
    QTimer.singleShot(0, w.begin)
    code = q.exec()
    one.unlock()
    return code
