"""Finds where each resume starts inside one PDF that holds many. The user can always correct the result."""
from __future__ import annotations

import re

from . import rules
from .doc import Doc

_CONTINUES = re.compile(r"\bpage\s+([2-9]|[1-9]\d)\b(\s*(of|/)\s*\d+)?|\b([2-9]|[1-9]\d)\s*(of|/)\s*\d+\s*$|\(?cont(inue)?d\.?\)?", re.I)
_TITLE = re.compile(r"^\W*(resume|curriculum\s+vitae|cv|bio-?\s?data)\W*$", re.I)
_NAME = re.compile(r"^[^\W\d_][\w.'\u2019\-]*(\s+[^\W\d_][\w.'\u2019\-]*){1,4}$")


def _page_facts(lines: list[dict]) -> dict:
    d = Doc(lines)
    top = [i for i, ln in enumerate(d.lines) if ln["w"] and min(w[2] for w in ln["w"]) < 0.30 and not ln.get("link")]
    mails, nums = rules.emails(d), rules.phones(d)
    in_top = lambda f: d.word_line[f.first] in top  # noqa: E731
    first = [d.texts[i] for i in top[:8]]
    names = [t for t in first if _NAME.match(t) and len(t) < 50 and not re.search(r"\b(experience|education|skills|summary|profile|objective|history|details|management|engineer|india)\b", t, re.I)]
    return {
        "words": len(d.words), "emails": {m.value for m in mails}, "phones": {re.sub(r"\D", "", n.value)[-10:] for n in nums},
        "contact_top": any(in_top(m) for m in mails) or any(in_top(n) for n in nums), "contact": bool(mails or nums),
        "title": any(_TITLE.match(t) for t in first[:3]), "name": bool(names),
        "continues": any(_CONTINUES.search(t) for t in first[:2] + d.texts[-2:]),
    }


def starts(pages: list[list[dict]]) -> tuple[list[int], list[int]]:
    """Return (page numbers where a resume starts, the ones among them worth a second look)."""
    facts = [_page_facts(p) for p in pages]
    out, unsure = [0], []
    seen_mail, seen_phone = set(facts[0]["emails"]), set(facts[0]["phones"])
    for i, f in enumerate(facts[1:], 1):
        same = bool(f["emails"] & seen_mail or f["phones"] & seen_phone)
        new = bool((f["emails"] or f["phones"]) and not same)
        score = 2 * f["title"] + 2 * (new and f["contact_top"]) + (new and not f["contact_top"]) + f["name"] + (f["contact_top"] and not same) - 3 * same - 2 * f["continues"]
        if f["words"] < 5 and not f["contact"]:
            score = -9
        if score >= 3:
            out.append(i)
            seen_mail, seen_phone = set(f["emails"]), set(f["phones"])
            if score == 3:
                unsure.append(i)
        else:
            if score == 2:
                unsure.append(i)
            seen_mail |= f["emails"]
            seen_phone |= f["phones"]
    return out, unsure


def groups(start_pages: list[int], n: int) -> list[tuple[int, int]]:
    """Start pages -> (first, last) page of each resume."""
    s = sorted({0, *(x for x in start_pages if 0 <= x < n)})
    return [(a, b - 1) for a, b in zip(s, [*s[1:], n])]
