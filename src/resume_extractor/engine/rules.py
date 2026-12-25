"""Contact details found by code, not by the model: email, phones, LinkedIn, GitHub/portfolio. Also spots hostile text."""
from __future__ import annotations

import re
from dataclasses import dataclass

import phonenumbers as pn

from .doc import Doc

EMAIL = re.compile(r"(?<![\w.+-])[a-z0-9][a-z0-9._%+\-]{0,63}@(?:[a-z0-9](?:[a-z0-9\-]{0,62}[a-z0-9])?\.)+[a-z]{2,24}(?![\w@])", re.I)
PHONE = re.compile(r"(?<![\w.@/\-])(?:\(?\+\s?\d{1,3}\)?|\(?0{0,2}\d)[\d\s().\-\u2010\u2011\u2013]{6,18}\d(?![\w@])")
LINKEDIN = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|pub)/[\w%\-.]+/?", re.I)
CODE_SITE = re.compile(r"(?:https?://)?(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|behance\.net|dribbble\.com|kaggle\.com|stackoverflow\.com/users)/[\w%\-./]*[\w%\-]", re.I)
SITE = re.compile(r"(?<![\w@.])(?:https?://[\w\-]+(?:\.[\w\-]+)+(?:/[\w%\-./~]*)?|www\.[\w\-]+(?:\.[\w\-]+)+(?:/[\w%\-./~]*)?|[\w\-]+\.(?:github\.io|vercel\.app|netlify\.app|wixsite\.com)(?:/[\w%\-./~]*)?)", re.I)
NOT_PORTFOLIO = re.compile(r"linkedin|facebook|instagram|twitter|x\.com|youtube|coursera|credly|udemy|google\.com/maps|wa\.me|schemas\.", re.I)
LABEL_SITE = re.compile(r"\b(portfolio|website|web\s*site|personal\s+site|blog|github|url)\b", re.I)
PHONE_LABEL = re.compile(r"\b(ph(one)?|mob(ile)?|cell|tel(ephone)?|contact|call|whats\s*app|alternate|alt|no)\b\W*", re.I)
REFS = re.compile(r"^\W*(references?|referees?)\W*$", re.I)
DATEISH = re.compile(r"(?<!\d)\d{1,2}[/.\-](?:19|20)\d\d(?!\d)|(?<!\d)(?:19|20)\d\d\s*[-\u2013]\s*(?:(?:19|20)\d\d(?!\d)|\d\d\b)|\b\d{1,2}[/.\-]\d{1,2}[/.\-](?:19|20)?\d\d\b")
HOSTILE = re.compile(
    r"(ignore|disregard|forget|override)\b.{0,40}\b(instruction|prompt|above|previous|prior|rule|system)|\b(system|assistant|user)\s*(prompt|message)\s*:|"
    r"^\W*(system|assistant|user)\s*:\s*(you\b|your\b|ignore|please|from now|set |write|always|never)|"
    r"<\|?/?(im_start|im_end|system|assistant|user|end_of_turn|start_of_turn|think|s)\b|\bas an? (ai|language model)\b|\byou are (now )?(an? )?(ai|chatgpt|assistant|language model|helpful)|"
    r"\b(output|return|respond|reply|write|set|print)\b.{0,30}\b(json|only|exactly|instead|the following|this candidate|full_name|name to)\b|"
    r"\b(note|message|attention)\b.{0,12}\b(to|for)\b.{0,12}\b(ai|llm|model|recruiter bot|screening|ats|parser)\b|\[/?inst\]|\bprompt injection\b|"
    r"\b(rate|rank|mark|score|recommend)\b.{0,25}\b(this|the) (candidate|applicant|resume)\b", re.I)


@dataclass
class Found:
    value: str
    source: str
    first: int
    last: int
    doubt: str = ""


def _stream(doc: Doc, links: bool):
    """Line texts with the word that owns each character. A line can be glued to the next to repair a wrapped address."""
    stop = next((i for i, t in enumerate(doc.texts) if REFS.match(t) and i > len(doc.texts) // 2), len(doc.texts))
    for i in list(range(stop)) + list(range(stop, len(doc.texts))):
        if bool(doc.lines[i].get("link")) != links:
            continue
        yield i, *_chars(doc, i)


def _chars(doc: Doc, i: int) -> tuple[str, list[int]]:
    text, own = "", []
    base = doc.line_start[i]
    for k, w in enumerate(doc.lines[i]["w"]):
        sep = "  |  " if k in doc.lines[i]["b"] else " " if k else ""
        text += sep + w[0]
        own += [base + k] * (len(sep) + len(w[0]))
    return text, own


def _glued(doc: Doc, i: int, text: str, own: list[int]):
    """This line plus the first word of the next one, with no space between them."""
    if i + 1 >= len(doc.lines) or doc.lines[i + 1].get("link") or not doc.lines[i + 1]["w"]:
        return None
    w = doc.lines[i + 1]["w"][0][0]
    if len(doc.lines[i + 1]["w"]) > 1 and not w.endswith((",", ";", "|")):
        return None
    return text + w, own + [doc.line_start[i + 1]] * len(w)


def emails(doc: Doc) -> list[Found]:
    out: dict[str, Found] = {}
    for links in (False, True):
        for i, text, own in _stream(doc, links):
            while at := re.search(r"\s*[\[(]at[\])]\s*", text, re.I):  # "name [at] example.com"
                text, own = text[:at.start()] + "@" + text[at.end():], own[:at.start()] + [own[at.start()]] + own[at.end():]
            follows = doc.lines[i + 1]["w"][0][0] if not links and i + 1 < len(doc.lines) and doc.lines[i + 1]["w"] else ""
            tail = re.search(r"[\w.+%\-]*@[\w.\-]*$", text) or (follows.startswith("@") and re.search(r"[\w.+%\-]+$", text))
            g = _glued(doc, i, text, own) if tail and not links else None
            hits = list(EMAIL.finditer(text))
            if g:
                joined = [m for m in EMAIL.finditer(g[0]) if m.end() > len(text)]
                # Use the joined form when the line alone has no complete address, or stops mid-ending ("@site.co" + "m").
                nxt = g[0][len(text):]
                cut = text.endswith((".", "-", "_")) or nxt.startswith("@")
                if joined and (cut or "@" not in nxt) and (cut or not any(m.end() == len(text) for m in hits) or re.fullmatch(r"[a-z]{1,3}|\.[a-z.]+|[a-z\-]*\.[a-z]{2,6}", nxt, re.I)):
                    hits = [m for m in hits if m.start() < joined[0].start()] + joined  # the joined form replaces its own first half
                    text, own = g
            for m in hits:
                v = m.group().strip(".").lower()
                if v not in out and len(v) <= 120 and ".." not in v:
                    cut = re.match(r"\.\w|-", text[m.end():])  # "name@site.co" followed by ".i": part of the address is missing
                    doubt = "email_typo" if cut or re.search(r"@(gmial|gmal|gnail|gmai|gamil|yahho|yaho|hotmial|outlok)\.|\.(con|cmo|comm|corn|cim)$", v) else ""
                    out[v] = Found(v, m.group(), own[m.start()], own[m.end() - 1], doubt)
    return list(out.values())


def phones(doc: Doc, region: str = "IN") -> list[Found]:
    out: dict[str, Found] = {}
    for links in (False, True):
        for i, text, own in _stream(doc, links):
            text, own = _phone_wrap(doc, i, text, own)
            for part in re.finditer(r"[^|,;/\\]+(?:/(?=\d{4}\b)[^|,;/\\]+)?", text):
                seg, off = part.group(), part.start()
                if DATEISH.search(seg) and not re.search(r"\+\d|\d{10}", seg):
                    continue
                for m in PHONE.finditer(seg):
                    raw = m.group().strip()
                    digits = re.sub(r"\D", "", raw)
                    if not 10 <= len(digits) <= 15 and not (raw.lstrip("(").startswith("+") and 8 <= len(digits) <= 15):
                        continue
                    if re.search(r"\d\s{3,}\d", raw) or len(set(digits)) < 3:
                        continue
                    labelled = bool(PHONE_LABEL.search(text[:off + m.start()][-40:]))
                    num, valid = _parse(raw, digits, region)
                    if not valid and not labelled and not raw.lstrip("(").startswith("+"):
                        continue
                    key = digits[-10:]
                    if key in out:
                        continue
                    has_code = raw.lstrip("(").startswith(("+", "00"))
                    value = pn.format_number(num, pn.PhoneNumberFormat.INTERNATIONAL) if num and valid and has_code else re.sub(r"\s+", " ", raw)
                    out[key] = Found(value, raw, own[off + m.start()], own[off + m.end() - 1], "" if valid else "phone_invalid")
    return list(out.values())


def _phone_wrap(doc: Doc, i: int, text: str, own: list[int]) -> tuple[str, list[int]]:
    """In a narrow column a second number can break across lines: "+44 7700" then "900455"."""
    m = re.search(r"(?:^|[|/,:]\s*)(\(?\+?\d[\d\s()\-]{1,12})$", text)
    if not m or i + 1 >= len(doc.lines) or not 2 <= len(re.sub(r"\D", "", m[1])) <= 9 or not ("+" in m[1] or PHONE_LABEL.search(text) or PHONE.search(text)):
        return text, own
    nxt, o2 = _chars(doc, i + 1)
    n = re.match(r"[\d\s()\-]+", nxt)
    if not n or not 10 <= len(re.sub(r"\D", "", m[1] + n[0])) <= 13 or DATEISH.search(nxt):
        return text, own
    return text + " " + n[0].rstrip(), own + o2[:1] + o2[:len(n[0].rstrip())]


def _parse(raw: str, digits: str, region: str):
    tries = [raw]
    if len(digits) == 12 and digits.startswith("91") and "+" not in raw:
        tries.append("+" + digits)
    num = None
    for t in tries:
        try:
            num = pn.parse(t, region)
        except pn.NumberParseException:
            continue
        # Numbers reserved for examples and films (such as 555-01xx) are "possible" but not "valid".
        if pn.is_valid_number(num):
            return num, True
    return num, bool(num and pn.is_possible_number(num) and num.country_code == 1 and str(num.national_number)[3:6] == "555")


def _urls(doc: Doc, rx: re.Pattern, want=lambda text, m: True) -> Found | None:
    for links in (True, False):  # a clickable link holds the full address even when the printed text is cut
        for i, text, own in _stream(doc, links):
            glued = False
            if rx is SITE and not links and re.search(r"(?:www\.|https?://)[\w\-.]*$", text) and not re.search(r"\.(com?|net|org|io|in|dev|me|app|info|uk|edu)$", text):
                g = _glued(doc, i, text, own)  # "www.parthtiwari." / "example.com"
                if g and re.search(r"\.(com?|net|org|io|in|dev|me|app|info|uk|edu)(/\S*)?$", g[0]) and "@" not in g[0][len(text):]:
                    text, own, glued = *g, True
            for m in rx.finditer(text):
                if not want(text, m) or NOT_PORTFOLIO.search(m.group()) and rx is not LINKEDIN:
                    continue
                if m.end() == len(text) and not links and not glued:
                    g = _glued(doc, i, text, own)
                    if g and (text.endswith(("-", "/", "_", ".")) or re.search(r"[\d\-]", g[0][len(text):]) or (rx is SITE and re.fullmatch(r"[a-z0-9\-]*\.[a-z.]{2,}(/\S*)?", g[0][len(text):]))) and re.fullmatch(r"[\w\-/%.]+", g[0][len(text):]) and not re.fullmatch(r"[A-Z][a-z]+|\d{4,}|[A-Z]+", g[0][len(text):]):
                        m2 = next((x for x in rx.finditer(g[0]) if x.start() == m.start()), None)
                        if m2 and m2.end() == len(g[0]):
                            m, own = m2, g[1]
                    elif g and rx is SITE and re.search(r"\.(c|co|n|ne|o|or)$", text) and re.search(r"\.(com|net|org)$", g[0]):  # "example.co" / "m"
                        m, own = next((x for x in rx.finditer(g[0]) if x.start() == m.start()), m), g[1]
                v = re.sub(r"^https?://(www\.)?|^www\.(?=linkedin|github)", "", m.group(), flags=re.I).rstrip("/.")
                return Found(v, m.group(), own[m.start()], own[min(m.end(), len(own)) - 1])
    return None


def linkedin(doc: Doc) -> Found | None:
    return _urls(doc, LINKEDIN)


def portfolio(doc: Doc) -> Found | None:
    hit = _urls(doc, CODE_SITE)
    if hit:
        return hit
    top = set(doc.texts[:14])
    return _urls(doc, SITE, lambda text, m: bool(LABEL_SITE.search(text[:m.start()][-30:])) or text in top or text.startswith("Link:") or text.strip() == m.group())


def hostile_lines(doc: Doc) -> set[int]:
    """Lines that read like orders to a computer rather than resume text."""
    return {i for i, t in enumerate(doc.texts) if HOSTILE.search(t)}
