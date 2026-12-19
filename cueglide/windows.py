"""Physical-pixel Windows UIA targets. No OCR, page scripts or background clicks."""

import ctypes as c
import os
import time
from ctypes import wintypes as w
from hashlib import sha256

from .core import Target

user = c.WinDLL("user32", use_last_error=True)
user.GetForegroundWindow.restype = w.HWND
user.GetAncestor.restype = w.HWND
user.WindowFromPoint.restype = w.HWND
user.GetAsyncKeyState.restype = c.c_short
_ROLES = {
    "Button",
    "CheckBox",
    "RadioButton",
    "Hyperlink",
    "TabItem",
    "MenuItem",
    "ListItem",
    "TreeItem",
}
_ROOT = 2


def enable_dpi() -> None:
    """Call before creating any UI or importing uiautomation."""
    user.SetProcessDpiAwarenessContext(c.c_void_p(-4))  # per-monitor v2


def _pid(hwnd):
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, c.byref(pid))
    return pid.value


def _title(hwnd):
    buf = c.create_unicode_buffer(1024)
    user.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value.strip()


def _usable(hwnd):
    return (
        hwnd
        and user.IsWindowVisible(hwnd)
        and not user.IsIconic(hwnd)
        and user.GetAncestor(hwnd, _ROOT) == hwnd
        and _pid(hwnd) not in (0, os.getpid())
    )


def list_windows() -> list[tuple[int, str]]:
    """List other processes' visible, unminimized top-level windows in Z order."""
    result = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        if _usable(hwnd) and (title := _title(hwnd)):
            result.append((hwnd, title))
        return True

    user.EnumWindows(visit, 0)
    return result


def _window(hwnd):
    bounds = w.RECT()
    if not _usable(hwnd) or not user.GetWindowRect(hwnd, c.byref(bounds)):
        raise RuntimeError("Window unavailable. Select it again.")
    return (hwnd, _pid(hwnd), _title(hwnd)), bounds


def _target(node, window):
    identity, bounds = window
    role = node.ControlTypeName.removesuffix("Control")
    if role not in _ROLES or node.IsPassword or node.IsOffscreen or not node.IsEnabled:
        return None
    rect = node.BoundingRectangle
    if not (
        bounds.left <= rect.left < rect.right <= bounds.right
        and bounds.top <= rect.top < rect.bottom <= bounds.bottom
    ):
        return None
    label = node.Name.strip()
    runtime_id = node.GetRuntimeId()
    if not label or len(label) > 180 or not runtime_id:
        return None
    key = sha256(repr((identity, tuple(runtime_id))).encode("utf-8")).hexdigest()
    return Target(key, label, role, (rect.left, rect.top, rect.right, rect.bottom))


def snapshot(hwnd: int) -> list[Target]:
    """Read only named controls in the selected window. Never inspect edit values."""
    import uiautomation as auto

    window = _window(hwnd)
    targets = []
    with auto.UIAutomationInitializerInThread():
        root = auto.ControlFromHandle(hwnd)
        if not root or root.NativeWindowHandle != hwnd:
            raise RuntimeError("Could not inspect the selected window.")
        stack = [root.GetFirstChildControl()]
        deadline = time.monotonic() + 5
        for _ in range(1200):
            if not stack or len(targets) >= 200 or time.monotonic() > deadline:
                break
            node = stack.pop()
            if not node:
                continue
            stack.append(node.GetNextSiblingControl())
            if node.ControlTypeName == "EditControl" or node.IsPassword:
                continue
            if target := _target(node, window):
                targets.append(target)
            stack.append(node.GetFirstChildControl())
    return targets


def _validate(auto, hwnd, target, point):
    # Reject ambiguous hits, including an unrelated child over the target.
    hit = auto.ControlFromPoint(point.x, point.y)
    if not hit or _target(hit, _window(hwnd)) != target:
        raise RuntimeError("Control changed or covered. Preview again.")
    child = user.WindowFromPoint(point)
    if (
        not child
        or user.GetAncestor(child, _ROOT) != hwnd
        or user.GetForegroundWindow() != hwnd
    ):
        raise RuntimeError("Window covered or focus lost. Preview again.")
    # A held modifier, mouse button or Esc changes the meaning of a click.
    if any(user.GetAsyncKeyState(vk) < 0 for vk in (1, 2, 4, 16, 17, 18, 27, 91, 92)):
        raise RuntimeError("Release mouse buttons and modifier keys. Preview again.")


class _Mouse(c.Structure):
    _fields_ = [
        ("x", w.LONG),
        ("y", w.LONG),
        ("data", w.DWORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class _Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("mouse", _Mouse)]


def click(hwnd: int, target: Target) -> None:
    """Dispatch one left click after fresh hit tests before and after pointer motion."""
    import uiautomation as auto

    _window(hwnd)
    if user.GetForegroundWindow() != hwnd:
        user.SetForegroundWindow(hwnd)
        time.sleep(0.1)
    left, top, right, bottom = target.rect
    point = w.POINT((left + right) // 2, (top + bottom) // 2)
    events = (_Input * 2)(_Input(mouse=_Mouse(flags=2)), _Input(mouse=_Mouse(flags=4)))
    with auto.UIAutomationInitializerInThread():
        _validate(auto, hwnd, target, point)
        if not user.SetCursorPos(point.x, point.y):
            raise RuntimeError("Mouse unavailable.")
        time.sleep(0.08)  # hover can reveal a menu, overlay or a different control
        _validate(auto, hwnd, target, point)
        actual = w.POINT()
        if not user.GetCursorPos(c.byref(actual)) or (actual.x, actual.y) != (
            point.x,
            point.y,
        ):
            raise RuntimeError("Pointer moved. Click cancelled.")
        if user.SendInput(2, events, c.sizeof(_Input)) != 2:
            raise RuntimeError("Windows did not accept the complete click.")
