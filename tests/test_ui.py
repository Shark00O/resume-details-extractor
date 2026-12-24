"""Drives the real window with ready-made results. No model needed."""
import json
import time
import zlib

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
from resume_extractor.engine.extract import FIELDS
from resume_extractor.ui import theme
from resume_extractor.ui import window as W
from resume_extractor.ui.state import App


def val(v="", doubt="", spans=()):
    return {"value": v, "source": v, "spans": [list(s) for s in spans], "doubt": doubt}


def result(i, doubt="", **k):
    f = {x: val() for x in FIELDS} | {"full_name": val(f"Person {i:03d}", spans=[(0, 1)]), "email": val(f"p{i}@example.com", doubt), "phone": val(f"+91 98765 {i:05d}"), "skills": val("Python; SQL")}
    f |= {a: val(b) for a, b in k.items()}
    return {"fields": f, "jobs": [{"title": val("Analyst"), "company": val("Bluepeak"), "start": val("Jan 2020"), "end": val("Dec 2021")}], "education": [], "months": 24, "flags": []}


@pytest.fixture
def make(tmp_path, qapp, monkeypatch):
    monkeypatch.setattr(W.Ask, "confirm", classmethod(lambda *a, **k: True))
    made = []

    def build(n=3, passcode=None):
        qapp.setStyle(theme.Look())
        app = App(tmp_path)
        app.open()
        s = app.store
        b = s.new_batch("Test batch")
        img = zlib.compress(bytes([255]) * (100 * 140 * 3))
        for i in range(n):
            f = s.add_file(b, "pdf", {"name": f"file{i}.pdf"}, b"x")
            s.add_page(f, 0, {"w": 100, "h": 140, "ch": 3, "hidden": 0, "lines": [{"w": [["Person", .1, .1, .3, .12, 1], [f"{i:03d}", .31, .1, .4, .12, 1]], "b": []}]}, img)
            s.file_state(f, "read", pages=1)
            s.set_resumes(b, f, [(0, 0)])
        for i, r in enumerate(s.resumes(b)):
            s.save_result(r["id"], result(i, "not_found" if i == 1 else ""), "review" if i == 1 else "done")
        s.batch_state(b, "done")
        if passcode:
            app.vault.set_passcode(passcode)
            app.vault.lock()
        w = W.Window(app)
        w.resize(1200, 760)
        w.show()
        w.begin()
        made.append(w)
        return w, app, b
    yield build
    import shiboken6
    for w in made:
        qapp.removeEventFilter(w)
        w.app.shutdown()
        shiboken6.delete(w)


def until(cond, secs=10):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        QApplication.processEvents()
        if cond():
            QApplication.processEvents()
            return
        time.sleep(0.005)
    raise AssertionError("timed out")


def results(w, b):
    w.open_batch(b)
    r = w.screens["results"]
    until(lambda: r.model.rowCount() > 0)
    return r


def col(r, key):
    return [c["key"] for c in r.model.cols].index(key) + 1


def test_edit_saves_at_once_and_can_be_undone(make):
    w, app, b = make()
    r = results(w, b)
    ix = r.model.index(0, col(r, "full_name"))
    assert r.model.setData(ix, "New Name")
    stored = lambda: app.store.resumes(b)[0]["result"]["fields"]["full_name"]["value"]  # noqa: E731
    assert stored() == "New Name" and ix.data() == "New Name"
    app.undo.undo()
    assert stored() == "Person 000" and ix.data() == "Person 000"
    app.undo.redo()
    assert stored() == "New Name"


def test_doubt_mark_check_and_filters(make):
    w, app, b = make()
    r = results(w, b)
    assert r.chips["look"].text() == "Needs a look (1)"
    r._chip("look")
    assert r.proxy.rowCount() == 1
    r._chip("all")
    r.next_issue()
    assert r.grid.currentIndex().data() == "p1@example.com" and r.reason.isVisible() and "not found" in r.reason.text.text()
    r.mark_checked()
    assert r.chips["look"].text() == "Needs a look (0)" and app.store.resumes(b)[1]["state"] == "done"
    app.undo.undo()
    assert r.chips["look"].text() == "Needs a look (1)"


def test_search_finds_every_field(make):
    w, _, b = make(5)
    r = results(w, b)
    for text, n in (("person 003", 1), ("p2@example", 1), ("bluepeak", 5), ("python analyst", 5), ("file4.pdf", 1), ("nothing-like-this", 0)):
        r.proxy.change(text=text)
        assert r.proxy.rowCount() == n, text


def test_clicking_a_value_highlights_its_source(make):
    w, _, b = make()
    r = results(w, b)
    r.grid.setCurrentIndex(r.proxy.index(2, col(r, "full_name")))
    assert r.view.canvas.img is not None and len(r.view.canvas.marks) == 1
    assert r.view.canvas.marks[0] == pytest.approx((.1, .1, .4, .12))


def test_job_edit_updates_experience(make):
    w, app, b = make()
    r = results(w, b)
    r.lists["jobs"][0].setData(r.lists["jobs"][0].index(0, 3), "Dec 2022")
    f = app.store.resumes(b)[0]["result"]
    assert f["months"] == 36 and f["fields"]["experience"]["value"] == "3 yrs"
    app.undo.undo()
    assert app.store.resumes(b)[0]["result"]["months"] == 24


def test_remove_and_undo(make):
    w, app, b = make()
    r = results(w, b)
    r.grid.setCurrentIndex(r.proxy.index(0, 1))
    r.grid.hasFocus = lambda: True
    r.remove()
    until(lambda: r.model.rowCount() == 2)
    app.undo.undo()
    until(lambda: r.model.rowCount() == 3)


def test_batch_delete_asks_and_deletes(make):
    w, app, _ = make()
    w.go_to("history")
    w.screens["history"]._delete()
    until(lambda: not app.store.batches())


def test_export_saves_and_never_overwrites(make, tmp_path):
    w, _, b = make()
    results(w, b)
    w.go_to("export")
    e = w.screens["export"]
    p = tmp_path / "out.xlsx"
    p.write_bytes(b"mine")
    e.save_to(p)
    until(lambda: e.banner.isVisible())
    assert p.read_bytes() == b"mine" and (tmp_path / "out (2).xlsx").exists() and "not overwritten" in e.banner.text.text()


def test_export_password_rules(make):
    w, _, b = make()
    results(w, b)
    w.go_to("export")
    e = w.screens["export"]
    assert "not encrypted" in e.warn.text.text() and e.go.isEnabled()
    e.protect.setChecked(True)
    assert not e.go.isEnabled()
    e.p1.setText("longenough")
    e.p2.setText("different!")
    assert not e.go.isEnabled()
    e.p2.setText("longenough")
    assert e.go.isEnabled()


def test_lock_hides_everything_and_unlocks(make):
    w, app, b = make(passcode="open sesame")
    assert w.locked and w.stack.currentWidget() is w.lock_page and not app.vault.unlocked and app.store is not None
    w.lock_page.entry.setText("wrong one")
    w.lock_page._try()
    until(lambda: "not right" in w.lock_page.note.text())
    assert w.locked
    w.go_to("history")  # navigation must do nothing while locked
    assert w.stack.currentWidget() is w.lock_page
    w.lock_page.entry.setText("open sesame")
    w.lock_page._try()
    until(lambda: not w.locked)
    results(w, b)
    w.lock_now()
    assert w.locked and not app.vault.unlocked and not w.screens


def test_auto_lock(make):
    w, app, _ = make(passcode="open sesame")
    w.lock_page.entry.setText("open sesame")
    w.lock_page._try()
    until(lambda: not w.locked)
    app.settings["lock_minutes"] = 1
    w.last_input = time.monotonic() - 59
    w._idle()
    assert not w.locked
    w.last_input = time.monotonic() - 61
    w._idle()
    assert w.locked and not app.vault.unlocked


def test_wrong_passcode_slows_down(make):
    w, *_ = make(passcode="open sesame")
    for i in range(5):
        w.lock_page.go.setEnabled(True)
        w.lock_page.entry.setText("bad guess")
        w.lock_page._try()
        until(lambda i=i: w.lock_page.wrong == i + 1)
    assert not w.lock_page.go.isEnabled() and "15 seconds" in w.lock_page.note.text()


def test_delete_all_data(make, tmp_path):
    w, app, _ = make()
    old = (tmp_path / "key.bin").read_bytes()
    app.erase_all()
    w.after_erase()
    assert app.store.batches() == [] and (tmp_path / "key.bin").read_bytes() != old


def test_log_never_holds_personal_text(make, tmp_path):
    _, app, _ = make()
    app.log.write("file", id=3, code="locked", name="Jane Doe.pdf", where="x.py:3", odd="jane@example.com")
    t = (tmp_path / "app.log").read_text()
    assert "code=locked" in t and "id=3" in t and "Jane" not in t and "jane" not in t


def test_settings_file_holds_no_personal_data(make, tmp_path):
    _, app, _ = make()
    app.set("theme", "dark")
    assert set(json.loads((tmp_path / "settings.json").read_text())) == {"theme", "region", "device", "auto_delete_days", "lock_minutes", "columns", "window"}


def test_every_screen_works_by_keyboard(make):
    """Every button, field and table can be reached with Tab, and Tab never gets stuck."""
    w, _, b = make()
    results(w, b)
    for key in ("home", "add", "results", "export", "history", "settings", "help"):
        w.go_to(key)
        w.activateWindow()
        QApplication.processEvents()
        seen, x = [], w.nav[key]
        for _ in range(400):
            x = x.nextInFocusChain()
            if x is w.nav[key]:
                break
            if x.isVisible() and x.isEnabled() and x.focusPolicy() & Qt.TabFocus:
                seen.append(x)
        page = w.screens[key]
        from PySide6.QtWidgets import QAbstractButton, QAbstractItemView, QComboBox, QLineEdit
        for c in (QAbstractButton, QLineEdit, QComboBox, QAbstractItemView):
            for y in page.findChildren(c):
                if y.isVisible() and y.isEnabled() and y.focusPolicy() != Qt.NoFocus and y.focusPolicy() & Qt.TabFocus:
                    assert y in seen, (key, y)
                if isinstance(y, QAbstractButton) and y.isVisible() and y.width() > 5 and type(y).__name__ in ("QPushButton", "QToolButton", "QCheckBox"):
                    assert y.focusPolicy() & Qt.TabFocus, (key, y.text())
                    assert y.accessibleName() or (y.text() and ord(y.text()[0]) < 0xE000), (key, "no name for screen readers")


def test_500_rows_stay_quick(make):
    w, _, b = make(500)
    r = results(w, b)

    def took(fn):
        t = time.perf_counter()
        fn()
        QApplication.processEvents()
        return time.perf_counter() - t
    times = {"search": took(lambda: r.proxy.change(text="person 4")), "clear": took(lambda: r.proxy.change(text="")), "sort": took(lambda: r.grid.sortByColumn(2, Qt.DescendingOrder)),
             "select": took(lambda: r.grid.setCurrentIndex(r.proxy.index(250, 2))), "edit": took(lambda: r.model.setData(r.model.index(3, 1), "Changed")), "next": took(r.next_issue)}
    print(times)
    assert max(times.values()) < 0.5, times


def test_typing_enter_edits_a_cell(make):
    w, _, b = make()
    r = results(w, b)
    r.grid.setCurrentIndex(r.proxy.index(0, 1))
    QApplication.sendEvent(r.grid, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    assert r.grid.state() == r.grid.State.EditingState


def test_contrast():
    for t in (theme.LIGHT, theme.DARK):
        for a, b, need in (("text", "bg", 4.5), ("text", "panel", 4.5), ("muted", "bg", 4.5), ("muted", "panel", 4.5), ("muted", "raised", 4.5), ("accent", "accent_soft", 4.5), ("on_accent", "accent", 4.5),
                           ("warn", "warn_soft", 4.5), ("bad", "bad_soft", 4.5), ("good", "good_soft", 4.5), ("bad", "panel", 4.5), ("text", "select", 4.5), ("text", "warn_soft", 4.5), ("field_line", "panel", 3)):
            assert theme.contrast(t[a], t[b]) >= need, (a, b)


def test_every_copy_is_kept_off_the_cloud(make, qapp):
    w, *_ = make()
    w.copied_here = lambda: True  # the test clipboard cannot tell who filled it
    qapp.clipboard().setText("Jane Doe")
    QApplication.processEvents()
    m = qapp.clipboard().mimeData()
    assert m.text() == "Jane Doe" and any("CanUploadToCloudClipboard" in f for f in m.formats())
    qapp.clipboard().clear()


@pytest.mark.parametrize("text", ['<img src="//198.51.100.7/share/x.png">Jane', "<b>Jane</b>", "Jane & Co <3", "line one\nline two"])
def test_tooltips_never_show_resume_text_as_html(make, text):
    """Regression: a tooltip loaded pictures named in resume text, even from another computer."""
    from PySide6.QtGui import QTextDocumentFragment
    w, _, b = make()
    r = results(w, b)
    r.model.setData(r.model.index(0, 1), text)
    r.lists["jobs"][0].setData(r.lists["jobs"][0].index(0, 0), text)
    from resume_extractor.ui.screens_start import cell
    for tip in (r.model.index(0, 1).data(Qt.ToolTipRole), r.lists["jobs"][0].index(0, 0).data(Qt.ToolTipRole), cell("x", tip=text).toolTip()):
        assert "<img" not in tip and "<b>" not in tip
        assert " ".join(QTextDocumentFragment.fromHtml(tip).toPlainText().split()) == " ".join(text.split())


@pytest.mark.parametrize("press, stopped", [("yes", True), ("no", False)])
def test_stop_asks_first(tmp_path, qapp, press, stopped):
    """The real question window: Stop stops the batch, Keep going does not."""
    from types import SimpleNamespace

    from PySide6.QtCore import QTimer
    app = App(tmp_path)
    app.open()
    w = W.Window(app)
    w.show()
    w.begin()
    calls = []
    app.pipe = SimpleNamespace(stop=lambda: calls.append(1), busy=True, paused=False, stop_engine=lambda: None, thread=None)
    p = w.screen_of("process")
    QTimer.singleShot(150, lambda: getattr(qapp.activeModalWidget(), press).click())
    p._stop()
    assert bool(calls) == stopped
    app.pipe = None
    import shiboken6
    qapp.removeEventFilter(w)
    app.shutdown()
    shiboken6.delete(w)
