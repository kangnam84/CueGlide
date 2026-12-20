"""Before a live test, wait for an idle Windows desktop without injecting input."""

import ctypes
import time
from ctypes import wintypes


class LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]


def wait_for_idle(timeout=150):
    info = LastInput(ctypes.sizeof(LastInput), 0)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            idle_ms = (ctypes.windll.kernel32.GetTickCount() - info.tick) & 0xFFFFFFFF
            if idle_ms >= 5000:
                return
        time.sleep(0.4)
    raise AssertionError("Desktop still in use. No test input sent.")
