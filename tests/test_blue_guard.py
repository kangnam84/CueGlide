"""Exercise the approval boundary with an isolated, entirely fake desktop."""

import ctypes
import os
import sys
import unittest
from importlib.util import find_spec, module_from_spec
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from cueglide.core import Pending


class BlueGuard(unittest.TestCase):
    def setUp(self):
        # Load a private copy so even import-time user32 bindings are fake.
        self.user = Mock()
        self.auto = MagicMock()
        self.enterContext(patch.dict(sys.modules, {"uiautomation": self.auto}))
        spec = find_spec("cueglide.windows")
        self.api = module_from_spec(spec)
        with patch.object(ctypes, "WinDLL", return_value=self.user, create=True):
            spec.loader.exec_module(self.api)
        self.api.time = Mock()
        self.api.time.monotonic.return_value = 0
        self.api._pid = lambda hwnd: os.getpid() if hwnd == 22 else 12345
        self.api._title = lambda hwnd: "Example"
        bounds = self.api.w.RECT(0, 0, 800, 600)
        window = ((11, 12345, "Example", (0, 0, 800, 600), 96), bounds)
        self.api._window = Mock(return_value=window)
        self.user.GetForegroundWindow.return_value = 11
        self.user.WindowFromPoint.return_value = 12
        self.user.GetAncestor.return_value = 11
        self.user.GetAsyncKeyState.return_value = 0
        self.user.MonitorFromPoint.return_value = 1
        self.user.SendInput.return_value = 2
        self.position = (5, 5)
        self.user.GetCursorPos.side_effect = self.read_position
        self.user.SetCursorPos.side_effect = self.move
        self.hit = SimpleNamespace(
            ControlTypeName="CheckBoxControl",
            Name="Example",
            IsEnabled=True,
            IsPassword=False,
            IsOffscreen=False,
            BoundingRectangle=self.api.w.RECT(100, 100, 200, 140),
            GetRuntimeId=lambda: [1, 2],
            GetTogglePattern=lambda: SimpleNamespace(ToggleState=0),
        )
        self.auto.ControlFromPoint.return_value = self.hit
        self.target = self.api._target(self.hit, window)
        self.assertIsNotNone(self.target)
        self.pending = Pending(clock=self.api.time.monotonic)
        self.pending.arm(11, self.target)

    def read_position(self, ptr):
        ptr._obj.x, ptr._obj.y = self.position
        return True

    def move(self, x, y):
        self.position = (x, y)
        return True

    def approve(self):
        target, deadline = self.pending.consume(11, self.target)
        return self.api.click(11, target, deadline=deadline)

    def test_escape_before_focus_transfer(self):
        self.user.GetForegroundWindow.return_value = 22

        def focus(hwnd):
            self.user.GetForegroundWindow.return_value = hwnd
            return True

        self.user.SetForegroundWindow.side_effect = focus
        self.user.GetAsyncKeyState.side_effect = lambda vk: -32768 if vk == 27 else 0
        with self.assertRaises(RuntimeError):
            self.approve()
        self.user.SendInput.assert_not_called()
        self.user.SetCursorPos.assert_not_called()
        self.user.SetForegroundWindow.assert_not_called()

    def test_user_moves_during_focus_transfer(self):
        self.user.GetForegroundWindow.return_value = 22

        def focus(hwnd):
            self.user.GetForegroundWindow.return_value = hwnd
            return self.move(6, 5)

        self.user.SetForegroundWindow.side_effect = focus
        with self.assertRaises(RuntimeError):
            self.approve()
        self.user.SetForegroundWindow.assert_called_once_with(11)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_user_moves_after_hover_no_snap_back(self):
        def lookup(*_):
            if self.user.SetCursorPos.called:
                self.move(151, 120)
            return self.hit

        self.auto.ControlFromPoint.side_effect = lookup
        with self.assertRaises(RuntimeError):
            self.approve()
        self.assertEqual(self.position, (151, 120))
        self.user.SetCursorPos.assert_called_once_with(150, 120)
        self.user.SendInput.assert_not_called()

    def test_provider_init_failure_consumes_approval(self):
        init = self.auto.UIAutomationInitializerInThread.return_value
        init.__enter__.side_effect = OSError("provider unavailable")
        with self.assertRaises((OSError, RuntimeError)):
            self.approve()
        init.__enter__.assert_called_once()
        with self.assertRaises(ValueError):
            self.pending.consume(11, self.target)
        self.user.SetCursorPos.assert_not_called()
        self.user.SendInput.assert_not_called()

    def test_runtime_id_read_fails_after_hover(self):
        def lookup(*_):
            if self.user.SetCursorPos.called:
                self.hit.GetRuntimeId = Mock(side_effect=OSError("disconnected"))
            return self.hit

        self.auto.ControlFromPoint.side_effect = lookup
        with self.assertRaises((OSError, RuntimeError)):
            self.approve()
        self.hit.GetRuntimeId.assert_called_once()
        self.user.SetCursorPos.assert_called_once()
        self.user.SendInput.assert_not_called()

    def test_provider_disconnect_after_dispatch_reports_uncertainty(self):
        def dispatch(*_):
            self.auto.ControlFromPoint.side_effect = OSError("provider detail")
            return 2

        self.user.SendInput.side_effect = dispatch
        result = self.approve()
        self.user.SendInput.assert_called_once()
        self.assertIn("직접 확인", result)
        self.assertNotIn("provider detail", result)
        self.assertNotIn("선택됨", result)
