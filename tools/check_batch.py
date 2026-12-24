"""After a big test batch: accuracy, nothing silently skipped, and the Excel file agrees with the app.

Usage: check_batch.py DATA_FOLDER ANSWERS.json INPUT_FOLDER EXPORT.xlsx [--errors] [--out report.json]
"""
from __future__ import annotations

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
from resume_extractor.engine.extract import DOUBTS  # noqa: E402
from resume_extractor.security.vault import Vault  # noqa: E402
from resume_extractor.store.db import Store  # noqa: E402
from score import score  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--") and a != (sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None)]
data, answers, folder, xlsx = map(Path, args)
partial = "--partial" in sys.argv  # the batch was stopped early: score what was finished and leave the Excel checks out
v = Vault(data); v.unlock(); s = Store(data, v)
b = s.batches()[0]["id"]
files, resumes = s.files(b), s.resumes(b)
bad = 0


def check(what, ok, extra=""):
    global bad
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + what, extra)


sent = Counter()
for p in folder.rglob("*"):
    if p.is_file():
        sent.update(Path(n).name for n in zipfile.ZipFile(p).namelist()) if p.suffix == ".zip" else sent.update([p.name])
got = Counter(f["info"]["name"] for f in files)
check(f"every one of the {sum(sent.values())} files sent is listed", sent == got, dict((sent - got) + (got - sent)) or "")
check("every file is either read or skipped with a reason", all(f["state"] == "read" or (f["state"] == "failed" and f["code"]) for f in files), dict(Counter(f["code"] for f in files if f["code"])))
want = json.loads(answers.read_text(encoding="utf-8"))
check(f"{len(want)} resumes found", len(resumes) == len(want), len(resumes))
check("every resume was processed" if not partial else "finished resumes have a result", all(r["result"] and r["state"] in ("done", "review") for r in resumes if not partial or r["state"] != "new"), dict(Counter(r["state"] for r in resumes)))
check("no copies of the original files are kept", s._one("SELECT COUNT(*) c FROM files WHERE data IS NOT NULL")["c"] == 0)

name = {f["id"]: f["info"]["name"] for f in files}
by = {(name[r["file"]], r["first"]): r for r in resumes}
tot: dict = {}
wrong = marked = clean = unproved = 0
row = lambda d: {k: SimpleNamespace(**x) for k, x in d.items()}  # noqa: E731
for x in want:
    r = by.get((x["file"], x.get("first", 0)))
    if not r:
        check("resume start found", False, (x["file"], x.get("first")))
        continue
    if partial and not r["result"]:
        continue
    j = r["result"]
    o = SimpleNamespace(fields=row(j["fields"]), jobs=[row(q) for q in j["jobs"]], education=[row(q) for q in j["education"]], months=j["months"])
    for k, (has, _, sc) in score(o, x["truth"]).items():
        tot.setdefault(k, []).append((has, sc))
        if k in o.fields:
            flag = bool(o.fields[k].doubt or j["flags"])
            wrong += sc < 1; marked += sc < 1 and flag; clean += sc == 1 and bool(o.fields[k].doubt)
        if sc < 1 and "--errors" in sys.argv:
            g = o.fields[k].value if k in o.fields else [[q.value for q in y.values()] for y in getattr(o, k)]
            print(f"      {x['file']}@{x.get('first', 0)} {x['layout']}/{x['kind']} {k} [{o.fields[k].doubt if k in o.fields else ''}]\n        got  {g!r}\n        want {x['truth'][{'experience': 'experience_months'}.get(k, k)]!r}")
    unproved += sum(1 for q in [*o.fields.values(), *(q for y in o.jobs + o.education for q in y.values())] if q.value and not q.spans and q.doubt not in DOUBTS)
check("no value without proof or a warning", unproved == 0, unproved or "")
print(f"\n{'field':24}{'all':>8}{'present':>9}{'n':>5}{'blank kept':>12}   target")
rep = {"fields": {}}
for k, val in tot.items():
    p, q = [a for h, a in val if h], [a for h, a in val if not h]
    t = 0.98 if k in ("email", "phone") else 0.97 if k == "full_name" else 0.90
    pr = sum(p) / len(p) if p else 1.0
    rep["fields"][k] = [sum(a for _, a in val) / len(val), pr, len(p), sum(q) / len(q) if q else None]
    bad += pr < t
    print(f"{k:24}{rep['fields'][k][0]:8.1%}{pr:9.1%}{len(p):5}{(f'{sum(q) / len(q):.1%}' if q else '-'):>12}   {t:.0%} {'met' if pr >= t else 'NOT MET'}")
print(f"wrong or missing values: {wrong} of {sum(len(x) for k, x in tot.items() if k not in ('jobs', 'education'))}, of which {marked} carried a warning; correct values with a warning: {clean}")
rep |= {"wrong": wrong, "marked": marked, "correct_but_marked": clean, "resumes": len(resumes)}

if partial:
    s.close()
    if "--out" in sys.argv:
        Path(sys.argv[sys.argv.index("--out") + 1]).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print("PARTIAL BATCH OK" if not bad else f"{bad} PROBLEMS")
    sys.exit(bool(bad))
wb = openpyxl.load_workbook(xlsx)
c = list(wb["Candidates"].iter_rows(values_only=True))
at = {h: i for i, h in enumerate(c[0])}
check("Excel: one row per resume", len(c) - 1 == len(resumes), len(c) - 1)
check("Excel: same values as the app", sorted((r[at["Full name"]] or "", r[at["Email"]] or "", r[at["Phone"]] or "") for r in c[1:]) == sorted((r["result"]["fields"]["full_name"]["value"], r["result"]["fields"]["email"]["value"], r["result"]["fields"]["phone"]["value"]) for r in resumes))
check("Excel: log lists every file", wb["Processing Log"].max_row - 1 == len(files), wb["Processing Log"].max_row - 1)
check("Excel: no formulas", not any(x.data_type == "f" for ws in wb for r in ws.iter_rows() for x in r))
s.close()
if "--out" in sys.argv:
    Path(sys.argv[sys.argv.index("--out") + 1]).write_text(json.dumps(rep, indent=1), encoding="utf-8")
print("BATCH OK" if not bad else f"{bad} PROBLEMS")
sys.exit(bool(bad))
