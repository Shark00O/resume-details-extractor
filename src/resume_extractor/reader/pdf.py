"""PDF pages to words, using PDFium. Scripts, forms and attachments are never loaded."""
from __future__ import annotations

import ctypes
from collections.abc import Iterator

import cv2
import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as c

from .common import LIMITS, ReadError, clean, ocr_page, page_result

SCALE = 1.6      # about 115 dpi for display
OCR_SCALE = 2.4  # about 170 dpi for scans


def read(data: bytes) -> Iterator[tuple[dict, bytes]]:
    if b"%PDF-" not in data[:1024]:
        raise ReadError("not_a_pdf")
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        raise ReadError("locked" if "assword" in str(e) else "corrupt") from None
    n = len(doc)
    if n == 0:
        raise ReadError("no_pages")
    if n > LIMITS["pages"]:
        raise ReadError("too_many_pages")
    yield {"t": "info", "pages": n}, b""
    for i in range(n):
        try:
            page = doc[i]
            yield _page(i, page)
            page.close()
        except (pdfium.PdfiumError, MemoryError, ValueError):
            yield {"t": "badpage", "i": i}, b""


def _scale(page, want: float) -> float:
    w, h = page.get_size()
    if w < 1 or h < 1:
        raise ValueError("empty page")
    return min(want, 5000 / max(w, h))


def _page(i: int, page) -> tuple[dict, bytes]:
    s = _scale(page, SCALE)
    img = page.render(scale=s, may_draw_forms=False).to_numpy()
    img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR) if img.shape[2] == 4 else img.copy()
    words, hidden, junk = _words(page, img)
    letters = sum(len(w[0]) for w in words)
    if letters < 40 or junk > 0.25 or (letters < 250 and _picture_share(page) > 0.5):
        if letters < 40 and _blank(img):
            return page_result(i, img, words, ocr=False, hidden=hidden)
        big = page.render(scale=_scale(page, OCR_SCALE), may_draw_forms=False).to_numpy()
        big = cv2.cvtColor(big, cv2.COLOR_BGRA2BGR) if big.shape[2] == 4 else big.copy()
        meta, raw = ocr_page(i, big)
        if sum(len(w[0]) for ln in meta["lines"] for w in ln["w"]) >= letters:
            return meta, raw
    return page_result(i, img, words, ocr=False, hidden=hidden, links=_links(page, img))


def _blank(img: np.ndarray) -> bool:
    return float(img.std()) < 1.0


def _picture_share(page) -> float:
    w, h = page.get_size()
    area = 0.0
    for k, o in enumerate(page.get_objects(max_depth=2)):
        if k > 2000:
            break
        if o.type == c.FPDF_PAGEOBJ_IMAGE:
            x0, y0, x1, y1 = o.get_bounds()
            area = max(area, (x1 - x0) * (y1 - y0))
    return area / (w * h)


def _words(page, img: np.ndarray):
    H, W = img.shape[:2]
    tp = page.get_textpage()
    n = min(tp.count_chars(), LIMITS["page_chars"])
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    rect, px, py = c.FS_RECTF(), ctypes.c_int(), ctypes.c_int()
    words, cur, box, bad = [], "", None, 0
    maybe = False  # PDFium guessed a space or a new line here; it counts only if there really is a gap (some programs place every letter on its own)

    def flush():
        nonlocal cur, box, maybe
        t = clean(cur)
        if t and box:
            words.append((t, *box, 1.0))
        cur, box, maybe = "", None, False

    for k in range(n):
        u = c.FPDFText_GetUnicode(tp, k)
        if u in (2, 0xFFFE) and c.FPDFText_IsHyphen(tp, k) == 1:
            u = 0x2D  # PDFium hides a hyphen at the end of a line, but it is printed: "name-" / "92"
        if u in (0, 0xFFFE, 0xFFFF) or 0xD800 <= u <= 0xDFFF or u > 0x10FFFF:
            continue
        ch = chr(u)
        if ch.isspace() or ch == "\xa0":
            if c.FPDFText_IsGenerated(tp, k) == 1:
                maybe = True
            else:
                flush()
            continue
        if u == 0xFFFD or 0xE000 <= u <= 0xF8FF:  # unreadable or private symbol (often an icon)
            bad += 1
            flush()
            continue
        if not c.FPDFText_GetLooseCharBox(tp, k, rect):
            continue
        c.FPDF_PageToDevice(page, 0, 0, W * 16, H * 16, 0, rect.left, rect.top, px, py)
        ax, ay = px.value / 16, py.value / 16
        c.FPDF_PageToDevice(page, 0, 0, W * 16, H * 16, 0, rect.right, rect.bottom, px, py)
        bx, by = px.value / 16, py.value / 16
        x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
        h = y1 - y0
        if box and (maybe and x0 - box[2] > 0.09 * h or x0 - box[2] > 0.6 * h or x0 < box[2] - 1.5 * h or abs((y0 + y1) - (box[1] + box[3])) > h):
            flush()
        cur, maybe = cur + ch, False
        box = (x0, y0, x1, y1) if box is None else (min(box[0], x0), min(box[1], y0), max(box[2], x1), max(box[3], y1))
    flush()
    tp.close()
    good, hidden = [], 0
    for w in words:
        if _visible(gray, w):
            good.append(w)
        else:
            hidden += 1
    total = sum(len(w[0]) for w in words)
    return good, hidden, bad / max(1, bad + total)


def _visible(gray: np.ndarray, w) -> bool:
    _, x0, y0, x1, y1, _ = w
    if y1 - y0 < 4:  # under about 2.5 points: nobody can read it
        return False
    crop = gray[max(0, int(y0)):int(y1) + 1, max(0, int(x0)):int(x1) + 1]
    if crop.size == 0:
        return False
    return int(crop.max()) - int(crop.min()) >= 24


def _links(page, img: np.ndarray) -> list:
    """Web and mail addresses behind clickable text. They are only read as text, never opened."""
    H, W = img.shape[:2]
    pos, link, out = ctypes.c_int(0), c.FPDF_LINK(), []
    rect, px, py = c.FS_RECTF(), ctypes.c_int(), ctypes.c_int()
    while len(out) < 40 and c.FPDFLink_Enumerate(page, pos, link):
        act = c.FPDFLink_GetAction(link)
        if not act:
            continue
        size = c.FPDFAction_GetURIPath(page.pdf, act, None, 0)
        if not 4 < size < 400:
            continue
        buf = ctypes.create_string_buffer(size)
        c.FPDFAction_GetURIPath(page.pdf, act, buf, size)
        uri = clean(buf.value.decode("utf-8", "replace"))
        if not uri.lower().startswith(("http://", "https://", "mailto:", "tel:")) or " " in uri:
            continue
        box = (0.0, 0.0, 0.0, 0.0)
        if c.FPDFLink_GetAnnotRect(link, rect):
            c.FPDF_PageToDevice(page, 0, 0, 10000, 10000, 0, rect.left, rect.top, px, py)
            ax, ay = px.value / 10000, py.value / 10000
            c.FPDF_PageToDevice(page, 0, 0, 10000, 10000, 0, rect.right, rect.bottom, px, py)
            bx, by = px.value / 10000, py.value / 10000
            box = tuple(round(min(1.0, max(0.0, v)), 5) for v in (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
        out.append((uri, box))
    return list(dict.fromkeys(out))
