"""Process settings that stop personal data from leaking through crash reports and stray files."""
from __future__ import annotations

import ctypes
import sys


def apply() -> None:
    k = ctypes.WinDLL("kernel32")
    k.SetErrorMode(0x0001 | 0x0002 | 0x8000)          # no crash dialog and no Windows Error Reporting for this process
    try:
        wer = ctypes.WinDLL("wer.dll")
        wer.WerSetFlags(0x1 | 0x2 | 0x4)              # if a report is ever made: no heap, no queue upload
    except (OSError, AttributeError):
        pass
    k.SetDefaultDllDirectories(0x1000)                # load DLLs only from the program folder and System32
    sys.dont_write_bytecode = True
    if getattr(sys, "frozen", False):
        sys.excepthook = lambda *_: None  # details could quote a resume; the window installs its own that logs only the place
