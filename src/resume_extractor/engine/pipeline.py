"""Runs a batch: add files, read them in protected processes, split bundles, extract, check. Knows nothing about the window.

Every step is saved as it finishes, so a batch can carry on after Pause, Stop, a crash or a restart.
"""
from __future__ import annotations

import ctypes
import os
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import config
from ..reader.kinds import KINDS, MAX_FILE, MAX_ZIP
from ..security.ipc import BadMessage, ChannelClosed
from ..security.sandbox import Helper, SandboxError, allow_read
from ..store.db import Store
from . import duplicates, extract, splitter
from .doc import Doc
from .llm_limits import MAX_PAGES_PER_RESUME

READER_MB, READER_STEP_S, READER_MAX_S = 2048, 90, 4800  # seconds allowed for one step (such as one page), and for a whole file
MAX_MESSAGES, MAX_BYTES = 6000, 2200 << 20  # from one file
MAX_WORD, MAX_LINE = 400, 2000              # characters
MAX_CHUNKS = 8                              # model calls for one resume
QUICK_S = 20                                # seconds allowed for one resume in Quick mode, which normally takes a hundredth of one


@dataclass
class Event:
    kind: str           # added, file, resume, progress, state, error, engine
    batch: int
    data: dict


class Stopped(Exception):
    pass


def prepare_access() -> None:
    """Under Program Files Windows already lets the helpers read the program. Elsewhere we must allow it once."""
    root = config.program_folder()
    folders = [root] if config.frozen() else [root / ".devpy", root / ".venv" / "Lib" / "site-packages", root / "src", root / "models", root / "packaging" / "cpu"]
    for f in folders:
        allow_read(f)


def walk(paths: list[str]) -> list[Path]:
    """Files to consider, folders opened, no links followed."""
    out, seen = [], set()
    for p in map(Path, paths):
        if p.is_dir():
            for root, dirs, names in os.walk(p, followlinks=False):
                dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
                out += [Path(root) / n for n in sorted(names) if not n.startswith((".", "~$")) and n.lower() not in ("thumbs.db", "desktop.ini")]
        else:
            out.append(p)
    return [p for p in out if (k := os.path.normcase(os.path.abspath(p))) not in seen and not seen.add(k)]


class ReadResult(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code, self.detail = code, detail


def read_in_sandbox(kind: str, data: bytes, on_message: Callable[[dict, bytes], None], stop: threading.Event | None = None) -> None:
    """Send one file through a protected reader. Raises ReadResult(code) if the file could not be read."""
    try:
        h = Helper("reader", memory_mb=READER_MB + len(data) // (1 << 20) * 2, cpu_seconds=READER_MAX_S * 8)
    except SandboxError:
        raise ReadResult("sandbox") from None
    started = time.monotonic()
    deadline = [started + READER_STEP_S]
    timed_out = []

    def watch() -> None:
        while h.alive():
            if stop is not None and stop.is_set():
                h.kill()
                return
            if time.monotonic() > deadline[0]:
                timed_out.append(1)
                h.kill()
                return
            time.sleep(0.2)
    threading.Thread(target=watch, daemon=True).start()
    try:
        h.chan.send_parts({"kind": kind}, data)
        count = size = 0
        while True:
            m, body = h.chan.recv()
            count, size = count + 1, size + len(body)
            if count > MAX_MESSAGES or size > MAX_BYTES:  # a hijacked reader must not be able to fill the disk
                raise ReadResult("crashed")
            t = m.get("t")
            if t == "done":
                return
            if t == "error":
                raise ReadResult(str(m.get("code", "corrupt"))[:24], str(m.get("kind", ""))[:60])
            deadline[0] = min(started + READER_MAX_S, time.monotonic() + READER_STEP_S)
            on_message(m, body)
    except ChannelClosed:
        if stop is not None and stop.is_set():
            raise Stopped from None
        raise ReadResult("timeout" if timed_out else "crashed") from None
    except (BadMessage, ValueError, KeyError, TypeError):
        raise ReadResult("crashed") from None
    finally:
        h.close(300)


def check_page(m: dict, body: bytes) -> tuple[int, dict]:
    """The reader may have been taken over by a hostile file, so its answer is checked before it is stored."""
    i, w, h, ch = int(m["i"]), int(m["w"]), int(m["h"]), int(m["ch"])
    if not (0 <= i < 400 and 0 < w <= 1600 and 0 < h <= 1600 and ch in (1, 3)) or len(body) > w * h * ch + 65536:
        raise ValueError("page")
    lines = []
    for ln in m["lines"][:4000]:
        ws = [[str(x[0])[:MAX_WORD], *(min(1.0, max(0.0, float(v))) for v in x[1:5]), min(1.0, max(0.0, float(x[5])))] for x in ln["w"][:2000]]
        brk = {int(b) for b in ln["b"][:2000]}
        start = n = 0
        for k, x in enumerate(ws):  # very long lines are cut at a word, so that no text rule can ever be slow
            n += len(x[0]) + 1
            if n > MAX_LINE or k == len(ws) - 1:
                part = ws[start:k + 1]
                lines.append({"w": part, "b": [b - start for b in sorted(brk) if start <= b <= k], **({"link": True} if ln.get("link") else {})})
                start, n = k + 1, 0
    return i, {"w": w, "h": h, "ch": ch, "lines": lines, "ocr": bool(m.get("ocr")), "hidden": min(99999, int(m.get("hidden", 0)))}


def pack(res: extract.Result) -> dict:
    row = lambda r: {k: v.to_json() for k, v in r.items()}  # noqa: E731
    return {"fields": row(res.fields), "jobs": [row(j) for j in res.jobs], "education": [row(e) for e in res.education], "months": res.months, "flags": res.flags}


def needs_review(r: dict) -> bool:
    vals = [*r["fields"].values(), *(v for j in r["jobs"] + r["education"] for v in j.values())]
    return bool(r["flags"]) or any(v["doubt"] and not v.get("ok") for v in vals)


def free_memory_mb() -> int:
    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32), *[(k, ctypes.c_uint64) for k in ("total", "free", "page", "page_free", "virtual", "virtual_free", "ext")]]
    s = Status()
    s.size = ctypes.sizeof(s)
    return s.free >> 20 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else 4096


def crew_size(processors: int, free_mb: int) -> int:
    """How many files to read at once. A scan can need about 1 GB, so a small PC reads fewer at a time and stays usable."""
    return max(1, min(4, processors // 4, (free_mb - 1000) // 1100))


class Pipeline:
    def __init__(self, store: Store, emit: Callable[[Event], None], *, region: str = "IN", device: str = "auto", readers: int | None = None, model: Path | None = None):
        self.store, self.emit, self.region, self.device = store, emit, region, device
        self.readers = readers or crew_size(os.cpu_count() or 4, free_memory_mb())
        self.model = model or config.model_path()
        self.stop_flag, self.go = threading.Event(), threading.Event()
        self.go.set()
        self.engine: Helper | None = None
        self.engine_info: dict = {}
        self.thread: threading.Thread | None = None
        self._engine_lock = threading.Lock()
        self._alone = threading.Lock()
        self.allowed = False

    # -- control --------------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    @property
    def paused(self) -> bool:
        return not self.go.is_set()

    def pause(self) -> None:
        self.go.clear()

    def resume(self) -> None:
        self.go.set()

    def stop(self) -> None:
        self.stop_flag.set()
        self.go.set()

    def _start(self, bid: int, work: Callable[[int], None]) -> None:
        if self.busy:
            raise RuntimeError("busy")
        self.stop_flag.clear()
        self.go.set()

        def run() -> None:
            _stay_awake(True)
            try:
                self._allow_helpers()
                work(bid)
            except Stopped:
                self.emit(Event("state", bid, {"state": "stopped"}))
            except EngineDown as e:
                self.emit(Event("error", bid, {"code": e.code}))
            except Exception as e:
                self.emit(Event("error", bid, {"code": "internal", "kind": type(e).__name__, "where": _where(e)}))
            finally:
                _stay_awake(False)
        self.thread = threading.Thread(target=run, name="batch", daemon=True)
        self.thread.start()

    def _allow_helpers(self) -> None:
        if not self.allowed:
            try:
                prepare_access()
            except (SandboxError, OSError):
                raise EngineDown("sandbox") from None
            self.allowed = True

    def _wait(self) -> None:
        self.go.wait()
        if self.stop_flag.is_set():
            raise Stopped

    # -- 1. adding ------------------------------------------------------------------------------
    def add(self, bid: int, paths: list[str]) -> None:
        self._start(bid, lambda b: self._add(b, paths))

    def _add(self, bid: int, paths: list[str]) -> None:
        for p in walk(paths):
            self._wait()
            name = p.name[:200]
            kind = KINDS.get(p.suffix.lower())
            code, data = "", None
            if kind is None:
                code = "unsupported"
            else:
                try:
                    size = p.stat().st_size
                    if size > (MAX_FILE if kind != "zip" else MAX_ZIP):
                        code = "too_big"
                    elif size == 0:
                        code = "empty"
                    else:
                        data = p.read_bytes()
                except (OSError, MemoryError):
                    code = "missing"
            if kind == "zip" and data is not None:
                self._unzip(bid, name, data)
                continue
            self._added(bid, kind or "other", {"name": name}, data, code)
        self.store.batch_state(bid, "added")
        self.emit(Event("state", bid, {"state": "added"}))

    def _added(self, bid: int, kind: str, info: dict, data: bytes | None, code: str = "") -> None:
        fid = self.store.add_file(bid, kind, info, data if not code else None, "failed" if code else "new", code)
        self.emit(Event("added", bid, {"id": fid, "name": info["name"], "from": info.get("zip", ""), "kind": kind, "size": len(data or b""), "code": code}))

    def _unzip(self, bid: int, zname: str, data: bytes) -> None:
        found = [0]

        def got(m: dict, body: bytes) -> None:
            if m.get("t") not in ("member", "skip"):
                return
            found[0] += 1
            name = os.path.basename(str(m.get("name", "")).replace("\\", "/"))[:200] or "unnamed"
            kind = KINDS.get(os.path.splitext(name)[1].lower())
            code = str(m.get("code", ""))[:24] if m["t"] == "skip" else "" if kind and kind != "zip" else "unsupported"
            self._added(bid, kind or "other", {"name": name, "zip": zname}, body if not code else None, code or ("empty" if not body else ""))
        try:
            read_in_sandbox("zip", data, got, self.stop_flag)
        except ReadResult as e:
            self._added(bid, "zip", {"name": zname}, None, "corrupt" if e.code == "unexpected" else e.code)
            return
        if not found[0]:
            self._added(bid, "zip", {"name": zname}, None, "empty")

    # -- 2. reading and splitting ---------------------------------------------------------------
    def read(self, bid: int) -> None:
        self._start(bid, self._read)

    def _read(self, bid: int) -> None:
        self.store.batch_state(bid, "reading")
        self.emit(Event("state", bid, {"state": "reading"}))
        todo: queue.Queue = queue.Queue()
        for f in self.store.files(bid):
            if f["state"] == "new" and f["kind"] != "zip":
                todo.put(f)
        failed: list[BaseException] = []

        def worker() -> None:
            while not failed:
                try:
                    self._wait()
                    f = todo.get_nowait()
                except (queue.Empty, Stopped):
                    return
                try:
                    self._read_one(bid, f)
                except Stopped:
                    return
                except BaseException as e:  # handed to the batch thread below
                    failed.append(e)
                    return
        crew = [threading.Thread(target=worker, daemon=True) for _ in range(min(self.readers, max(1, todo.qsize())))]
        for t in crew:
            t.start()
        for t in crew:
            t.join()
        if failed:
            raise failed[0]
        self._wait()
        check = self._split(bid)
        self.store.batch_state(bid, "split" if check else "ready")
        self.emit(Event("state", bid, {"state": "split" if check else "ready"}))

    def _read_one(self, bid: int, f: dict) -> None:
        fid, pages, info = f["id"], [0], dict(f["info"])
        self.store.clear_pages(fid)

        def got(m: dict, body: bytes) -> None:
            t = m.get("t")
            if t == "page":
                i, meta = check_page(m, body)
                self.store.add_page(fid, i, meta, body)
                pages[0] = max(pages[0], i + 1)
                self.emit(Event("page", bid, {"id": fid, "page": i}))
            elif t == "badpage":
                info["bad_pages"] = [*info.get("bad_pages", []), int(m["i"])][:400]
            elif t == "info":
                info["pages"] = int(m.get("pages") or 0)
                if m.get("real_pages"):
                    info["real_pages"] = int(m["real_pages"])
        try:
            data = self.store.file_data(fid)
            if data is None:
                raise ReadResult("missing")
            try:
                read_in_sandbox(f["kind"], data, got, self.stop_flag)
            except ReadResult as e:
                if e.code not in ("unexpected", "crashed"):
                    raise
                # Not a known problem with the file. A busy PC can cause this, so it gets one more chance, on its own.
                self.emit(Event("retry", bid, {"id": fid, "code": e.code, "where": e.detail}))
                self.store.clear_pages(fid)
                pages[0] = 0
                with self._alone:
                    read_in_sandbox(f["kind"], data, got, self.stop_flag)
            if not pages[0]:
                raise ReadResult("corrupt")
            self.store.file_state(fid, "read", "", pages[0], drop_data=True, info=info)
            self.emit(Event("file", bid, {"id": fid, "state": "read", "pages": pages[0], "code": ""}))
        except ReadResult as e:
            if e.code == "sandbox":
                raise EngineDown("sandbox") from None
            code = "corrupt" if e.code == "unexpected" else e.code
            self.store.clear_pages(fid)
            self.store.file_state(fid, "failed", code, 0, drop_data=True)
            self.emit(Event("file", bid, {"id": fid, "state": "failed", "pages": 0, "code": code, "where": e.detail}))

    def _split(self, bid: int) -> bool:
        """Work out which pages belong to which resume. True if the user should look at the result."""
        ask = False
        for f in self.store.files(bid):
            if f["state"] != "read" or f["info"].get("split") == "user":
                continue
            texts = self.store.page_texts(f["id"])
            if f["kind"] == "pdf" and len(texts) > 1:
                by_page = {t["i"]: t["lines"] for t in texts}
                first, unsure = splitter.starts([[dict(ln, p=i) for ln in by_page.get(i, [])] for i in range(f["pages"])])
            else:
                first, unsure = [0], []
            self.store.set_resumes(bid, f["id"], splitter.groups(first, f["pages"]))
            self.store.file_state(f["id"], "read", info=f["info"] | {"split": "auto", "unsure": unsure})
            ask = ask or len(first) > 1 or bool(unsure)
        return ask

    # -- 3. extracting --------------------------------------------------------------------------
    def extract(self, bid: int) -> None:
        self._start(bid, self._extract)

    def _extract(self, bid: int) -> None:
        todo = [r for r in self.store.resumes(bid, "new", with_result=False)]
        self.store.batch_state(bid, "extracting")
        self.emit(Event("state", bid, {"state": "extracting", "total": len(todo)}))
        if todo:
            eng = self._choose(bid)
            if eng is None:
                self._quick(bid, todo)
            else:
                self._feed(bid, todo, eng)
            self.stop_engine()  # gives back about 5 GB; the next batch loads the model again
        self.finish(bid)

    def _choose(self, bid: int) -> Helper | None:
        """The AI engine, or None for Quick mode. "auto" uses the AI only where it runs well: with the model installed and a suitable graphics card."""
        why = ""
        if self.device == "auto" and not self.model.exists():
            why = "no_model"
        elif self.device != "quick":
            try:
                return self.start_engine(bid)
            except EngineDown as e:
                if self.device != "auto" or e.code in ("model_changed", "sandbox"):  # a changed model file is worth knowing about
                    raise
                why = e.code
        self.engine_info = {"device": "quick", "why": why}
        self.emit(Event("engine", bid, {"state": "ready", **self.engine_info}))
        return None

    def _quick(self, bid: int, todo: list[dict]) -> None:
        """Quick mode: plain rules in a sandboxed process, one resume after the other."""
        try:
            for r in todo:
                self._wait()
                doc, hidden = self.document(r)
                data, sure, gaps = self._ask_quick(doc) if doc.words else (None, {}, 0)
                self._save(bid, {"row": r, "doc": doc, "hidden": hidden, "cut": False, "sure": sure, "gaps": gaps}, data)
        finally:
            self.stop_engine()

    def _ask_quick(self, doc: Doc) -> tuple[dict | None, dict, int]:
        with self._engine_lock:
            if self.engine is None or not self.engine.alive():
                try:
                    self.engine = Helper("quick", memory_mb=512)
                except SandboxError:
                    raise EngineDown("sandbox") from None
            h = self.engine
        late = threading.Timer(QUICK_S, h.kill)  # a text built to keep the rules busy costs one resume, not the batch
        late.start()
        try:
            h.chan.send({"id": 0, "lines": [{k: v for k, v in ln.items() if k in ("w", "b", "p", "link")} for ln in doc.lines]})
            m, _ = h.chan.recv()
            data = m.get("data")
            if data is None or not extract.check(data):
                return None, {}, 0
            return data, {tuple(k): float(v) for k, v in m["sure"]}, int(m["gaps"])
        except (ChannelClosed, BadMessage, KeyError, TypeError, ValueError):  # ended, or an answer that makes no sense
            self.stop_engine()
            if self.stop_flag.is_set():
                raise Stopped from None
            return None, {}, 0
        finally:
            late.cancel()

    def finish(self, bid: int) -> None:
        self.flag_duplicates(bid)
        self.store.batch_state(bid, "done")
        self.emit(Event("state", bid, {"state": "done"}))

    def start_engine(self, bid: int) -> Helper:
        with self._engine_lock:
            if self.engine and self.engine.alive():
                return self.engine
            if not self.model.exists():
                raise EngineDown("model_missing")
            tries = {"auto": [("gpu", 4), ("gpu", 1)], "gpu": [("gpu", 4), ("gpu", 1)], "cpu": [("cpu", 1)]}[self.device]
            last = "model_load"
            for dev, slots in tries:
                self._wait()
                if dev == "gpu" and last in ("gpu_wrong", "gpu_slow", "gpu_none", "helper", "engine_start"):  # fewer resumes at once would not help
                    continue
                self.emit(Event("engine", bid, {"state": "starting", "device": dev}))
                try:
                    h = Helper("engine", memory_mb=16000, extra=["--device", dev])
                except SandboxError:
                    raise EngineDown("sandbox") from None
                self.engine = h
                try:
                    h.chan.send({"path": str(self.model), "sha256": config.MODEL_SHA256 if self.model.name == config.MODEL_FILE else "", "gpu": dev == "gpu", "slots": slots, "auto": self.device == "auto",
                                 "template": config.chat_template() if self.model.name == config.MODEL_FILE else None})
                    while True:
                        m, _ = h.chan.recv()
                        if m["t"] == "state":
                            self.emit(Event("engine", bid, {"state": m["s"], "device": dev}))
                            continue
                        break
                except (ChannelClosed, BadMessage):
                    m = {"t": "error", "code": "engine_stopped"}
                if m["t"] == "ready":
                    self.engine_info = {"device": dev, "slots": slots, "room": int(m["room"]), "seconds": m["s"]}
                    self.emit(Event("engine", bid, {"state": "ready", **self.engine_info}))
                    return h
                last = m.get("code", "model_load")
                h.close(300)
                self.engine = None
                if self.stop_flag.is_set():
                    raise Stopped
                if last in ("model_changed", "model_missing"):
                    break
            raise EngineDown(last)

    def stop_engine(self) -> None:
        with self._engine_lock:
            if self.engine:
                self.engine.kill()
                self.engine.close(500)
                self.engine = None

    def _feed(self, bid: int, todo: list[dict], eng: Helper) -> None:
        """Keep the engine a little ahead of itself, and collect answers as they come."""
        room, ahead = self.engine_info["room"], self.engine_info["slots"] + 2
        waiting = list(reversed(todo))
        open_: dict[int, dict] = {}
        answers: queue.Queue = queue.Queue()

        def listen() -> None:
            while True:
                try:
                    answers.put(eng.chan.recv()[0])
                except (ChannelClosed, BadMessage):
                    answers.put(None)
                    return
        threading.Thread(target=listen, daemon=True).start()

        def ask(rid: int, part: int, attempt: int) -> None:
            try:
                eng.chan.send({"t": "job", "id": [rid, part], "text": open_[rid]["parts"][part], "attempt": attempt})
            except ChannelClosed:
                raise EngineDown("engine_stopped") from None
        while waiting or open_:
            while waiting and len(open_) < ahead and self.go.is_set() and not self.stop_flag.is_set():
                r = waiting.pop()
                doc, hidden = self.document(r)
                text, _ = extract.model_text(doc)
                parts = extract.chunks(text, lambda s: len(s.encode()) // 2 + 1, room) if text.strip() else []
                open_[r["id"]] = {"row": r, "doc": doc, "hidden": hidden, "cut": len(parts) > MAX_CHUNKS, "parts": parts[:MAX_CHUNKS], "got": {}, "sure": {}}
                if not parts:
                    self._save(bid, open_.pop(r["id"]), None)
                for i in range(len(parts[:MAX_CHUNKS])):
                    ask(r["id"], i, 0)
            if self.stop_flag.is_set():
                self.stop_engine()
                raise Stopped
            if not open_:
                if waiting and self.paused:
                    self.go.wait(0.3)
                continue
            try:
                m = answers.get(timeout=0.3)
            except queue.Empty:
                continue
            if m is None or m["t"] == "error":
                self.stop_engine()
                if self.stop_flag.is_set():
                    raise Stopped
                raise EngineDown(m["code"] if m else "engine_stopped")
            if m["t"] != "result":
                continue
            rid, part = m["id"]
            o = open_.get(rid)
            if o is None:
                continue
            data = m["data"] if extract.check(m["data"]) else None
            if data is None and m["attempt"] == 0:
                ask(rid, part, 1)
                continue
            o["got"][part] = data
            if len(o["parts"]) == 1:
                o["sure"] = {tuple(k): float(v) for k, v in m["sure"]}
            if len(o["got"]) == len(o["parts"]):
                got = [o["got"][i] for i in range(len(o["parts"]))]
                self._save(bid, open_.pop(rid), extract.merge(got) if all(got) else None)

    def document(self, r: dict) -> tuple[Doc, int]:
        last = min(r["last"], r["first"] + MAX_PAGES_PER_RESUME - 1)
        texts = self.store.page_texts(r["file"], r["first"], last)
        return Doc([dict(ln, p=t["i"]) for t in texts for ln in t["lines"]]), sum(t["hidden"] for t in texts)

    def _save(self, bid: int, o: dict, data: dict | None) -> None:
        r, today = o["row"], date.today()
        args = {"region": self.region, "as_of": (today.year, today.month), "hidden": o["hidden"]}
        try:
            res = extract.assemble(o["doc"], data, sure=o["sure"], **args)
        except Exception as e:  # one strange resume must not stop the batch; it is marked for review instead
            self.emit(Event("retry", bid, {"code": "resume", "kind": type(e).__name__, "where": _where(e), "id": r["id"]}))
            res = extract.assemble(o["doc"], None, **args)
        packed = pack(res)
        f = self.store.file(r["file"])
        n = r["last"] - r["first"] + 1
        if n > MAX_PAGES_PER_RESUME or o["cut"]:
            packed["flags"].append("long_resume")
        if o.get("gaps"):
            packed["flags"].append("section_missed")
        if any(r["first"] <= p <= r["last"] for p in f["info"].get("bad_pages", [])):
            packed["flags"].append("bad_page")
        state = "review" if needs_review(packed) else "done"
        self.store.save_result(r["id"], packed, state)
        self.emit(Event("resume", bid, {"id": r["id"], "state": state}))

    def flag_duplicates(self, bid: int) -> None:
        rows = [r for r in self.store.resumes(bid) if r["result"]]
        same = duplicates.find({r["id"]: {k: v["value"] for k, v in r["result"]["fields"].items()} for r in rows})
        for r in rows:
            ids = same.get(r["id"], [])
            if ids == r["result"].get("same_as", []):
                continue
            with self.store.lock:  # read again: the user may have edited this resume a moment ago
                res = self.store.result(r["id"])
                if res is None:
                    continue
                self._mark_same(r["id"], res, ids)

    def _mark_same(self, rid: int, res: dict, ids: list[int]) -> None:
        res["same_as"] = ids
        res["flags"] = [x for x in res["flags"] if x != "possible_duplicate"] + (["possible_duplicate"] if ids and not res.get("not_same") else [])
        self.store.save_result(rid, res, "review" if needs_review(res) else "done")


class EngineDown(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _stay_awake(on: bool) -> None:
    """Keep Windows from going to sleep during a batch. The screen may still turn off."""
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if on else 0))


def _where(e: Exception) -> str:
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else ""
