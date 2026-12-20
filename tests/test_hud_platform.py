"""Platform layer tests. macOS is exercised only through a fake MacApi (UNVERIFIED on a Mac)."""
import sys
import threading
import types

import pytest

from cueglide.hud import platform as plat
from cueglide.hud.platform import base
from cueglide.hud.platform import macos
from cueglide.hud.tools import Desktop as WinDesktop, DesktopError, Tools


# ---------------------------------------------------------------- fake macOS -----
class El:
    def __init__(self, role, title="", frame=None, children=(), actions=("AXPress",), subrole=None, **attrs):
        self.a = {"AXRole": role, "AXTitle": title, "AXChildren": list(children), "AXSubrole": subrole, **attrs}
        self.frame, self.actions = frame, list(actions)


class FakeApi:
    def __init__(self, trusted=True, screen=True):
        self.ok_trusted, self.ok_screen = trusted, screen
        self.field = El("AXTextField", "검색", (110, 60, 200, 24), actions=())
        self.secret = El("AXTextField", "암호", (110, 100, 200, 24), subrole="AXSecureTextField", actions=())
        self.button = El("AXButton", "확인", (120, 140, 80, 30))
        self.group = El("AXGroup", "", (100, 50, 400, 300), children=[self.button, self.secret])
        self.win = El("AXWindow", "새 탭 - Chrome", (100, 50, 800, 600), children=[self.field, self.group])
        self.app = El("AXApplication", children=[self.win])
        self.app.a["AXWindows"] = [self.win]
        self.app.a["AXFocusedUIElement"] = self.field
        self.front, self.ptr = 501, (0, 0)
        self.calls, self.settable_value = [], True
        self.rows = [{"id": 77, "pid": 501, "title": "새 탭 - Chrome", "layer": 0, "onscreen": True,
                      "bounds": (100, 50, 800, 600)},
                     {"id": 5, "pid": 9, "title": "Menubar", "layer": 25, "onscreen": True, "bounds": (0, 0, 1, 1)}]

    def trusted(self, prompt=False): self.calls.append(("trusted", prompt)); return self.ok_trusted
    def screen_access(self): return self.ok_screen
    def request_screen_access(self): self.calls.append(("request_screen",)); return False
    def windows(self): return list(self.rows)
    def bundle_id(self, pid): return {501: "com.google.Chrome", 600: "com.apple.TextEdit"}.get(pid, "x.y")
    def activate(self, pid): self.calls.append(("activate", pid)); self.front = pid
    def frontmost_pid(self): return self.front
    def app_element(self, pid): return self.app
    def attr(self, el, name): return el.a.get(name)
    def settable(self, el, name): return self.settable_value
    def set_attr(self, el, name, value): self.calls.append(("set", el.a["AXRole"], name, value)); el.a[name] = value; return True
    def actions(self, el): return el.actions
    def perform(self, el, action): self.calls.append(("perform", el.a["AXTitle"], action)); return True
    def same(self, a, b): return a is b
    def frame(self, el): return el.frame
    def pointer(self): return self.ptr

    def post_mouse(self, kind, x, y):
        self.calls.append(("mouse", kind, x, y))
        if kind == "move":
            self.ptr = (x, y)

    def post_key(self, code, down, flags): self.calls.append(("key", code, down, flags))
    def post_unicode(self, chars): self.calls.append(("uni", chars))
    def capture(self, wid, roi, maximum): return b"\x89PNG", (100, 50, 900, 650)


class Run:
    def __init__(self, api=None, code=0, spawn=None):
        self.args, self.code, self.api, self.spawn = [], code, api, spawn

    def __call__(self, argv, **kw):
        assert kw.get("shell") is False
        self.args.append(argv)
        if self.spawn:
            self.api.rows.append(self.spawn)
        return types.SimpleNamespace(returncode=self.code)


def mac(api=None, **kw):
    api = api or FakeApi()
    return macos.MacDesktop(api, sleep=lambda s: None, **kw), api


# ---------------------------------------------------------------- protocol -------
def test_windows_desktop_and_overlay_satisfy_protocol_without_touching_os():
    assert base.missing(WinDesktop, [m for m in base.DESKTOP_METHODS if m != "capture"]) == []
    adapter = plat.WindowsDesktop(inner=WinDesktop(), capture=lambda h, roi=None, **k: (b"png", (0, 0, 1, 1)))
    assert isinstance(adapter, base.Desktop) and base.missing(adapter) == []
    assert adapter.capture(5, roi=(0, 0, 1, 1)) == (b"png", (0, 0, 1, 1))
    from cueglide.hud.overlay import Overlay
    assert base.missing(Overlay, base.OVERLAY_METHODS) == []
    assert isinstance(base.NullOverlay(), base.Overlay)
    assert isinstance(mac()[0], base.Desktop)


def test_windows_adapter_delegates_and_forwards_cancel_event():
    calls = []

    class Inner:
        def click(self, hwnd, target): calls.append(("click", hwnd, target)); return "ok"
        def click_vision(self, hwnd, t): return "vision"

    inner = Inner()
    a = plat.WindowsDesktop(inner=inner, select=lambda timeout, overlay: (1, 2, 3, 4))
    ev = threading.Event()
    a.cancel_event = ev
    assert inner.cancel_event is ev
    assert a.click(9, "t") == "ok" and a.click_vision(9, {}) == "vision"
    assert a.select_region(timeout=5) == (1, 2, 3, 4)
    assert calls == [("click", 9, "t")]


def test_mapping_table_covers_protocol():
    names = {row[0] for row in base.WINDOWS_MAPPING}
    assert set(base.DESKTOP_METHODS) <= names and {"overlay", "select_region"} <= names


# ---------------------------------------------------------------- factory --------
def test_get_desktop_picks_backend_per_platform():
    assert isinstance(plat.get_desktop("win32", inner=object()), plat.WindowsDesktop)
    d = plat.get_desktop("darwin", api=FakeApi())
    assert isinstance(d, macos.MacDesktop)
    with pytest.raises(plat.PlatformUnavailable) as e:
        plat.get_desktop("linux")
    assert e.value.code == "platform" and "Windows 또는 macOS" in e.value.say
    assert isinstance(plat.get_overlay("darwin"), base.NullOverlay)
    assert plat.capabilities("darwin").verified is False and plat.capabilities("win32").verified
    assert plat.capabilities("linux").click is False


def test_missing_pyobjc_gives_korean_install_hint(monkeypatch):
    for name in ("AppKit", "ApplicationServices", "Quartz"):
        monkeypatch.setitem(sys.modules, name, None)  # forces ImportError
    d = plat.get_desktop("darwin")  # lazy: no import yet
    with pytest.raises(plat.PlatformUnavailable) as e:
        d.list_windows()
    assert e.value.code == "pyobjc" and "pyobjc" in e.value.say and isinstance(e.value, RuntimeError)


# ---------------------------------------------------------------- keys -----------
def test_key_mapping_cmd_on_mac_and_refusals():
    assert base.map_keys("ctrl+l", "darwin") == (("cmd",), "l")
    assert base.map_keys("Ctrl+V", "darwin") == (("cmd",), "v")
    assert base.map_keys("alt+f4", "darwin") == (("cmd",), "w")  # close window, not quit
    assert base.map_keys("ctrl+l", "win32") == (("ctrl",), "l")
    with pytest.raises(plat.PlatformUnavailable):
        base.map_keys("win+r", "darwin")
    with pytest.raises(ValueError):
        base.map_keys("cmd+q", "darwin")


def test_mac_press_keys_with_target_requires_target_focus():
    d, api = mac()
    field, btn = d.snapshot(77)
    d.press_keys(77, "enter", target=field)  # field is focused
    assert api.calls[-1] == ("key", 36, False, 0)
    n = len(api.calls)
    with pytest.raises(RuntimeError):
        d.press_keys(77, "enter", target=btn)  # focus is elsewhere
    assert not any(c[0] == "key" for c in api.calls[n:])
    with pytest.raises(ValueError):
        d.press_keys(77, "enter", target=macos.Target("mac:77:99", "x", "Button", (0, 0, 1, 1)))


def test_windows_adapter_press_keys_passes_target_and_never_drops_it():
    seen = []

    class New:
        def press_keys(self, hwnd, keys, target=None): seen.append((hwnd, keys, target))

    class Old:
        def press_keys(self, hwnd, keys): seen.append(("old", keys))

    plat.WindowsDesktop(inner=New()).press_keys(4, "enter", target="t")
    plat.WindowsDesktop(inner=New()).press_keys(4, "tab")
    assert seen == [(4, "enter", "t"), (4, "tab", None)]
    with pytest.raises(TypeError):
        plat.WindowsDesktop(inner=Old()).press_keys(4, "enter", target="t")
    assert ("old", "enter") not in seen  # no unchecked retry without target


def test_mac_press_keys_posts_command_flag_only_when_frontmost():
    d, api = mac()
    d.press_keys(77, "ctrl+l")
    assert api.calls[-2:] == [("key", 37, True, 1 << 20), ("key", 37, False, 1 << 20)]
    api.front = 1
    with pytest.raises(RuntimeError):
        d.press_keys(77, "enter")


# ---------------------------------------------------------------- windows/apps ---
def test_mac_list_windows_filters_layers_and_canonicalises_app():
    d, api = mac()
    assert d.list_windows() == [{"hwnd": 77, "title": "새 탭 - Chrome", "app": "chrome", "pid": 501,
                                 "bounds": (100, 50, 800, 600)}]
    api.rows[0]["title"] = ""  # no screen-recording permission -> AX title fallback
    assert d.list_windows()[0]["title"] == "새 탭 - Chrome"


def test_mac_open_app_uses_open_b_without_shell_and_focuses():
    api = FakeApi()
    api.front = 1
    run = Run(api, spawn={"id": 90, "pid": 600, "title": "제목 없음", "layer": 0, "bounds": (0, 0, 10, 10)})
    d, _ = mac(api, run=run)
    w = d.open_app("notepad")
    assert run.args == [["/usr/bin/open", "-b", "com.apple.TextEdit"]]
    assert w["hwnd"] == 90 and w["app"] == "notepad" and api.front == 600
    with pytest.raises(plat.PlatformUnavailable):
        d.open_app("paint")
    with pytest.raises(ValueError):
        d.open_app("terminal")


def test_mac_open_app_errors_map_to_desktop_error_codes():
    d, _ = mac(run=Run(code=1))
    with pytest.raises(DesktopError) as e:
        d.open_app("chrome")
    assert e.value.code == "launch"
    ticks = iter(range(100))
    d, _ = mac(run=Run(), clock=lambda: next(ticks), launch_timeout=3)
    d.api.rows.clear()
    with pytest.raises(DesktopError) as e:
        d.open_app("chrome")
    assert e.value.code == "window_missing"


def test_mac_focus_failure_is_foreground_error():
    d, api = mac()
    api.activate = lambda pid: None
    api.front = 1
    with pytest.raises(DesktopError) as e:
        d.focus_window(d.list_windows()[0])
    assert e.value.code == "foreground"


# ---------------------------------------------------------------- AX tree --------
def test_mac_snapshot_skips_secure_fields_and_returns_targets():
    d, api = mac()
    ts = d.snapshot(77)
    assert [(t.label, t.role, t.rect) for t in ts] == [("검색", "Edit", (110, 60, 310, 84)),
                                                      ("확인", "Button", (120, 140, 200, 170))]
    assert all("암호" != t.label for t in ts)


def test_mac_requires_accessibility_permission_with_guidance():
    d, _ = mac(FakeApi(trusted=False))
    with pytest.raises(PermissionError) as e:
        d.snapshot(77)
    assert "손쉬운 사용" in str(e.value)
    assert any("손쉬운 사용" in m for m in d.request_permissions())


def test_mac_click_prefers_axpress_and_rechecks_target():
    d, api = mac()
    btn = [t for t in d.snapshot(77) if t.label == "확인"][0]
    assert d.click(77, btn) == "AXPress"
    assert ("perform", "확인", "AXPress") in api.calls
    api.button.frame = (300, 300, 80, 30)  # moved since snapshot
    with pytest.raises(RuntimeError):
        d.click(77, btn)
    with pytest.raises(ValueError):
        d.click(77, macos.Target("mac:77:99", "x", "Button", (0, 0, 1, 1)))


def test_mac_click_without_axpress_uses_pointer_and_verifies_position():
    d, api = mac()
    api.button.actions = []
    btn = [t for t in d.snapshot(77) if t.label == "확인"][0]
    assert d.click(77, btn) == "pointer"
    assert [c for c in api.calls if c[0] == "mouse"] == [("mouse", "move", 160, 155), ("mouse", "down", 160, 155),
                                                        ("mouse", "up", 160, 155)]


def test_mac_click_refused_when_other_app_frontmost_or_cancelled():
    d, api = mac()
    btn = d.snapshot(77)[1]
    api.front = 2
    with pytest.raises(RuntimeError):
        d.click(77, btn)
    api.front = 501
    d.cancel_event = threading.Event()
    d.cancel_event.set()
    with pytest.raises(RuntimeError):
        d.click(77, btn)


# ---------------------------------------------------------------- typing ---------
def test_mac_type_text_replace_sets_whole_value_literally():
    d, api = mac()
    d.type_text(77, "{Enter}^a 안녕", None, replace=True)
    assert ("set", "AXTextField", "AXValue", "{Enter}^a 안녕") in api.calls
    assert not any(c[0] in ("key", "uni") for c in api.calls)


def test_mac_type_text_default_inserts_at_caret_without_replacing():
    d, api = mac()
    d.type_text(77, "안녕{Enter}", None)
    assert not any(c[0] == "set" and c[2] == "AXValue" for c in api.calls)
    assert "".join(c[1] for c in api.calls if c[0] == "uni") == "안녕{Enter}"


def test_windows_adapter_passes_replace_through():
    seen = []

    class Inner:
        def type_text(self, hwnd, text, target=None, replace=False): seen.append((hwnd, text, target, replace))

    a = plat.WindowsDesktop(inner=Inner())
    a.type_text(3, "x")
    a.type_text(3, "y", "t", replace=True)
    assert seen == [(3, "x", None, False), (3, "y", "t", True)]


def test_mac_type_text_falls_back_to_unicode_events_per_utf16_unit():
    d, api = mac()
    api.settable_value = False
    d.type_text(77, "a😀", None)
    uni = [c[1] for c in api.calls if c[0] == "uni"]
    assert len(uni) == 3 and uni[0] == "a"


def test_mac_type_text_refuses_secure_field_and_focus_change():
    d, api = mac()
    api.app.a["AXFocusedUIElement"] = api.secret
    with pytest.raises(ValueError):
        d.type_text(77, "pw", None)
    api.app.a["AXFocusedUIElement"] = api.field
    api.settable_value = False
    seen = []

    def post(ch):
        seen.append(ch)
        api.app.a["AXFocusedUIElement"] = api.button  # focus jumps mid-typing
    api.post_unicode = post
    with pytest.raises(RuntimeError):
        d.type_text(77, "abc", None)
    assert seen == ["a"]


# ---------------------------------------------------------------- capture/region -
def test_mac_capture_requires_screen_recording():
    d, _ = mac()
    assert d.capture(77) == (b"\x89PNG", (100, 50, 900, 650))
    d, _ = mac(FakeApi(screen=False))
    with pytest.raises(PermissionError) as e:
        d.capture(77)
    assert "화면 기록" in str(e.value)
    with pytest.raises(plat.PlatformUnavailable):
        d.select_region()


def test_mac_overlay_converts_to_cocoa_coordinates():
    class Panel:
        def __init__(self): self.shown, self.hidden = [], 0
        def show(self, frame, text, color): self.shown.append((frame, text))
        def hide(self): self.hidden += 1
    t = [0.0]
    p = Panel()
    o = macos.MacOverlay(p, screen_height=900, clock=lambda: t[0])
    assert isinstance(o, base.Overlay)
    assert o.show((100, 50, 300, 90), "도깨비 · 확인")
    assert p.shown[0][0] == (96, 900 - 90 - 4, 208, 48)
    assert not o.show((5, 5, 5, 5))
    t[0] = 9
    o.tick()
    assert p.hidden == 1


# ---------------------------------------------------------------- integration ----
def test_tools_run_end_to_end_on_fake_mac_backend():
    d, api = mac()
    tools = Tools(desktop=d)
    ctx = {}
    r = tools.run("focus_window", {"query": "chrome"}, ctx)
    assert r["ok"] and ctx["window"]["hwnd"] == 77
    r = tools.run("find", {"query": "확인"}, ctx)
    assert r["ok"] and r["data"][0]["name"] == "확인"
    r = tools.run("click", {}, ctx)
    assert r["ok"], r
    assert ("perform", "확인", "AXPress") in api.calls
    r = tools.run("press_keys", {"keys": "win+r"}, ctx)
    assert not r["ok"] and r["key"] == "server.error.platform"


# ---------------------------------------------------------------- mini mode window -
from cueglide.hud.platform import window as win  # noqa: E402


class FakeUser32:
    def __init__(self):
        self.owner = {10: 4000, 11: 999}
        self.titles = {10: "도깨비 · DOKKAEBI", 11: "도깨비 · DOKKAEBI"}
        self.zoomed, self.calls = set(), []
        self.areas = {"left": (-1920, 0, 0, 1040), "main": (0, 0, 2560, 1400)}

    def is_window(self, h): return h in self.owner
    def pid(self, h): return self.owner[h]
    def restore_if_needed(self, h):
        if h in self.zoomed:
            self.calls.append(("restore", h)); self.zoomed.discard(h)
    def set_pos(self, *a): self.calls.append(("pos",) + a)
    def rect(self, h): return (100, 200, 520, 350)
    def work_area(self, x, y): return self.areas["left" if x < 0 else "main"]
    def title(self, h): return self.titles[h]
    def windows(self): return list(self.owner)


def wm():
    api = FakeUser32()
    return win.Win32WindowManager(api), api


def test_window_bounds_set_without_activation_and_restores_maximised():
    m, api = wm()
    api.zoomed.add(10)
    m.set_window_bounds(10, 30, 40, 420, 150, pids={4000})
    assert api.calls == [("restore", 10), ("pos", 10, 0, 30, 40, 420, 150, win.SWP_NOZORDER | win.SWP_NOACTIVATE)]
    assert m.get_window_bounds(10) == (100, 200, 420, 150)


def test_window_api_refuses_windows_we_did_not_launch():
    m, api = wm()
    with pytest.raises(PermissionError):
        m.set_window_bounds(11, 0, 0, 420, 150, pids={4000})
    with pytest.raises(PermissionError):
        m.set_topmost(11, True, pids={4000})
    with pytest.raises(PermissionError):
        m.set_window_bounds(10, 0, 0, 420, 150, pids=set())
    with pytest.raises(ValueError):
        m.set_window_bounds(12345, 0, 0, 420, 150, pids={4000})  # not a window
    assert api.calls == []


def test_window_api_rejects_bad_sizes_and_values():
    m, api = wm()
    for bad in [(0, 0, 50, 150), (0, 0, 420, 20), (0, 0, 99999, 150), (float("nan"), 0, 420, 150), (True, 0, 420, 150)]:
        with pytest.raises(ValueError):
            m.set_window_bounds(10, *bad)
    with pytest.raises(ValueError):
        m.set_topmost(10, 1)
    assert api.calls == []


def test_topmost_on_and_off():
    m, api = wm()
    m.set_topmost(10, True, pids={4000})
    m.set_topmost(10, False)
    flags = win.SWP_NOMOVE | win.SWP_NOSIZE | win.SWP_NOACTIVATE
    assert api.calls == [("pos", 10, -1, 0, 0, 0, 0, flags), ("pos", 10, -2, 0, 0, 0, 0, flags)]


def test_work_area_per_monitor_and_find_own_windows():
    m, _ = wm()
    assert m.get_work_area((-500, 300)) == (-1920, 0, 0, 1040)
    assert m.get_work_area((10.4, 5)) == (0, 0, 2560, 1400)
    assert m.find_windows("도깨비 · DOKKAEBI", {4000}) == [10]
    assert m.find_windows("도깨비 · DOKKAEBI", set()) == []
    assert m.window_pid(10) == 4000


def test_clamp_bounds_keeps_window_on_screen():
    area = (0, 0, 1920, 1040)
    assert win.clamp_bounds((5000, 5000, 420, 150), area) == (1500, 890, 420, 150)
    assert win.clamp_bounds((-800, -50, 420, 150), area) == (0, 0, 420, 150)
    assert win.clamp_bounds((-2500, 10, 420, 520), (-1920, 0, 0, 1040)) == (-1920, 10, 420, 520)
    assert win.clamp_bounds((0, 0, 5000, 3000), area) == (0, 0, 1920, 1040)
    assert win.clamp_bounds((0, 0, 10, 10), area) == (0, 0, 200, 100)
    with pytest.raises(ValueError):
        win.clamp_bounds((0, 0, 420, 150), (10, 10, 10, 10))


def test_window_manager_factory_and_mac_stub():
    assert isinstance(plat.get_window_manager("win32", api=FakeUser32()), win.Win32WindowManager)
    mm = plat.get_window_manager("darwin")
    for call in (lambda: mm.set_window_bounds(1, 0, 0, 420, 150), lambda: mm.set_topmost(1, True),
                 lambda: mm.get_work_area((0, 0)), lambda: mm.find_windows("x", {1})):
        with pytest.raises(plat.PlatformUnavailable) as e:
            call()
        assert e.value.code == "window" and "미니 모드" in e.value.say
    with pytest.raises(plat.PlatformUnavailable):
        plat.get_window_manager("linux")


# ---------------------------------------------------------------- foreground tracker -
import time as _time  # noqa: E402
from cueglide.hud.platform import foreground as fg  # noqa: E402


class FakeFg:
    """hwnd -> (pid, class, visible); child 101 belongs to top-level 100."""

    def __init__(self):
        self.wins = {100: (500, "Chrome_WidgetWin_1", True), 200: (600, "Notepad", True),
                     300: (4000, "Chrome_WidgetWin_1", True),  # HUD browser
                     400: (77, "Shell_TrayWnd", True), 500: (700, "Hidden", False),
                     600: (os_pid := __import__("os").getpid(), "TkTopLevel", True)}
        self.parents = {101: 100}
        self.fore, self.hook_error, self.hook_events, self.stopped = 0, None, [], False

    def foreground(self): return self.fore
    def root(self, h): return self.parents.get(h, h)
    def is_window(self, h): return h in self.wins
    def visible(self, h): return self.wins[h][2]
    def class_name(self, h): return self.wins[h][1]
    def pid(self, h): return self.wins[h][0]

    def run_hook(self, observe, ready, stop):
        if self.hook_error:
            raise self.hook_error
        ready.set()
        for h in self.hook_events:
            observe(h)
        stop.wait(5)

    def stop_hook(self): self.stopped = True


def tracker(exclude=lambda: {4000}, **kw):
    api = FakeFg()
    t = [0.0]
    return fg.ForegroundTracker(api, exclude_pids=exclude, clock=lambda: t[0], **kw), api, t


def test_foreground_records_last_non_hud_top_level_window_with_time():
    tr, api, t = tracker()
    t[0] = 1.5
    assert tr.observe(101)  # child -> top-level 100
    t[0] = 2.0
    for h in (300, 400, 500, 600, 0, 999):  # HUD browser, taskbar, hidden, own process, none, dead
        assert not tr.observe(h)
    assert tr.previous_foreground_hwnd() == 100 and tr.last() == {"hwnd": 100, "pid": 500, "at": 1.5}
    tr.observe(200)
    assert tr.previous_foreground_hwnd() == 200


def test_foreground_exclude_callable_is_reevaluated_and_fails_closed():
    pids = {4000}
    tr, api, _ = tracker(exclude=lambda: pids)
    tr.observe(100); tr.observe(200)
    pids.add(600)  # Notepad pid learned late as a HUD pid
    assert tr.previous_foreground_hwnd() == 100  # falls back to the older valid record
    del api.wins[100]  # window closed
    assert tr.previous_foreground_hwnd() is None

    def boom(): raise RuntimeError("x")
    tr2, _, _ = tracker(exclude=boom)
    assert not tr2.observe(200)
    tr2.set_exclude_pids(lambda: set())
    tr2.observe(200)
    tr2.set_exclude_pids(boom)
    assert tr2.previous_foreground_hwnd() is None


def test_foreground_hook_thread_and_stop():
    tr, api, _ = tracker()
    api.fore = 300  # HUD in front at start: ignored
    api.hook_events = [200, 300]
    tr.start()
    deadline = _time.monotonic() + 2
    while tr.previous_foreground_hwnd() != 200 and _time.monotonic() < deadline:
        _time.sleep(0.01)
    assert tr.mode == "hook" and tr.previous_foreground_hwnd() == 200
    tr.stop()
    assert api.stopped and tr._thread is None


def test_foreground_poll_fallback_when_hook_fails():
    tr, api, _ = tracker(interval=0.01)
    api.hook_error = OSError("no hook")
    api.fore = 100
    tr.start()
    deadline = _time.monotonic() + 2
    while tr.previous_foreground_hwnd() != 200 and _time.monotonic() < deadline:
        api.fore = 200
        _time.sleep(0.02)
    assert tr.mode == "poll" and tr.previous_foreground_hwnd() == 200
    tr.stop()
    assert not api.stopped


def test_foreground_factory_and_mac_stub():
    t = plat.get_foreground_tracker(lambda: {1}, system="win32", api=FakeFg())
    assert isinstance(t, fg.ForegroundTracker)
    m = plat.get_foreground_tracker(lambda: {1}, system="darwin")
    assert m.start() is m and m.previous_foreground_hwnd() is None
    m.stop()
