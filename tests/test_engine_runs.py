"""The real AI engine on the processor, in its sandbox, as on a laptop without a graphics card. Nothing here is faked."""
import ctypes
import subprocess
import sys
from pathlib import Path

import pytest
from resume_extractor import config
from resume_extractor.engine import pipeline as P
from resume_extractor.engine.worker import TEST_TEXT
from resume_extractor.security.sandbox import Helper

ROOT = Path(__file__).resolve().parent.parent
BUILDS = {"processor": ROOT / "packaging" / "cpu", "graphics": ROOT / ".venv" / "Lib" / "site-packages" / "llama_cpp" / "lib"}
NEWER = ("avx512", "avx512_vbmi", "avx512_vnni", "avx512_bf16", "avx_vnni", "amx_int8")


@pytest.mark.parametrize("name", BUILDS)
def test_engine_needs_no_special_processor(name):
    """Version 1.0.0 shipped a processor engine built for AVX-512, which most laptops lack: it crashed as soon as it started."""
    code = f"import ctypes,os,sys;d=sys.argv[1];os.add_dll_directory(d);L=ctypes.CDLL(os.path.join(d,'ggml-cpu.dll'));print(L.ggml_cpu_has_avx2(),*[n for n in {NEWER!r} if getattr(L,'ggml_cpu_has_'+n)()])"
    out = subprocess.run([sys.executable, "-c", code, str(BUILDS[name])], capture_output=True, text=True, check=True).stdout.split()
    assert out == ["1"], out


def test_processor_engine_reads_a_resume():
    P.prepare_access()
    h = Helper("engine", memory_mb=16000, extra=["--device", "cpu"])
    try:
        h.chan.send({"path": str(config.model_path()), "sha256": "", "gpu": False, "slots": 1, "template": config.chat_template()})
        while (m := h.chan.recv()[0])["t"] == "state":
            pass
        assert m["t"] == "ready", m
        h.chan.send({"t": "job", "id": [1, 0], "text": TEST_TEXT, "attempt": 0})
        m = h.chan.recv()[0]
        assert m["data"]["full_name"] == "Asha Verma" and {"Python", "Excel"} <= set(m["data"]["skills"])
    finally:
        h.close(300)


@pytest.mark.parametrize("error, code", [(FileNotFoundError(2, "x"), "model_missing"), (ctypes.WinError(-1073741795), "engine_start")])
def test_a_crash_is_not_called_a_missing_file(monkeypatch, tmp_path, error, code):
    from resume_extractor.engine import worker

    def fail(*a, **k):
        raise error
    monkeypatch.setattr(worker, "Model", fail)
    sent = []

    class Chan:
        def recv(self): return {"path": str(tmp_path / "m.gguf"), "sha256": "", "gpu": False, "slots": 1}, b""
        def send(self, m): sent.append(m)
    worker.main(Chan())
    assert sent[-1] == {"t": "error", "code": code}
