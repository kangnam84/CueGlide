"""Move, resize and pin the HUD's own window (mini mode).

    wm = get_window_manager()
    area = wm.get_work_area((x, y))                 # (l, t, r, b) of that monitor, taskbar excluded
    x, y, w, h = clamp_bounds((x, y, 420, 150), area)
    wm.set_window_bounds(hwnd, x, y, w, h, pids={edge_pid})
    wm.set_topmost(hwnd, True, pids={edge_pid})

Safety: every mutating call accepts ``pids``. When given, the window's owning
process must be in that set, otherwise ``PermissionError`` - this is how the
server guarantees it only ever resizes the window it launched. Coordinates are
physical pixels on Windows (the calling thread should be per-monitor DPI aware,
as ``overlay.Win32.set_thread_dpi_aware`` does). macOS is a stub with the same
API that raises ``PlatformUnavailable('window')``.
"""
from __future__ import annotations

import math

from .base import PlatformUnavailable, platform_key

MIN_W, MIN_H, MAX_SIDE = 200, 100, 16384

SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0004, 0x0010
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
MONITOR_DEFAULTTONEAREST = 2
SW_RESTORE = 9


def _int(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(v)
    return int(round(v))


def clamp_bounds(bounds, work_area, *, min_size=(MIN_W, MIN_H)):
    """Fit ``(x, y, w, h)`` inside ``work_area`` ``(l, t, r, b)``.

    Size shrinks to the work area if needed (never below ``min_size`` unless
    the area itself is smaller); position is pushed back fully on-screen.
    Works with negative (left/top) monitors.
    """
    x, y, w, h = (_int(v) for v in bounds)
    l, t, r, b = (_int(v) for v in work_area)
    if r <= l or b <= t:
        raise ValueError(work_area)
    aw, ah = r - l, b - t
    w = min(max(w, min(min_size[0], aw)), aw)
    h = min(max(h, min(min_size[1], ah)), ah)
    x = min(max(x, l), r - w)
    y = min(max(y, t), b - h)
    return x, y, w, h


class WindowManager:
    """Platform-neutral interface (also documents the API for CORE)."""

    def set_window_bounds(self, hwnd, x, y, w, h, *, pids=None) -> None: raise NotImplementedError
    def get_window_bounds(self, hwnd) -> tuple: raise NotImplementedError
    def set_topmost(self, hwnd, on: bool, *, pids=None) -> None: raise NotImplementedError
    def get_work_area(self, point) -> tuple: raise NotImplementedError
    def window_pid(self, hwnd) -> int: raise NotImplementedError
    def find_windows(self, title, pids) -> list: raise NotImplementedError


class Win32Api:  # pragma: no cover - thin ctypes binding, exercised only on real Windows
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        u = c.WinDLL("user32", use_last_error=True)
        sig = {
            "SetWindowPos": ([w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT], w.BOOL),
            "GetWindowRect": ([w.HWND, c.POINTER(w.RECT)], w.BOOL),
            "MonitorFromPoint": ([w.POINT, w.DWORD], w.HMONITOR),
            "GetMonitorInfoW": ([w.HMONITOR, c.c_void_p], w.BOOL),
            "GetWindowThreadProcessId": ([w.HWND, c.POINTER(w.DWORD)], w.DWORD),
            "IsWindow": ([w.HWND], w.BOOL),
            "IsZoomed": ([w.HWND], w.BOOL),
            "IsIconic": ([w.HWND], w.BOOL),
            "ShowWindow": ([w.HWND, c.c_int], w.BOOL),
            "GetWindowTextLengthW": ([w.HWND], c.c_int),
            "GetWindowTextW": ([w.HWND, w.LPWSTR, c.c_int], c.c_int),
            "IsWindowVisible": ([w.HWND], w.BOOL),
        }
        for name, (args, res) in sig.items():
            fn = getattr(u, name)
            fn.argtypes, fn.restype = args, res
        self.EnumProc = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        u.EnumWindows.argtypes, u.EnumWindows.restype = [self.EnumProc, w.LPARAM], w.BOOL
        self.u = u

    def _check(self, ok):
        if not ok:
            raise OSError(self.c.get_last_error(), "user32 call failed")

    def is_window(self, hwnd): return bool(self.u.IsWindow(hwnd))

    def pid(self, hwnd):
        p = self.w.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, self.c.byref(p))
        return int(p.value)

    def restore_if_needed(self, hwnd):
        if self.u.IsZoomed(hwnd) or self.u.IsIconic(hwnd):
            self.u.ShowWindow(hwnd, SW_RESTORE)

    def set_pos(self, hwnd, after, x, y, w, h, flags):
        self._check(self.u.SetWindowPos(hwnd, after, x, y, w, h, flags))

    def rect(self, hwnd):
        r = self.w.RECT()
        self._check(self.u.GetWindowRect(hwnd, self.c.byref(r)))
        return (r.left, r.top, r.right, r.bottom)

    def work_area(self, x, y):
        c, w = self.c, self.w

        class MONITORINFO(c.Structure):
            _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]

        mon = self.u.MonitorFromPoint(w.POINT(x, y), MONITOR_DEFAULTTONEAREST)
        info = MONITORINFO(cbSize=c.sizeof(MONITORINFO))
        self._check(mon and self.u.GetMonitorInfoW(mon, c.byref(info)))
        r = info.rcWork
        return (r.left, r.top, r.right, r.bottom)

    def title(self, hwnd):
        n = self.u.GetWindowTextLengthW(hwnd)
        buf = self.c.create_unicode_buffer(n + 1)
        self.u.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def windows(self):
        out = []

        def cb(h, _):
            if self.u.IsWindowVisible(h):
                out.append(int(h))
            return True
        self.u.EnumWindows(self.EnumProc(cb), 0)
        return out


class Win32WindowManager(WindowManager):
    """``SetWindowPos`` / ``MonitorFromPoint`` implementation; ``api`` is injectable."""

    def __init__(self, api=None):
        self._api = api

    @property
    def api(self):
        if self._api is None:
            self._api = Win32Api()
        return self._api

    def _guard(self, hwnd, pids):
        hwnd = _int(hwnd)
        if hwnd <= 0 or not self.api.is_window(hwnd):
            raise ValueError(hwnd)
        if pids is not None and self.api.pid(hwnd) not in set(pids):
            raise PermissionError("not our window")
        return hwnd

    def set_window_bounds(self, hwnd, x, y, w, h, *, pids=None):
        hwnd = self._guard(hwnd, pids)
        x, y, w, h = (_int(v) for v in (x, y, w, h))
        if not (MIN_W <= w <= MAX_SIDE and MIN_H <= h <= MAX_SIDE):
            raise ValueError((w, h))
        self.api.restore_if_needed(hwnd)  # a maximised window ignores the new size
        self.api.set_pos(hwnd, 0, x, y, w, h, SWP_NOZORDER | SWP_NOACTIVATE)

    def get_window_bounds(self, hwnd):
        l, t, r, b = self.api.rect(self._guard(hwnd, None))
        return (l, t, r - l, b - t)

    def set_topmost(self, hwnd, on, *, pids=None):
        if not isinstance(on, bool):
            raise ValueError(on)
        hwnd = self._guard(hwnd, pids)
        self.api.set_pos(hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST, 0, 0, 0, 0,
                         SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def get_work_area(self, point):
        x, y = (_int(v) for v in point)
        return tuple(self.api.work_area(x, y))

    def window_pid(self, hwnd):
        return self.api.pid(self._guard(hwnd, None))

    def find_windows(self, title, pids):
        """Visible top-level windows with exactly ``title`` owned by one of ``pids``."""
        pids = set(pids or ())
        return [h for h in self.api.windows() if self.api.pid(h) in pids and self.api.title(h) == title]


class MacWindowManager(WindowManager):
    """Same API; not implemented yet (would use AXPosition/AXSize + NSScreen.visibleFrame)."""

    def _no(self, *a, **k):
        raise PlatformUnavailable("window")

    set_window_bounds = get_window_bounds = set_topmost = get_work_area = window_pid = find_windows = _no


def get_window_manager(system=None, **kw):
    key = platform_key(system)
    if key == "win32":
        return Win32WindowManager(**kw)
    if key == "darwin":
        return MacWindowManager()
    raise PlatformUnavailable("platform")
