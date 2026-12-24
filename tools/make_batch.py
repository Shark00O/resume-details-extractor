"""Makes the big test batch: 500 fake resumes as loose files in folders, one ZIP and one 20-resume PDF, plus broken files.

Usage: make_batch.py OUT [--seed N]
"""
import argparse
import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import hostile  # noqa: E402
from fake_resumes import make_set  # noqa: E402

a = argparse.ArgumentParser(); a.add_argument("out"); a.add_argument("--seed", type=int, default=5151); z = a.parse_args()
out, tmp = Path(z.out), Path(z.out + "_tmp")
shutil.rmtree(out, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True); out.mkdir(parents=True)
make_set(tmp, "test", 500, z.seed)
ans = json.loads((tmp / "answers.json").read_text(encoding="utf-8"))
bundle, taken, truth = pdfium.PdfDocument.new(), 0, []
zipped = zipfile.ZipFile(out / "from-hr-team.zip", "w", zipfile.ZIP_DEFLATED)
for i, x in enumerate(ans):
    f = tmp / x["file"]
    if taken < 20 and x["kind"] == "pdf":
        d = pdfium.PdfDocument(str(f))
        truth.append({**x, "file": "campus-drive.pdf", "first": len(bundle), "pages": len(d)})
        bundle.import_pages(d); d.close(); taken += 1
    elif i >= 400:
        zipped.write(f, f"march/{x['file']}"); truth.append(x)
    else:
        d = out / f"folder {i // 100 + 1}"; d.mkdir(exist_ok=True); shutil.copy(f, d / x["file"]); truth.append(x)
zipped.close()
b = io.BytesIO(); bundle.save(b); (out / "campus-drive.pdf").write_bytes(b.getvalue())
c = hostile.cases()
for name, key in (("damaged.pdf", "pdf_not"), ("cut-off.docx", "docx_not_zip"), ("macros.docx", "docx_macros"), ("huge-picture.png", "png_bomb"), ("trick.docx", "docx_billion_laughs"), ("empty.pdf", "pdf_empty")):
    (out / name).write_bytes(c[key][1])
(out / "notes.txt").write_text("not a resume")
Path(z.out + "_answers.json").write_text(json.dumps(truth, ensure_ascii=False), encoding="utf-8")
shutil.rmtree(tmp)
print(f"{len(truth)} resumes: {sum(1 for t in truth if 'first' in t)} in one PDF, {len(zipfile.ZipFile(out / 'from-hr-team.zip').namelist())} in a ZIP; 7 files that must be skipped with a reason")
