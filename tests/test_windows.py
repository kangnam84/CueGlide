"""Opt in on an unlocked Windows desktop. This moves the real pointer once."""

import os
import subprocess
import sys
import time
import unittest
from dataclasses import replace


@unittest.skipUnless(
    sys.platform == "win32" and os.getenv("CUEGLIDE_LIVE_TEST") == "1",
    "requires an interactive test desktop and explicit consent",
)
class WindowsIntegration(unittest.TestCase):
    def test_native_checkbox(self):
        from cueglide import windows

        windows.enable_dpi()
        user = windows.user
        label = "Appearance / 모양"
        fixture_code = "from cueglide.practice import main; main(testing=True)"
        with subprocess.Popen(
            [sys.executable, "-c", fixture_code], stdout=subprocess.PIPE, text=True
        ) as fixture:
            try:
                hwnd, box = map(int, fixture.stdout.readline().split())
                self.assertTrue(any(h == hwnd for h, _ in windows.list_windows()))
                controls = windows.snapshot(hwnd)
                self.assertFalse(
                    any(t.role == "Edit" or t.label == "secret" for t in controls)
                )
                target = next(t for t in controls if t.label == label)
                self.assertEqual(target.role, "CheckBox")
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 0)  # BM_GETCHECK
                with self.assertRaises(RuntimeError):
                    windows.click(hwnd, replace(target, label="Stale label"))
                with self.assertRaises(RuntimeError):
                    windows.click(hwnd, replace(target, key="Different control"))
                self.assertTrue(user.MoveWindow(box, 40, 100, 175, 55, True))
                with self.assertRaises(RuntimeError):
                    windows.click(hwnd, target)
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 0)
                current = next(t for t in windows.snapshot(hwnd) if t.label == label)
                windows.click(hwnd, current)
                time.sleep(0.2)
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 1)
                user.PostMessageW(hwnd, 0x10, 0, 0)  # WM_CLOSE
                self.assertEqual(fixture.wait(timeout=4), 0)
            finally:
                if fixture.poll() is None:
                    fixture.terminate()


if __name__ == "__main__":
    unittest.main()
