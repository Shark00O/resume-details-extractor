"""Turns loose words on a page into lines in the order a person would read them.

Handles side-by-side columns (read one after the other) and tables (rows stay together).
A word is (text, x0, y0, x1, y1, confidence). Units do not matter; everything is relative to text height.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median

HEADING = re.compile(
    r"^\W*(work\s+|professional\s+|career\s+|key\s+|technical\s+|core\s+|academic\s+|educational\s+|personal\s+|additional\s+|employment\s+|relevant\s+|it\s+)?"
    r"(experience|employment|history|education|qualifications?|background|skills?|competenc(y|ies)|expertise|certifications?|certificates?|languages?(\s+known)?|"
    r"profile|summary|objective|about(\s+me)?|contact(\s+(info|information|details|me))?|details|information|projects?|achievements?|awards?|interests?|hobbies|references?|"
    r"strengths?|training|internships?|publications?|declaration|tools|courses?|licen[sc]es?)"
    r"(\s*(&|and|,)\s*[a-z]+){0,2}\W*$", re.I)
MAX_WORDS = 20000


@dataclass
class Seg:
    words: list
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def h(self) -> float:
        return self.y1 - self.y0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def text(self) -> str:
        return " ".join(w[0] for w in self.words)


def _segments(words: list) -> list[Seg]:
    segs: list[Seg] = []
    for w in sorted(words[:MAX_WORDS], key=lambda w: w[1]):
        _, x0, y0, x1, y1, _ = w
        h = max(y1 - y0, 0.1)
        best, best_gap = None, 1e9
        for s in segs:
            gap = x0 - s.x1
            hh = min(h, s.h)
            if -0.6 * hh <= gap <= 1.0 * max(h, s.h) and min(y1, s.y1) - max(y0, s.y0) > 0.55 * hh and max(h, s.h) < 2.2 * hh and gap < best_gap:
                best, best_gap = s, gap
        if best is None:
            segs.append(Seg([w], x0, y0, x1, y1))
        else:
            best.words.append(w)
            best.x1, best.y0, best.y1 = max(best.x1, x1), min(best.y0, y0), max(best.y1, y1)
    for s in segs:
        s.words = _join_spaced_letters(s.words)
    return segs


def _join_spaced_letters(ws: list) -> list:
    """'J O H N  D O E' becomes 'JOHN DOE'."""
    if len(ws) < 4 or sum(len(w[0]) == 1 and w[0].isalpha() for w in ws) < 0.75 * len(ws):
        return ws
    gaps = [b[1] - a[3] for a, b in zip(ws, ws[1:])]
    g = median(gaps)
    out = [ws[0]]
    for gap, w in zip(gaps, ws[1:]):
        if gap <= max(1.6 * g, g + 0.05 * (w[4] - w[2])):
            a = out[-1]
            out[-1] = (a[0] + w[0], a[1], min(a[2], w[2]), w[3], max(a[4], w[4]), min(a[5], w[5]))
        else:
            out.append(w)
    return out


def _rows(segs: list[Seg]) -> list[list[Seg]]:
    rows: list[list[Seg]] = []
    for s in sorted(segs, key=lambda s: s.cy):
        if rows:
            r = rows[-1]
            cy = sum(x.cy for x in r) / len(r)
            if abs(s.cy - cy) < 0.45 * min(s.h, max(x.h for x in r)) and not any(min(s.x1, x.x1) - max(s.x0, x.x0) > 0.3 * s.h for x in r):
                r.append(s)
                continue
        rows.append([s])
    return [sorted(r, key=lambda s: s.x0) for r in rows]


def _is_heading(s: Seg) -> bool:
    return len(s.words) <= 6 and bool(HEADING.match(s.text))


def _is_columns(left: list[Seg], right: list[Seg]) -> bool:
    if len(left) < 2 or len(right) < 2:
        return False
    if any(_is_heading(s) for s in right) and (len(right) >= 3 or any(_is_heading(s) for s in left)):
        return True

    def loose(a: list[Seg], b: list[Seg]) -> float:
        return sum(not any(abs(s.cy - t.cy) < 0.35 * max(s.h, t.h) for t in b) for s in a) / len(a)
    return len(right) >= 4 and len(left) >= 4 and loose(right, left) > 0.35 and loose(left, right) > 0.3


def _best_gutter(segs: list[Seg], h: float):
    starts: dict[int, list[float]] = {}
    for s in segs:
        starts.setdefault(round(s.x0 / (0.5 * h)), []).append(s.x0)
    best, score = None, 0
    for xs in starts.values():
        if len(xs) < 2:
            continue
        gx = min(xs) - 0.25 * h
        cross = sorted((s for s in segs if s.x0 < gx < s.x1), key=lambda s: s.y0)
        edges = [(-1e9, -1e9)] + [(s.y0, s.y1) for s in cross] + [(1e9, 1e9)]
        for (_, top), (bottom, _) in zip(edges, edges[1:]):
            inside = [s for s in segs if top - 0.3 * h <= s.y0 and s.y1 <= bottom + 0.3 * h and not s.x0 < gx < s.x1]
            left, right = [s for s in inside if s.x1 <= gx], [s for s in inside if s.x0 >= gx]
            if not left or not right or min(s.x0 for s in right) - max(s.x1 for s in left) < 0.7 * h:
                continue
            n = min(len(left), len(right)) + 0.01 * len(inside)
            if n > score and _is_columns(left, right):
                best, score = (top, bottom, left, right), n
    return best


def _region(segs: list[Seg], h: float, vrules: list, hrules: list, depth: int = 0) -> list[list]:
    if len(segs) > 3 and depth < 6:
        cut = _best_gutter(segs, h)
        if cut:
            top, bottom, left, right = cut
            used = {id(s) for s in left} | {id(s) for s in right}
            rest = [s for s in segs if id(s) not in used]
            mid = (min(s.y0 for s in left + right) + max(s.y1 for s in left + right)) / 2
            out = []
            for part in ([s for s in rest if s.cy < mid], left, right, [s for s in rest if s.cy >= mid]):
                out += _region(part, h, vrules, hrules, depth + 1) if part else []
            return out
    return _table_rows(_rows(segs), vrules, hrules)


def _table_rows(rows: list[list[Seg]], vrules: list, hrules: list) -> list[list]:
    """Join the wrapped lines of a ruled table cell, then return each row as a list of cells (lists of words)."""
    out: list[list[list]] = []
    prev: list[Seg] | None = None
    rows = _join_side_notes(rows)
    for r in rows:
        if prev and out and _same_table_row(prev, r, vrules, hrules):
            for s in r:
                k = max(range(len(prev)), key=lambda i: min(s.x1, prev[i].x1) - max(s.x0, prev[i].x0) - 0.01 * abs(s.x0 - prev[i].x0))
                out[-1][k] += s.words
                p = prev[k]
                prev[k] = Seg(p.words, min(p.x0, s.x0), p.y0, max(p.x1, s.x1), s.y1)
            continue
        out.append([list(s.words) for s in r])
        prev = [Seg(s.words, s.x0, s.y0, s.x1, s.y1) for s in r]
    return out


def _join_side_notes(rows: list[list[Seg]]) -> list[list[Seg]]:
    """A date on the right that wraps onto a second line belongs to one row, whichever line the title on the left sits on."""
    out: list[list[Seg]] = []
    i = 0
    while i < len(rows):
        r = rows[i]
        n = rows[i + 1] if i + 1 < len(rows) else None
        if n and _hangs(r, n):       # the extra line is above
            last = n[-1]
            out.append([*n[:-1], Seg(r[0].words + last.words, min(r[0].x0, last.x0), r[0].y0, max(r[0].x1, last.x1), last.y1)])
            i += 2
        elif n and _hangs(n, r):     # the extra line is below
            last = r[-1]
            out.append([*r[:-1], Seg(last.words + n[0].words, min(n[0].x0, last.x0), last.y0, max(n[0].x1, last.x1), n[0].y1)])
            i += 2
        else:
            out.append(r)
            i += 1
    return out


def _hangs(one: list[Seg], row: list[Seg]) -> bool:
    if len(one) != 1 or len(row) != 2:
        return False
    s, first, last = one[0], row[0], row[-1]
    gap = max(s.y0, last.y0) - min(s.y1, last.y1)
    return s.x0 > first.x1 and min(s.x1, last.x1) - max(s.x0, last.x0) > 0.5 * min(s.x1 - s.x0, last.x1 - last.x0) and gap < 0.35 * s.h and abs(s.h - last.h) < 0.3 * s.h


def _same_table_row(a: list[Seg], b: list[Seg], vrules: list, hrules: list) -> bool:
    if len(a) < 2:
        return False
    top, bottom = min(s.y0 for s in a), max(s.cy for s in b)
    split = any(vx > a[0].x1 - 2 and vx < a[-1].x0 + 2 and vy0 <= top + 3 and vy1 >= bottom for vx, vy0, vy1 in vrules)
    if not split:
        return False
    ya, yb = max(s.cy for s in a), min(s.cy for s in b)
    x = a[0].x0
    return not any(ya < hy < yb and hx0 <= x + 5 and hx1 >= x for hy, hx0, hx1 in hrules)


def read_order(words: list, vrules: list = (), hrules: list = ()) -> list[tuple[list, list[int]]]:
    """Return lines as (words, indexes where a visible gap or cell border comes before that word)."""
    if not words:
        return []
    segs = _segments(words)
    h = median(s.h for s in segs)
    lines = []
    for cells in _region(segs, h, list(vrules), list(hrules)):
        ws, breaks, last = [], [], None
        for cell in cells:
            if last is not None and cell and (cell[0][1] - last[3] > 1.6 * h or cell[0][1] < last[3]):
                breaks.append(len(ws))
            ws += cell
            last = cell[-1]
        if ws:
            lines.append((ws, breaks))
    return lines
