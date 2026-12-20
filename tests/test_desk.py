"""Exercise real desk dispatch callbacks with a fake Windows boundary."""

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from cueglide import desk
from cueglide.core import Pending, Target
from cueglide.guidance import Guidance
from cueglide.tasks import parse
from cueglide.workflow import Workflow


class ApprovalRace(unittest.TestCase):
    def setUp(self):
        self.windows = self.enterContext(patch.object(desk, "windows"))
        self.windows._pointer.return_value = (42, 52)
        view = desk.Desk.__new__(desk.Desk)
        view.window = Mock()
        view.status = Mock()
        view.arm_btn = Mock()
        view.confirm = Mock()
        view.app = Mock()
        view.steps = Mock()
        view.run = Mock()
        view.bound = Mock(return_value=True)
        view.note = Mock()
        view.scan = Mock()
        view.epoch = 1
        view.timer = None
        view.hwnd = 7
        view.observing = False
        view.flow = Workflow(parse("연습 상세 => 연습 결과"))
        self.target = Target("1", "연습 상세", "Button", (10, 10, 28, 28))
        self.outcome = replace(self.target, key="2", label="연습 결과", role="Text")
        view.target = view.flow.prepare([self.target])
        view.pending = Pending()
        view.pending.arm(view.hwnd, view.target)
        self.view = view
        view.act()
        self.dispatch = view.run.call_args.args[2]
        self.windows.click.assert_not_called()

    def test_late_cancel(self):
        self.view.cancel()
        self.dispatch(Guidance("ok", [self.target]))
        self.windows.click.assert_not_called()

    def test_motion_after_consent(self):
        self.windows._pointer.return_value = (40, 42)
        self.dispatch(Guidance("ok", [self.target]))
        self.windows.click.assert_not_called()

    def test_result_appeared_early(self):
        self.dispatch(Guidance("ok", [self.target, self.outcome]))
        self.windows.click.assert_not_called()

    def test_dispatch_once_and_require_expected_text(self):
        self.dispatch(Guidance("ok", [self.target]))
        self.view.act()
        self.windows.click.assert_called_once()
        self.assertFalse(self.view.flow.observe([self.target]))
        self.assertTrue(self.view.flow.observe([self.outcome]))
        self.assertTrue(self.view.flow.done)
