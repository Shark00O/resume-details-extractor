"""Starts a helper process in its role: "reader", "quick", "engine", or "probe" (used by the security tests)."""
from __future__ import annotations

import msvcrt
import os
import sys


def main(argv: list[str]) -> int:
    from .security import hardening, netguard
    netguard.install()
    hardening.apply()
    from .security.ipc import Channel, ChannelClosed
    role = argv[argv.index("--role") + 1]
    r, t = (int(x) for x in argv[argv.index("--pipe") + 1].split(","))
    chan = Channel(os.fdopen(msvcrt.open_osfhandle(r, os.O_RDONLY | os.O_BINARY), "rb", buffering=1 << 16),
                   os.fdopen(msvcrt.open_osfhandle(t, os.O_BINARY), "wb", buffering=1 << 16))
    code = 1
    try:
        if role == "reader":
            from .reader.worker import main as run
        elif role == "engine":
            from .engine import native
            native.prepare("cpu" if "--device" in argv and argv[argv.index("--device") + 1] == "cpu" else "gpu")
            from .engine.worker import main as run
        elif role == "quick":
            from .engine.quick_worker import main as run
        elif role == "probe":
            from .security.probe import main as run
        else:
            return 2
        code = run(chan)
    except ChannelClosed:
        code = 0
    except Exception as e:  # the type only: a message could quote a resume
        try:
            chan.send({"t": "error", "code": "helper", "kind": type(e).__name__, "at": _where(e)})
        except ChannelClosed:
            pass
    sys.stdout = sys.stderr = None
    os._exit(code)


def _where(e: Exception) -> str:
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f"{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}" if tb else ""
