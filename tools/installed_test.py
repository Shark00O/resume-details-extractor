"""Uses the installed app like a person would, on a separate invisible desktop, and watches it the whole time.

Usage: installed_test.py EXE FOLDER OUT [--kill-at N]     EXE is the installed program, FOLDER the resumes, OUT a folder for the report and pictures.
Watches for: network connections, freezes (how long the window takes to answer Windows), memory, and unexpected exits.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

DESK = "rde_test"
u32, k32, adv, g32 = (ctypes.WinDLL(x, use_last_error=True) for x in ("user32", "kernel32", "advapi32", "gdi32"))


def on_hidden_desktop(args: list[str]) -> int:
    """Start ourselves again on a new desktop that also lets AppContainer helpers in, and wait."""
    class SA(ctypes.Structure):
        _fields_ = [("n", w.DWORD), ("sd", w.LPVOID), ("inherit", w.BOOL)]
    sd = w.LPVOID()
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW("D:(A;;GA;;;WD)(A;;GA;;;AC)S:(ML;;NW;;;LW)", 1, ctypes.byref(sd), None)
    u32.CreateDesktopW.restype = w.HANDLE
    sa = SA(ctypes.sizeof(SA), sd, False)
    if not u32.CreateDesktopW(DESK, None, None, 0, 0x10000000, ctypes.byref(sa)):
        raise ctypes.WinError(ctypes.get_last_error())
    si = subprocess.STARTUPINFO()
    si.lpDesktop = f"winsta0\\{DESK}"

    class STARTUPINFO(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desk", w.LPWSTR), ("title", w.LPWSTR), *[(f"x{i}", w.DWORD) for i in range(8)], ("show", w.WORD), ("r2n", w.WORD), ("r2", w.LPVOID), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE)]

    class PI(ctypes.Structure):
        _fields_ = [("p", w.HANDLE), ("t", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]
    s, p = STARTUPINFO(), PI()
    s.cb, s.desk = ctypes.sizeof(STARTUPINFO), f"winsta0\\{DESK}"
    cmd = subprocess.list2cmdline([sys.executable, __file__, "--driver", *args])
    if not k32.CreateProcessW(None, ctypes.create_unicode_buffer(cmd), None, None, False, 0x08000000, None, None, ctypes.byref(s), ctypes.byref(p)):
        raise ctypes.WinError(ctypes.get_last_error())
    k32.WaitForSingleObject(w.HANDLE(p.p), 0xFFFFFFFF)
    code = w.DWORD()
    k32.GetExitCodeProcess(w.HANDLE(p.p), ctypes.byref(code))
    return code.value


class Watch:
    def __init__(self, pid: int, hwnd: int):
        import psutil
        self.ps, self.root, self.hwnd = psutil, psutil.Process(pid), hwnd
        self.conns: set = set()
        self.peak = {"window": 0, "engine": 0, "reader": 0, "all": 0}
        self.slow: list[tuple[float, float]] = []
        self.checks = self.pings = 0
        self.t0, self.halt = time.monotonic(), threading.Event()
        self.threads = [threading.Thread(target=f, daemon=True) for f in (self._net, self._ping)]
        for t in self.threads:
            t.start()

    def _net(self):
        while not self.halt.wait(0.15):
            total = 0
            try:
                for p in [self.root, *self.root.children(recursive=True)]:
                    try:
                        self.conns |= {(p.name(), c.status, str(c.laddr), str(c.raddr)) for c in p.net_connections("all")}
                        cl = p.cmdline()
                        role = cl[cl.index("--role") + 1] if "--role" in cl else "window"
                        m = p.memory_info().private >> 20
                        self.peak[role] = max(self.peak.get(role, 0), m)
                        total += m
                    except (self.ps.Error, ValueError):
                        continue
            except self.ps.Error:
                return
            self.checks += 1
            self.peak["all"] = max(self.peak["all"], total)

    def _ping(self):
        out = ctypes.c_size_t()
        while not self.halt.wait(0.05):
            t = time.perf_counter()
            u32.SendMessageTimeoutW(w.HWND(self.hwnd), 0, 0, 0, 0, 20000, ctypes.byref(out))
            d = time.perf_counter() - t
            self.pings += 1
            if d > 0.2:
                self.slow.append((round(time.monotonic() - self.t0, 1), round(d, 2)))

    def report(self) -> dict:
        self.halt.set()
        return {"network_connections": sorted(map(str, self.conns)), "network_checks": self.checks, "window_checks": self.pings, "slowest_answer_s": max((d for _, d in self.slow), default=0.2), "answers_over_0.2s": len(self.slow),
                "answers_over_1s": [x for x in self.slow if x[1] > 1], "peak_private_mb": self.peak}


def windows(pid: int) -> list[int]:
    out = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cb(h, _):
        p = w.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h) and u32.GetWindowTextLengthW(h):
            out.append(h)
        return True
    u32.EnumDesktopWindows(None, cb, 0)
    return out


def picture(hwnd: int, path: Path) -> None:
    import win32gui
    import win32ui
    from PIL import Image
    x0, y0, x1, y1 = win32gui.GetWindowRect(hwnd)
    dc = win32gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(dc)
    mem, bmp = src.CreateCompatibleDC(), win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(src, x1 - x0, y1 - y0)
    mem.SelectObject(bmp)
    u32.PrintWindow(w.HWND(hwnd), w.HDC(mem.GetSafeHdc()), 2)
    i = bmp.GetInfo()
    Image.frombuffer("RGB", (i["bmWidth"], i["bmHeight"]), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1).save(path)
    win32gui.DeleteObject(bmp.GetHandle()); mem.DeleteDC(); src.DeleteDC(); win32gui.ReleaseDC(hwnd, dc)


class Person:
    """Starts the app and presses its buttons through Windows' accessibility interface."""

    def __init__(self, exe: str, out: Path, log):
        self.exe, self.out, self.log = exe, out, log
        self.start()

    def start(self):
        from pywinauto import Application
        t = time.perf_counter()
        self.p = subprocess.Popen([self.exe])
        while not (h := windows(self.p.pid)):
            time.sleep(0.01)
            if time.perf_counter() - t > 60:
                raise RuntimeError("no window")
        self.opened = round(time.perf_counter() - t, 2)
        self.hwnd = h[0]
        self.app = Application(backend="uia").connect(process=self.p.pid)
        self.win = self.app.window(handle=self.hwnd)
        self.watch = Watch(self.p.pid, self.hwnd)
        self.log(f"window open after {self.opened} s")

    def find(self, start: str):
        for b in self.win.descendants(control_type="Button"):
            if b.window_text().startswith(start) and b.is_enabled() and b.is_visible():
                return b
        return None

    def press(self, start: str, secs: float = 60):
        end = time.time() + secs
        while time.time() < end:
            if b := self.find(start):
                self.log(f"press: {b.window_text()}")
                b.invoke()
                return
            if self.p.poll() is not None:
                raise RuntimeError(f"the app ended by itself, code {self.p.returncode}")
            time.sleep(0.3)
        raise RuntimeError(f"no button {start!r}")

    def says(self) -> str:
        return " | ".join(x.window_text() for x in self.win.descendants(control_type="Text") if x.is_visible() and x.window_text())

    def dialog(self, value: str, ok: str):
        """Fill in one of Windows' own file dialogs."""
        end = time.time() + 30
        while time.time() < end:
            for d in self.win.children(control_type="Window"):
                e = [x for x in d.descendants(control_type="Edit") if x.element_info.automation_id in ("1152", "1001", "1148")]
                b = [x for x in d.descendants(control_type="Button") if x.window_text().replace("&", "") == ok]
                if e and b:
                    e[0].set_edit_text(value)
                    time.sleep(0.4)
                    b[-1].invoke()
                    return
            time.sleep(0.3)
        raise RuntimeError("the file dialog did not appear")

    def snap(self, name: str):
        picture(self.hwnd, self.out / f"{name}.png")


def driver(a) -> None:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = open(out / "log.txt", "w", encoding="utf-8")
    t0 = time.monotonic()

    def log(x):
        f.write(f"{time.monotonic() - t0:8.1f}  {x}\n")
        f.flush()
    rep: dict = {}
    try:
        me = Person(a.exe, out, log)
        rep["opens_in_s"] = me.opened
        me.press("Start a new batch")
        me.press("Choose a folder")
        me.dialog(str(Path(a.folder).resolve()), "Select Folder")
        me.press("Read ", 600)
        t = time.monotonic()
        split = killed = False
        last = ""
        while True:
            time.sleep(2)
            if me.p.poll() is not None:
                raise RuntimeError(f"the app ended by itself, code {me.p.returncode}")
            s = me.says()
            now = next((x for x in s.split(" | ") if " of " in x or x in ("Finished", "Stopped", "Paused") or "AI model" in x), "")
            if now != last:
                log(now)
                last = now
            if not split and me.find("Continue with") or (not split and "Check where each resume starts" in s):
                rep["reading_s"] = round(time.monotonic() - t, 1)
                me.snap("split")
                me.press("Continue")
                split, t = True, time.monotonic()
            if a.kill_at and not killed and now.startswith("Finding the details:") and int(now.split(":")[1].split(" of ")[0].replace(",", "")) >= a.kill_at:
                log("ending the app without warning, as in a crash")
                rep["before_kill"] = me.watch.report()
                me.p.kill()
                me.p.wait()
                time.sleep(2)
                me.start()
                killed = True
                me.press("Continue it")
            if "Finished" in s and "All done" in s:
                break
            if "Something went wrong" in s or "stopped unexpectedly" in s:
                raise RuntimeError("error on screen: " + s[:400])
        rep["extracting_s"] = round(time.monotonic() - t, 1)
        me.snap("done")
        me.press("See results")
        time.sleep(4)
        me.snap("results")
        me.press("Export to Excel")
        time.sleep(1)
        me.press("Save Excel file")
        me.dialog(str(out.resolve() / "export.xlsx"), "Save")
        end = time.time() + 120
        while "Saved as" not in me.says() and time.time() < end:
            time.sleep(0.5)
        log(next((x for x in me.says().split(" | ") if "Saved as" in x), "export not confirmed"))
        me.snap("export")
        rep |= me.watch.report()
        u32.PostMessageW(w.HWND(me.hwnd), 0x10, 0, 0)
        rep["exit_code"] = me.p.wait(60)
        rep["ok"] = True
    except BaseException as e:
        rep |= {"ok": False, "problem": f"{type(e).__name__}: {e}"}
        log(rep["problem"])
        try:
            me.snap("problem")
            rep |= me.watch.report()
            me.p.kill()
        except Exception as e2:
            log(repr(e2))
    (out / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    f.close()


def resume_driver(a) -> None:
    """After a crash and an update: open, continue the batch, stop it politely, export, close."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f, t0, rep = open(out / "log.txt", "w", encoding="utf-8"), time.monotonic(), {}

    def log(x):
        f.write(f"{time.monotonic() - t0:8.1f}  {x}\n")
        f.flush()
    try:
        me = Person(a.exe, out, log)
        rep["opens_in_s"] = me.opened
        time.sleep(1)
        me.snap("welcome-after-crash")
        me.press("Continue it")
        end, first, now = time.time() + 240, None, ""
        while time.time() < end:
            time.sleep(1)
            now = next((x for x in me.says().split(" | ") if x.startswith("Finding the details:")), "")
            if now and first is None:
                first = now
                log("first progress: " + now)
            if now and int(now.split(":")[1].split(" of ")[0].replace(",", "")) >= 6:
                break
        rep["continued"] = [first, now]
        me.press("Stop")
        time.sleep(1)
        d = [b for w_ in me.app.windows() for b in w_.descendants(control_type="Button") if b.window_text() == "Stop"]
        d[0 if len(d) == 1 else -1].invoke()
        end = time.time() + 60
        while "Processing is stopped" not in me.says() and time.time() < end:
            time.sleep(0.5)
        log("stopped: " + str("Processing is stopped" in me.says()))
        me.snap("stopped")
        me.press("See results so far")
        time.sleep(4)
        me.snap("results")
        me.press("Export to Excel")
        time.sleep(1)
        me.press("Save Excel file")
        me.dialog(str(out.resolve() / "export.xlsx"), "Save")
        end = time.time() + 120
        while "Saved as" not in me.says() and time.time() < end:
            time.sleep(0.5)
        rep |= me.watch.report()
        u32.PostMessageW(w.HWND(me.hwnd), 0x10, 0, 0)
        rep["exit_code"] = me.p.wait(60)
        rep["ok"] = (out / "export.xlsx").exists() and rep["exit_code"] == 0
    except BaseException as e:
        rep |= {"ok": False, "problem": f"{type(e).__name__}: {e}"}
        log(rep["problem"])
        try:
            me.snap("problem")
            me.p.kill()
        except Exception as e2:
            log(repr(e2))
    (out / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    f.close()


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("exe"); a.add_argument("folder"); a.add_argument("out"); a.add_argument("--kill-at", type=int, default=0); a.add_argument("--driver", action="store_true"); a.add_argument("--resume", action="store_true")
    z = a.parse_args()
    if z.driver:
        resume_driver(z) if z.resume else driver(z)
    else:
        on_hidden_desktop([x for x in sys.argv[1:]])
        r = json.loads((Path(z.out) / "report.json").read_text(encoding="utf-8"))
        print(json.dumps(r, indent=1))
        sys.exit(not r["ok"])
