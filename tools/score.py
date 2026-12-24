"""Scores extracted values against the known answers of the fake resumes."""
from __future__ import annotations

import re
import unicodedata


def norm(s) -> str:
    return re.sub(r"[^\w+#]+", "", unicodedata.normalize("NFKC", str(s or ""))).casefold()


def strict(s) -> str:
    """Only letter case, repeated spaces and typographic dashes/quotes are forgiven. Punctuation counts."""
    s = unicodedata.normalize("NFKC", str(s or "")).replace("\u2019", "'").replace("\u2013", "-")
    return " ".join(s.split()).casefold().strip(" .,")


def digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))[-10:]


def f1(got: list[str], want: list[str]) -> float:
    g, w = {strict(x) for x in got if x}, {strict(x) for x in want if x}
    if not g and not w:
        return 1.0
    return 2 * len(g & w) / (len(g) + len(w))


MAP = {"experience": "experience_months"}


def score(res, truth: dict) -> dict[str, tuple[bool, bool, float]]:
    """field -> (present in resume, value given, score 0..1)."""
    out = {}
    for k, v in res.fields.items():
        want = truth[MAP.get(k, k)]
        got = v.value
        if k in ("skills", "certifications", "languages"):
            s = f1(got.split("; ") if got else [], want)
        elif k in ("phone", "alt_phone"):
            s = float(digits(got) == digits(want))
        elif k == "experience":
            s = float((res.months or 0) == (want or 0) or bool(want and res.months and abs(res.months - want) <= 1))
        else:
            s = float(strict(got) == strict(want))
        out[k] = (bool(want), bool(got), s)
    for k, keys in (("jobs", ("title", "company", "start", "end")), ("education", ("qualification", "college", "year"))):
        got = ["|".join(strict(j[x].value) for x in keys) for j in getattr(res, k)]
        want = ["|".join(strict(j[x]) for x in keys) for j in truth[k]]
        out[k] = (bool(want), bool(got), f1(got, want))
    return out
