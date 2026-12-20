"""Opt in on an unlocked Windows desktop. This moves the real pointer once."""

import os
import subprocess
import sys
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


@unittest.skipUnless(sys.platform == "win32", "requires Win32 structure definitions")
class SimulatedDesktop(unittest.TestCase):
    """All Win32 and UIA calls are fakes. Never interact with the real pointer."""

    def setUp(self):
        from cueglide import windows

        self.api = windows
        self.user = self.enterContext(patch.object(windows, "user"))
        self.auto = MagicMock()
        self.enterContext(patch.dict(sys.modules, {"uiautomation": self.auto}))
        self.enterContext(patch.object(windows, "time"))
        windows.time.monotonic.return_value = 0
        self.enterContext(patch.object(windows, "_pid", return_value=1234567))
        self.enterContext(patch.object(windows, "_title", return_value="Example"))
        self.user.GetForegroundWindow.return_value = 11
        self.user.WindowFromPoint.return_value = 12
        self.user.GetAncestor.return_value = 11
        self.user.GetAsyncKeyState.return_value = 0
        self.user.MonitorFromPoint.return_value = 2
        self.user.SendInput.return_value = 2
        self.user.GetCursorPos.side_effect = self.read_position
        bounds = windows.w.RECT(-1920, -200, 0, 880)
        self.window = ((11, 1234567, "Example", (-1920, -200, 0, 880), 144), bounds)
        self.enterContext(patch.object(windows, "_window", return_value=self.window))
        self.hit = SimpleNamespace(
            ControlTypeName="CheckBoxControl",
            IsPassword=False,
            IsOffscreen=False,
            IsEnabled=True,
            Name="모양",
            GetRuntimeId=lambda: [1, 2],
            BoundingRectangle=windows.w.RECT(-1800, -100, -1600, -50),
            GetTogglePattern=lambda: SimpleNamespace(ToggleState=0),
        )
        self.auto.ControlFromPoint.return_value = self.hit
        self.target = windows._target(self.hit, self.window)

    @staticmethod
    def read_position(ptr):
        ptr._obj.x, ptr._obj.y = -1700, -75
        return True

    def test_negative_monitor_and_observed_toggle(self):
        def dispatch(*args):
            self.hit.GetTogglePattern = lambda: SimpleNamespace(ToggleState=1)
            return 2

        self.user.SendInput.side_effect = dispatch
        self.assertIn("선택됨", self.api.click(11, self.target))
        self.user.SetCursorPos.assert_called_once_with(-1700, -75)
        self.user.SendInput.assert_called_once()

    def test_no_change_is_not_success(self):
        self.assertIn("확인할 수 없습니다", self.api.click(11, self.target))
        self.user.SendInput.assert_called_once()

    def test_result_text_never_available_for_a_click_or_generic_snapshot(self):
        self.hit.ControlTypeName = "TextControl"
        self.hit.Name = "배송 준비중"
        self.assertIsNone(self.api._target(self.hit, self.window))
        self.assertIsNone(self.api._target(self.hit, self.window, expected="배송"))
        text = self.api._target(self.hit, self.window, expected="배송 준비중")
        self.assertEqual(text.role, "Text")
        with self.assertRaises(RuntimeError):
            self.api.click(11, text)
        self.user.SendInput.assert_not_called()

    def test_unrelated_focus_cannot_be_stolen(self):
        self.user.GetForegroundWindow.return_value = 31
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetForegroundWindow.assert_not_called()
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_hover_reveals_overlay(self):
        self.user.GetAncestor.side_effect = [11, 11, 55]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_expiry_during_validation(self):
        self.api.time.monotonic.side_effect = [14, 14, 14.5, 15]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target, deadline=15)
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_slow_provider_expires_even_with_time_on_approval(self):
        self.api.time.monotonic.side_effect = [0, 0, 3]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target, deadline=15)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_user_motion_while_reading_is_not_overwritten(self):
        def moved(ptr):
            self.read_position(ptr)
            ptr._obj.x += 1
            return True

        def inspect(*_):
            self.user.GetCursorPos.side_effect = moved
            return self.hit

        self.auto.ControlFromPoint.side_effect = inspect
        self.assertRaisesRegex(RuntimeError, "포인터", self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_focus_lost_during_final_lookup(self):
        self.user.GetForegroundWindow.side_effect = [11, 11, 11, 11, 22]
        self.assertRaisesRegex(RuntimeError, "포커스", self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_same_name_same_place_different_runtime_id(self):
        self.hit.GetRuntimeId = lambda: [3, 4]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_window_changed_during_final_lookup(self):
        identity, bounds = self.window
        changed = ((*identity[:-1], 192), bounds)
        self.api._window.side_effect = [self.window, self.window, changed]
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SendInput.assert_not_called()

    def test_busy_click_fails_without_queuing(self):
        def dispatch(*_):
            self.assertRaisesRegex(
                RuntimeError, "처리 중", self.api.click, 11, self.target
            )
            return 2

        self.user.SendInput.side_effect = dispatch
        self.api.click(11, self.target)
        self.user.SendInput.assert_called_once()

    def test_moved_checkbox_is_not_observed_as_success(self):
        def dispatch(*_):
            self.hit.GetTogglePattern = lambda: SimpleNamespace(ToggleState=1)
            self.hit.BoundingRectangle.left += 1
            return 2

        self.user.SendInput.side_effect = dispatch
        self.assertIn("확인할 수 없습니다", self.api.click(11, self.target))
        self.user.SendInput.assert_called_once()

    def test_partial_dispatch_is_reported_without_retry(self):
        self.user.SendInput.return_value = 1
        self.assertRaisesRegex(RuntimeError, "일부", self.api.click, 11, self.target)
        self.user.SendInput.assert_called_once()

    def test_held_key_during_final_lookup(self):
        def inspect(*_):
            self.user.GetAsyncKeyState.side_effect = lambda vk: -1 if vk == 17 else 0
            return self.hit

        self.auto.ControlFromPoint.side_effect = inspect
        self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SendInput.assert_not_called()

    def test_monitor_changed_or_missing(self):
        for monitor in (None, 3):
            self.user.MonitorFromPoint.return_value = monitor
            self.assertRaises(RuntimeError, self.api.click, 11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_browser_toolbar_only(self):
        self.hit.ControlTypeName = "EditControl"
        root = SimpleNamespace(
            NativeWindowHandle=11,
            ClassName="Chrome_WidgetWin_1",
            ControlTypeName="WindowControl",
        )
        toolbar = SimpleNamespace(
            ControlTypeName="ToolBarControl",
            NativeWindowHandle=0,
            GetParentControl=lambda: root,
        )
        self.hit.GetParentControl = lambda: toolbar
        self.hit.Name = "페이지에서 찾기"
        self.assertIsNone(self.api._target(self.hit, self.window))
        self.hit.Name = "주소 및 검색창"
        self.assertEqual(self.api._target(self.hit, self.window).role, "Edit")
        toolbar.GetParentControl = lambda: SimpleNamespace(
            ControlTypeName="DocumentControl"
        )
        self.assertIsNone(self.api._target(self.hit, self.window))


@unittest.skipUnless(
    sys.platform == "win32" and os.getenv("CUEGLIDE_LIVE_TEST") == "1",
    "requires an interactive test desktop and explicit consent",
)
class WindowsIntegration(unittest.TestCase):
    def test_native_checkbox(self):
        from benchmark.desktop import wait_for_idle
        from cueglide import windows

        windows.enable_dpi()
        wait_for_idle()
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
                result = windows.click(hwnd, current)
                time.sleep(0.2)
                self.assertEqual(user.SendMessageW(box, 0xF0, 0, 0), 1)
                self.assertIn("선택됨", result)
                user.PostMessageW(hwnd, 0x10, 0, 0)  # WM_CLOSE
                self.assertEqual(fixture.wait(timeout=4), 0)
            finally:
                if fixture.poll() is None:
                    fixture.terminate()


if __name__ == "__main__":
    unittest.main()
