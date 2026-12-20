"""Live UIA exercise. Two separately approved clicks per test browser.

Run on an idle, unlocked Windows desktop with CUEGLIDE_BROWSER_TEST=1.
Only the new browser process and its synthetic local page are inspected.
"""

import ctypes as c
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from ctypes import wintypes as w
from pathlib import Path

from cueglide.core import Pending, matches
from cueglide.dokkaebi import resolve
from cueglide.tasks import parse
from cueglide.workflow import Workflow


def _browser(executable):
    for name in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if base := os.environ.get(name):
            path = Path(base) / executable
            if path.is_file():
                return path
    raise unittest.SkipTest("Browser not installed in a standard location")


def _wait_for(probe, seconds=25):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if value := probe():
            return value
        time.sleep(0.2)
    raise AssertionError(f"Timed out waiting for {probe.__name__}")


@contextmanager
def _profile(lab):
    # Chromium helpers can keep profile files locked after the main process exits.
    temp = tempfile.TemporaryDirectory(dir=lab, prefix="browser-")
    try:
        yield Path(temp.name)
    finally:
        deadline = time.monotonic() + 25
        while True:
            try:
                temp.cleanup()
                break
            except PermissionError as exc:
                if exc.winerror != 32 or time.monotonic() > deadline:
                    raise
                time.sleep(0.5)


@unittest.skipUnless(
    sys.platform == "win32" and os.environ.get("CUEGLIDE_BROWSER_TEST") == "1",
    "requires an interactive test desktop and explicit consent",
)
class BrowserIntegration(unittest.TestCase):
    def test_chrome(self):
        self._exercise(_browser("Google/Chrome/Application/chrome.exe"))

    def test_edge(self):
        self._exercise(_browser("Microsoft/Edge/Application/msedge.exe"))

    def _exercise(self, binary):
        from benchmark.desktop import wait_for_idle
        from cueglide import windows

        windows.enable_dpi()
        wait_for_idle()
        lab = Path(__file__).resolve().parents[1] / ".lab"
        lab.mkdir(exist_ok=True)
        with _profile(lab) as folder:
            token = folder.name
            page = folder / "practice.html"
            page.write_text(
                f"""<!doctype html><meta charset="utf-8"><title>{token} / 0</title>
                <style>button{{position:fixed;bottom:10%;left:5%;font-size:22px;width:320px;height:80px}}</style>
                <input aria-label="주소창">
                <button>Appearance / 모양</button>
                <script>
                let count = 0;
                document.querySelector("button").onclick = function () {{
                    this.textContent = count === 0 ? "연습 상세" : "연습 결과";
                    document.title = "{token} / " + (++count);
                }};
                </script>""",
                encoding="utf-8",
            )
            args = [
                str(binary),
                f"--user-data-dir={folder / 'profile'}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-extensions",
                "--force-renderer-accessibility",
                "--window-size=900,630",
                "--window-position=100,100",
                page.as_uri(),
            ]
            with subprocess.Popen(
                args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            ) as proc:

                def own_window():
                    if proc.poll() is not None:
                        raise RuntimeError("Browser exited before loading the fixture")
                    found = []

                    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
                    def visit(handle, _):
                        if (
                            windows._pid(handle) == proc.pid
                            and windows.user.IsWindowVisible(handle)
                            and token in windows._title(handle)
                        ):
                            found.append(handle)
                        return True

                    windows.user.EnumWindows(visit, 0)
                    return found[0] if found else None

                hwnd = None
                try:
                    hwnd = _wait_for(own_window)

                    def in_foreground():
                        return windows.user.GetForegroundWindow() == hwnd

                    if not in_foreground():
                        windows.user.SetForegroundWindow(hwnd)
                    if not in_foreground() and own_window() == hwnd:
                        # Only request focus on this private test window before preview.
                        import uiautomation as auto

                        with auto.UIAutomationInitializerInThread():
                            root = auto.ControlFromHandle(hwnd)
                            if root and root.NativeWindowHandle == hwnd:
                                root.SetFocus()
                    _wait_for(in_foreground)

                    previous = []
                    reasons = set()

                    def ready_button():
                        nonlocal previous
                        # Browser chrome can reflow while a fresh profile loads.
                        # Only approve a control with two identical observations.
                        items = windows.snapshot(hwnd)
                        address = resolve("주소창", items)
                        if not in_foreground():
                            reasons.add("focus")
                        if len(address) != 1 or address[0].role != "Edit":
                            reasons.add("address")
                            return None
                        current = resolve("모양", items)
                        stable = current == previous
                        previous = current
                        if not stable or not current:
                            reasons.add("target")
                            return None
                        x, y, right, bottom = current[0].rect
                        point = w.POINT((x + right) // 2, (y + bottom) // 2)
                        at = windows.user.WindowFromPoint(point)
                        if windows.user.GetAncestor(at, 2) != hwnd:
                            reasons.add("obscured")
                        if in_foreground() and windows.user.GetAncestor(at, 2) == hwnd:
                            import uiautomation as auto

                            with auto.UIAutomationInitializerInThread():
                                hit = auto.ControlFromPoint(point.x, point.y)
                                if (
                                    hit
                                    and windows._target(hit, windows._window(hwnd))
                                    == current[0]
                                ):
                                    return current
                                reasons.add("hit test")

                    try:
                        controls = _wait_for(ready_button)
                    except AssertionError as exc:
                        raise AssertionError(sorted(reasons)) from exc
                    self.assertEqual(len(controls), 1)
                    button = controls[0]
                    self.assertEqual(button.role, "Button")
                    self.assertEqual(button.label, "Appearance / 모양")
                    pending = Pending()
                    flow = Workflow(parse("모양 → 연습 상세 => 연습 결과"))
                    self.assertEqual(flow.prepare(windows.snapshot(hwnd)), button)
                    pending.arm(hwnd, button)
                    self.assertIn(f"{token} / 0", windows._title(hwnd))
                    first, deadline = pending.consume(hwnd, button)
                    flow.begin(first)
                    windows.click(hwnd, first, deadline=deadline)

                    def clicked_once():
                        return f"{token} / 1" in windows._title(hwnd)

                    _wait_for(clicked_once, 5)
                    _wait_for(lambda: flow.observe(windows.snapshot(hwnd)), 5)
                    self.assertEqual(flow.index, 1)
                    with self.assertRaises(ValueError):
                        pending.take(hwnd, button)
                    with self.assertRaises(RuntimeError):
                        windows.click(hwnd, button)
                    time.sleep(0.2)
                    self.assertTrue(clicked_once())
                    second = flow.prepare(windows.snapshot(hwnd))
                    self.assertIsNotNone(second, flow.message)
                    self.assertEqual(second.label, "연습 상세")
                    self.assertIsNone(pending.item)
                    pending.arm(hwnd, second)
                    target, deadline = pending.consume(hwnd, second)
                    flow.begin(target)
                    windows.click(hwnd, target, deadline=deadline)
                    _wait_for(lambda: flow.observe(windows.snapshot(hwnd)), 5)
                    self.assertTrue(flow.done)
                    self.assertTrue(matches("연습 결과", windows.snapshot(hwnd)))
                    self.assertIn(f"{token} / 2", windows._title(hwnd))
                finally:
                    if hwnd and proc.poll() is None and windows._pid(hwnd) == proc.pid:
                        windows.user.PostMessageW(hwnd, 0x10, 0, 0)  # WM_CLOSE
                    try:
                        proc.wait(30)
                    except subprocess.TimeoutExpired:
                        proc.terminate()


if __name__ == "__main__":
    unittest.main()
