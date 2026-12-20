"""Physical-pixel Windows UIA targets. No OCR, page scripts or background clicks."""

import ctypes as c
import os
import time
from ctypes import wintypes as w
from dataclasses import dataclass, field, replace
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


@dataclass(frozen=True, eq=False)
class ComboTarget(Target):
    # Search metadata must not change approval identity or hit-test equality.
    aliases: tuple[str, ...] = field(default=(), compare=False)
    protected: bool = False
    offscreen: bool = False
    runtime_id: tuple = field(default=(), compare=False)

    def __eq__(self, other):
        if not isinstance(other, Target):
            return NotImplemented
        return all(getattr(self, name) == getattr(other, name) for name in
                   ("key", "label", "role", "rect", "toggle")) and self.protected == getattr(other, "protected", False)

    __hash__ = Target.__hash__


def _label_aliases(node):
    try:
        label = node.LabeledBy
        if label and not label.IsPassword and label.Name.strip():
            return (label.Name.strip(),)
    except Exception:
        pass
    try:
        previous = node
        for _ in range(32):
            previous = previous.GetPreviousSiblingControl()
            if not previous:
                break
            if previous.ControlTypeName == "TextControl" and not previous.IsPassword and not previous.IsOffscreen:
                return (previous.Name.strip(),) if previous.Name.strip() else ()
    except Exception:
        pass
    return ()


def _combo_aliases(node, deadline):
    """Read exposed values/options only; never expand or mutate the control."""
    if time.monotonic() > deadline:
        return ()
    aliases = []
    seen = set()
    def add(value):
        if not isinstance(value, str):
            return
        value = value.strip()
        key = normalize(value)
        if key and len(value) <= 180 and key not in seen:
            seen.add(key)
            aliases.append(value)
    try:
        getter = getattr(node, "GetValuePattern", None)
        pattern = getter() if getter else None
        if pattern is not None:
            add(pattern.Value)
    except Exception:
        pass  # Some noneditable Chromium selects do not support ValuePattern.
    try:
        getter = getattr(node, "GetSelectionPattern", None)
        pattern = getter() if getter else None
        if pattern is not None and time.monotonic() <= deadline:
            for selected in pattern.GetSelection()[:128]:
                if not selected.IsPassword and selected.IsEnabled:
                    add(selected.Name)
    except Exception:
        pass
    try:
        if time.monotonic() > deadline:
            return tuple(aliases)
        first = getattr(node, "GetFirstChildControl", None)
        pending = [first()] if first else []
        for _ in range(128):
            if not pending or time.monotonic() > deadline:
                break
            child = pending.pop()
            if not child:
                continue
            pending.append(child.GetNextSiblingControl())
            if child.IsPassword or not child.IsEnabled:
                continue
            # Collapsed options may be offscreen; they are aliases, never hit targets.
            if child.ControlTypeName in ("ListItemControl", "MenuItemControl", "RadioButtonControl"):
                add(child.Name)
            if child.ControlTypeName not in ("EditControl", "ComboBoxControl"):
                pending.append(child.GetFirstChildControl())
    except Exception:
        pass
    return tuple(aliases)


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


def _link_text(node):
    """Recover a nameless link's label without making static text clickable."""
    labels = []
    first = getattr(node, "GetFirstChildControl", None)
    stack = [first()] if first else []
    for _ in range(32):
        if not stack:
            break
        child = stack.pop()
        if not child:
            continue
        sibling = getattr(child, "GetNextSiblingControl", None)
        if sibling:
            stack.append(sibling())
        if child.IsPassword or child.IsOffscreen or not child.IsEnabled:
            continue
        if child.ControlTypeName == "TextControl" and child.Name.strip():
            labels.append(child.Name.strip())
        else:
            first = getattr(child, "GetFirstChildControl", None)
            if first:
                stack.append(first())
    return " ".join(labels)


def _target(node, window, *, expected="", page=False):
    identity, bounds = window
    role = node.ControlTypeName.removesuffix("Control")
    if role not in _ROLES and role != "Edit" and not (page and role == "ComboBox") and not (role == "Text" and expected):
        return None
    protected = bool(node.IsPassword)
    offscreen = bool(node.IsOffscreen)
    if (protected and not (page and role == "Edit")) or not node.IsEnabled:
        return None
    if offscreen and not (page and _document_descendant(node)):
        return None
    if role == "Edit" and not page and not _browser_toolbar(node, identity[0]):
        return None
    rect = node.BoundingRectangle
    if not offscreen and not (
        bounds.left <= rect.left < rect.right <= bounds.right
        and bounds.top <= rect.top < rect.bottom <= bounds.bottom
    ):
        return None
    label = node.Name.strip()
    aliases = _label_aliases(node) if page and role in ("Edit", "ComboBox", "CheckBox") else ()
    if not label and aliases:
        label = aliases[0]
    if page and role == "Hyperlink" and not label:
        label = _link_text(node)
    if role == "Text" and normalize(label) != normalize(expected):
        return None
    if role == "Edit" and not page and not is_address_label(label):
        return None
    runtime_id = node.GetRuntimeId()
    if not label or len(label) > 180 or not runtime_id:
        return None
    coords = (rect.left, rect.top, rect.right, rect.bottom)
    # The virtual desktop may include gaps and monitors to the left of (0, 0).
    monitor = user.MonitorFromPoint(_center(identity[3] if offscreen else coords), 0)
    if not monitor:
        return None
    key = sha256(
        repr((identity, tuple(runtime_id), monitor)).encode("utf-8")
    ).hexdigest()
    toggle = None
    if role == "CheckBox" and (pattern := node.GetTogglePattern()):
        toggle = pattern.ToggleState
    if page and (offscreen or role in ("ComboBox", "Edit", "CheckBox")):
        return ComboTarget(key, label, role, coords, toggle, aliases, protected, offscreen, tuple(runtime_id))
    return Target(key, label, role, coords, toggle)


def _document_descendant(node):
    for _ in range(64):
        parent = getattr(node, "GetParentControl", None)
        node = parent() if parent else None
        if not node:
            return False
        if node.ControlTypeName == "DocumentControl":
            return True
        if node.ControlTypeName == "WindowControl":
            return False
    return False


def scroll_into_view(target, *, element=None):
    """Scroll the cached UIA node; callers must re-snapshot before dispatch.

    The cache must come from snapshot(elements=...). Never locate by label or
    issue wheel/key events, which could affect a different target/window.
    """
    if element is None or not getattr(target, "runtime_id", ()):
        raise RuntimeError("scroll_target_unverified")
    if (tuple(element.GetRuntimeId()) != target.runtime_id or not element.IsEnabled
            or not _document_descendant(element)):
        raise RuntimeError("scroll_target_unverified")
    scrolled = False
    try:
        getter = getattr(element, "GetScrollItemPattern", None)
        pattern = getter() if getter else None
        if pattern:
            pattern.ScrollIntoView()
            scrolled = True
    except Exception:
        pass
    if not scrolled:
        try:
            element.SetFocus()
        except Exception:
            getter = getattr(element, "GetLegacyIAccessiblePattern", None)
            pattern = getter() if getter else None
            if not pattern:
                raise RuntimeError("scroll_unavailable") from None
            pattern.Select(1)  # SELFLAG_TAKEFOCUS; never DoDefaultAction.
    rect = element.BoundingRectangle
    coords = (rect.left, rect.top, rect.right, rect.bottom)
    if (element.IsOffscreen or not element.IsEnabled or not all(isfinite(x) for x in coords)
            or rect.right <= rect.left or rect.bottom <= rect.top):
        raise RuntimeError("scroll_not_visible")
    return coords


def snapshot(hwnd: int, *, expected: str = "", complete: bool = False, page: bool = False,
             elements: dict | None = None) -> list[Target]:
    """Collect targets and optionally their UIA nodes in the same traversal.

    Only explicit result checks may include a matching static text node.
    """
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
            if not stack or len(targets) >= (300 if page else 200) or time.monotonic() > deadline:
                break
            node = stack.pop()
            if not node:
                continue
            stack.append(node.GetNextSiblingControl())
            if node.IsPassword and not (page and node.ControlTypeName == "EditControl"):
                continue
            if target := _target(node, window, expected=expected, page=page):
                if page and target.role == "ComboBox":
                    values = (*target.aliases, *_combo_aliases(node, deadline))
                    unique = {}
                    for value in values:
                        unique.setdefault(normalize(value), value)
                    target = replace(target, aliases=tuple(unique.values()))
                targets.append(target)
                if elements is not None:
                    elements[target.key] = node
            if node.ControlTypeName != "EditControl":
                stack.append(node.GetFirstChildControl())
        if complete and (any(stack) or _window(hwnd)[0] != window[0]):
            raise RuntimeError("창이 바뀌었거나 탐색이 불완전합니다. 다시 확인하세요.")
    return targets


def _selection_nodes(root, check):
    pending = [root]
    for _ in range(300):
        check()
        if not pending:
            return
        node = pending.pop()
        if not node or node.IsPassword:
            continue
        yield node
        pending.extend(reversed(node.GetChildren()))
    if pending:
        raise RuntimeError("옵션 탐색이 불완전합니다. 목록을 확인하세요.")


def _combo_value(node):
    getter = getattr(node, "GetValuePattern", None)
    value = getter() if getter else None
    if value is not None:
        return value.Value
    getter = getattr(node, "GetSelectionPattern", None)
    selection = getter() if getter else None
    selected = selection.GetSelection() if selection else []
    if len(selected) == 1:
        return selected[0].Name
    raise RuntimeError("선택 값을 다시 읽지 못했습니다.")


def select_option(hwnd, target, option, cancel_event=None):
    """Select exactly one UIA option; never dispatch physical input."""
    import uiautomation as auto
    if target.role != "ComboBox" or not isinstance(option, str) or not normalize(option):
        raise RuntimeError("선택할 목록과 옵션 이름을 확인하세요.")
    if not _CLICK_LOCK.acquire(blocking=False):
        raise RuntimeError("이미 입력 작업을 처리 중입니다.")
    try:
        window = _window(hwnd)
        deadline = time.monotonic() + 5
        def check():
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("옵션 선택이 취소됐습니다.")
            _check_time(deadline)
            if not _foreground_matches(hwnd, user.GetForegroundWindow()) or _window(hwnd)[0] != window[0]:
                raise RuntimeError("창이나 포커스가 바뀌었습니다.")
            _check_keys()
        with auto.UIAutomationInitializerInThread():
            check()
            root = auto.ControlFromHandle(hwnd)
            combos = [node for node in _selection_nodes(root, check)
                      if (candidate := _target(node, window, page=True)) is not None
                      and candidate == target]
            if len(combos) != 1:
                raise RuntimeError("목록을 하나로 확인하지 못했습니다.")
            combo = combos[0]
            _check_surface(hwnd, _center(target.rect))
            getter = getattr(combo, "GetExpandCollapsePattern", None)
            expand = getter() if getter else None
            expanded = False
            try:
                if expand is not None:
                    check()
                    expanded = True
                    if expand.Expand() is False:
                        raise RuntimeError("목록을 펼치지 못했습니다.")
                check()
                roots = [combo]
                foreground = user.GetForegroundWindow()
                if foreground != hwnd:
                    # check() has confirmed same PID, root ownership and nonmodal state.
                    roots.append(auto.ControlFromHandle(foreground))
                matches = {}
                for root in roots:
                    for node in _selection_nodes(root, check):
                        if node.ControlTypeName not in ("ListItemControl", "MenuItemControl", "RadioButtonControl") or not node.IsEnabled:
                            continue
                        if normalize(node.Name) == normalize(option):
                            identity = tuple(node.GetRuntimeId() or ())
                            if not identity:
                                raise RuntimeError("옵션 식별자를 확인하지 못했습니다.")
                            matches[identity] = node
                if len(matches) > 1:
                    raise RuntimeError("같은 이름의 옵션이 여러 개입니다.")
                if matches:
                    item = next(iter(matches.values()))
                    selection = item.GetSelectionItemPattern()
                    if selection is None:
                        raise RuntimeError("옵션 선택 기능을 확인하지 못했습니다.")
                    check()
                    if selection.Select() is False:
                        raise RuntimeError("옵션 선택 결과를 확인하지 못했습니다.")
                else:
                    getter = getattr(combo, "GetValuePattern", None)
                    value = getter() if getter else None
                    if value is None or value.IsReadOnly:
                        raise RuntimeError("일치하는 옵션이 없습니다.")
                    check()
                    if value.SetValue(option) is False:
                        raise RuntimeError("옵션 입력 결과를 확인하지 못했습니다.")
            finally:
                if expanded:
                    if expand.Collapse() is False:
                        raise RuntimeError("목록을 닫지 못했습니다.")
            check()
            selected = _combo_value(combo)
            check()
            if not isinstance(selected, str) or normalize(selected) != normalize(option):
                raise RuntimeError("선택한 값과 다시 읽은 값이 다릅니다.")
            return {"selected": selected}
    finally:
        _CLICK_LOCK.release()


def _foreground_matches(hwnd, foreground):
    """Accept same-process owned popups only when confirmed nonmodal."""
    if not foreground:
        return False
    if foreground == hwnd:
        return True
    if user.GetAncestor(foreground, 3) != hwnd or _pid(foreground) != _pid(hwnd) or not _pid(hwnd):
        return False
    try:
        name = c.create_unicode_buffer(256)
        if not user.GetClassNameW(foreground, name, len(name)) or name.value == "#32770":
            return False
        if not user.IsWindowEnabled(hwnd):
            return False
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            node = auto.ControlFromHandle(foreground)
            if not node or node.NativeWindowHandle != foreground or node.ClassName == "#32770":
                return False
            getter = getattr(node, "GetWindowPattern", None)
            pattern = getter() if getter else None
            if pattern is not None:
                if pattern.IsModal:
                    return False
            else:
                return False
        return user.GetForegroundWindow() == foreground
    except Exception:
        return False


def _check_surface(hwnd, point):
    child = user.WindowFromPoint(point)
    if (
        not child
        or user.GetAncestor(child, _ROOT) != hwnd
        or not _foreground_matches(hwnd, user.GetForegroundWindow())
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
    matched = False
    for _ in range(8):
        if not hit:
            break
        try:
            candidate = _target(hit, window, page=True)
        except Exception as exc:
            raise RuntimeError("항목의 상태를 읽지 못했습니다. 다시 미리 보세요.") from exc
        if candidate == target:
            matched = True
            break
        parent = getattr(hit, "GetParentControl", None)
        hit = parent() if parent else None
    if not matched or _window(hwnd)[0] != identity:
        raise RuntimeError("항목의 위치나 상태가 달라졌습니다. 다시 미리 보세요.")
    # A UIA provider can block. Check again before either moving or clicking.
    _check_surface(hwnd, point)
    if _pointer() != expected_pointer:
        # Retry observation only: never overwrite a user's new pointer position.
        _check_surface(hwnd, point)
        try:
            unchanged = _pointer() == expected_pointer
        except Exception as exc:
            raise RuntimeError("포인터 위치를 다시 확인하지 못했습니다. 다시 미리 보세요.") from exc
        if not unchanged:
            raise RuntimeError("포인터 이동을 재확인하여 작업을 중단했습니다. 마우스를 멈추고 다시 미리 보세요.")
    return hit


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
            if not _foreground_matches(hwnd, user.GetForegroundWindow()) or _pid(hwnd) != pid:
                break
            if _title(hwnd) != title:
                return "한 번 클릭한 뒤 창 제목이 바뀌었습니다. 화면에서 결과를 확인하세요."
            if target.toggle is not None:
                hit = auto.ControlFromPoint(point.x, point.y)
                now = hit and _target(hit, _window(hwnd))
                if (
                    not now
                    or replace(now, toggle=target.toggle) != target
                    or not _foreground_matches(hwnd, user.GetForegroundWindow())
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


def click(hwnd: int, target: Target, *, deadline: float | None = None, dispatch=None) -> str:
    """Dispatch one left click after fresh hit tests before and after pointer motion."""
    return _locked_dispatch(hwnd, target, deadline, send_click=True, dispatch=dispatch)


def move(hwnd: int, target: Target, *, deadline: float) -> str:
    """Move to the approved target and recheck it without sending button events."""
    if deadline is None or not isfinite(deadline):
        raise RuntimeError("승인 시간을 확인할 수 없습니다. 다시 미리 보세요.")
    return _locked_dispatch(hwnd, target, deadline, send_click=False)


def _locked_dispatch(hwnd, target, deadline, *, send_click, dispatch=None):
    if not _CLICK_LOCK.acquire(blocking=False):
        raise RuntimeError(
            "이미 마우스 작업을 처리 중입니다. 화면에서 결과를 확인하세요."
        )
    try:
        # An approval may still be valid after a slow provider has gone stale.
        limit = time.monotonic() + _MAX_DISPATCH_SECONDS
        if deadline is not None:
            limit = min(limit, deadline)
        return _dispatch(hwnd, target, limit, send_click=send_click, dispatch=dispatch)
    finally:
        _CLICK_LOCK.release()


def _dispatch(hwnd, target, deadline, *, send_click, dispatch=None):
    import uiautomation as auto

    _check_time(deadline)
    origin = _pointer()
    window = _window(hwnd)
    foreground = user.GetForegroundWindow()
    if not _foreground_matches(hwnd, foreground):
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
        node = _validate(auto, window, target, point, (point.x, point.y))
        _check_time(deadline)
        if not send_click:
            return "포인터만 이동했습니다. 클릭하지 않았습니다. 위치를 확인하세요."
        if target.role in ("Hyperlink", "Button"):
            action = None
            for getter_name, method in (("GetInvokePattern", "Invoke"),
                                        ("GetLegacyIAccessiblePattern", "DoDefaultAction")):
                getter = getattr(node, getter_name, None)
                pattern = getter() if getter else None
                if pattern is not None:
                    action = getattr(pattern, method)
                    break
            if action is not None:
                # Pattern discovery may block or change focus. Revalidate before acting.
                _validate(auto, window, target, point, (point.x, point.y))
                _check_time(deadline)
                if dispatch is not None: dispatch()
                try:
                    result = action()
                    if result is False:
                        raise RuntimeError()
                except Exception as exc:
                    raise RuntimeError("기본 동작이 일부 실행됐을 수 있습니다. 재시도하지 말고 화면을 확인하세요.") from exc
                return _observe(auto, window, target, point)
        if dispatch is not None: dispatch()
        if user.SendInput(2, events, c.sizeof(_Input)) != 2:
            raise RuntimeError(
                "입력이 일부만 전달됐을 수 있습니다. 화면과 마우스 상태를 확인하세요."
            )
        return _observe(auto, window, target, point)
