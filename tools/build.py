"""Builds everything that is delivered: program, licence folder, SBOM, installer and checksums.

Usage: build.py [--sign THUMBPRINT]
The thumbprint names a code-signing certificate already in the Windows certificate store. No password is ever asked for or typed here:
Windows itself asks for it, if the certificate has one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from resume_extractor import config  # noqa: E402

DIST, BUILD, OUT = ROOT / "dist" / "ResumeDetailsExtractor", ROOT / "build", ROOT / "release"
# Installed for development by the binding's own package, but left out of the program.
NOT_SHIPPED = {"jinja2", "markupsafe", "diskcache", "protobuf", "flatbuffers", "packaging", "typing-extensions", "pycparser"}
EXTRA = [("Python", sys.version.split()[0], "PSF-2.0"), ("Qt", "", "LGPL-3.0-only"), ("llama.cpp", "in llama-cpp-python", "MIT"), ("PDFium", "in pypdfium2", "BSD-3-Clause AND Apache-2.0"),
         ("Qwen3.5-4B (AI model, Q4_K_M)", config.MODEL_SHA256[:12], "Apache-2.0"), ("PP-OCRv6 text detection and recognition models", "small", "Apache-2.0")]


def run(*cmd) -> str:
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"FAILED: {' '.join(map(str, cmd))}\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return r.stdout


def runtime_packages() -> list[str]:
    names = re.findall(r"^([A-Za-z0-9_.\-]+)(?:==| @)", (ROOT / "requirements/runtime.txt").read_text(encoding="utf-8"), re.M)
    return [n for n in names if n.lower() not in NOT_SHIPPED]


def licence_of(m) -> str:
    known = {"llama_cpp_python": "MIT", "defusedxml": "PSF-2.0", "olefile": "BSD-2-Clause", "pyside6_essentials": "LGPL-3.0-only (used under this one)", "shiboken6": "LGPL-3.0-only (used under this one)"}
    return known.get(m["Name"].lower().replace("-", "_")) or m.get("License-Expression") or (m.get("License") or "").splitlines()[0][:60] or next((c.split("::")[-1].strip() for c in m.get_all("Classifier", []) if c.startswith("License")), "?")


def licences() -> list[tuple[str, str, str]]:
    out = BUILD / "licences"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    rows = []
    for n in runtime_packages():
        d = metadata.distribution(n)
        rows.append((d.metadata["Name"], d.version, licence_of(d.metadata)))
        for f in d.files or []:
            if re.search(r"(licen[sc]e|notice|copying)", "/".join(f.parts[1:]), re.I) and f.locate().is_file() and f.suffix not in (".py", ".pyc"):
                to = out / "packages" / d.metadata["Name"] / f.name
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(f.locate(), to if not to.exists() else to.with_name(f"{f.parent.name}-{f.name}"))
        if not (out / "packages" / d.metadata["Name"]).exists():
            sys.exit(f"no licence text found for {n}")
    for f in (ROOT / "packaging" / "licences").iterdir():
        shutil.copy(f, out / f.name)
    shutil.copy(ROOT / ".devpy" / "LICENSE.txt", out / "Python - PSF.txt")
    from PySide6 import __version__ as qt
    rows += [(a, qt if a == "Qt" else b, c) for a, b, c in EXTRA]
    text = "# Licences\n\nEverything that ships inside the app. All of these allow the app to be distributed.\n\n| Part | Version | Licence |\n|---|---|---|\n" + "".join(f"| {a} | {b} | {c} |\n" for a, b, c in rows) + \
           "\nQt and PySide6 are used under the LGPL. Their files are separate libraries in the `_internal\\PySide6` folder, so you may replace them with your own build. Source code: https://download.qt.io/official_releases/QtForPython/\n"
    (ROOT / "docs" / "LICENCES.md").write_text(text, encoding="utf-8")
    (out / "LICENCES.txt").write_text(text, encoding="utf-8")
    bad = [r for r in rows if re.search(r"\bA?GPL", r[2]) and "LGPL" not in r[2]]
    if bad:
        sys.exit(f"licence would restrict distribution: {bad}")
    return rows


def sbom(rows) -> None:
    p = OUT / "SBOM.cdx.json"
    run(ROOT / ".venv/Scripts/cyclonedx-py.exe", "requirements", "requirements/runtime.txt", "--of", "JSON", "-o", p)
    d = json.loads(p.read_text(encoding="utf-8"))
    d["components"] = [c for c in d["components"] if c["name"].lower() not in NOT_SHIPPED]
    lic = {a.lower().replace("_", "-"): c for a, _, c in rows}
    for c in d["components"]:
        if (x := lic.get(c["name"].lower().replace("_", "-"))) and not c.get("licenses"):
            c["licenses"] = [{"license": {"name": x}}]
    d["components"] += [{"type": "machine-learning-model" if "model" in a else "library", "name": a, "version": b or "?", "licenses": [{"license": {"name": c}}],
                         **({"hashes": [{"alg": "SHA-256", "content": config.MODEL_SHA256}]} if "Qwen" in a else {})} for a, b, c in rows[-len(EXTRA):]]
    d.pop("dependencies", None)
    d.setdefault("metadata", {})["component"] = {"type": "application", "name": config.APP, "version": config.VERSION}
    p.write_text(json.dumps(d, indent=1), encoding="utf-8")


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(8 << 20):
            h.update(b)
    return h.hexdigest()


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--sign")
    a.add_argument("--skip-program", action="store_true")
    z = a.parse_args()
    OUT.mkdir(exist_ok=True)
    if not z.skip_program:
        run(sys.executable, "-m", "PyInstaller", "packaging/app.spec", "--noconfirm", "--clean", "--distpath", "dist", "--workpath", "build")
        print("program built")
    print(run(sys.executable, "tools/check_build.py").strip().splitlines()[-1])
    if z.sign:
        run(sys.executable, "tools/sign.py", z.sign, DIST / "ResumeDetailsExtractor.exe")
    rows = licences()
    print(len(rows), "parts, all with licences that allow distribution")
    sbom(rows)
    model = ROOT / "models" / config.MODEL_FILE
    if sha(model) != config.MODEL_SHA256:
        sys.exit("the model file is not the expected one")
    extra = ["/DSign", f'/Ssigner=$q{sys.executable}$q $q{ROOT / "tools/sign.py"}$q {z.sign} $f'] if z.sign else []
    run(ROOT / ".inno" / "ISCC.exe", "/Qp", f"/DVersion={config.VERSION}", f"/DModel={config.MODEL_FILE}", f"/DModelSize={model.stat().st_size}", *extra, "packaging/installer.iss")
    beside = OUT / config.MODEL_FILE
    if not beside.exists() or beside.stat().st_size != model.stat().st_size:
        shutil.copy(model, beside)
    setup = OUT / f"ResumeDetailsExtractor-{config.VERSION}-Setup.exe"
    (OUT / "SHA256SUMS.txt").write_text("".join(f"{sha(f)}  {f.name}\n" for f in (setup, beside, OUT / "SBOM.cdx.json")), encoding="utf-8")
    print(f"{setup.name}: {setup.stat().st_size / 1e6:.0f} MB, {date.today()}{', signed' if z.sign else ', NOT signed'}")


if __name__ == "__main__":
    main()
