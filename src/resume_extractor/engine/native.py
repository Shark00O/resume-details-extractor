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


def graphics_memory() -> int:
    """Memory in MB of the largest separate graphics card. A chip built into the processor counts as none: it borrows the PC's own memory."""
    import ctypes

    import llama_cpp.llama_cpp as L
    folder = Path(os.environ.get("LLAMA_CPP_LIB_PATH") or Path(L.__file__).parent / "lib")
    base, all_ = ctypes.CDLL(str(folder / "ggml-base.dll")), ctypes.CDLL(str(folder / "ggml.dll"))
    all_.ggml_backend_dev_count.restype = ctypes.c_size_t
    all_.ggml_backend_dev_get.restype, all_.ggml_backend_dev_get.argtypes = ctypes.c_void_p, [ctypes.c_size_t]
    base.ggml_backend_dev_type.restype, base.ggml_backend_dev_type.argtypes = ctypes.c_int, [ctypes.c_void_p]
    base.ggml_backend_dev_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
    best = 0
    for i in range(all_.ggml_backend_dev_count()):
        dev, free, total = all_.ggml_backend_dev_get(i), ctypes.c_size_t(), ctypes.c_size_t()
        if base.ggml_backend_dev_type(dev) == 1:  # GGML_BACKEND_DEVICE_TYPE_GPU; built-in chips are type 2
            base.ggml_backend_dev_memory(dev, ctypes.byref(free), ctypes.byref(total))
            best = max(best, total.value >> 20)
    return best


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
