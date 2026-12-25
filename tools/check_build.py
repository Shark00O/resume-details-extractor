"""Looks inside the finished program: no networking parts, nothing missing that a clean PC lacks. Exit code 1 if anything is wrong."""
import ctypes
import os
import sys
from pathlib import Path

import pefile
from PyInstaller.archive.readers import CArchiveReader

ROOT = Path(__file__).resolve().parent.parent
D = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "ResumeDetailsExtractor"
NET = {"ws2_32.dll", "wininet.dll", "winhttp.dll", "wsock32.dll", "dnsapi.dll", "iphlpapi.dll", "mswsock.dll", "urlmon.dll", "webio.dll", "httpapi.dll", "rasapi32.dll"}
OPENS = {"connect", "WSAConnect", "WSAConnectByNameW", "WSAConnectByNameA", "socket", "WSASocketA", "WSASocketW", "bind", "listen", "accept", "sendto", "getaddrinfo", "GetAddrInfoW", "GetAddrInfoExW", "gethostbyname"}
ORDINALS = {1: "accept", 2: "bind", 4: "connect", 13: "listen", 20: "sendto", 23: "socket", 52: "gethostbyname"}
# OpenSSL inside the encryption library contains socket code that nothing in the app calls. Watched at run time as well.
ACCEPTED = {"_rust.pyd"}
BAD_MODULES = {"socket", "ssl", "_socket", "_ssl", "asyncio", "http.client", "urllib.request", "requests", "multiprocessing", "ftplib", "smtplib", "webbrowser", "pickletools", "PIL.ImageMath", "PIL.TiffImagePlugin", "jinja2", "diskcache",
               "resume_extractor.security.probe", "llama_cpp.llama", "llama_cpp.server"}
BAD_FILES = ("qt6network", "qt6webengine", "qt6websockets", "qt6qml", "ffmpeg", "_socket", "_ssl", "libssl", "libcrypto", "ggml-rpc", "curl", "_imagingmath")
RUNTIME = {"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "vcomp140.dll"}

problems, files = [], [f for f in D.rglob("*") if f.is_file()]
have = {f.name.lower() for f in files}
problems += [f"unwanted file {f.name}" for f in files if any(b in f.name.lower() for b in BAD_FILES)]
problems += [f"missing runtime file {r}" for r in RUNTIME if r not in have]
imports: dict[str, set[str]] = {}
calls: dict[str, set[str]] = {}
for f in files:
    if f.suffix.lower() in (".dll", ".pyd", ".exe"):
        pe = pefile.PE(str(f), fast_load=True)
        pe.parse_data_directories([1, 13])
        for a in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
            for i in getattr(pe, a, []):
                if i.dll.decode().lower() == "ws2_32.dll":
                    calls[f.name.lower()] = {(x.name or b"").decode() or ORDINALS.get(x.ordinal, "") for x in i.imports} & OPENS
        imports[f.name.lower()] = {i.dll.decode().lower() for a in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT") for i in getattr(pe, a, [])}
        pe.close()
for n, i in imports.items():
    if i & NET:
        can = calls.get(n, {"?"}) if i & NET == {"ws2_32.dll"} else {"?"}
        print(f"  {n}: linked to {', '.join(sorted(i & NET))};", "cannot open a connection" if not can else "contains connection code, accepted (OpenSSL, never called)" if n in ACCEPTED else "COULD CONNECT")
        if can and n not in ACCEPTED:
            problems.append(f"{n} could open a connection")
system = {p.name.lower() for p in Path(r"C:\Windows\System32").glob("*.dll")}
for n, i in imports.items():
    problems += [f"{n} needs {x}, which is nowhere" for x in i if x not in have and x not in system and not x.startswith(("api-ms", "ext-ms")) and x != "vulkan-1.dll"]
# Each processor part must run on ordinary laptops: AVX2 at most. One built for AVX-512 crashes on most PCs (this happened in 1.0.0).
NEWER = ("avx512", "avx512_vbmi", "avx512_vnni", "avx512_bf16", "avx_vnni", "amx_int8")
parts = [f for f in files if f.name.lower() == "ggml-cpu.dll"]
for f in parts:
    os.add_dll_directory(str(f.parent.resolve()))
    lib = ctypes.CDLL(str(f.resolve()))
    if needs := [x for x in NEWER if getattr(lib, "ggml_cpu_has_" + x)()]:
        problems.append(f"{f.parent.name}/{f.name} needs a newer processor: {' '.join(needs)}")
if not any(f.parent.name == "llama_cpu" for f in parts):
    problems.append("the processor-only engine is missing")
arc = CArchiveReader(str(next(D.glob("*.exe"))))
mods = set(arc.open_embedded_archive("PYZ.pyz").toc)
problems += [f"unwanted module {m}" for m in sorted(BAD_MODULES & mods)]
print(f"{len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.0f} MB, {len(mods)} Python modules, {len(imports)} programs and libraries checked")
print("\n".join(sorted(set(problems))) or "BUILD OK")
sys.exit(bool(problems))
