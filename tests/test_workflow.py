"""Synthetic snapshots only. No native windows or input."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from cueglide.core import Target
from cueglide.tasks import Step, parse
from cueglide.workflow import Workflow

STYLE = Target("a", "모양", "CheckBox", (2, 1, 4, 5), 0)
ON = replace(STYLE, toggle=1)
ALERT = replace(STYLE, key="b", label="알림", rect=(2, 6, 4, 9))
OPEN = Target("c", "설정", "Button", (1, 10, 3, 12))


class WorkflowTests(unittest.TestCase):
    def test_demo(self):
        flow = Workflow(parse("모양 켜기 → 알림 켜기"))
        self.assertEqual(flow.index, 0)
        self.assertEqual(flow.current, Step("모양", state=1))
        self.assertEqual(flow.prepare([STYLE, ALERT]), STYLE)
        flow.begin(STYLE)
        self.assertTrue(flow.observe([ON, ALERT]))
        self.assertEqual(flow.index, 1)
        self.assertFalse(flow.observe([ON, ALERT]))
        self.assertEqual(flow.prepare([ON, ALERT]), ALERT)
        flow.begin(ALERT)
        self.assertTrue(flow.observe([ON, replace(ALERT, toggle=1)]))
        self.assertTrue(flow.done)
        self.assertIsNone(flow.current)
        self.assertIsNone(flow.prepare([STYLE]))
        self.assertFalse(flow.observe([STYLE]))
        self.assertEqual(flow.index, 2)

    def test_already_satisfied_skips_one_step_without_approval(self):
        flow = Workflow([Step("모양", state=1), Step("알림", state=0)])
        for row in (ON, ALERT):
            self.assertIsNone(flow.prepare([ON, ALERT]))
            with self.assertRaises(ValueError):
                flow.begin(row)
        self.assertTrue(flow.done)

    def test_unsafe_or_ambiguous(self):
        for label in ("삭제", "Ｄｅｌｅｔｅ", "송 금", "다운로드", "권한 허용"):
            flow = Workflow([Step(label)])
            self.assertIsNone(flow.prepare([replace(OPEN, label=label)]))
        flow = Workflow([Step("모양", state=1)])
        for rows in (
            [],
            [STYLE, replace(STYLE, key="x", label="Appearance")],
            [STYLE, replace(ALERT, key=STYLE.key)],
            [replace(STYLE, toggle=None)],
            [replace(STYLE, toggle=2)],
            [replace(STYLE, role="Button")],
            [replace(STYLE, label="모양 삭제")],
        ):
            self.assertIsNone(flow.prepare(rows))
            self.assertEqual(flow.index, 0)

    def test_preview_recovery_and_polling(self):
        flow = Workflow([Step("모양", state=1), Step("알림")])
        self.assertEqual(flow.prepare([STYLE]), STYLE)
        with self.assertRaises(ValueError):
            flow.begin(ON)
        with self.assertRaises(ValueError):
            flow.begin(STYLE)
        self.assertEqual(flow.prepare([STYLE]), STYLE)
        flow.begin(STYLE)
        for rows in ([], [STYLE, ALERT], [replace(ON, key="x")], [ON, STYLE]):
            self.assertFalse(flow.observe(rows))
            self.assertIsNone(flow.prepare([ON]))
            self.assertEqual(flow.index, 0)
            with self.assertRaises(ValueError):
                flow.begin(STYLE)
        self.assertTrue(flow.observe([ON]))

    def test_only_one_begin_wins(self):
        flow = Workflow([Step("모양")])
        self.assertEqual(flow.prepare([ON]), ON)

        def attempt(_):
            try:
                flow.begin(ON)
            except ValueError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(16))), 1)
        self.assertFalse(flow.observe([replace(ON, toggle=2)]))
        self.assertTrue(flow.observe([STYLE]))

    def test_explicit_expectation_cannot_be_replaced_by_other_evidence(self):
        for state in (None, 1):
            flow = Workflow([Step("모양", expect="설정", state=state), Step("알림")])
            self.assertEqual(flow.prepare([STYLE]), STYLE)
            flow.begin(STYLE)
            self.assertFalse(flow.observe([ON, ALERT]))
            if state is not None:
                self.assertFalse(flow.observe([STYLE, OPEN]))
            self.assertTrue(flow.observe([ON, OPEN]))

    def test_next_label_must_be_new_and_unique(self):
        for existing in (True, False):
            flow = Workflow([Step("설정"), Step("알림")])
            rows = [OPEN]
            if existing:
                rows.append(ALERT)
            self.assertEqual(flow.prepare(rows), OPEN)
            flow.begin(OPEN)
            rows.clear()
            self.assertFalse(flow.observe([ALERT, replace(ALERT, key="d")]))
            self.assertEqual(flow.observe([ALERT]), not existing)

    def test_existing_expectation_blocks_preview(self):
        flow = Workflow([Step("설정", expect="알림")])
        self.assertIsNone(flow.prepare([OPEN, ALERT]))
        self.assertFalse(flow.done)

    def test_final_button_warns_before_approval_and_stays_unconfirmed(self):
        flow = Workflow([Step("설정")])
        self.assertEqual(flow.prepare([OPEN]), OPEN)
        self.assertIn("자동으로 확인할 수 없습니다", flow.message)
        self.assertIn("=>", flow.message)
        flow.begin(OPEN)
        self.assertFalse(flow.observe([ALERT]))
        self.assertFalse(flow.done)
        self.assertIsNone(flow.prepare([OPEN]))
