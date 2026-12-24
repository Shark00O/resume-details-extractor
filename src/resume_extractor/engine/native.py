"""Loads llama.cpp: the build for graphics cards, or the plain processor build.

The graphics build cannot even be loaded on a PC without a graphics driver, so both are shipped.
Only the thin binding module is loaded; the rest of the package (web templates, disk cache) is neither used nor shipped.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path


def prepare(device: str) -> None:
    spec = importlib.util.find_spec("llama_cpp")
    if spec is None or not spec.submodule_search_locations:
        raise ImportError("llama_cpp")
    if "llama_cpp" not in sys.modules:
        pkg = types.ModuleType("llama_cpp")
        pkg.__path__ = list(spec.submodule_search_locations)
        pkg.__spec__ = spec
        sys.modules["llama_cpp"] = pkg
    if device == "cpu":
        base = Path(getattr(sys, "_MEIPASS", "")) / "llama_cpu" if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3] / "packaging" / "cpu"
        if (base / "llama.dll").exists():
            os.environ["LLAMA_CPP_LIB_PATH"] = str(base)
