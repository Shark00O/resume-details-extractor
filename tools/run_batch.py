"""Runs a folder through the real pipeline (sandboxed readers and engine, encrypted store) and scores it if answers exist.

Usage: run_batch.py <folder> [--device auto|gpu|cpu] [--data DIR] [--out report.json] [--errors]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
import psutil  # noqa: E402
from resume_extractor.engine.pipeline import Pipeline, prepare_access  # noqa: E402
from resume_extractor.security.vault import Vault  # noqa: E402
from resume_extractor.store.db import Store  # noqa: E402
from score import score  # noqa: E402


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("folder"); a.add_argument("--device", default="auto"); a.add_argument("--data"); a.add_argument("--out"); a.add_argument("--errors", action="store_true")
    z = a.parse_args()
    data = Path(z.data or tempfile.mkdtemp(prefix="rde_test_"))
    vault = Vault(data); data.mkdir(parents=True, exist_ok=True)
    vault.unlock() if vault.exists() else vault.create()
    store = Store(data, vault)
    prepare_access()
    log, t0, peak, conns = [], time.perf_counter(), Counter(), set()

    def emit(e):
        log.append((time.perf_counter() - t0, e))
        if e.kind in ("state", "engine", "error"):
            print(f"{time.perf_counter() - t0:7.1f}s {e.kind} {e.data}", flush=True)
    pipe = Pipeline(store, emit, device=z.device)
    me, halt = psutil.Process(), threading.Event()

    def watch():
        while not halt.wait(0.5):
            for p in [me, *me.children(recursive=True)]:
                try:
                    peak[p.name() if p != me else "main"] = max(peak[p.name() if p != me else "main"], p.memory_info().rss >> 20)
                    conns.update((p.pid, str(c.raddr or c.laddr)) for c in p.net_connections())
                except psutil.Error:
                    continue
    threading.Thread(target=watch, daemon=True).start()
    bid = store.new_batch("test")
    marks = {}
    for step in ("add", "read", "extract"):
        s = time.perf_counter()
        getattr(pipe, step)(bid, *([[z.folder]] if step == "add" else []))
        pipe.thread.join()
        marks[step] = round(time.perf_counter() - s, 1)
    halt.set()
    pipe.stop_engine()
    files, res = store.files(bid), store.resumes(bid)
    rep = {"files": len(files), "resumes": len(res), "file_states": dict(Counter(f["state"] for f in files)), "problems": dict(Counter(f["code"] for f in files if f["code"])),
           "resume_states": dict(Counter(r["state"] for r in res)), "seconds": marks, "s_per_resume": round(sum(marks.values()) / max(1, len(res)), 2),
           "engine": pipe.engine_info, "peak_mb": dict(peak), "network_connections": len(conns), "store_mb": round((data / "store.db").stat().st_size / 1e6, 1)}
    ans = Path(z.folder) / "answers.json"
    if ans.exists():
        want = {x["file"]: x for x in json.loads(ans.read_text(encoding="utf-8"))}
        names = {f["id"]: f["info"]["name"] for f in files}
        tot, wrong, flagged, blankbad = {}, 0, 0, 0
        for r in res:
            x = want.get(names[r["file"]])
            if not x or r["first"]:
                continue
            j = r["result"]
            row = lambda d: {k: SimpleNamespace(**v) for k, v in d.items()}  # noqa: E731
            o = SimpleNamespace(fields=row(j["fields"]), jobs=[row(q) for q in j["jobs"]], education=[row(q) for q in j["education"]], months=j["months"])
            for k, (has, got, s) in score(o, x["truth"]).items():
                tot.setdefault(k, []).append((has, s))
                if s < 1 and k in o.fields:
                    wrong += 1
                    flagged += bool(o.fields[k].doubt or j["flags"])
                if s < 1 and z.errors:
                    print(f"{x['file']} {x['layout']}/{x['kind']} {k} {s:.2f} got {(o.fields[k].value if k in o.fields else [[v.value for v in q.values()] for q in getattr(o, k)])!r}\n    want {x['truth'][{'experience': 'experience_months'}.get(k, k)]!r}")
            blankbad += sum(1 for v in [*o.fields.values(), *(v for q in o.jobs + o.education for v in q.values())] if v.value and not v.spans and not v.doubt)
        rep |= {"wrong_or_missing": wrong, "of_those_flagged": flagged, "not_in_resume_and_unflagged": blankbad, "fields": {}}
        print(f"\n{'field':24}{'all':>8}{'present':>9}{'n':>5}{'blank kept':>12}")
        for k, v in tot.items():
            p, b = [s for h, s in v if h], [s for h, s in v if not h]
            rep["fields"][k] = [sum(s for _, s in v) / len(v), sum(p) / len(p) if p else None, len(p), sum(b) / len(b) if b else None]
            print(f"{k:24}{rep['fields'][k][0]:8.1%}{(rep['fields'][k][1] or 0):9.1%}{len(p):5}{(f'{sum(b) / len(b):.1%}' if b else '-'):>12}")
    print({k: v for k, v in rep.items() if k != "fields"})
    if z.out:
        Path(z.out).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    store.close()


if __name__ == "__main__":
    main()
