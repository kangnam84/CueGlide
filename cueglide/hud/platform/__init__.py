"""Pick the screen-control backend for the current OS.

    from cueglide.hud.platform import get_desktop, get_overlay
    tools = Tools(desktop=get_desktop(), overlay=get_overlay())

Nothing OS-specific is imported until a factory is called, so this package is
safe to import (and test) everywhere.
"""
from __future__ import annotations

from .base import (ALLOWED_KEYS, CAPABILITIES, MESSAGES, WINDOWS_MAPPING, Capabilities, Desktop,
                   NullOverlay, Overlay, PlatformUnavailable, RegionSelector, map_keys, missing,
                   platform_key)

__all__ = ["ALLOWED_KEYS", "CAPABILITIES", "MESSAGES", "WINDOWS_MAPPING", "Capabilities", "Desktop",
           "NullOverlay", "Overlay", "PlatformUnavailable", "RegionSelector", "WindowsDesktop",
           "capabilities", "get_desktop", "get_overlay", "map_keys", "missing", "platform_key",
           "clamp_bounds", "get_window_manager", "get_foreground_tracker"]

from .window import clamp_bounds, get_window_manager  # noqa: E402
from .foreground import get_foreground_tracker  # noqa: E402


class WindowsDesktop:
    """Adapter: existing ``tools.Desktop`` + ``vision.capture`` + ``region.select_region``.

    Every Desktop method is delegated unchanged (including extras such as
    ``click_vision`` and the ``cancel_event`` attribute), so swapping
    ``tools.Desktop()`` for ``WindowsDesktop()`` changes no behaviour.
    """

    system = "win32"

    def __init__(self, inner=None, *, capture=None, select=None):
        if inner is None:
            from cueglide.hud.tools import Desktop as _Desktop
            inner = _Desktop()
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_capture", capture)
        object.__setattr__(self, "_select", select)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def __setattr__(self, name, value):  # e.g. Tools sets desktop.cancel_event
        setattr(self._inner, name, value)

    # explicit methods so the Protocol check sees them without __getattr__
    def list_windows(self): return self._inner.list_windows()
    def open_app(self, name): return self._inner.open_app(name)
    def focus_window(self, window): return self._inner.focus_window(window)
    def snapshot(self, hwnd): return self._inner.snapshot(hwnd)
    def click(self, hwnd, target): return self._inner.click(hwnd, target)
    def move_pointer(self, hwnd, target): return self._inner.move_pointer(hwnd, target)
    def type_text(self, hwnd, text, target=None, replace=False):
        return self._inner.type_text(hwnd, text, target, replace=replace)
    def press_keys(self, hwnd, keys, target=None):
        # No fallback without ``target``: an old inner raising TypeError must fail
        # the action (Tools maps it to an error), never send keys unchecked.
        return self._inner.press_keys(hwnd, keys, target=target)

    def capture(self, hwnd=None, *, roi=None, **kw):
        fn = self._capture
        if fn is None:
            from cueglide.hud.vision import capture as fn
        return fn(hwnd, roi=roi, **kw)

    def select_region(self, timeout=30, overlay=None):
        fn = self._select
        if fn is None:
            from cueglide.hud.region import select_region as fn
        return fn(timeout=timeout, overlay=overlay)


def get_desktop(system: str | None = None, **kw):
    """Desktop backend for ``system`` (default: this OS).

    Raises ``PlatformUnavailable('platform')`` on unsupported systems. On macOS
    pyobjc is only imported on first use, where a missing install raises
    ``PlatformUnavailable('pyobjc')``.
    """
    key = platform_key(system)
    if key == "win32":
        return WindowsDesktop(**kw)
    if key == "darwin":
        from .macos import MacDesktop
        return MacDesktop(**kw)
    raise PlatformUnavailable("platform")


def get_overlay(system: str | None = None, **kw):
    """Highlight overlay; ``NullOverlay`` where none is available yet (macOS)."""
    key = platform_key(system)
    if key == "win32":
        from cueglide.hud.overlay import Overlay as _Overlay
        return _Overlay(**kw)
    return NullOverlay()


def capabilities(system: str | None = None) -> Capabilities:
    key = platform_key(system)
    return CAPABILITIES.get(key) or Capabilities(key, False, False, False, False, False, False,
                                                 False, False, False, False, False)
