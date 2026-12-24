"""What the screens share: settings, key, store, running batch, undo list, and a safe bridge from background threads."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QUndoStack

from .. import config, fields
from ..security.vault import Vault
from ..store.db import Store, erase

DEFAULTS = {"theme": "system", "region": "IN", "device": "auto", "auto_delete_days": 0, "lock_minutes": 5, "columns": None, "window": None}
REGIONS = [("IN", "India (+91)"), ("US", "United States / Canada (+1)"), ("GB", "United Kingdom (+44)"), ("AE", "United Arab Emirates (+971)"), ("SG", "Singapore (+65)"), ("AU", "Australia (+61)"),
           ("DE", "Germany (+49)"), ("FR", "France (+33)"), ("SA", "Saudi Arabia (+966)"), ("QA", "Qatar (+974)"), ("PK", "Pakistan (+92)"), ("BD", "Bangladesh (+880)"), ("LK", "Sri Lanka (+94)"),
           ("NP", "Nepal (+977)"), ("PH", "Philippines (+63)"), ("ZA", "South Africa (+27)"), ("NG", "Nigeria (+234)"), ("KE", "Kenya (+254)")]


class Log:
    """A tiny log for support. It holds times, numbers and codes only: never names, file names or resume text."""

    def __init__(self, folder: Path):
        self.path = folder / "app.log"

    def write(self, what: str, **codes) -> None:
        safe = " ".join(f"{k}={str(v)[:40]}" for k, v in codes.items() if isinstance(v, (int, float, bool)) or str(v).replace("_", "").replace(".", "").replace(":", "").isalnum())
        try:
            if self.path.exists() and self.path.stat().st_size > 300_000:
                os.replace(self.path, self.path.with_suffix(".old.log"))
            with open(self.path, "a", encoding="ascii", errors="replace") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {what} {safe}\n")
        except OSError:
            pass


class _Task(QRunnable):
    def __init__(self, fn, done):
        super().__init__()
        self.fn, self.done = fn, done

    def run(self) -> None:
        try:
            out, err = self.fn(), None
        except Exception as e:
            out, err = None, e
        try:
            self.done.emit((out, err))
        except RuntimeError:  # the window was closed meanwhile
            pass


class _Reply(QObject):
    done = Signal(object)


class App(QObject):
    event = Signal(object)          # pipeline events, delivered on the window's thread
    batch_changed = Signal()
    theme_changed = Signal()
    settings_changed = Signal()

    def __init__(self, folder: Path | None = None):
        super().__init__()
        self.folder = folder or config.data_folder()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.log = Log(self.folder)
        self.settings = dict(DEFAULTS)
        try:
            saved = json.loads((self.folder / "settings.json").read_text(encoding="utf-8"))
            self.settings |= {k: v for k, v in saved.items() if k in DEFAULTS}
        except (OSError, ValueError, AttributeError):
            pass
        self.vault = Vault(self.folder)
        self.store: Store | None = None
        self.pipe = None
        self.batch: int | None = None
        self.undo = QUndoStack(self)
        self.undo.setUndoLimit(200)
        self._replies: set = set()

    # -- settings -------------------------------------------------------------------------------
    def set(self, key: str, value) -> None:
        self.settings[key] = value
        tmp = self.folder / "settings.new"
        tmp.write_text(json.dumps(self.settings, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.folder / "settings.json")
        self.settings_changed.emit()

    @property
    def columns(self) -> list[dict]:
        return fields.columns(self.settings["columns"])

    # -- key and store --------------------------------------------------------------------------
    def open(self, passcode: str | None = None) -> bool:
        if not self.vault.exists():
            self.vault.create()
        elif not self.vault.unlocked and not self.vault.unlock(passcode):
            return False
        if self.store is None:
            self.store = Store(self.folder, self.vault)
            if self.settings["auto_delete_days"]:
                n = self.store.delete_older_than(int(self.settings["auto_delete_days"]))
                self.log.write("auto_delete", batches=n)
        return True

    def pipeline(self):
        """Made on first use, so the window opens before any of the heavier code is loaded."""
        if self.pipe is None:
            from ..engine.pipeline import Pipeline
            self.pipe = Pipeline(self.store, self.event.emit, region=self.settings["region"], device=self.settings["device"])
        self.pipe.region, self.pipe.device = self.settings["region"], self.settings["device"]
        return self.pipe

    @property
    def busy(self) -> bool:
        return bool(self.pipe and self.pipe.busy)

    def lock(self) -> None:
        """Hide everything. While a batch is running its key must stay in memory; it is cleared as soon as the batch ends."""
        self.undo.clear()
        if not self.busy:
            if self.pipe:
                self.pipe.stop_engine()
            self.vault.lock()

    def shutdown(self) -> None:
        if self.pipe:
            self.pipe.stop()
            self.pipe.stop_engine()
            if self.pipe.thread:
                self.pipe.thread.join(5)
        if self.store:
            self.store.close()
        self.vault.lock()

    def erase_all(self) -> None:
        self.shutdown()
        self.pipe = self.store = None
        self.batch = None
        self.undo.clear()
        erase(self.folder, self.vault)
        for n in ("app.log", "app.old.log", "settings.json", "settings.new"):
            (self.folder / n).unlink(missing_ok=True)
        self.settings = dict(DEFAULTS)
        from ..security import sandbox
        sandbox.forget()
        self.open()

    # -- background work ------------------------------------------------------------------------
    def later(self, fn, then) -> None:
        """Run fn() off the window's thread, then then(result, error) back on it."""
        r = _Reply()
        self._replies.add(r)

        def finish(x):
            self._replies.discard(r)
            then(*x)
        r.done.connect(finish)
        QThreadPool.globalInstance().start(_Task(fn, r.done))
