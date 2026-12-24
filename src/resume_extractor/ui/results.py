"""The Results screen: an editable table beside the original page."""
from __future__ import annotations

import copy

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, QSortFilterProxyModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut, QUndoCommand
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLineEdit, QMenu, QSplitter, QStyledItemDelegate, QTableView, QTabWidget, QVBoxLayout, QWidget)

from .. import fields as F
from ..engine.extract import DOUBTS
from ..messages import RESUME
from . import theme
from .screens_start import plural
from .theme import ICON, T
from .widgets import Ask, Banner, Empty, Page, PageView, button, copy_safely, icon, label, plain_tip, row, to_image, tool

STATUS = "_status"


def is_doubtful(v: dict) -> bool:
    return bool(v["doubt"]) and not v.get("ok")


def open_issues(res: dict) -> int:
    vals = [*res["fields"].values(), *(v for j in res["jobs"] + res["education"] for v in j.values())]
    return sum(map(is_doubtful, vals)) + len(res["flags"])


class Change(QUndoCommand):
    """One edit to one resume. Every step is saved at once, so there is no Save button."""

    def __init__(self, page: Results, rid: int, before: dict, after: dict, text: str, focus: tuple | None = None):
        super().__init__(text)
        self.page, self.rid, self.before, self.after, self.focus = page, rid, before, after, focus

    def redo(self) -> None:
        self.page.put(self.rid, self.after, self.focus)

    def undo(self) -> None:
        self.page.put(self.rid, self.before, self.focus)


class Remove(QUndoCommand):
    def __init__(self, page: Results, rids: list[int]):
        super().__init__(f"Remove {plural(len(rids), 'resume')}")
        self.page, self.rids, self.rows = page, rids, []

    def redo(self) -> None:
        s = self.page.win.app.store
        self.rows = [s.delete_resume(r) for r in self.rids]
        self.page.load()

    def undo(self) -> None:
        for r in self.rows:
            self.page.win.app.store.restore_resume(r)
        self.page.load()


class Model(QAbstractTableModel):
    edited = Signal(int, str, str)

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []
        self.names: dict[int, str] = {}
        self.at: dict[int, int] = {}
        self.cols: list[dict] = []

    def load(self, rows: list[dict], names: dict[int, str], cols: list[dict]) -> None:
        self.beginResetModel()
        self.rows, self.names, self.cols = rows, names, [c for c in cols if c["on"]]
        self.at = {r["id"]: i for i, r in enumerate(rows)}
        self.endResetModel()

    def rowCount(self, p=QModelIndex()):
        return 0 if p.isValid() else len(self.rows)

    def columnCount(self, p=QModelIndex()):
        return 0 if p.isValid() else len(self.cols) + 1

    def key(self, c: int) -> str:
        return STATUS if c == 0 else self.cols[c - 1]["key"]

    def headerData(self, s, o, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return ("" if s == 0 else self.cols[s - 1]["name"]) if o == Qt.Horizontal else s + 1
        if role == Qt.TextAlignmentRole and o == Qt.Horizontal:
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None

    def value(self, r: dict, k: str) -> dict:
        if k == "source_file":
            return {"value": self.names.get(r["file"], ""), "doubt": "", "spans": []}
        if k == "pages":
            return {"value": str(r["first"] + 1) if r["first"] == r["last"] else f"{r['first'] + 1}-{r['last'] + 1}", "doubt": "", "spans": []}
        return r["result"]["fields"][k]

    def data(self, ix, role=Qt.DisplayRole):
        r, k = self.rows[ix.row()], self.key(ix.column())
        if k == STATUS:
            n = open_issues(r["result"])
            if role == Qt.DisplayRole:
                return ICON["warn"] if n else ICON["ok"]
            if role == Qt.FontRole:
                return theme.icon_font(11)
            if role == Qt.ForegroundRole:
                return QColor(T["warn" if n else "good"])
            if role in (Qt.ToolTipRole, Qt.AccessibleTextRole):
                return f"{plural(n, 'thing')} to check" if n else "Nothing to check"
            if role == Qt.UserRole:
                return n
            return int(Qt.AlignCenter) if role == Qt.TextAlignmentRole else None
        v = self.value(r, k)
        if role in (Qt.DisplayRole, Qt.EditRole):
            return v["value"]
        if role == Qt.BackgroundRole and is_doubtful(v):
            return QColor(T["warn_soft"])
        if role == Qt.UserRole + 1:
            return is_doubtful(v)
        if role == Qt.UserRole:  # sorting
            if k == "experience" and not v.get("edited"):
                return r["result"].get("months") or 0
            return v["value"].casefold()
        if role == Qt.ToolTipRole:
            return plain_tip((DOUBTS.get(v["doubt"], "") + "\n" if is_doubtful(v) else "") + v["value"][:600]) or None
        if role == Qt.AccessibleTextRole:
            return (v["value"] or "empty") + (". Needs a look: " + DOUBTS.get(v["doubt"], "") if is_doubtful(v) else "")
        return None

    def flags(self, ix):
        f = super().flags(ix)
        return f if self.key(ix.column()) in F.READ_ONLY | {STATUS} else f | Qt.ItemIsEditable

    def setData(self, ix, val, role=Qt.EditRole):
        k, new = self.key(ix.column()), str(val).strip()[:20000]
        if role != Qt.EditRole or new == self.value(self.rows[ix.row()], k)["value"]:
            return False
        self.edited.emit(self.rows[ix.row()]["id"], k, new)
        return True


class Filter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.words: list[str] = []
        self.mode = "all"
        self.setSortRole(Qt.UserRole)

    def change(self, text: str | None = None, mode: str | None = None) -> None:
        self.beginFilterChange()
        if text is not None:
            self.words = text.casefold().split()
        if mode is not None:
            self.mode = mode
        self.endFilterChange()

    def filterAcceptsRow(self, i, _p):
        m: Model = self.sourceModel()
        r = m.rows[i]
        res = r["result"]
        if self.mode == "look" and not open_issues(res) or self.mode == "ok" and open_issues(res) or self.mode == "same" and not res.get("same_as"):
            return False
        if not self.words:
            return True
        hay = " ".join([*(v["value"] for v in res["fields"].values()), *(v["value"] for j in res["jobs"] + res["education"] for v in j.values()), m.names.get(r["file"], "")]).casefold()
        return all(w in hay for w in self.words)


class Cell(QStyledItemDelegate):
    """Adds a warning sign to doubtful values, so colour is not the only sign."""

    def paint(self, p, opt, ix):
        super().paint(p, opt, ix)
        if ix.data(Qt.UserRole + 1):
            p.save()
            p.setFont(theme.icon_font(9))
            p.setPen(QColor(T["warn"]))
            p.drawText(opt.rect.adjusted(0, 0, -6, 0), Qt.AlignRight | Qt.AlignVCenter, ICON["warn"])
            p.restore()


class ListTable(QAbstractTableModel):
    """The jobs or education rows of the selected resume."""
    edited = Signal(int, str, str)

    def __init__(self, spec: list[tuple[str, str]]):
        super().__init__()
        self.spec, self.items = spec, []

    def show(self, items: list[dict]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, _=QModelIndex()):
        return len(self.items)

    def columnCount(self, _=QModelIndex()):
        return len(self.spec)

    def headerData(self, s, o, role=Qt.DisplayRole):
        return (self.spec[s][1] if o == Qt.Horizontal else s + 1) if role == Qt.DisplayRole else None

    def data(self, ix, role=Qt.DisplayRole):
        v = self.items[ix.row()][self.spec[ix.column()][0]]
        if role in (Qt.DisplayRole, Qt.EditRole):
            return v["value"]
        if role == Qt.BackgroundRole and is_doubtful(v):
            return QColor(T["warn_soft"])
        if role == Qt.UserRole + 1:
            return is_doubtful(v)
        if role == Qt.ToolTipRole:
            return plain_tip(DOUBTS.get(v["doubt"], "") if is_doubtful(v) else v["value"][:600]) or None
        return None

    def flags(self, ix):
        return super().flags(ix) | Qt.ItemIsEditable

    def setData(self, ix, val, role=Qt.EditRole):
        k, new = self.spec[ix.column()][0], str(val).strip()[:2000]
        if role != Qt.EditRole or new == self.items[ix.row()][k]["value"]:
            return False
        self.edited.emit(ix.row(), k, new)
        return True


class Grid(QTableView):
    """Tab leaves the table instead of trapping the keyboard in it; Enter edits; Ctrl+C copies safely."""

    def __init__(self, name: str):
        super().__init__()
        self.setAccessibleName(name)
        self.setTabKeyNavigation(False)
        self.setItemDelegate(Cell(self))
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setWordWrap(False)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.verticalHeader().setDefaultSectionSize(34)
        self.horizontalHeader().setHighlightSections(False)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() and self.state() != QAbstractItemView.EditingState:
            self.edit(self.currentIndex())
        elif e.matches(QKeySequence.Copy):
            ixs = sorted(self.selectedIndexes(), key=lambda i: (i.row(), i.column()))
            rows: dict[int, list[str]] = {}
            for i in ixs:
                rows.setdefault(i.row(), []).append("" if i.column() == 0 and self.model().columnCount() > 5 else str(i.data() or ""))
            copy_safely("\n".join("\t".join(r) for r in rows.values()))
        else:
            super().keyPressEvent(e)


class Results(Page):
    def __init__(self, win):
        super().__init__("Results")
        self.win = win
        self.rid: int | None = None
        self.doc_cache: tuple[int, object] | None = None
        self.pages: dict[int, dict] = {}
        self.page_no = 0
        self.marks: list = []
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search all details")
        self.search.setAccessibleName("Search")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(300)
        self.delay = QTimer(self, singleShot=True, interval=180)
        self.search.textChanged.connect(lambda _: self.delay.start())
        self.delay.timeout.connect(self._filter)
        self.chips = {}
        for k, t in (("all", "All"), ("look", "Needs a look"), ("ok", "No problems"), ("same", "Possible duplicates")):
            b = button(t, lambda k=k: self._chip(k), "chip")
            b.setCheckable(True)
            self.chips[k] = b
        self.undo_b, self.redo_b = tool("undo", "Undo (Ctrl+Z)", win.app.undo.undo), tool("redo", "Redo (Ctrl+Y)", win.app.undo.redo)
        win.app.undo.canUndoChanged.connect(self.undo_b.setEnabled)
        win.app.undo.canRedoChanged.connect(self.redo_b.setEnabled)
        self.undo_b.setEnabled(False)
        self.redo_b.setEnabled(False)
        self.box.addLayout(row(self.search, *self.chips.values(), None, self.undo_b, self.redo_b))

        self.model, self.proxy = Model(), Filter()
        self.proxy.setSourceModel(self.model)
        self.model.edited.connect(self._edit_field)
        self.grid = Grid("Results")
        self.grid.setModel(self.proxy)
        self.grid.setSortingEnabled(True)
        self.grid.sortByColumn(-1, Qt.AscendingOrder)
        self.grid.verticalHeader().hide()
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._menu)
        self.grid.selectionModel().currentChanged.connect(lambda cur, _: self._selected(cur))
        self.none = Empty("search", "Nothing matches", "Try another word, or choose All.")
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.grid, 1)
        lv.addWidget(self.none, 1)
        self.none.hide()

        self.who = label("", "h2", wrap=False)
        self.reason = Banner("warn")
        self.check = button("Mark as checked", self.mark_checked, tip="Ctrl+K")
        self.next = button("Next to check", self.next_issue, tip="F8")
        self.view = PageView()
        self.prev_p, self.next_p = tool("left", "Previous page", lambda: self._turn(-1)), tool("right", "Next page", lambda: self._turn(1))
        self.p_label = label("", "muted", wrap=False)
        zo, zi = tool("zoom_out", "Zoom out", lambda: self.view.set_zoom(self.view.zoom / 1.2)), tool("zoom_in", "Zoom in", lambda: self.view.set_zoom(self.view.zoom * 1.2))
        page_tab = QWidget()
        pv = QVBoxLayout(page_tab)
        pv.setContentsMargins(0, 8, 0, 0)
        pv.addLayout(row(self.prev_p, self.p_label, self.next_p, None, zo, zi))
        pv.addWidget(self.view, 1)
        self.tabs = QTabWidget()
        self.tabs.addTab(page_tab, "Page")
        self.lists = {}
        for key, name, spec in (("jobs", "Jobs", F.JOB_COLS), ("education", "Education", F.EDU_COLS)):
            m, g = ListTable(spec), Grid(name)
            g.setModel(m)
            g.verticalHeader().hide()
            for c in range(len(spec)):  # names get the room, dates only what they need
                g.horizontalHeader().setSectionResizeMode(c, QHeaderView.Stretch if c < 2 else QHeaderView.ResizeToContents)
            m.edited.connect(lambda i, k, v, key=key: self._edit_list(key, i, k, v))
            g.selectionModel().currentChanged.connect(lambda cur, _, key=key: self._list_selected(key, cur))
            add, rem = button("Add a row", lambda key=key: self._add_row(key)), button("Remove row", lambda key=key: self._del_row(key))
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 8, 0, 0)
            v.addWidget(g, 1)
            v.addLayout(row(add, rem, None))
            self.tabs.addTab(w, name)
            self.lists[key] = (m, g)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(12, 0, 0, 0)
        rv.setSpacing(8)
        rv.addWidget(self.who)
        rv.addWidget(self.reason)
        rv.addLayout(row(self.check, self.next, None))
        rv.addWidget(self.tabs, 1)
        right.setMinimumWidth(300)
        self.split = QSplitter()
        self.split.addWidget(left)
        self.split.addWidget(right)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        self.split.setChildrenCollapsible(False)
        self.split.setSizes([700, 460])
        self.box.addWidget(self.split, 1)
        self.count = label("", "muted", wrap=False)
        self.go = button("Export to Excel", win.show_export, "primary", "Ctrl+E")
        self.box.addLayout(row(self.count, None, self.go))
        for keys, fn in (("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll())), ("Ctrl+K", self.mark_checked), ("F8", self.next_issue), ("Delete", self.remove)):
            s = QShortcut(QKeySequence(keys), self, fn)
            s.setContext(Qt.WidgetWithChildrenShortcut)

    # -- loading --------------------------------------------------------------------------------
    def shown(self) -> None:
        self.load()
        self.grid.setFocus()

    def load(self) -> None:
        a = self.win.app
        if not a.store or not a.batch:
            self.model.load([], {}, a.columns)
            return
        keep = self.rid
        store, bid, cols = a.store, a.batch, a.columns

        def fetch():
            return [r for r in store.resumes(bid) if r["result"]], {f["id"]: f["info"]["name"] for f in store.files(bid)}

        def show(got, err):
            if err or a.batch != bid:
                return
            self.model.load(got[0], got[1], cols)
            self._widths()
            self._counts()
            self.doc_cache = None
            at = self.model.at.get(keep, 0)
            ix = self.proxy.mapFromSource(self.model.index(at, 1)) if self.model.rows else QModelIndex()
            ix = ix if ix.isValid() else self.proxy.index(0, 1)
            if ix.isValid():
                self.grid.setCurrentIndex(ix)
            else:
                self._selected(QModelIndex())
        a.later(fetch, show)

    def _widths(self) -> None:
        h = self.grid.horizontalHeader()
        h.setMinimumSectionSize(36)
        self.grid.setColumnWidth(0, 40)
        w = {"full_name": 170, "email": 230, "phone": 145, "alt_phone": 145, "city": 110, "state": 110, "linkedin": 220, "portfolio": 200, "skills": 300, "current_title": 190, "current_company": 200,
             "highest_qualification": 220, "college": 220, "certifications": 240}
        for i, c in enumerate(self.model.cols, 1):
            self.grid.setColumnWidth(i, w.get(c["key"], 135))

    def _counts(self) -> None:
        rows = [r["result"] for r in self.model.rows]
        look, same = sum(1 for r in rows if open_issues(r)), sum(1 for r in rows if r.get("same_as"))
        for k, n, t in (("all", len(rows), "All"), ("look", look, "Needs a look"), ("ok", len(rows) - look, "No problems"), ("same", same, "Possible duplicates")):
            self.chips[k].setText(f"{t} ({n:,})")
            self.chips[k].setChecked(k == self.proxy.mode)
        self.chips["same"].setVisible(same > 0 or self.proxy.mode == "same")
        n = self.proxy.rowCount()
        self.count.setText(f"Showing {n:,} of {plural(len(rows), 'resume')}. Changes are saved as you make them.")
        self.none.setVisible(n == 0)
        self.grid.setVisible(n > 0)
        self.next.setEnabled(look > 0)
        self.go.setEnabled(bool(rows))

    def _chip(self, k: str) -> None:
        self.proxy.change(mode=k)
        self._counts()

    def _filter(self) -> None:
        self.proxy.change(text=self.search.text())
        self._counts()

    # -- selection and the page -----------------------------------------------------------------
    def _row(self) -> dict | None:
        i = self.model.at.get(self.rid) if self.rid is not None else None
        return self.model.rows[i] if i is not None else None

    def _selected(self, cur) -> None:
        if not cur.isValid():
            self.rid = None
            self.who.setText("")
            self.reason.hide()
            self.check.setEnabled(False)
            self.view.set_page(None, [])
            for m, _ in self.lists.values():
                m.show([])
            return
        src = self.proxy.mapToSource(cur)
        r = self.model.rows[src.row()]
        fresh = r["id"] != self.rid
        self.rid = r["id"]
        res = r["result"]
        self.who.setText(res["fields"]["full_name"]["value"] or "No name found")
        if fresh:
            for k, (m, _) in self.lists.items():
                m.show(res[k])
            self.tabs.setTabText(1, f"Jobs ({len(res['jobs'])})")
            self.tabs.setTabText(2, f"Education ({len(res['education'])})")
        k = self.model.key(src.column())
        v = self.model.value(r, k) if k != STATUS else {"value": "", "doubt": "", "spans": []}
        self._explain(v, res, k == STATUS)
        self._show_source(r, v)

    def _explain(self, v: dict, res: dict, whole: bool) -> None:
        self.check.setEnabled(is_doubtful(v) or bool(res["flags"]))
        if is_doubtful(v) and not whole:
            self.reason.say(DOUBTS.get(v["doubt"], "Please check this value."))
        elif res["flags"]:
            text = "\n".join(RESUME.get(f, f) for f in res["flags"])
            if "possible_duplicate" in res["flags"]:
                text += " Same as: " + ", ".join(sorted({self.model.rows[self.model.at[i]]["result"]["fields"]["full_name"]["value"] or "no name" for i in res["same_as"] if i in self.model.at}))
            self.reason.say(text)
        else:
            self.reason.hide()

    def _list_selected(self, key: str, cur) -> None:
        r = self._row()
        if r and cur.isValid():
            v = r["result"][key][cur.row()][self.lists[key][0].spec[cur.column()][0]]
            self._explain(v, r["result"], False)
            self._show_source(r, v)

    def _show_source(self, r: dict, v: dict) -> None:
        a = self.win.app
        if not self.doc_cache or self.doc_cache[0] != r["id"]:
            from ..engine.pipeline import Pipeline
            self.doc_cache = (r["id"], Pipeline.document(a.pipeline(), r)[0])
            self.pages = {t["i"]: t for t in a.store.page_texts(r["file"], r["first"], r["last"])}
            self.page_no = r["first"]
        doc = self.doc_cache[1]
        self.marks = [b for s in v.get("spans", []) for b in doc.boxes(s[0], s[1])]
        self.page_no = self.marks[0][0] if self.marks else self.page_no if r["first"] <= self.page_no <= r["last"] else r["first"]
        self._draw()

    def _draw(self) -> None:
        r = self._row()
        if not r:
            return
        n = self.page_no
        img = to_image(self.pages[n], self.win.app.store.page_image(r["file"], n)) if n in self.pages else None
        self.view.set_page(img, [m[1:] for m in self.marks if m[0] == n])
        self.p_label.setText(f"Page {n - r['first'] + 1} of {r['last'] - r['first'] + 1}")
        self.prev_p.setEnabled(n > r["first"])
        self.next_p.setEnabled(n < r["last"])

    def _turn(self, d: int) -> None:
        self.page_no += d
        self._draw()

    # -- editing --------------------------------------------------------------------------------
    def put(self, rid: int, result: dict, focus: tuple | None = None) -> None:
        """Save a changed result and show it. Used by every edit, undo and redo."""
        from ..engine.pipeline import needs_review
        i = self.model.at.get(rid)
        self.win.app.store.save_result(rid, result, "review" if needs_review(result) else "done")
        if i is None:
            return
        self.model.rows[i]["result"] = result
        self.model.dataChanged.emit(self.model.index(i, 0), self.model.index(i, self.model.columnCount() - 1))
        if rid == self.rid:
            for k, (m, g) in self.lists.items():
                at = g.currentIndex()
                m.show(result[k])
                if at.isValid():
                    g.selectionModel().setCurrentIndex(m.index(min(at.row(), m.rowCount() - 1), at.column()), QItemSelectionModel.ClearAndSelect)
            self.tabs.setTabText(1, f"Jobs ({len(result['jobs'])})")
            self.tabs.setTabText(2, f"Education ({len(result['education'])})")
        if focus and focus[0] in [c["key"] for c in self.model.cols]:
            c = [c["key"] for c in self.model.cols].index(focus[0]) + 1
            ix = self.proxy.mapFromSource(self.model.index(i, c))
            if ix.isValid():
                self.grid.setCurrentIndex(ix)
                self._selected(ix)
        self._counts()

    def _change(self, text: str, edit, focus: tuple | None = None) -> None:
        r = self._row()
        if r:
            after = copy.deepcopy(r["result"])
            edit(after)
            if after != r["result"]:
                self.win.app.undo.push(Change(self, r["id"], r["result"], after, text, focus))

    @staticmethod
    def _typed(v: dict, new: str) -> None:
        v.update(value=new, edited=True, ok=True)

    def _edit_field(self, rid: int, k: str, new: str) -> None:
        self.rid = rid

        def edit(res):
            self._typed(res["fields"][k], new)
        self._change("Edit " + F.NAMES[k], edit, (k,))

    def _edit_list(self, key: str, i: int, k: str, new: str) -> None:
        def edit(res):
            self._typed(res[key][i][k], new)
            self._recount(res)
        self._change("Edit " + key, edit)

    def _recount(self, res: dict) -> None:
        """Experience follows the job dates, unless the user typed it."""
        from datetime import date

        from ..engine import dates
        e = res["fields"]["experience"]
        if e.get("edited"):
            return
        t = date.today()
        spans = [s for j in res["jobs"] if (s := dates.month_span(j["start"]["value"], j["end"]["value"], (t.year, t.month)))]
        res["months"] = dates.total_months(spans) if spans else None
        unclear = len(spans) < len(res["jobs"])
        e.update(value=dates.pretty(res["months"]), doubt="dates_unclear" if unclear and spans else "years_only" if any(s[2] for s in spans) else "")

    def _add_row(self, key: str) -> None:
        spec = F.JOB_COLS if key == "jobs" else F.EDU_COLS
        self._change("Add a row", lambda res: res[key].append({k: {"value": "", "source": "", "spans": [], "doubt": "", "edited": True, "ok": True} for k, _ in spec}))
        m, g = self.lists[key]
        if m.rowCount():
            g.setCurrentIndex(m.index(m.rowCount() - 1, 0))
            g.edit(g.currentIndex())

    def _del_row(self, key: str) -> None:
        i = self.lists[key][1].currentIndex().row()
        if i < 0:
            self.win.toast.say("Select a row first.")
            return

        def edit(res):
            res[key].pop(i)
            if key == "jobs":
                self._recount(res)
        self._change("Remove a row", edit)
        self.win.toast.say("Row removed.", "Undo", self.win.app.undo.undo)

    def mark_checked(self) -> None:
        cur = self.grid.currentIndex()
        r = self._row()
        if not r or not cur.isValid():
            return
        tab = self.tabs.currentIndex()
        key = ("", "jobs", "education")[tab]
        where = self.lists[key][1].currentIndex() if key and self.lists[key][1].hasFocus() else None
        k = self.model.key(self.proxy.mapToSource(cur).column())

        def edit(res):
            if where is not None and where.isValid():
                res[key][where.row()][self.lists[key][0].spec[where.column()][0]]["ok"] = True
            elif k in res["fields"] and is_doubtful(res["fields"][k]):
                res["fields"][k]["ok"] = True
            else:
                if "possible_duplicate" in res["flags"]:
                    res["not_same"] = True
                res["flags"] = []
        self._change("Mark as checked", edit, (k,))
        r = self._row()
        if r and open_issues(r["result"]) and not any(is_doubtful(v) for v in r["result"]["fields"].values()) and not r["result"]["flags"]:
            self.win.toast.say("There is still something to check under Jobs or Education.")

    def next_issue(self) -> None:
        """Jump to the next doubtful value: first in this resume, then in the following ones."""
        n, cols = self.proxy.rowCount(), self.model.columnCount()
        if not n:
            return
        cur = self.grid.currentIndex()
        r0, c0 = (cur.row(), cur.column()) if cur.isValid() else (0, 0)
        for step in range(n + 1):  # this row after the current cell, then the rows below, then round to the start
            r = (r0 + step) % n
            row_ = self.model.rows[self.proxy.mapToSource(self.proxy.index(r, 0)).row()]
            if not open_issues(row_["result"]):
                continue
            first, last = (c0 + 1, cols) if step == 0 else (1, c0 + 1 if step == n else cols)
            for c in range(first, last):
                if is_doubtful(self.model.value(row_, self.model.key(c))):
                    self.grid.setCurrentIndex(self.proxy.index(r, c))
                    self.grid.setFocus()
                    return
        for r in range(1, n + 1):  # only jobs, education or whole-resume notes are left
            ix = self.proxy.index((r0 + r) % n, 0)
            if ix.data(Qt.UserRole):
                self.grid.setCurrentIndex(ix)
                res = self._row()["result"]
                for t, key in ((1, "jobs"), (2, "education")):
                    m, g = self.lists[key]
                    hit = next(((i, j) for i, row_ in enumerate(res[key]) for j, (k, _) in enumerate(m.spec) if is_doubtful(row_[k])), None)
                    if hit and not res["flags"]:
                        self.tabs.setCurrentIndex(t)
                        g.setCurrentIndex(m.index(*hit))
                        g.setFocus()
                        break
                return
        self.win.toast.say("Nothing left to check.")

    def remove(self) -> None:
        if not self.grid.hasFocus():
            return
        ids = sorted({self.model.rows[self.proxy.mapToSource(i).row()]["id"] for i in self.grid.selectedIndexes()})
        if not ids:
            return
        if self.win.app.busy:
            self.win.toast.say("Wait until processing is finished, or stop it, before removing resumes.")
            return
        if Ask.confirm(self, f"Remove {plural(len(ids), 'resume')}?", "It will be left out of the results and the Excel file. You can undo this until you close the app. The original file is not touched." if len(ids) == 1 else
                       "They will be left out of the results and the Excel file. You can undo this until you close the app. The original files are not touched.", "Remove", danger=True):
            self.win.app.undo.push(Remove(self, ids))
            self.win.toast.say(f"{plural(len(ids), 'resume')} removed.", "Undo", self.win.app.undo.undo, 8)

    def _menu(self, pos) -> None:
        ix = self.grid.indexAt(pos)
        if not ix.isValid():
            return
        m = QMenu(self)
        m.addAction("Edit", lambda: self.grid.edit(ix)).setEnabled(bool(ix.flags() & Qt.ItemIsEditable))
        m.addAction("Copy", lambda: copy_safely(str(ix.data() or "")))
        m.addAction("Mark as checked", self.mark_checked).setEnabled(self.check.isEnabled())
        m.addSeparator()
        m.addAction("Remove this resume...", self.remove)
        m.exec(self.grid.viewport().mapToGlobal(pos))


__all__ = ["Results", "icon"]
