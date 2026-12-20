"""Exercise pointer-only approval with fake Win32, UIA and clock boundaries."""

import sys
import unittest
from unittest.mock import MagicMock, call, patch

from cueglide.core import Target


@unittest.skipUnless(sys.platform == "win32", "requires Win32 structure definitions")
class MoveTests(unittest.TestCase):
    def setUp(self):
        from cueglide import windows

        self.api = windows
        self.user = self.enterContext(patch.object(windows, "user"))
        self.auto = MagicMock()
        self.enterContext(patch.dict(sys.modules, {"uiautomation": self.auto}))
        self.clock = self.enterContext(patch.object(windows, "time"))
        self.clock.monotonic.return_value = 0
        self.user.GetForegroundWindow.return_value = 7
        self.user.WindowFromPoint.return_value = 8
        self.user.GetAncestor.return_value = 7
        self.user.GetAsyncKeyState.return_value = 0
        self.user.SetCursorPos.return_value = True
        self.target = Target("a", "연습", "Button", (-80, 10, -20, 40))
        self.enterContext(patch.object(windows, "_window", return_value=((7,), None)))
        self.hit = self.enterContext(
            patch.object(windows, "_target", return_value=self.target)
        )
        self.pointer = self.enterContext(patch.object(windows, "_pointer"))
        self.pointer.side_effect = [(0, 0), (0, 0), (-50, 25)]
        self.addCleanup(self.user.SendInput.assert_not_called)
        self.addCleanup(self.user.mouse_event.assert_not_called)

    def move(self, deadline=10):
        return self.api.move(7, self.target, deadline=deadline)

    def test_move_only_rechecks_hover(self):
        self.assertIn("클릭하지 않았습니다", self.move())
        self.user.SetCursorPos.assert_called_once_with(-50, 25)
        self.assertEqual(self.auto.ControlFromPoint.call_args_list, [call(-50, 25)] * 2)

    def test_invalid_or_expired_approval(self):
        for value in (None, float("nan"), float("inf"), 0):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(RuntimeError, "승인"),
            ):
                self.move(value)
        self.user.SetCursorPos.assert_not_called()

    def test_slow_lookup_exceeds_internal_limit(self):
        self.clock.monotonic.side_effect = [0, 0, 3]
        self.assertRaisesRegex(RuntimeError, "승인", self.move)
        self.user.SetCursorPos.assert_not_called()

    def test_expiry_after_motion(self):
        self.clock.monotonic.side_effect = [0, 0, 0, 1]
        self.assertRaisesRegex(RuntimeError, "승인", self.move, 1)
        self.user.SetCursorPos.assert_called_once()

    def test_held_key(self):
        self.user.GetAsyncKeyState.return_value = -1
        self.assertRaisesRegex(RuntimeError, "누른 키", self.move)
        self.user.SetCursorPos.assert_not_called()

    def test_user_motion(self):
        self.pointer.side_effect = [(0, 0), (1, 0)]
        self.assertRaisesRegex(RuntimeError, "포인터", self.move)
        self.user.SetCursorPos.assert_not_called()

    def test_hover_changed_target(self):
        self.hit.side_effect = [self.target, None]
        self.assertRaisesRegex(RuntimeError, "항목", self.move)
        self.user.SetCursorPos.assert_called_once()

    def test_shared_click_lock(self):
        with self.api._CLICK_LOCK:
            self.assertRaisesRegex(RuntimeError, "처리 중", self.move)
        self.user.SetCursorPos.assert_not_called()
