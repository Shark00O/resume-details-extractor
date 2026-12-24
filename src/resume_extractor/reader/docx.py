"""Word files. Reads the XML directly with entities and DTDs refused; macros, remote templates and linked pictures are never touched.

Word files have no fixed pages, so the text is drawn onto plain preview pages. That gives every value a place to highlight.
"""
from __future__ import annotations

import io
import os
import re
from collections.abc import Iterator

import cv2
import numpy as np
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from PIL import Image, ImageDraw, ImageFont

from .archive import read_member, safe_open
from .common import LIMITS, ReadError, clean, ocr_page, page_result

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PW, PH, M = 960, 1358, 70
MAX_BLOCKS = 6000


class Para:
    __slots__ = ("runs", "level", "bullet", "links")

    def __init__(self):
        self.runs: list[tuple[str, bool, float]] = []
        self.level, self.bullet, self.links = 0, False, []

    @property
    def text(self) -> str:
        return "".join(r[0] for r in self.runs)


def _xml(z, name: str, budget: list[int]):
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    raw = read_member(z, info, budget[0])
    budget[0] -= len(raw)
    try:
        return ET.fromstring(raw, forbid_dtd=True)
    except DefusedXmlException:
        raise ReadError("unsafe_xml") from None
    except Exception:
        raise ReadError("corrupt") from None


def _on(el) -> bool:
    return el is not None and el.get(W + "val", "1") not in ("0", "false", "none")


def _para(p, rels: dict) -> tuple[Para, list]:
    out, boxes = Para(), []

    def run(r):
        pr = r.find(W + "rPr")
        bold = pr is not None and _on(pr.find(W + "b"))
        if pr is not None and _on(pr.find(W + "vanish")):
            return
        size = 0.0
        if pr is not None and pr.find(W + "sz") is not None:
            v = pr.find(W + "sz").get(W + "val", "0")
            size = float(v) / 2 if v.isdigit() else 0.0
        if 0 < size < 3:
            return
        for x in r:
            if x.tag == W + "t":
                out.runs.append((x.text or "", bold, size))
            elif x.tag == W + "tab":
                out.runs.append(("\t", bold, size))
            elif x.tag in (W + "br", W + "cr"):
                out.runs.append(("\n", bold, size))
            elif x.tag == W + "noBreakHyphen":
                out.runs.append(("-", bold, size))
            else:
                boxes.extend(_boxes(x))

    def walk(node, depth=0):
        if depth > 30:
            return
        for x in node:
            if x.tag == W + "r":
                run(x)
            elif x.tag == W + "hyperlink":
                uri = rels.get(x.get(R + "id", ""), "")
                if uri:
                    out.links.append(uri)
                walk(x, depth + 1)
            elif x.tag == W + "pPr":
                st = x.find(W + "pStyle")
                name = (st.get(W + "val", "") if st is not None else "").lower()
                out.level = 1 if name.startswith(("heading", "title")) else 0
                out.bullet = "bullet" in name or x.find(W + "numPr") is not None
            elif x.tag not in (W + "del", W + "moveFrom"):  # deleted text stays deleted
                walk(x, depth + 1)
    walk(p)
    return out, boxes


def _boxes(node, depth=0) -> list:
    """Text boxes. Word stores each one twice (new and old format); only the first is used."""
    if depth > 25:
        return []
    if node.tag == W + "txbxContent":
        return [node]
    if node.tag.endswith("}Fallback"):
        return []
    out = []
    for x in node:
        out += _boxes(x, depth + 1)
    return out


def _blocks(body, rels: dict, depth=0) -> list:
    """Paragraphs and tables in order. A table becomes ("row", [cells]) or, when used for page layout, its cells one by one."""
    out = []
    if body is None or depth > 12:
        return out
    for el in body:
        if len(out) > MAX_BLOCKS:
            break
        if el.tag == W + "p":
            p, boxes = _para(el, rels)
            inner = []
            for b in boxes:
                inner += _blocks(b, rels, depth + 1)
            out += inner
            if p.text.strip() or p.links:
                out.append(("p", p))
        elif el.tag == W + "tbl":
            for tr in _table_rows(el):
                cells = [_blocks(tc, rels, depth + 1) for tc in tr if tc.tag == W + "tc"]
                cells = [c for c in cells if c]
                if not cells:
                    continue
                if len(cells) > 1 and all(len(c) <= 3 and all(k == "p" for k, _ in c) for c in cells):
                    out.append(("row", [[p for _, p in c] for c in cells]))
                else:
                    for c in cells:
                        out += c
        elif el.tag in (W + "sdt", W + "sdtContent", W + "ins", W + "moveTo", W + "customXml", W + "smartTag"):
            out += _blocks(el, rels, depth + 1)
    return out


def _table_rows(tbl, depth=0) -> list:
    """Rows of this table only. Rows of a table inside a cell belong to that cell and are read there."""
    out = []
    for x in tbl:
        if x.tag == W + "tr":
            out.append(x)
        elif x.tag in (W + "sdt", W + "sdtContent", W + "ins", W + "customXml") and depth < 8:
            out += _table_rows(x, depth + 1)
    return out


class Painter:
    """Draws blocks on preview pages and remembers where each word went."""

    def __init__(self):
        f = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")
        self.files = [os.path.join(f, x) for x in ("segoeui.ttf", "segoeuib.ttf")]
        self.cache: dict = {}
        self.pages: list[Image.Image] = []
        self.lines: list[list] = []
        self.new_page()

    def font(self, size: int, bold: bool):
        k = (size, bold)
        if k not in self.cache:
            try:
                self.cache[k] = ImageFont.truetype(io.BytesIO(open(self.files[bold], "rb").read()), size)
            except OSError:
                self.cache[k] = ImageFont.load_default(size)
        return self.cache[k]

    def new_page(self):
        if len(self.pages) >= 60:
            raise ReadError("too_many_pages")
        self.pages.append(Image.new("RGB", (PW, PH), "white"))
        self.d = ImageDraw.Draw(self.pages[-1])
        self.y = float(M)
        self.lines.append([])

    def flow(self, p: Para, x0: float, x1: float, y: float, draw: bool, words: list, breaks: list) -> float:
        """Lay a paragraph out between x0 and x1; returns the y below it."""
        x, line_h = x0, 0.0
        if p.bullet:
            if draw:
                self.d.ellipse((x0 + 4, y + 9, x0 + 9, y + 14), fill="#444444")
            x0 += 18
            x = x0
        parts = []
        for text, bold, size in p.runs:
            px = round(min(max(size or (13 if p.level else 10.5), 7), 26) * 1.5)
            parts += [(t, bold or p.level > 0, px) for t in re.findall(r"\t|\n|[^\S\t\n]+|\S+", text)]
        glue, big_gap = False, False
        for t, bold, px in parts:
            f = self.font(px, bold)
            lh = px * 1.4
            if t == "\n":
                x, y, line_h, glue = x0, y + (line_h or lh), 0.0, False
                big_gap = True
                continue
            if t == "\t":
                x, glue, big_gap = min(x + 60, x1 - 40), False, True
                continue
            if t.isspace():
                x, glue = x + f.getlength(" "), False
                continue
            t = clean(t)
            if not t:
                continue
            wid = f.getlength(t)
            if x + wid > x1 and x > x0 and not glue:
                x, y, line_h = x0, y + line_h, 0.0
            line_h = max(line_h, lh)
            if draw:
                self.d.text((x, y), t, font=f, fill="#1A1A1A")
            if glue and words:  # one word split over several runs
                w = words[-1]
                words[-1] = (w[0] + t, w[1], min(w[2], y), x + wid, max(w[4], y + lh), 1.0)
            else:
                if big_gap and words:
                    breaks.append(len(words))
                words.append((t, x, y, x + wid, y + lh, 1.0))
            big_gap = False
            x, glue = x + wid, True
        return y + (line_h or 0)

    def para(self, p: Para):
        w, b = [], []
        h = self.flow(p, M, PW - M, 0, False, [], [])
        if self.y + h > PH - M and self.y > M:
            self.new_page()
        self.y = self.flow(p, M, PW - M, self.y, True, w, b) + 6
        self.keep(w, b)

    def keep(self, w: list, b: list):
        """Paragraphs longer than a page are clipped in the picture but kept in full as text."""
        if w:
            self.lines[-1].append((w, b))

    def row(self, cells: list):
        n = len(cells)
        cw = (PW - 2 * M) / n
        heights = []
        for c in cells:
            y = 0.0
            for p in c:
                y = self.flow(p, 0, cw - 14, y, False, [], [])
            heights.append(y)
        h = max(heights) + 12
        if self.y + h > PH - M and self.y > M:
            self.new_page()
        ws, bs = [], []
        for i, c in enumerate(cells):
            x = M + i * cw
            self.d.rectangle((x, self.y, x + cw, self.y + h), outline="#B8BEC6")
            y, w = self.y + 6, []
            for p in c:
                y = self.flow(p, x + 7, x + cw - 7, y, True, w, [])
            if w and ws:
                bs.append(len(ws))
            ws += w
        self.y += h
        self.keep(ws, bs)


def _rels(z, part: str, budget) -> dict:
    root = _xml(z, f"word/_rels/{part}.rels", budget)
    if root is None:
        return {}
    return {r.get("Id"): clean(r.get("Target", ""))[:400] for r in root
            if r.get("Type", "").endswith("/hyperlink") and r.get("Target", "").lower().startswith(("http://", "https://", "mailto:", "tel:"))}


def read(data: bytes) -> Iterator[tuple[dict, bytes]]:
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ReadError("locked")  # password-protected .docx files use this container, as do old .doc files
    z = safe_open(data)
    names = z.namelist()
    if len(names) > LIMITS["zip_files"]:
        raise ReadError("zip_too_many")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        raise ReadError("macros")
    if "word/document.xml" not in names:
        raise ReadError("corrupt")
    budget = [LIMITS["docx_xml"]]
    blocks = []
    heads = sorted(n for n in names if re.fullmatch(r"word/header\d*\.xml", n))[:6]
    for n in heads:
        root = _xml(z, n, budget)
        blocks += _blocks(root, _rels(z, n[5:], budget))
    seen = {t for t in (_text(b) for b in blocks)}
    doc = _xml(z, "word/document.xml", budget)
    body = doc.find(W + "body") if doc is not None else None
    if body is None:
        raise ReadError("corrupt")
    main = _blocks(body, _rels(z, "document.xml", budget))
    letters = sum(len(_text(b)) for b in main)
    foot = []
    for n in sorted(n for n in names if re.fullmatch(r"word/footer\d*\.xml", n))[:6]:
        foot += [b for b in _blocks(_xml(z, n, budget), _rels(z, n[5:], budget)) if _text(b) not in seen]
    blocks = _unique(blocks) + main + _unique(foot)
    pics = []
    if letters < 80:  # a scan pasted into Word
        for i in z.infolist():
            if re.fullmatch(r"word/media/[^/]+\.(png|jpe?g)", i.filename, re.I) and len(pics) < 20:
                pics.append(read_member(z, i, LIMITS["file_bytes"]))
    pt = Painter()
    links = []
    for kind, b in blocks:
        if kind == "p":
            pt.para(b)
            links += [(u, len(pt.pages) - 1, pt.lines[-1][-1] if pt.lines[-1] else None) for u in b.links]
        else:
            pt.row(b)
            links += [(u, len(pt.pages) - 1, pt.lines[-1][-1] if pt.lines[-1] else None) for c in b for p in c for u in p.links]
    from .images import load, slices
    scans = []
    for p in pics:
        try:
            im = load(p)
            if min(im.shape[:2]) > 500:
                scans += slices(im)
        except ReadError:
            continue
    drawn = len(pt.pages) if any(pt.lines) or not scans else 0
    yield {"t": "info", "pages": drawn + len(scans), "real_pages": _page_count(z, budget)}, b""
    for i in range(drawn):
        img = cv2.cvtColor(np.asarray(pt.pages[i]), cv2.COLOR_RGB2BGR)
        ls = []
        for u, pg, ln in links:
            if pg == i and ln:
                w = ln[0]
                ls.append((u, (round(w[0][1] / PW, 5), round(w[0][2] / PH, 5), round(min(1, w[-1][3] / PW), 5), round(min(1, w[-1][4] / PH), 5))))
        yield page_result(i, img, [], ocr=False, lines=pt.lines[i], links=list(dict.fromkeys(ls)))
    for k, im in enumerate(scans):
        yield ocr_page(drawn + k, im.copy())


def _text(b) -> str:
    kind, v = b
    return v.text.strip() if kind == "p" else " ".join(p.text.strip() for c in v for p in c)


def _unique(bs: list) -> list:
    seen, out = set(), []
    for b in bs:
        t = _text(b)
        if t not in seen:
            seen.add(t)
            out.append(b)
    return out


def _page_count(z, budget) -> int | None:
    try:
        root = _xml(z, "docProps/app.xml", budget)
    except ReadError:
        return None
    for el in root if root is not None else []:
        if el.tag.endswith("}Pages") and (el.text or "").isdigit():
            return int(el.text)
    return None
