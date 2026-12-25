"""Entry point of the engine process: loads the model once, then answers resumes until the pipe closes."""
from __future__ import annotations

import queue
import threading
import time
from pathlib import Path

from ..security.ipc import BadMessage, Channel, ChannelClosed
from . import native
from .llm import EngineError, Job, Model, sha256


TEST_TEXT = "Asha Verma\nasha.verma@example.com | Pune\nSkills: Python, Excel"
CARD_MB = 5000   # the model needs about 4.6 GB on the graphics card
MIN_SPEED = 5.0  # values per second; below this a graphics chip is no better than the processor


def trial(model) -> str:
    """Some graphics chips load the model but answer wrongly or very slowly. A known resume shows that before real work starts."""
    out: list[Job] = []
    for _ in range(2):  # the first run also prepares the graphics card, so only the second is timed
        todo = [Job(TEST_TEXT)]
        model.run(lambda todo=todo: todo.pop() if todo else None, out.append)
    j = out[-1]
    if not j.data or j.data["full_name"] != "Asha Verma" or not {"Python", "Excel"} <= set(j.data["skills"]):
        return "gpu_wrong"
    return "gpu_slow" if j.n_out / max(j.seconds, 1e-6) < MIN_SPEED else ""


def main(chan: Channel) -> int:
    head, _ = chan.recv()
    path, t0 = Path(head["path"]), time.perf_counter()
    try:
        if head.get("auto") and native.graphics_memory() < CARD_MB:  # known at once, before 3 GB are read from the disk
            chan.send({"t": "error", "code": "gpu_none"})
            return 0
        if head.get("sha256"):
            chan.send({"t": "state", "s": "checking"})
            if sha256(path) != head["sha256"]:
                chan.send({"t": "error", "code": "model_changed"})
                return 0
        chan.send({"t": "state", "s": "loading"})
        tpl = head.get("template")
        model = Model(path, gpu=bool(head["gpu"]), slots=int(head["slots"]), threads=head.get("threads"), template=tuple(tpl) if tpl else None)
        if head["gpu"] and (bad := trial(model)):
            chan.send({"t": "error", "code": bad})
            return 0
    except OSError as e:  # the file cannot be opened, or llama.cpp itself crashed (an instruction this processor lacks)
        chan.send({"t": "error", "code": "model_missing" if isinstance(e, (FileNotFoundError, PermissionError)) else "engine_start"})
        return 0
    except EngineError as e:
        chan.send({"t": "error", "code": e.code})
        return 0
    chan.send({"t": "ready", "s": round(time.perf_counter() - t0, 1), "gpu": bool(head["gpu"]), "room": model.room})
    inbox: queue.Queue = queue.Queue()

    def listen() -> None:
        while True:
            try:
                inbox.put(chan.recv()[0])
            except (ChannelClosed, BadMessage):
                inbox.put(None)
                return
    threading.Thread(target=listen, daemon=True).start()
    closed = False

    def take(wait: bool) -> Job | None:
        nonlocal closed
        while not closed:
            try:
                m = inbox.get(block=wait)
            except queue.Empty:
                return None
            if m is None:
                closed = True
            elif m.get("t") == "count":
                chan.send({"t": "count", "id": m["id"], "n": model.count(m["text"])})
            elif m.get("t") == "job":
                return Job(m["text"], m["id"], int(m.get("attempt", 0)))
        return None

    def done(j: Job) -> None:
        chan.send({"t": "result", "id": j.tag, "attempt": j.attempt, "data": j.data, "why": j.why, "sure": [[list(k), round(v, 4)] for k, v in j.sure.items()],
                   "in": j.n_in, "out": j.n_out, "s": round(j.seconds, 2)})
    try:
        while not closed:
            first = take(True)
            if first is None:
                break
            waiting = [first]
            model.run(lambda: waiting.pop() if waiting else take(False), done, lambda: closed)
    except EngineError as e:
        chan.send({"t": "error", "code": e.code})
    return 0
