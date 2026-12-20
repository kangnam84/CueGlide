"""Request Windows voice typing in the already focused local input."""

import ctypes as c
import os
import tkinter as tk
from ctypes import wintypes as w
from threading import Lock
from tkinter import ttk

_lock = Lock()
_WIN, _H = 0x5B, 0x48
_UP, _EXTENDED = 2, 1
_ROOT = 2


class _Keyboard(c.Structure):
    _fields_ = [
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class _Payload(c.Union):
    # INPUT reserves space for MOUSEINPUT, the largest union member.
    _fields_ = [
        ("key", _Keyboard),
        ("reserved", c.c_byte * (32 if c.sizeof(c.c_void_p) == 8 else 24)),
    ]


class _Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("payload", _Payload)]


def _api():
    user = c.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = w.HWND
    user.GetAncestor.argtypes = (w.HWND, w.UINT)
    user.GetAncestor.restype = w.HWND
    user.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
    user.GetAsyncKeyState.restype = c.c_short
    user.SendInput.argtypes = (w.UINT, c.POINTER(_Input), c.c_int)
    user.SendInput.restype = w.UINT
    return user


def _check(entry, user):
    if (
        not isinstance(entry, (tk.Entry, ttk.Entry, tk.Text))
        or not entry.winfo_viewable()
        or str(entry.cget("state")) != "normal"
        or entry.focus_get() is not entry
    ):
        raise RuntimeError("도깨비 입력란에 커서를 놓고 다시 시도하세요.")
    root = user.GetAncestor(entry.winfo_id(), _ROOT)
    pid = w.DWORD()
    if (
        not root
        or not user.GetWindowThreadProcessId(root, c.byref(pid))
        or pid.value != os.getpid()
        or user.GetForegroundWindow() != root
    ):
        raise RuntimeError("도깨비 입력 창을 맨 앞으로 가져온 뒤 다시 시도하세요.")
    return root


def _key(vk, flags=0):
    return _Input(1, _Payload(key=_Keyboard(vk, 0, flags)))


def _send(user, events):
    batch = (_Input * len(events))(*events)
    return user.SendInput(len(events), batch, c.sizeof(_Input))


def start(entry):
    """Send only Win+H. Delivery does not confirm microphone activation."""
    if not _lock.acquire(blocking=False):
        raise RuntimeError("음성 입력 요청을 처리 중입니다.")
    try:
        user = _api()
        events = (
            _key(_WIN, _EXTENDED),
            _key(_H),
            _key(_H, _UP),
            _key(_WIN, _EXTENDED | _UP),
        )
        root = _check(entry, user)
        for _ in range(2):
            if any(user.GetAsyncKeyState(vk) & 0x8000 for vk in range(1, 255)):
                raise RuntimeError("누른 키와 마우스 버튼을 모두 놓고 다시 시도하세요.")
            if _check(entry, user) != root:
                raise RuntimeError("입력 창이 바뀌었습니다. 다시 시도하세요.")
        count = _send(user, events)
        if count != 4:
            # Release only injected keys left down. Never replay the shortcut.
            if 0 < count < 4:
                releases = events[2:] if count == 2 else events[3:]
                if _send(user, releases) != len(releases):
                    raise RuntimeError(
                        "키 해제에 실패했습니다. H와 Windows 키를 직접 눌렀다 놓으세요."
                    )
            raise RuntimeError(
                "음성 입력 요청을 완료하지 못했습니다. Windows 음성 입력 상태를 확인하세요."
            )
    except (
        AttributeError,
        KeyError,
        OSError,
        ValueError,
        tk.TclError,
        c.ArgumentError,
    ) as exc:
        raise RuntimeError(
            "음성 입력을 요청할 수 없습니다. Windows와 입력 창 상태를 확인하세요."
        ) from exc
    finally:
        _lock.release()
