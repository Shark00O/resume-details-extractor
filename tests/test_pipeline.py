"""The batch logic with a stand-in engine, so it runs without the model or a graphics card."""
import threading
import time

import hostile
import pytest
from resume_extractor.engine import pipeline as P
from resume_extractor.engine import worker
from resume_extractor.engine.llm import Job
from resume_extractor.messages import ENGINE, FILE, RESUME
from resume_extractor.security.ipc import ChannelClosed

BLANK = {"full_name": None, "city": None, "state": None, "jobs": [], "education": [], "skills": [], "certifications": [], "languages": [], "notice_period": None, "current_ctc": None, "expected_ctc": None}


class FakeEngine:
    """Answers like the engine process. `plan` lists what happens on each start or answer."""
    starts: list = []
    plan: dict = {}

    def __init__(self, role, *, memory_mb, extra=(), **_):
        self.dev = extra[1]
        FakeEngine.starts.append(self.dev)
        self.q, self.cv, self.dead, self.n, self.chan = [], threading.Condition(), False, 0, self

    def send(self, m, _b=b""):
        with self.cv:
            if "path" in m:
                code = FakeEngine.plan.get((self.dev, m["slots"]), FakeEngine.plan.get(self.dev, ""))
                self.q.append({"t": "error", "code": code} if code else {"t": "ready", "room": 4000, "s": 0})
            else:
                self.n += 1
                bad = FakeEngine.plan.get("answers", lambda *_: None)(self.n, m)
                if bad == "die":
                    self.dead = True
                else:
                    data = bad if bad is not None else {**BLANK, "full_name": m["text"].split("\n")[0]}
                    self.q.append({"t": "result", "id": m["id"], "attempt": m["attempt"], "data": None if data == "junk" else data, "why": "", "sure": []})
            self.cv.notify_all()

    def recv(self):
        with self.cv:
            self.cv.wait_for(lambda: self.q or self.dead, 20)
            if self.q:
                return self.q.pop(0), b""
            raise ChannelClosed

    def alive(self):
        return not self.dead

    def kill(self):
        with self.cv:
            self.dead = True
            self.cv.notify_all()

    def close(self, *_):
        self.kill()


@pytest.fixture
def rig(store, monkeypatch, tmp_path):
    FakeEngine.starts, FakeEngine.plan = [], {}
    real = P.Helper
    monkeypatch.setattr(P, "Helper", lambda role, **k: FakeEngine(role, **k) if role == "engine" else real(role, **k))
    events = []
    model = tmp_path / "m.gguf"
    model.write_bytes(b"x")
    p = P.Pipeline(store, events.append, model=model)
    bid = store.new_batch("b")

    def files(n):
        out = tmp_path / "in"
        out.mkdir(exist_ok=True)
        for i in range(n):
            (out / f"r{i}.docx").write_bytes(hostile.docx(hostile.p(f"Person Number{chr(65 + i)}") + hostile.p(f"p{i}@example.com")))
        return [str(out)]

    def do(step, *a):
        getattr(p, step)(bid, *a)
        p.thread.join(120)
        assert not p.busy
        return [e for e in events if e.kind in ("state", "error")][-1]
    yield p, store, bid, files, do, events
    p.stop()
    p.stop_engine()


def names(store, bid):
    return [r["result"]["fields"]["full_name"]["value"] if r["result"] else None for r in store.resumes(bid)]


def test_whole_batch(rig):
    p, store, bid, files, do, _ = rig
    folder = files(4)
    (P.Path(folder[0]) / "bad.pdf").write_bytes(b"no")
    (P.Path(folder[0]) / "x.txt").write_bytes(b"no")
    do("add", folder)
    assert do("read").data["state"] == "ready" and do("extract").data["state"] == "done"
    assert names(store, bid) == [f"Person Number{c}" for c in "ABCD"]
    assert {f["info"]["name"]: f["code"] for f in store.files(bid) if f["code"]} == {"bad.pdf": "not_a_pdf", "x.txt": "unsupported"}
    assert all(store.file_data(f["id"]) is None for f in store.files(bid))  # copies of the originals are not kept once read


def test_bad_answer_is_retried_once_then_marked(rig):
    _, store, bid, files, do, _ = rig
    FakeEngine.plan["answers"] = lambda n, m: "junk" if m["id"][0] == store.resumes(bid)[0]["id"] else {"wrong": "shape"} if m["attempt"] == 0 else None
    do("add", files(2)); do("read"); do("extract")
    a, b = store.resumes(bid)
    assert a["state"] == "review" and "model_failed" in a["result"]["flags"] and a["result"]["fields"]["email"]["value"] == "p0@example.com"
    assert b["result"]["fields"]["full_name"]["value"] == "Person NumberB" and "model_failed" not in b["result"]["flags"]


def test_engine_crash_keeps_work_and_continues(rig):
    _, store, bid, files, do, _ = rig
    FakeEngine.plan["answers"] = lambda n, m: "die" if n == 4 and len(FakeEngine.starts) == 1 else None
    do("add", files(6)); do("read")
    assert do("extract").data["code"] == "engine_stopped"
    done = sum(x is not None for x in names(store, bid))
    assert 0 < done < 6 and store.batch_state(bid) == "extracting"
    assert do("extract").data["state"] == "done" and None not in names(store, bid)


def test_stop_and_continue(rig):
    p, store, bid, files, do, _ = rig
    FakeEngine.plan["answers"] = lambda n, m: (time.sleep(0.2), None)[1]
    do("add", files(6)); do("read")
    p.extract(bid)
    time.sleep(0.5)
    p.stop()
    p.thread.join(20)
    left = names(store, bid).count(None)
    assert left > 0
    assert do("extract").data["state"] == "done" and names(store, bid).count(None) == 0


def test_pause_holds_new_work(rig):
    p, store, bid, files, do, _ = rig
    FakeEngine.plan["answers"] = lambda n, m: (time.sleep(0.05), None)[1]
    do("add", files(12)); do("read")
    p.extract(bid)
    time.sleep(0.15)
    p.pause()
    time.sleep(1.0)
    a = names(store, bid).count(None)
    time.sleep(0.6)
    assert a == names(store, bid).count(None) > 0 and p.busy
    p.resume()
    p.thread.join(30)
    assert names(store, bid).count(None) == 0


@pytest.mark.parametrize("plan, starts, used", [
    ({}, ["gpu"], "gpu"), ({"gpu": "model_memory"}, ["gpu", "gpu"], "quick"), ({("gpu", 4): "model_memory"}, ["gpu", "gpu"], "gpu"),
    ({"gpu": "gpu_none"}, ["gpu"], "quick"), ({"gpu": "gpu_wrong"}, ["gpu"], "quick"), ({"gpu": "gpu_slow"}, ["gpu"], "quick"), ({"gpu": "helper"}, ["gpu"], "quick"), ({"gpu": "engine_start"}, ["gpu"], "quick"),
    ({"gpu": "model_changed"}, ["gpu"], None)])
def test_automatic_uses_quick_mode_when_the_ai_cannot_run_well(rig, plan, starts, used):
    p, _, _, files, do, _ = rig
    do("add", files(1)); do("read")
    FakeEngine.plan |= plan
    last = do("extract")
    assert FakeEngine.starts == starts
    assert (p.engine_info["device"] == used) if used else last.data == {"code": "model_changed"}


def test_works_without_the_model(rig):
    """The model is optional: with nothing installed, the batch is finished in Quick mode."""
    p, store, bid, files, do, _ = rig
    p.model = p.model.with_name("nothing.gguf")
    do("add", files(3)); do("read")
    assert do("extract").data["state"] == "done" and FakeEngine.starts == []
    assert p.engine_info == {"device": "quick", "why": "no_model"} and names(store, bid) == [f"Person Number{c}" for c in "ABC"]


def test_quick_mode_never_touches_the_model(rig):
    p, store, bid, files, do, _ = rig
    p.device = "quick"
    do("add", files(3)); do("read")
    assert do("extract").data["state"] == "done" and FakeEngine.starts == [] and None not in names(store, bid)


def test_quick_mode_stop_and_continue(rig, monkeypatch):
    p, store, bid, files, do, _ = rig
    p.device = "quick"
    do("add", files(5)); do("read")
    real = P.Pipeline._ask_quick
    monkeypatch.setattr(P.Pipeline, "_ask_quick", lambda self, doc: (time.sleep(0.25), real(self, doc))[1])
    p.extract(bid)
    time.sleep(0.6)
    p.stop()
    p.thread.join(20)
    assert 0 < names(store, bid).count(None) < 5
    assert do("extract").data["state"] == "done" and None not in names(store, bid)


def test_a_text_that_never_ends_costs_one_resume(rig, monkeypatch):
    """The quick process is stopped by the time limit, that resume is marked, and the rest carry on."""
    p, store, bid, files, do, _ = rig
    p.device = "quick"
    do("add", files(3)); do("read")
    monkeypatch.setattr(P, "QUICK_S", 0.0)
    first, real = [True], P.threading.Timer
    monkeypatch.setattr(P.threading, "Timer", lambda s, f: real(0.0 if first and first.pop() else 30, f))
    assert do("extract").data["state"] == "done"
    flags = [r["result"]["flags"] for r in store.resumes(bid)]
    assert sum("model_failed" in f for f in flags) == 1 and all(r["result"]["fields"]["email"]["value"] for r in store.resumes(bid))


@pytest.mark.parametrize("answer", [{}, {"data": 5, "sure": [], "gaps": 0}, {"data": BLANK, "sure": 7, "gaps": 0}, {"data": BLANK, "sure": [[["a"], "x"]], "gaps": 0}, {"data": BLANK, "sure": [], "gaps": "many"},
                                    {"data": {**BLANK, "extra": 1}, "sure": [], "gaps": 0}])
def test_nonsense_from_the_quick_process_is_refused(rig, monkeypatch, answer):
    """A hostile resume might take over the process that reads it, so its answers are not trusted either."""
    p, store, bid, files, do, _ = rig
    p.device = "quick"
    do("add", files(1)); do("read")
    recv = P.Helper

    def odd(role, **k):
        h = recv(role, **k)
        if role == "quick":
            h.chan.recv = lambda: (answer, b"")
        return h
    monkeypatch.setattr(P, "Helper", odd)
    assert do("extract").data["state"] == "done"
    r = store.resumes(bid)[0]["result"]
    assert "model_failed" in r["flags"] and r["fields"]["email"]["value"] == "p0@example.com"


def test_one_strange_resume_never_stops_the_batch(rig, monkeypatch):
    p, store, bid, files, do, events = rig
    p.device = "quick"
    do("add", files(3)); do("read")
    real, n = P.extract.assemble, [0]

    def odd(doc, data, **k):
        n[0] += 1
        if n[0] == 1:
            raise TypeError("odd")
        return real(doc, data, **k)
    monkeypatch.setattr(P.extract, "assemble", odd)
    assert do("extract").data["state"] == "done"
    assert sum("model_failed" in r["result"]["flags"] for r in store.resumes(bid)) == 1
    assert any(e.data.get("code") == "resume" for e in events)


@pytest.mark.parametrize("processors, free_mb, readers", [(4, 3000, 1), (8, 3500, 2), (8, 16000, 2), (16, 2500, 1), (16, 20000, 4), (2, 900, 1)])
def test_a_small_pc_reads_fewer_files_at_once(processors, free_mb, readers):
    assert P.crew_size(processors, free_mb) == readers


def test_missing_model_is_explained(rig):
    p, _, _, files, do, _ = rig
    p.device = "gpu"
    p.model = p.model.with_name("nothing.gguf")
    do("add", files(1)); do("read")
    assert do("extract").data == {"code": "model_missing"}


def test_split_can_be_corrected(rig):
    _, store, bid, files, do, _ = rig
    do("add", files(1)); do("read")
    f = store.files(bid)[0]
    store.set_resumes(bid, f["id"], [(0, 0)])
    assert len(store.resumes(bid)) == 1


def test_long_batches_keep_the_pc_awake(rig, monkeypatch):
    _, _, _, files, do, _ = rig
    seen = []
    monkeypatch.setattr(P, "_stay_awake", seen.append)
    do("add", files(1))
    assert seen == [True, False]


@pytest.mark.parametrize("answer, want", [({"full_name": "Asha Verma", "skills": ["Python", "Excel"]}, ""), ({"full_name": "@@@@", "skills": []}, "gpu_wrong"), (None, "gpu_wrong"), ("slow", "gpu_slow")])
def test_graphics_card_trial(answer, want):
    class M:
        def run(self, take, done):
            j: Job = take()
            j.data = {**BLANK, "full_name": "Asha Verma", "skills": ["Python", "Excel"]} if answer == "slow" else {**BLANK, **answer} if answer else None
            j.n_out, j.seconds = 20, 60.0 if answer == "slow" else 0.5
            done(j)
    assert worker.trial(M()) == want


def test_every_code_has_a_plain_message():
    """Any code the program can produce must have words for the user."""
    import re
    src = "".join(f.read_text(encoding="utf-8") for f in (P.Path(P.__file__).parent.parent).rglob("*.py"))
    for c in set(re.findall(r'ReadError\("(\w+)"\)|ReadResult\("(\w+)"\)', src)):
        assert (c[0] or c[1]) in FILE, c
    for c in set(re.findall(r'EngineDown\("(\w+)"\)|EngineError\("(\w+)"\)|"code": "(\w+)"', src)) - {("", "", "resume")}:  # "resume" is only a line in the log
        c = next(x for x in c if x)
        assert c in ENGINE or c in FILE or c in ("tokenize", "helper", "unexpected"), c  # the last three never reach the screen
    for c in set(re.findall(r'flags\.append\("(\w+)"\)|flags"\]\.append\("(\w+)"\)', src)):
        assert (c[0] or c[1]) in RESUME, c


@pytest.mark.parametrize("times, state", [(1, "read"), (9, "failed")])
def test_unexpected_read_error_gets_one_more_chance(rig, monkeypatch, times, state):
    """A passing problem on a busy PC must not cost a good file; a lasting one is reported after the second try."""
    p, store, bid, files, do, events = rig
    do("add", files(1))
    left, real = [times], P.read_in_sandbox

    def flaky(kind, data, got, stop=None):
        if left[0] > 0:
            left[0] -= 1
            raise P.ReadResult("unexpected", "RuntimeError.ocr.py.1")
        real(kind, data, got, stop)
    monkeypatch.setattr(P, "read_in_sandbox", flaky)
    do("read")
    f = store.files(bid)[0]
    assert (f["state"], f["code"]) == (state, "" if state == "read" else "corrupt")
    assert sum(e.kind == "retry" for e in events) == 1 and left[0] == max(0, times - 2)


# -- audit round 3 -------------------------------------------------------------------------------------------
def test_model_is_unloaded_after_a_batch(rig):
    """Regression: the engine kept about 5 GB after the batch was finished."""
    p, _, _, files, do, _ = rig
    do("add", files(2)); do("read"); do("extract")
    assert p.engine is None


def test_edit_during_the_finish_is_not_lost(rig, monkeypatch):
    """Regression: marking duplicates wrote back an older copy of the resume."""
    p, store, bid, files, do, _ = rig
    folder = files(2)
    (P.Path(folder[0]) / "r9.docx").write_bytes(hostile.docx(hostile.p("Person NumberA") + hostile.p("p0@example.com")))
    real = P.duplicates.find

    def edit_meanwhile(rows):
        rid = min(rows)
        r = store.result(rid)
        r["fields"]["city"]["value"] = "Typed by the user"
        store.save_result(rid, r, "done")
        return real(rows)
    monkeypatch.setattr(P.duplicates, "find", edit_meanwhile)
    do("add", folder); do("read"); do("extract")
    rows = store.resumes(bid)
    assert rows[0]["result"]["fields"]["city"]["value"] == "Typed by the user" and "possible_duplicate" in rows[0]["result"]["flags"]
