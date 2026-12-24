"""Shared pieces of the reader process."""
from __future__ import annotations

import unicodedata
import zlib

import cv2
import numpy as np

from .layout import read_order

LIMITS = {"file_bytes": 50 << 20, "pages": 300, "pixels": 50_000_000, "zip_files": 5000, "zip_total": 2 << 30, "zip_ratio": 200, "docx_xml": 60 << 20,
          "page_chars": 60_000}


class ReadError(Exception):
    """A problem with the file itself. The code is safe to log; it never contains resume text."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


_DROP = dict.fromkeys([0xAD, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069])


def clean(s: str) -> str:
    s = unicodedata.normalize("NFKC", s.translate(_DROP))
    return "".join(ch for ch in s if ch.isprintable())


def rules(gray: np.ndarray) -> tuple[list, list]:
    """Straight lines drawn on the page: vertical (x, y0, y1) and horizontal (y, x0, x1), in pixels."""
    diff = cv2.absdiff(gray, cv2.medianBlur(gray, 9))
    mask = (diff > 18).astype(np.uint8)
    v = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((26, 1), np.uint8))
    h = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, 60), np.uint8))
    vs, hs = [], []
    for m, vertical in ((v, True), (h, False)):
        n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((3, 3), np.uint8)))
        for x, y, w, hh, _ in st[1:400]:
            if vertical and w <= 9:
                vs.append((x + w / 2, y, y + hh))
            elif not vertical and hh <= 9:
                hs.append((y + hh / 2, x, x + w))
    return vs, hs


def page_result(index: int, img: np.ndarray, words: list, *, ocr: bool, hidden: int = 0, links: list | None = None, lines=None, scan: bool = False) -> tuple[dict, bytes]:
    """Build the message for one page. `img` is BGR; word positions are in the pixels of `img`."""
    H, W = img.shape[:2]
    if lines is None:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lines = read_order(words, *rules(gray))
    out, chars = [], 0
    for ws, breaks in lines:
        row = []
        for t, x0, y0, x1, y1, c in ws:
            chars += len(t) + 1
            row.append([t, round(max(0, x0) / W, 5), round(max(0, y0) / H, 5), round(min(W, x1) / W, 5), round(min(H, y1) / H, 5), round(c, 3)])
        if chars > LIMITS["page_chars"]:
            break
        out.append({"w": row, "b": breaks})
    for uri, box in links or []:
        out.append({"w": [["Link:", *box, 1.0], [uri, *box, 1.0]], "b": [], "link": True})
    # Fewer colour levels keep the encrypted store small; the parent only ever sees raw pixels.
    side = max(H, W)
    if side > 1500:
        img = cv2.resize(img, (round(W * 1500 / side), round(H * 1500 / side)), interpolation=cv2.INTER_AREA)
    if scan:
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        px = ((g.astype(np.uint16) + 8) // 17 * 17).clip(0, 255).astype(np.uint8)
        ch = 1
    else:
        px = np.where(img >= 248, 255, img & 0xF0)[:, :, ::-1].astype(np.uint8)
        ch = 3
    raw = zlib.compress(np.ascontiguousarray(px).tobytes(), 3)
    return {"t": "page", "i": index, "w": px.shape[1], "h": px.shape[0], "ch": ch, "lines": out, "ocr": ocr, "hidden": hidden}, raw


_ocr = None


def ocr_page(index: int, img: np.ndarray) -> tuple[dict, bytes]:
    global _ocr
    if _ocr is None:
        from .ocr import Ocr
        _ocr = Ocr()
    img, words = _ocr.page(img)
    words = [(clean(w[0]), *w[1:]) for w in words]
    return page_result(index, img, [w for w in words if w[0]], ocr=True, scan=True)
