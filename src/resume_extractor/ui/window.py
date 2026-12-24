"""The main window: navigation, the lock screen, and the thread that ties screens to the batch."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QProcess, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMainWindow, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import config, messages
from ..security.vault import VaultError
from . import theme
from .screens_end import Export, Help, History, Settings
from .screens_start import AddFiles, Processing, SplitCheck, Welcome, plural
from .state import App
from .theme import ICON
from .widgets import Ask, Card, Page, Toast, button, copy_safely, icon, label, row

NAV = [("home", "Welcome", "home"), ("add", "Add files", "add"), ("split", "Split check", "split"), ("process", "Processing", "process"), ("results", "Results", "results"), ("export", "Export", "export"),
       ("history", "History", "history"), ("settings", "Settings", "settings"), ("help", "Help", "help")]


class LockScreen(Page):
    def __init__(self, win):
        super().__init__("")
        self.win = win
        self.title.hide()
        self.wrong = 0
        self.entry = QLineEdit()
        self.entry.setEchoMode(QLineEdit.Password)
        self.entry.setPlaceholderText("Passcode")
        self.entry.setAccessibleName("Passcode")
        self.entry.returnPressed.connect(self._try)
        self.note = label("", "muted")
        self.go = button("Unlock", self._try, "primary")
        i = icon("lock", 26, "accent")
        self.forgot = button("I forgot the passcode", self._forgot)
        c = Card(i, label("Locked", "h2"), label("Enter your passcode to continue.", "muted"), self.entry, self.note, row(self.forgot, None, self.go), gap=12, pad=28)
        c.setMaximumWidth(440)
        self.box.addStretch(1)
        self.box.addWidget(c, 0, Qt.AlignHCenter)
        self.box.addStretch(2)

    def shown(self) -> None:
        self.entry.clear()
        self.note.setText("")
        self.entry.setFocus()

    def _try(self) -> None:
        text = self.entry.text()
        if not text or not self.go.isEnabled():
            return
        self.go.setEnabled(False)
        self.note.setText("Checking...")
        a = self.win.app

        def work():
            return a.vault.check(text) if a.vault.unlocked else a.vault.unlock(text)

        def done(ok, err):
            self.entry.clear()
            if err:
                self.go.setEnabled(True)
                self.note.setText(self.win.key_problem(err))
            elif ok:
                self.wrong = 0
                self.go.setEnabled(True)
                self.win.unlocked()
            else:
                self.wrong += 1
                wait = 0 if self.wrong < 5 else min(300, 15 * 2 ** (self.wrong - 5))
                self.note.setText("That passcode is not right. Try again." if not wait else f"That passcode is not right. You can try again in {plural(wait, 'second')}.")
                QTimer.singleShot(wait * 1000, self, lambda: (self.go.setEnabled(True), self.entry.setFocus()))
        a.later(work, done)

    def _forgot(self) -> None:
        box = QLineEdit()
        box.setPlaceholderText("Type DELETE to confirm")
        box.setAccessibleName("Type DELETE to confirm")
        d = Ask(self, "Start again without the passcode?", "A forgotten passcode cannot be recovered, and without it the data cannot be read by anyone. The only way forward is to delete everything in this app and start again.\n"
                "Your original resumes and saved Excel files are not touched.", "Delete everything", danger=True, no="Go back", extra=box)
        d.yes.setEnabled(False)
        box.textChanged.connect(lambda t: d.yes.setEnabled(t.strip().upper() == "DELETE"))
        if d.exec() == Ask.Accepted:
            self.win.app.erase_all()
            self.win.after_erase()


class Window(QMainWindow):
    def __init__(self, app: App):
        super().__init__()
        self.app = app
        self.setWindowTitle(config.APP)
        self.setMinimumSize(860, 540)
        body = QWidget()
        h = QHBoxLayout(body)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.rail = QFrame()
        self.rail.setObjectName("rail")
        self.rail.setFixedWidth(176)
        rv = QVBoxLayout(self.rail)
        rv.setContentsMargins(10, 16, 10, 12)
        rv.setSpacing(3)
        self.nav: dict[str, QToolButton] = {}
        self.group = QButtonGroup(self)
        for i, (key, text, pic) in enumerate(NAV):
            if key == "history":
                rv.addStretch(1)
            b = QToolButton()
            b.setCheckable(True)
            b.setFocusPolicy(Qt.StrongFocus)
            b.setAccessibleName(text)
            b.setSizePolicy(b.sizePolicy().horizontalPolicy().Expanding, b.sizePolicy().verticalPolicy())
            inner = QHBoxLayout(b)
            inner.setContentsMargins(10, 0, 6, 0)
            inner.setSpacing(10)
            pic_l, text_l = icon(pic, 12), label(text, wrap=False)
            for w in (pic_l, text_l):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            inner.addWidget(pic_l)
            inner.addWidget(text_l, 1)
            b.setMinimumHeight(38)
            b.labels = (pic_l, text_l)
            b.clicked.connect(lambda _=False, k=key: self.go_to(k))
            b.setToolTip(f"{text} ({'F1' if key == 'help' else f'Ctrl+{i + 1}'})")
            self.group.addButton(b)
            self.nav[key] = b
            rv.addWidget(b)
        self.stack = QStackedWidget()
        h.addWidget(self.rail)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(body)
        self.toast = Toast(self)
        self.screens: dict[str, Page] = {}
        self.lock_page = LockScreen(self)
        self.stack.addWidget(self.lock_page)
        self.locked = True
        self.last_input = time.monotonic()
        app.event.connect(self._event)
        app.theme_changed.connect(self.paint_theme)
        app.batch_changed.connect(self.sync_nav)
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: self.paint_theme())
        self.idle = QTimer(self, interval=5000)
        self.idle.timeout.connect(self._idle)
        self.idle.start()
        QApplication.instance().installEventFilter(self)
        QApplication.clipboard().dataChanged.connect(self._keep_copies_local)
        self._keys()
        self.paint_theme()
        self._place()

    # -- look -----------------------------------------------------------------------------------
    def paint_theme(self) -> None:
        t = self.app.settings["theme"]
        dark = t == "dark" or (t == "system" and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        theme.apply(QApplication.instance(), dark)
        for w in self.findChildren(QWidget):
            if c := w.property("tint"):
                w.setStyleSheet(f"color: {theme.T[c]};")
        self._tint_nav()

    def _tint_nav(self) -> None:
        for b in self.nav.values():
            c = theme.T["accent"] if b.isChecked() else theme.T["text"] if b.isEnabled() else theme.T["field_line"]
            for w in b.labels:
                w.setStyleSheet(f"color: {c}; background: transparent;" + (" font-weight: 600;" if b.isChecked() and w is b.labels[1] else ""))

    def _place(self) -> None:
        area = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        g = self.app.settings.get("window")
        if isinstance(g, list) and len(g) == 4 and all(isinstance(x, int) for x in g) and any(s.availableGeometry().intersects(QRect(*g)) for s in QGuiApplication.screens()):
            self.setGeometry(*g)
        else:
            w, h = min(1320, int(area.width() * 0.92)), min(820, int(area.height() * 0.9))
            self.setGeometry(area.x() + (area.width() - w) // 2, area.y() + (area.height() - h) // 2, w, h)

    def _keys(self) -> None:
        def key(k, fn):
            QShortcut(QKeySequence(k), self, lambda: None if self.locked else fn())
        key("Ctrl+N", self.new_batch)
        key("Ctrl+O", self.choose_files)
        key("Ctrl+Shift+O", self.choose_folder)
        for k in ("Ctrl+Return", "Ctrl+Enter"):
            key(k, self._main_button)
        key("Ctrl+P", lambda: self.app.busy and self.screen_of("process")._pause())
        key("Ctrl+E", lambda: self.nav["export"].isEnabled() and self.go_to("export"))
        key("Ctrl+Z", self.app.undo.undo)
        key("Ctrl+Y", self.app.undo.redo)
        key("Ctrl+Shift+Z", self.app.undo.redo)
        key("Ctrl+L", self.lock_now)
        key("F1", lambda: self.go_to("help"))
        for i, (k, _, _) in enumerate(NAV[:8]):
            key(f"Ctrl+{i + 1}", lambda k=k: self.nav[k].isEnabled() and self.go_to(k))

    def _main_button(self) -> None:
        w = self.stack.currentWidget()
        b = getattr(w, "go", None) or getattr(w, "start", None)
        if b and b.isEnabled() and b.isVisible():
            b.click()

    # -- screens --------------------------------------------------------------------------------
    def screen_of(self, key: str) -> Page:
        if key not in self.screens:
            if key == "results":
                from .results import Results
                p = Results(self)
            else:
                p = {"home": Welcome, "add": AddFiles, "split": SplitCheck, "process": Processing, "export": Export, "history": History, "settings": Settings, "help": Help}[key](self)
            self.screens[key] = p
            self.stack.addWidget(p)
        return self.screens[key]

    def go_to(self, key: str) -> None:
        if self.locked:
            return
        p = self.screen_of(key)
        self.stack.setCurrentWidget(p)
        self.nav[key].setChecked(True)
        self.sync_nav()
        p.shown()

    def sync_nav(self) -> None:
        a = self.app
        on = dict.fromkeys(("home", "add", "history", "settings", "help"), not self.locked)
        state, got, pdfs = "", 0, False
        if a.store and a.batch and not self.locked:
            c = a.store.counts(a.batch)
            state, got = a.store.batch_state(a.batch), c["resumes"].get("done", 0) + c["resumes"].get("review", 0)
            pdfs = state == "split"
        on |= {"split": pdfs and not a.busy, "process": bool(state) and state not in ("adding", "added"), "results": got > 0, "export": got > 0}
        for k, b in self.nav.items():
            b.setEnabled(bool(on[k]))
        self._tint_nav()

    # -- opening, locking -----------------------------------------------------------------------
    def key_problem(self, err: Exception) -> str:
        code = getattr(err, "code", "")
        self.app.log.write("key_problem", code=code or type(err).__name__)
        if code == "windows_key":
            return "Windows could not open the key to your data. This happens if the data was copied from another PC or Windows account, or if the Windows password was reset by an administrator."
        return "The file that holds the key to your data is damaged. Without it the data cannot be read. You can only delete it and start again."

    def begin(self) -> None:
        """Runs just after the window appears."""
        a = self.app
        try:
            if a.vault.exists() and a.vault.has_passcode():
                self.stack.setCurrentWidget(self.lock_page)
                self.sync_nav()
                self.lock_page.shown()
                return
            a.open()
        except VaultError as e:
            self.stack.setCurrentWidget(self.lock_page)
            self.sync_nav()
            self.lock_page.note.setText(self.key_problem(e))
            self.lock_page.entry.setEnabled(False)
            self.lock_page.go.setEnabled(False)
            return
        self.unlocked()

    def unlocked(self) -> None:
        self.app.open()
        self.locked = False
        self.last_input = time.monotonic()
        self.go_to("process" if self.app.busy else "home")

    def lock_now(self) -> None:
        a = self.app
        if self.locked or not a.store:
            return
        if not a.vault.has_passcode():
            self.toast.say("Set a passcode in Settings first.")
            return
        self.locked = True
        self.toast.hide()
        for w in QApplication.topLevelWidgets():  # close any open question or menu, which could show details
            if w is not self and w.isVisible():
                w.close()
        for k, p in list(self.screens.items()):  # screens hold personal details, so they are thrown away
            self.stack.removeWidget(p)
            p.setParent(None)
            p.deleteLater()
            del self.screens[k]
        a.lock()
        self.group.setExclusive(False)
        for b in self.nav.values():
            b.setChecked(False)
        self.group.setExclusive(True)
        self.sync_nav()
        self.stack.setCurrentWidget(self.lock_page)
        self.lock_page.shown()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.Wheel):
            self.last_input = time.monotonic()
        return False

    @staticmethod
    def copied_here() -> bool:
        return QApplication.clipboard().ownsClipboard()

    def _keep_copies_local(self) -> None:
        """Anything copied anywhere in the app, also from a text box, is kept out of clipboard history and cloud sync."""
        c = QApplication.clipboard()
        m = c.mimeData()  # None when the clipboard was just emptied
        if m is not None and self.copied_here() and m.hasText() and not m.property("local_only"):
            copy_safely(m.text())

    def _idle(self) -> None:
        a = self.app
        if not self.locked and a.store and time.monotonic() - self.last_input > 60 * int(a.settings["lock_minutes"]) and a.vault.has_passcode():
            self.lock_now()

    def after_erase(self) -> None:
        for k in list(self.screens):
            p = self.screens.pop(k)
            self.stack.removeWidget(p)
            p.setParent(None)
            p.deleteLater()
        self.lock_page.entry.setEnabled(True)
        self.lock_page.go.setEnabled(True)
        self.paint_theme()
        self.unlocked()
        self.toast.say("All data was deleted.")

    # -- batches --------------------------------------------------------------------------------
    def _set_batch(self, bid: int | None) -> None:
        if bid != self.app.batch:
            self.app.undo.clear()
        self.app.batch = bid
        self.app.batch_changed.emit()

    def new_batch(self) -> None:
        a = self.app
        if a.busy:
            self.toast.say("A batch is still being processed. Wait for it to finish, or stop it first.")
            return
        empty = next((b["id"] for b in a.store.batches() if not b["files"]), None)
        self._set_batch(empty or a.store.new_batch(time.strftime("Batch of %d %b %Y, %H:%M")))
        self.go_to("add")

    def open_batch(self, bid: int) -> None:
        a = self.app
        if a.busy and bid != a.batch:
            self.toast.say("Another batch is still being processed. Wait for it to finish, or stop it first.")
            return
        self._set_batch(bid)
        s = a.store.batch_state(bid)
        if s == "adding" and not a.busy:
            a.store.batch_state(bid, "added")
            s = "added"
        if s == "added":
            self.go_to("add")
        elif s == "split" and not a.busy:
            self.go_to("split")
        elif s == "done":
            self.go_to("results")
        else:
            self.go_to("process")
            if not a.busy:
                self.carry_on()

    def carry_on(self) -> None:
        s = self.app.store.batch_state(self.app.batch)
        if s == "split":
            self.go_to("split")
        elif s == "reading":
            self.start_reading()
        else:
            self.start_extracting()

    def choose_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(self, "Choose resumes", "", "Resumes (*.pdf *.docx *.jpg *.jpeg *.png *.zip);;All files (*)")
        if names:
            self.add_paths(names)

    def choose_folder(self) -> None:
        if name := QFileDialog.getExistingDirectory(self, "Choose a folder of resumes"):
            self.add_paths([name])

    def add_paths(self, paths: list[str]) -> None:
        a = self.app
        if a.busy:
            self.toast.say("Please wait until the current step is finished.")
            return
        if not a.batch or a.store.batch_state(a.batch) not in ("adding", "added"):
            self._set_batch(a.store.new_batch(time.strftime("Batch of %d %b %Y, %H:%M")))
        self.go_to("add")
        a.pipeline().add(a.batch, paths)
        self.screens["add"].sync()

    def start_reading(self) -> None:
        a = self.app
        n = a.store.counts(a.batch)["files"].get("new", 0)
        a.store.batch_state(a.batch, "reading")
        a.pipeline().read(a.batch)
        self.screen_of("process").begin("reading", n)
        self.go_to("process")

    def start_extracting(self) -> None:
        a = self.app
        n = a.store.counts(a.batch)["resumes"].get("new", 0)
        a.store.batch_state(a.batch, "extracting")
        a.pipeline().extract(a.batch)
        self.screen_of("process").begin("extracting", n)
        self.go_to("process")

    def show_results(self) -> None:
        self.go_to("results")

    def show_export(self) -> None:
        self.go_to("export")

    def reveal(self, path: Path) -> None:
        QProcess.startDetached(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe"), ["/select,", str(path)])

    # -- news from the batch --------------------------------------------------------------------
    def _event(self, e) -> None:
        a, k, d = self.app, e.kind, e.data
        if k in ("file", "retry", "state", "error", "engine"):
            a.log.write(k, batch=e.batch, **{x: y for x, y in d.items() if x in ("id", "state", "code", "pages", "kind", "device", "seconds", "total", "where")})
        if k == "state" and self.locked:
            QTimer.singleShot(300, self._after_locked_batch)
            return
        if self.locked:
            return
        proc = self.screens.get("process")
        if k == "added" and "add" in self.screens:
            self.screens["add"].append(d)
            self.screens["add"].sync()
        elif k in ("file", "resume") and proc:
            proc.step()
            proc.refresh()
            if k == "resume":
                self.sync_nav()
        elif k == "engine" and proc:
            proc.engine = d["state"]
            proc._clock()
        elif k == "state":
            QTimer.singleShot(60, lambda: self._state(d["state"]))
        elif k == "error":
            QTimer.singleShot(60, lambda: self._error(d["code"]))

    def _after_locked_batch(self) -> None:
        if self.locked and not self.app.busy:
            self.app.lock()

    def _state(self, s: str) -> None:
        a = self.app
        if self.locked or not a.store:
            return
        if a.busy and s in ("added", "split", "ready", "done", "stopped"):  # the batch thread is just finishing
            QTimer.singleShot(60, lambda: self._state(s))
            return
        if s == "added" and "add" in self.screens:
            self.screens["add"].reload()
        elif s == "split":
            self.go_to("split")
        elif s == "ready":
            self.start_extracting()
        elif s in ("done", "stopped") and "process" in self.screens:
            self.screens["process"].refresh()
            if s == "done":
                QApplication.alert(self)
                if self.stack.currentWidget() is self.screens.get("results"):
                    self.screens["results"].load()  # finished resumes and possible duplicates appear without reopening
        self.sync_nav()

    def _error(self, code: str) -> None:
        what, do = messages.ENGINE.get(code, messages.ENGINE["internal"])
        p = self.screen_of("process")
        self.go_to("process")
        p.refresh()
        p.banner.say(f"{what} {do}", "bad", "Continue", self.carry_on)

    def closeEvent(self, e):
        a = self.app
        if a.busy and not Ask.confirm(self, "Close while processing?", "Everything finished so far is saved. You can continue this batch the next time you open the app.", "Close the app", no="Keep going"):
            e.ignore()
            return
        if not self.isMaximized() and not self.isMinimized():
            g = self.geometry()
            a.set("window", [g.x(), g.y(), g.width(), g.height()])
        self.hide()
        a.shutdown()
        e.accept()
