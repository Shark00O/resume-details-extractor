"""Welcome, Add Files, Split Check and Processing."""
from __future__ import annotations

import time

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QHeaderView, QListView, QProgressBar, QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import messages
from . import theme
from .theme import ICON, T
from .widgets import Ask, Banner, Card, Empty, Page, Pick, button, icon, label, plain_tip, row, to_image, tool

UNFINISHED = {"adding", "added", "reading", "split", "ready", "extracting"}


def size_text(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, n // 1024)} KB" if n else ""


def plural(n: int, one: str, many: str = "") -> str:
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def table(heads: list[str], stretch: int) -> QTableWidget:
    t = QTableWidget(0, len(heads))
    t.setHorizontalHeaderLabels(heads)
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setShowGrid(False)
    t.setTabKeyNavigation(False)
    t.setWordWrap(False)
    t.verticalHeader().setDefaultSectionSize(34)
    h = t.horizontalHeader()
    h.setHighlightSections(False)
    h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for i in range(len(heads)):
        h.setSectionResizeMode(i, QHeaderView.Stretch if i == stretch else QHeaderView.ResizeToContents)
    return t


def cell(text: str, colour: str = "", tip: str = "") -> QTableWidgetItem:
    i = QTableWidgetItem(text)
    if colour:
        i.setForeground(QColor(T[colour]))
    if tip:
        i.setToolTip(plain_tip(tip))
    return i


class Welcome(Page):
    def __init__(self, win):
        super().__init__("Turn resumes into one clean Excel file", "Add a pile of resumes, check anything doubtful, and export. Everything stays on this PC: the app has no internet connection at all.")
        self.win = win
        self.box.addWidget(self.banner)
        steps = [("add", "1. Add", "PDF, Word, JPG, PNG, folders and ZIP files."), ("process", "2. Read", "Text, scans and tables are read on this PC."),
                 ("results", "3. Check", "Doubtful values are marked. Click one to see it on the page."), ("export", "4. Export", "One Excel file with everything in columns.")]
        cards = row(gap=12)
        for i, t, d in steps:
            c = Card(icon(i, 20, "accent"), label(t, "h2"), label(d, "muted"), gap=6, pad=18)
            c.box.addStretch(1)
            cards.addWidget(c, 1)
        self.box.addSpacing(6)
        self.box.addLayout(cards)
        self.box.addStretch(1)
        self.start = button("Start a new batch", win.new_batch, "primary", "Ctrl+N")
        self.box.addLayout(row(None, self.start))

    def shown(self) -> None:
        self.banner.hide()
        app = self.win.app
        if app.store and not app.busy:
            b = next((b for b in app.store.batches() if b["state"] in UNFINISHED and b["files"]), None)
            if b:
                when = time.strftime("%d %B, %H:%M", time.localtime(b["created"]))
                self.banner.say(f"The batch from {when} ({plural(b['files'], 'file')}) is not finished. Your work is saved.", "warn", "Continue it", lambda: self.win.open_batch(b["id"]))
        self.start.setFocus()


class Drop(QFrame):
    dropped = Signal(list)

    def __init__(self, win):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(140)
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(8)
        i = icon("add", 22, "accent")
        i.setSizePolicy(i.sizePolicy().horizontalPolicy().Preferred, i.sizePolicy().verticalPolicy())
        for w in (i, label("Drop resumes, folders or ZIP files here", "h2", wrap=False)):
            w.setAlignment(Qt.AlignCenter)
            v.addWidget(w)
        self.files, self.folder = button("Choose files", win.choose_files, tip="Ctrl+O"), button("Choose a folder", win.choose_folder, tip="Ctrl+Shift+O")
        v.addLayout(row(None, self.files, self.folder, None))

    def _mark(self, on: bool) -> None:
        self.setProperty("over", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self._mark(True)

    def dragLeaveEvent(self, _):
        self._mark(False)

    def dropEvent(self, e):
        self._mark(False)
        e.acceptProposedAction()
        self.dropped.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])


class AddFiles(Page):
    def __init__(self, win):
        super().__init__("Add files", "PDF, Word (.docx), JPG and PNG. Folders and ZIP files are opened for you. The original files are never changed.")
        self.win = win
        self.drop = Drop(win)
        self.drop.dropped.connect(win.add_paths)
        self.box.addWidget(self.drop)
        self.count = label("", "muted", wrap=False)
        self.remove = button("Remove selected", self._remove, tip="Delete")
        self.box.addLayout(row(self.count, None, self.remove))
        self.table = table(["File", "Type", "Size", "Status"], 0)
        self.table.setAccessibleName("Files to read")
        self.box.addWidget(self.table, 1)
        self.go = button("Read files", win.start_reading, "primary", "Ctrl+Enter")
        self.box.addLayout(row(None, self.go))
        self.ids: list[int] = []
        self.good = 0

    def shown(self) -> None:
        self.reload()

    def reload(self) -> None:
        self.table.setRowCount(0)
        self.ids, self.good = [], 0
        a = self.win.app
        if a.store and a.batch:
            self.table.setUpdatesEnabled(False)
            for f in a.store.files(a.batch):
                self.append({"id": f["id"], "name": f["info"]["name"], "from": f["info"].get("zip", ""), "kind": f["kind"], "size": f["size"], "code": f["code"]})
            self.table.setUpdatesEnabled(True)
        self.sync()

    def append(self, d: dict) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.ids.append(d["id"])
        bad = bool(d["code"])
        self.good += not bad
        why = messages.file_text(d["code"]) if bad else ""
        self.table.setItem(r, 0, cell(d["name"] + (f"   (in {d['from']})" if d["from"] else ""), tip=d["name"]))
        self.table.setItem(r, 1, cell(d["kind"].upper() if d["kind"] != "other" else ""))
        self.table.setItem(r, 2, cell(size_text(d["size"])))
        self.table.setItem(r, 3, cell("Skipped: " + messages.FILE.get(d["code"], ("",))[0] if bad else "Ready", "bad" if bad else "good", why))

    def sync(self) -> None:
        n, busy = self.table.rowCount(), self.win.app.busy
        bad = n - self.good
        self.count.setText((plural(self.good, "file") + " ready" + (f", {bad:,} skipped" if bad else "") if n else "No files yet") + ("  -  adding..." if busy else ""))
        self.go.setEnabled(self.good > 0 and not busy)
        self.go.setText(f"Read {plural(self.good, 'file')}" if self.good else "Read files")
        self.remove.setEnabled(n > 0 and not busy)
        self.table.setVisible(n > 0)
        self.drop.setMaximumHeight(170 if n else 16777215)

    def _remove(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            self.win.toast.say("Select the files to remove first.")
            return
        for r in rows:
            self.win.app.store.remove_file(self.ids[r])
        self.reload()
        self.win.toast.say(f"{plural(len(rows), 'file')} removed from this batch. The originals were not touched.")


THUMB = 132


class PagesModel(QAbstractListModel):
    def __init__(self, store, f: dict, starts: list[int]):
        super().__init__()
        self.store, self.f, self.starts = store, f, set(starts) | {0}
        self.unsure = set(f["info"].get("unsure", []))
        self.pics: dict[int, QPixmap] = {}
        self.metas = {t["i"]: {k: t[k] for k in ("w", "h", "ch")} for t in store.page_texts(f["id"])}

    def rowCount(self, _=QModelIndex()):
        return self.f["pages"]

    def number(self, i: int) -> tuple[int, int]:
        before = [s for s in sorted(self.starts) if s <= i]
        return len(before), i - before[-1] + 1

    def data(self, ix, role=Qt.DisplayRole):
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            n, p = self.number(ix.row())
            return f"Page {ix.row() + 1}. Resume {n}, page {p}." + (" A new resume starts here." if p == 1 else "") + (" Please check this one." if ix.row() in self.unsure else "")
        return None

    def toggle(self, i: int) -> None:
        if i > 0:
            self.starts ^= {i}
            self.unsure.discard(i)
            self.dataChanged.emit(self.index(0), self.index(self.rowCount() - 1))

    def pic(self, i: int) -> QPixmap:
        if i not in self.pics:
            img = to_image(self.metas[i], self.store.page_image(self.f["id"], i)) if i in self.metas else None
            if len(self.pics) > 150:
                self.pics.pop(next(iter(self.pics)))
            self.pics[i] = QPixmap.fromImage(img.scaledToWidth(THUMB * 2, Qt.SmoothTransformation)) if img else QPixmap()
        return self.pics[i]


class PageTile(QStyledItemDelegate):
    def sizeHint(self, *_):
        return QSize(THUMB + 34, 246)

    def paint(self, p: QPainter, opt, ix):
        m: PagesModel = ix.model()
        i = ix.row()
        n, k = m.number(i)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = opt.rect.adjusted(3, 3, -3, -3)
        # Resumes alternate between two backgrounds, and each one also has its number, so colour is never the only sign.
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["accent_soft"] if n % 2 else T["raised"]))
        p.drawRoundedRect(r, 7, 7)
        if opt.state & QStyle.State_Selected or opt.state & QStyle.State_HasFocus:
            p.setPen(QPen(QColor(T["focus"]), 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 7, 7)
        head = QRect(r.x() + 10, r.y() + 6, r.width() - 20, 20)
        f = opt.font
        f.setBold(k == 1)
        p.setFont(f)
        p.setPen(QColor(T["text"] if k == 1 else T["muted"]))
        p.drawText(head, Qt.AlignLeft | Qt.AlignVCenter, f"Resume {n}" if k == 1 else f"Page {k}")
        if i in m.unsure:
            p.setFont(theme.icon_font(11))
            p.setPen(QColor(T["warn"]))
            p.drawText(head, Qt.AlignRight | Qt.AlignVCenter, ICON["warn"])
        pic = m.pic(i)
        box = QRect(r.x() + (r.width() - THUMB) // 2, r.y() + 30, THUMB, 184)
        if not pic.isNull():
            h = min(184, round(THUMB * pic.height() / pic.width()))
            t = QRect(box.x(), box.y(), THUMB, h)
            p.drawPixmap(t, pic, QRect(0, 0, pic.width(), round(pic.width() * h / THUMB)))
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(t)
        else:
            p.setFont(opt.font)
            p.setPen(QColor(T["muted"]))
            p.drawText(box, Qt.AlignCenter | Qt.TextWordWrap, "This page could not be read")
        p.setFont(opt.font)
        p.setPen(QColor(T["muted"]))
        p.drawText(QRect(r.x(), r.bottom() - 20, r.width(), 18), Qt.AlignCenter, str(i + 1))
        p.restore()


class PageGrid(QListView):
    flip = Signal(int)

    def __init__(self):
        super().__init__()
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setItemDelegate(PageTile(self))
        self.setSpacing(2)
        self.setAccessibleName("Pages")
        self.doubleClicked.connect(lambda ix: self.flip.emit(ix.row()))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() and self.currentIndex().isValid():
            self.flip.emit(self.currentIndex().row())
        else:
            super().keyPressEvent(e)


class SplitCheck(Page):
    def __init__(self, win):
        super().__init__("Check where each resume starts", "Some PDFs hold more than one resume. If a page is in the wrong resume, select it and press Space, or double-click it, to start or join a resume there.")
        self.win = win
        self.pick = Pick()
        self.pick.setAccessibleName("PDF file")
        self.pick.currentIndexChanged.connect(self._show)
        self.info = label("", "muted", wrap=False)
        self.toggle = button("Start a new resume here", self._flip, tip="Space")
        self.box.addLayout(row(self.pick, self.info, None, self.toggle))
        self.grid = PageGrid()
        self.grid.flip.connect(self._flip_at)
        self.box.addWidget(self.grid, 1)
        self.go = button("Continue", self._done, "primary", "Ctrl+Enter")
        self.box.addLayout(row(None, self.go))
        self.models: list[PagesModel] = []

    def shown(self) -> None:
        a = self.win.app
        rows = a.store.resumes(a.batch, with_result=False)
        self.models = []
        self.pick.blockSignals(True)
        self.pick.clear()
        fs = [f for f in a.store.files(a.batch) if f["state"] == "read" and f["kind"] == "pdf" and f["pages"] > 1]
        multi = [f for f in fs if sum(r["file"] == f["id"] for r in rows) > 1 or f["info"].get("unsure")]
        for f in multi or fs:
            self.models.append(PagesModel(a.store, f, [r["first"] for r in rows if r["file"] == f["id"]]))
            self.pick.addItem(f["info"]["name"])
        self.pick.blockSignals(False)
        self.pick.setVisible(len(self.models) > 1)
        self._show(0)
        self.grid.setFocus()

    def _show(self, i: int) -> None:
        if 0 <= i < len(self.models):
            self.grid.setModel(self.models[i])
            self.grid.selectionModel().currentChanged.connect(lambda *_: self._sync())
            self.grid.setCurrentIndex(self.models[i].index(0))
        self._sync()

    def _sync(self) -> None:
        m = self.grid.model()
        if m is None:
            return
        at = self.grid.currentIndex().row()
        self.info.setText(f"{plural(len(m.starts), 'resume')} in {plural(m.rowCount(), 'page')}" + (f", {len(m.unsure)} to check" if m.unsure else ""))
        self.toggle.setEnabled(at > 0)
        self.toggle.setText("Join with the resume before" if at in m.starts and at > 0 else "Start a new resume here")
        self.go.setText(f"Continue with {plural(sum(len(x.starts) for x in self.models), 'resume')}" if len(self.models) == 1 else "Continue")

    def _flip(self) -> None:
        self._flip_at(self.grid.currentIndex().row())

    def _flip_at(self, i: int) -> None:
        self.grid.model().toggle(i)
        self._sync()

    def _done(self) -> None:
        from ..engine.splitter import groups
        a = self.win.app
        for m in self.models:
            a.store.set_resumes(a.batch, m.f["id"], groups(sorted(m.starts), m.f["pages"]))
            a.store.file_state(m.f["id"], "read", info=m.f["info"] | {"split": "user", "unsure": []})
        self.models = []
        self.win.start_extracting()


class Processing(Page):
    def __init__(self, win):
        super().__init__("Processing")
        self.win = win
        self.now = label("", "h2")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Progress")
        self.eta = label("", "muted")
        nums = row(gap=28)
        self.n = {}
        for k, t in (("done", "Finished"), ("review", "Need a look"), ("failed", "Skipped files"), ("left", "Still to do")):
            v = label("0", "num", wrap=False)
            self.n[k] = v
            c = QVBoxLayout()
            c.setSpacing(0)
            c.addWidget(v)
            c.addWidget(label(t, "muted", wrap=False))
            nums.addLayout(c)
        nums.addStretch(1)
        self.box.addWidget(Card(self.now, self.bar, self.eta, nums, gap=12))
        self.skipped = table(["Skipped file", "What happened and what to do"], 1)
        self.skipped.setAccessibleName("Skipped files")
        self.none = Empty("ok", "No problems so far", "Files that cannot be read will be listed here. They never stop the rest.")
        self.box.addWidget(self.none, 1)
        self.box.addWidget(self.skipped, 1)
        self.pause, self.stop = button("Pause", self._pause, tip="Ctrl+P"), button("Stop", self._stop)
        self.go = button("See results", win.show_results, "primary", "Ctrl+Enter")
        self.box.addLayout(row(self.pause, self.stop, None, self.go))
        self.tick = QTimer(self, interval=1000)
        self.tick.timeout.connect(self._clock)
        self.phase, self.total, self.done_n, self.t0, self.paused_s, self.engine = "", 0, 0, 0.0, 0.0, ""
        self.bad_shown = (None, -1)

    def shown(self) -> None:
        self.refresh()
        self.tick.start()

    def begin(self, phase: str, total: int) -> None:
        self.phase, self.total, self.done_n, self.t0, self.paused_s, self.engine = phase, total, 0, time.monotonic(), 0.0, ""
        self.banner.hide()
        self.pause.setText("Pause")
        self.refresh()

    def step(self) -> None:
        self.done_n += 1

    def refresh(self) -> None:
        a = self.win.app
        if not a.store or not a.batch:
            return
        c = a.store.counts(a.batch)
        f, r = c["files"], c["resumes"]
        state = a.store.batch_state(a.batch)
        fin = state == "done"
        self.n["done"].setText(f"{r.get('done', 0) + r.get('review', 0):,}")
        self.n["review"].setText(f"{r.get('review', 0):,}")
        self.n["failed"].setText(f"{f.get('failed', 0):,}")
        self.n["left"].setText(f"{(f.get('new', 0) if self.phase == 'reading' else r.get('new', 0)):,}")
        self.title.setText("All done" if fin else "Processing")
        self.pause.setVisible(a.busy)
        self.stop.setVisible(a.busy)
        ready = r.get("done", 0) + r.get("review", 0)
        self.go.setEnabled(ready > 0)
        self.go.setText("See results" if fin or not a.busy else "See results so far")
        self._bad(f.get("failed", 0))
        self._clock()

    def _bad(self, n: int) -> None:
        a = self.win.app
        if (a.batch, n) != self.bad_shown:  # file names are decrypted only when the list has really changed
            self.bad_shown = (a.batch, n)
            bad = [f for f in a.store.files(a.batch) if f["state"] == "failed"]
            self.skipped.setRowCount(len(bad))
            for i, f in enumerate(bad):
                self.skipped.setItem(i, 0, cell(f["info"]["name"], tip=f["info"]["name"]))
                self.skipped.setItem(i, 1, cell(messages.file_text(f["code"]), tip=messages.file_text(f["code"])))
        self.skipped.setVisible(n > 0)
        self.none.setVisible(n == 0)

    def _clock(self) -> None:
        a = self.win.app
        paused = bool(a.pipe and a.pipe.paused and a.busy)
        if paused:
            self.paused_s += 1
        fin = a.store is not None and a.batch is not None and a.store.batch_state(a.batch) == "done"
        if fin:
            self.now.setText("Finished")
            self.bar.setRange(0, 1)
            self.bar.setValue(1)
            self.eta.setText("Check the results, then export them to Excel.")
            return
        if not a.busy:
            self.now.setText("Stopped")
            self.eta.setText("Everything finished so far is saved. Press Continue to carry on.")
            if not self.banner.isVisible():
                self.banner.say("Processing is stopped.", "warn", "Continue", self.win.carry_on)
            return
        what = {"adding": "Adding files", "reading": "Reading files", "extracting": "Finding the details"}.get(self.phase, "Working")
        waiting = self.phase == "extracting" and self.engine != "ready" and not self.done_n
        self.now.setText("Paused" if paused else {"checking": "Checking the AI model", "loading": "Loading the AI model"}.get(self.engine, "Starting the AI model") if waiting else f"{what}: {self.done_n:,} of {self.total:,}")
        if waiting or not self.total:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, self.total)
            self.bar.setValue(self.done_n)
        used = time.monotonic() - self.t0 - self.paused_s
        if self.done_n >= 3 and used > 5:
            left = used / self.done_n * (self.total - self.done_n)
            self.eta.setText("Less than a minute left" if left < 60 else f"About {plural(round(left / 60), 'minute')} left" if left < 5400 else f"About {left / 3600:.1f} hours left")
        else:
            self.eta.setText("This can take up to a minute the first time." if waiting else "Working out how long this will take...")

    def _pause(self) -> None:
        p = self.win.app.pipe
        if p and p.busy:
            p.resume() if p.paused else p.pause()
            self.pause.setText("Continue" if p.paused else "Pause")
            self._clock()

    def _stop(self) -> None:
        if Ask.confirm(self, "Stop processing?", "Everything finished so far is saved. You can continue this batch later.", "Stop", no="Keep going"):
            self.now.setText("Stopping...")
            self.win.app.pipe.stop()


__all__ = ["AddFiles", "Banner", "Processing", "SplitCheck", "Welcome", "QFileDialog", "tool", "UNFINISHED"]
