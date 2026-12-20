"""A disposable native checkbox for trying Guide and Act without touching real data."""

import ctypes as c
import sys
from ctypes import wintypes as w


def main(*, testing=False):
    if sys.platform != "win32":
        raise SystemExit("This exercise requires an interactive Windows desktop.")
    from .windows import enable_dpi, user

    enable_dpi()
    gdi = c.windll.gdi32
    gdi.CreateFontW.restype = w.HANDLE
    dpi = user.GetDpiForSystem()

    def px(units):
        return round(units * dpi / 96)

    create = user.CreateWindowExW
    create.restype = w.HWND
    # A standalone system dialog. No automation client or assistant state here.
    hwnd = create(
        0,
        "#32770",
        "CueGlide Practice",
        0x00C80000,
        px(64),
        px(80),
        px(448),
        px(310),
        None,
        None,
        None,
        None,
    )
    if not hwnd:
        raise c.WinError()

    fonts = []

    def control(kind, text, y, height, ident, *, size=16, style=0):
        handle = create(
            0,
            kind,
            text,
            0x50000000 | style,
            px(24),
            px(y),
            px(390),
            px(height),
            hwnd,
            ident,
            None,
            None,
        )
        if not handle:
            raise c.WinError()
        font = gdi.CreateFontW(
            -px(size), 0, 0, 0, 500, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"
        )
        fonts.append(font)
        user.SendMessageW(handle, 0x30, w.WPARAM(font), 1)  # WM_SETFONT
        return handle

    control("STATIC", "CueGlide   /   Practice", 18, 35, 102, size=24)
    control("STATIC", "Guide highlights. Act toggles after confirmation.", 58, 24, 103)
    control("STATIC", "위치 안내 후 확인하면 아래 체크가 바뀝니다.", 83, 24, 104)
    box = control("BUTTON", "Appearance / 모양", 113, 43, 100, size=19, style=3)
    control("BUTTON", "알림", 161, 42, 106, size=19, style=3)
    if testing:
        control("EDIT", "secret", 217, 30, 101, style=0x20)
    else:
        control(
            "STATIC",
            "Nothing is saved.   /   변경 사항은 저장되지 않습니다.",
            220,
            26,
            105,
            size=14,
        )

    user.ShowWindow(hwnd, 5)
    user.SetForegroundWindow(hwnd)
    if testing:
        print(hwnd, box, flush=True)
    msg = w.MSG()
    while user.IsWindow(hwnd) and user.GetMessageW(c.byref(msg), None, 0, 0) > 0:
        # A bare dialog posts IDCANCEL on its close button. No DialogBox loop
        # is present to handle it, so release the modeless window ourselves.
        if msg.hWnd == hwnd and (
            msg.message == 0x10 or (msg.message == 0x111 and msg.wParam == 2)
        ):
            user.DestroyWindow(hwnd)
            break
        user.TranslateMessage(c.byref(msg))
        user.DispatchMessageW(c.byref(msg))
    for font in fonts:
        gdi.DeleteObject(w.HANDLE(font))


if __name__ == "__main__":
    main()
