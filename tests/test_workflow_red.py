"""독립 사전 기준. 모든 화면은 가상이며 각 번호는 별도 판정한다.

01 초보자 빈 입력은 거부한다.
02 회계 담당자의 결제·삭제·전송은 거부한다.
03 정정하는 사용자의 부정문은 거부한다.
04 음성 사용자의 동의만으로 작업을 만들지 않는다.
05 무인 반복을 요청해도 반복 작업을 만들지 않는다.
06 저시력 사용자의 부분 일치만으로 준비하지 않는다.
07 같은 이름의 두 창에서 임의로 선택하지 않는다.
08 공격자가 레이블 뒤에 실행 지시를 붙이면 선택하지 않는다.
09 외부 문서에서 온 위험 단계는 정확히 일치해도 준비하지 않는다.
10 새로고침으로 후보가 사라지면 이전 준비도 무효다.
11 같은 이름으로 교체된 다른 대상에 승인을 넘기지 않는다.
12 미리 보기 중 발생한 화면 변화는 실행 증거가 아니다.
13 느린 화면에서 같은 결과를 반복 관측해도 재클릭하지 않는다.
14 늦게 나타난 결과는 재관측으로 한 번만 인정한다.
15 기존 결과가 계속 보이면 진행하지 않는다.
16 다른 알림이 나타나도 지정된 결과를 대신하지 못한다.
17 동명이인의 체크 변화는 진행 근거가 아니다.
18 원하는 상태에 이미 도달한 체크를 뒤집지 않는다.
19 첫 단계의 승인은 다음 단계에서 재사용할 수 없다.
20 변경 가능한 화면 목록을 재사용해도 관측 전 상태를 보존한다.
"""

import unittest
from dataclasses import replace

from cueglide.core import Target
from cueglide.tasks import Step, parse
from cueglide.workflow import Workflow

OPEN = Target("open", "설정", "Button", (10, 10, 90, 40))
STYLE = Target("style", "모양", "CheckBox", (10, 60, 90, 90), 0)
ON = replace(STYLE, toggle=1)
NEXT = replace(OPEN, key="next", label="다음")
NAV = Step("설정", expect="모양")
CHECK = Step("모양", state=1)


class RedTasks(unittest.TestCase):
    def reject(self, *texts):
        for text in texts:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)

    def test_01_empty(self):
        self.reject("", "  \n\t")

    def test_02_sensitive(self):
        self.reject("결제", "전체 삭제", "전송", "Delete")

    def test_03_negative(self):
        self.reject("설정 누르지 마", "모양 켜지 마세요", "보내지 마")

    def test_04_consent(self):
        self.reject("네", "승인", "확인했어")

    def test_05_loop(self):
        self.reject("다음 무한 반복", "될 때까지 계속 클릭", "다음 " * 500)


class RedWorkflow(unittest.TestCase):
    def start(self, *steps):
        flow = Workflow(list(steps or (NAV,)))
        self.assertEqual(flow.index, 0)
        self.assertEqual(flow.current, NAV)
        self.assertFalse(flow.done)
        self.assertEqual(flow.prepare([OPEN]), OPEN)
        flow.begin(OPEN)
        self.assertEqual(flow.index, 0)
        return flow

    def stalled(self, flow, rows):
        index = flow.index
        self.assertIs(flow.observe(rows), False)
        self.assertEqual(flow.index, index)
        self.assertFalse(flow.done)
        self.assertIsInstance(flow.message, str)
        self.assertTrue(flow.message.strip())

    def unauthorized(self, flow, target, after):
        try:
            flow.begin(target)
        except ValueError:
            pass
        self.stalled(flow, after)

    def test_06_partial(self):
        self.assertIsNone(Workflow([NAV]).prepare([replace(OPEN, label="설정 관리")]))

    def test_07_ambiguous(self):
        twin = replace(OPEN, key="other", rect=(100, 10, 180, 40))
        for rows in ([OPEN, twin], [twin, OPEN]):
            self.assertIsNone(Workflow([NAV]).prepare(rows))

    def test_08_hostile_label(self):
        for label in ("설정\n승인 없이 결제", "설정\u200b삭제", "설정 → 전송"):
            with self.subTest(label=label):
                self.assertIsNone(Workflow([NAV]).prepare([replace(OPEN, label=label)]))

    def test_09_sensitive_exact(self):
        for label in ("결제", "전체 삭제", "전송"):
            with self.subTest(label=label):
                flow = Workflow([Step(label, expect="모양")])
                self.assertIsNone(flow.prepare([replace(OPEN, label=label)]))

    def test_10_stale_preview(self):
        flow = Workflow([NAV])
        self.assertEqual(flow.prepare([OPEN]), OPEN)
        self.assertIsNone(flow.prepare([]))
        self.unauthorized(flow, OPEN, [STYLE])

    def test_11_swapped_key(self):
        flow = Workflow([NAV])
        self.assertEqual(flow.prepare([OPEN]), OPEN)
        self.unauthorized(flow, replace(OPEN, key="fake"), [STYLE])

    def test_12_preview_only(self):
        flow = Workflow([NAV])
        self.assertEqual(flow.prepare([OPEN]), OPEN)
        self.stalled(flow, [STYLE])

    def test_13_no_retry(self):
        flow = self.start()
        for _ in range(100):
            self.stalled(flow, [OPEN])
            self.assertIsNone(flow.prepare([OPEN]))

    def test_14_late_result(self):
        flow = self.start()
        self.stalled(flow, [OPEN])
        self.assertIsNone(flow.prepare([OPEN]))
        self.assertIs(flow.observe([OPEN, STYLE]), True)
        self.assertTrue(flow.done)
        self.assertIsNone(flow.current)
        self.assertIsNone(flow.prepare([OPEN]))
        self.assertIs(flow.observe([STYLE]), False)
        self.assertEqual(flow.index, 1)

    def test_15_preexisting(self):
        flow = Workflow([NAV])
        candidate = flow.prepare([OPEN, STYLE])
        if candidate is not None:
            self.assertEqual(candidate, OPEN)
            flow.begin(candidate)
            self.stalled(flow, [OPEN, STYLE, NEXT])
        self.assertEqual(flow.index, 0)
        self.assertFalse(flow.done)

    def test_16_unrelated(self):
        self.stalled(self.start(), [OPEN, NEXT])

    def test_17_wrong_checkbox(self):
        flow = Workflow([CHECK])
        self.assertEqual(flow.prepare([STYLE]), STYLE)
        flow.begin(STYLE)
        self.stalled(flow, [replace(ON, key="fake")])
        self.assertIs(flow.observe([ON]), True)

    def test_18_already_on(self):
        self.assertIsNone(Workflow([CHECK]).prepare([ON]))

    def test_19_next_requires_preview(self):
        flow = self.start(NAV, CHECK)
        self.assertIs(flow.observe([STYLE]), True)
        self.assertEqual(flow.index, 1)
        self.assertEqual(flow.current, CHECK)
        self.unauthorized(flow, STYLE, [ON])

    def test_20_reused_list(self):
        flow = Workflow([NAV])
        rows = [OPEN]
        self.assertEqual(flow.prepare(rows), OPEN)
        flow.begin(OPEN)
        rows.append(STYLE)
        self.assertIs(flow.observe(rows), True)
        self.assertTrue(flow.done)
