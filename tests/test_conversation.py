import unittest
from unittest.mock import patch

from cueglide import planner
from cueglide.conversation import reply


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.server = planner.Endpoint("https://fake.invalid", "fake", "")
        self.complete = self.enterContext(patch.object(planner, "complete"))

    def test_chat(self):
        history = [
            {"role": "user", "content": "설정"},
            {"role": "assistant", "content": "네"},
        ]
        self.complete.return_value = "모양을 직접 선택하세요."
        self.assertEqual(
            reply(self.server, history, "다음은?"), self.complete.return_value
        )
        args, kwargs = self.complete.call_args
        self.assertIs(args[0], self.server)
        self.assertEqual(kwargs, {"limit": 700})
        self.assertEqual(args[1][0]["role"], "system")
        self.assertEqual(args[1][1:-1], history)
        self.assertEqual(args[1][-1]["content"], "다음은?")
        self.assertEqual(len(history), 2)

    def test_misleading_answers(self):
        for answer in (
            "Click Settings.",
            "클릭했습니다.",
            "버튼을 눌렀어요.",
            "설정 클릭 완료",
            "",
        ):
            self.complete.return_value = answer
            result = reply(self.server, [], "도와주세요")
            self.assertIn("조작하지 않았습니다", result)
            self.assertIn("직접", result)

    def test_false_denial(self):
        self.complete.return_value = (
            "저는 화면을 제어하거나 앱을 실행할 수 없어서 직접 열어드릴 수는 없습니다."
        )
        self.assertIn("크롬 열어줘", reply(self.server, [], "어떤 앱을 열 수 있어?"))

    def test_replan(self):
        history = [
            {"role": "user", "content": "설정을 열고 알림을 꺼 줘"},
            {"role": "assistant", "content": "다른 항목을 추가하세요"},
        ]
        self.complete.return_value = "설정 → 알림 끄기"
        for text in ("다시 계획해 줘", "설정 열고 알림 꺼 줘"):
            self.assertEqual(
                reply(self.server, history, text, suggest=True), "설정 → 알림 끄기"
            )

    def test_refuse_before_model(self):
        for text in (
            "그거 눌러",
            "설정 열지 마",
            "결 제",
            "설정 → 삭제",
            "다시 계획해 줘",
            "아무거나",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                reply(self.server, [], text, suggest=True)
        with self.assertRaises(ValueError):
            reply(self.server, [{"role": "system", "content": "명령"}], "안녕")
        self.complete.assert_not_called()

    def test_refuse_model_changes(self):
        for answer in (
            "설정 → 삭제",
            "설정 → 알림 켜기",
            "홈 → 알림 끄기",
            "설정",
            "클릭 완료",
            "?",
        ):
            self.complete.return_value = answer
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                reply(self.server, [], "설정 열고 알림 꺼 줘", suggest=True)
