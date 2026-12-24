"""Starts our helper processes with almost no rights.

Each helper runs in a Windows AppContainer with no capabilities: Windows itself refuses it the network and the user's files.
A Job Object caps memory and CPU time, allows a single process, and ends the helper if the main program ends.
If any of this cannot be set up, the helper is not started at all.
"""
from __future__ import annotations

import ctypes
import msvcrt
import os
import sys
import threading
from ctypes import wintypes as w
from pathlib import Path

from .ipc import Channel

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
uenv = ctypes.WinDLL("userenv", use_last_error=True)

CONTAINER = "ResumeDetailsExtractor.Helper"
SLOTS = 8  # one container for each helper that can run at the same time


class SandboxError(Exception):
    """The protected helper process could not be started."""


class _SecAttr(ctypes.Structure):
    _fields_ = [("n", w.DWORD), ("sd", w.LPVOID), ("inherit", w.BOOL)]


class _SecCaps(ctypes.Structure):
    _fields_ = [("sid", w.LPVOID), ("caps", w.LPVOID), ("count", w.DWORD), ("reserved", w.DWORD)]


class _Startup(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD), ("xs", w.DWORD), ("ys", w.DWORD),
                ("xc", w.DWORD), ("yc", w.DWORD), ("fill", w.DWORD), ("flags", w.DWORD), ("show", w.WORD), ("r2n", w.WORD), ("r2", w.LPVOID),
                ("hin", w.HANDLE), ("hout", w.HANDLE), ("herr", w.HANDLE), ("attrs", w.LPVOID)]


class _ProcInfo(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class _Limits(ctypes.Structure):
    _fields_ = [("proc_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", w.DWORD), ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t),
                ("active", w.DWORD), ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("sched", w.DWORD), ("io", ctypes.c_uint64 * 6),
                ("proc_mem", ctypes.c_size_t), ("job_mem", ctypes.c_size_t), ("peak_proc", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


class _Trustee(ctypes.Structure):
    _fields_ = [("multi", w.LPVOID), ("op", w.DWORD), ("form", w.DWORD), ("type", w.DWORD), ("name", w.LPVOID)]


class _Access(ctypes.Structure):
    _fields_ = [("perm", w.DWORD), ("mode", w.DWORD), ("inherit", w.DWORD), ("trustee", _Trustee)]


for fn, res, args in (
    (k32.CreatePipe, w.BOOL, [w.LPVOID, w.LPVOID, w.LPVOID, w.DWORD]), (k32.SetHandleInformation, w.BOOL, [w.HANDLE, w.DWORD, w.DWORD]),
    (k32.CreateJobObjectW, w.HANDLE, [w.LPVOID, w.LPCWSTR]), (k32.SetInformationJobObject, w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]),
    (k32.AssignProcessToJobObject, w.BOOL, [w.HANDLE, w.HANDLE]), (k32.ResumeThread, w.DWORD, [w.HANDLE]), (k32.TerminateProcess, w.BOOL, [w.HANDLE, w.UINT]),
    (k32.WaitForSingleObject, w.DWORD, [w.HANDLE, w.DWORD]), (k32.GetExitCodeProcess, w.BOOL, [w.HANDLE, w.LPVOID]), (k32.CloseHandle, w.BOOL, [w.HANDLE]),
    (k32.InitializeProcThreadAttributeList, w.BOOL, [w.LPVOID, w.DWORD, w.DWORD, w.LPVOID]),
    (k32.UpdateProcThreadAttribute, w.BOOL, [w.LPVOID, w.DWORD, ctypes.c_size_t, w.LPVOID, ctypes.c_size_t, w.LPVOID, w.LPVOID]),
    (k32.DeleteProcThreadAttributeList, None, [w.LPVOID]), (k32.LocalFree, w.LPVOID, [w.LPVOID]),
    (k32.CreateProcessW, w.BOOL, [w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR, w.LPVOID, w.LPVOID]),
    (uenv.CreateAppContainerProfile, ctypes.c_long, [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.LPVOID, w.DWORD, w.LPVOID]),
    (uenv.DeriveAppContainerSidFromAppContainerName, ctypes.c_long, [w.LPCWSTR, w.LPVOID]), (uenv.DeleteAppContainerProfile, ctypes.c_long, [w.LPCWSTR]),
    (adv.GetNamedSecurityInfoW, w.DWORD, [w.LPCWSTR, ctypes.c_int, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID]),
    (adv.SetNamedSecurityInfoW, w.DWORD, [w.LPCWSTR, ctypes.c_int, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID]),
    (adv.ConvertStringSidToSidW, w.BOOL, [w.LPCWSTR, w.LPVOID]), (adv.SetEntriesInAclW, w.DWORD, [w.ULONG, w.LPVOID, w.LPVOID, w.LPVOID]), (adv.GetEffectiveRightsFromAclW, w.DWORD, [w.LPVOID, w.LPVOID, w.LPVOID]),
):
    fn.restype, fn.argtypes = res, args


_start_lock = threading.Lock()
_sids: dict[int, ctypes.c_void_p] = {}
_busy: set[int] = set()


def _sid(slot: int) -> ctypes.c_void_p:
    """Helpers in one container could reach into each other. With a container each, a hijacked reader sees only its own file."""
    if slot in _sids:
        return _sids[slot]
    sid, name = ctypes.c_void_p(), f"{CONTAINER}{slot}"
    hr = uenv.CreateAppContainerProfile(name, "Resume Details Extractor helper", "Reads resumes with no access to files or network", None, 0, ctypes.byref(sid)) & 0xFFFFFFFF
    if hr == 0x800700B7:  # already registered for this user
        hr = uenv.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid)) & 0xFFFFFFFF
    if hr or not sid:
        raise SandboxError(f"container {hr:#x}")
    _sids[slot] = sid
    return sid


def allow_read(folder: Path) -> None:
    """Let the helper read the program folder. Needed only when the app is not under Program Files, where Windows already allows it."""
    dacl, sd, new = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    if adv.GetNamedSecurityInfoW(str(folder), 1, 4, None, None, ctypes.byref(dacl), None, ctypes.byref(sd)):
        raise SandboxError("read permissions")
    try:
        every_app = ctypes.c_void_p()  # "All application packages", which Windows allows to read Program Files
        adv.ConvertStringSidToSidW("S-1-15-2-1", ctypes.byref(every_app))
        if not every_app:
            raise SandboxError("permissions")
        who, rights = _Trustee(None, 0, 0, 5, every_app), w.DWORD()
        if adv.GetEffectiveRightsFromAclW(dacl, ctypes.byref(who), ctypes.byref(rights)) == 0 and rights.value & 0x1200A9 == 0x1200A9:
            return
        entry = _Access(0x1200A9, 1, 3, who)  # read and execute, inherited by files and folders inside
        if adv.SetEntriesInAclW(1, ctypes.byref(entry), dacl, ctypes.byref(new)) or adv.SetNamedSecurityInfoW(str(folder), 1, 4, None, None, new, None):
            raise SandboxError("set permissions")
    finally:
        k32.LocalFree(new)
        k32.LocalFree(sd)


def forget() -> None:
    _sids.clear()
    for n in range(SLOTS):
        uenv.DeleteAppContainerProfile(f"{CONTAINER}{n}")


def _command(role: str) -> tuple[str, list[str], str]:
    """Program, arguments and folder for a helper, both installed and in development."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return exe, [exe, "--role", role], str(Path(exe).parent)
    if built := os.environ.get("RDE_TEST_EXE"):  # development only: test the helpers of the finished program
        return built, [built, "--role", role], str(Path(built).parent)
    root = Path(__file__).resolve().parents[3]
    exe = os.environ.get("RDE_DEV_PYTHON") or str(root / ".devpy" / "python.exe")
    return exe, [exe, "-X", "utf8", "-B", "-s", "-E", str(root / "src" / "helper_main.py"), "--role", role], str(root / "src")


class Helper:
    """A running helper process and its private pipe."""

    def __init__(self, role: str, *, memory_mb: int, cpu_seconds: int | None = None, extra: list[str] | None = None):
        exe, args, cwd = _command(role)
        self.lock = threading.Lock()
        self.process = self.job = None
        with _start_lock:  # one at a time, so a helper can never inherit another helper's pipe
            self.slot = next((n for n in range(SLOTS) if n not in _busy), None)
            if self.slot is None:
                raise SandboxError("too many helpers")
            self._open(role, exe, args, cwd, memory_mb, cpu_seconds, extra)
            _busy.add(self.slot)

    def _open(self, role, exe, args, cwd, memory_mb, cpu_seconds, extra):
        sid = _sid(self.slot)
        sa = _SecAttr(ctypes.sizeof(_SecAttr), None, True)
        pipes = [w.HANDLE() for _ in range(4)]  # child reads 0, we write 1; we read 2, child writes 3
        if not k32.CreatePipe(ctypes.byref(pipes[0]), ctypes.byref(pipes[1]), ctypes.byref(sa), 1 << 20) or \
           not k32.CreatePipe(ctypes.byref(pipes[2]), ctypes.byref(pipes[3]), ctypes.byref(sa), 1 << 20):
            raise SandboxError("pipe")
        k32.SetHandleInformation(pipes[1], 1, 0)
        k32.SetHandleInformation(pipes[2], 1, 0)
        try:
            self._start(exe, [*args, *(extra or []), "--pipe", f"{pipes[0].value},{pipes[3].value}"], cwd, sid, [pipes[0], pipes[3]], memory_mb, cpu_seconds)
        except BaseException:
            for p in pipes:
                k32.CloseHandle(p)
            raise
        k32.CloseHandle(pipes[0])
        k32.CloseHandle(pipes[3])
        rx = os.fdopen(msvcrt.open_osfhandle(pipes[2].value, os.O_RDONLY | os.O_BINARY), "rb", buffering=1 << 16)
        tx = os.fdopen(msvcrt.open_osfhandle(pipes[1].value, os.O_BINARY), "wb", buffering=1 << 16)
        self.chan = Channel(rx, tx)

    def _start(self, exe, args, cwd, sid, inherit, memory_mb, cpu_seconds):
        size = ctypes.c_size_t()
        k32.InitializeProcThreadAttributeList(None, 4, 0, ctypes.byref(size))
        attrs = ctypes.create_string_buffer(size.value)
        if not k32.InitializeProcThreadAttributeList(attrs, 4, 0, ctypes.byref(size)):
            raise SandboxError("attributes")
        caps = _SecCaps(sid, None, 0, 0)
        handles = (w.HANDLE * 2)(*[h.value for h in inherit])
        no_children = w.DWORD(1)
        # No code from network shares or low-trust files, and no legacy plug-ins (input hooks, AppInit DLLs).
        mitigations = ctypes.c_uint64((1 << 52) | (1 << 56) | (1 << 32))
        for key, val in ((0x20009, caps), (0x20002, handles), (0x2000E, no_children), (0x20007, mitigations)):
            if not k32.UpdateProcThreadAttribute(attrs, 0, key, ctypes.byref(val), ctypes.sizeof(val), None, None):
                raise SandboxError(f"attribute {key:#x}")
        si = _Startup()
        si.cb = ctypes.sizeof(_Startup)
        si.attrs = ctypes.cast(attrs, w.LPVOID)
        root = os.environ.get("SystemRoot", r"C:\Windows")
        # A fresh, tiny environment: no user name, no profile path, no keys from the parent.
        env = {"SystemRoot": root, "windir": root, "SystemDrive": root[:2], "PATH": rf"{root}\System32", "OMP_WAIT_POLICY": "PASSIVE"}
        if local := os.environ.get("LOCALAPPDATA"):  # Windows requires this and points it at the helper's own empty folder
            env["LOCALAPPDATA"] = local
        block = ctypes.create_unicode_buffer("".join(f"{k}={v}\0" for k, v in sorted(env.items())) + "\0")
        pi = _ProcInfo()
        cmd = ctypes.create_unicode_buffer(" ".join(f'"{a}"' for a in args))
        flags = 0x00080000 | 0x00000400 | 0x00000008 | 0x4  # extended info, unicode environment, no console at all, suspended
        ok = k32.CreateProcessW(exe, cmd, None, None, True, flags, block, cwd, ctypes.byref(si), ctypes.byref(pi))
        err = ctypes.get_last_error()
        k32.DeleteProcThreadAttributeList(attrs)
        if not ok:
            raise SandboxError(f"start {err}")
        self.process, self.pid = pi.process, pi.pid
        try:
            self._limit(pi.process, memory_mb, cpu_seconds)
        except SandboxError:
            k32.TerminateProcess(pi.process, 1)
            k32.CloseHandle(pi.thread)
            self._close()
            raise
        k32.ResumeThread(pi.thread)
        k32.CloseHandle(pi.thread)

    def _limit(self, process, memory_mb, cpu_seconds):
        self.job = k32.CreateJobObjectW(None, None)
        lim = _Limits()
        lim.flags = 0x2000 | 0x400 | 0x8 | 0x100  # end with the parent, no crash dialog, one process, memory cap
        lim.active, lim.proc_mem = 1, memory_mb << 20
        if cpu_seconds:
            lim.flags |= 0x2
            lim.proc_time = cpu_seconds * 10_000_000
        ui = w.DWORD(0xFF)  # no clipboard, no other windows, no desktop changes, no shutdown
        if not self.job or not k32.SetInformationJobObject(self.job, 9, ctypes.byref(lim), ctypes.sizeof(lim)) or \
           not k32.SetInformationJobObject(self.job, 4, ctypes.byref(ui), 4) or not k32.AssignProcessToJobObject(self.job, process):
            raise SandboxError("limits")

    def alive(self) -> bool:
        with self.lock:
            return bool(self.process) and k32.WaitForSingleObject(self.process, 0) == 0x102

    def kill(self) -> None:
        with self.lock:
            if self.process:
                k32.TerminateProcess(self.process, 1)

    def close(self, wait_ms: int = 2000) -> int | None:
        """Wait briefly for a clean exit, then make sure it is gone. Returns the exit code."""
        with self.lock:
            if not self.process:
                return None
            if k32.WaitForSingleObject(self.process, wait_ms) != 0:
                k32.TerminateProcess(self.process, 1)
                k32.WaitForSingleObject(self.process, 5000)
            code = w.DWORD()
            k32.GetExitCodeProcess(self.process, ctypes.byref(code))
            self.chan.close()
            self._close()
            return code.value

    def _close(self):
        for h in (self.process, self.job):
            if h:
                k32.CloseHandle(h)
        self.process = self.job = None
        _busy.discard(self.slot)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close(0)
