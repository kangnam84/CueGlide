"""Physical-pixel Windows UIA targets. No OCR, page scripts or background clicks."""

import ctypes as c
import os
import time
from ctypes import wintypes as w
from dataclasses import replace
from hashlib import sha256
from math import isfinite
from threading import Lock

from .core import Target, normalize
from .dokkaebi import is_address_label

user = c.WinDLL("user32", use_last_error=True)
user.GetForegroundWindow.restype = w.HWND
user.GetAncestor.restype = w.HWND
user.WindowFromPoint.restype = w.HWND
user.GetAsyncKeyState.restype = c.c_short
user.MonitorFromPoint.restype = w.HANDLE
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
_CLICK_LOCK = Lock()
_MAX_DISPATCH_SECONDS = 2.0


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
        raise RuntimeError("창이 사라졌습니다. 대상 창을 다시 선택하세요.")
    geometry = (bounds.left, bounds.top, bounds.right, bounds.bottom)
    return (
        hwnd,
        _pid(hwnd),
        _title(hwnd),
        geometry,
        user.GetDpiForWindow(hwnd),
    ), bounds


def _center(rect):
    left, top, right, bottom = rect
    return w.POINT((left + right) // 2, (top + bottom) // 2)


def _browser_toolbar(node, hwnd):
    """Exclude page-authored toolbars even when they mimic browser labels."""
    toolbar = False
    for _ in range(20):
        node = node.GetParentControl()
        if not node or node.ControlTypeName == "DocumentControl":
            return False
        if node.NativeWindowHandle == hwnd:
            return toolbar and node.ClassName == "Chrome_WidgetWin_1"
        toolbar |= node.ControlTypeName == "ToolBarControl"
    return False


def _target(node, window, *, expected=""):
    identity, bounds = window
    role = node.ControlTypeName.removesuffix("Control")
    if role not in _ROLES and role != "Edit" and not (role == "Text" and expected):
        return None
    if node.IsPassword or node.IsOffscreen or not node.IsEnabled:
        return None
    if role == "Edit" and not _browser_toolbar(node, identity[0]):
        return None
    rect = node.BoundingRectangle
    if not (
        bounds.left <= rect.left < rect.right <= bounds.right
        and bounds.top <= rect.top < rect.bottom <= bounds.bottom
    ):
        return None
    label = node.Name.strip()
    if role == "Text" and normalize(label) != normalize(expected):
        return None
    if role == "Edit" and not is_address_label(label):
        return None
    runtime_id = node.GetRuntimeId()
    if not label or len(label) > 180 or not runtime_id:
        return None
    coords = (rect.left, rect.top, rect.right, rect.bottom)
    # The virtual desktop may include gaps and monitors to the left of (0, 0).
    monitor = user.MonitorFromPoint(_center(coords), 0)
    if not monitor:
        return None
    key = sha256(
        repr((identity, tuple(runtime_id), monitor)).encode("utf-8")
    ).hexdigest()
    toggle = None
    if role == "CheckBox" and (pattern := node.GetTogglePattern()):
        toggle = pattern.ToggleState
    return Target(key, label, role, coords, toggle)


def snapshot(hwnd: int, *, expected: str = "", complete: bool = False) -> list[Target]:
    """Only explicit result checks may include a matching static text node."""
    import uiautomation as auto

    window = _window(hwnd)
    targets = []
    with auto.UIAutomationInitializerInThread():
        root = auto.ControlFromHandle(hwnd)
        if not root or root.NativeWindowHandle != hwnd:
            raise RuntimeError("창의 항목을 읽지 못했습니다. 창을 다시 선택하세요.")
        stack = [root.GetFirstChildControl()]
        deadline = time.monotonic() + 5
        for _ in range(1200):
            if not stack or len(targets) >= 200 or time.monotonic() > deadline:
                break
            node = stack.pop()
            if not node:
                continue
            stack.append(node.GetNextSiblingControl())
            if node.IsPassword:
                continue
            if target := _target(node, window, expected=expected):
                targets.append(target)
            if node.ControlTypeName != "EditControl":
                stack.append(node.GetFirstChildControl())
        if complete and (any(stack) or _window(hwnd)[0] != window[0]):
            raise RuntimeError("창이 바뀌었거나 탐색이 불완전합니다. 다시 확인하세요.")
    return targets


def _check_surface(hwnd, point):
    child = user.WindowFromPoint(point)
    if (
        not child
        or user.GetAncestor(child, _ROOT) != hwnd
        or user.GetForegroundWindow() != hwnd
    ):
        raise RuntimeError("창이 가려졌거나 포커스가 바뀌었습니다. 다시 미리 보세요.")
    _check_keys()


def _check_keys():
    # A held modifier, mouse button or Esc changes the meaning of a click.
    if any(
        user.GetAsyncKeyState(vk) < 0 for vk in (1, 2, 4, 5, 6, 16, 17, 18, 27, 91, 92)
    ):
        raise RuntimeError("누른 키와 마우스 버튼을 놓고 다시 미리 보세요.")


def _pointer():
    actual = w.POINT()
    if not user.GetCursorPos(c.byref(actual)):
        raise RuntimeError("포인터 위치를 확인할 수 없습니다. 화면 잠금을 확인하세요.")
    return actual.x, actual.y


def _validate(auto, window, target, point, expected_pointer):
    identity = window[0]
    hwnd = identity[0]
    _check_surface(hwnd, point)
    hit = auto.ControlFromPoint(point.x, point.y)
    if not hit or _target(hit, window) != target or _window(hwnd)[0] != identity:
        raise RuntimeError("항목의 위치나 상태가 달라졌습니다. 다시 미리 보세요.")
    # A UIA provider can block. Check again before either moving or clicking.
    _check_surface(hwnd, point)
    if _pointer() != expected_pointer:
        raise RuntimeError("포인터가 움직여 작업을 중단했습니다. 다시 미리 보세요.")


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


def _check_time(deadline):
    if deadline is not None and time.monotonic() >= deadline:
        raise RuntimeError("승인 시간이 지났습니다. 다시 미리 보세요.")


def _observe(auto, window, target, point) -> str:
    """Report a visible change, never infer that an application task succeeded."""
    hwnd, pid, title, *_ = window[0]
    try:
        for _ in range(4):
            time.sleep(0.1)
            if user.GetForegroundWindow() != hwnd or _pid(hwnd) != pid:
                break
            if _title(hwnd) != title:
                return "한 번 클릭한 뒤 창 제목이 바뀌었습니다. 화면에서 결과를 확인하세요."
            if target.toggle is not None:
                hit = auto.ControlFromPoint(point.x, point.y)
                now = hit and _target(hit, _window(hwnd))
                if (
                    not now
                    or replace(now, toggle=target.toggle) != target
                    or user.GetForegroundWindow() != hwnd
                ):
                    break
                if now.toggle in (0, 1) and now.toggle != target.toggle:
                    state = "선택됨" if now.toggle else "선택 해제됨"
                    return f"한 번 클릭한 뒤 체크 상태가 바뀌었습니다({state}). 화면을 확인하세요."
    except Exception:  # noqa: BLE001 - provider failures follow an irreversible dispatch
        return (
            "클릭을 한 번 보냈지만 항목을 다시 읽지 못했습니다. 화면을 직접 확인하세요."
        )
    return "클릭을 한 번 보냈지만 결과를 확인할 수 없습니다. 화면을 직접 확인하세요."


def click(hwnd: int, target: Target, *, deadline: float | None = None) -> str:
    """Dispatch one left click after fresh hit tests before and after pointer motion."""
    return _locked_dispatch(hwnd, target, deadline, send_click=True)


def move(hwnd: int, target: Target, *, deadline: float) -> str:
    """Move to the approved target and recheck it without sending button events."""
    if deadline is None or not isfinite(deadline):
        raise RuntimeError("승인 시간을 확인할 수 없습니다. 다시 미리 보세요.")
    return _locked_dispatch(hwnd, target, deadline, send_click=False)


def _locked_dispatch(hwnd, target, deadline, *, send_click):
    if not _CLICK_LOCK.acquire(blocking=False):
        raise RuntimeError(
            "이미 마우스 작업을 처리 중입니다. 화면에서 결과를 확인하세요."
        )
    try:
        # An approval may still be valid after a slow provider has gone stale.
        limit = time.monotonic() + _MAX_DISPATCH_SECONDS
        if deadline is not None:
            limit = min(limit, deadline)
        return _dispatch(hwnd, target, limit, send_click=send_click)
    finally:
        _CLICK_LOCK.release()


def _dispatch(hwnd, target, deadline, *, send_click):
    import uiautomation as auto

    _check_time(deadline)
    origin = _pointer()
    window = _window(hwnd)
    foreground = user.GetForegroundWindow()
    if foreground != hwnd:
        if not foreground or _pid(foreground) != os.getpid():
            raise RuntimeError(
                "다른 창이 활성화됐습니다. 대상 창과 안내 패널을 다시 확인하세요."
            )
        _check_time(deadline)
        if user.GetForegroundWindow() != foreground or _pointer() != origin:
            raise RuntimeError("포커스나 포인터가 바뀌었습니다. 대상 창을 확인하세요.")
        _check_keys()
        user.SetForegroundWindow(hwnd)
        time.sleep(0.1)
    point = _center(target.rect)
    if send_click:
        events = (_Input * 2)(
            _Input(mouse=_Mouse(flags=2)), _Input(mouse=_Mouse(flags=4))
        )
    with auto.UIAutomationInitializerInThread():
        _validate(auto, window, target, point, origin)
        _check_time(deadline)
        if not user.SetCursorPos(point.x, point.y):
            raise RuntimeError("포인터를 이동할 수 없습니다. 화면 잠금을 확인하세요.")
        time.sleep(0.08)  # hover can reveal a menu, overlay or a different control
        _validate(auto, window, target, point, (point.x, point.y))
        _check_time(deadline)
        if not send_click:
            return "포인터만 이동했습니다. 클릭하지 않았습니다. 위치를 확인하세요."
        if user.SendInput(2, events, c.sizeof(_Input)) != 2:
            raise RuntimeError(
                "입력이 일부만 전달됐을 수 있습니다. 화면과 마우스 상태를 확인하세요."
            )
        return _observe(auto, window, target, point)
