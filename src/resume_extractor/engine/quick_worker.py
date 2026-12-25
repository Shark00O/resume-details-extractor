"""Entry point of the Quick mode process. The resume text is untrusted, so the rules run in the same kind of sandbox as the readers:
a text written to keep them busy forever is stopped by the time limit of the main program."""
from __future__ import annotations

from ..security.ipc import Channel
from . import quick
from .doc import Doc


def main(chan: Channel) -> int:
    while True:
        m, _ = chan.recv()  # ChannelClosed ends the process
        try:
            data, sure, gaps = quick.read(Doc(m["lines"]))
            chan.send({"t": "result", "id": m["id"], "data": data, "sure": [[list(k), v] for k, v in sure.items()], "gaps": len(gaps)})
        except Exception as e:  # the type only: a message could quote a resume
            chan.send({"t": "result", "id": m["id"], "data": None, "sure": [], "gaps": 0, "why": type(e).__name__})
