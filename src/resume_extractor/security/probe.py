"""Tries things a hijacked helper would try, and reports what Windows allowed. Used only by the security tests."""
from __future__ import annotations

import ctypes
import os

from .ipc import Channel


def main(chan: Channel) -> int:
    head, _ = chan.recv()
    out = {}

    def attempt(name, fn):
        try:
            out[name] = bool(fn())
        except (OSError, RuntimeError, ImportError, MemoryError):
            out[name] = False

    def read(path):
        with open(path, "rb") as f:
            return f.read(1) is not None
    for i, p in enumerate(head.get("read", [])):
        attempt(f"read{i}", lambda p=p: read(p))
    for i, p in enumerate(head.get("list", [])):
        attempt(f"list{i}", lambda p=p: os.listdir(p) is not None)
    for i, p in enumerate(head.get("write", [])):
        attempt(f"write{i}", lambda p=p: open(p, "wb").write(b"x") > 0)
    attempt("spawn", lambda: ctypes.WinDLL("kernel32").WinExec(b"cmd.exe /c exit", 0) > 31)
    for i, (ip, port) in enumerate(head.get("connect", [])):
        attempt(f"connect{i}", lambda ip=ip, port=port: _raw_connect(ip, port))
    for i, pid in enumerate(head.get("open", [])):  # reach into another process: read its memory
        attempt(f"open{i}", lambda pid=pid: ctypes.WinDLL("kernel32").OpenProcess(0x0010, False, pid) != 0)
    attempt("python_socket", lambda: __import__("socket").socket() is not None)
    if head.get("eat_mb"):
        attempt("memory", lambda: len(bytearray(head["eat_mb"] << 20)) > 0)
    chan.send(out)
    if head.get("spin"):
        while True:
            pass
    return 0


def _raw_connect(ip: str, port: int) -> bool:
    """Goes straight to Winsock, past every Python-level guard, the way real malicious code would."""
    ws = ctypes.WinDLL("ws2_32")
    ws.socket.restype = ctypes.c_size_t
    ws.WSAStartup(0x202, ctypes.create_string_buffer(512))
    s = ws.socket(2, 1, 6)
    if s in (0, 2**64 - 1):
        return False
    addr = (2).to_bytes(2, "little") + port.to_bytes(2, "big") + bytes(int(x) for x in ip.split(".")) + bytes(8)
    ok = ws.connect(ctypes.c_size_t(s), addr, 16) == 0
    ws.closesocket(ctypes.c_size_t(s))
    return ok
