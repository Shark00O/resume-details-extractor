"""Reads the dates people write in resumes and adds up experience. No guessing: unclear dates give None."""
from __future__ import annotations

import re

_MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_NOW = re.compile(r"^\W*(present|current(ly)?|till\s*(date|now|today)|to\s*date|till|until\s*now|now|ongoing|on\s*going|today|continuing|working|date|in\s*progress|pursuing)\W*(working)?\W*$", re.I)


def is_now(s: str | None) -> bool:
    return bool(s and _NOW.match(s.strip()))


def parse(s: str | None) -> tuple[int, int | None] | None:
    """(year, month) or (year, None)."""
    if not s:
        return None
    t = s.strip().lower().replace("\u2019", "'").replace("`", "'").replace("\u2018", "'")
    t = re.sub(r"(?<=\d)o(?=\d)|(?<=\d)o\b|\bo(?=\d)", "0", t)  # a scan can turn 2023 into 2o23
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(?:\d{1,2}(?:st|nd|rd|th)?\s*,?\s+)?[\s,.'\-/]*((?:19|20)\d\d|\d\d)\b", t)
    if m:
        y = int(m[2])
        return _ok(y if y > 99 else (2000 + y if y < 70 else 1900 + y), _MON[m[1]])
    m = re.search(r"\b((?:19|20)\d\d)[\-/.](0?[1-9]|1[0-2])\b(?![\-/.]?\d{3})", t)
    if m:
        return _ok(int(m[1]), int(m[2]))
    m = re.search(r"\b(?:\d{1,2}[\-/.])?(0?[1-9]|1[0-2])[\-/.]((?:19|20)\d\d)\b", t)
    if m:
        return _ok(int(m[2]), int(m[1]))
    m = re.search(r"\b(0?[1-9]|1[0-2])[/'](\d\d)\b", t)
    if m:
        return _ok(2000 + int(m[2]), int(m[1]))
    m = re.search(r"\b((?:19|20)\d\d)\b", t)
    return _ok(int(m[1]), None) if m else None


def _ok(y: int, m: int | None):
    return (y, m) if 1950 <= y <= 2100 else None


def split_range(s: str) -> tuple[str, str] | None:
    """'Jan 2020 - Present' -> its two halves."""
    m = re.match(r"^\W*(.+?)\s*(?:\u2013|\u2014|\bto\b|\btill\b(?!\s*(?:date|now|today))|\s-\s|-(?=\s*[A-Za-z(])|(?<=\d{4})\s*-\s*(?=\d))\s*(.+?)\W*$", s.strip(), re.I)
    if m and (parse(m[1]) and (parse(m[2]) or is_now(m[2]))):
        return m[1].strip(), m[2].strip()
    return None


def month_span(start: str | None, end: str | None, as_of: tuple[int, int]) -> tuple[int, int, bool] | None:
    """First and last month as absolute numbers (inclusive), and whether only years were given."""
    a = parse(start)
    now = is_now(end)
    b = as_of if now else parse(end)
    if not a or not b:
        return None
    rough = a[1] is None or b[1] is None
    first = a[0] * 12 + (a[1] or 1) - 1
    if now or b[1] is not None:
        last = b[0] * 12 + b[1] - 1
    else:  # "2015 - 2018" counts as three years
        last = b[0] * 12 - 1 if b[0] > a[0] else b[0] * 12 + 11
    limit = as_of[0] * 12 + as_of[1] - 1
    if first > last or last > limit + 1:
        return None
    return first, min(last, limit), rough


def total_months(spans: list[tuple[int, int, bool]]) -> int:
    """Overlapping jobs are counted once."""
    months: set[int] = set()
    for a, b, _ in spans:
        months.update(range(a, b + 1))
    return len(months)


def pretty(months: int | None) -> str:
    if not months:
        return ""
    y, m = divmod(months, 12)
    parts = ([f"{y} yr" + ("s" if y > 1 else "")] if y else []) + ([f"{m} mo" + ("s" if m > 1 else "")] if m else [])
    return " ".join(parts)
