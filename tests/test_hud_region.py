import threading
import unittest

from cueglide.hud import region as rg


class FakeWin32:
    def __init__(self, screen=(0, 0, 1920, 1080)):
        self.screen = screen
        self.restored = []

    def virtual_screen(self):
        return self.screen

    def foreground(self):
        return 4242

    def restore_foreground(self, hwnd):
        self.restored.append(hwnd)


class ScriptedSurface:
    """Feeds one scripted mouse/key event into the session per pump."""

    instances = []

    def __init__(self, session, win32, script, clock=None):
        self.session, self.script, self.clock = session, list(script), clock
        self.thread = threading.current_thread().name
        self.destroyed = False
        ScriptedSurface.instances.append(self)

    def pump(self):
        if not self.script:
            return
        ev = self.script.pop(0)
        kind = ev[0]
        if kind == "press":
            self.session.press(*ev[1:])
        elif kind == "move":
            self.session.move(*ev[1:])
        elif kind == "release":
            self.session.release(*ev[1:])
        elif kind in ("esc", "right"):
            self.session.cancel()
        elif kind == "wait":
            self.clock.t += ev[1]

    def destroy(self):
        self.destroyed = True


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FakeOverlay:
    def __init__(self):
        self.calls = []

    def show(self, rect, label, tone="find"):
        self.calls.append((rect, label, tone))
        return True


def selector(script, screen=(0, 0, 1920, 1080), overlay=None):
    clock = Clock()
    win = FakeWin32(screen)
    holder = {}

    def factory(session, win32):
        holder["s"] = ScriptedSurface(session, win32, script, clock)
        return holder["s"]

    sel = rg.RegionSelector(win32=win, surface_factory=factory, overlay=overlay, clock=clock, sleep=lambda s: None)
    return sel, win, holder


class SessionTests(unittest.TestCase):
    def test_drag_any_direction_normalizes(self):
        s = rg.DragSession((0, 0, 1920, 1080))
        s.press(500, 400)
        self.assertEqual(s.move(300, 100), (300, 100, 500, 400))
        self.assertEqual(s.size_text(), "200 × 300")
        self.assertEqual(s.release(310, 120), (310, 120, 500, 400))
        self.assertEqual(s.reason, "selected")
        self.assertTrue(s.done)
        s.press(0, 0)  # ignored after done
        self.assertEqual(s.result, (310, 120, 500, 400))

    def test_tiny_drag_is_click_40px(self):
        s = rg.DragSession((0, 0, 1920, 1080))
        s.press(100, 100)
        self.assertEqual(s.release(105, 103), (82, 81, 122, 121))
        self.assertEqual(s.reason, "click")

    def test_thin_drag_counts_as_click(self):
        s = rg.DragSession((0, 0, 1920, 1080))
        s.press(100, 100)
        r = s.release(400, 104)
        self.assertEqual((r[2] - r[0], r[3] - r[1]), (40, 40))

    def test_click_box_stays_on_screen_and_negative_monitor(self):
        s = rg.DragSession((-1920, -100, 1920, 1080))
        s.press(-1919, -99)
        self.assertEqual(s.release(-1919, -99), (-1920, -100, -1880, -60))
        s = rg.DragSession((0, 0, 1920, 1080))
        s.press(1919, 1079)
        self.assertEqual(s.release(1919, 1079), (1880, 1040, 1920, 1080))

    def test_negative_drag_across_monitors_clamped(self):
        s = rg.DragSession((-2560, 0, 1920, 1440))
        s.press(-2000, 200)
        s.move(-9999, 99999)
        self.assertEqual(s.release(300, 500), (-2000, 200, 300, 500))
        s2 = rg.DragSession((-2560, 0, 1920, 1440))
        s2.press(-2000, 200)
        self.assertEqual(s2.release(-9999, 99999), (-2560, 200, -2000, 1439))

    def test_release_without_press_and_cancel(self):
        s = rg.DragSession()
        self.assertIsNone(s.release(10, 10))
        self.assertIsNone(s.move(10, 10))
        s.cancel()
        self.assertEqual((s.done, s.result, s.reason), (True, None, "cancel"))


class SelectorTests(unittest.TestCase):
    def test_drag_selects_highlights_restores_focus(self):
        ov = FakeOverlay()
        sel, win, h = selector([("press", 100, 100), ("move", 300, 250), ("release", 400, 300)], overlay=ov)
        self.assertEqual(sel.select(30), (100, 100, 400, 300))
        self.assertEqual(sel.last_reason, "selected")
        self.assertEqual(ov.calls, [((100, 100, 400, 300), "도깨비 · 선택 영역", "find")])
        self.assertEqual(win.restored, [4242])
        self.assertTrue(h["s"].destroyed)
        self.assertEqual(h["s"].thread, "dokkaebi-region")
        self.assertFalse(sel.busy)

    def test_escape_and_right_click_cancel(self):
        for key in ("esc", "right"):
            ov = FakeOverlay()
            sel, win, h = selector([("press", 10, 10), ("move", 200, 200), (key,)], overlay=ov)
            self.assertIsNone(sel.select(30))
            self.assertEqual(sel.last_reason, "cancel")
            self.assertEqual(ov.calls, [])
            self.assertEqual(win.restored, [4242])

    def test_timeout_returns_none(self):
        sel, win, h = selector([("press", 10, 10)] + [("wait", 5.0)] * 10)
        self.assertIsNone(sel.select(30))
        self.assertEqual(sel.last_reason, "timeout")
        self.assertTrue(h["s"].destroyed)

    def test_external_cancel(self):
        gate = threading.Event()

        class Blocking:
            def __init__(self, session, win32):
                self.destroyed = False

            def pump(self):
                gate.set()

            def destroy(self):
                self.destroyed = True

        sel = rg.RegionSelector(win32=FakeWin32(), surface_factory=Blocking)
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("r", sel.select(30)))
        t.start()
        self.assertTrue(gate.wait(2))
        self.assertTrue(sel.busy)
        self.assertIsNone(sel.select(1))  # second caller refused while busy
        self.assertEqual(sel.last_reason, "busy")
        sel.cancel()
        t.join(2)
        self.assertIsNone(out["r"])

    def test_surface_failure_is_none_without_leaking_message(self):
        def broken(session, win32):
            raise RuntimeError("tcl C:/secret")

        win = FakeWin32()
        sel = rg.RegionSelector(win32=win, surface_factory=broken)
        self.assertIsNone(sel.select(5))
        self.assertEqual((sel.last_reason, sel.error), ("error", "RuntimeError"))
        self.assertEqual(win.restored, [4242])

    def test_click_on_left_monitor(self):
        sel, _, _ = selector([("press", -500, 300), ("release", -500, 300)], screen=(-1920, 0, 1920, 1080))
        self.assertEqual(sel.select(30), (-520, 280, -480, 320))
        self.assertEqual(sel.last_reason, "click")


if __name__ == "__main__":
    unittest.main()
