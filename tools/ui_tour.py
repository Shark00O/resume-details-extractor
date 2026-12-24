"""Drives the real window through a whole batch of fake resumes and saves a picture of every screen.

Usage: ui_tour.py <out folder> [--theme light|dark] [--scale 1.0] [--size 1280x800]
"""
from __future__ import annotations

import argparse
import io
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
a = argparse.ArgumentParser()
a.add_argument("out"); a.add_argument("--theme", default="light"); a.add_argument("--scale", default="1"); a.add_argument("--size", default="1280x800"); a.add_argument("--keep")
z = a.parse_args()
os.environ["QT_SCALE_FACTOR"] = z.scale


def demo(folder: Path) -> None:
    """Ordinary files, one bundle of three resumes, and three files that cannot be read."""
    import pypdfium2 as pdfium
    src = ROOT / "fake_data" / "final"
    names = [p.name for p in sorted(src.iterdir()) if p.suffix != ".json"][:9]
    for n in names:
        shutil.copy(src / n, folder / n)
    out = pdfium.PdfDocument.new()
    for p in sorted(src.glob("*.pdf"))[20:23]:
        out.import_pages(pdfium.PdfDocument(str(p)))
    b = io.BytesIO(); out.save(b); (folder / "campus-drive-bundle.pdf").write_bytes(b.getvalue())
    (folder / "damaged.pdf").write_bytes(b"%PDF-1.7 broken" + os.urandom(500))
    (folder / "old-resume.doc").write_bytes(b"\xd0\xcf\x11\xe0" + bytes(600))
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(folder / "locked.pdf"), encrypt=StandardEncryption("secret", ownerPassword="x")); c.drawString(80, 700, "hidden"); c.save()


def main() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from resume_extractor.engine.pipeline import prepare_access
    from resume_extractor.ui import theme
    from resume_extractor.ui.state import App
    from resume_extractor.ui.window import Window
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    data = Path(z.keep or tempfile.mkdtemp(prefix="rde_ui_")); files = Path(tempfile.mkdtemp(prefix="rde_demo_")); demo(files)
    prepare_access()
    q = QApplication([]); q.setStyle(theme.Look()); q.setFont(theme.ui_font())
    app = App(data); app.settings["theme"] = z.theme
    w = Window(app); w.setAttribute(Qt.WA_DontShowOnScreen); w.resize(*map(int, z.size.split("x"))); w.show(); w.begin()

    def wait(cond, secs=300):
        end = time.time() + secs
        while time.time() < end:
            q.processEvents(); time.sleep(0.01)
            if cond():
                for _ in range(25):
                    q.processEvents(); time.sleep(0.01)
                return
        raise SystemExit("timed out waiting; state=" + str(app.store.batch_state(app.batch)))
    n = [0]

    def snap(name):
        for _ in range(20):
            q.processEvents(); time.sleep(0.005)
        n[0] += 1
        w.grab().save(str(out / f"{n[0]:02d}-{name}.png")); print("saved", name)
    snap("welcome")
    w.new_batch(); snap("add-empty")
    w.add_paths([str(files)]); wait(lambda: not app.busy and w.screens["add"].go.isEnabled()); snap("add")
    w.start_reading(); wait(lambda: w.stack.currentWidget() is w.screens.get("split")); snap("split-check")
    w.screens["split"].go.click(); wait(lambda: w.screens["process"].done_n >= 3); snap("processing")
    wait(lambda: app.store.batch_state(app.batch) == "done" and not app.busy); snap("finished")
    w.show_results(); wait(lambda: w.screens["results"].model.rowCount() > 0); r = w.screens["results"]
    r.grid.setCurrentIndex(r.proxy.index(0, 3)); snap("results"); r.next_issue(); snap("results-doubt"); r.tabs.setCurrentIndex(1); snap("results-jobs")
    w.go_to("export"); snap("export"); w.screens["export"].protect.setChecked(True); snap("export-password")
    for k in ("history", "settings", "help"):
        w.go_to(k); snap(k)
    print("resumes", r.model.rowCount(), "files", len(app.store.files(app.batch)), {f["code"] for f in app.store.files(app.batch) if f["code"]})
    app.shutdown()


main()
