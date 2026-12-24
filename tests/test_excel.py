import io

import msoffcrypto
import openpyxl
import pytest
from resume_extractor import fields as F
from resume_extractor.export import excel

NASTY = ['=cmd|"/c calc"!A1', "+1+1", "-2+3", "@SUM(1)", "=HYPERLINK(\"http://evil.example\",\"x\")", "http://evil.example/x", "\t=1+1", "\x00\x07bell", "x" * 40000]


def val(v="", doubt="", **k):
    return {"value": v, "source": v, "spans": [], "doubt": doubt, **k}


def resume(i=1, **f):
    fields = {k: val() for k in F.KEYS if k not in F.READ_ONLY}
    fields |= {k: v if isinstance(v, dict) else val(v) for k, v in f.items()}
    return {"id": i, "file": 1, "first": 0, "last": 1, "state": "done", "result": {"fields": fields, "jobs": [{k: val(f"={k}") for k, _ in F.JOB_COLS}],
            "education": [{k: val(k) for k, _ in F.EDU_COLS}], "months": 93, "flags": []}}


FILES = [{"id": 1, "kind": "pdf", "state": "read", "code": "", "pages": 2, "info": {"name": "=evil.pdf"}}, {"id": 2, "kind": "pdf", "state": "failed", "code": "locked", "pages": 0, "info": {"name": "b.pdf"}}]


def load(data):
    return openpyxl.load_workbook(io.BytesIO(data))


def test_sheets_and_style():
    wb = load(excel.build([resume(full_name="A B", phone="+91 98765 00000", experience="7 yrs 9 mos")], FILES, F.columns(None)))
    assert wb.sheetnames == ["Candidates", "Experience", "Education", "Needs Review", "Processing Log"]
    for ws in wb:
        assert ws.freeze_panes == "B2" and ws.auto_filter.ref and ws["A1"].font.bold
    ws = wb["Candidates"]
    heads = [c.value for c in ws[1]]
    phone = ws.cell(2, heads.index("Phone") + 1)
    assert phone.value == "+91 98765 00000" and phone.data_type == "s" and phone.number_format == "@"
    assert ws.cell(2, heads.index("Total experience") + 1).value == 7.8
    assert "locked with a password" in wb["Processing Log"]["G3"].value


@pytest.mark.parametrize("text", NASTY)
def test_resume_text_never_becomes_a_formula(text):
    wb = load(excel.build([resume(full_name=text, email=val(text, "not_found"), skills=text)], FILES, F.columns(None)))
    for ws in wb:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f" and c.hyperlink is None, (ws.title, c.coordinate)


def test_columns_can_be_switched_renamed_and_reordered():
    cols = F.columns([{"key": "phone", "name": "Mobile", "on": True}, {"key": "full_name", "name": "Name", "on": True}] + [{"key": k, "name": n, "on": False} for k, n in F.DEFAULT if k not in ("phone", "full_name")])
    ws = load(excel.build([resume(full_name="A B", phone="1")], FILES, cols))["Candidates"]
    assert [c.value for c in ws[1]] == ["Mobile", "Name"] and [c.value for c in ws[2]] == ["1", "A B"]


def test_damaged_column_settings_are_repaired():
    assert [c["key"] for c in F.columns([{"key": "nope"}, 5, {"key": "email"}, {"key": "email"}])][:2] == ["email", "full_name"]


def test_never_overwrites(tmp_path):
    p = tmp_path / "out.xlsx"
    p.write_bytes(b"mine")
    a, b = excel.save(b"1", p), excel.save(b"2", p)
    assert p.read_bytes() == b"mine" and (a.name, b.name) == ("out (2).xlsx", "out (3).xlsx")


def test_password_file(tmp_path):
    data = excel.build([resume(full_name="Zebulon Quixworth")], FILES, F.columns(None))
    p = excel.save(data, tmp_path / "s.xlsx", "s3cret-pass")
    raw = p.read_bytes()
    assert raw[:4] == b"\xd0\xcf\x11\xe0" and b"xl/workbook" not in raw
    f, out = msoffcrypto.OfficeFile(io.BytesIO(raw)), io.BytesIO()
    f.load_key(password="s3cret-pass")
    f.decrypt(out)
    assert load(out.getvalue())["Candidates"]["A2"].value == "Zebulon Quixworth"
    with pytest.raises(Exception):  # noqa: B017 - any failure is right for a wrong password
        g = msoffcrypto.OfficeFile(io.BytesIO(raw))
        g.load_key(password="wrong", verify_password=True)


def test_unprocessed_resumes_are_listed_not_hidden():
    r = resume(2) | {"result": None, "state": "new"}
    ws = load(excel.build([resume(1), r], FILES, F.columns(None)))["Needs Review"]
    assert any("not been processed" in str(c.value) for row in ws.iter_rows() for c in row)
