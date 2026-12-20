"""Drag-to-select a screen region for the Dokkaebi HUD.

    rect = select_region(timeout=30)      # (left, top, right, bottom) | None

A dim (#030814, 35 %) topmost veil covers every monitor (virtual-desktop
physical pixels, negative coordinates allowed). The user drags with the left
button; a blue glow rectangle and a "W × H" label follow the pointer. Releasing
confirms; Esc or a right click cancels. A selection smaller than 8 px is taken
as a click and becomes a 40×40 region around that point. The veil runs on its
own thread (like ``overlay.py``), and the previous foreground window is
restored afterwards. When an ``Overlay`` is given, the result is highlighted
for 8 s with "도깨비 · 선택 영역".

All Win32 calls go through an injectable object and the Tk surface through an
injectable factory, so tests drive ``DragSession`` with fake events.
"""

from __future__ import annotations

import sys
import threading
import time

from .overlay import KEY_COLOR, TONES, Win32, click_through_style

__all__ = ["DragSession", "RegionSelector", "select_region", "MIN_DRAG", "CLICK_SIZE"]

MIN_DRAG = 8
CLICK_SIZE = 40
VEIL_COLOR = "#030814"
VEIL_ALPHA = 0.35
LABEL = "도깨비 · 선택 영역"
HINT = "드래그해서 영역 선택 · 놓으면 확정 · Esc/우클릭 취소"


class DragSession:
    """Pure drag state machine in screen coordinates."""

    def __init__(self, screen=(0, 0, 1920, 1080), min_drag=MIN_DRAG, click_size=CLICK_SIZE):
        self.screen = tuple(int(v) for v in screen)
        self.min_drag = min_drag
        self.click_size = click_size
        self.start = None
        self.current = None
        self.done = False
        self.result = None
        self.reason = None  # "selected" | "click" | "cancel" | "timeout"

    def _clamp(self, x, y):
        l, t, r, b = self.screen
        return min(max(int(x), l), r - 1), min(max(int(y), t), b - 1)

    def press(self, x, y):
        if self.done:
            return
        self.start = self.current = self._clamp(x, y)

    def move(self, x, y):
        if self.done or self.start is None:
            return None
        self.current = self._clamp(x, y)
        return self.rect()

    def rect(self):
        if self.start is None:
            return None
        (x0, y0), (x1, y1) = self.start, self.current
        return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def size_text(self):
        r = self.rect()
        return "" if r is None else f"{r[2] - r[0]} × {r[3] - r[1]}"

    def release(self, x, y):
        if self.done or self.start is None:
            return None
        self.current = self._clamp(x, y)
        l, t, r, b = self.rect()
        if r - l < self.min_drag or b - t < self.min_drag:
            self.result, self.reason = self._click_box((l + r) // 2, (t + b) // 2), "click"
        else:
            self.result, self.reason = (l, t, r, b), "selected"
        self.done = True
        return self.result

    def _click_box(self, cx, cy):
        sl, st, sr, sb = self.screen
        n = self.click_size
        l = min(max(cx - n // 2, sl), sr - n)
        t = min(max(cy - n // 2, st), sb - n)
        return (l, t, l + n, t + n)

    def cancel(self, reason="cancel"):
        if not self.done:
            self.done, self.result, self.reason = True, None, reason


# --------------------------------------------------------------------------- Tk surface


class TkRegionSurface:
    """Veil (input) + click-through drawing layer. Overlay thread only."""

    def __init__(self, session: DragSession, win32):
        import tkinter as tk
        import tkinter.font as tkfont

        self.session, self.win32 = session, win32
        win32.set_thread_dpi_aware()
        l, t, r, b = session.screen
        self.origin = (l, t)
        geo = f"{r - l}x{b - t}+{l}+{t}"
        self.root = root = tk.Tk(className="DokkaebiRegion")
        root.withdraw()

        self.veil = veil = tk.Toplevel(root)
        veil.overrideredirect(True)
        veil.geometry(geo)
        veil.configure(bg=VEIL_COLOR, cursor="crosshair")
        veil.attributes("-alpha", VEIL_ALPHA)
        veil.attributes("-topmost", True)

        self.ink = ink = tk.Toplevel(root)
        ink.overrideredirect(True)
        ink.geometry(geo)
        ink.configure(bg=KEY_COLOR)
        ink.attributes("-transparentcolor", KEY_COLOR)
        ink.attributes("-topmost", True)
        self.canvas = tk.Canvas(ink, bg=KEY_COLOR, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        root.update_idletasks()
        ink_hwnd = int(ink.wm_frame(), 16)
        win32.set_ex_style(ink_hwnd, click_through_style(win32.get_ex_style(ink_hwnd)))

        scale = 1.0
        try:
            scale = win32.scale_at(0, 0)
        except Exception:
            pass
        self.scale = scale
        self.font = tkfont.Font(root=root, family="Malgun Gothic", size=-max(11, int(13 * scale)), weight="bold")
        self.mono = tkfont.Font(root=root, family="Cascadia Mono", size=-max(10, int(12 * scale)))

        veil.bind("<ButtonPress-1>", lambda e: self._on(session.press, e))
        veil.bind("<B1-Motion>", lambda e: self._on(session.move, e))
        veil.bind("<ButtonRelease-1>", lambda e: self._on(session.release, e))
        veil.bind("<ButtonPress-3>", lambda e: (session.cancel(), self.redraw()))
        veil.bind("<Escape>", lambda e: (session.cancel(), self.redraw()))
        ink.lift(veil)
        root.update()
        try:
            veil.focus_force()  # Esc works once we own the foreground; right click always works
        except tk.TclError:
            pass
        self.redraw()

    def _on(self, fn, e):
        fn(e.x_root, e.y_root)
        self.redraw()

    def redraw(self):
        c, s, pal = self.canvas, self.scale, TONES["find"]
        ox, oy = self.origin
        c.delete("all")
        px = lambda v: max(1, int(round(v * s)))  # noqa: E731
        # hint pill at the top of the primary monitor (origin 0,0)
        try:
            pw = self.win32.primary_size()[0]
        except Exception:
            pw = 1920
        hx, hy = pw // 2 - ox, px(28) - oy
        tw = self.font.measure(HINT) + px(28)
        c.create_rectangle(hx - tw // 2, hy - px(16), hx + tw // 2, hy + px(16),
                           fill=pal["label_bg"], outline=pal["label_edge"], width=px(1))
        c.create_text(hx, hy, text=HINT, fill=pal["label_fg"], font=self.font)
        r = self.session.rect()
        if r is None or self.session.done:
            return
        l, t, rr, b = r[0] - ox, r[1] - oy, r[2] - ox, r[3] - oy
        for i, color in enumerate(pal["glow"]):
            off = px((len(pal["glow"]) - i) * 2)
            c.create_rectangle(l - off, t - off, rr + off, b + off, outline=color, width=px(2))
        c.create_rectangle(l, t, rr, b, outline=pal["core"], width=px(2))
        c.create_rectangle(l + px(2), t + px(2), rr - px(2), b - px(2), outline=pal["inner"], width=1)
        text = self.session.size_text()
        lw, lh = self.mono.measure(text) + px(16), px(22)
        lx, ly = rr + px(8), b + px(8)
        sw, sh = self.session.screen[2] - ox, self.session.screen[3] - oy
        if lx + lw > sw:
            lx = rr - lw
        if ly + lh > sh:
            ly = b - lh - px(8)
        c.create_rectangle(lx, ly, lx + lw, ly + lh, fill=pal["label_bg"], outline=pal["label_edge"])
        c.create_text(lx + lw // 2, ly + lh // 2, text=text, fill=pal["inner"], font=self.mono)

    def pump(self):
        self.root.update()

    def destroy(self):
        try:
            self.root.destroy()
        except Exception:
            pass


# --------------------------------------------------------------------------- controller


class RegionSelector:
    """One selection at a time; ``select`` blocks, ``cancel`` is thread-safe."""

    TICK = 0.015

    def __init__(self, *, win32=None, surface_factory=None, overlay=None, clock=time.monotonic, sleep=time.sleep):
        self._win32 = win32
        self._factory = surface_factory or TkRegionSurface
        self.overlay = overlay
        self._clock, self._sleep = clock, sleep
        self._busy = threading.Lock()
        self._cancel = threading.Event()
        self.last_reason = None
        self.error = None

    @property
    def busy(self) -> bool:
        return self._busy.locked()

    def cancel(self) -> None:
        self._cancel.set()

    def select(self, timeout=30.0):
        if not self._busy.acquire(blocking=False):
            self.last_reason = "busy"
            return None
        try:
            self._cancel.clear()
            box = {}
            th = threading.Thread(target=self._run, args=(float(timeout), box), name="dokkaebi-region", daemon=True)
            th.start()
            th.join(float(timeout) + 5.0)
            if th.is_alive():  # surface wedged: give up, thread is a daemon
                self._cancel.set()
                self.last_reason = "timeout"
                return None
            rect = box.get("rect")
            self.last_reason = box.get("reason")
            if rect is not None and self.overlay is not None:
                try:
                    self.overlay.show(rect, LABEL, "find")
                except Exception:
                    pass
            return rect
        finally:
            self._busy.release()

    def _run(self, timeout, box):
        win32 = self._win32
        surface = None
        prev = 0
        try:
            if win32 is None:
                if sys.platform != "win32":
                    raise OSError("region selection requires Windows")
                win32 = self._win32 = RegionWin32()
            prev = win32.foreground()
            session = DragSession(win32.virtual_screen())
            surface = self._factory(session, win32)
            deadline = self._clock() + timeout
            while not session.done:
                if self._cancel.is_set():
                    session.cancel("cancel")
                    break
                if self._clock() >= deadline:
                    session.cancel("timeout")
                    break
                surface.pump()
                self._sleep(self.TICK)
            box["rect"], box["reason"] = session.result, session.reason
        except Exception as exc:
            self.error = type(exc).__name__
            box["rect"], box["reason"] = None, "error"
        finally:
            if surface is not None:
                surface.destroy()
            if win32 is not None and prev:
                try:
                    win32.restore_foreground(prev)
                except Exception:
                    pass


class RegionWin32(Win32):
    def primary_size(self):
        return (self.user.GetSystemMetrics(0), self.user.GetSystemMetrics(1))


_default = None
_default_lock = threading.Lock()


def select_region(timeout=30, overlay=None):
    """Blocking convenience wrapper around a shared ``RegionSelector``."""
    global _default
    with _default_lock:
        if _default is None:
            _default = RegionSelector()
        sel = _default
    sel.overlay = overlay
    return sel.select(timeout)


def cancel_region():
    if _default is not None:
        _default.cancel()


if __name__ == "__main__":  # manual: python -m cueglide.hud.region
    print(select_region(timeout=float(sys.argv[1]) if len(sys.argv) > 1 else 30))
