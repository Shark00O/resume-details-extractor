"""Accuracy, speed and memory on fake resumes. Usage: accuracy.py <set folder> <model.gguf> [--cpu] [--limit N] [--out report.json] [--errors]"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
import psutil  # noqa: E402
from resume_extractor.engine import extract  # noqa: E402
from resume_extractor.engine.doc import Doc  # noqa: E402
from resume_extractor.engine.llm import Job, Model  # noqa: E402
from score import score  # noqa: E402

AS_OF = (2026, 12)


def read_file(path: Path) -> tuple[list, int]:
    from resume_extractor.reader import docx, images, pdf
    mod = {"pdf": pdf, "docx": docx, "jpg": images, "png": images}[path.suffix[1:]]
    lines, hidden = [], 0
    for meta, _ in mod.read(path.read_bytes()):
        if meta["t"] == "page":
            lines += [dict(ln, p=meta["i"]) for ln in meta["lines"]]
            hidden += meta["hidden"]
    return lines, hidden


def run_all(model: Model, docs: dict[str, Doc]) -> tuple[dict, dict, dict]:
    """Same queue logic as the app: long resumes are split, bad output is retried once."""
    todo, parts, stats = [], {}, {}
    for f, d in docs.items():
        ch = extract.chunks(extract.model_text(d)[0], model.count, model.room)
        parts[f] = [None] * len(ch)
        stats[f] = {"in": 0, "out": 0, "s": 0.0, "retry": 0}
        todo += [Job(c, (f, i)) for i, c in enumerate(ch)]
    todo.reverse()

    def done(j: Job) -> None:
        f, i = j.tag
        st = stats[f]
        st["in"] += j.n_in; st["out"] += j.n_out; st["s"] += j.seconds
        if j.data is None and j.attempt == 0:
            st["retry"] += 1
            todo.append(Job(j.text, j.tag, attempt=1))
        else:
            parts[f][i] = j.data
            if j.data is not None:
                j.data["_sure"] = {"/".join(map(str, k)): round(v, 3) for k, v in j.sure.items()}
    model.run(lambda: todo.pop() if todo else None, done)
    while todo:
        model.run(lambda: todo.pop() if todo else None, done)
    return {f: extract.merge(p) if all(p) else None for f, p in parts.items()}, stats, parts


def sure_of(data: dict | None) -> dict:
    return {tuple(int(p) if p.isdigit() else p for p in k.split("/")): v for k, v in (data or {}).get("_sure", {}).items()}


def vram() -> int:
    try:
        return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
    except (OSError, IndexError, ValueError):
        return 0


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("folder"); a.add_argument("model"); a.add_argument("--cpu", action="store_true"); a.add_argument("--limit", type=int, default=0)
    a.add_argument("--slots", type=int, default=1); a.add_argument("--out"); a.add_argument("--errors", action="store_true"); a.add_argument("--replay", action="store_true", help="reuse saved model answers")
    z = a.parse_args()
    folder = Path(z.folder)
    answers = json.loads((folder / "answers.json").read_text(encoding="utf-8"))[: z.limit or None]
    save = ROOT / "fake_data" / f"raw_{folder.name}_{Path(z.model).stem}.json"
    raw = json.loads(save.read_text(encoding="utf-8")) if z.replay else {}
    model, before, load = None, vram(), 0.0
    docs, hid = {}, {}
    for x in answers:
        cache = ROOT / "fake_data" / "cache" / folder.name / (x["file"] + ".json")
        src = max(p.stat().st_mtime for p in (ROOT / "src/resume_extractor/reader").glob("*.py"))
        if cache.exists() and cache.stat().st_mtime > max(src, (folder / x["file"]).stat().st_mtime):
            lines, hidden = json.loads(cache.read_text(encoding="utf-8"))
        else:
            lines, hidden = read_file(folder / x["file"])
            cache.parent.mkdir(parents=True, exist_ok=True); cache.write_text(json.dumps((lines, hidden)), encoding="utf-8")
        docs[x["file"]], hid[x["file"]] = Doc(lines), hidden
    stats, wall, peak = {}, 0.0, 0
    if not z.replay:
        t = time.perf_counter(); model = Model(Path(z.model), gpu=not z.cpu, slots=z.slots); load = time.perf_counter() - t
        t = time.perf_counter(); raw, stats, _ = run_all(model, docs); wall = time.perf_counter() - t; peak = vram()
    tot: dict = {}
    unflagged = wrong = flagged = clean = 0
    failed = sum(raw.get(x["file"]) is None for x in answers)
    for x in answers:
        res = extract.assemble(docs[x["file"]], raw.get(x["file"]), as_of=AS_OF, hidden=hid[x["file"]], sure=sure_of(raw.get(x["file"])))
        clean += sum(1 for k, v in res.fields.items() if v.doubt and score(res, x["truth"])[k][2] == 1)
        for k, (want, got, s) in score(res, x["truth"]).items():
            tot.setdefault(k, []).append((want, got, s))
            if s < 1 and k in res.fields:
                wrong += 1; flagged += bool(res.fields[k].doubt or res.flags)
            if s < 1 and z.errors:
                g = res.fields[k].value if k in res.fields else [[v.value for v in j.values()] for j in getattr(res, k)]
                print(f"{x['file']} {x['layout']}/{x['kind']} {k} {s:.2f} {res.fields[k].doubt if k in res.fields else ''}\n   got  {g!r}\n   want {x['truth'][{'experience': 'experience_months'}.get(k, k)]!r}")
        for v in [*res.fields.values(), *(v for j in res.jobs + res.education for v in j.values())]:
            if v.value and not v.spans and not v.doubt:
                unflagged += 1
    if model:
        save.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    rep = {"set": folder.name, "model": Path(z.model).name, "device": "cpu" if z.cpu else "gpu", "resumes": len(answers), "slots": z.slots, "load_s": round(load, 1), "retries": sum(v["retry"] for v in stats.values()), "failed": failed,
           "values_not_in_resume_and_unflagged": unflagged, "fields": {}}
    if stats:
        n = len(answers)
        rep |= {"s_per_resume": round(wall / n, 2), "slowest_s": round(max(v["s"] for v in stats.values()), 1), "tokens_in": sum(v["in"] for v in stats.values()) // n,
                "tokens_out": sum(v["out"] for v in stats.values()) // n, "ram_mb": psutil.Process(os.getpid()).memory_info().peak_wset >> 20, "vram_mb": max(0, peak - before)}
    rep |= {"wrong_or_missing_values": wrong, "of_those_flagged": flagged, "right_but_flagged": clean}
    print(f"\n{rep['model']} on {rep['device']}, {len(answers)} resumes")
    print(f"{'field':24}{'all':>8}{'present':>9}{'n':>5}{'blank kept':>12}")
    for k, v in tot.items():
        p, b = [s for w, _, s in v if w], [s for w, _, s in v if not w]
        rep["fields"][k] = {"all": sum(s for *_, s in v) / len(v), "present": sum(p) / len(p) if p else None, "n_present": len(p), "blank_kept": sum(b) / len(b) if b else None}
        r = rep["fields"][k]
        print(f"{k:24}{r['all']:8.1%}{(r['present'] if p else 0):9.1%}{len(p):5}{(f'{r['blank_kept']:.1%}' if b else '-'):>12}")
    print({k: v for k, v in rep.items() if k != "fields"})
    if z.out:
        Path(z.out).write_text(json.dumps(rep, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
