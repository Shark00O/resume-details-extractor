"""Copies only what belongs in public into a clean folder, then searches it for anything private.

Usage: make_public.py OUT [--also FOLDER_OR_FILE ...]     --also: search these too, such as the finished program and installer
Exit code 1 if anything private is found.
"""
from __future__ import annotations

import getpass
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = ["README.md", "LICENSE", "USER_GUIDE.md", "THREAT_MODEL.md", "AUDIT.md", ".gitignore", "pytest.ini", "src", "tests", "tools", "assets", "requirements", "packaging/app.spec", "packaging/installer.iss", "packaging/licences",
           "packaging/clean_pc", "docs/ACCURACY.md", "docs/ARCHITECTURE.md", "docs/DEVELOPING.md", "docs/KNOWN_LIMITATIONS.md", "docs/LICENCES.md", "docs/MODEL_REPORT.md", "docs/screens"]
KINDS = {".py", ".md", ".txt", ".in", ".ini", ".iss", ".spec", ".wsb", ".ps1", ".png", ".ico", ".onnx", ""}
NEVER = re.compile(r"(^|[\\/])(\.env|\.venv|\.git|\.devpy|\.inno|models|fake_data|results|__pycache__|key\.bin|.*\.(db|log|xlsx|docx|zip|pfx|pem|gguf))($|[\\/])", re.I)


def private_words() -> dict[str, str]:
    """Collected from this PC when the script runs, so that none of them has to be written down here."""
    user, home = getpass.getuser(), Path.home()
    out = {"Windows user name": user, "home folder": str(home), "home folder (/)": home.as_posix(), "PC name": socket.gethostname(), "project folder": str(ROOT), "project folder (/)": ROOT.as_posix()}
    out |= {f"part of user name {i}": w for i, w in enumerate(user.split()) if len(w) > 3}
    if "~" in os.environ.get("TEMP", ""):
        out["short user folder"] = next(p for p in Path(os.environ["TEMP"]).parts if "~" in p)
    for k in ("user.name", "user.email"):
        if v := subprocess.run(["git", "config", "--global", k], capture_output=True, text=True).stdout.strip():
            out["git " + k] = v
    ps = "(Get-CimInstance Win32_Processor).Name; (Get-CimInstance Win32_VideoController).Name; (Get-CimInstance Win32_BIOS).SerialNumber; (Get-CimInstance Win32_ComputerSystem).Model; (Get-CimInstance Win32_NetworkAdapterConfiguration | ? MACAddress).MACAddress"
    for i, v in enumerate(subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.splitlines()):
        if len(v.strip()) > 5:
            out[f"hardware {i}"] = v.strip()
    extra = os.environ.get("PRIVATE_WORDS", "")  # more words to look for, separated by ;
    return out | {f"extra {i}": w for i, w in enumerate(extra.split(";")) if w}


GENERAL = {"private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY", "access token": rb"\b(gh[opsu]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|sk-[A-Za-z0-9_\-]{24,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{35}|hf_[A-Za-z0-9]{30,}|xox[baprs]-[0-9A-Za-z\-]{10,})",
           "personal folder": rb"(?i)[a-z]:[\\/]+users[\\/]+(?!public|default|runneradmin|administrator|qt[\\/])[a-z0-9~][^\\/\"'<>\r\n]{1,40}[\\/]"}


def search(files: list[Path], words: dict[str, str], names: bool = True) -> list[str]:
    pats = {k: re.compile(b"|".join(re.escape(v.encode(e)) for e in ("utf-8", "utf-16-le")), re.I) for k, v in words.items()} | {k: re.compile(v) for k, v in GENERAL.items()}
    bad = []
    for f in files:
        raw = f.read_bytes()
        bad += [f"{f.name}: {k}" for k, p in pats.items() if p.search(raw) or (names and k in words and words[k].lower() in f.name.lower())]
    return bad


def inside_program(exe: Path) -> list[tuple[str, str]]:
    """The Python code packed into the program, with the file names recorded in it."""
    from PyInstaller.archive.readers import CArchiveReader
    arc = CArchiveReader(str(exe))
    z = arc.open_embedded_archive("PYZ.pyz")
    out = []

    def walk(name, c):
        out.append((name, c.co_filename))
        for x in c.co_consts:
            if hasattr(x, "co_consts"):
                walk(name, x)
            elif isinstance(x, str):
                out.append((name, x))
    for n in z.toc:
        try:
            c = z.extract(n)
        except Exception:
            continue
        if hasattr(c, "co_consts"):
            walk(n, c)
    return out


def main() -> int:
    out = Path(sys.argv[1]).resolve()
    also = [Path(x) for x in (sys.argv[sys.argv.index("--also") + 1:] if "--also" in sys.argv else [])]
    if out.exists():
        shutil.rmtree(out)
    n = 0
    for a in ALLOWED:
        for p in ([ROOT / a] if (ROOT / a).is_file() else (ROOT / a).rglob("*")):
            rel = p.relative_to(ROOT)
            if p.is_file() and not NEVER.search(str(rel)) and (p.suffix.lower() in KINDS):
                (out / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, out / rel)  # contents only: no owner, permissions or dates
                n += 1
    files = [p for p in out.rglob("*") if p.is_file()]
    words = private_words()
    bait = out / "bait.txt"  # the search first has to find something planted
    bait.write_text(f"x {words['Windows user name'].upper()} y", encoding="utf-16-le")
    if not search([bait], words):
        sys.exit("the search missed the planted text")
    bait.unlink()
    bad = search(files, words) + [f"should not be here: {p.relative_to(out)}" for p in out.rglob("*") if NEVER.search(str(p.relative_to(out)))]
    print(f"{n} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB copied; searched for {len(words)} private facts about this PC and {len(GENERAL)} kinds of keys and folders")
    print(*(bad or ["PUBLIC FOLDER CLEAN"]), sep="\n")
    for x in also:
        fs = [p for p in x.rglob("*") if p.is_file()] if x.is_dir() else [x]
        b = search(fs, words)
        low = {k: v.lower() for k, v in words.items()}
        for exe in [p for p in fs if p.suffix == ".exe" and "Setup" not in p.name]:
            b += sorted({f"{exe.name} > {m}: {k}" for m, t in inside_program(exe) for k, v in low.items() if v in t.lower()})
        print(f"{x.name}: {len(fs)} files,", "CLEAN" if not b else b[:20])
        bad += b
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
