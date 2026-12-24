"""One audit round: all tests, Bandit, Semgrep, pip-audit and a secret scan. Each scanner first has to catch a planted problem.

Usage: audit.py [--fast]   (--fast leaves the tests out)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / ".venv" / "Scripts"
TMP = ROOT / ".tmp_audit"
SKIP = r"(\.inno|release|\.venv|\.devpy|models|fake_data|requirements|docs|ocr_models|__pycache__|\.tmp_|build|dist|\.pytest_cache)"
# Reviewed by hand and accepted; see AUDIT.md.
KNOWN_SECRETS = {("config.py", "Hex High Entropy String"), ("test_excel.py", "Secret Keyword"), ("test_store.py", "Secret Keyword"), ("audit.py", "Secret Keyword")}
KNOWN_VULNS = {"CVE-2026-137940": "Pillow ImageMath and TIFF only; the app uses neither and the build leaves them out"}


def run(*cmd, **k):
    env = {**os.environ, "PYTHONUTF8": "1", "TEMP": str(TMP), "TMP": str(TMP), "SEMGREP_SEND_METRICS": "off"}
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env, **k)


def bandit(path):
    out = TMP / "bandit.json"  # to a file: above 50 files Bandit mixes a progress bar into its normal output
    out.unlink(missing_ok=True)
    run(BIN / "python.exe", "-m", "bandit", "-r", path, "-f", "json", "-o", out)
    d = json.loads(out.read_text(encoding="utf-8"))
    return len(d["metrics"]) - 1, [f"{r['issue_severity']} {Path(r['filename']).name}:{r['line_number']} {r['test_id']} {r['issue_text'][:80]}" for r in d["results"]]


def semgrep(*paths):
    exe = shutil.which("semgrep") or str(Path.home() / ".local/bin/semgrep.exe")
    out = TMP / "sg.json"
    out.unlink(missing_ok=True)
    run(exe, "scan", "--metrics=off", "--config", "p/python", "--config", "p/security-audit", "--config", "p/secrets", "--json", "-o", out, *paths)
    d = json.loads(out.read_text(encoding="utf-8"))
    return len(d["paths"]["scanned"]), [f"{r['extra']['severity']} {r['path']}:{r['start']['line']} {r['check_id'].split('.')[-1]}" for r in d["results"]] + [f"scanner error: {e.get('type')}" for e in d["errors"]]


def secrets(folder, skip=SKIP):
    d = json.loads(run(BIN / "detect-secrets.exe", "scan", "--all-files", "--exclude-files", skip, folder).stdout)["results"]
    return [(Path(f).name, x["type"], x["line_number"]) for f, v in d.items() for x in v]


def main() -> int:
    shutil.rmtree(TMP, ignore_errors=True)
    bait = TMP / "bait"
    bait.mkdir(parents=True)
    (bait / "bad.py").write_text('import pickle, subprocess\ndef f(x):\n    subprocess.call(x, shell=True)\n    return pickle.loads(x)\nPASSWORD = "hunter2hunter2"\n')
    bad = 0
    try:
        if "--fast" not in sys.argv:
            t = run(BIN / "python.exe", "-m", "pytest")
            print("tests:", t.stdout.strip().splitlines()[-1])
            bad += t.returncode != 0
        assert bandit(bait)[1], "Bandit missed the planted problem"
        n, r = bandit(ROOT / "src")
        print(f"bandit: {n} files, {len(r)} findings", *r, sep="\n  " if r else " ")
        bad += len(r)
        assert semgrep(bait)[1], "Semgrep missed the planted problem"
        n, r = semgrep("src", "tools", "tests")
        print(f"semgrep: {n} files, {len(r)} findings", *r, sep="\n  " if r else " ")
        bad += len(r)
        (bait / "old.txt").write_text("jinja2==2.10\n")
        assert "CVE" in (x := run(BIN / "python.exe", "-m", "pip_audit", "-r", bait / "old.txt", "--no-deps", "--disable-pip", "-f", "json").stdout) or "GHSA" in x or "PYSEC" in x, "pip-audit missed an old package"
        d = json.loads(run(BIN / "python.exe", "-m", "pip_audit", "-r", "requirements/runtime.txt", "--require-hashes", "--disable-pip", "-f", "json").stdout)
        v = [(p["name"], p.get("version"), x["id"], x.get("aliases", [])) for p in d["dependencies"] for x in p.get("vulns", [])]
        new = [x for x in v if not {x[2], *x[3]} & set(KNOWN_VULNS)]
        print(f"pip-audit: {len(d['dependencies'])} packages, {len(new)} new, {len(v) - len(new)} known and not reachable", *new)
        bad += len(new)
        assert secrets(bait, "nothing"), "the secret scan missed the planted password"
        s = [x for x in secrets(ROOT) if x[:2] not in KNOWN_SECRETS]
        print(f"secrets: {len(s)} new", *s[:10])
        bad += len(s)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("CLEAN" if not bad else f"{bad} THINGS TO LOOK AT")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
