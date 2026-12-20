"""macOS desktop backend (UNVERIFIED on real hardware - see docs/platform.md).

All pyobjc access goes through one small ``MacApi`` object so the logic here can
be unit-tested on Windows with a fake. ``load_api()`` imports pyobjc lazily and
raises ``PlatformUnavailable('pyobjc')`` with a Korean install hint when it is
missing. Nothing touches the OS at import time.

Frameworks used by the real ``MacApi``:
* ApplicationServices - AXUIElement tree (snapshot, AXPress, AXValue, focus),
  AXIsProcessTrustedWithOptions (손쉬운 사용 권한).
* Quartz - CGWindowListCopyWindowInfo (window list), CGEvent (pointer, keys,
  Unicode text), CGWindowListCreateImage (capture), CGPreflightScreenCaptureAccess.
* AppKit - NSWorkspace / NSRunningApplication (frontmost app, activate,
  bundle id), NSBitmapImageRep (PNG encoding).
Apps are launched with ``/usr/bin/open -b <bundle id>`` (no shell).
"""
from __future__ import annotations

import subprocess
import time

from cueglide.core import Target

from .base import MESSAGES, PlatformUnavailable, map_keys

# canonical name -> bundle identifiers (first one is launched).
# "notepad" maps to TextEdit and "explorer" to Finder: closest built-in apps.
BUNDLES = {
    "chrome": ("com.google.Chrome",),
    "edge": ("com.microsoft.edgemac",),
    "notepad": ("com.apple.TextEdit",),
    "calculator": ("com.apple.calculator",),
    "explorer": ("com.apple.finder",),
    "settings": ("com.apple.systempreferences", "com.apple.Settings"),
    "paint": (),  # no built-in equivalent; refused
}
_CANONICAL = {b.lower(): name for name, ids in BUNDLES.items() for b in ids}

# Roles worth offering as targets (matches the "actionable" spirit of windows._target).
ROLES = {
    "AXButton": "Button", "AXTextField": "Edit", "AXTextArea": "Edit", "AXComboBox": "ComboBox",
    "AXCheckBox": "CheckBox", "AXRadioButton": "RadioButton", "AXLink": "Hyperlink",
    "AXMenuItem": "MenuItem", "AXMenuBarItem": "MenuItem", "AXPopUpButton": "ComboBox",
    "AXMenuButton": "Button", "AXTab": "TabItem", "AXRadioGroup": "Tab", "AXCell": "DataItem",
    "AXStaticText": "Text", "AXImage": "Image", "AXSlider": "Slider", "AXIncrementor": "Spinner",
}
TEXT_ROLES = {"AXTextField", "AXTextArea", "AXComboBox"}
SECURE = "AXSecureTextField"

# ANSI virtual key codes and CGEventFlags masks.
KEYCODES = {"a": 0, "c": 8, "v": 9, "l": 37, "w": 13, "q": 12, "return": 36, "tab": 48, "escape": 53}
FLAGS = {"cmd": 1 << 20, "ctrl": 1 << 18, "alt": 1 << 19, "shift": 1 << 17}

SETTINGS_URLS = {
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "screen_recording": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
}

MAX_TARGETS, MAX_NODES, WALK_SECONDS = 200, 1200, 5.0


def _err(code):
    from cueglide.hud.tools import DesktopError  # lazy: tools may import platform later
    return DesktopError(code)


def _near(a, b, tol=2.0):
    return bool(a) and bool(b) and len(a) == len(b) == 4 and all(abs(x - y) <= tol for x, y in zip(a, b))


def canonical(bundle: str | None) -> str:
    return _CANONICAL.get((bundle or "").lower(), bundle or "")


class MacDesktop:
    """``base.Desktop`` for macOS. ``api`` defaults to ``load_api()`` on first use."""

    system = "darwin"

    def __init__(self, api=None, *, run=subprocess.run, clock=time.monotonic, sleep=time.sleep,
                 launch_timeout=10.0):
        self._api_obj, self.run, self.clock, self.sleep = api, run, clock, sleep
        self.launch_timeout = launch_timeout
        self._elements = {}  # target key -> (window id, AX element, label, rect)
        self.cancel_event = None

    # ---- plumbing -----------------------------------------------------------------
    @property
    def api(self):
        if self._api_obj is None:
            self._api_obj = load_api()
        return self._api_obj

    def permissions(self) -> dict:
        """{'accessibility': bool, 'screen_recording': bool} without prompting."""
        return {"accessibility": bool(self.api.trusted(False)),
                "screen_recording": bool(self.api.screen_access())}

    def request_permissions(self) -> list:
        """Trigger the system prompts once; return Korean guidance for anything still missing."""
        api, out = self.api, []
        if not api.trusted(True):
            out.append(MESSAGES["accessibility"])
        if not api.screen_access():
            api.request_screen_access()
            out.append(MESSAGES["screen_recording"])
        return out

    def open_settings(self, which: str) -> None:
        self.run(["/usr/bin/open", SETTINGS_URLS[which]], check=False, shell=False)

    def _need_ax(self):
        if not self.api.trusted(False):
            raise PermissionError(MESSAGES["accessibility"])

    def _check_cancel(self):
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise RuntimeError()

    # ---- windows ------------------------------------------------------------------
    def list_windows(self) -> list:
        api, out = self.api, []
        for info in api.windows():
            if info.get("layer", 0) != 0 or not info.get("onscreen", True):
                continue
            pid, wid = info.get("pid"), info.get("id")
            if not pid or wid is None:
                continue
            title = info.get("title") or ""
            if not title and api.trusted(False):
                title = self._ax_title(pid, info.get("bounds")) or ""
            if not title:
                continue  # no screen-recording permission and no AX title
            out.append({"hwnd": int(wid), "title": title, "app": canonical(api.bundle_id(pid)),
                        "pid": int(pid), "bounds": tuple(info.get("bounds") or ())})
        return out

    def _ax_windows(self, pid):
        app = self.api.app_element(pid)
        return list(self.api.attr(app, "AXWindows") or []) if app is not None else []

    def _ax_title(self, pid, bounds):
        for w in self._ax_windows(pid):
            if bounds and _near(self.api.frame(w), bounds):
                return self.api.attr(w, "AXTitle")
        return None

    def _ax_window(self, window):
        """AX element of a CG window: match by frame, then by title."""
        wins = self._ax_windows(window["pid"])
        for w in wins:
            if window.get("bounds") and _near(self.api.frame(w), window["bounds"]):
                return w
        same = [w for w in wins if self.api.attr(w, "AXTitle") == window.get("title")]
        if len(same) == 1:
            return same[0]
        raise RuntimeError()

    def _window(self, hwnd):
        for w in self.list_windows():
            if w["hwnd"] == hwnd:
                return w
        raise RuntimeError()

    def open_app(self, name: str) -> dict:
        from cueglide.hud.tools import APPS
        if name not in APPS:
            raise ValueError(name)
        bundles = BUNDLES.get(name) or ()
        if not bundles:
            raise PlatformUnavailable("app")
        before = {w["hwnd"] for w in self.list_windows()}
        launched = False
        for bundle in bundles:
            try:
                if self.run(["/usr/bin/open", "-b", bundle], check=False, shell=False).returncode == 0:
                    launched = True
                    break
            except OSError:
                continue
        if not launched:
            raise _err("launch")
        start = self.clock()
        found = []
        while self.clock() - start < self.launch_timeout:
            found = [w for w in self.list_windows() if w["app"] == name]
            new = [w for w in found if w["hwnd"] not in before]
            if new:
                found = new
                break
            if found and self.clock() - start >= 1:
                break
            self.sleep(0.1)
        if not found:
            raise _err("window_missing")
        self.focus_window(found[0])
        return found[0]

    def focus_window(self, window: dict) -> None:
        api = self.api
        pid = window["pid"]
        api.activate(pid)
        if api.trusted(False):
            try:
                w = self._ax_window(window)
                api.perform(w, "AXRaise")
                api.set_attr(w, "AXMain", True)
            except RuntimeError:
                pass  # app is frontmost; exact window raise is best effort
        for _ in range(10):
            if api.frontmost_pid() == pid:
                return
            self.sleep(0.05)
        raise _err("foreground")

    # ---- accessibility tree ---------------------------------------------------------
    def snapshot(self, hwnd: int) -> list:
        self._need_ax()
        api = self.api
        window = self._window(hwnd)
        root = self._ax_window(window)
        targets, stack, seen = [], list(api.attr(root, "AXChildren") or []), 0
        deadline = self.clock() + WALK_SECONDS
        for key in [k for k, v in self._elements.items() if v[0] == hwnd]:
            del self._elements[key]
        while stack and len(targets) < MAX_TARGETS and seen < MAX_NODES and self.clock() <= deadline:
            node = stack.pop(0)
            seen += 1
            role = api.attr(node, "AXRole") or ""
            if role == SECURE or api.attr(node, "AXSubrole") == SECURE:
                continue  # never expose password fields
            label = self._label(node, role)
            rect = self._rect(node)
            if role in ROLES and label and rect and rect[2] > rect[0] and rect[3] > rect[1]:
                key = f"mac:{hwnd}:{len(targets)}"
                targets.append(Target(key, label, ROLES[role], rect))
                self._elements[key] = (hwnd, node, label, rect)
            if role not in TEXT_ROLES:
                stack.extend(api.attr(node, "AXChildren") or [])
        return targets

    def _label(self, node, role):
        api = self.api
        for attr in ("AXTitle", "AXDescription"):
            v = api.attr(node, attr)
            if isinstance(v, str) and v.strip():
                return v.strip()
        if role in ("AXStaticText",):
            v = api.attr(node, "AXValue")
            if isinstance(v, str) and v.strip():
                return v.strip()[:80]
        title_el = api.attr(node, "AXTitleUIElement")
        if title_el is not None:
            v = api.attr(title_el, "AXValue") or api.attr(title_el, "AXTitle")
            if isinstance(v, str) and v.strip():
                return v.strip()
        for attr in ("AXPlaceholderValue", "AXHelp"):
            v = api.attr(node, attr)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""

    def _rect(self, node):
        f = self.api.frame(node)
        if not f:
            return None
        x, y, w, h = f
        return (int(round(x)), int(round(y)), int(round(x + w)), int(round(y + h)))

    def _live(self, hwnd, target):
        """Re-check the target before any input: same window frontmost, same element, same place."""
        self._check_cancel()
        entry = self._elements.get(getattr(target, "key", None))
        if entry is None or entry[0] != hwnd:
            raise ValueError()
        _, node, label, rect = entry
        window = self._window(hwnd)
        if self.api.frontmost_pid() != window["pid"]:
            raise RuntimeError()
        if self._label(node, self.api.attr(node, "AXRole") or "") != label or self._rect(node) != rect:
            raise RuntimeError()
        b = window.get("bounds")
        if b and len(b) == 4:
            bx, by, bw, bh = b
            if not (bx <= rect[0] < rect[2] <= bx + bw and by <= rect[1] < rect[3] <= by + bh):
                raise RuntimeError()
        return node, rect

    def click(self, hwnd: int, target) -> str:
        self._need_ax()
        node, rect = self._live(hwnd, target)
        actions = self.api.actions(node) or []
        if "AXPress" in actions:
            if not self.api.perform(node, "AXPress"):
                raise RuntimeError()
            return "AXPress"
        cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
        self.api.post_mouse("move", cx, cy)
        self.sleep(0.08)
        self._live(hwnd, target)
        if tuple(self.api.pointer()) != (cx, cy):
            raise RuntimeError()
        self.api.post_mouse("down", cx, cy)
        self.api.post_mouse("up", cx, cy)
        return "pointer"

    def move_pointer(self, hwnd: int, target) -> str:
        self._need_ax()
        _, rect = self._live(hwnd, target)
        cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
        self.api.post_mouse("move", cx, cy)
        self.sleep(0.05)
        if tuple(self.api.pointer()) != (cx, cy):
            raise RuntimeError()
        return "moved"

    # ---- keyboard -----------------------------------------------------------------
    def type_text(self, hwnd: int, text: str, target=None, replace=False) -> None:
        """Literal text only. Refuses secure fields; stops if focus moves mid-way.

        ``replace=True`` sets the whole AXValue when settable; otherwise (and by
        default) text is inserted at the caret via UTF-16 key events.
        """
        self._need_ax()
        api = self.api
        window = self._window(hwnd)
        if target is not None:
            node, _ = self._live(hwnd, target)
            api.set_attr(node, "AXFocused", True)
        app = api.app_element(window["pid"])
        focused = api.attr(app, "AXFocusedUIElement")
        if focused is None:
            raise RuntimeError()

        def check():
            self._check_cancel()
            if api.frontmost_pid() != window["pid"]:
                raise RuntimeError()
            cur = api.attr(app, "AXFocusedUIElement")
            if cur is None or not api.same(cur, focused):
                raise RuntimeError()
            if api.attr(cur, "AXRole") == SECURE or api.attr(cur, "AXSubrole") == SECURE:
                raise ValueError()
            if target is not None and self._label(cur, api.attr(cur, "AXRole") or "") != target.label:
                raise RuntimeError()

        check()
        if replace and api.settable(focused, "AXValue") and (api.attr(focused, "AXRole") in TEXT_ROLES):
            if not api.set_attr(focused, "AXValue", text):
                raise RuntimeError()
            check()
            return
        units = text.encode("utf-16-le")
        for i in range(0, len(units), 2):  # one UTF-16 unit per event, like SendInput on Windows
            check()
            api.post_unicode(units[i:i + 2].decode("utf-16-le", "surrogatepass"))
        check()

    def press_keys(self, hwnd: int, keys: str, target=None) -> None:
        """Send one portable key combo; with ``target`` it must still have focus."""
        mods, key = map_keys(keys, "darwin")
        window = self._window(hwnd)
        if self.api.frontmost_pid() != window["pid"]:
            raise RuntimeError()
        if target is not None:
            self._need_ax()
            node, _ = self._live(hwnd, target)
            focused = self.api.attr(self.api.app_element(window["pid"]), "AXFocusedUIElement")
            if focused is None or not self.api.same(focused, node):
                raise RuntimeError()
        flags = 0
        for m in mods:
            flags |= FLAGS[m]
        code = KEYCODES[key]
        self.api.post_key(code, True, flags)
        self.api.post_key(code, False, flags)

    # ---- capture ------------------------------------------------------------------
    def capture(self, hwnd=None, *, roi=None, maximum=1024):
        """Return ``(png, bounds)``; bounds are global points ``(l, t, r, b)``."""
        if not self.api.screen_access():
            raise PermissionError(MESSAGES["screen_recording"])
        png, bounds = self.api.capture(hwnd, roi, maximum)
        if not png:
            raise RuntimeError()
        return png, tuple(bounds)

    def select_region(self, timeout=30):
        raise PlatformUnavailable("region")


class MacOverlay:
    """Highlight geometry for macOS; drawing is delegated to an injected panel.

    Cocoa windows must be created on the main thread under a running
    NSApplication loop, which the HUD process does not have yet. Until that
    exists ``get_overlay()`` uses ``NullOverlay`` on macOS; this class keeps the
    coordinate logic (Quartz top-left points -> Cocoa bottom-left) testable.
    """

    def __init__(self, panel, *, screen_height, clock=time.monotonic, auto_hide=8.0):
        self.panel, self.screen_height, self.clock, self.auto_hide = panel, screen_height, clock, auto_hide
        self.visible_until = None

    def cocoa_frame(self, rect, pad=4):
        l, t, r, b = rect
        return (l - pad, self.screen_height - b - pad, (r - l) + 2 * pad, (b - t) + 2 * pad)

    def show(self, rect, label="도깨비", tone="find") -> bool:
        try:
            from cueglide.hud.overlay import TONES, clean_label
            color = TONES.get(tone, TONES["find"])
            text = clean_label(label)
        except Exception:
            color, text = None, str(label)[:24]
        if not rect or rect[2] <= rect[0] or rect[3] <= rect[1]:
            return False
        self.panel.show(self.cocoa_frame(rect), text, color)
        self.visible_until = self.clock() + self.auto_hide
        return True

    def tick(self):
        if self.visible_until is not None and self.clock() >= self.visible_until:
            self.hide()

    def hide(self) -> None:
        self.visible_until = None
        self.panel.hide()

    def flush(self, timeout=2.0) -> bool:
        return True

    def close(self, timeout=2.0) -> None:
        self.hide()
        close = getattr(self.panel, "close", None)
        if close:
            close()


# --------------------------------------------------------------------------------------
# Real pyobjc binding. Not executed on Windows; kept thin so fakes can mirror it.
# --------------------------------------------------------------------------------------
def load_api():
    try:
        import AppKit
        import ApplicationServices as AS
        import Quartz as Q
    except ImportError as exc:
        raise PlatformUnavailable("pyobjc") from exc
    return MacApi(AppKit, AS, Q)


class MacApi:  # pragma: no cover - needs macOS + pyobjc (UNVERIFIED)
    def __init__(self, AppKit, AS, Q):
        self.K, self.AS, self.Q = AppKit, AS, Q

    # permissions
    def trusted(self, prompt=False):
        opts = {self.AS.kAXTrustedCheckOptionPrompt: bool(prompt)}
        return bool(self.AS.AXIsProcessTrustedWithOptions(opts))

    def screen_access(self):
        f = getattr(self.Q, "CGPreflightScreenCaptureAccess", None)
        return bool(f()) if f else True

    def request_screen_access(self):
        f = getattr(self.Q, "CGRequestScreenCaptureAccess", None)
        return bool(f()) if f else True

    # windows / apps
    def windows(self):
        Q = self.Q
        opts = Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements
        rows = Q.CGWindowListCopyWindowInfo(opts, Q.kCGNullWindowID) or []
        out = []
        for r in rows:
            b = r.get("kCGWindowBounds") or {}
            out.append({"id": int(r.get("kCGWindowNumber", 0)), "pid": int(r.get("kCGWindowOwnerPID", 0)),
                        "title": r.get("kCGWindowName") or "", "owner": r.get("kCGWindowOwnerName") or "",
                        "layer": int(r.get("kCGWindowLayer", 0)), "onscreen": bool(r.get("kCGWindowIsOnscreen", 1)),
                        "bounds": (float(b.get("X", 0)), float(b.get("Y", 0)),
                                   float(b.get("Width", 0)), float(b.get("Height", 0)))})
        return out

    def _app(self, pid):
        return self.K.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)

    def bundle_id(self, pid):
        app = self._app(pid)
        return str(app.bundleIdentifier() or "") if app else ""

    def activate(self, pid):
        app = self._app(pid)
        if not app:
            raise RuntimeError()
        app.activateWithOptions_(self.K.NSApplicationActivateIgnoringOtherApps)

    def frontmost_pid(self):
        app = self.K.NSWorkspace.sharedWorkspace().frontmostApplication()
        return int(app.processIdentifier()) if app else None

    # accessibility
    def app_element(self, pid):
        return self.AS.AXUIElementCreateApplication(pid)

    def attr(self, el, name):
        err, value = self.AS.AXUIElementCopyAttributeValue(el, name, None)
        return value if err == 0 else None

    def settable(self, el, name):
        err, ok = self.AS.AXUIElementIsAttributeSettable(el, name, None)
        return err == 0 and bool(ok)

    def set_attr(self, el, name, value):
        return self.AS.AXUIElementSetAttributeValue(el, name, value) == 0

    def actions(self, el):
        err, names = self.AS.AXUIElementCopyActionNames(el, None)
        return list(names or []) if err == 0 else []

    def perform(self, el, action):
        return self.AS.AXUIElementPerformAction(el, action) == 0

    def same(self, a, b):
        return bool(a == b) or bool(self.Q.CFEqual(a, b))

    def frame(self, el):
        pos, size = self.attr(el, "AXPosition"), self.attr(el, "AXSize")
        if pos is None or size is None:
            return None
        ok1, p = self.AS.AXValueGetValue(pos, self.AS.kAXValueCGPointType, None)
        ok2, s = self.AS.AXValueGetValue(size, self.AS.kAXValueCGSizeType, None)
        if not (ok1 and ok2):
            return None
        return (float(p.x), float(p.y), float(s.width), float(s.height))

    # input
    def pointer(self):
        loc = self.Q.CGEventGetLocation(self.Q.CGEventCreate(None))
        return (int(round(loc.x)), int(round(loc.y)))

    def post_mouse(self, kind, x, y):
        Q = self.Q
        kinds = {"move": Q.kCGEventMouseMoved, "down": Q.kCGEventLeftMouseDown, "up": Q.kCGEventLeftMouseUp}
        ev = Q.CGEventCreateMouseEvent(None, kinds[kind], (x, y), Q.kCGMouseButtonLeft)
        Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def post_key(self, code, down, flags):
        Q = self.Q
        ev = Q.CGEventCreateKeyboardEvent(None, code, bool(down))
        Q.CGEventSetFlags(ev, flags)
        Q.CGEventPost(Q.kCGHIDEventTap, ev)

    def post_unicode(self, chars):
        Q = self.Q
        for down in (True, False):
            ev = Q.CGEventCreateKeyboardEvent(None, 0, down)
            Q.CGEventSetFlags(ev, 0)
            Q.CGEventKeyboardSetUnicodeString(ev, len(chars.encode("utf-16-le")) // 2, chars)
            Q.CGEventPost(Q.kCGHIDEventTap, ev)

    # capture (CGWindowListCreateImage is deprecated on macOS 14+ in favour of
    # ScreenCaptureKit but still works; SCK needs an async run loop - phase 2)
    def capture(self, window_id, roi, maximum):
        Q, K = self.Q, self.K
        if roi:
            l, t, r, b = roi
            rect, opt, wid = Q.CGRectMake(l, t, r - l, b - t), Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID
        elif window_id is not None:
            rect, opt, wid = Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, int(window_id)
        else:
            rect, opt, wid = Q.CGRectInfinite, Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID
        image = Q.CGWindowListCreateImage(rect, opt, wid, Q.kCGWindowImageBoundsIgnoreFraming)
        if image is None:
            return None, (0, 0, 0, 0)
        rep = K.NSBitmapImageRep.alloc().initWithCGImage_(image)
        w, h = Q.CGImageGetWidth(image), Q.CGImageGetHeight(image)
        # TODO(phase 2): downscale to `maximum` (Retina images are 2x the point bounds).
        data = rep.representationUsingType_properties_(K.NSBitmapImageFileTypePNG, {})
        if roi:
            bounds = tuple(roi)
        elif window_id is not None:
            info = next((x for x in self.windows() if x["id"] == int(window_id)), None)
            x, y, bw, bh = info["bounds"] if info else (0, 0, w, h)
            bounds = (x, y, x + bw, y + bh)
        else:
            main = Q.CGDisplayBounds(Q.CGMainDisplayID())
            bounds = (main.origin.x, main.origin.y, main.origin.x + main.size.width, main.origin.y + main.size.height)
        return bytes(data), tuple(int(round(v)) for v in bounds)
