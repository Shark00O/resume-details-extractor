"""PDFs that place every letter on its own, as web browsers do. The spaces PDFium guesses between such letters are not real."""
import io

import pypdfium2 as pdfium
import pypdfium2.raw as c
import pytest
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from resume_extractor.reader import pdf


def make(texts, step=13.0):
    """Two full columns with one text command per letter. PDFium then takes the page for vertical writing and puts a line break after each letter."""
    b = io.BytesIO()
    page = canvas.Canvas(b, pagesize=(595, 842))
    for left in (45, 420):
        for n in range(58):
            x, t = left, texts[n % len(texts)]
            for ch in t:
                if ch != " ":
                    o = page.beginText(x, 800 - step * n)
                    o.setFont("Helvetica", 11)
                    o.textOut(ch)
                    page.drawText(o)
                x += stringWidth(ch, "Helvetica", 11)
    page.save()
    return b.getvalue()


def lines_of(data):
    return [" ".join(w[0] for w in ln["w"]) for m, _ in pdf.read(data) if m["t"] == "page" for ln in m["lines"]]


@pytest.mark.parametrize("step", [12.0, 13.0])
def test_letters_placed_one_by_one_stay_together(step):
    texts = ["Pebble & Pine, Chennai", "Lean Six Sigma Belt", "Inventory planning"]
    data = make(texts, step)
    tp = pdfium.PdfDocument(data)[0].get_textpage()
    raw = "".join(chr(c.FPDFText_GetUnicode(tp, k)) for k in range(12))
    assert "P\r\ne\r\nb" in raw, "this page no longer shows the problem, so the test would prove nothing"
    assert set(" ".join(lines_of(data)).split()) == set(" ".join(texts).split())


def test_hyphen_at_the_end_of_a_line_is_kept():
    b = io.BytesIO()
    page = canvas.Canvas(b)
    for n, t in enumerate(["linkedin.com/in/asha-verma-", "92 is the rest of the address", "AWS Certified Solutions Architect -", "Associate"] + ["Some more ordinary words to fill the page with text."] * 4):
        page.drawString(60, 760 - 14 * n, t)
    page.save()
    got = lines_of(b.getvalue())
    assert got[0] == "linkedin.com/in/asha-verma-" and got[2].endswith("-")
