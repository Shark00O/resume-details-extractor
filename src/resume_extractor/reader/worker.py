"""Entry point of the restricted reader process: one file in, checked text and pixels out, then exit."""
from __future__ import annotations

import os
import sys

from ..security.ipc import Channel
from .common import ReadError
from .kinds import MAX_ZIP


def main(chan: Channel) -> int:
    head, data = chan.recv_parts(MAX_ZIP)
    kind = head.get("kind")
    try:
        if kind == "pdf":
            from .pdf import read
        elif kind == "docx":
            from .docx import read
        elif kind in ("jpg", "png"):
            from .images import read
        elif kind == "zip":
            from .archive import read
        else:
            raise ReadError("unsupported")
        for meta, body in read(data):
            chan.send(meta, body)
        chan.send({"t": "done"})
    except ReadError as e:
        chan.send({"t": "error", "code": e.code})
    except MemoryError:
        chan.send({"t": "error", "code": "too_big"})
    except Exception as e:  # never let details out: the message could quote the resume
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        chan.send({"t": "error", "code": "unexpected", "kind": f"{type(e).__name__}.{os.path.basename(tb.tb_frame.f_code.co_filename)}.{tb.tb_lineno}"})
        if "--debug" in sys.argv:
            raise
    return 0
