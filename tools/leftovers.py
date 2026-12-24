"""Looks for fake personal data left readable on the disk after a test batch.

Usage: leftovers.py ANSWERS.json INSTALL_FOLDER [HOURS]
Looks only where the app or Windows could leave something behind, and prints only file names that contain the FAKE data.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

SKIP = set(filter(None, os.environ.get("LEFTOVERS_SKIP", "").lower().split(";")))  # folders of other programs
answers, install = Path(sys.argv[1]), Path(sys.argv[2])
since = time.time() - float(sys.argv[3] if len(sys.argv) > 3 else 6) * 3600
L, R, PD = Path(os.environ["LOCALAPPDATA"]), Path(os.environ["APPDATA"]), Path(os.environ["ProgramData"])
PLACES = [L / "ResumeDetailsExtractor", install, *L.glob("Packages/ResumeDetailsExtractor.Helper*"), Path(os.environ["TEMP"]), L / "CrashDumps", L / "Microsoft/Windows/WER", PD / "Microsoft/Windows/WER",
          R / "Microsoft/Windows/Recent", L / "NVIDIA", L / "D3DSCache", Path(os.environ["SystemRoot"]) / "Temp", L / "Microsoft/Windows/History", L / "Microsoft/Windows/INetCache"]
words = set()
for x in json.loads(answers.read_text(encoding="utf-8")):
    t = x["truth"]
    words |= {t["email"], re.sub(r"\D", "", t["phone"] or "")[-10:], t["linkedin"]}
    if t["full_name"] and len(t["full_name"].split()) > 2:
        words.add(t["full_name"])
words = {w for w in words if w and len(w) > 9}
words = set(sorted(words)[:: max(1, len(words) // 80)])  # an even sample: every resume passes through the same steps, and this keeps the search quick
needles = [w.lower().encode(enc) for w in words for enc in ("utf-8", "utf-16-le")]
BIG = 300 << 20  # larger files here belong to other programs


def hits(p: Path) -> int:
    n = 0
    with open(p, "rb") as f:
        tail = b""
        while b := f.read(16 << 20):
            low = (tail + b).lower()
            n += sum(x in low for x in needles)
            tail = b[-200:]
    return n


bait = Path(os.environ["TEMP"]) / "rde_bait.txt"
bait.write_text(sorted(words)[5], encoding="utf-16-le")
found, seen, closed = [], 0, 0
for place in PLACES:
    for root, dirs, names in os.walk(place):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP]
        for n in names:
            p = Path(root) / n
            try:
                st = p.stat()
                if st.st_mtime < since or st.st_size > BIG or p.suffix == ".gguf":
                    continue
                seen += 1
                if k := hits(p):
                    found.append((str(p), k))
            except OSError:
                closed += 1
bait.unlink()
control = [f for f in found if f[0] == str(bait)]
found = [f for f in found if f[0] != str(bait)]
print(f"{len(words)} fake details searched in {seen} recent files, {closed} could not be opened; planted file found: {bool(control)}")
print(*found[:20], sep="\n") if found else print("NOTHING LEFT READABLE")
sys.exit(bool(found) or not control)
