# PyInstaller recipe. Build with: python tools/build.py
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from resume_extractor import config  # noqa: E402

SP = ROOT / ".venv" / "Lib" / "site-packages"
# Networking, and everything the app does not use, stays out of the program.
EXCLUDE = ["_hashlib", "_socket", "_ssl", "_overlapped", "socket", "ssl", "socketserver", "asyncio", "select", "selectors", "multiprocessing", "http", "ftplib", "smtplib", "imaplib", "poplib", "telnetlib", "xmlrpc", "webbrowser",
           "urllib.request", "requests", "urllib3", "httpx", "certifi", "tkinter", "unittest", "pydoc", "doctest", "pdb", "test", "lib2to3", "ensurepip", "pip", "setuptools", "pkg_resources", "distutils",
           "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore", "PySide6.QtWebSockets", "PySide6.QtDBus", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtXml", "PySide6.QtOpenGL",
           "PySide6.QtOpenGLWidgets", "PySide6.QtPrintSupport", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools",
           "PIL.ImageMath", "PIL._imagingmath", "PIL.TiffImagePlugin", "PIL.ImageTk", "PIL._imagingtk", "PIL.ImageGrab", "PIL.ImageQt", "PIL._avif", "PIL._webp", "PIL.PdfParser", "PIL.PdfImagePlugin", "PIL.EpsImagePlugin",
           "llama_cpp.llama", "llama_cpp.llama_cache", "llama_cpp.llama_chat_format", "llama_cpp.server", "llama_cpp.llava_cpp", "llama_cpp.mtmd_cpp", "jinja2", "diskcache", "markupsafe",
           "onnxruntime.tools", "onnxruntime.quantization", "onnxruntime.transformers", "onnxruntime.training", "matplotlib", "pandas", "scipy", "IPython", "pytest", "reportlab", "docx", "openpyxl", "psutil", "lxml", "yaml",
           "msoffcrypto.format.doc97", "msoffcrypto.format.xls97", "msoffcrypto.format.ppt97", "msoffcrypto.__main__", "resume_extractor.security.probe"]
DROP = ("opencv_videoio_ffmpeg", "qt6network", "qt6qml", "qt6quick", "qt6opengl", "qt6pdf", "qt6virtualkeyboard", "qt6websockets", "qt6sql", "qt6dbus", "opengl32sw", "mtmd", "llama-common", "libcrypto-3", "libssl-3",
        "vulkan-1.dll", "_avif", "_webp", "_imagingmath", "_imagingtk", "platforminputcontexts", "plugins/tls", "networkinformation", "/translations/", "generic/qtuiotouch", "qoffscreen", "qminimal", "qdirect2d")

libs = [(str(p), "llama_cpp/lib") for p in (SP / "llama_cpp" / "lib").glob("*.dll") if p.stem not in ("mtmd", "llama-common")]
libs += [(str(p), "llama_cpu") for p in (ROOT / "packaging" / "cpu").glob("*.dll")]
a = Analysis([str(ROOT / "src" / "app_main.py")], pathex=[str(ROOT / "src")], binaries=libs, datas=[(str(ROOT / "src/resume_extractor/ocr_models/*.onnx"), "resume_extractor/ocr_models")],
             hiddenimports=["llama_cpp", "llama_cpp.llama_cpp", "llama_cpp._ctypes_extensions", "resume_extractor.helpers", "resume_extractor.reader.worker", "resume_extractor.reader.pdf", "resume_extractor.reader.docx",
                            "resume_extractor.reader.images", "resume_extractor.reader.archive", "resume_extractor.reader.ocr", "resume_extractor.engine.worker", "resume_extractor.engine.native", "resume_extractor.ui.results",
                            "resume_extractor.export.excel", "msoffcrypto.format.ooxml"], excludes=EXCLUDE, noarchive=False, optimize=1)


def keep(entry):
    n = entry[0].replace("\\", "/").lower()
    return not any(x in n or x in Path(entry[1] or "").name.lower() for x in DROP)


a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]
v = [int(x) for x in config.VERSION.split(".")]
info = f"""VSVersionInfo(ffi=FixedFileInfo(filevers=({v[0]},{v[1]},{v[2]},0), prodvers=({v[0]},{v[1]},{v[2]},0), mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
kids=[StringFileInfo([StringTable('040904B0', [StringStruct('FileDescription','{config.APP}'), StringStruct('ProductName','{config.APP}'), StringStruct('FileVersion','{config.VERSION}'),
StringStruct('ProductVersion','{config.VERSION}'), StringStruct('OriginalFilename','ResumeDetailsExtractor.exe')])]), VarFileInfo([VarStruct('Translation',[1033,1200])])])"""
(ROOT / "build").mkdir(exist_ok=True)
(ROOT / "build" / "version.txt").write_text(info, encoding="utf-8")
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="ResumeDetailsExtractor", icon=str(ROOT / "assets/app.ico"), console=False, upx=False, version=str(ROOT / "build/version.txt"), disable_windowed_traceback=True)
COLLECT(exe, a.binaries, a.datas, name="ResumeDetailsExtractor", upx=False)
