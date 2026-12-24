"""Draws fake resumes (PDF, DOCX, scans) from invented people and saves the known answers.

Usage: python tools/fake_resumes.py <output folder> --pool dev|test --count 60 --seed 1
"""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
from pathlib import Path
from html import escape

import numpy as np
import pypdfium2 as pdfium
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Pt, RGBColor, Inches
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, FrameBreak, HRFlowable, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

sys.path.insert(0, str(Path(__file__).parent))
from fake_people import Person, job_dates, make_person, truth  # noqa: E402

FONTS = {}
for fam, files in {"Calibri": ("calibri", "calibrib"), "Georgia": ("georgia", "georgiab"), "Verdana": ("verdana", "verdanab"),
                   "Times": ("times", "timesbd"), "Segoe": ("segoeui", "segoeuib"), "Arial": ("arial", "arialbd")}.items():
    try:
        for suffix, f in zip(("", "-B"), files):
            pdfmetrics.registerFont(TTFont(fam + suffix, f"C:/Windows/Fonts/{f}.ttf"))
        FONTS[fam] = True
    except Exception:  # font not on this PC
        continue

HEAD = {
    "exp": ["WORK EXPERIENCE", "Professional Experience", "Employment History", "Experience", "CAREER HISTORY"],
    "edu": ["EDUCATION", "Academic Qualifications", "Education", "Educational Background"],
    "skills": ["SKILLS", "Technical Skills", "Key Skills", "Core Competencies", "Skills"],
    "certs": ["CERTIFICATIONS", "Certifications", "Licenses & Certifications", "Courses and Certifications"],
    "langs": ["LANGUAGES", "Languages Known", "Languages"],
    "sum": ["PROFILE", "Career Objective", "Professional Summary", "About Me"],
    "pers": ["PERSONAL DETAILS", "Personal Information", "Additional Information"],
}


class Ctx:
    def __init__(self, p: Person, rng: random.Random):
        self.p, self.rng = p, rng
        self.fam = rng.choice(list(FONTS))
        self.size = rng.choice([9.5, 10, 10.5, 11])
        self.accent = rng.choice(["#1F3A5F", "#7A1F3D", "#1B5E4B", "#333333", "#5B3E96"])
        self.h = {k: rng.choice(v) for k, v in HEAD.items()}
        self.white = False

    def st(self, size=0.0, bold=False, color=None, align=0, after=2.0, left=0.0):
        s = self.size + size
        c = colors.HexColor(color) if color else (colors.white if self.white else colors.black)
        return ParagraphStyle("x", fontName=self.fam + ("-B" if bold else ""), fontSize=s, leading=s * 1.28, textColor=c, alignment=align,
                              spaceAfter=after, leftIndent=left)

    def para(self, text, **k):
        return Paragraph(escape(text), self.st(**k))

    def head(self, key):
        c = "#FFFFFF" if self.white else self.accent
        return [Spacer(1, 6), Paragraph(escape(self.h[key]), self.st(2, True, c, after=1)), HRFlowable(width="100%", color=colors.HexColor(c), thickness=0.8, spaceAfter=4)]

    def place(self):
        return ", ".join(x for x in (self.p.city, self.p.state if self.p.city else None) if x)

    def phones(self):
        return [x for x in (self.p.phone, self.p.alt_phone) if x]

    def shown_name(self):
        return self.p.name.upper() if self.p.upper_name else self.p.name


def contact_bits(c: Ctx, labels: bool):
    p, r = c.p, c.rng
    out = []
    if p.email:
        out.append((r.choice(["Email: ", "E-mail: ", "Email ID - "]) if labels else "") + p.email)
    ph = c.phones()
    if ph:
        out.append((r.choice(["Phone: ", "Mobile: ", "Mob: ", "Contact No: ", "Tel: "]) if labels else "") + " / ".join(ph))
    if p.city:
        out.append((r.choice(["Location: ", "Address: ", "Current Location: "]) if labels else "") + c.place())
    if p.linkedin:
        out.append((r.choice(["LinkedIn: ", "Linkedin - "]) if labels else "") + p.linkedin)
    if p.portfolio:
        out.append((("GitHub: " if "github" in p.portfolio else "Portfolio: ") if labels else "") + p.portfolio)
    return out


def extras(c: Ctx):
    p, r = c.p, c.rng
    out = []
    if p.notice:
        out.append((r.choice(["Notice Period", "Notice period", "Availability / Notice Period"]), p.notice))
    if p.ctc:
        out.append((r.choice(["Current CTC", "Present CTC", "Current Salary"]), p.ctc))
    if p.ectc:
        out.append((r.choice(["Expected CTC", "Expected Salary", "ECTC"]), p.ectc))
    return out


def job_flow(c: Ctx, style: int, width: float):
    out = []
    for j in c.p.jobs:
        d = job_dates(j, c.p)
        loc = f", {j.location}" if j.location else ""
        if style == 0:  # title left, dates right; company below
            t = Table([[c.para(j.title, bold=True, after=0), Paragraph(escape(d), ParagraphStyle("r", parent=c.st(after=0), alignment=2))]], colWidths=[width * .62, width * .38])
            t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
            out += [t, c.para(j.company + loc)]
        elif style == 1:  # one line
            out.append(c.para(f"{j.title}, {j.company} ({d})", bold=True))
        elif style == 2:  # company first
            out += [c.para(j.company + loc, bold=True, after=0), c.para(j.title, after=0), c.para(d, size=-0.5)]
        elif style == 3:  # labelled
            out += [c.para(f"Organisation: {j.company}", after=0), c.para(f"Designation: {j.title}", after=0), c.para(f"Duration: {d}")]
        else:  # pipes
            out.append(c.para(f"{j.company} | {j.title} | {d}", bold=True))
        out += [c.para("\u2022 " + b, left=8, after=1) for b in j.bullets] + [Spacer(1, 4)]
    return out


def edu_flow(c: Ctx, style: int):
    out = []
    for e in c.p.education:
        y = f"{e.start} - {e.year}" if e.start else str(e.year)
        sc = f", {e.score}" if e.score else ""
        if style == 0:
            out += [c.para(e.degree, bold=True, after=0), c.para(f"{e.college}, {y}{sc}")]
        elif style == 1:
            out.append(c.para(f"{e.degree} from {e.college} in {e.year}{sc}"))
        else:
            out.append(c.para(f"{y}: {e.degree} - {e.college}{sc}"))
    return out


def skills_flow(c: Ctx, style: int):
    s = c.p.skills
    if style == 0:
        return [c.para(", ".join(s))]
    if style == 1:
        return [c.para("\u2022 " + x, after=0) for x in s]
    if style == 2:
        return [c.para(" | ".join(s))]
    k = max(2, len(s) // 2)
    return [c.para("Primary: " + ", ".join(s[:k]), after=0), c.para("Other: " + ", ".join(s[k:]))]


def body(c: Ctx, width: float, parts: str):
    p, r, out = c.p, c.rng, []
    for part in parts.split():
        if part == "sum" and p.summary:
            out += c.head("sum") + [c.para(p.summary)]
        elif part == "exp" and p.jobs:
            out += c.head("exp") + job_flow(c, r.randrange(5), width)
        elif part == "edu":
            out += c.head("edu") + edu_flow(c, r.randrange(3))
        elif part == "skills":
            out += c.head("skills") + skills_flow(c, r.randrange(4))
        elif part == "certs" and p.certs:
            out += c.head("certs") + [c.para("\u2022 " + x) for x in p.certs]
        elif part == "langs" and p.languages:
            out += c.head("langs") + [c.para(", ".join(p.languages) if r.random() < .6 else " | ".join(p.languages))]
        elif part == "extra" and extras(c):
            out += c.head("pers") + [c.para(f"{k}: {v}") for k, v in extras(c)]
    return out


PAGE = {"A4": A4, "letter": letter}


def build(story, templates) -> bytes:
    buf = io.BytesIO()
    BaseDocTemplate(buf, pageTemplates=templates, title="Resume", author="").build(story)
    return buf.getvalue()


def one_col(c: Ctx, header: str, order: str) -> bytes:
    W, H = PAGE[c.rng.choice(["A4", "A4", "letter"])]
    m = c.rng.choice([15, 18, 22]) * mm
    w = W - 2 * m
    al = TA_CENTER if header == "center" else 0
    s = [Paragraph(escape(c.shown_name()), c.st(10, True, c.accent, al, 2))]
    if c.p.headline:
        s.append(c.para(c.p.headline, size=1.5, align=al))
    if header == "center":
        s.append(c.para("  |  ".join(contact_bits(c, False)), align=al))
    elif header == "lines":
        s += [c.para(x, after=0) for x in contact_bits(c, True)]
    else:
        s.append(c.para("  \u2022  ".join(contact_bits(c, c.rng.random() < .5))))
    s += body(c, w, order)
    return build(s, [PageTemplate("a", [Frame(m, m, w, H - 2 * m, 0, 0, 0, 0)])])


def sidebar(c: Ctx, side: str, dark: bool) -> bytes:
    W, H = A4
    sw = W * c.rng.choice([.31, .34, .37])
    pad = 8 * mm
    sx = 0 if side == "left" else W - sw
    mx = sw if side == "left" else 0
    fill = colors.HexColor(c.accent) if dark else colors.HexColor("#EEF1F5")

    def paint(cv, _):
        cv.saveState(); cv.setFillColor(fill); cv.rect(sx, 0, sw, H, stroke=0, fill=1); cv.restoreState()

    fs = Frame(sx + pad, pad, sw - 2 * pad, H - 2 * pad, 0, 0, 0, 0)
    fm = Frame(mx + pad, pad, W - sw - 2 * pad, H - 2 * pad, 0, 0, 0, 0)
    c.white = dark
    c.size -= 0.5
    side_story = [Spacer(1, 4)] + [c.para("CONTACT", size=2, bold=True)] + [c.para(x) for x in contact_bits(c, c.rng.random() < .4)]
    side_story += body(c, sw - 2 * pad, "skills langs certs")
    c.white = False
    c.size += 0.5
    main = [Paragraph(escape(c.shown_name()), c.st(9, True, c.accent, 0, 2))] + ([c.para(c.p.headline, size=1.5)] if c.p.headline else [])
    main += body(c, W - sw - 2 * pad, "sum exp edu extra")
    later = PageTemplate("later", [Frame(mx + pad, pad, W - sw - 2 * pad, H - 2 * pad, 0, 0, 0, 0)], onPage=paint)
    first = [fs, fm] if side == "left" else [fm, fs]
    if side == "left":
        story = [NextPageTemplate("later")] + side_story + [FrameBreak()] + main
        return build(story, [PageTemplate("first", first, onPage=paint), later])
    # right sidebar: the sidebar must be drawn on page 1, so it goes first in its own frame order
    story = [NextPageTemplate("later")] + side_story + [FrameBreak()] + main
    return build(story, [PageTemplate("first", [fs, fm], onPage=paint), later])


def tables(c: Ctx) -> bytes:
    W, H = A4
    m = 16 * mm
    w = W - 2 * m
    p = c.p
    grid = TableStyle([("GRID", (0, 0), (-1, -1), .6, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6EAF0"))])
    plain = TableStyle([("GRID", (0, 0), (-1, -1), .6, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    s = [Paragraph(c.rng.choice(["CURRICULUM VITAE", "RESUME", "BIO-DATA"]), c.st(4, True, None, TA_CENTER, 6))]
    rows = [("Name", c.shown_name())]
    if p.email:
        rows.append(("Email", p.email))
    ph = c.phones()
    if ph:
        rows.append(("Mobile No.", ph[0]))
    if len(ph) > 1:
        rows.append(("Alternate No.", ph[1]))
    if p.city:
        rows.append(("Location", c.place()))
    if p.linkedin:
        rows.append(("LinkedIn", p.linkedin))
    if p.portfolio:
        rows.append(("GitHub" if "github" in p.portfolio else "Portfolio", p.portfolio))
    if p.languages:
        rows.append(("Languages Known", ", ".join(p.languages)))
    rows += extras(c)
    s.append(Table([[c.para(a, bold=True, after=0), c.para(b, after=0)] for a, b in rows], colWidths=[w * .32, w * .68], style=plain))
    if p.jobs:
        s += c.head("exp")
        data = [[c.para(x, bold=True, after=0) for x in ("Company", "Designation", "From", "To")]]
        for j in p.jobs:
            a, _, b = job_dates(j, p).replace(" \u2013 ", "|").replace(" - ", "|").replace(" to ", "|").partition("|")
            data.append([c.para(x, after=0) for x in (j.company, j.title, a, b)])
        s.append(Table(data, colWidths=[w * .36, w * .30, w * .17, w * .17], style=grid))
    s += c.head("edu")
    data = [[c.para(x, bold=True, after=0) for x in ("Qualification", "Institute", "Year", "Marks")]]
    data += [[c.para(x, after=0) for x in (e.degree, e.college, str(e.year), e.score or "-")] for e in p.education]
    s.append(Table(data, colWidths=[w * .36, w * .36, w * .12, w * .16], style=grid))
    s += body(c, w, "skills certs")
    return build(s, [PageTemplate("a", [Frame(m, m, w, H - 2 * m, 0, 0, 0, 0)])])


def split_body(c: Ctx) -> bytes:
    """Full-width header, then experience on the left and everything else on the right."""
    W, H = A4
    m, g, hh = 14 * mm, 9 * mm, 42 * mm
    lw = (W - 2 * m - g) * .6
    rw = W - 2 * m - g - lw
    fh = Frame(m, H - m - hh, W - 2 * m, hh, 0, 0, 0, 0)
    fl, fr = Frame(m, m, lw, H - 2 * m - hh, 0, 0, 0, 0), Frame(m + lw + g, m, rw, H - 2 * m - hh, 0, 0, 0, 0)
    s = [NextPageTemplate("later"), Paragraph(escape(c.shown_name()), c.st(11, True, c.accent, 0, 2))]
    if c.p.headline:
        s.append(c.para(c.p.headline, size=1.5))
    s.append(c.para("   ".join(contact_bits(c, False))))
    s.append(FrameBreak())
    s += body(c, rw, "skills edu certs langs extra") + [FrameBreak()] + body(c, lw, "sum exp")
    later = PageTemplate("later", [Frame(m, m, lw, H - 2 * m, 0, 0, 0, 0)])
    return build(s, [PageTemplate("first", [fh, fr, fl]), later])


def set_link(par, text, url):
    rid = par.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
    r = OxmlElement("w:r"); t = OxmlElement("w:t"); t.text = text
    r.append(t); h.append(r); par._p.append(h)


def docx_plain(c: Ctx) -> bytes:
    p, r = c.p, c.rng
    d = Document()
    d.styles["Normal"].font.name = r.choice(["Calibri", "Cambria", "Arial"])
    d.styles["Normal"].font.size = Pt(r.choice([10, 11]))
    n = d.add_paragraph(); run = n.add_run(c.shown_name()); run.bold = True; run.font.size = Pt(20)
    centered = r.random() < .5
    if centered:
        n.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if p.headline:
        d.add_paragraph(p.headline)
    for x in ([" | ".join(contact_bits(c, False))] if centered else contact_bits(c, True)):
        d.add_paragraph(x)

    def head(k):
        if r.random() < .5:
            d.add_heading(c.h[k], 2)
        else:
            q = d.add_paragraph(); q.add_run(c.h[k]).bold = True
    if p.summary:
        head("sum"); d.add_paragraph(p.summary)
    if p.jobs:
        head("exp")
        sty = r.randrange(3)
        for j in p.jobs:
            if sty == 0:
                q = d.add_paragraph(); q.paragraph_format.tab_stops.add_tab_stop(Inches(6), WD_TAB_ALIGNMENT.RIGHT)
                q.add_run(j.title).bold = True; q.add_run("\t" + job_dates(j, p)); d.add_paragraph(j.company)
            elif sty == 1:
                d.add_paragraph(f"{j.company} \u2013 {j.title}"); d.add_paragraph(job_dates(j, p))
            else:
                d.add_paragraph(f"Worked as {j.title} at {j.company} from {job_dates(j, p)}")
            for b in j.bullets:
                d.add_paragraph(b, style="List Bullet")
    head("edu")
    if r.random() < .5:
        t = d.add_table(rows=1, cols=4); t.style = "Table Grid"
        for cell, x in zip(t.rows[0].cells, ("Degree", "College / University", "Year of Passing", "Percentage")):
            cell.text = x
        for e in p.education:
            for cell, x in zip(t.add_row().cells, (e.degree, e.college, str(e.year), e.score)):
                cell.text = x
    else:
        for e in p.education:
            d.add_paragraph(f"{e.degree}, {e.college} ({e.year})")
    head("skills")
    if r.random() < .5:
        d.add_paragraph(", ".join(p.skills))
    else:
        for x in p.skills:
            d.add_paragraph(x, style="List Bullet")
    if p.certs:
        head("certs")
        for x in p.certs:
            d.add_paragraph(x, style="List Bullet")
    if p.languages:
        d.add_paragraph("Languages: " + ", ".join(p.languages))
    for k, v in extras(c):
        d.add_paragraph(f"{k}: {v}")
    b = io.BytesIO(); d.save(b)
    return b.getvalue()


def docx_twocol(c: Ctx) -> bytes:
    """A borderless table used as a two-column page, a common Word template."""
    p = c.p
    d = Document()
    t = d.add_table(rows=1, cols=2)
    left, right = t.rows[0].cells
    left.width, right.width = Inches(2.3), Inches(4.4)
    q = right.paragraphs[0]; run = q.add_run(c.shown_name()); run.bold = True; run.font.size = Pt(20); run.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    if p.headline:
        right.add_paragraph(p.headline)
    left.paragraphs[0].add_run("Contact").bold = True
    for x in contact_bits(c, False):
        if x == p.linkedin:
            set_link(left.add_paragraph(), "LinkedIn profile", "https://www." + x)
        else:
            left.add_paragraph(x)
    left.add_paragraph().add_run(c.h["skills"]).bold = True
    for x in p.skills:
        left.add_paragraph(x)
    if p.languages:
        left.add_paragraph().add_run(c.h["langs"]).bold = True
        for x in p.languages:
            left.add_paragraph(x)
    if p.summary:
        right.add_paragraph(p.summary)
    if p.jobs:
        right.add_paragraph().add_run(c.h["exp"]).bold = True
        for j in p.jobs:
            right.add_paragraph().add_run(j.title).bold = True
            right.add_paragraph(f"{j.company}, {job_dates(j, p)}")
            for b in j.bullets:
                right.add_paragraph("- " + b)
    right.add_paragraph().add_run(c.h["edu"]).bold = True
    for e in p.education:
        right.add_paragraph(f"{e.degree}, {e.college}, {e.year}")
    if p.certs:
        right.add_paragraph().add_run(c.h["certs"]).bold = True
        for x in p.certs:
            right.add_paragraph(x)
    for k, v in extras(c):
        right.add_paragraph(f"{k}: {v}")
    b = io.BytesIO(); d.save(b)
    return b.getvalue()


def to_images(pdf: bytes, rng: random.Random, dpi: int, rough: bool) -> list[Image.Image]:
    out = []
    doc = pdfium.PdfDocument(pdf)
    for pg in doc:
        im = pg.render(scale=dpi / 72).to_pil().convert("RGB")
        if rough:
            im = im.rotate(rng.uniform(-1.6, 1.6), expand=False, fillcolor=(250, 249, 246), resample=Image.BICUBIC)
            a = np.asarray(im).astype(np.float32)
            noise = np.random.default_rng(rng.randrange(1 << 30)).normal(0, rng.uniform(2, 7), a.shape[:2])[..., None]
            shade = np.linspace(rng.uniform(.9, 1), 1, a.shape[1])[None, :, None]
            im = Image.fromarray(np.clip(a * shade + noise, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(rng.uniform(.2, .7)))
            if rng.random() < .5:
                im = im.convert("L").convert("RGB")
        out.append(im)
    doc.close()
    return out


def scan_pdf(ims: list[Image.Image], q=72) -> bytes:
    b = io.BytesIO(); ims[0].save(b, "PDF", save_all=True, append_images=ims[1:], resolution=150, quality=q)
    return b.getvalue()


LAYOUTS = {
    "classic": lambda c: one_col(c, "lines", "sum exp edu skills certs langs extra"),
    "center": lambda c: one_col(c, "center", "sum skills exp edu certs langs extra"),
    "inline": lambda c: one_col(c, "inline", "skills edu exp langs certs extra"),
    "side_dark": lambda c: sidebar(c, "left", True),
    "side_right": lambda c: sidebar(c, "right", False),
    "tables": tables,
    "split_body": split_body,
    "side_light": lambda c: sidebar(c, "left", False),          # test set only
    "edu_first": lambda c: one_col(c, "center", "edu certs exp skills extra langs"),  # test set only
}
HELD_OUT = {"side_light", "edu_first"}


def make_set(out: Path, pool: str, count: int, seed: int) -> None:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    layouts = [k for k in LAYOUTS if pool == "test" or k not in HELD_OUT]
    kinds = ["pdf"] * 11 + ["docx"] * 4 + ["scan"] * 3 + ["jpg", "png"]
    answers = []
    for i in range(count):
        p = make_person(f"{pool}{i:03d}", rng, pool)
        c = Ctx(p, rng)
        kind = kinds[i % len(kinds)]
        layout = layouts[i % len(layouts)]
        if kind == "docx":
            layout = ["docx_plain", "docx_twocol"][i % 2]
            data = (docx_plain if layout == "docx_plain" else docx_twocol)(c)
            name = f"{p.uid}.docx"
        else:
            pdf = LAYOUTS[layout](c)
            name = f"{p.uid}.pdf"
            data = pdf
            if kind == "scan":
                data = scan_pdf(to_images(pdf, rng, 150, True))
            elif kind in ("jpg", "png"):
                ims = to_images(pdf, rng, 160, kind == "jpg")
                if len(ims) > 1:  # a photo is one picture: join pages top to bottom
                    big = Image.new("RGB", (ims[0].width, sum(x.height for x in ims)), "white")
                    y = 0
                    for x in ims:
                        big.paste(x, (0, y)); y += x.height
                    ims = [big]
                b = io.BytesIO(); ims[0].save(b, "JPEG" if kind == "jpg" else "PNG", quality=80); data = b.getvalue(); name = f"{p.uid}.{kind}"
        (out / name).write_bytes(data)
        answers.append({"file": name, "layout": layout, "kind": kind, "truth": truth(p)})
    (out / "answers.json").write_text(json.dumps(answers, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{count} fake resumes written to {out}")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("out"); a.add_argument("--pool", default="dev"); a.add_argument("--count", type=int, default=60); a.add_argument("--seed", type=int, default=1)
    z = a.parse_args()
    make_set(Path(z.out), z.pool, z.count, z.seed)
