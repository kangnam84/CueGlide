"""Multiline Korean composer that keeps a StringVar in sync."""

import ctypes as c
import sys
import tkinter as tk
from ctypes import wintypes as w

from .surface import BLUE, FONT, INK, WHITE

_PROCESSKEY = 229  # Windows reports this key code while the IME owns the key.
_RETURN = 0x0D
_COMPSTR = 0x0008
_SHIFT = 0x0001


def composing(hwnd):
    """Return whether the IME still holds uncommitted text for this window."""
    if sys.platform != "win32":
        return False
    try:
        imm = c.WinDLL("imm32")
        imm.ImmGetContext.argtypes = (w.HWND,)
        imm.ImmGetContext.restype = c.c_void_p
        imm.ImmReleaseContext.argtypes = (w.HWND, c.c_void_p)
        imm.ImmGetCompositionStringW.argtypes = (
            c.c_void_p,
            w.DWORD,
            c.c_void_p,
            w.DWORD,
        )
        imm.ImmGetCompositionStringW.restype = w.LONG
        context = imm.ImmGetContext(hwnd)
        if not context:
            return False
        try:
            return imm.ImmGetCompositionStringW(context, _COMPSTR, None, 0) > 0
        finally:
            imm.ImmReleaseContext(hwnd, context)
    except (AttributeError, OSError):
        return False


def enter_down():
    """Return the Enter state as of the last message this thread received."""
    if sys.platform != "win32":
        return False
    try:
        user = c.WinDLL("user32")
        user.GetKeyState.argtypes = (c.c_int,)
        user.GetKeyState.restype = c.c_short
        return user.GetKeyState(_RETURN) < 0
    except (AttributeError, OSError):
        return False


def make_entry(parent, variable, send):
    """Return an unpacked Text. Enter sends once; Shift+Enter adds a line."""
    text = tk.Text(
        parent,
        height=2,
        width=1,
        wrap="word",
        undo=True,
        font=(FONT, -16),
        bg=WHITE,
        fg=INK,
        insertbackground=BLUE,
        relief="flat",
        bd=0,
        highlightthickness=0,
    )
    # An Enter press that already sent, or that belongs to the IME, is spent
    # until release. This also stops key repeat from sending again.
    spent = False

    def pull(*_):
        value = variable.get()
        if text.get("1.0", "end-1c") == value:
            return
        state = str(text.cget("state"))
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("1.0", value)
        text.mark_set("insert", "end-1c")
        text.see("insert")
        text.edit_reset()
        text.edit_modified(False)
        text.configure(state=state)

    def push():
        value = text.get("1.0", "end-1c")
        if variable.get() != value:
            variable.set(value)
            pull()  # Another trace may have replaced the value.

    def modified(_):
        if text.edit_modified():
            text.edit_modified(False)
            push()

    def enter(event):
        nonlocal spent
        if composing(text.winfo_id()):
            spent = True
            return "break"
        if event.state & _SHIFT:
            return None  # Text inserts the newline and replaces any selection.
        if spent:
            return "break"
        spent = True
        if str(text.cget("state")) == "normal":
            push()
            if variable.get().strip():
                send()
        return "break"

    def key(event):
        nonlocal spent
        # Korean IME commits first, then forwards the same Enter as a real key.
        spent = enter_down() and (spent or event.keycode == _PROCESSKEY)

    def release(_):
        nonlocal spent
        spent = False

    def focus_in(_):
        nonlocal spent
        # Enter may be released in, or still held from, a confirmation dialog.
        spent = enter_down()

    def step(target):
        if target:
            target.focus_set()
        return "break"

    for name in ("Return", "KP_Enter"):
        text.bind(f"<KeyPress-{name}>", enter)
        text.bind(f"<KeyRelease-{name}>", release)
    text.bind("<KeyPress>", key)
    text.bind("<FocusIn>", focus_in)
    text.bind("<Tab>", lambda _: step(text.tk_focusNext()))
    text.bind("<Shift-Tab>", lambda _: step(text.tk_focusPrev()))
    text.bind("<<Modified>>", modified)

    trace = variable.trace_add("write", pull)
    text.bind("<Destroy>", lambda _: variable.trace_remove("write", trace))
    pull()
    return text
