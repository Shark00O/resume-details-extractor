"""Quick mode: reads a resume with plain rules, without the AI model. Light and fast, but less clever with unusual layouts.

It returns the same shape as the model does, so the same code proves every value against the resume afterwards.
Where the rules had to guess, the value gets a low score, and the app shows its usual warning sign.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from statistics import median

from . import dates, rules
from .doc import Doc
from .places import CITIES, HUMAN, PLACES, REGIONS, US_CODES
from .prompt import SCHEMA

GUESS, SURE = 0.2, 1.0

# -- words that say what a line is ---------------------------------------------------------------
KEYS = [  # the first match wins, so "Career Objective" is not experience and "Academic Projects" is not education
    ("summary", "objective objectives about"), ("projects", "project projects"),
    ("other", "achievement achievements accomplishments awards award honors honours recognition publications publication patents research interests hobbies references reference referees declaration activities activity "
              "volunteer volunteering extracurricular curricular strengths strength links social memberships membership affiliations conferences seminars workshops"),
    ("experience", "experience experiences employment internship internships appointments appointment positions"),
    ("education", "education educational academic academics academia qualification qualifications scholastic schooling"),
    ("certifications", "certification certifications certificate certificates certified license licenses licence licences licensure credentials courses course coursework training trainings registration registrations"),
    ("languages", "languages language linguistic"),
    ("skills", "skill skills skillset skillsets competencies competency competences expertise proficiencies proficiency technologies technology tools stack practice software softwares strong knowledge"),
    ("summary", "summary profile overview introduction"), ("personal", "personal contact contacts details information info data particulars"),
]
KEY = {w: k for k, ws in reversed(KEYS) for w in ws.split()}
FILLER = set("and of the my in other additional key core technical professional work working job career relevant industry corporate past previous current history background record records summary details detail information "
             "profile highlights overview areas area main major primary soft hard it computer software functional domain spoken known programming tech digital personal contact qualification qualifications education academic "
             "educational teaching clinical organisational organizational internship training industrial special specialized specialised language set me top total area section online completed earned foreign human linguistic "
             "skills tools technologies languages methods frameworks platforms frameworks attended relevant undertaken trainings abilities ability".split())
BULLET = re.compile(r"^\s*(?:[\u2022\u2023\u25aa\u25cf\u25cb\u25a0\u25e6\u2043\u2219\u27a2\u2192\u2713\u2714\u25ba\u00b7*\u2756\u25c6>]|[-\u2013\u2014o](?=\s))\s*")
PAGE_NO = re.compile(r"^\W*(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?\W*$|^\W*page\s+\d+", re.I)

TITLE = re.compile(r"\b(engineer|developer|programmer|manager|executive|analyst|designer|architect|consultant|administrator|admin|officer|assistant|associate|director|head|lead|leader|specialist|coordinator|co-ordinator|"
                   r"supervisor|technician|teacher|lecturer|professor|tutor|trainer|instructor|nurse|doctor|physician|surgeon|pharmacist|accountant|auditor|clerk|cashier|receptionist|secretary|intern|trainee|apprentice|"
                   r"representative|agent|advisor|adviser|partner|founder|co-founder|president|vice president|avp|vp|ceo|cto|cfo|coo|cio|chief|scientist|researcher|writer|editor|author|journalist|photographer|artist|"
                   r"animator|recruiter|buyer|planner|strategist|tester|sdet|sde|operator|driver|electrician|mechanic|chef|cook|waiter|steward|host|hostess|therapist|counsellor|counselor|lawyer|advocate|paralegal|"
                   r"inspector|surveyor|foreman|machinist|welder|fitter|draftsman|estimator|owner|principal|dean|librarian|volunteer|fellow|scrum master|marketer|copywriter|bookkeeper|controller|treasurer|teller|"
                   r"underwriter|broker|salesperson|salesman|saleswoman|barista|bartender|housekeeper|cleaner|gardener|plumber|carpenter|painter|mason|tailor|beautician|stylist|hairdresser|wireman|lineman|rigger|turner|moulder|coach|worker|labourer|laborer|helper|peon|attendant|porter|packer|picker|loader|watchman|nanny|caregiver|caretaker|carer|paramedic|dentist|optometrist|veterinarian|biologist|chemist|physicist|statistician|economist|geologist|actuary|banker|commis|chef de partie|postdoc|postdoctoral|pgt|tgt|prt|evangelist|expert|practitioner|professional|translator|interpreter|guide|correspondent|reporter|producer|videographer|illustrator|superintendent|constable|sergeant|lieutenant|registrar|resident|modeller|modeler|in-?charge|incharge|merchandiser|storekeeper|guard|captain|pilot|crew|technologist|radiographer|dietitian|physiotherapist|matron|warden|freelancer|proprietor|member|staff|generalist)\b", re.I)
FIRM = re.compile(r"\b(ltd|limited|pvt|private|llp|llc|inc|incorporated|corp|corporation|co|gmbh|plc|pte|pty|company|group|technologies|technology|tech|solutions|systems|services|software|infotech|labs?|laborator(y|ies)|"
                  r"consultancy|consulting|consultants|industries|enterprises?|associates|partners|holdings|bank|finance|finserv|financial|capital|insurance|hospitals?|clinics?|healthcare|pharma(ceuticals)?|motors|"
                  r"automotive|foods?|hotels?|resorts?|restaurant|retail|stores?|mart|logistics|transport|airlines?|airways|telecom|communications|media|studios?|agency|advertising|publications|press|foundation|trust|ngo|"
                  r"society|university|college|school|academy|institute|vidyalaya|constructions?|builders|developers|infrastructure|projects|engineering|works|textiles?|mills|steel|cement|chemicals|energy|power|"
                  r"petroleum|analytics|networks?|digital|interactive|global|international|india|worldwide|ventures|traders|trading|exports|electronics|electricals|instruments|ministry|department(?=\s+of)|government|council|"
                  r"corporate|bpo|kpo|outsourcing|staffing|house|advocates|attorneys|solicitors|architects|engineers|brothers|bros|sons|pharmacy|chemists|travels|tours|realty|realtors|properties|estates|parlour|parlor|salon|spa|gym|bakery|parcel|court|nursing home)\b\.?", re.I)
SCHOOL = re.compile(r"\b(universit(y|ies)|college|institut(e|ion|es)|school|academy|polytechnic|vidyalaya|vidyapeeth|vidya\s*mandir|mahavidyalaya|vishwavidyalaya|iit|nit|iiit|iim|bits|mit|board|cbse|icse|campus|faculty|"
                    r"gurukul|convent|high\s+school|(?:govt\.?|government|private|pvt\.?)\s+iti|ignou|jntu\w?|vtu|xlri|nift|nid|aiims|kendra)\b", re.I)
DEGREE = re.compile(r"\b(?:PGCE|PGDE|HND|HNC|BTEC|NVQ|Ph\.?\s?D|D\.?Phil|M\.?\s?Phil|M\.?\s?Tech|B\.?\s?Tech|M\.?\s?Sc|B\.?\s?Sc|M\.?\s?Com|B\.?\s?Com|M\.?B\.?A|B\.?B\.?A|M\.?C\.?A|B\.?C\.?A|M\.?B\.?B\.?S|B\.?D\.?S|M\.?D\.?S|B\.?\s?Arch|M\.?\s?Arch|"
                    r"B\.?\s?Des|M\.?\s?Des|B\.?\s?Ed|M\.?\s?Ed|B\.?\s?Pharm(?:a|acy)?|M\.?\s?Pharm(?:a|acy)?|B\.?H\.?M(?:\.?S)?|B\.?M\.?S|B\.?P\.?T|M\.?P\.?T|B\.?F\.?A|M\.?F\.?A|B\.?\s?Voc|LL\.?\s?B|LL\.?\s?M|M\.?S\.?W|B\.?S\.?W|M\.?P\.?H|"
                    r"PG\s?D\w*|P\.?G\.?|G\.?N\.?M|A\.?N\.?M|ITI|I\.T\.I|H\.?S\.?C|S\.?S\.?C|SSLC|S\.S\.L\.C|PUC|XII|X(?:th)?|CA|CFA|CMA|CS|ICWA|MD|MS|BS|MA|BA|M\.A|B\.A|M\.S|B\.S|M\.D|B\.E|M\.E|BE|ME|M\.?Eng|B\.?Eng)(?![\w+#])\.?|"
                    r"(?i:\b(?:bachelor|master|doctor|associate)(?:'?s|\u2019s)?\b(?:\s+(?:degree|of|in)\b)?|\bpost\s*-?\s*graduat\w*|\bgraduat(?:e|ion)\b|\bdiploma\b|\bdoctorate\b|\bdegree\b|\b1[02]\s?th\b|\bhigher\s+secondary|"
                    r"\bsenior\s+secondary|\bsecondary\b|\bintermediate\b|\bmatric\w*|\bhigh\s+school(?!\s*,)|\bclass\s+(?:x|xii|10|12)\b|\ba[\s\-]levels?\b|\bgcse\b|\bplus\s+two\b|\b10\s?\+\s?2\b)")
MARKS = re.compile(r"\d\s*%|\b(c?gpa|sgpa|percent(age|ile)?|first\s+class|second\s+class|distinction|division|aggregate|honou?rs\s+with)\b|\b(marks|grade|score|rank)\b\W*[\dA-F]\b|\d\s*(marks|grade|rank)\b|^\W*\d+(\.\d+)?\s*(/\s*\d+)?\W*$", re.I)
OWN_LABEL = re.compile(r"^\W*(notice\s*period|availability|(current|present|expected|last|desired)\s+(annual\s+)?(ctc|salary|package|compensation)|e\.?ctc|c\.?ctc|ctc|salary|date\s+of\s+birth|d\.?o\.?b|birth\s*date|age|gender|sex|"
                       r"marital\s+status|nationality|religion|passport|father'?s?|mother'?s?|spouse|blood\s+group|pan|aadha?ar|visa|phone|mobile|tel|e-?mail|address|location|linkedin|github|portfolio|website|permanent\s+address|"
                       r"current\s+(location|address)|preferred\s+location|place|date|signature)\b(?:\s+(?:id|no|nos|number|address|name|status|period|code)\b)*(?:\s*/\s*[a-z ]{2,20})?[\s.()\-]*[:|]", re.I)
LABEL_LINE = re.compile(r"^\W*[A-Z][A-Za-z.]*([ &/][A-Za-z&/.]+){0,3}\s*:\s*\S")
TIME_NOTE = re.compile(r"^\W*(\d+(\.\d+)?\+?\s*(years?|yrs?|months?|mos?)\W*)+$|^\W*(full|part)[\s-]?time\W*$|^\W*(contract(ual)?|permanent|temporary|freelance|on-?site|hybrid|remote|internship|current|since|from)\W*$", re.I)

MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATE = rf"(?:(?:\d{{1,2}}(?:st|nd|rd|th)?[\s\-]+)?{MON}[\s,\-/]*['\u2019]?\s?(?:(?:19|20|2o)[\do]{{2}}|\d\d)(?!\d)|[\do]\d?[/.\-](?:[\do]\d?[/.\-])?(?:19|20|2o)[\do]{{2}}|(?:19|20)\d\d[/.\-](?:0[1-9]|1[0-2])(?!\d)|(?:19|20|2o)[\do]{{2}}(?!\d)|(?:0?[1-9]|1[0-2])[/']\d\d(?!\d))"
NOW = r"(?:present|current(?:ly)?(?:\s+working)?|till\s*(?:date|now|today)|to\s*date|until\s+now|date|now|today|ongoing|on\s*going|continuing|pursuing)\b"
RANGE = re.compile(rf"(?<![\w/])(?:from\s+)?(?P<a>{DATE})\s*(?:[-\u2013\u2014\u2012\u2010~]+|\bto\b(?!\s*date)|\bto(?=\d)|\btill\b(?!\s*(?:date|now|today))|\buntil\b(?!\s*now)|\||\s)\s*(?P<b>{NOW}|{DATE})", re.I)
SINCE = re.compile(rf"\b(?:since|from)\s+(?P<a>{DATE})(?P<b>)|(?P<a2>{DATE})\s*(?:[-\u2013\u2014]\s*$|onwards?\b)", re.I)
YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")

LABEL = {
    "company": r"(?:name\s+of\s+(?:the\s+)?)?(?:company|organi[sz]ation|employer|client|firm|institution|hospital|school)(?:\s*name)?",
    "title": r"(?:job\s*)?(?:designation|role|position|title|post|job\s*profile)(?:\s*held)?",
    "when": r"(?:duration|period|tenure|dates?|time\s*period|worked\s*(?:from)?|from|years?)",
}
LABELLED = {k: re.compile(rf"^\W*{v}\s*[:\-\u2013|]\s*(?P<v>\S.*)$", re.I) for k, v in LABEL.items()}
COLUMN = {
    "company": re.compile(r"\b(company|organi[sz]ation|employer|firm|name of)\b", re.I), "title": re.compile(r"\b(designation|role|position|title|post)\b", re.I),
    "start": re.compile(r"^\W*(from|start(ed)?|joined|joining)\b", re.I), "end": re.compile(r"^\W*(to|till|end(ed)?|left|relieving|until)\b", re.I), "when": re.compile(r"\b(duration|period|tenure|dates?|years?)\b", re.I),
}
EDU_COLUMN = {
    "qualification": re.compile(r"\b(qualifications?|degree|course|exam(ination)?|class|standard|program(me)?|education|certificate)\b", re.I),
    "college": re.compile(r"\b(institut\w*|college|school|university|board|academy)\b", re.I), "year": re.compile(r"\b(year|passing|passed|duration|completion|period)\b", re.I),
}


_ALSO_WORDS = set("research tools technology technologies training information practice knowledge software courses data interests contact activities qualification summary overview area areas skills experience".split())


def _unglue(word: str) -> list[str]:
    """A scan can print WORK EXPERIENCE as WORKEXPERIENCE."""
    if word in KEY or word in FILLER:
        return [word]
    for k in range(len(word) - 3, 1, -1):
        if (word[:k] in KEY or word[:k] in FILLER) and (rest := _unglue(word[k:])) and all(x in KEY or x in FILLER for x in rest):
            return [word[:k], *rest]
    return [word]


@dataclass
class Line:
    i: int                     # line number in the document
    text: str                  # without its bullet
    bullet: bool
    page: int
    x0: float
    x1: float
    y: float
    h: float                   # height of the letters, a stand-in for the font size
    key: str = "top"           # section
    also: set = field(default_factory=set)
    more: bool = False         # the next line continues this one
    reach: float = 0.0         # how much of its column the line fills
    pipes: int = 0             # upright strokes really printed in the line, not borders of table cells


EXPERIENCE = (["professional", "background"], ["employment"], ["career"], ["career", "history"], ["work", "history"], ["job", "history"], ["work", "details"], ["job", "details"], ["career", "details"], ["service", "record"], ["work", "profile"], ["work"], ["career", "progression"], ["career", "graph"], ["professional", "history"])


def heading(text: str) -> set[str]:
    """The sections a heading opens, or nothing if the line is not a heading."""
    t = text.strip(" :-\u2013\u2014|_.#*=")
    words = re.findall(r"[a-z]+", t.lower())
    if len(words) <= 2 and any(9 < len(w) < 40 and w not in KEY and w not in FILLER for w in words):
        words = [x for w in words for x in (_unglue(w) if len(w) < 40 else [w])]
    if not 1 <= len(words) <= 6 or re.search(r"[\d@,;|()]", t) or not t[:1].isupper():
        return set()
    if words not in EXPERIENCE and not all(w in FILLER or w in KEY for w in words):
        return set()
    if words in EXPERIENCE:
        return {"experience"}
    found = [k for k, ws in KEYS if any(w in ws.split() for w in words)]
    if "programming" in words or "software" in words and "languages" in found:
        return {"skills"}
    if not found or words[0] in ("and", "of", "in"):
        return set()
    main = found[0]
    mix = {"experience", "education", "certifications", "skills", "languages"}
    if main in mix and re.search(r"&|/|\band\b", t, re.I):
        return set(found) & mix
    return {main}


def _open_rows(doc: Doc) -> Doc:
    """Without drawn lines, several rows of a table can arrive as one. They are taken apart when every row fills at least two columns."""
    out, changed = [], False
    for ln in doc.lines:
        cells = [ln["w"][s:e] for s, e in zip([0, *ln["b"]], [*ln["b"], len(ln["w"])])] if ln["b"] and not ln.get("link") else []
        if len(cells) == 2 and heading(" ".join(w[0] for w in cells[0])) and (len(cells[1]) > 3 or cells[1][-1][2] - cells[1][0][2] > cells[1][0][4] - cells[1][0][2]):
            changed = True
            out.append(dict(ln, w=cells[0], b=[]))
            row = [cells[1][0]]
            for a, b in zip(cells[1], cells[1][1:]):
                if b[2] - a[2] > 0.6 * (a[4] - a[2]):
                    out.append(dict(ln, w=row, b=[]))
                    row = []
                row.append(b)
            out.append(dict(ln, w=row, b=[]))
            continue
        rows: list[list] = []
        for w in sorted((w for c in cells for w in c), key=lambda w: w[2]):
            if rows and w[2] - rows[-1][0][2] < 0.6 * (w[4] - w[2]):
                rows[-1].append(w)
            else:
                rows.append([w])
        if len(rows) < 2 or any(sum(any(w is x for x in r for w in c) for c in cells) < 2 for r in rows):
            out.append(ln)
            continue
        changed = True
        for r in rows:
            parts = [[w for w in c if any(w is x for x in r)] for c in cells]
            parts = [c for c in parts if c]
            at, b = 0, []
            for c in parts[:-1]:
                at += len(c)
                b.append(at)
            out.append(dict(ln, w=[w for c in parts for w in c], b=b))
    return Doc(out) if changed else doc


def _side_by_side(doc: Doc) -> Doc:
    """Two short columns can arrive glued together, line by line: "CAREER HISTORY | SKILLS". Two headings in one line give them away."""
    out: list[dict] = []
    lines, n = doc.lines, 0
    while n < len(lines):
        ln = lines[n]
        cells = [ln["w"][s:e] for s, e in zip([0, *ln["b"]], [*ln["b"], len(ln["w"])])] if len(ln["b"]) == 1 and not ln.get("link") else []
        if len(cells) != 2 or not all(heading(" ".join(w[0] for w in c)) for c in cells):
            out.append(ln)
            n += 1
            continue
        edge = cells[1][0][1] - 0.012
        left, right = [dict(ln, w=cells[0], b=[])], [dict(ln, w=cells[1], b=[])]
        n += 1
        while n < len(lines) and lines[n]["p"] == ln["p"] and not lines[n].get("link") and not any(w[1] < edge < w[3] - 0.004 for w in lines[n]["w"]):
            ws, cut = lines[n]["w"], lines[n]["b"]
            for side, keep in ((left, [k for k, w in enumerate(ws) if w[1] < edge]), (right, [k for k, w in enumerate(ws) if w[1] >= edge])):
                if keep:
                    side.append(dict(lines[n], w=[ws[k] for k in keep], b=[sum(1 for k in keep if k < c) for c in cut if keep[0] < c <= keep[-1]]))
            n += 1
        out += left + right
    return Doc(out) if len(out) != len(lines) else doc


def _split_cells(doc: Doc, i: int) -> list[list]:
    """The words of a line in groups: table cells, and tags drawn as little boxes with far more than a space between them."""
    ln, out = doc.lines[i], []
    for s, e in zip([0, *ln["b"]], [*ln["b"], len(ln["w"])]):
        cell = ln["w"][s:e]
        out.append([cell[0]])
        if len(cell) > 3 and sum(len(w[0]) == 1 for w in cell) > 0.8 * len(cell):  # E X P E R I E N C E
            out[-1] = cell
            continue
        for a, b in zip(cell, cell[1:]):
            wide = 1.25 if min(a[5], b[5]) > 0.999 else 2.2  # word positions in a scan are only approximate
            if abs(b[2] - a[2]) < 0.6 * (a[4] - a[2]) and b[1] - a[3] > wide * (a[4] - a[2]):
                out.append([])
            out[-1].append(b)
    return out


def _cells(doc: Doc, i: int) -> str:
    """The text of a line. Where a table cell holds several short lines, they are kept apart."""
    ln, out, cells = doc.lines[i], [], _split_cells(doc, i)
    for cell in cells:
        edge = max(w[3] for w in cell)
        if cell[-1][2] - cell[0][2] > 0.6 * (cell[0][4] - cell[0][2]) and cell is cells[-1]:  # the last column: how far its text reaches on this page
            edge = max(w[3] for x in doc.lines if x["p"] == ln["p"] for w in x["w"] if w[1] >= cell[0][1] - 0.01)
        text = cell[0][0]
        if len(cell) > 3 and sum(len(w[0]) == 1 for w in cell) > 0.8 * len(cell):
            gaps = sorted(b[1] - a[3] for a, b in zip(cell, cell[1:]))
            for a, b in zip(cell, cell[1:]):
                text += (" " if b[1] - a[3] > 1.8 * max(gaps[len(gaps) // 2], 0.001) else "") + b[0]
        else:
            for a, b in zip(cell, cell[1:]):
                down = b[2] - a[2] > 0.6 * (a[4] - a[2]) and b[1] < a[1]
                text += (" | " if down and a[3] + (b[3] - b[1]) + 0.006 < edge else " ") + b[0]
        out.append(text)
    return " | ".join(out)


def _lines(doc: Doc, bad: set[int]) -> list[Line]:
    out = []
    for i, ln in enumerate(doc.lines):
        if ln.get("link") or i in bad or not ln["w"]:
            continue
        t = _cells(doc, i).replace("\u2212", "\u2013")  # a scan often reads a dash as a minus sign
        if PAGE_NO.match(t) and not re.search(r"[a-z]{5}", t, re.I):
            continue
        m = BULLET.match(t)
        if m and re.match(rf"\W*(?:{NOW}|{DATE})\W*$", t[m.end():], re.I):
            m = None  # "- Sep 2022" is the second half of a pair of dates
        ws = [w for w in ln["w"] if re.search(r"\w", w[0])] or ln["w"]
        t = re.sub(r"^\(?\d{1,2}[.)]\s+(?=[A-Z])", "", t[m.end():] if m else t).strip()
        out.append(Line(i, t, bool(m), ln["p"], min(w[1] for w in ws), max(w[3] for w in ws), min(w[2] for w in ws), median(w[4] - w[2] for w in ws), pipes=sum("|" in w[0] for w in ln["w"])))
    scan = any(w[5] < 0.999 for w in doc.words)
    on_page: dict[int, list[Line]] = {}
    for a in out:
        on_page.setdefault(a.page, []).append(a)
    pairs = [(a, b) for a, b in zip(out, out[1:]) if a.page == b.page and b.y > a.y]
    steps: dict[int, list[float]] = {}
    for a, b in pairs:
        if abs(a.x0 - b.x0) < 0.015 and abs(a.h - b.h) < 0.15 * a.h and 0.9 < (b.y - a.y) / a.h < 2.2:
            steps.setdefault(a.page, []).append((b.y - a.y) / a.h)
    tight = {p: sorted(v)[len(v) // 5 if scan else 0] for p, v in steps.items()}
    for a, b in pairs:
        if a.text.endswith((",", "&", " and", " of", " in", " from", " at", " for", " with", "/", " -", " \u2013", "(")) and not b.bullet and b.y - a.y < 3 * a.h and not LABEL_LINE.match(b.text):
            a.more = True
            continue
        glyph = min(w[1] for w in doc.lines[a.i]["w"])
        if b.bullet or b.y - a.y > 3.2 * max(a.h, b.h) or abs(a.h - b.h) > 0.35 * max(a.h, b.h) or LABEL_LINE.match(b.text) or \
           (a.text.endswith((".", "!")) and not _SHORT_FORM.search(a.text) and b.text[:1].isupper() and len(a.text.split()) > 4) or (a.bullet and b.x0 < glyph - 0.01):
            continue
        same = [c for c in on_page[a.page] if a.x0 - 0.04 <= c.x0 <= a.x0 + 0.1]
        beside = [c.y for c in on_page[a.page] if c.x0 >= a.x1 - 0.005]  # a column on the right: lines above it may be wider
        above = min(beside) - a.h if beside and min(beside) - a.h <= a.y <= max(beside) + a.h else 0
        edge = max(c.x1 for c in same if c.y >= above)
        a.reach = (a.x1 - a.x0) / max(0.01, edge - a.x0)
        first = next((w for w in doc.lines[b.i]["w"] if re.search(r"\w", w[0])), doc.lines[b.i]["w"][0])
        full = a.x1 + (first[3] - first[1]) + 0.004 > edge and edge - a.x0 > 0.12  # the next word would not have fitted on this line
        apart = (b.y - a.y) / a.h > (1.3 if scan else 1.09) * tight.get(a.page, 9)  # paragraphs stand further apart than wrapped lines
        aside = not a.bullet and abs(b.x0 - a.x0) > 0.02                           # centred lines are separate lines
        table = len(_split_cells(doc, a.i)) > 1 and not a.text.endswith("|")
        a.more = full and not apart and not aside and not table
    return out


def _side_headings(lines: list[Line]) -> list[Line]:
    """Headings in a narrow left column arrive one after the other, before all of the text. Each is put back in front of its own text."""
    n = 0
    while n < len(lines):
        k = n
        while k < len(lines) and lines[k].page == lines[n].page and not lines[k].bullet and heading(lines[k].text) and abs(lines[k].x0 - lines[n].x0) < 0.03:
            k += 1
        if k - n >= 3:
            e = k
            while e < len(lines) and lines[e].page == lines[n].page and lines[e].x0 > lines[n].x0 + 0.1:
                e += 1
            if e > k and lines[k].y < lines[k - 1].y:
                return lines[:n] + sorted(lines[n:e], key=lambda a: (round(a.y + (0 if a.x0 > lines[n].x0 + 0.1 else -0.4 * a.h), 4), a.x0)) + _side_headings(lines[e:])
        n = max(k, n + 1)
    return lines


LOOSE = [("experience", r"\b(work(ed)?|journey|career|jobs?|roles?)\b"), ("education", r"\b(stud(y|ied|ies)|learn(ed|t|ing)?|schooling)\b"), ("languages", r"\b(speak|languages?)\b"),
         ("skills", r"\b(tool\s?(box|kit)|kit|good\s+at|know|can\s+do|(do|am)\s+best|speciali[sz]\w+|use)\b"), ("projects", r"\b(built|made|portfolio)\b"), ("personal", r"\b(hello|touch|reach|connect|find\s+me|say\s+hi)\b")]


def _loose_heading(a: Line, after: list[Line], size: float) -> str | None:
    """Friendly headings such as "Where I've worked", told apart by their larger letters."""
    t = a.text.strip(" :")
    if a.bullet or not size or t.casefold() in HUMAN or abs(a.h - size) > 0.05 * size or len(t.split()) > 5 or re.search(r"[\d@,|]", t) or TITLE.search(t) or FIRM.search(t) or DEGREE.search(t) or SCHOOL.search(t) or any(_range(b.text) for b in after[:2]) \
       and not re.search(LOOSE[0][1], t, re.I):
        return None
    return next((k for k, rx in LOOSE if re.search(rx, t, re.I)), "other")


def _sections(lines: list[Line], name_at: int | None, scan: bool = False) -> None:
    """Marks each line with the section it belongs to. Knows about side columns and lists that run on over the page."""
    body = median(a.h for a in lines)
    big = [a.h for a in lines if not a.bullet and heading(a.text) and a.h > 1.1 * body]
    size = median(big) if big else 0
    cur, also, top, ends = "top", set(), None, {}
    prev = None
    for n, a in enumerate(lines):
        if a.key == "taken":
            prev = a
            continue
        wrapped = prev and prev.more and prev.key in ("skills", "certifications", "languages") and a.text.casefold() in _ALSO_WORDS and not a.text.isupper() and a.h < 1.08 * prev.h  # "Market" / "Research"
        h = heading(a.text if a.h < 1.1 * body else a.text[:1].upper() + a.text[1:]) if not a.bullet and not wrapped else set()
        if h and cur in ("experience", "projects") and h <= {"skills", "projects", "other"} and a.h < 1.08 * body and not a.text.isupper() and a.text.rstrip().endswith(":"):
            rest = lines[n + 1:next((k for k in range(n + 1, len(lines)) if not lines[k].bullet and heading(lines[k].text)), len(lines))]
            if any(_range(b.text) for b in rest):
                h = set()  # "Technologies:" inside a job
        runs_on = prev and prev.key in ("skills", "certifications", "languages") and a.h < (1.3 if scan else 1.12) * prev.h and (prev.more or "," in prev.text and prev.reach > 0.72)  # "..., Data" / "Modelling"
        if not h and a.i != name_at and not (prev and prev.key == "heading") and not runs_on and (k := _loose_heading(a, lines[n + 1:n + 3], size)):
            h = {k}
        if h:
            cur, also, top = next(k for k, _ in KEYS if k in h), h, a
            a.key = "heading"
            prev = a
            continue
        if a.i == name_at:
            cur, also, top = "top", set(), a
        elif prev and a.page == prev.page and top and a.page == top.page and a.y < top.y - 0.01 and prev.y > a.y + 0.02:
            cur, also, top = "top", set(), a  # a new column without a heading of its own
        elif cur in ("skills", "certifications", "languages", "other") and OWN_LABEL.match(a.text) and not a.bullet:
            cur, also, top = "personal", {"personal"}, a
        elif prev and a.page > prev.page and top:
            ends[prev.page] = ends.get(prev.page, []) + [(top.x0, cur, also)]
            if abs(top.x0 - a.x0) > 0.1 and (same := [e for e in ends[prev.page] if abs(e[0] - a.x0) < 0.06]):
                _, cur, also = same[-1]
        a.key, a.also = cur, also
        if top and a.page == top.page:
            ends.setdefault(a.page, []).append((top.x0, cur, also))
        _inline(lines, n)
        prev = a


def _inline(lines: list[Line], n: int) -> None:
    """ "Languages Known: English, Hindi" inside another block is a small section of its own."""
    a = lines[n]
    m = re.match(r"^(?P<k>[A-Za-z][A-Za-z &/]{3,40}?)\s*(?::|\s[-\u2013|]\s)\s*(?P<v>\S.*)$", a.text)
    hk = heading(m["k"]) if m else set()
    speaks = bool(m) and any(w.lower() in HUMAN for w in re.findall(r"[^\W\d_]+", m["v"]))
    if hk == {"languages"} and not speaks:
        hk = set()  # "Languages: Go, Python"
    if hk == {"education"} and not DEGREE.search(m["v"]):
        hk = set()
    want = hk & {"skills", "languages", "certifications", "education"}
    if not want or a.key == "projects" or (a.key == "education" and not want <= {"languages", "skills"}) or (a.key in ("experience", "skills") and want != {"languages"}):
        return
    a.key, a.also, a.text = min(want, key="education certifications skills languages".index), hk, m["v"]
    k = n + 1
    while k < len(lines) and lines[k - 1].more and not heading(lines[k].text) and not re.match(r"^[A-Za-z ]{3,30}\s*[:|]", lines[k].text):
        a.text += " " + lines[k].text
        lines[k].key = "taken"
        k += 1
    a.more = False


# -- name and place ------------------------------------------------------------------------------
_NAME_WORD = r"(?:[^\W\d_][\w'\u2019\-]*\.?|[A-Z]\.)"
_NAME = re.compile(rf"^(?:(?:mr|mrs|ms|miss|dr|prof)\.?\s+)?{_NAME_WORD}(?:\s*{_NAME_WORD}){{0,4}}$", re.I)
_NOT_NAME = re.compile(r"\b(resume|curriculum|vitae|cv|bio-?data|summary|profile|objective|experience|education|skills?|contact|phone|mobile|email|address|company|india|street|road|nagar|colony|sector|floor|"
                       r"apartments?|near|date|place|portfolio|linkedin|github|page|confidential|available|immediate|seeking|years?|declaration|signature|male|female|married|single)\b", re.I)


def _name(doc: Doc, lines: list[Line], mails: list, firsts: set[int]) -> tuple[str | None, int | None, float]:
    for a in lines:
        m = re.match(r"^(?:(?:full|candidate'?s?|applicant'?s?)\s+)?name\s*(?:of\s+(?:the\s+)?(?:candidate|applicant)\s*)?[:\-\u2013|]+\s*(?P<v>[^|:,]{3,50})", a.text, re.I)
        if m and _NAME.match(m["v"].strip()):
            return m["v"].strip(), a.i, SURE
        m = re.match(r"^(?:resume|curriculum\s+vitae|cv|bio-?\s?data)\s*(?:of|[-:\u2013|])\s*(?P<v>[^|:,]{3,50})$", a.text, re.I)
        if m and _NAME.match(m["v"].strip()):
            return m["v"].strip(), a.i, SURE
    local = re.sub(r"[^a-z]+", " ", mails[0].value.split("@")[0]) if mails else ""
    body = median([a.h for a in lines]) if lines else 0
    best: tuple[float, str, int] | None = None
    page0 = [a for a in lines if a.page == lines[0].page][:70]
    for n, a in enumerate(page0):
        tries = [(re.split(r"\s+\|\s+|\s+[\u2022\u00b7]\s+|,|\s[-\u2013\u2014]\s|\(", a.text)[0].strip(), a)]
        if n + 1 < len(page0) and a.h > 1.35 * body and abs(page0[n + 1].h - a.h) < 0.12 * a.h and len(a.text.split()) <= 2 and len(page0[n + 1].text.split()) <= 2:
            tries.append((f"{a.text} {page0[n + 1].text}", a))  # a big name printed on two lines
        for t, at in tries:
            words = re.findall(r"[^\W\d_]+", t)
            if a.bullet or not _NAME.match(t) or not 3 <= len(t) <= 50 or not words or heading(t) or _NOT_NAME.search(t) or not (all(w[0].isupper() or len(w) <= 3 for w in words) or a.h > 1.35 * body):
                continue
            if TITLE.search(t) or t.casefold() in PLACES or (FIRM.search(t) and len(words) > 1) or a.key in ("experience", "education", "projects"):
                continue
            known = sum(1 for w in words if len(w) > 2 and w.lower() in local.replace(" ", ""))
            s = 2.6 * min(known, 2) + 3.0 * min(a.h / body - 1, 1.2) - 0.05 * n + (0.6 if 2 <= len(words) <= 4 else -1.2) + (0.5 if a.i in firsts else 0) - (1.5 if a.key not in ("top", "personal") else 0)
            if best is None or s > best[0]:
                best = (s, t, at.i)
    if not best or best[0] < 0.4:
        return None, None, 0.0
    parts = re.findall(r"[a-z]{2,}", local)
    if " " not in best[1] and len(parts) > 1 and (two := next((p for p in (parts, parts[::-1]) if "".join(p) == best[1].lower()), None)):
        cut = len(two[0])  # a scan ran the words together: SUNILJOHNSON, sunil.johnson54@...
        best = (best[0], f"{best[1][:cut]} {best[1][cut:]}", best[2])
    return best[1], best[2], SURE if best[0] >= 1.6 else GUESS


_POSTCODE = r"\b[A-Z]{1,2}\d[\dA-Z]?\s*\d[A-Z]{2}\b|\b\d{5}(?:-\d{4})?\b|\b\d{3}\s?\d{3}\b"


def _pick_place(text: str) -> tuple[str | None, str | None]:
    city = state = None
    text = re.sub(r"[^\s|]+@[^\s|]+|[^\s|]*(?:linkedin|github|www|https?)[^\s|]*|\(?\+?\d[\d\s()\-]{8,}\d", " ; ", re.sub(_POSTCODE, " ", text))
    for part in re.split(r"[,|;:/()\u2022\u00b7]|\s[-\u2013\u2014](?:\s|$)", text):
        t = re.sub(r"^[^\w]+|[^\w]+$", "", part).strip()
        low = t.casefold()
        if low in CITIES and not city:
            city = t
        elif (low in REGIONS or (city and t in US_CODES)) and not state:
            state = t
        elif not city and t and len(low.split()) > 1 and "@" not in t:
            w = t.split()
            for k in (2, 1):  # "+91 98230 11223 Kochi"
                if " ".join(w[-k:]).casefold() in CITIES and (len(w) == k or not w[-k - 1].isalpha() or w[-k - 1].casefold() in ("in", "at", "near", "location", "address")):
                    city = " ".join(w[-k:])
                    break
    return city, state


def _place(lines: list[Line], contact: list[int]) -> tuple[str | None, str | None, float]:
    """Where the person lives: a labelled line first, then the lines around the phone number and the email address."""
    for a in lines:
        m = re.search(r"(?:^\W*|\|\s*)(?:(?:current|present|home|residential|correspondence|permanent)\s+)*(?P<k>location|address|city|residence|residing\s+(?:at|in)|based\s+in)\s*[:\-\u2013|]?\s+(?P<v>[^|\s][^|]*(?:\|[^|:]*)?)", a.text, re.I)
        if m and a.key not in ("experience", "projects", "education", "other") and not re.search(r"\b(preferred|birth)\b", a.text, re.I) and not re.match(r"^\W*e-?mail\s+address", a.text, re.I):
            k = lines.index(a)
            rest = [lines[j].text for j in range(k + 1, min(k + 4, len(lines))) if all(x.more for x in lines[k:j]) and ":" not in lines[j].text]
            city, state = max((_pick_place(sep.join([m["v"], *rest])) for sep in (" ", ", ")), key=lambda x: sum(map(bool, x)))  # "Noida, Uttar" / "Pradesh"
            if city or state:
                return city, state, SURE
            first = m["v"].split(",")[0].split("|")[0].strip()
            if m["k"].lower() in ("location", "city") and re.fullmatch(r"[A-Z][a-z]+(\s[A-Z][a-z]+)?", first):
                return first, None, GUESS
    near = [a for a in lines if (a.key in ("top", "personal") and len(a.text) < 130 or a.key == "summary" and len(a.text) < 50) and not a.bullet]
    for last in (False, True):  # "Place: Kanpur" beside the signature only counts when nothing else is printed
        for a in sorted(near, key=lambda a: min((abs(a.i - c) for c in contact), default=a.i)):
            if bool(re.match(r"^\W*place\b", a.text, re.I)) != last or re.search(r"\b(relocat|prefer|willing|born|birth)", a.text, re.I) or (a.key == "top" and _range(a.text)):
                continue
            city, state = _pick_place(a.text)
            if city or state:
                at = lines.index(a)
                if city and not state and at + 1 < len(lines) and a.more:
                    state = _pick_place(f"{city}, {lines[at + 1].text}")[1]
                return city, state, SURE
    return None, None, 0.0


# -- lists ---------------------------------------------------------------------------------------
def _split(text: str, on: str = ",;|\u2022\u00b7\u25aa\u25cf") -> list[str]:
    """Splits on separators, but not inside brackets: "AWS (EC2, S3), Docker" holds two items."""
    out, cur, deep = [], "", 0
    for ch in text:
        deep += (ch in "([") - (ch in ")]" and deep > 0)
        if ch in on and not deep:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [x.strip() for x in [*out, cur]]


def _joined(lines: list[Line]) -> list[Line]:
    """Puts lines that were only wrapped at the edge of the page back together."""
    out: list[Line] = []
    for a in lines:
        if out and out[-1].more and not a.bullet and a.i - out[-1].i < 12:
            out[-1] = Line(out[-1].i, f"{out[-1].text} {a.text}", out[-1].bullet, a.page, out[-1].x0, a.x1, out[-1].y, a.h, out[-1].key, out[-1].also, a.more)
        else:
            out.append(Line(**{k: getattr(a, k) for k in Line.__dataclass_fields__}))
    return out


def _skills(lines: list[Line]) -> list[str]:
    mine = [a for a in lines if "skills" in a.also and a.key == "skills"]
    whole = _joined(mine)
    listed = sum(1 for a in whole if re.search(r"[,;|\u2022\u00b7]", a.text)) >= max(1, 0.34 * len(whole))
    bars = sum(a.pipes > 0 for a in mine) > 1 or any(a.pipes > 1 for a in mine)  # a scan can turn "|" into "I"
    if not listed:  # one skill per line: only a bullet list can wrap
        for a, b in zip(mine, mine[1:]):
            a.more = a.more and a.bullet and not b.bullet
    out: list[str] = []
    if sum("," in a.text for a in mine) > 0.6 * len(mine):  # items end with commas, so a line without one goes on in the next
        for a, b in zip(mine, mine[1:]):
            a.more = a.more or (a.reach > 0.72 and " | " not in a.text + b.text and not a.text.endswith((".", ";")) and not b.bullet and not LABEL_LINE.match(b.text) and b.i == a.i + 1)
    for a in _joined(mine):
        cells = a.text.split(" | ")
        if len(cells) == 2 and not bars and len(cells[0].split()) <= 3 and re.search(r"[,;]", cells[1]) and not re.search(r"[,;]", cells[0]):
            a.text = cells[1]  # "Languages | Java, Python"
        text = re.sub(r"^[A-Za-z][\w &/+.\-]{1,38}?\s*(?::|\s\u2013\s|\s-\s(?=.*,))\s*(?=\S)", "", a.text) if re.match(r"^[^,;|]{2,40}?(:|\s[\u2013\-]\s)", a.text) else a.text
        for x in _split(re.sub(r"\s+[Il]\s+(?=[A-Z])", " | ", text) if bars else text):
            x = re.sub(r"^(and|&)\s+", "", x.strip(" .:-\u2013"), flags=re.I)
            x = re.sub(r"\s*\(\s*\d+\+?\s*(years?|yrs?|months?)\s*\)$", "", x, flags=re.I)
            x = re.sub(r"\s*[\-\u2013:(]\s*(beginner|basic|intermediate|advanced|expert|proficient|good|excellent|fluent|\d{1,3}\s?%|\d(\.\d)?\s*/\s*\d+)\)?$", "", x, flags=re.I)
            n = len(x.split())
            if x and 1 <= len(x) <= 60 and n <= 6 and re.search(r"[^\W\d_]", x) and not (n > 4 and a.bullet and not listed and x.endswith(".")):
                out.append(x)
    return list(dict.fromkeys(out))[:60]


def _certificates(lines: list[Line]) -> list[str]:
    mine = [a for a in lines if "certifications" in a.also and a.key == "certifications"] + [a for a in lines if "certifications" in a.also and a.key in ("education", "skills") and not DEGREE.search(a.text)]
    out = []
    for a in _joined(mine):
        parts = [a.text] if a.bullet or len(a.text) < 40 and "|" not in a.text else _split(a.text, ";|") if re.search(r"[;|]", a.text) else _split(a.text, ",") if a.text.count(",") > 1 else [a.text]
        for x in parts:
            x = re.sub(rf"[\s,\-\u2013(|]*(?:(?:issued|completed|valid)\b.*|{RANGE.pattern.replace('(?P<a>', '(?:').replace('(?P<b>', '(?:')}|{DATE})\)?\W*$", "", x, flags=re.I).strip(" .,-\u2013|(")
            if 3 <= len(x) <= 120 and re.search(r"[^\W\d_]{2}", x) and len(x.split()) <= 14:
                out.append(x)
    return list(dict.fromkeys(out))[:25]


def _languages(lines: list[Line]) -> list[str]:
    mine = [a for a in lines if "languages" in a.also and a.key in ("languages", "skills", "certifications", "education")] or [a for a in lines if a.key in ("personal", "top", "other") and re.match(r"^\W*languages?\b", a.text, re.I)]
    out = [w for a in mine for w in re.findall(r"[^\W\d_]+", a.text) if w.lower() in HUMAN and w[0].isupper()]
    return list(dict.fromkeys(out))[:15]


# -- tables --------------------------------------------------------------------------------------
def _table(doc: Doc, lines: list[Line], columns: dict, need: set[str]) -> list[dict[str, str]] | None:
    """Rows of a table whose first line names the columns, such as "Company | Designation | From | To"."""
    for n, a in enumerate(lines):
        head = _split_cells(doc, a.i)
        if len(head) < 2:
            continue
        cells = [" ".join(w[0] for w in c) for c in head]
        names = [next((k for k, rx in columns.items() if rx.search(c)), None) for c in cells]
        names = [None if k in names[:j] else k for j, k in enumerate(names)]  # "Exam passed ... Class": the first one is the degree
        if len(need & set(names)) < len(need) or len({x for x in names if x}) < 2 or max(len(c.split()) for c in cells) > 5 or any(YEAR.search(c) for c in cells):
            continue
        left = [c[0][1] for c in head]
        rows: list[dict[str, str]] = []
        before = a
        for b in lines[n + 1:]:
            parts = _split_cells(doc, b.i)
            if rows and len(parts) < 2 and (b.h > 1.1 * a.h or b.page == before.page and b.y - before.y > 2.6 * a.h):
                break
            before = b
            got = [(c[0][1], " ".join(w[0] for w in c if w[0] != "|").strip()) for c in parts]
            order = list(range(len(got)))
            dated = [k for k in order if YEAR.search(got[k][1])]
            if len(got) < len(names) and not (dated and all(k < len(names) and names[k] in ("year", "when", "start", "end") for k in dated)):
                order = [min(range(len(left)), key=lambda j, x=x: abs(left[j] - x)) for x, _ in got]  # some cells are empty: go by position
            filled: dict[str, str] = {}
            for c, (_, t) in zip(order, got):
                if c < len(names) and names[c] and t:
                    filled[names[c]] = f"{filled.get(names[c], '')} {t}".strip()
            half = rows and any(re.fullmatch(MON, rows[-1].get(k, ""), re.I) and YEAR.fullmatch(filled.get(k, "")) for k in ("start", "end"))  # "September" / "2023"
            if rows and len(got) < len(head) and (half or not any(YEAR.search(v) for v in filled.values())):
                for k, v in filled.items():  # the rest of a cell that wrapped
                    rows[-1][k] = f"{rows[-1].get(k, '')} {v}".strip()
            elif filled:
                rows.append(filled)
        return rows
    return None


# -- jobs ----------------------------------------------------------------------------------------
def _range(text: str):
    m = RANGE.search(text)
    if m and dates.parse(m["a"]) and (dates.is_now(m["b"]) or dates.parse(m["b"])):
        return m["a"].strip(), m["b"].strip(), m.span()
    m = SINCE.search(text)
    if m and dates.parse(a := m["a"] or m["a2"]) and not (len(text.split()) > 6 and re.search(r"\.\s*$|\.\s+[A-Z]\w+\s+\w+", text)):
        return a.strip(), "Present" if m["a"] or "onward" in m.group().lower() else "", m.span()
    return None


JOB_SENTENCE = re.compile(r"^\W*(?:(?:i\s+)?(?:have\s+|am\s+|was\s+)?(?:currently|presently|previously)?\s*)(?:worked|working|employed|served|serving|joined|associated)\s+(?:as|at|with|in|for)\s+(?:an?\s+|the\s+)?(?=[A-Z])", re.I)


_DUTY = re.compile(r"^(responsib|key\s+(result|respons|achiev)|roles?\s+and|worked|working|handled|handling|managed|led|developed|designed|created|prepared|assisted|implemented|achieved|responsible)\b|"
                   r"^(technologies|environment|tools?(\s+used)?|tech\s+stack|project(\s+(name|title))?|clients?|team\s+size|skills?)\s*[:\-\u2013]", re.I)
_SHORT_FORM = re.compile(r"\b(ltd|inc|co|pvt|corp|llc|llp|sr|jr)\.$|\b[A-Z]\.$", re.I)


def _prose(a: Line) -> bool:
    """A sentence about the work rather than the heading of a job."""
    if JOB_SENTENCE.match(a.text) and not a.bullet:  # "Worked as Sales Executive at ..."
        return len(a.text.split()) > 16
    n, flows = len(a.text.split()), a.more and "|" not in a.text
    ends = a.text.rstrip().endswith(".") and not _SHORT_FORM.search(a.text)
    return a.bullet or n > 16 or (n > 1 and ends) or (flows and (n > 9 or n > 6 and not TITLE.search(a.text))) or (n > 7 and a.text[:1].islower()) or bool(_DUTY.match(a.text))


WHOLE: dict[str, str] = {}  # "Team Leader" -> "Team Leader - Customer Service", for the resume being read


def _segments(text: str) -> list[str]:
    text = re.sub(r"[(\[]\s*[)\]]", " ", text).strip(" |")
    if JOB_SENTENCE.match(text):  # "Worked as Receptionist in Sanjeevani Clinic"
        text = re.sub(r"\s+in\s+(?=[A-Z])", " | ", JOB_SENTENCE.sub("", text))
    parts = re.split(r"\s*\|\s*|\s+[-\u2013\u2014]+\s+|\s*[\u2022\u00b7]\s*|,\s+|,(?=[A-Z][a-z])|\s+@\s+|\s+at\s+(?=[A-Z])|\s+with\s+(?=[A-Z])|\s+as\s+(?:an?\s+)?(?=[A-Z])|:\s+|\t", f" {text} ")
    parts = [x for p in parts for x in (re.split(r"\s+/\s+", p) if p.count(" / ") == 1 and sum(bool(TITLE.search(x)) for x in p.split(" / ")) == 1 else [p])]
    out: list[str] = []
    for chunk in re.split(r"[|,()\u2022]|\s(?:at|with|as|from)\s", text):
        pieces = [x.strip() for x in re.split(r"\s+[-\u2013\u2014]\s+", chunk)]
        for x, y in zip(pieces, pieces[1:]):
            if x and y and y.casefold() not in PLACES and not TIME_NOTE.match(y) and not _is_firm(y) and not _is_title(y):
                WHOLE[x] = chunk[chunk.index(x):chunk.index(y, chunk.index(x) + len(x)) + len(y)]
    for p in parts:
        p = p.strip(" ,;:|-\u2013\u2014.") if not re.search(r"\b(ltd|inc|co|pvt|corp|sr|jr)\.\s*$", p, re.I) else p.strip(" ,;:|-\u2013\u2014")
        p = re.sub(r"^[(\[]([^()\[\]]*)[)\]]$", r"\1", p).strip()
        p = p if p.count("(") == p.count(")") else p.strip("()")
        if out and p != "CO" and re.fullmatch(r"(pvt\.?\s*)?(ltd|inc|llc|llp|limited|corp|co)\.?", p, re.I):
            out[-1] += ", " + p
        elif re.search(r"[^\W\d_]", p) and p.casefold() not in PLACES and not TIME_NOTE.match(p) and not (out and p in US_CODES):
            q = re.match(r"^(.*?)\s*\(([^)]*)\)$", p)
            out.append(q[1] if q and q[1] and (q[2].casefold() in PLACES or TIME_NOTE.match(q[2])) else p)
    return out


def _is_title(s: str) -> int:
    hits = list(TITLE.finditer(s))
    if not hits:
        return 0
    tail = s[hits[-1].end():].strip(" .()-")
    if FIRM.search(tail):  # "Partners Software Ltd"
        return 0
    return 3 if not tail or re.fullmatch(r"(i{1,3}|iv|v|\d|l\d)", tail, re.I) else 2


def _is_firm(s: str) -> int:
    hits = list(FIRM.finditer(s))
    if not hits:
        return 0
    return 3 if not s[hits[-1].end():].strip(" .()") else 2


def _title_and_firm(segs: list[str], title_first: bool | None) -> tuple[str, str, float, bool | None]:
    segs = [s for s in segs if len(s) <= 90]
    if not segs:
        return "", "", GUESS, None
    if len(segs) == 1:
        return (segs[0], "", SURE, None) if _is_title(segs[0]) >= max(1, _is_firm(segs[0])) else ("", segs[0], SURE if _is_firm(segs[0]) else GUESS, None)
    t = max(range(len(segs)), key=lambda k: (_is_title(segs[k]) - 0.9 * _is_firm(segs[k]), -k))
    if _is_title(segs[t]) - 0.9 * _is_firm(segs[t]) > 0:
        rest = [k for k in range(len(segs)) if k != t]
        rest = [k for k in rest if not WHOLE.get(segs[t], "").endswith(segs[k])] or rest  # "Team Leader - Customer Service, Maple & Rowe"
        f = max(rest, key=lambda k: (_is_firm(segs[k]) - 0.5 * _is_title(segs[k]), -abs(k - t), -k))
        return segs[t], segs[f], SURE if _is_firm(segs[f]) or len(rest) == 1 else GUESS, t < f
    f = max(range(len(segs)), key=lambda k: (_is_firm(segs[k]), -k))
    if _is_firm(segs[f]):
        other = [k for k in range(len(segs)) if k != f]
        return segs[min(other, key=lambda k: abs(k - f))], segs[f], GUESS, None
    return (segs[0], segs[1], GUESS, None) if title_first is not False else (segs[1], segs[0], GUESS, None)


def _jobs(doc: Doc, lines: list[Line]) -> tuple[list[dict], dict]:
    mine = [a for a in lines if a.key == "experience"]
    alone = not mine
    if alone:
        mine = [a for a in lines if a.key in ("top", "summary", "personal")]
    for a in mine:
        left = min(c.x0 for c in mine if c.page == a.page and abs(c.x0 - a.x0) < 0.07)
        a.bullet = a.bullet or (a.x0 - left > 0.01 and len(a.text.split()) > 2 and not RANGE.search(a.text) and _is_firm(a.text) < 3 and _is_title(a.text) < 3)
    k = 0
    while k + 1 < len(mine):
        a, b = mine[k], mine[k + 1]
        if re.fullmatch(rf"\W*{DATE}\s*(?:to|[-\u2013\u2014])\s*(?:{MON})?", a.text, re.I) and (m := re.match(r"^(.*?)\s*\|\s*([^|]{4,20})$", b.text)) and (_range(f"{a.text} {m[2]}") or ("", ""))[1]:
            mine[k:k + 2] = [Line(b.i, f"{m[1]} | {a.text} {m[2]}", False, b.page, b.x0, b.x1, b.y, b.h, b.key, b.also)]  # dates that wrapped in a narrow right column
            continue
        if a.more and not a.bullet and not b.bullet and not RANGE.search(a.text) and not _prose(b) and a.page == b.page and TITLE.search(a.text) and re.search(r"[,|(]", b.text):
            mine[k:k + 2] = [Line(a.i, f"{a.text} {b.text}", False, a.page, a.x0, b.x1, a.y, a.h, a.key, a.also, b.more)]
        k += 1
    jobs: list[dict] = []
    sure: dict = {}
    WHOLE.clear()

    def add(title: str, company: str, start: str, end: str, p: float = SURE) -> None:
        if title or company:
            for k in ("title", "company"):
                sure["jobs", len(jobs), k] = p
            jobs.append({"title": title[:120] or None, "company": company[:120] or None, "start": start[:30] or None, "end": end[:30] or None})

    rows = _table(doc, mine, COLUMN, {"company"})
    if rows:
        for r in rows:
            got = _range(r.get("when", "")) if r.get("when") else None
            a, b = (got[0], got[1]) if got else (r.get("start", ""), r.get("end", ""))
            if dates.parse(a) or r.get("title"):
                add(r.get("title", ""), r.get("company", ""), a, b)
        if jobs:
            return jobs[:25], sure

    # "Organisation: ...", "Designation: ...", "Duration: ..."
    found: list[dict[str, str]] = []
    joined = _joined(mine)
    project = False
    for a in joined:
        project = (project or bool(re.match(r"^\W*(client\s+)?projects?\b", a.text, re.I))) and not LABELLED["company"].match(a.text)
        for part in re.split(r"\s+\|\s+(?=[A-Za-z ]{2,24}\s*:)", a.text):
            k, m = next(((k, m) for k, rx in LABELLED.items() if (m := rx.match(part))), (None, None))
            if k is None or (k == "when" and not _range(m["v"])) or (project and found and "company" in found[-1] and (k in found[-1] or "when" in found[-1])):
                continue
            if not found or k in found[-1]:
                found.append({})
            found[-1][k] = m["v"].strip()
            if k != "when" and (r := _range(m["v"])):
                found[-1].setdefault("when", m["v"])
                found[-1][k] = m["v"][:r[2][0]].strip(" |,(")
    if sum("company" in f or "title" in f for f in found) >= max(1, sum(bool(_range(a.text)) for a in joined) / 2) and any("company" in f for f in found):
        for f in found:
            got = _range(f.get("when", "")) or ("", "", None)
            firm = [s for s in _segments(f.get("company", "")) if s]
            more = [s for s in firm[1:] if not f.get("title") and _is_title(s)]
            add(f.get("title", "") or (more[0] if more else ""), firm[0] if firm else "", got[0], got[1])
        return jobs[:25], sure

    # Anything else: each pair of dates is one job, described by the short lines around it.
    marks, skip = [], -1
    for n, a in enumerate(mine):
        if n == skip or (a.bullet and len(a.text.split()) > 14):
            continue
        r = _range(a.text)
        if r and a.bullet and SINCE.search(a.text) and not RANGE.search(a.text) and SINCE.search(a.text).start() > 2:
            continue
        nxt = mine[n + 1] if n + 1 < len(mine) else None
        if not r and nxt and re.search(rf"\b{MON}$", a.text, re.I) and re.match(r"(?:19|20)\d\d\b", nxt.text) and (both := _range(f"{a.text} {nxt.text}")) and both[1]:
            r, skip = both, n + 1  # "(Jun" / "2024 - Present)"
        if (not r or not r[1]) and nxt and (not nxt.bullet or len(nxt.text.split()) < 4) and len(nxt.text) < 40 and not _range(nxt.text) and nxt.page == a.page:
            both = _range(f"{a.text} {nxt.text}")  # "Jan 2020 -" / "Present"
            if both and both[1] and both[2][0] < len(a.text) < both[2][1]:
                r, skip = both, n + 1
        if r:
            marks.append((n, r))
    at = {n for n, _ in marks}
    used: set[int] = set()
    down: bool | None = None
    title_first: bool | None = None
    for n, (start, end, span) in marks:
        a = mine[n]
        rest = f"{a.text[:span[0]].rstrip(' ([')} | {a.text[span[1]:].lstrip(' )]')}"
        here = _segments(rest)
        here = [s for s in here if not _prose(Line(0, s, False, 0, 0, 0, 0, 0))]

        def near(step: int, n=n) -> list[str]:
            got, k = [], n + step
            while 0 <= k < len(mine) and len(got) < 3 and k not in at and k not in used and mine[k].page - mine[n].page in (0, step) and not _prose(mine[k]):
                if step < 0 and k and mine[k - 1].more and _prose(mine[k - 1]):
                    break  # the end of a wrapped sentence
                got.append(k)
                k += step
            return got if step > 0 else got[::-1]
        up, below = near(-1), near(1)
        if down is None and not (any(_is_title(s) for s in here) and len(here) > 1):
            down = not up
        pick: list[int] = []
        enough = len(here) > 1 and any(_is_title(s) for s in here) and (len(re.findall(r"[^|]*[^\W\d_]{2}[^|]*", rest)) > 1 or any(_is_firm(s) and not _is_title(s) for s in here) or not (up or below))
        if not enough:
            first, second = (below, up) if down else (up, below)
            pick = first[:2] if down else first[-2:]
            if not pick and not here:
                pick = second[:2]
            elif len(here) + sum(len(_segments(mine[k].text)) for k in pick) < 2 and second and (down or second[0] + 1 not in at):
                pick = pick + second[:1]
            elif not pick:
                pick = second[:2] if down else second[-2:]
            tails = [s for s in here if any(w.endswith(s) and w != s for w in WHOLE.values())]
            if len(here) - len(tails) > 1 and not any(_is_firm(s) for k in pick for s in _segments(mine[k].text)):
                pick = []  # both names are probably on this line already
        used |= {n, *pick} | ({n + 1} if span[1] > len(a.text) else set())
        above = [s for k in pick if k < n for s in _segments(mine[k].text)]
        under = [s for k in pick if k > n for s in _segments(mine[k].text)]
        title, firm, p, order = _title_and_firm(above + here + under, title_first)
        if firm and not _is_firm(firm) and WHOLE.get(title, "").endswith(firm) and jobs:
            title, firm = WHOLE[title], ""
        if title and not firm and jobs and _is_title(title) and not alone:
            firm, p = jobs[-1]["company"] or "", GUESS  # a promotion: the employer is printed only once, above
        if alone and not (title and _is_title(title) and firm):
            continue
        title_first = order if order is not None else title_first
        if (w := WHOLE.get(title)) and firm and firm not in w:
            title = w
        add(title, firm, start, end, p)
    return jobs[:25], sure


# -- education -----------------------------------------------------------------------------------
def _schools(doc: Doc, lines: list[Line]) -> tuple[list[dict], dict]:
    mine = [a for a in lines if a.key == "education"]
    if not mine:
        mine = [a for a in lines if a.key in ("top", "summary", "personal", "certifications", "other") and DEGREE.search(a.text) and (SCHOOL.search(a.text) or YEAR.search(a.text))]
    out: list[dict] = []
    rows = _table(doc, mine, EDU_COLUMN, {"qualification"})
    if rows:
        for r in rows:
            years = YEAR.findall(r.get("year", ""))
            if r.get("qualification"):
                out.append({"qualification": r["qualification"], "college": r.get("college") or None, "year": years[-1] if years else None})
        if out:
            return out[:12], {}
    for a, b in zip(mine, mine[1:]):  # a line that starts a new entry is never the rest of the last one
        if (m := DEGREE.search(b.text)) and m.start() < 3 or re.match(rf"^\W*{DATE}", b.text, re.I):
            a.more = False
        elif DEGREE.search(a.text) and SCHOOL.search(b.text) and not SCHOOL.search(a.text) and b.text[:1].isupper() and not re.search(r"\s(from|at|[-\u2013])\s|,|\s(from|at|in|of|and|&|[-\u2013])$", a.text):
            a.more = False
    items: list[tuple[str, str]] = []
    for a in _joined(mine):
        text = a.text
        r = RANGE.search(text)
        year = None
        if r and (y := YEAR.findall(r["b"]) or YEAR.findall(r["a"])):
            year, text, front = y[-1], f"{text[:r.start()]} | {text[r.end():]}", r.start() < 3
        elif y := list(YEAR.finditer(text)):
            m = y[-1]
            head = re.sub(rf"(?:\b(?:in|year|passed|passing|batch|class\s+of|completed|expected|graduat\w+)\b[\s:]*|{MON}\s*,?\s*)+$", "", text[:m.start()], flags=re.I)
            year, text, front = m.group(), f"{head} | {text[m.end():]}", m.start() < 3
        if year and front:
            items.append(("year", year))
        for s in re.split(r"\s*\|\s*|\s+[-\u2013\u2014]+\s+|(?<=[a-z])[-\u2013]\s+(?=[A-Z])|,\s+|;\s*|\s+from\s+|\s+at\s+(?=[A-Z])|:\s+|\s*[\u2022\u00b7]\s*", text):
            s = s.strip(" ,;:|-\u2013\u2014.") if not re.search(r"\b[A-Z]\.$", s) else s.strip(" ,;:|-\u2013\u2014")
            s = s.strip("()") if s.count("(") != s.count(")") else re.sub(r"^\((.*)\)$", r"\1", s)
            s = re.sub(r"^(from|at)\s+|\s+(in|from|at|of|the)$", "", s)
            if (s.casefold() in CITIES or s.casefold() in REGIONS) and items and items[-1][0] == "college" and f"{items[-1][1]}, {s}" in a.text:
                items[-1] = ("college", f"{items[-1][1]}, {s}")
                continue
            if not s or MARKS.search(s) or s.casefold() in PLACES or not re.search(r"[^\W\d_]{2}|\bX\b", s) and not DEGREE.search(s):
                continue
            weak = r"(?i)(higher|senior)?\s*secondary|high\s+school|degree|intermediate"
            c = SCHOOL.search(s)
            d = next((m for m in DEGREE.finditer(s) if not re.fullmatch(weak, m.group().strip())), None) or (None if c and not re.search(r"\b(pass(ed)?|certificate)\b", s, re.I) and re.search(r"\b(school|college|vidyalaya|academy|convent)\b(?!\s+(certificate|diploma))", s, re.I) else DEGREE.search(s))
            if d and not (c and d.start() > c.start() and not re.match(r"(?i)high\s+school\s+(diploma|certificate)", s)) and len(s.split()) <= 14:
                items.append(("qualification", s))
            elif c:
                items.append(("college", s))
            else:
                items.append(("text", s))
        if year and not front:
            items.append(("year", year))
    style = next((k for k, _ in items if k != "text"), None)
    cur: dict[str, str] = {}
    last = ""
    for k, s in items:
        if k == "text":
            if last == "qualification" and not re.search(r"\b(in|of)\b|\(", cur["qualification"]) and len(s.split()) <= 6 and "subject" not in cur and len(DEGREE.sub("", cur["qualification"]).strip(" .()'")) < 3:
                cur["qualification"] += f", {s}"  # "B.Tech, Computer Science"
                cur["subject"] = "1"
            elif cur.get("qualification") and "college" not in cur and "maybe" not in cur and len(s.split()) <= 8:
                cur["maybe"] = s
            last = k
            continue
        if cur.get("qualification") and (k == "qualification" or (k == style and k in cur)):
            old = cur
            out.append(cur)
            cur = {"college": old["college"]} if style == "college" and k == "qualification" and "college" in old else {}
        if k not in cur:
            cur[k] = s
        last = k
    out.append(cur)
    sure, res = {}, []
    for e in out:
        if e.get("qualification"):
            if "college" not in e and "maybe" in e:
                sure["education", len(res), "college"] = GUESS
            res.append({"qualification": e["qualification"][:140], "college": (e.get("college") or e.get("maybe") or "")[:140] or None, "year": e.get("year")})
    return res[:12], sure


def _clip(v, schema: dict = SCHEMA):
    """Keeps everything within the sizes the rest of the app expects, whatever a strange resume contains."""
    if isinstance(v, str):
        return v.strip()[:schema.get("maxLength", 200)]
    if isinstance(v, list):
        return [_clip(x, schema["items"]) for x in v[:schema["maxItems"]]]
    return {k: _clip(x, schema["properties"][k]) for k, x in v.items()} if isinstance(v, dict) else v


def read(doc: Doc) -> tuple[dict, dict, list[str]]:
    """The details of one resume in the shape the model would give, how sure the rules were, and sections that gave nothing."""
    doc = _open_rows(_side_by_side(doc))
    bad = rules.hostile_lines(doc)
    lines = _side_headings(_lines(doc, bad))
    mails, nums = rules.emails(doc), rules.phones(doc)
    if not lines:
        return {"full_name": None, "city": None, "state": None, "jobs": [], "education": [], "skills": [], "certifications": [], "languages": [], "notice_period": None, "current_ctc": None, "expected_ctc": None}, {}, []
    scan = any(w[5] < 0.999 for w in doc.words)
    _sections(lines, None, scan)
    top = min(a.i for a in lines)
    contact = [doc.word_line[f.first] for f in [*mails[:1], *nums[:1]] if not doc.lines[doc.word_line[f.first]].get("link")]
    name, at, p_name = _name(doc, lines, mails, {top, *(c - 1 for c in contact), *(c - 2 for c in contact)})
    lines = _side_headings(_lines(doc, bad))
    _sections(lines, at, scan)
    city, state, p_place = _place(lines, contact or [top])
    jobs, s1 = _jobs(doc, lines)
    schools, s2 = _schools(doc, lines)
    text = "\n".join(a.text for a in lines if a.key not in ("experience", "projects"))
    soon = re.search(r"\bnotice\s*period\b[^:|\n]{0,20}[:|]\s*(?P<v>[^|\n]{2,40})|\b(?P<w>immediate(?:ly)?\s+(?:joiner|available)|available\s+immediately)\b", text, re.I)
    data = {"full_name": name[:80] if name else None, "city": city, "state": state, "jobs": jobs, "education": schools, "skills": _skills(lines), "certifications": _certificates(lines),
            "languages": _languages(lines), "notice_period": (soon["v"] or soon["w"]).strip() if soon else None, "current_ctc": None, "expected_ctc": None}
    full = {k: sum(len(a.text.split()) for a in lines if a.key == k) for k in ("experience", "education", "skills")}
    gaps = [k for k, got in (("experience", jobs), ("education", schools), ("skills", data["skills"])) if full[k] >= 3 and not got]
    if sum(len(a.text.split()) for a in lines) > 60 and not any(a.key == "heading" for a in lines):
        gaps.append("layout")  # a long resume without one heading that is known: more may have been missed
    return _clip(data), {("full_name",): p_name, ("city",): p_place, ("state",): p_place, **s1, **s2}, gaps
