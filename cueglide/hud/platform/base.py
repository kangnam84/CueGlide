"""Platform-neutral desktop contract for the Dokkaebi HUD.

`cueglide.hud.tools.Tools` already talks to an injectable ``desktop`` object.
This module names that object's shape (``Desktop``) so a macOS backend can be
swapped in without touching the agent, server or browser UI.

Conventions shared by every backend
-----------------------------------
* A window is a dict ``{"hwnd": int, "title": str, "app": str, ...}``. ``hwnd``
  is an opaque integer: an HWND on Windows, a ``CGWindowID`` on macOS. ``app``
  is the canonical short name (``chrome``, ``edge``, ``notepad`` ...) when known,
  otherwise the platform identifier (``chrome.exe`` / a bundle id). Backends may
  add keys (macOS adds ``pid``); callers must ignore unknown keys.
* ``snapshot`` returns ``cueglide.core.Target`` objects. Password fields are
  never returned. ``rect`` is ``(left, top, right, bottom)`` in the backend's
  global screen space: physical pixels on Windows (DPI-aware process), Quartz
  points with a top-left origin on macOS.
* ``type_text`` writes the text literally (no SendKeys / shortcut syntax).
  ``replace=False`` (default) inserts at the caret; ``replace=True`` replaces
  the whole field value.
* ``press_keys(hwnd, keys, target=None)``: when ``target`` is given the keys are
  sent only while that target still holds focus.
* ``press_keys`` accepts only the portable names in ``ALLOWED_KEYS``; each
  backend maps them (``ctrl+l`` becomes ``cmd+l`` on macOS).
* Failures raise ``tools.DesktopError(code)``, ``PermissionError``,
  ``ValueError`` or ``RuntimeError`` - ``Tools.run`` turns those into Korean
  user messages. Backends never put raw exception text in front of users.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable

Rect = tuple  # (left, top, right, bottom)


class PlatformUnavailable(RuntimeError):
    """A backend or one of its features cannot run here.

    ``code`` is stable for tests/logs; ``say`` is the Korean user message.
    Subclassing RuntimeError keeps ``Tools.run`` mapping it to a safe message.
    """

    def __init__(self, code: str, say: str = ""):
        super().__init__(code)
        self.code = code
        self.say = say or MESSAGES.get(code, MESSAGES["unsupported"])


MESSAGES = {
    "unsupported": "이 운영체제에서는 아직 지원하지 않는 기능입니다.",
    "platform": "이 운영체제는 아직 화면 제어를 지원하지 않습니다. Windows 또는 macOS에서 실행하세요.",
    "pyobjc": ("macOS 화면 제어 모듈(pyobjc)이 없습니다. 설치형 도깨비에는 포함되어 있어야 합니다. "
               "개발 환경이라면 pip install pyobjc-framework-Quartz "
               "pyobjc-framework-ApplicationServices pyobjc-framework-Cocoa 후 다시 실행하세요."),
    "accessibility": ("macOS 손쉬운 사용 권한이 필요합니다. 시스템 설정 › 개인정보 보호 및 보안 › 손쉬운 사용에서 "
                      "도깨비(개발 중에는 실행한 터미널 또는 Python)를 켠 뒤 도깨비를 다시 시작하세요."),
    "screen_recording": ("macOS 화면 기록 권한이 필요합니다. 시스템 설정 › 개인정보 보호 및 보안 › "
                         "화면 및 시스템 오디오 기록에서 도깨비를 켠 뒤 다시 시작하세요. "
                         "권한이 없으면 창 제목과 화면 캡처를 읽을 수 없습니다."),
    "app": "이 운영체제에서 열 수 없는 앱입니다. 허용된 다른 앱을 선택하세요.",
    "keys": "이 키 조합은 이 운영체제에서 지원하지 않습니다.",
    "window": "이 운영체제에서는 아직 미니 모드 창 크기 조절을 지원하지 않습니다. 전체 화면으로 사용하세요.",
    "region": ("macOS 영역 선택은 아직 지원하지 않습니다. 대신 창 이름이나 화면 대상 이름으로 요청하세요."),
}

# Portable key names accepted by every backend (same set as tools.Desktop).
ALLOWED_KEYS = ("ctrl+l", "enter", "tab", "escape", "ctrl+a", "ctrl+c", "ctrl+v", "alt+f4", "win+r")

# Portable name -> (modifiers, key) per platform. ``None`` means unsupported.
# macOS: app shortcuts use Command; Alt+F4 (close window) becomes Cmd+W, the
# least destructive equivalent (Cmd+Q would quit the whole app); Win+R has no
# macOS counterpart (Spotlight is not a run dialog) and is refused.
KEYMAP = {
    "win32": {k: (tuple(k.split("+")[:-1]), k.split("+")[-1]) for k in ALLOWED_KEYS},
    "darwin": {
        "ctrl+l": (("cmd",), "l"),
        "enter": ((), "return"),
        "tab": ((), "tab"),
        "escape": ((), "escape"),
        "ctrl+a": (("cmd",), "a"),
        "ctrl+c": (("cmd",), "c"),
        "ctrl+v": (("cmd",), "v"),
        "alt+f4": (("cmd",), "w"),
        "win+r": None,
    },
}


def map_keys(keys: str, system: str | None = None):
    """Return ``(modifiers, key)`` for a portable key name on ``system``.

    Raises ``ValueError`` for names outside ``ALLOWED_KEYS`` and
    ``PlatformUnavailable('keys')`` for names the platform cannot express.
    """
    system = platform_key(system)
    name = str(keys).strip().lower().replace(" ", "")
    if name not in ALLOWED_KEYS:
        raise ValueError(keys)
    mapped = KEYMAP.get(system, {}).get(name)
    if mapped is None:
        raise PlatformUnavailable("keys")
    return mapped


def platform_key(system: str | None = None) -> str:
    system = (system or sys.platform).lower()
    if system.startswith("win"):
        return "win32"
    if system in ("darwin", "macos", "mac", "osx"):
        return "darwin"
    return system


@runtime_checkable
class Desktop(Protocol):
    """Screen-control surface consumed by ``tools.Tools`` (call shapes match it)."""

    def list_windows(self) -> list: ...
    def open_app(self, name: str) -> dict: ...
    def focus_window(self, window: dict) -> None: ...
    def snapshot(self, hwnd: int) -> list: ...
    def click(self, hwnd: int, target) -> Any: ...
    def move_pointer(self, hwnd: int, target) -> Any: ...
    def type_text(self, hwnd: int, text: str, target=None, replace: bool = False) -> None: ...
    def press_keys(self, hwnd: int, keys: str, target=None) -> None: ...
    def capture(self, hwnd: Optional[int] = None, *, roi: Optional[Rect] = None) -> tuple: ...


@runtime_checkable
class Overlay(Protocol):
    """Click-through highlight drawn above every window (overlay.Overlay shape)."""

    def show(self, rect: Rect, label: str = "도깨비", tone: str = "find") -> bool: ...
    def hide(self) -> None: ...
    def flush(self, timeout: float = 2.0) -> bool: ...
    def close(self, timeout: float = 2.0) -> None: ...


@runtime_checkable
class RegionSelector(Protocol):
    """Let the user drag a screen rectangle (region.select_region shape)."""

    def select_region(self, timeout: float = 30) -> Optional[Rect]: ...


DESKTOP_METHODS = ("list_windows", "open_app", "focus_window", "snapshot", "click",
                   "move_pointer", "type_text", "press_keys", "capture")
OVERLAY_METHODS = ("show", "hide", "flush", "close")


def missing(obj, methods=DESKTOP_METHODS) -> list:
    """Names from ``methods`` that ``obj`` does not provide as callables."""
    return [m for m in methods if not callable(getattr(obj, m, None))]


class NullOverlay:
    """Overlay that draws nothing; used where a platform has no overlay yet."""

    available = False

    def show(self, rect, label="도깨비", tone="find") -> bool:
        return False

    def hide(self) -> None:
        pass

    def flush(self, timeout=2.0) -> bool:
        return True

    def close(self, timeout=2.0) -> None:
        pass


@dataclass(frozen=True)
class Capabilities:
    system: str
    windows: bool = True
    open_app: bool = True
    snapshot: bool = True
    click: bool = True
    move_pointer: bool = True
    type_text: bool = True
    press_keys: bool = True
    capture: bool = True
    overlay: bool = True
    select_region: bool = True
    verified: bool = False  # True only after a real-device run on that OS
    permissions: tuple = ()
    notes: tuple = field(default_factory=tuple)


CAPABILITIES = {
    "win32": Capabilities("win32", verified=True, notes=(
        "UI Automation 탐색, SendInput 클릭/입력, PrintWindow 캡처, Tk 투명 오버레이",)),
    "darwin": Capabilities(
        "darwin", overlay=False, select_region=False, verified=False,
        permissions=("accessibility", "screen_recording"),
        notes=("AXUIElement 탐색·AXPress 클릭, CGEvent 입력, CGWindowListCreateImage 캡처",
               "오버레이·영역 선택은 메인 스레드 NSApplication 루프가 필요해 2단계로 미룸",
               "이 PC(Windows)에서는 실행 검증 불가 - 가짜 객체 단위 테스트만 통과")),
}


# Where each protocol method lives today on Windows. ``adapter`` explains what
# ``platform.WindowsDesktop`` adds; nothing in those files is modified here.
WINDOWS_MAPPING = (
    ("list_windows", "tools.Desktop.list_windows", "그대로"),
    ("open_app", "tools.Desktop.open_app (launch.open_browser, subprocess)", "그대로"),
    ("focus_window", "tools.Desktop.focus_window -> _foreground", "그대로"),
    ("snapshot", "tools.Desktop.snapshot -> windows.snapshot (UIA)", "그대로"),
    ("click", "tools.Desktop.click -> windows.click (관측 검증)", "그대로"),
    ("move_pointer", "tools.Desktop.move_pointer -> windows.move", "그대로"),
    ("type_text", "tools.Desktop.type_text -> type_literal", "그대로"),
    ("press_keys", "tools.Desktop.press_keys (uiautomation.SendKeys 허용 목록)", "그대로"),
    ("capture", "vision.capture(hwnd, roi=) -> (png, bounds)", "어댑터가 위임"),
    ("overlay", "overlay.Overlay.show/hide/flush/close", "프로토콜 그대로 만족"),
    ("select_region", "region.select_region(timeout, overlay)", "어댑터가 위임"),
)
