"""Windows live tests only. Call on the Tk thread after focusing the entry
and draining events. Pump Tk and verify the result between separate calls.
Neither helper takes focus, blocks system input, or retries a partial send.
"""

import ctypes as c
import os
import time
import tkinter as tk
from ctypes import wintypes as w
from threading import Lock, get_native_id


class _Keyboard(c.Structure):
    _fields_ = [
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class _Mouse(c.Structure):
    # INPUT's union must have the native MOUSEINPUT size even for keyboards.
    _fields_ = [
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("data", w.DWORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class _Payload(c.Union):
    _fields_ = [("keyboard", _Keyboard), ("mouse", _Mouse)]


class _Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("payload", _Payload)]


class _LastInput(c.Structure):
    _fields_ = [("size", w.UINT), ("tick", w.DWORD)]


_user = c.WinDLL("user32", use_last_error=True)
_user.GetForegroundWindow.restype = w.HWND
_user.GetFocus.restype = w.HWND
_user.GetAncestor.argtypes = [w.HWND, w.UINT]
_user.GetAncestor.restype = w.HWND
_user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
_user.GetWindowThreadProcessId.restype = w.DWORD
_user.IsChild.argtypes = [w.HWND, w.HWND]
_user.GetAsyncKeyState.restype = c.c_short
_user.GetQueueStatus.restype = w.DWORD
_user.SendInput.argtypes = [w.UINT, c.POINTER(_Input), c.c_int]
_user.SendInput.restype = w.UINT
_lock = Lock()
_KEYUP = 0x02
_UNICODE = 0x04
_QS_INPUT = 0x0407


def _owned(hwnd):
    pid = w.DWORD()
    thread = _user.GetWindowThreadProcessId(hwnd, c.byref(pid))
    return thread == get_native_id() and pid.value == os.getpid()


def _check(entry):
    if not isinstance(entry, (tk.Entry, tk.Text)) or not entry.winfo_exists():
        raise RuntimeError("Expected a live Tk entry")
    top = entry.winfo_toplevel()
    if (
        not top.title().startswith("도깨비 · ")
        or not entry.winfo_viewable()
        or str(entry.cget("state")) != "normal"
        or entry.focus_get() is not entry
        or entry.grab_current() is not None
    ):
        raise RuntimeError("Dokkaebi entry is not ready for keyboard input")

    field = entry.winfo_id()
    root = _user.GetAncestor(top.winfo_id(), 2)  # GA_ROOT, Tk's native wrapper
    focus = _user.GetFocus()
    if (
        not root
        or not focus
        or not all(_owned(hwnd) for hwnd in (root, focus, field))
        or _user.GetAncestor(field, 2) != root
        or _user.GetAncestor(focus, 2) != root
        or (focus != field and not _user.IsChild(focus, field))
        or _user.GetForegroundWindow() != root
    ):
        raise RuntimeError(
            f"Keyboard focus mismatch (owned={all(_owned(h) for h in (root, focus, field))}, foreground={_user.GetForegroundWindow() == root}, field={_user.GetAncestor(field, 2) == root}, focus={_user.GetAncestor(focus, 2) == root}, nested={bool(_user.IsChild(focus, field))})"
        )

    last = _LastInput(c.sizeof(_LastInput))
    point = w.POINT()
    if (
        not _user.GetCursorPos(c.byref(point))
        or any(_user.GetAsyncKeyState(key) & 0x8000 for key in range(1, 255))
        or _user.GetQueueStatus(_QS_INPUT) >> 16
        or not _user.GetLastInputInfo(c.byref(last))
    ):
        raise RuntimeError("Input busy or unavailable")
    return root, focus, field, last.tick, point.x, point.y


def _send(entry, events):
    batch = (_Input * len(events))(*events)
    if not _lock.acquire(blocking=False):
        raise RuntimeError("Keyboard test already active")
    try:
        before = _check(entry)
        time.sleep(0.05)
        if (
            _check(entry) != before
            or _user.GetFocus() != before[1]
            or _user.GetForegroundWindow() != before[0]
        ):
            raise RuntimeError("Input or focus changed during preflight")
        # SendInput is global. Keep the final check next to a single batch.
        sent = _user.SendInput(len(batch), batch, c.sizeof(_Input))
        if sent != len(batch):
            raise RuntimeError(
                f"Sent {sent}/{len(batch)} events. Stop and inspect key state"
            )
        if _user.GetForegroundWindow() != before[0] or _user.GetFocus() != before[1]:
            raise RuntimeError(
                "Focus changed during delivery. Verify manually, do not retry"
            )
    finally:
        _lock.release()


def _key(vk, scan=0, flags=0):
    return _Input(1, _Payload(keyboard=_Keyboard(vk, scan, flags)))


def type_text(entry, text):
    """Send a short printable test string without control keys or clipboard use."""
    if not isinstance(text, str) or not 1 <= len(text) <= 512 or not text.isprintable():
        raise ValueError("Expected 1-512 printable characters")
    data = text.encode("utf-16-le")
    events = []
    for i in range(0, len(data), 2):
        unit = data[i] | (data[i + 1] << 8)
        events.extend((_key(0, unit, _UNICODE), _key(0, unit, _UNICODE | _KEYUP)))
    _send(entry, events)


def enter(entry, shift=False):
    """Send Return or Shift+Return as one separate, freshly checked batch."""
    if type(shift) is not bool:
        raise TypeError("shift must be a bool")
    events = [_key(0x0D), _key(0x0D, flags=_KEYUP)]
    if shift:
        events = [_key(0x10), *events, _key(0x10, flags=_KEYUP)]
    _send(entry, events)
