"""Writes the Excel file. Every cell from a resume is stored as text, so it can never run as a formula or open a link."""
from __future__ import annotations

import io
import os
import re
from pathlib import Path

import xlsxwriter

from .. import fields as F
from ..engine.extract import DOUBTS
from ..messages import RESUME, file_text

LIMIT = 32_000  # Excel allows 32,767 characters in a cell
WIDTHS = {"full_name": 24, "email": 32, "phone": 19, "alt_phone": 19, "linkedin": 32, "portfolio": 30, "current_title": 28, "current_company": 30, "skills": 60,
          "highest_qualification": 34, "college": 34, "certifications": 40, "languages": 24, "source_file": 32, "experience": 16, "graduation_year": 15, "pages": 9}


def free_path(p: Path) -> Path:
    """The same name with (2), (3)... if it is already taken."""
    n, q = 2, p
    while q.exists():
        q = p.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    return q


class _Book:
    def __init__(self):
        self.buf = io.BytesIO()
        # in_memory: no temporary files with personal data are left on the disk
        self.wb = xlsxwriter.Workbook(self.buf, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False, "strings_to_numbers": False})
        self.wb.set_properties({"title": "Resume details", "author": "", "company": "", "comments": ""})
        base = {"font_name": "Calibri", "font_size": 11, "valign": "top"}
        f = lambda **k: self.wb.add_format({**base, **k})  # noqa: E731
        self.head = f(bold=True, font_color="#FFFFFF", bg_color="#1F4E5F", valign="vcenter", border=1, border_color="#D5DCE0")
        self.text, self.doubt = f(num_format="@"), f(num_format="@", bg_color="#FFF1CC")
        self.wrap, self.wrap_doubt = f(num_format="@", text_wrap=True), f(num_format="@", text_wrap=True, bg_color="#FFF1CC")
        self.quoted = {id(x): f(quote_prefix=True, num_format="@", **k) for x, k in ((self.text, {}), (self.doubt, {"bg_color": "#FFF1CC"}), (self.wrap, {"text_wrap": True}),
                                                                                    (self.wrap_doubt, {"text_wrap": True, "bg_color": "#FFF1CC"}))}
        self.years, self.years_doubt = f(num_format='0.0 "yrs"', align="left"), f(num_format='0.0 "yrs"', align="left", bg_color="#FFF1CC")
        self.whole, self.whole_doubt = f(num_format="0", align="left"), f(num_format="0", align="left", bg_color="#FFF1CC")

    def sheet(self, name: str, heads: list[str], widths: list[int], rows: int):
        ws = self.wb.add_worksheet(name)
        ws.set_row(0, 24)
        for c, (h, wd) in enumerate(zip(heads, widths)):
            self.put(ws, 0, c, h, self.head)
            ws.set_column(c, c, wd)
        ws.freeze_panes(1, 1)
        if heads:
            ws.autofilter(0, 0, max(1, rows), len(heads) - 1)
            ws.ignore_errors({"number_stored_as_text": f"A1:{xlsxwriter.utility.xl_rowcol_to_cell(max(1, rows), len(heads) - 1)}"})
        ws.set_landscape()
        ws.fit_to_pages(1, 0)
        ws.repeat_rows(0)
        return ws

    def put(self, ws, r: int, c: int, value, fmt) -> None:
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(value or ""))
        if len(s) > LIMIT:
            s = s[:LIMIT] + "\u2026"
        if s[:1] in "=+-@\t\r" and s and id(fmt) in self.quoted:  # stays harmless even if someone re-types or converts the cell
            fmt = self.quoted[id(fmt)]
        ws.write_string(r, c, s, fmt)

    def bytes(self) -> bytes:
        self.wb.close()
        return self.buf.getvalue()


def build(resumes: list[dict], files: list[dict], cols: list[dict]) -> bytes:
    """resumes: store rows with result; files: store rows. Returns the .xlsx as bytes."""
    b = _Book()
    on = [c for c in cols if c["on"]]
    names = {f["id"]: f["info"]["name"] for f in files}
    done = [r for r in resumes if r["result"]]
    who = {r["id"]: r["result"]["fields"]["full_name"]["value"] for r in done}

    ws = b.sheet("Candidates", [c["name"] for c in on], [WIDTHS.get(c["key"], 18) for c in on], len(done))
    for i, r in enumerate(done, 1):
        for c, col in enumerate(on):
            k = col["key"]
            if k == "source_file":
                b.put(ws, i, c, names.get(r["file"], ""), b.text)
            elif k == "pages":
                b.put(ws, i, c, page_text(r), b.text)
            else:
                v = r["result"]["fields"][k]
                bad = bool(v["doubt"]) and not v.get("ok")
                if k == "experience" and r["result"].get("months") and not v.get("edited") and v["value"]:
                    ws.write_number(i, c, round(r["result"]["months"] / 12, 1), b.years_doubt if bad else b.years)
                elif k == "graduation_year" and re.fullmatch(r"(19|20)\d\d", v["value"]):
                    ws.write_number(i, c, int(v["value"]), b.whole_doubt if bad else b.whole)
                else:
                    b.put(ws, i, c, v["value"], (b.wrap_doubt if bad else b.wrap) if k == "skills" else b.doubt if bad else b.text)

    for name, key, spec in (("Experience", "jobs", F.JOB_COLS), ("Education", "education", F.EDU_COLS)):
        n = sum(len(r["result"][key]) for r in done)
        ws = b.sheet(name, ["Full name", "Email", *(h for _, h in spec), "Source file"], [24, 32, *([34, 34, 16, 16] if key == "jobs" else [38, 38, 14]), 32], n)
        i = 1
        for r in done:
            for row in r["result"][key]:
                b.put(ws, i, 0, who[r["id"]], b.text)
                b.put(ws, i, 1, r["result"]["fields"]["email"]["value"], b.text)
                for c, (k, _) in enumerate(spec, 2):
                    v = row[k]
                    b.put(ws, i, c, v["value"], b.doubt if v["doubt"] and not v.get("ok") else b.text)
                b.put(ws, i, len(spec) + 2, names.get(r["file"], ""), b.text)
                i += 1

    issues = [x for r in done for x in review_items(r, names, who, cols)]
    waiting = [r for r in resumes if not r["result"]]
    issues += [("", names.get(r["file"], ""), page_text(r), "Whole resume", "", "This resume has not been processed yet.") for r in waiting]
    ws = b.sheet("Needs Review", ["Full name", "Source file", "Pages", "Field", "Value", "Why it needs a look"], [24, 32, 9, 24, 40, 70], len(issues))
    for i, row in enumerate(issues, 1):
        for c, v in enumerate(row):
            b.put(ws, i, c, v, b.text)

    ws = b.sheet("Processing Log", ["File", "From ZIP", "Type", "Pages", "Resumes", "Result", "Details"], [36, 28, 9, 9, 10, 14, 80], len(files))
    per = {}
    for r in resumes:
        per[r["file"]] = per.get(r["file"], 0) + 1
    for i, f in enumerate(files, 1):
        ok = f["state"] == "read"
        row = (f["info"]["name"], f["info"].get("zip", ""), f["kind"].upper() if f["kind"] != "other" else "", f["pages"] or "", per.get(f["id"], 0) or "",
               "Read" if ok else "Skipped" if f["state"] == "failed" else "Not read yet", "" if ok else file_text(f["code"]) if f["code"] else "Processing was stopped before this file.")
        for c, v in enumerate(row):
            b.put(ws, i, c, v, b.text)
    return b.bytes()


def page_text(r: dict) -> str:
    return str(r["first"] + 1) if r["first"] == r["last"] else f"{r['first'] + 1}-{r['last'] + 1}"


def review_items(r: dict, names: dict, who: dict, cols: list[dict]) -> list[tuple]:
    res, label = r["result"], {c["key"]: c["name"] for c in cols}
    base = (who[r["id"]], names.get(r["file"], ""), page_text(r))
    out = [(*base, "Whole resume", "", RESUME.get(f, f)) for f in res["flags"]]
    out += [(*base, label.get(k, k), v["value"], DOUBTS.get(v["doubt"], v["doubt"])) for k, v in res["fields"].items() if v["doubt"] and not v.get("ok")]
    for key, word, spec in (("jobs", "Job", F.JOB_COLS), ("education", "Education", F.EDU_COLS)):
        out += [(*base, f"{word} {i}: {h}", row[k]["value"], DOUBTS.get(row[k]["doubt"], row[k]["doubt"]))
                for i, row in enumerate(res[key], 1) for k, h in spec if row[k]["doubt"] and not row[k].get("ok")]
    return out


def save(data: bytes, path: Path, password: str | None = None) -> Path:
    """Writes to a new file only. Returns the name actually used."""
    if password:
        from msoffcrypto.format.ooxml import OOXMLFile
        out = io.BytesIO()
        OOXMLFile(io.BytesIO(data)).encrypt(password, out)
        data = out.getvalue()
    for _ in range(50):
        path = free_path(path)
        try:
            with open(path, "xb") as f:  # "x" refuses to open a file that already exists
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            return path
        except FileExistsError:
            continue
    raise OSError("no free file name")
