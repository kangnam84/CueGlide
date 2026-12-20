import threading
import unittest

from cueglide.hud import overlay as ov


class FakeWin32:
    def __init__(self, screen=(0, 0, 1920, 1080), scale=1.0):
        self.screen, self.scale = screen, scale
        self.calls = []
        self.styles = {}

    def set_thread_dpi_aware(self):
        self.calls.append("dpi")
        return True

    def virtual_screen(self):
        return self.screen

    def scale_at(self, x, y):
        return self.scale

    def get_ex_style(self, hwnd):
        return self.styles.get(hwnd, ov.WS_EX_APPWINDOW)

    def set_ex_style(self, hwnd, style):
        self.styles[hwnd] = style


class FakeSurface:
    def __init__(self, win32):
        self.win32 = win32
        self.events = []
        self.threads = set()
        self.layout = None

    def _mark(self, *event):
        self.threads.add(threading.current_thread().name)
        self.events.append(event)

    def show(self, layout):
        self.layout = layout
        self._mark("show", layout)

    def hide(self):
        self._mark("hide")

    def animate(self, t):
        self._mark("animate")

    def pump(self):
        self.threads.add(threading.current_thread().name)

    def destroy(self):
        self._mark("destroy")


class Clock:
    def __init__(self):
        self.t = 100.0
        self.lock = threading.Lock()

    def __call__(self):
        with self.lock:
            return self.t

    def advance(self, dt):
        with self.lock:
            self.t += dt


class PlanTests(unittest.TestCase):
    def test_style_is_click_through_and_never_activates(self):
        style = ov.click_through_style(ov.WS_EX_APPWINDOW | 0x100)
        for flag in (ov.WS_EX_TRANSPARENT, ov.WS_EX_LAYERED, ov.WS_EX_TOOLWINDOW, ov.WS_EX_NOACTIVATE, 0x100):
            self.assertTrue(style & flag, hex(flag))
        self.assertFalse(style & ov.WS_EX_APPWINDOW)

    def test_frame_surrounds_rect_and_label_sits_above(self):
        lay = ov.plan((200, 300, 600, 340), "도깨비 · 주소창", screen=(0, 0, 1920, 1080))
        l, t, r, b = lay.box
        self.assertEqual((lay.x + l, lay.y + t, lay.x + r, lay.y + b), (200, 300, 600, 340))
        self.assertLess(lay.label_box[3], t)  # above the target
        self.assertLessEqual(l - lay.pad, 0 + lay.pad)  # window includes the glow margin
        self.assertGreaterEqual(lay.width, 400 + 2 * lay.pad)
        self.assertEqual(lay.label_text, "도깨비 · 주소창")

    def test_negative_coordinates_on_left_monitor(self):
        screen = (-1920, -200, 1920, 1080)
        lay = ov.plan((-1800, -180, -1500, -120), "x", screen=screen)
        self.assertLess(lay.x, -1800)
        self.assertEqual((lay.x + lay.box[0], lay.y + lay.box[1]), (-1800, -180))
        # no room above (-180 - pad - label < -200) -> label below the frame
        self.assertGreater(lay.label_box[1], lay.box[3])
        self.assertGreaterEqual(lay.y, screen[1])

    def test_top_edge_puts_label_below_and_full_screen_puts_it_inside(self):
        lay = ov.plan((10, 0, 300, 40), "x", screen=(0, 0, 1920, 1080))
        self.assertGreater(lay.label_box[1], lay.box[3])
        full = ov.plan((0, 0, 1920, 1080), "x", screen=(0, 0, 1920, 1080))
        lx0, ly0, lx1, ly1 = full.label_box
        bx0, by0, bx1, by1 = full.box
        self.assertTrue(bx0 <= lx0 and by0 <= ly0 and lx1 <= bx1 and ly1 <= by1)

    def test_clips_to_desktop_and_rejects_empty(self):
        lay = ov.plan((1800, 500, 5000, 600), "x", screen=(0, 0, 1920, 1080))
        self.assertEqual(lay.x + lay.box[2], 1920)
        self.assertIsNone(ov.plan((5000, 5000, 5100, 5100), "x", screen=(0, 0, 1920, 1080)))
        self.assertIsNone(ov.plan((10, 10, 10, 50), "x"))
        self.assertIsNone(ov.plan(("a", 1, 2, 3), "x"))
        self.assertIsNone(ov.plan(None, "x"))

    def test_swapped_corners_and_float_input(self):
        lay = ov.plan((600.4, 340, 200, 300.6), "x", screen=(0, 0, 1920, 1080))
        self.assertEqual((lay.x + lay.box[0], lay.y + lay.box[1]), (200, 301))

    def test_label_stays_on_screen_at_right_edge(self):
        lay = ov.plan((1880, 500, 1915, 520), "아주 긴 라벨 텍스트입니다", screen=(0, 0, 1920, 1080))
        self.assertLessEqual(lay.x + lay.label_box[2], 1920)

    def test_dpi_scale_grows_margins(self):
        a = ov.plan((200, 300, 600, 340), "x", screen=(0, 0, 4000, 4000), scale=1.0)
        b = ov.plan((200, 300, 600, 340), "x", screen=(0, 0, 4000, 4000), scale=2.0)
        self.assertEqual(b.pad, 2 * a.pad)
        self.assertGreater(b.label_box[3] - b.label_box[1], a.label_box[3] - a.label_box[1])

    def test_label_cleanup_and_unknown_tone(self):
        lay = ov.plan((0, 100, 50, 150), "  a\n b  ", tone="weird")
        self.assertEqual((lay.label_text, lay.tone), ("a b", "find"))
        self.assertEqual(ov.plan((0, 100, 50, 150), "").label_text, "도깨비")
        self.assertEqual(len(ov.clean_label("가" * 80)), ov.LABEL_MAX)
        self.assertEqual(set(ov.TONES), {"find", "act"})


class OverlayTests(unittest.TestCase):
    def make(self, **kw):
        self.clock = Clock()
        self.win = FakeWin32(**kw)
        self.surfaces = []

        def factory(win32):
            s = FakeSurface(win32)
            self.surfaces.append(s)
            return s

        o = ov.Overlay(win32=self.win, ui_factory=factory, clock=self.clock)
        self.addCleanup(o.close)
        return o

    def test_show_runs_on_overlay_thread_with_layout(self):
        o = self.make()
        self.assertTrue(o.available)
        self.assertTrue(o.show((100, 200, 300, 240), "도깨비 · 주소창", tone="act"))
        self.assertTrue(o.flush())
        s = self.surfaces[0]
        self.assertEqual(s.events[0][0], "show")
        self.assertEqual(s.layout.tone, "act")
        self.assertEqual(s.threads, {"dokkaebi-overlay"})
        self.assertIsNotNone(o.shown)

    def test_auto_hide_after_eight_seconds_and_reshow_extends(self):
        o = self.make()
        o.show((100, 200, 300, 240), "a")
        o.flush()
        self.clock.advance(7.9)
        o.flush()
        self.assertNotIn(("hide",), self.surfaces[0].events)
        o.show((100, 200, 300, 240), "b")  # restarts the 8 s window
        o.flush()
        self.clock.advance(7.9)
        o.flush()
        self.assertNotIn(("hide",), self.surfaces[0].events)
        self.clock.advance(0.2)
        o.flush()
        o.flush()
        self.assertIn(("hide",), self.surfaces[0].events)
        self.assertIsNone(o.shown)

    def test_hide_invalid_rect_and_close(self):
        o = self.make()
        o.show((100, 200, 300, 240), "a")
        o.hide()
        o.flush()
        self.assertEqual(self.surfaces[0].events[-1], ("hide",))
        o.show((5, 5, 5, 5), "empty")
        o.flush()
        self.assertEqual(self.surfaces[0].events[-1], ("hide",))
        o.close()
        self.assertFalse(o.available)
        self.assertEqual(self.surfaces[0].events[-1], ("destroy",))
        self.assertFalse(o.show((1, 1, 50, 50), "late"))
        o.close()  # idempotent

    def test_concurrent_callers(self):
        o = self.make()
        threads = [threading.Thread(target=o.show, args=((i, i, i + 50, i + 50), str(i))) for i in range(20)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        o.flush()
        shows = [e for e in self.surfaces[0].events if e[0] == "show"]
        self.assertEqual(len(shows), 20)
        self.assertEqual(self.surfaces[0].threads, {"dokkaebi-overlay"})

    def test_uses_monitor_scale_and_virtual_screen(self):
        o = self.make(screen=(-2560, 0, 1920, 1080), scale=1.5)
        o.show((-2000, 100, -1800, 140), "a")
        o.flush()
        lay = self.surfaces[0].layout
        self.assertEqual(lay.scale, 1.5)
        self.assertLess(lay.x, -2000)

    def test_unavailable_when_ui_cannot_start(self):
        def broken(win32):
            raise RuntimeError("no display: secret path C:/x")

        o = ov.Overlay(win32=FakeWin32(), ui_factory=broken)
        self.assertFalse(o.available)
        self.assertEqual(o.error, "RuntimeError")  # no internal message leaked
        self.assertFalse(o.show((1, 1, 50, 50), "a"))
        self.assertFalse(o.flush())
        o.close()

    def test_surface_crash_marks_unavailable(self):
        class Crashy(FakeSurface):
            def show(self, layout):
                raise RuntimeError("tcl died")

        o = ov.Overlay(win32=FakeWin32(), ui_factory=Crashy)
        o.show((1, 1, 50, 50), "a")
        o._thread.join(2)
        self.assertFalse(o.available)
        self.assertFalse(o.flush())


if __name__ == "__main__":
    unittest.main()
