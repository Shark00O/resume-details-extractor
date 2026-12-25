"""Export, History, Settings and Help."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget)

from .. import config, fields
from .screens_start import cell, plural, table
from .state import REGIONS
from .widgets import Ask, Banner, Card, Empty, Page, Pick, button, label, row, scroller, tool


class Export(Page):
    def __init__(self, win):
        super().__init__("Export to Excel", "Choose the columns. Untick to leave one out, double-click to rename it, and use the arrows to change the order.")
        self.win = win
        self.cols = QListWidget()
        self.cols.setAccessibleName("Columns")
        self.cols.itemChanged.connect(lambda _: self._save())
        self.up, self.down = tool("up", "Move up (Alt+Up)", lambda: self._move(-1)), tool("down", "Move down (Alt+Down)", lambda: self._move(1))
        self.rename = button("Rename", lambda: self.cols.currentItem() and self.cols.editItem(self.cols.currentItem()), tip="F2")
        self.reset = button("Reset", self._reset)
        left = Card(row(label("Columns", "h2", wrap=False), None, self.up, self.down), self.cols, row(self.rename, self.reset, None))
        left.box.setStretch(1, 1)
        self.protect = QCheckBox("Protect the file with a password")
        self.protect.toggled.connect(self._sync)
        self.p1, self.p2 = QLineEdit(), QLineEdit()
        for p, t in ((self.p1, "Password (at least 8 characters)"), (self.p2, "Repeat the password")):
            p.setEchoMode(QLineEdit.Password)
            p.setPlaceholderText(t)
            p.setAccessibleName(t)
            p.textChanged.connect(self._sync)
        self.pw_note = label("", "muted")
        self.warn = Banner("warn")
        self.summary = label("", "muted")
        right = Card(label("File", "h2"), self.summary, self.protect, self.p1, self.p2, self.pw_note, self.warn, gap=10)
        right.box.addStretch(1)
        h = row(left, scroller(right), gap=14)
        h.setStretch(0, 1)
        h.setStretch(1, 1)
        self.box.addLayout(h, 1)
        self.go = button("Save Excel file", self._export, "primary", "Ctrl+Enter")
        self.box.addLayout(row(None, self.go))

    def shown(self) -> None:
        self.banner.hide()
        a = self.win.app
        c = a.store.counts(a.batch)["resumes"] if a.batch else {}
        ready, look, wait = c.get("done", 0) + c.get("review", 0), c.get("review", 0), c.get("new", 0)
        self.ready = ready
        self.summary.setText(f"{plural(ready, 'resume')} will be exported" + (f". {look:,} still need a look; they are listed on the Needs Review sheet" if look else "") + (f". {wait:,} are not processed yet" if wait else "") + ".")
        self._fill(a.columns)
        self._sync()

    def _fill(self, cols: list[dict], at: int = 0) -> None:
        self.cols.blockSignals(True)
        self.cols.clear()
        for c in cols:
            i = QListWidgetItem(c["name"])
            i.setFlags(i.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            i.setCheckState(Qt.Checked if c["on"] else Qt.Unchecked)
            i.setData(Qt.UserRole, c["key"])
            i.setToolTip(fields.NAMES[c["key"]])
            self.cols.addItem(i)
        self.cols.setCurrentRow(at)
        self.cols.blockSignals(False)

    def _read(self) -> list[dict]:
        out = []
        for n in range(self.cols.count()):
            i = self.cols.item(n)
            out.append({"key": i.data(Qt.UserRole), "name": i.text().strip()[:60] or fields.NAMES[i.data(Qt.UserRole)], "on": i.checkState() == Qt.Checked})
        return out

    def _save(self) -> None:
        self.win.app.set("columns", self._read())
        self._sync()

    def _move(self, d: int) -> None:
        r = self.cols.currentRow()
        if 0 <= r + d < self.cols.count():
            cols = self._read()
            cols.insert(r + d, cols.pop(r))
            self._fill(cols, r + d)
            self._save()

    def _reset(self) -> None:
        self._fill(fields.columns(None))
        self._save()

    def _sync(self) -> None:
        on = self.protect.isChecked()
        for w in (self.p1, self.p2, self.pw_note):
            w.setVisible(on)
        a, b = self.p1.text(), self.p2.text()
        ok = not on or (len(a) >= 8 and a == b)
        self.pw_note.setText("Use at least 8 characters." if len(a) < 8 else "The two passwords are different." if a != b else "Keep this password safe. It cannot be recovered.")
        if on:
            self.warn.say("The file will be encrypted. Excel asks for the password when it is opened.", "good")
        else:
            self.warn.say("A normal Excel file is not encrypted. Anyone who gets the file can read these personal details.", "warn")
        self.go.setEnabled(ok and getattr(self, "ready", 0) > 0 and any(c["on"] for c in self._read()))

    def _export(self) -> None:
        a = self.win.app
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        from ..export import excel
        first = excel.free_path(Path(folder) / f"Resume details {time.strftime('%Y-%m-%d')}.xlsx")
        name, _ = QFileDialog.getSaveFileName(self, "Save Excel file", str(first), "Excel file (*.xlsx)", options=QFileDialog.DontConfirmOverwrite)
        if name:
            self.save_to(Path(name))

    def save_to(self, path: Path) -> None:
        a, cols, pw = self.win.app, self._read(), self.p1.text() if self.protect.isChecked() else None
        path = path if path.suffix.lower() == ".xlsx" else path.with_name(path.name + ".xlsx")
        self.go.setEnabled(False)
        self.go.setText("Saving...")

        def work():
            from ..export import excel
            return excel.save(excel.build(a.store.resumes(a.batch), a.store.files(a.batch), cols), path, pw)

        def done(out, err):
            self.go.setText("Save Excel file")
            self.p1.clear()
            self.p2.clear()
            self._sync()
            if err:
                a.log.write("export_failed", kind=type(err).__name__)
                self.banner.say("The file could not be saved. Check that the folder still exists, that you may write to it and that the disk is not full, then try again.", "bad")
            else:
                a.log.write("exported", locked=bool(pw))
                self.banner.say(f"Saved as {out.name}" + (" (a file with the first name already existed, so it was not overwritten)" if out.name != path.name else "") + ".", "good", "Show in folder", lambda: self.win.reveal(out))
        a.later(work, done)


class History(Page):
    def __init__(self, win):
        super().__init__("History", "Past batches are kept encrypted on this PC until you delete them, or until the auto-delete time in Settings.")
        self.win = win
        self.table = table(["Batch", "Started", "Files", "Resumes", "Skipped", "Status"], 0)
        self.table.setAccessibleName("Past batches")
        self.table.doubleClicked.connect(lambda _: self._open())
        self.table.itemSelectionChanged.connect(self._sync)
        self.empty = Empty("history", "No batches yet", "When you process resumes, each batch is listed here so you can open it again.", button("Start a new batch", win.new_batch))
        self.box.addWidget(self.empty, 1)
        self.box.addWidget(self.table, 1)
        self.delete, self.go = button("Delete batch", self._delete, "danger", "Delete"), button("Open batch", self._open, "primary")
        self.box.addLayout(row(self.delete, None, self.go))
        self.ids: list[int] = []

    def shown(self) -> None:
        bs = self.win.app.store.batches()
        self.ids = [b["id"] for b in bs]
        self.table.setRowCount(len(bs))
        word = {"done": "Finished"}
        for r, b in enumerate(bs):
            for c, v in enumerate((b["info"].get("name", ""), time.strftime("%d %b %Y, %H:%M", time.localtime(b["created"])), f"{b['files']:,}", f"{b['resumes']:,}", f"{b['failed']:,}", word.get(b["state"], "Not finished"))):
                self.table.setItem(r, c, cell(v))
        self.table.setVisible(bool(bs))
        self.empty.setVisible(not bs)
        self.delete.setVisible(bool(bs))
        self.go.setVisible(bool(bs))
        if bs:
            self.table.selectRow(0)
        self._sync()

    def _current(self) -> int | None:
        r = self.table.currentRow()
        return self.ids[r] if 0 <= r < len(self.ids) else None

    def _sync(self) -> None:
        a, cur = self.win.app, self._current()
        self.go.setEnabled(cur is not None)
        self.delete.setEnabled(cur is not None and not (a.busy and cur == a.batch))

    def _open(self) -> None:
        if (b := self._current()) is not None:
            self.win.open_batch(b)

    def _delete(self) -> None:
        b = self._current()
        a = self.win.app
        if b is None or (a.busy and b == a.batch):
            return
        n = self.table.item(self.table.currentRow(), 3).text()
        if Ask.confirm(self, "Delete this batch?", f"Its {n} resumes and all edits will be deleted from this app for good. This cannot be undone. Your original files and any Excel files you saved are not touched.", "Delete batch", danger=True, no="Keep it"):
            if b == a.batch:
                a.batch = None
                a.undo.clear()
                a.batch_changed.emit()
            a.later(lambda: a.store.delete_batch(b), lambda *_: (self.shown(), self.win.toast.say("Batch deleted.")))


class Settings(Page):
    def __init__(self, win):
        super().__init__("Settings")
        self.win, a = win, win.app
        inner = QWidget()
        area = scroller(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(14)

        def pick(key, options):
            c = Pick()
            for val, text in options:
                c.addItem(text, val)
            c.setCurrentIndex(max(0, c.findData(a.settings[key])))
            c.currentIndexChanged.connect(lambda _: a.set(key, c.currentData()))
            return c

        def form(title, rows, note=""):
            f = QFormLayout()
            f.setHorizontalSpacing(24)
            f.setVerticalSpacing(10)
            f.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
            for t, w in rows:
                lb = label(t, wrap=False)
                f.addRow(lb, w)
                if isinstance(w, QWidget):
                    lb.setBuddy(w)
                    w.setAccessibleName(t)
            c = Card(label(title, "h2"), f, gap=12)
            if note:
                c.box.addWidget(label(note, "muted"))
            v.addWidget(c)
            return c
        self.theme = pick("theme", [("system", "Same as Windows"), ("light", "Light"), ("dark", "Dark")])
        self.theme.currentIndexChanged.connect(lambda _: a.theme_changed.emit())
        form("Appearance", [("Theme", self.theme)])
        form("Reading", [("Phone numbers without a country code are from", pick("region", REGIONS)), ("How to read resumes", pick("device", [("auto", "Automatic (recommended)"), ("quick", "Quick, without AI"), ("gpu", "AI on the graphics card"), ("cpu", "AI on the processor (slow)")]))],
             "Quick mode is light and works on any PC. The AI is slower and needs the optional AI model, but copes better with unusual layouts. "
             "Automatic uses the AI only when the model is installed and the PC has a graphics card with at least 6 GB.\n"
             + ("The AI model is installed. " if config.model_path().exists() else "The AI model is not installed. To add it, run the installer again with the model file beside it. ") + "Changes apply to the next batch.")
        self.pw_state = label("")
        self.pw_set, self.pw_off = button("Set a passcode", self._set_pass), button("Remove passcode", self._drop_pass)
        self.lock_min = pick("lock_minutes", [(1, "1 minute"), *((n, f"{n} minutes") for n in (2, 5, 10, 15, 30, 60))])
        c = form("App passcode (optional)", [("Lock after no activity for", self.lock_min)],
                 "Your data is always encrypted for your Windows account. A passcode adds a second lock, useful on a shared or unlocked PC.\n"
                 "If you forget the passcode, nobody can recover the data in this app, not even us. You could only delete everything and start again. Your original resumes and saved Excel files are not affected.")
        c.box.insertWidget(1, self.pw_state)
        c.box.insertLayout(2, row(self.pw_set, self.pw_off, None))
        form("Your data", [("Delete old batches automatically", pick("auto_delete_days", [(0, "Never"), (7, "After 7 days"), (30, "After 30 days"), (90, "After 90 days"), (180, "After 180 days")]))],
             "Old batches are deleted for good the next time the app opens. Saved Excel files are not affected.")
        self.wipe = button("Delete all data", self._wipe, "danger")
        v.addWidget(Card(label("Delete all data", "h2"), label("Deletes every batch, edit and setting in this app, together with the encryption key. This cannot be undone.", "muted"), row(self.wipe, None)))
        v.addStretch(1)
        self.box.addWidget(area, 1)

    def shown(self) -> None:
        on = self.win.app.vault.has_passcode()
        self.pw_state.setText("A passcode is set." if on else "No passcode is set.")
        self.pw_set.setText("Change passcode" if on else "Set a passcode")
        self.pw_off.setVisible(on)
        self.lock_min.setEnabled(on)

    def _ask_pass(self, title: str, yes: str, old: bool, new: bool) -> tuple[str, str] | None:
        box = QWidget()
        f = QVBoxLayout(box)
        f.setContentsMargins(0, 0, 0, 0)
        edits = {}
        for k, t, show in (("old", "Current passcode", old), ("a", "New passcode (6 or more characters)", new), ("b", "Repeat the new passcode", new)):
            if show:
                e = QLineEdit()
                e.setEchoMode(QLineEdit.Password)
                e.setPlaceholderText(t)
                e.setAccessibleName(t)
                f.addWidget(e)
                edits[k] = e
        note = label("", "muted")
        f.addWidget(note)
        sure = QCheckBox("I understand that a forgotten passcode cannot be recovered")
        if new:
            f.addWidget(sure)
        d = Ask(self, title, "The passcode is asked for when the app opens and after a period without activity." if new else "The data stays encrypted for your Windows account.", yes, extra=box)

        def check():
            a, b = (edits[k].text() if k in edits else "" for k in ("a", "b"))
            note.setText("" if not new or not a else "Use at least 6 characters." if len(a) < 6 else "The two passcodes are different." if a != b else "")
            d.yes.setEnabled((not new or (len(a) >= 6 and a == b and sure.isChecked())) and (not old or bool(edits["old"].text())))
        for e in edits.values():
            e.textChanged.connect(check)
        sure.toggled.connect(check)
        check()
        next(iter(edits.values())).setFocus()
        if d.exec() != Ask.Accepted:
            return None
        return edits["old"].text() if old else "", edits["a"].text() if new else ""

    def _set_pass(self) -> None:
        v = self.win.app.vault
        had = v.has_passcode()
        got = self._ask_pass("Change passcode" if had else "Set a passcode", "Save passcode", had, True)
        if got:
            self._apply(got[0] if had else None, lambda: v.set_passcode(got[1]), "Passcode saved.")

    def _drop_pass(self) -> None:
        got = self._ask_pass("Remove passcode", "Remove passcode", True, False)
        if got:
            self._apply(got[0], self.win.app.vault.remove_passcode, "Passcode removed.")

    def _apply(self, old: str | None, change, said: str) -> None:
        v = self.win.app.vault

        def work():
            if old is not None and not v.check(old):
                return False
            change()
            return True
        self.win.app.later(work, lambda ok, err: (self.shown(), self.win.toast.say(said if ok else "That is not the current passcode. Nothing was changed.")))

    def _wipe(self) -> None:
        a = self.win.app
        box = QWidget()
        f = QVBoxLayout(box)
        f.setContentsMargins(0, 0, 0, 0)
        e = QLineEdit()
        e.setPlaceholderText("Type DELETE to confirm")
        e.setAccessibleName("Type DELETE to confirm")
        f.addWidget(e)
        d = Ask(self, "Delete all data?", "Every batch, edit and setting in this app will be deleted, and so will the key that protects them. This cannot be undone.\nYour original resumes and saved Excel files are not touched.", "Delete everything", danger=True, no="Keep my data", extra=box)
        d.yes.setEnabled(False)
        e.textChanged.connect(lambda t: d.yes.setEnabled(t.strip().upper() == "DELETE"))
        e.setFocus()
        if d.exec() == Ask.Accepted:
            a.erase_all()
            self.win.after_erase()


HELP = [
    ("Getting started", "Press Start a new batch, drop your resumes in and press Read files. When processing is finished, check anything marked with a warning sign, then export to Excel."),
    ("What the warning sign means", "The app checks every value against the resume. If it cannot find the exact text, or something looks odd, it marks the value and tells you why. Click a value to see where it came from. If it is right, press Ctrl+K or \u201cMark as checked\u201d. If it is wrong, double-click it and type."),
    ("Empty cells", "The app never guesses. If something is not printed in the resume, the cell stays empty."),
    ("Quick mode and the AI", "Quick mode reads resumes with rules. It is light, fast and needs no AI model or graphics card. If the optional AI model is installed and your PC has a graphics card with at least 6 GB, the app uses the AI instead, which copes better with unusual layouts. You can choose in Settings."),
    ("Several resumes in one PDF", "The app finds where each resume starts and asks you to check. You can start or join a resume at any page."),
    ("Skipped files", "Damaged, locked or unsupported files are skipped and listed with the reason. They never stop the rest, and they appear in the Processing Log sheet."),
    ("Total experience", "Worked out from the job dates. Jobs that overlap are counted once. \u201cPresent\u201d means the month the resume was processed."),
    ("Privacy", "Everything happens on this PC. The app has no internet connection, sends nothing and checks for nothing. Its data is encrypted for your Windows account. An Excel file you export is outside the app: protect it with a password if you share it."),
    ("Updates", "The app never updates itself. To update, run a newer installer. Your data is kept."),
]
KEYS = [("Ctrl+N", "New batch"), ("Ctrl+O / Ctrl+Shift+O", "Choose files / a folder"), ("Ctrl+Enter", "The main button of the screen"), ("Ctrl+P", "Pause or continue"), ("Ctrl+F", "Search the results"),
        ("F2 or Enter", "Edit a cell"), ("Ctrl+K", "Mark a value as checked"), ("F8", "Go to the next value that needs a look"), ("Ctrl+Z / Ctrl+Y", "Undo / redo"), ("Ctrl+E", "Export"),
        ("Ctrl + mouse wheel", "Zoom the page"), ("Ctrl+L", "Lock now (with a passcode)"), ("Ctrl+1 to Ctrl+8", "Go to a screen"), ("F1", "Help")]


class Help(Page):
    def __init__(self, win):
        super().__init__("Help")
        inner = QWidget()
        area = scroller(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(12)
        for t, d in HELP:
            v.addWidget(Card(label(t, "h2"), label(d), gap=6, pad=18))
        f = QFormLayout()
        f.setHorizontalSpacing(28)
        f.setVerticalSpacing(6)
        for k, d in KEYS:
            f.addRow(label(k, "muted", wrap=False), label(d))
        v.addWidget(Card(label("Keyboard shortcuts", "h2"), f, gap=10, pad=18))
        v.addWidget(Card(label("About", "h2"), label(f"{config.APP} {config.VERSION}\nOptional AI model: Qwen3.5-4B ({config.MODEL_LICENCE}), running on this PC through llama.cpp.\nLicences of all parts are in the \u201clicences\u201d folder next to the program."), gap=6, pad=18))
        v.addStretch(1)
        area.setFocusPolicy(Qt.StrongFocus)
        self.area = area
        self.box.addWidget(area, 1)

    def shown(self) -> None:
        self.area.setFocus()
