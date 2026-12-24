"""A resume as the engine sees it: ordered lines whose words know their place on the page."""
from __future__ import annotations

import re
from dataclasses import dataclass

_ADDRESS = re.compile(r"@|https?:|www\.|linkedin\.|github\.", re.I)
_DOMAIN = re.compile(r"(?<![A-Za-z.])[a-z0-9\-]{3,}\.(com|org|net|in|io|co|edu|gov|me|dev|app)\b")  # "site.com", but not "B.Com" or "B.Sc.in"
_UNIT = re.compile(r"[^\W_]+[+#]*")


@dataclass(frozen=True)
class Hit:
    """Where a value was found: first and last word (inclusive) and the exact text between them."""
    first: int
    last: int
    text: str
    line: int


class Doc:
    def __init__(self, lines: list[dict]):
        """Each line: {"p": page, "w": [[text, x0, y0, x1, y1, conf], ...], "b": [break indexes], "link": bool}."""
        self.lines = lines
        self.words: list[list] = []
        self.word_line: list[int] = []
        self.line_start: list[int] = []
        flat: list[str] = []
        self._map: list[tuple[int, int]] = []  # position in the squashed text -> (word, character in word)
        self._starts: set[int] = set()
        self._ends: set[int] = set()
        n = 0
        for li, ln in enumerate(lines):
            self.line_start.append(len(self.words))
            for w in ln["w"]:
                wi = len(self.words)
                self.words.append(w)
                self.word_line.append(li)
                for m in _UNIT.finditer(w[0]):
                    self._starts.add(n)
                    for k, ch in enumerate(m.group()):
                        f = ch.casefold()
                        for _ in f:
                            self._map.append((wi, m.start() + k))
                        flat.append(f)
                        n += len(f)
                    self._ends.add(n)
        self._flat = "".join(flat)
        self._address = self._address_words()
        self.texts = [self.line_text(i) for i in range(len(lines))]

    def _address_words(self) -> set[int]:
        """Words that belong to an email or web address, including the rest of an address that wrapped onto the next line."""
        out, tail = set(), False
        for li, ln in enumerate(self.lines):
            base = self.line_start[li]
            for k, w in enumerate(ln["w"]):
                if ln.get("link") or _ADDRESS.search(w[0]) or _DOMAIN.search(w[0]) or (tail and k == 0 and len(ln["w"]) == 1 and w[0] == w[0].lower()):
                    out.add(base + k)
            last = base + len(ln["w"]) - 1
            nxt = self.lines[li + 1]["w"][0][0] if li + 1 < len(self.lines) and self.lines[li + 1]["w"] else ""
            if nxt.startswith("@"):  # "nandini.subramanian41" / "@example.com"
                out.add(last)
            tail = last in out and ln["w"][-1][0] == ln["w"][-1][0].lower()
        return out

    def in_address(self, h: Hit) -> bool:
        return any(i in self._address for i in range(h.first, h.last + 1))

    def line_text(self, i: int) -> str:
        ln, out = self.lines[i], []
        for k, w in enumerate(ln["w"]):
            out.append((" | " if k in ln["b"] else " " if k else "") + w[0])
        return "".join(out)

    def find(self, value: str, limit: int = 50) -> list[Hit]:
        """Every place where the value's letters and digits appear, ignoring case, spacing, punctuation and line breaks."""
        key = "".join(m.group() for m in _UNIT.finditer(value)).casefold()
        out: list[Hit] = []
        if not key:
            return out
        at = self._flat.find(key)
        while at >= 0 and len(out) < limit:
            end = at + len(key)
            if at in self._starts and end in self._ends:
                (w0, c0), (w1, c1) = self._map[at], self._map[end - 1]
                out.append(Hit(w0, w1, self._slice(w0, c0, w1, c1 + 1, value), self.word_line[w0]))
            at = self._flat.find(key, at + 1)
        return out

    def _slice(self, w0: int, c0: int, w1: int, c1: int, value: str) -> str:
        value = value.strip()
        first, last = self.words[w0][0], self.words[w1][0]
        while c0 > 0 and value and first[c0 - 1] == value[0] and not value[0].isalnum():
            c0 -= 1
            break
        if c0 == 1 and first[0] == ".":  # .NET
            c0 = 0
        tail = value[-1] if value else ""
        while c1 < len(last) and tail and not tail.isalnum() and last[c1] == tail:
            c1 += 1
            break
        if w0 == w1:
            return first[c0:c1]
        return " ".join([first[c0:], *(self.words[i][0] for i in range(w0 + 1, w1)), last[:c1]])

    def boxes(self, first: int, last: int) -> list[tuple[int, float, float, float, float]]:
        """Highlight rectangles, one per line: (page, x0, y0, x1, y1) as shares of the page."""
        out: list[list] = []
        for i in range(first, min(last, len(self.words) - 1) + 1):
            _, x0, y0, x1, y1, _ = self.words[i]
            p = self.lines[self.word_line[i]]["p"]
            if out and out[-1][0] == p and abs(out[-1][2] - y0) < 0.6 * (y1 - y0) and x0 >= out[-1][3] - 0.01:
                o = out[-1]
                o[2], o[3], o[4] = min(o[2], y0), max(o[3], x1), max(o[4], y1)
            else:
                out.append([p, x0, y0, x1, y1])
        return [tuple(o) for o in out]

    def confidence(self, first: int, last: int) -> float:
        return min((self.words[i][5] for i in range(first, last + 1)), default=1.0)
