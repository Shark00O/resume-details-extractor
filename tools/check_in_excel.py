"""Opens an exported file in real Excel, invisibly, with macros and links off. Usage: check_in_excel.py export.xlsx"""
import sys
import tempfile
from pathlib import Path

import win32com.client as com

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src")]
from resume_extractor.export import excel  # noqa: E402

src = Path(sys.argv[1]).resolve()
locked = excel.save(src.read_bytes(), Path(tempfile.mkdtemp(prefix="rde_xl_")) / "locked.xlsx", "Test-pass-123")
x = com.DispatchEx("Excel.Application")
x.Visible, x.DisplayAlerts, x.AutomationSecurity = False, False, 3
bad = 0
try:
    for path, pw in ((src, ""), (locked, "Test-pass-123")):
        b = x.Workbooks.Open(str(path), 0, True, 5, pw or "none")
        names = [s.Name for s in b.Worksheets]
        c = b.Worksheets(1)
        n = c.UsedRange.Rows.Count
        heads = {c.Cells(1, i).Text: i for i in range(1, c.UsedRange.Columns.Count + 1)}
        phone, exp = c.Cells(2, heads["Phone"]), c.Cells(2, heads["Total experience"])
        formulas = sum(s.UsedRange.HasFormula is not False for s in b.Worksheets)  # False only if no cell at all has one
        links = sum(s.Hyperlinks.Count for s in b.Worksheets)
        print(f"{'password' if pw else 'normal':9} opens: {names}, {n - 1} candidates, phone {phone.Text!r} ({type(phone.Value).__name__}), experience shows {exp.Text!r}, formulas {formulas}, links {links}, filter {c.AutoFilterMode}")
        bad += formulas or links or not isinstance(phone.Value, str) or "#" in phone.Text
        b.Close(False)
    try:
        x.Workbooks.Open(str(locked), 0, True, 5, "wrong-password")
        bad += 1
        print("FAIL: opened with a wrong password")
    except Exception:
        print("a wrong password is refused by Excel")
finally:
    x.Quit()
    locked.unlink()
    locked.parent.rmdir()
print("EXCEL OK" if not bad else "PROBLEMS")
