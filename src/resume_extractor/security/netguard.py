"""Makes networking impossible from Python code in every process of the app.

This is a second line of defence. The first is that the installed app does not contain Python's socket module at all,
and that Windows gives the helper processes no network rights.
"""
from __future__ import annotations

import sys
import types

_BLOCKED = ("_socket", "_ssl", "_overlapped")
_installed = False


class NetworkBlocked(RuntimeError):
    pass


def _refuse(*_a, **_k):
    raise NetworkBlocked("This app never uses the network.")


class _NoNetwork(types.ModuleType):
    """Stands in for networking modules that some libraries import but never need."""

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in ("error", "timeout", "gaierror", "herror"):
            return OSError
        if name in ("socket", "SocketType"):
            return _Socket
        if name in ("gethostname", "getfqdn"):  # asked by libraries that only want the Windows version; the PC's name is not given out
            return lambda *_: ""
        return _refuse


class _Socket:
    def __init__(self, *_a, **_k):
        _refuse()


def _watch(event: str, _args) -> None:
    if event.startswith(("socket.", "urllib.", "http.", "ftplib.", "smtplib.", "poplib.", "imaplib.", "telnetlib.", "nntplib.", "webbrowser.")):
        raise NetworkBlocked(event)


def install(strict: bool = True) -> None:
    global _installed
    if _installed:
        return
    _installed = True
    sys.addaudithook(_watch)
    if strict:
        for name in ("socket", "ssl", *_BLOCKED):
            sys.modules.setdefault(name, _NoNetwork(name))
