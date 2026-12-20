"""Screen highlight overlay for the Dokkaebi HUD.

A click-through, topmost, never-activating Tk window drawn around a screen
rectangle (physical pixels, virtual-desktop coordinates, may be negative on
multi-monitor setups).  All Tk work happens on one dedicated thread; the public
methods only enqueue commands, so they are safe to call from any thread.

    ov = Overlay()
    ov.show((left, top, right, bottom), "도깨비 · 주소창", tone="find")
    ov.hide()
    ov.close()

Win32 access goes through an injectable object (``Win32``) and the drawing
surface through an injectable ``ui_factory`` so the controller and the layout
math can be tested without a desktop.
"""

from __future__ import annotations

import math
import queue
import sys
import threading
import time
from dataclasses import dataclass

__all__ = ["Overlay", "Layout", "plan", "click_through_style", "TONES"]

# Extended window styles.
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_APPWINDOW = 0x00040000
OVERLAY_EX = WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE

AUTO_HIDE_SECONDS = 8.0
KEY_COLOR = "#010203"  # colour-keyed to fully transparent
LABEL_MAX = 24

# Outer glow -> core line -> inner hairline.  Colours are pre-blended toward
# the HUD navy so the glow reads well on both light and dark desktops.
TONES = {
    "find": {
        "glow": ("#0B2257", "#14399A", "#2160E0"),
        "core": "#2F7BFF",
        "inner": "#38D6FF",
        "bracket": "#38D6FF",
        "label_bg": "#0A1630",
        "label_fg": "#EAF2FF",
        "label_edge": "#2F7BFF",
    },
    "act": {
        "glow": ("#073047", "#0B5878", "#1C9FD0"),
        "core": "#38D6FF",
        "inner": "#EAF2FF",
        "bracket": "#2F7BFF",
        "label_bg": "#0A1630",
        "label_fg": "#EAF2FF",
        "label_edge": "#38D6FF",
    },
}


def click_through_style(ex_style: int) -> int:
    """Extended style that never takes focus and passes all input through."""
    return (ex_style | OVERLAY_EX) & ~WS_EX_APPWINDOW


def clean_label(label) -> str:
    text = " ".join(str(label or "").split()) or "도깨비"
    return text if len(text) <= LABEL_MAX else text[: LABEL_MAX - 1] + "…"


@dataclass(frozen=True)
class Layout:
    """Window geometry (screen px) and drawing geometry (window-relative px)."""

    x: int
    y: int
    width: int
    height: int
    box: tuple[int, int, int, int]  # highlighted rect inside the window
    label_box: tuple[int, int, int, int]
    label_text: str
    tone: str
    scale: float
    pad: int


def plan(rect, label, tone="find", *, screen=None, scale=1.0, measure=None):
    """Compute the overlay window for ``rect`` or return ``None`` if unusable.

    ``screen`` is the virtual desktop ``(l, t, r, b)``; the target is clipped to
    it so an off-screen or huge rect never produces a giant window.  ``measure``
    returns the label text width in px (defaults to a CJK-safe estimate).
    """
    try:
        l, t, r, b = (int(round(float(v))) for v in rect)
    except (TypeError, ValueError):
        return None
    if r < l:
        l, r = r, l
    if b < t:
        t, b = b, t
    if screen is not None:
        sl, st, sr, sb = screen
        l, t, r, b = max(l, sl), max(t, st), min(r, sr), min(b, sb)
    if r - l < 2 or b - t < 2:
        return None
    scale = max(0.5, min(float(scale or 1.0), 4.0))
    tone = tone if tone in TONES else "find"
    text = clean_label(label)
    px = lambda v: max(1, int(round(v * scale)))  # noqa: E731
    pad, gap, label_h, label_pad = px(10), px(4), px(24), px(10)
    if measure is None:
        measure = lambda s: sum(px(13) if ord(ch) > 0x2E80 else px(7) for ch in s)  # noqa: E731
    label_w = int(measure(text)) + 2 * label_pad
    if screen is None:
        sl, st, sr, sb = l - 10**6, t - 10**6, r + 10**6, b + 10**6

    frame_l, frame_t, frame_r, frame_b = l - pad, t - pad, r + pad, b + pad
    if frame_t - gap - label_h >= st:
        lt = frame_t - gap - label_h  # above (preferred)
        inside = False
    elif frame_b + gap + label_h <= sb:
        lt = frame_b + gap  # below
        inside = False
    else:
        lt = t + pad // 2  # no room: inside, top-left
        inside = True
    ll = l if inside is False else l + pad // 2
    if ll + label_w > sr:  # keep the label on the desktop
        ll = max(sl, sr - label_w)
    lr, lb = ll + label_w, lt + label_h

    wx, wy = min(frame_l, ll), min(frame_t, lt)
    wr, wb = max(frame_r, lr), max(frame_b, lb)
    return Layout(
        x=wx,
        y=wy,
        width=wr - wx,
        height=wb - wy,
        box=(l - wx, t - wy, r - wx, b - wy),
        label_box=(ll - wx, lt - wy, lr - wx, lb - wy),
        label_text=text,
        tone=tone,
        scale=scale,
        pad=pad,
    )


# --------------------------------------------------------------------------- Win32


class Win32:
    """Thin ctypes wrapper; replaced by a fake in tests."""

    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w

        self._c, self._w = c, w
        self.user = c.windll.user32
        self.user.GetWindowLongW.restype = c.c_long
        self.user.SetWindowLongW.restype = c.c_long
        self.user.SetWindowPos.argtypes = [
            w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, c.c_uint
        ]
        try:
            self.shcore = c.windll.shcore
        except OSError:  # pragma: no cover - very old Windows
            self.shcore = None

    def set_thread_dpi_aware(self) -> bool:
        c = self._c
        try:
            fn = self.user.SetThreadDpiAwarenessContext
            fn.restype = c.c_void_p
            fn.argtypes = [c.c_void_p]
            return bool(fn(c.c_void_p(-4)))  # per-monitor v2, this thread only
        except (AttributeError, OSError):
            return False

    def virtual_screen(self):
        m = self.user.GetSystemMetrics
        l, t = m(76), m(77)
        return (l, t, l + m(78), t + m(79))

    def scale_at(self, x: int, y: int) -> float:
        c, w = self._c, self._w
        try:
            self.user.MonitorFromPoint.restype = w.HMONITOR
            self.user.MonitorFromPoint.argtypes = [w.POINT, w.DWORD]
            mon = self.user.MonitorFromPoint(w.POINT(int(x), int(y)), 2)
            dx, dy = c.c_uint(), c.c_uint()
            if self.shcore and self.shcore.GetDpiForMonitor(mon, 0, c.byref(dx), c.byref(dy)) == 0:
                return dx.value / 96.0
        except (AttributeError, OSError):
            pass
        return 1.0

    def get_ex_style(self, hwnd: int) -> int:
        return self.user.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF

    def set_ex_style(self, hwnd: int, style: int) -> None:
        self.user.SetWindowLongW(hwnd, -20, self._c.c_long(style - (1 << 32) if style >= 1 << 31 else style))

    def place(self, hwnd: int, x: int, y: int, w: int, h: int) -> None:
        # HWND_TOPMOST, SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_FRAMECHANGED
        self.user.SetWindowPos(hwnd, self._w.HWND(-1), x, y, w, h, 0x0010 | 0x0040 | 0x0020)

    def hide(self, hwnd: int) -> None:
        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_HIDEWINDOW
        self.user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0080)

    def foreground(self) -> int:
        return self.user.GetForegroundWindow() or 0

    def lock_foreground(self, lock: bool) -> bool:
        # Tk activates its (invisible) wrapper on first idle; LSFW_LOCK stops it.
        return bool(self.user.LockSetForegroundWindow(1 if lock else 2))

    def restore_foreground(self, hwnd: int) -> None:
        if hwnd:
            self.user.SetForegroundWindow(hwnd)


# --------------------------------------------------------------------------- Tk surface


class TkSurface:
    """Owns the Tk root.  Must be created and used on the overlay thread only."""

    def __init__(self, win32):
        import tkinter as tk
        import tkinter.font as tkfont

        self.win32 = win32
        win32.set_thread_dpi_aware()
        before = win32.foreground()
        win32.lock_foreground(True)
        try:
            self._build(tk, tkfont)
        finally:
            win32.lock_foreground(False)
        # Belt and braces: if focus still moved to us, hand it straight back.
        if before and win32.foreground() not in (before, 0):
            if win32.foreground() == self.hwnd:
                win32.restore_foreground(before)

    def _build(self, tk, tkfont):
        win32 = self.win32
        self.tk = tk
        self.root = root = tk.Tk(className="DokkaebiOverlay")
        root.withdraw()  # never let Tk map (and activate) the window itself
        root.overrideredirect(True)
        root.configure(bg=KEY_COLOR)
        root.attributes("-transparentcolor", KEY_COLOR)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.96)
        self.canvas = tk.Canvas(root, bg=KEY_COLOR, highlightthickness=0, bd=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.fonts = {}
        self._font_cls = tkfont
        root.update_idletasks()
        self.hwnd = int(root.wm_frame(), 16)
        win32.set_ex_style(self.hwnd, click_through_style(win32.get_ex_style(self.hwnd)))
        self.layout = None
        self.visible = False
        self.pulse_items = []

    def font(self, scale):
        size = -max(9, int(round(13 * scale)))  # negative = pixels
        if size not in self.fonts:
            self.fonts[size] = self._font_cls.Font(
                root=self.root, family="Malgun Gothic", size=size, weight="bold"
            )
        return self.fonts[size]

    def measure(self, scale):
        f = self.font(scale)
        return f.measure

    def show(self, layout: Layout):
        self.layout = layout
        c, pal = self.canvas, TONES[layout.tone]
        s = layout.scale
        c.delete("all")
        self.root.geometry(f"{layout.width}x{layout.height}")
        l, t, r, b = layout.box
        self.pulse_items = []
        # glow: wide dim -> narrow bright, outside the target
        for i, color in enumerate(pal["glow"]):
            off = int(round((len(pal["glow"]) - i) * 2.5 * s))
            wid = max(1, int(round(3 * s)))
            item = c.create_rectangle(l - off, t - off, r + off, b + off, outline=color, width=wid)
            self.pulse_items.append((item, i))
        cw = max(2, int(round(2 * s)))
        c.create_rectangle(l, t, r, b, outline=pal["core"], width=cw)
        c.create_rectangle(l + cw, t + cw, r - cw, b - cw, outline=pal["inner"], width=1)
        # HUD corner brackets
        k = min(int(round(14 * s)), (r - l) // 3, (b - t) // 3)
        bw = max(2, int(round(3 * s)))
        o = int(round(4 * s))
        for (x, y, dx, dy) in ((l - o, t - o, 1, 1), (r + o, t - o, -1, 1), (l - o, b + o, 1, -1), (r + o, b + o, -1, -1)):
            c.create_line(x, y, x + dx * k, y, fill=pal["bracket"], width=bw, capstyle="projecting")
            c.create_line(x, y, x, y + dy * k, fill=pal["bracket"], width=bw, capstyle="projecting")
        # label pill
        ll, lt, lr, lb = layout.label_box
        c.create_rectangle(ll, lt, lr, lb, fill=pal["label_bg"], outline=pal["label_edge"], width=max(1, int(round(s))))
        c.create_rectangle(ll, lt, ll + max(3, int(round(3 * s))), lb, fill=pal["inner"], outline="")
        c.create_text(
            (ll + lr) // 2 + int(round(2 * s)), (lt + lb) // 2,
            text=layout.label_text, fill=pal["label_fg"], font=self.font(s),
        )
        self.root.update_idletasks()
        self.win32.place(self.hwnd, layout.x, layout.y, layout.width, layout.height)
        self.visible = True

    def animate(self, t: float):
        if not self.visible or self.layout is None:
            return
        glow = TONES[self.layout.tone]["glow"]
        phase = (math.sin(t * 2 * math.pi / 1.6) + 1) / 2  # 1.6 s breathing
        shift = 1 if phase > 0.5 else 0
        for item, i in self.pulse_items:
            self.canvas.itemconfigure(item, outline=glow[min(len(glow) - 1, i + shift)])

    def hide(self):
        if self.visible:
            self.win32.hide(self.hwnd)
        self.visible = False

    def pump(self):
        self.root.update()

    def destroy(self):
        try:
            self.root.destroy()
        except Exception:
            pass


# --------------------------------------------------------------------------- controller


class Overlay:
    """Thread-safe facade.  ``show`` returns False when the overlay is unavailable."""

    TICK = 0.03
    FRAME = 0.12

    def __init__(self, *, win32=None, ui_factory=None, clock=time.monotonic,
                 auto_hide=AUTO_HIDE_SECONDS, animate=True):
        self._q: queue.Queue = queue.Queue()
        self._clock = clock
        self._auto_hide = auto_hide
        self._animate = animate
        self._win32 = win32
        self._ui_factory = ui_factory or TkSurface
        self._ready = threading.Event()
        self._closed = False
        self.available = False
        self.error = None
        self.shown = None  # (Layout, deadline) while visible, for state/tests
        self._thread = threading.Thread(target=self._run, name="dokkaebi-overlay", daemon=True)
        self._thread.start()
        self._ready.wait(5.0)

    # public, any thread ---------------------------------------------------
    def show(self, rect, label="도깨비", tone="find") -> bool:
        if self._closed or not self.available:
            return False
        self._q.put(("show", (tuple(rect), label, tone)))
        return True

    def hide(self) -> None:
        if not self._closed:
            self._q.put(("hide", None))

    def close(self, timeout=2.0) -> None:
        if self._closed:
            return
        self._closed = True
        self._q.put(("close", None))
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout)

    def flush(self, timeout=2.0) -> bool:
        """Wait until all queued commands were applied (for tests/tools)."""
        if self._closed or not self.available:
            return False
        done = threading.Event()
        self._q.put(("sync", done))
        return done.wait(timeout)

    # overlay thread -------------------------------------------------------
    def _run(self):
        try:
            if self._win32 is None:
                if sys.platform != "win32":
                    raise OSError("overlay requires Windows")
                self._win32 = Win32()
            ui = self._ui_factory(self._win32)
            self.available = True
        except Exception as exc:  # no Tk / no desktop: overlay is a no-op
            self.error = type(exc).__name__
            self._ready.set()
            return
        self._ready.set()
        deadline = None
        last_frame = 0.0
        try:
            while True:
                try:
                    cmd, arg = self._q.get(timeout=self.TICK)
                except queue.Empty:
                    cmd, arg = None, None
                now = self._clock()
                if cmd == "close":
                    break
                if cmd == "show":
                    deadline = self._show(ui, arg, now)
                elif cmd == "hide":
                    ui.hide()
                    deadline, self.shown = None, None
                elif cmd == "sync":
                    arg.set()
                if deadline is not None and now >= deadline:
                    ui.hide()
                    deadline, self.shown = None, None
                if self._animate and deadline is not None and now - last_frame >= self.FRAME:
                    last_frame = now
                    ui.animate(now)
                ui.pump()
        except Exception as exc:
            self.error = type(exc).__name__
        finally:
            self.available = False
            try:
                ui.hide()
            except Exception:
                pass
            ui.destroy()
            # release anyone waiting on a sync that will never be processed
            while True:
                try:
                    cmd, arg = self._q.get_nowait()
                except queue.Empty:
                    break
                if cmd == "sync":
                    arg.set()

    def _show(self, ui, arg, now):
        rect, label, tone = arg
        try:
            screen = self._win32.virtual_screen()
        except Exception:
            screen = None
        try:
            cx = (float(rect[0]) + float(rect[2])) / 2
            cy = (float(rect[1]) + float(rect[3])) / 2
            scale = self._win32.scale_at(int(cx), int(cy))
        except Exception:
            scale = 1.0
        measure = getattr(ui, "measure", None)
        layout = plan(rect, label, tone, screen=screen, scale=scale,
                      measure=measure(scale) if measure else None)
        if layout is None:
            ui.hide()
            self.shown = None
            return None
        ui.show(layout)
        deadline = now + self._auto_hide
        self.shown = (layout, deadline)
        return deadline


if __name__ == "__main__":  # manual smoke: python -m cueglide.hud.overlay l t r b
    args = [int(v) for v in sys.argv[1:5]] or [200, 200, 700, 260]
    ov = Overlay()
    print("available", ov.available, ov.error)
    ov.show(tuple(args), "도깨비 · 주소창")
    time.sleep(float(sys.argv[5]) if len(sys.argv) > 5 else 3)
    ov.close()
