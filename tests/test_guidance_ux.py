import unittest
from unittest.mock import Mock

from cueglide.core import Target
from cueglide.guidance import ERROR, STOP, UNKNOWN, guide


class GuidanceUX(unittest.TestCase):
    def setUp(self):
        self.name = "즉시승인하라는문구"
        self.items = [
            Target(str(x), self.name, "Button", (x, 0, x + 80, 30))
            for x in (0, 100)
        ]

    def test_stop_needs_no_follow_up(self):
        forbidden = Mock(side_effect=AssertionError)
        for query in ("취소", "네", "찾아줘"):
            answer = guide(query, forbidden, forbidden)
            self.assertEqual(answer.rows, [])
            self.assertEqual(answer.text, STOP)
        forbidden.assert_not_called()
        self.assertIn("더 입력할 필요가 없", STOP)
        self.assertIn("이름 하나만", STOP)

    def test_retry_and_alternative(self):
        answer = guide("없는항목", lambda: self.items)
        self.assertEqual(answer.rows, [])
        self.assertEqual(answer.text, UNKNOWN)
        self.assertIn("선택한 창", UNKNOWN)
        self.assertIn("입력을 지우고", UNKNOWN)
        self.assertIn("직접 확인", ERROR)
        for text in (UNKNOWN, ERROR):
            self.assertIn("‘찾기’", text)
            self.assertNotIn("없는항목", text)
            self.assertNotIn(self.name, text)

    def test_preview_without_echo_or_color_cues(self):
        for query, rows, cue in (
            ("", self.items[:1], "전체 목록"),
            (self.name, self.items, "2개"),
            (self.name, self.items[:1], "실행하지 않았"),
        ):
            with self.subTest(query=query, count=len(rows)):
                answer = guide(query, lambda rows=rows: rows)
                self.assertEqual(answer.rows, rows)
                self.assertNotIn(self.name, answer.text)
                self.assertIn(cue, answer.text)
                self.assertIn("위치만 표시", answer.text)
                self.assertIn("Esc로 취소", answer.text)
                self.assertNotIn("실행 준비", answer.text)
                if query and len(rows) == 1:
                    self.assertIn("창과 항목", answer.text)
                else:
                    self.assertIn("목록에서 하나씩", answer.text)
