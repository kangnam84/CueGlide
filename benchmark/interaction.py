"""Opt-in end-to-end tests against an idle Windows desktop and synthetic data."""

import argparse
import json
import os
import re
import tempfile
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from .desktop import wait_for_idle
from .harness import revision


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def until(root, condition, timeout=40):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        root.update()
        if condition():
            return
        time.sleep(0.03)
    raise RuntimeError("Timed out waiting for observable UI state")


def focus_fixture(app, hwnd):
    """Activate only the disposable test composer's own visible text area."""
    import ctypes as c
    from ctypes import wintypes as w

    from cueglide import windows

    user = windows.user
    root = app.root
    if user.GetForegroundWindow() == hwnd:
        return
    root.attributes("-topmost", True)
    try:
        root.update()
        wait_for_idle(20)
        entry = app.entry
        x = entry.winfo_rootx() + entry.winfo_width() // 2
        y = entry.winfo_rooty() + entry.winfo_height() // 2
        point = w.POINT(x, y)
        foreground = user.GetForegroundWindow()

        def valid():
            windows._check_keys()
            hit = user.WindowFromPoint(point)
            check(
                windows._pid(hwnd) == os.getpid()
                and hit
                and user.GetAncestor(hit, 2) == hwnd
                and root.winfo_containing(x, y) in (entry, app.hint)
                and user.GetForegroundWindow() == foreground,
                "Practice field obscured or focus changed",
            )

        start = windows._pointer()
        valid()
        time.sleep(0.12)
        valid()
        check(windows._pointer() == start, "Pointer changed")
        check(user.SetCursorPos(x, y), "Practice pointer")
        time.sleep(0.12)
        events = (windows._Input * 2)(
            windows._Input(mouse=windows._Mouse(flags=2)),
            windows._Input(mouse=windows._Mouse(flags=4)),
        )
        valid()
        check(windows._pointer() == (x, y), "Pointer moved")
        check(
            user.SendInput(2, events, c.sizeof(windows._Input)) == 2,
            "Practice field click",
        )
        root.update()
    finally:
        root.attributes("-topmost", False)


def exercise(record, audio=False):
    from cueglide import launch
    from cueglide.__main__ import App, windows
    from cueglide.ultron import install

    from .keyboard import enter, type_text

    windows.enable_dpi()
    from ultron.server import ultron_brain

    original = ultron_brain.reply_events
    if audio:
        import sounddevice as sd

        from .voice_loop import _cable, play_sample

        _cable(sd, int(os.environ["DOKKAEBI_VOICE_DEVICE"]))
    wait_for_idle()
    root = tk.Tk()
    try:
        app = App(root, install(ultron_brain))
        root.geometry("920x640+50+30")
        root.update()
        hwnd = windows.user.GetAncestor(root.winfo_id(), 2)
        windows.user.SetForegroundWindow(hwnd)
        root.lift()
        root.focus_force()
        root.update()
        app.entry.focus_set()
        root.update()

        def pump():
            end = time.monotonic() + 0.18
            until(root, lambda: time.monotonic() >= end, 2)

        def write(text):
            type_text(app.entry, text)
            pump()

        pump()
        focus_fixture(app, hwnd)
        pump()
        until(root, lambda: windows.user.GetForegroundWindow() == hwnd, 5)
        with patch(
            "tkinter.messagebox.askokcancel",
            side_effect=AssertionError("Unexpected popup"),
        ) as popup:
            write("봄과 여름 중")
            enter(app.entry, shift=True)
            pump()
            check(
                app.query.get() == "봄과 여름 중\n" and not app.memory.history(),
                "Shift+Enter",
            )
            write("더 더운 계절은? 한 단어로 답해.")
            check("계절" in app.query.get(), "Korean input")
            enter(app.entry)
            pump()
            check(len(app.memory.history()) in (1, 2), "Enter submission")
            write("다음 질문")
            until(root, lambda: not app.waiting)
            history = app.memory.history()
            check(
                len(history) == 2
                and "여름" in history[-1]["content"]
                and app.query.get() == "다음 질문",
                "Chat response or draft lost",
            )
            check(history[-1]["content"] in app.log.get("1.0", "end"), "Transcript")
            popup.assert_not_called()
            record["keyboard_chat"] = True
            print("PASS keyboard + Enter + Shift+Enter + draft + model", flush=True)
            app.new_session()
            pump()
            check(not app.memory.history(), "Session isolation")
            write("크롬 열어줘")
            enter(app.entry)
            pump()
            check(
                app.launch_ticket and app.approve.winfo_ismapped(),
                "Browser approval missing",
            )
            app.cancel()
            check(not app.launch_ticket, "Cancel failed")
            app.new_session()
            pump()
            write("크롬 열어줘")
            enter(app.entry)
            pump()
            check(app.launch_ticket and app.approve.winfo_ismapped(), "Browser retry")
        with tempfile.TemporaryDirectory(
            dir=Path(".lab").resolve(), ignore_cleanup_errors=True
        ) as folder:
            opened = []

            def isolated(name):
                check(name == "chrome", "Wrong browser")
                hwnd = launch.launch_isolated(name, Path(folder) / "profile")
                opened.append((hwnd, windows._pid(hwnd)))
                return hwnd

            try:
                with patch.object(launch, "open_browser", side_effect=isolated) as op:
                    app.approve.invoke()
                    app.approve.invoke()
                    op.assert_called_once_with("chrome")
                    check(
                        len(opened) == 1
                        and opened[0][0] == windows.user.GetForegroundWindow(),
                        "Browser foreground",
                    )
                    check(
                        "확인했습니다" in app.memory.history()[-1]["content"],
                        "Browser not confirmed",
                    )
                record["browser"] = True
                print("PASS isolated browser + confirmation + one approval", flush=True)
            finally:
                for hwnd, pid in opened:
                    if pid and windows._pid(hwnd) == pid:
                        windows.user.PostMessageW(hwnd, 0x10, 0, 0)
                        until(
                            root,
                            lambda hwnd=hwnd, pid=pid: windows._pid(hwnd) != pid,
                            10,
                        )
        if audio:
            app.new_session()
            pump()
            with ThreadPoolExecutor(max_workers=1) as pool:
                playback = pool.submit(play_sample)
                app.mic.invoke()
                check(app.recording is not None, "Local recorder did not start")
                until(root, lambda: app.recording is None, 75)
                playback.result()
            text = re.sub(r"[^가-힣]", "", app.query.get())
            record["voice_draft_length"] = len(text)
            check(text == "안녕하세요오늘날씨가궁금합니다", "Dictation mismatch")
            check(
                not app.memory.history()
                and not app.pending.item
                and not app.launch_ticket,
                "Unrequested action",
            )
            record["voice"] = True
            print("PASS Korean cable dictation to draft only", flush=True)
    finally:
        ultron_brain.reply_events = original
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--voice",
        action="store_true",
        help="Use only an explicitly configured virtual cable",
    )
    args = parser.parse_args()
    record = {**revision(), "passed": False, "audio_requested": args.voice}
    folder = Path(".lab/receipts")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        exercise(record, args.voice)
        record["passed"] = True
    finally:
        path = folder / f"interaction-{time.time_ns()}.json"
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(path, record)


if __name__ == "__main__":
    main()
