"""Remember the last foreground window that is not the HUD itself.

When the user clicks the HUD to type "여기 눌러", the HUD browser window becomes
the foreground. The agent needs the window that was in front *before* that.

    tracker = get_foreground_tracker(lambda: set(server.window_pids) | {os.getpid()}).start()
    desktop.previous_foreground_hwnd = tracker.previous_foreground_hwnd
    ...
    tracker.stop()

``exclude_pids`` is a callable evaluated on every observation *and* every
query, so HUD browser pids learned later are honoured retroactively. If it
raises, nothing is recorded/returned (fail closed). A plain iterable is also
accepted. Our own pid is always excluded.

Windows: ``SetWinEventHook(EVENT_SYSTEM_FOREGROUND)`` (out-of-context) on a
background thread with its own message loop; if the hook cannot be installed it
falls back to polling ``GetForegroundWindow`` every 250 ms. Windows owned by
our own process or by ``exclude_pids``, shell surfaces (desktop, taskbar,
Alt+Tab) and invisible windows are ignored. macOS: stub, always ``None``.
"""
from __future__ import annotations

import collections
import os
import threading
import time

from .base import platform_key

EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002
GA_ROOT = 2
WM_QUIT = 0x0012
POLL_SECONDS = 0.25
# Desktop, taskbar, Alt+Tab, Start/Search hosts: never a "previous app".
SHELL_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                           "MultitaskingViewFrame", "XamlExplorerHostIslandWindow", "ForegroundStaging",
                           "Windows.UI.Core.CoreWindow"})
HISTORY = 8


class ForegroundTracker:
    def __init__(self, api=None, *, exclude_pids=(), own_pid=None, clock=time.monotonic,
                 interval=POLL_SECONDS, use_hook=True):
        self._api, self.clock, self.interval, self.use_hook = api, clock, interval, use_hook
        self.own_pid = os.getpid() if own_pid is None else own_pid
        self._exclude = exclude_pids if callable(exclude_pids) else frozenset(exclude_pids or ())
        self._lock = threading.Lock()
        self._history = collections.deque(maxlen=HISTORY)  # (hwnd, pid, at), newest last
        self._stop = threading.Event()
        self._thread = None
        self.mode = None  # "hook" | "poll" once started

    @property
    def api(self):
        if self._api is None:
            self._api = Win32ForegroundApi()
        return self._api

    # ---- configuration ------------------------------------------------------------
    def set_exclude_pids(self, pids) -> None:
        with self._lock:
            self._exclude = pids if callable(pids) else frozenset(pids or ())

    def _excluded_set(self):
        source = self._exclude
        pids = source() if callable(source) else source  # may raise -> caller fails closed
        return set(pids or ()) | {self.own_pid}

    # ---- recording ----------------------------------------------------------------
    def observe(self, hwnd) -> bool:
        """Record ``hwnd`` (any window; its top-level root is used). True if recorded."""
        if not hwnd:
            return False
        try:
            api = self.api
            root = api.root(hwnd) or hwnd
            if not api.is_window(root) or not api.visible(root):
                return False
            if api.class_name(root) in SHELL_CLASSES:
                return False
            pid = api.pid(root)
            if not pid or pid in self._excluded_set():
                return False
            with self._lock:
                if self._history and self._history[-1][0] == root:
                    self._history.pop()
                self._history.append((int(root), pid, self.clock()))
            return True
        except Exception:  # a dying window must never kill the tracker thread
            return False

    def last(self):
        """``{"hwnd", "pid", "at"}`` of the newest still-valid record, or None."""
        with self._lock:
            rows = list(self._history)
        try:
            excluded = self._excluded_set()
        except Exception:
            return None
        for hwnd, pid, at in reversed(rows):
            try:
                # re-check: the window may be gone, reused, or its pid newly excluded
                if self.api.is_window(hwnd) and self.api.pid(hwnd) == pid and pid not in excluded:
                    return {"hwnd": hwnd, "pid": pid, "at": at}
            except Exception:
                continue
        return None

    def previous_foreground_hwnd(self):
        row = self.last()
        return row["hwnd"] if row else None

    # ---- thread -------------------------------------------------------------------
    def start(self):
        if self._thread is not None:
            return self
        self._stop.clear()
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), name="dokkaebi-foreground", daemon=True)
        self._thread.start()
        ready.wait(2.0)
        return self

    def _run(self, ready):
        try:
            self.observe(self.api.foreground())
        except Exception:
            pass
        if self.use_hook:
            try:
                self.mode = "hook"
                self.api.run_hook(self.observe, ready, self._stop)  # blocks until stop_hook()
                return
            except Exception:
                if self._stop.is_set():
                    return
        self.mode = "poll"
        ready.set()
        while not self._stop.is_set():
            try:
                self.observe(self.api.foreground())
            except Exception:
                pass
            self._stop.wait(self.interval)

    def stop(self, timeout=2.0) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is None:
            return
        if self.mode == "hook":
            try:
                self.api.stop_hook()
            except Exception:
                pass
        thread.join(timeout)


class NullForegroundTracker:
    """macOS / other: same API, nothing tracked (UNIMPLEMENTED)."""

    mode = None

    def start(self): return self
    def stop(self, timeout=2.0): pass
    def set_exclude_pids(self, pids): pass
    def observe(self, hwnd): return False
    def last(self): return None
    def previous_foreground_hwnd(self): return None


class Win32ForegroundApi:  # pragma: no cover - ctypes binding, smoke-tested on real Windows only
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        u = c.WinDLL("user32", use_last_error=True)
        k = c.WinDLL("kernel32", use_last_error=True)
        self.Proc = c.WINFUNCTYPE(None, w.HANDLE, w.DWORD, w.HWND, w.LONG, w.LONG, w.DWORD, w.DWORD)
        sig = {
            "GetForegroundWindow": ([], w.HWND),
            "GetAncestor": ([w.HWND, w.UINT], w.HWND),
            "IsWindow": ([w.HWND], w.BOOL),
            "IsWindowVisible": ([w.HWND], w.BOOL),
            "GetClassNameW": ([w.HWND, w.LPWSTR, c.c_int], c.c_int),
            "GetWindowThreadProcessId": ([w.HWND, c.POINTER(w.DWORD)], w.DWORD),
            "SetWinEventHook": ([w.DWORD, w.DWORD, w.HMODULE, self.Proc, w.DWORD, w.DWORD, w.DWORD], w.HANDLE),
            "UnhookWinEvent": ([w.HANDLE], w.BOOL),
            "GetMessageW": ([c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT], w.BOOL),
            "TranslateMessage": ([c.POINTER(w.MSG)], w.BOOL),
            "DispatchMessageW": ([c.POINTER(w.MSG)], c.c_ssize_t),
            "PostThreadMessageW": ([w.DWORD, w.UINT, w.WPARAM, w.LPARAM], w.BOOL),
        }
        for name, (args, res) in sig.items():
            fn = getattr(u, name)
            fn.argtypes, fn.restype = args, res
        k.GetCurrentThreadId.restype = w.DWORD
        self.u, self.k = u, k
        self._tid = None

    def foreground(self): return self.u.GetForegroundWindow() or 0
    def root(self, h): return self.u.GetAncestor(h, GA_ROOT) or 0
    def is_window(self, h): return bool(self.u.IsWindow(h))
    def visible(self, h): return bool(self.u.IsWindowVisible(h))

    def class_name(self, h):
        buf = self.c.create_unicode_buffer(256)
        self.u.GetClassNameW(h, buf, 256)
        return buf.value

    def pid(self, h):
        p = self.w.DWORD()
        self.u.GetWindowThreadProcessId(h, self.c.byref(p))
        return int(p.value)

    def run_hook(self, observe, ready, stop):
        def cb(hook, event, hwnd, obj, child, thread, at):
            if event == EVENT_SYSTEM_FOREGROUND and obj == 0:
                observe(hwnd)
        proc = self.Proc(cb)  # keep a reference for the hook's lifetime
        self._tid = self.k.GetCurrentThreadId()
        hook = self.u.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, None, proc, 0, 0,
                                      WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS)
        if not hook:
            self._tid = None
            raise OSError("SetWinEventHook failed")
        ready.set()
        try:
            msg = self.w.MSG()
            while not stop.is_set() and self.u.GetMessageW(self.c.byref(msg), None, 0, 0) > 0:
                self.u.TranslateMessage(self.c.byref(msg))
                self.u.DispatchMessageW(self.c.byref(msg))
        finally:
            self.u.UnhookWinEvent(hook)
            self._tid = None
            del proc

    def stop_hook(self):
        if self._tid:
            self.u.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)


def get_foreground_tracker(exclude_pids=None, *, system=None, **kw):
    """Unstarted tracker for ``system`` (default: this OS); call ``.start()``."""
    if platform_key(system) == "win32":
        return ForegroundTracker(exclude_pids=exclude_pids or (), **kw)
    return NullForegroundTracker()
