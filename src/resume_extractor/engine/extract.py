"""Puts rules and model output together, proves every value against the resume, and works out the rest in code."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import dates, rules
from .doc import Doc, Hit
from .places import HUMAN, PLACES
from .prompt import LISTS, check  # noqa: F401 - check is used by the pipeline

NAME, EMAIL, PHONE, ALT, CITY, STATE = "full_name", "email", "phone", "alt_phone", "city", "state"
FIELDS = [NAME, EMAIL, PHONE, ALT, CITY, STATE, "linkedin", "portfolio", "current_title", "current_company", "experience", "skills", "highest_qualification",
          "college", "graduation_year", "certifications", "languages", "notice_period", "current_ctc", "expected_ctc"]

# Plain-language reasons shown to the user.
DOUBTS = {
    "not_found": "This text was not found in the resume.",
    "email_typo": "The email address looks misspelled or cut off.",
    "phone_invalid": "This does not look like a complete phone number.",
    "ocr": "Read from a scan that was hard to read.",
    "name_odd": "This may not be the person's name.",
    "far": "Found far from the contact details.",
    "years_only": "Worked out from years only, so it is approximate.",
    "dates_unclear": "Some job dates could not be read, so they were left out of the total.",
    "stated": "Copied from the resume text; there were no job dates to check it against.",
    "mixed": "The title, company and dates were not found close together.",
    "incomplete": "There may be more items in this list than were picked up.",
    "unsure": "The app was not sure about this one.",
}


@dataclass
class Value:
    value: str = ""
    source: str = ""                    # exact text in the resume
    spans: list = field(default_factory=list)  # [first word, last word] pairs
    doubt: str = ""                     # key of DOUBTS, or empty

    def to_json(self) -> dict:
        return {"value": self.value, "source": self.source, "spans": self.spans, "doubt": self.doubt}


@dataclass
class Result:
    fields: dict[str, Value] = field(default_factory=dict)
    jobs: list[dict[str, Value]] = field(default_factory=list)
    education: list[dict[str, Value]] = field(default_factory=list)
    months: int | None = None
    flags: list[str] = field(default_factory=list)  # resume-level reasons for review


def model_text(doc: Doc) -> tuple[str, set[int]]:
    """What the model is shown: the resume without lines that read like orders to a computer."""
    bad = rules.hostile_lines(doc)
    text = "\n".join(t for i, t in enumerate(doc.texts) if i not in bad and not doc.lines[i].get("link"))
    return re.sub(r"<{3,}|>{3,}", " ", text), bad  # these marks show the model where the resume begins and ends


def chunks(text: str, count, limit: int) -> list[str]:
    """Split a very long resume on line breaks so each part fits the model."""
    if count(text) <= limit:
        return [text]
    out, cur, n = [], [], 0
    for ln in text.split("\n"):
        k = count(ln) + 1
        if cur and n + k > limit:
            out.append("\n".join(cur))
            cur, n = [], 0
        cur.append(ln[:4000])
        n += k
    return out + ["\n".join(cur)]


def merge(parts: list[dict]) -> dict:
    out = dict(parts[0])
    for p in parts[1:]:
        for k, v in p.items():
            if isinstance(v, list):
                out[k] = out[k] + [x for x in v if x not in out[k]]
            elif out[k] is None:
                out[k] = v
    return out


_JUNK = re.compile(r"^\W*(null|none|n/?a|nil|not\s+(mentioned|provided|available|specified|given)|unknown|-+)\W*$", re.I)


def _prove(doc: Doc, text: str | None, near: int | list[int] | None = None, bad: set[int] = frozenset()) -> Value:
    """Find the value in the resume and take the text from there, so what is saved is always the printed text."""
    text = (text or "").strip()
    if not text or _JUNK.match(text):
        return Value()
    hits = [h for h in doc.find(text) if h.line not in bad and not doc.in_address(h)]  # "mei-agarwal" in a web address does not prove a name
    if not hits:
        return Value(text, "", [], "not_found")
    spots = [near] if isinstance(near, int) else near
    h = min(hits, key=lambda h: (min(abs(h.line - s) for s in spots), h.first)) if spots else hits[0]
    return _from_hit(doc, h, text)


def _from_hit(doc: Doc, h: Hit, wanted: str) -> Value:
    src = h.text.strip(" ,;:|\u2022\u00b7") or h.text
    if src.count("(") > src.count(")"):  # keep a closing bracket that belongs to the value
        w = doc.words[h.last][0]
        if ")" in w:
            src += ")"
    return Value(src, src, [[h.first, h.last]], "ocr" if doc.confidence(h.first, h.last) < 0.8 else "")


def _found(doc: Doc, f: rules.Found | None) -> Value:
    if not f:
        return Value()
    return Value(f.value, f.source, [[f.first, f.last]], f.doubt or ("ocr" if doc.confidence(f.first, f.last) < 0.85 else ""))


def _nice_case(s: str) -> str:
    """ROHAN D'SOUZA -> Rohan D'Souza. Only touches text that is all capitals."""
    if not s.isupper() or len(s) < 4:
        return s
    return re.sub(r"[^\W\d_]+", lambda m: m[0].capitalize() if len(m[0]) > 1 else m[0], s)


SURE = 0.45  # below this the model is close to a coin toss
SECTION = re.compile(r"\b(resume|curriculum|vitae|cv|bio-?data|profile|summary|objective|experience|education|skills?|contact|phone|email|address|technologies|solutions|limited|ltd|pvt|"
                     r"university|college|institute|school|engineer|developer|manager|executive|analyst|designer|teacher|nurse|page)\b", re.I)

RANKS = [
    (8, r"\b(ph\.?\s?d|doctor(ate)?|d\.?phil|m\.?d\b(?!s)|dm\b|mch)\b"),
    (7, r"\b(m\.?\s?(tech|e|sc|com|a|s|p\.?t|d\.?s|b\.?a|c\.?a|phil|pharm|arch|des|ed|p\.?h|s\.?w|b\.?b\.?s)|mba|mca|masters?|post\s*graduat\w*|pg\s?d\w*|pgce|pg\b|ll\.?m|executive\s+mba)\b"),
    (6, r"\b(chartered accountant|c\.?a\b(?!\w)|cfa|cma|icwa|company secretary)\b"),
    (5, r"\b(b\.?\s?(tech|e|sc|com|a|s|b\.?a|c\.?a|pharm|arch|des|ed|b\.?m|f\.?a|d\.?s|p\.?t|voc|h\.?m)|bachelors?|bba|bca|mbbs|graduat(e|ion)|degree|ll\.?b|honou?rs)\b"),
    (4, r"\b(diploma|polytechnic|gnm|anm|iti|associate|hnd|hnc|btec|nvq)\b"),
    (2, r"\b(12th|xii|hsc|h\.s\.c|intermediate|higher secondary|puc|10\s?\+\s?2|plus two|a[\s\-]levels?|senior secondary|class 12)\b"),
    (1, r"\b(10th|x\b|ssc|s\.s\.c|sslc|matric\w*|secondary|high school|gcse|class 10)\b"),
]


def rank(q: str) -> int:
    low = q.lower()
    return next((r for r, rx in RANKS if re.search(rx, low)), 3 if q else 0)


def assemble(doc: Doc, model: dict | None, *, region: str = "IN", as_of: tuple[int, int], hidden: int = 0, sure: dict | None = None) -> Result:
    res = Result()
    f = res.fields
    bad = rules.hostile_lines(doc)
    if bad:
        res.flags.append("hostile_text")
    if hidden > 3:
        res.flags.append("hidden_text")
    m = model or {"jobs": [], "education": [], **{k: [] for k in LISTS}}
    if model is None:
        res.flags.append("model_failed")

    mails, nums = rules.emails(doc), rules.phones(doc, region)
    f[EMAIL] = _found(doc, mails[0] if mails else None)
    f[PHONE] = _found(doc, nums[0] if nums else None)
    f[ALT] = _found(doc, nums[1] if len(nums) > 1 else None)
    f["linkedin"], f["portfolio"] = _found(doc, rules.linkedin(doc)), _found(doc, rules.portfolio(doc))

    f[NAME] = _name(doc, m.get("full_name"), bad)
    contact = [doc.word_line[x.spans[0][0]] for x in (f[EMAIL], f[PHONE], f[NAME]) if x.spans and not doc.lines[doc.word_line[x.spans[0][0]]].get("link")]
    for k in (CITY, STATE):
        v = _prove(doc, m.get(k), contact or [0], bad)
        v.value = _nice_case(v.value)
        if v.spans and contact and not v.doubt:
            ln = doc.word_line[v.spans[0][0]]
            labelled = re.search(r"\b(location|address|city|based|residing|residence|place)\b", doc.texts[ln] + " " + (doc.texts[ln - 1] if ln else ""), re.I)
            if min(abs(ln - c) for c in contact) > 6 and not labelled:
                v = Value()  # a place far from the contact details is a job or college location, not a home
        f[k] = v
    if f[STATE].value and not f[CITY].value and f[STATE].doubt == "not_found":
        f[STATE] = Value()

    sure = sure or {}
    for k in (NAME, CITY, STATE):
        _unsure(f[k], sure.get((k,), 1.0))
    _jobs(doc, m["jobs"], res, bad, as_of, sure)
    _education(doc, m["education"], res, bad, sure)
    used = {doc.word_line[a] for row in res.jobs + res.education for k in ("company", "title", "college", "start") if k in row for a, _ in row[k].spans}
    for k in (CITY, STATE):  # "Bluepeak Ltd, Pune" says where the job was, not where the person lives
        if f[k].spans and doc.word_line[f[k].spans[0][0]] in used:
            f[k] = Value()

    awards = re.compile(r"\b(awards?|performer|employee of the|appreciation|winner|prize)\b", re.I)
    m = {**m, "certifications": [x for x in m["certifications"] if not awards.search(x) or re.search(r"certifi", x, re.I)]}
    for k in LISTS:
        f[k] = _list(doc, m[k], bad)
    _separate(f)
    for k in ("notice_period", "current_ctc", "expected_ctc"):
        f[k] = _labelled(doc, k, m.get(k), bad)
    for k in FIELDS:
        f.setdefault(k, Value())
    if not doc.words:
        res.flags.append("no_text")
    elif not f[NAME].value or not (f[EMAIL].value or f[PHONE].value):
        res.flags.append("no_contact")
    return res


def _name(doc: Doc, said: str | None, bad: set[int]) -> Value:
    v = _prove(doc, said, 0, bad)
    if not v.value:
        return v
    if re.fullmatch(r"(\w\W?\s){3,}\w\W?", v.value) and said:  # J O H N  D O E
        v.value = said.strip()
    if said and " " not in v.value and " " in said.strip() and said.replace(" ", "") == v.value:  # words that a scan ran together
        v.value = said.strip()
    v.value = re.sub(r"\b([A-Z])\.(?=[A-Z][A-Za-z])", r"\1. ", v.value)  # "S.Deshpande"
    if not v.doubt and (re.search(r"[\d@/]", v.value) or SECTION.search(v.value) or len(v.value.split()) > 6 or len(v.value) < 3):
        v.doubt = "name_odd"
    v.value = _nice_case(re.sub(r"^(mr|mrs|ms|miss|dr)\.?\s+", "", v.value, flags=re.I)) if not v.doubt else v.value
    return v


def _unsure(v: Value, p: float) -> None:
    if v.value and not v.doubt and p < SURE:
        v.doubt = "unsure"


def _jobs(doc: Doc, items: list, res: Result, bad: set[int], as_of, sure: dict) -> None:
    spans, unclear, at = [], False, 0
    for n, it in enumerate(items):
        title, company = (it.get("title") or "").strip(), (it.get("company") or "").strip()
        if not title and not company:
            continue
        anchor = _anchor(doc, [company, title], at, bad)
        job = {k: _prove(doc, it.get(k), anchor, bad) for k in ("title", "company", "start", "end")}
        for k in ("start", "end"):
            job[k].value = _digits(job[k].value)
        if job["start"].value and not job["end"].value:  # "Jan 2020 - Present" copied into one field
            two = dates.split_range(job["start"].value)
            if two:
                job["start"], job["end"] = (_prove(doc, x, anchor, bad) for x in two)
        if dates.is_now(it.get("end")) and job["end"].doubt == "not_found":
            job["end"] = _still_there(doc, job, anchor, bad)
        _trim_place(doc, job["company"])
        lines = [doc.word_line[v.spans[0][0]] for v in job.values() if v.spans]
        if lines:
            at = max(at, min(lines))
            if max(lines) - min(lines) > 8:
                for v in job.values():
                    v.doubt = v.doubt or "mixed"
        for k, v in job.items():
            _unsure(v, sure.get(("jobs", n, k), 1.0))
        if any(_same(job, j) for j in res.jobs):
            continue
        res.jobs.append(job)
        sp = dates.month_span(job["start"].value, job["end"].value, as_of)
        if sp and "not_found" not in (job["start"].doubt, job["end"].doubt):
            spans.append(sp)
        else:
            unclear = True
    exp = Value()
    if spans:
        res.months = dates.total_months(spans)
        exp = Value(dates.pretty(res.months), "; ".join(f"{j['start'].source} - {j['end'].source}" for j in res.jobs if j["start"].source and j["end"].source),
                    [s for j in res.jobs for k in ("start", "end") for s in j[k].spans],
                    "dates_unclear" if unclear else "years_only" if any(s[2] for s in spans) else "")
    else:
        for i, t in enumerate(doc.texts):
            hit = re.search(r"\b\d{1,2}(\.\d{1,2})?\s*\+?\s*(years?|yrs?)\b(?=.{0,40}\bexperience\b)|(?<=experience)\W{0,3}\d{1,2}(\.\d{1,2})?\s*\+?\s*(years?|yrs?)", t, re.I)
            if hit and i not in bad:
                exp = _prove(doc, hit.group().strip(" :-"), i, bad)
                exp.doubt = exp.doubt or "stated"
                break
    res.fields["experience"] = exp
    now = [j for j in res.jobs if dates.is_now(j["end"].value)]
    cur = max(now, key=lambda j: tuple(x or 0 for x in dates.parse(j["start"].value) or (0, 0)), default=None)  # "2020" and "Jan 2020" can stand side by side
    for k, src in (("current_title", "title"), ("current_company", "company")):
        v = cur[src] if cur else Value()
        res.fields[k] = Value(v.value, v.source, v.spans, v.doubt)


_NOW_WORDS = re.compile(r"\b(present|current(ly)?|till\s+(date|now|today)|to\s+date|until\s+now|ongoing|continuing|now)\b", re.I)


def _still_there(doc: Doc, job: dict, anchor: int | None, bad: set[int]) -> Value:
    """The model wrote "Present" where the resume uses other words, such as "till now". Use the printed words."""
    at = doc.word_line[job["start"].spans[0][0]] if job["start"].spans else anchor
    for i in range(at, min(at + 3, len(doc.texts))) if at is not None else ():
        if i not in bad and (m := _NOW_WORDS.search(doc.texts[i])):
            return _prove(doc, m.group(), i, bad)
    return Value("Present", "", [], "not_found")


def _digits(s: str) -> str:
    """A scan can turn 2025 into 2o25."""
    return re.sub(r"(?<=\d)[oO](?=\d|\b)|\b[oO](?=\d)", "0", s)


def _trim_place(doc: Doc, v: Value) -> None:
    head, sep, tail = v.value.rpartition(", ")
    if sep and v.spans and tail.strip(" .").casefold() in PLACES:
        n = len(tail.split())
        v.value = v.source = head
        v.spans = [[v.spans[0][0], max(v.spans[0][0], v.spans[0][1] - n)]]


def _anchor(doc: Doc, texts: list[str], after: int, bad: set[int]) -> int | None:
    """The line where a job or degree is printed: the first place its two names appear close together."""
    a, b = ([h.line for h in doc.find(t) if h.line not in bad] if t else [] for t in texts)
    pairs = [(abs(x - y) + (3 if min(x, y) < after else 0), min(x, y)) for x in a for y in b]
    if pairs:
        return min(pairs)[1]
    one = [x for x in a or b if x >= after] or a or b
    return one[0] if one else None


def _same(a: dict, b: dict) -> bool:
    return all(a[k].value.casefold() == b[k].value.casefold() for k in ("title", "company", "start"))


def _education(doc: Doc, items: list, res: Result, bad: set[int], sure: dict) -> None:
    at = 0
    for n, it in enumerate(items):
        q, c = (it.get("qualification") or "").strip(), (it.get("college") or "").strip()
        if not q and not c:
            continue
        anchor = _anchor(doc, [q, c], at, bad)
        e = {k: _prove(doc, it.get(k), anchor, bad) for k in ("qualification", "college", "year")}
        if e["year"].value and (y := re.findall(r"(?:19|20)\d\d", e["year"].value)) and len(y) > 1:
            e["year"] = _prove(doc, y[-1], anchor, bad)
        if not e["year"].value and e["qualification"].spans:  # one clear year printed on the same line
            ln = doc.word_line[e["qualification"].spans[0][0]]
            y = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", doc.texts[ln])
            if y and len(y) <= 2 and sum(bool(doc.find(o.get("qualification") or "\0") and any(h.line == ln for h in doc.find(o["qualification"]))) for o in items) == 1:
                e["year"] = _prove(doc, y[-1], ln, bad)
        for k, v in e.items():
            _unsure(v, sure.get(("education", n, k), 1.0))
        if anchor is not None:
            at = max(at, anchor)
        if not any(e["qualification"].value.casefold() == x["qualification"].value.casefold() and e["college"].value.casefold() == x["college"].value.casefold() for x in res.education):
            res.education.append(e)
    top = max(res.education, key=lambda e: (rank(e["qualification"].value), _year(e["year"].value)), default=None)
    for k, src in (("highest_qualification", "qualification"), ("college", "college"), ("graduation_year", "year")):
        v = top[src] if top else Value()
        res.fields[k] = Value(v.value, v.source, v.spans, v.doubt)


def _year(s: str) -> int:
    y = re.findall(r"(?:19|20)\d\d", s)
    return int(y[-1]) if y else 0


def _list(doc: Doc, items: list, bad: set[int]) -> Value:
    seen, vals, spans, doubt = set(), [], [], ""
    last = None
    for x in items:
        v = _prove(doc, x, last, bad)
        k = re.sub(r"[^\w+#]+", "", v.value).casefold() or v.value
        if not v.value or k in seen:
            continue
        seen.add(k)
        if v.spans:
            last = doc.word_line[v.spans[0][0]]
        doubt = doubt or v.doubt
        vals.append(v.value)
        spans += v.spans
    if not doubt and _more_on_line(doc, spans):
        doubt = "incomplete"
    return Value("; ".join(vals), "; ".join(vals) if doubt != "not_found" else "", spans, doubt)


def _more_on_line(doc: Doc, spans: list) -> bool:
    """A printed list such as "Docker | MongoDB | React | AWS" of which only a part was picked up."""
    taken = {w for a, b in spans for w in range(a, b + 1)}
    for ln in {doc.word_line[a] for a, _ in spans}:
        start, words = doc.line_start[ln], doc.lines[ln]["w"]
        items, cur = [], []
        for i, w in enumerate(words):
            if i in doc.lines[ln]["b"] or re.match(r"^[|,;\u2022\u00b7]", w[0]):
                items.append(cur)
                cur = []
            if re.search(r"\w", w[0]):
                cur.append(start + i)
            if re.search(r"[|,;\u2022\u00b7]$", w[0]):
                items.append(cur)
                cur = []
        items = [x for x in [*items, cur] if x]
        missed = sum(1 for x in items if not taken & set(x))
        if len(items) >= 4 and missed >= 2 and missed > 0.35 * len(items):
            return True
    return False


def _separate(f: dict[str, Value]) -> None:
    """Programming languages are skills, and spoken languages are not."""
    langs = [x for x in f["languages"].value.split("; ") if x]
    keep = [x for x in langs if set(re.findall(r"[a-z]+", x.lower())) & HUMAN]
    if len(keep) != len(langs):
        f["languages"].value = f["languages"].source = "; ".join(keep)
        f["languages"].spans = f["languages"].spans[:0] if not keep else f["languages"].spans
        f["languages"].doubt = ""
    known = {x.casefold() for x in keep}
    skills = f["skills"].value.split("; ") if f["skills"].value else []
    left = [x for x in skills if x.casefold() not in known]
    if len(left) != len(skills):
        f["skills"].value = f["skills"].source = "; ".join(left)


LABELS = {
    "notice_period": re.compile(r"\b(notice(\s*period)?|availab(le|ility)|join(ing)?|serving)\b", re.I),
    "current_ctc": re.compile(r"\b((current|present|last|drawn|existing)\s*(annual\s*)?(ctc|salary|package|compensation|pay)|c\.?ctc|ctc|salary)\b", re.I),
    "expected_ctc": re.compile(r"\b(expect(ed|ation)s?\s*(annual\s*)?(ctc|salary|package|compensation|pay)?|e\.?ctc|desired\s+(salary|ctc))\b", re.I),
}


PRINTED = {
    "notice_period": re.compile(r"(?:^|\|)\W*(?:[\w ]{0,14}/ ?)?notice\s*period\s*(?:\(.{1,12}\)\s*)?[:\-\u2013|]\s*(?P<v>[^|]+?)\s*(?:\||$)", re.I),
    "current_ctc": re.compile(r"(?:^|\|)\W*(?:current|present|last(?:\s+drawn)?)\s*(?:annual\s*)?(?:ctc|salary|package|compensation)\s*(?:\(.{1,12}\)\s*)?[:\-\u2013|]\s*(?P<v>[^|]+?)\s*(?:\||$)", re.I),
    "expected_ctc": re.compile(r"(?:^|\|)\W*(?:expected\s*(?:annual\s*)?(?:ctc|salary|package|compensation)|ectc|e\.ctc)\s*(?:\(.{1,12}\)\s*)?[:\-\u2013|]\s*(?P<v>[^|]+?)\s*(?:\||$)", re.I),
}


_NOTICE = re.compile(r"\d|\b(immediate(ly)?|negotiable|serving|served|days?|weeks?|months?|join(er|ing)?|available|nil|none|one|two|three)\b", re.I)


def _labelled(doc: Doc, key: str, said: str | None, bad: set[int]) -> Value:
    """These values are trusted only beside their label; otherwise a number from elsewhere could slip in."""
    rx = LABELS[key]
    for i, t in enumerate(doc.texts):  # "Notice Period: 30 days" needs no model
        hit = PRINTED[key].search(t)
        if hit and key == "notice_period" and not _NOTICE.search(hit["v"]):
            continue  # a table row that ran together: the label of one row beside the value of another
        if hit and i not in bad and len(hit["v"]) <= 40 and not any(o.search(hit["v"]) for k, o in LABELS.items() if k != key):
            at = [h for h in doc.find(hit["v"]) if h.line == i]
            if at:
                v = _from_hit(doc, at[-1], hit["v"])
                v.value = v.source = hit["v"].strip(" .;,")
                nxt = doc.texts[i + 1] if i + 1 < len(doc.texts) else ""
                if re.search(r"\bper$", v.value) and (unit := re.match(r"(annum|month|year)\b", nxt, re.I)):  # wrapped onto the next line
                    v.value = v.source = f"{v.value} {unit[0]}"
                    v.spans.append([doc.line_start[i + 1]] * 2)
                return v
    v = _prove(doc, said, None, bad)
    if not v.value:
        return v
    if v.doubt == "not_found":
        return v
    for h in doc.find(said or ""):
        if h.line in bad:
            continue
        here = doc.texts[h.line]
        before = doc.texts[h.line - 1] if h.line else ""
        ctx = here if rx.search(here) else before if len(before) < 40 else ""
        if not rx.search(ctx):
            continue
        if key == "current_ctc" and LABELS["expected_ctc"].search(ctx) and not re.search(r"\b(current|present)\b", ctx, re.I):
            continue
        out = _from_hit(doc, h, said or "")
        out.value = re.sub(rf"^{rx.pattern}\s*[:\-\u2013]*\s*", "", out.value, flags=re.I).strip() or out.value
        return out
    return Value()
