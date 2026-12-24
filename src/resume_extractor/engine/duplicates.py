"""Points out resumes that may belong to the same person. Nothing is merged or deleted."""
from __future__ import annotations

import re
from collections import defaultdict


def find(rows: dict[int, dict[str, str]]) -> dict[int, list[int]]:
    """rows: resume id -> field values. Returns resume id -> ids it may duplicate."""
    keys: dict[tuple, set[int]] = defaultdict(set)
    for rid, f in rows.items():
        if e := f.get("email", "").strip().casefold():
            keys["email", e].add(rid)
        for k in ("phone", "alt_phone"):
            if len(p := re.sub(r"\D", "", f.get(k, ""))[-10:]) == 10:
                keys["phone", p].add(rid)
        name = re.sub(r"[^\w]+", " ", f.get("full_name", "")).casefold().split()
        if len(name) > 1:
            who = " ".join(sorted(name))
            for k in ("current_company", "college", "linkedin"):
                if v := re.sub(r"\W+", "", f.get(k, "")).casefold():
                    keys["name", who, k, v].add(rid)
    out: dict[int, set[int]] = defaultdict(set)
    for ids in keys.values():
        if len(ids) > 1:
            for a in ids:
                out[a] |= ids - {a}
    return {k: sorted(v) for k, v in out.items()}
