"""Private pipe messages between our own processes: a JSON header plus optional raw bytes. Never pickle."""
from __future__ import annotations

import json
import struct
from typing import BinaryIO

MAX_HEAD = 32 << 20
MAX_BODY = 64 << 20


class ChannelClosed(Exception):
    pass


class BadMessage(Exception):
    pass


class Channel:
    def __init__(self, rx: BinaryIO, tx: BinaryIO):
        self.rx, self.tx = rx, tx

    def send(self, head: dict, body: bytes = b"") -> None:
        h = json.dumps(head, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
        try:
            self.tx.write(struct.pack("<II", len(h), len(body)))
            self.tx.write(h)
            if body:
                self.tx.write(body)
            self.tx.flush()
        except (OSError, ValueError):
            raise ChannelClosed from None

    def send_parts(self, head: dict, body: bytes, part: int = 32 << 20) -> None:
        """For files larger than one message: the header says how many parts follow."""
        n = max(1, -(-len(body) // part))
        self.send({**head, "parts": n})
        for i in range(n):
            self.send({"part": i}, body[i * part:(i + 1) * part])

    def recv_parts(self, limit: int) -> tuple[dict, bytes]:
        head, _ = self.recv()
        out, total = [], 0
        for _ in range(int(head.get("parts", 0))):
            b = self.recv()[1]
            total += len(b)
            if total > limit:
                raise BadMessage("file too large")
            out.append(b)
        return head, b"".join(out)

    def _exact(self, n: int) -> bytes:
        parts = []
        while n:
            try:
                b = self.rx.read(min(n, 1 << 20))
            except (OSError, ValueError):
                raise ChannelClosed from None
            if not b:
                raise ChannelClosed
            parts.append(b)
            n -= len(b)
        return b"".join(parts)

    def recv(self) -> tuple[dict, bytes]:
        hl, bl = struct.unpack("<II", self._exact(8))
        if hl > MAX_HEAD or bl > MAX_BODY:
            raise BadMessage("message too large")
        try:
            head = json.loads(self._exact(hl))
        except (ValueError, RecursionError):
            raise BadMessage("not JSON") from None
        if not isinstance(head, dict):
            raise BadMessage("not an object")
        return head, self._exact(bl) if bl else b""

    def close(self) -> None:
        for f in (self.rx, self.tx):
            try:
                f.close()
            except OSError:
                pass
