"""Independent Korean utterances for the launch parser. No browser is started."""

import unittest

from cueglide.launch import parse


class LaunchRedTests(unittest.TestCase):
    def test_direct_requests(self):
        self.assertEqual(parse("크롬 열어줘"), "chrome")
        self.assertEqual(parse("엣지 실행해줘"), "edge")

    def assert_rejected(self, *utterances):
        for text in utterances:
            with self.subTest(text=text):
                self.assertIsNone(parse(text))

    def test_negation_and_correction(self):
        self.assert_rejected(
            "크롬 열지 마",
            "엣지 실행하지 말아줘",
            "크롬 열어줘 아니 취소",
            "아니 엣지 실행해줘는 취소야",
            "크롬 말고 엣지 실행해줘",
        )

    def test_multiple_actions(self):
        self.assert_rejected(
            "크롬 열어줘 엣지 실행해줘",
            "엣지 실행해줘\n크롬 열어줘",
            "파일 저장하고 크롬 열어줘",
            "엣지 실행해줘 그리고 메일 보내줘",
            "크롬 열어줘 크롬 열어줘",
        )

    def test_paths_and_addresses(self):
        self.assert_rejected(
            r"크롬 열어줘 C:\자료\결재.html",
            r"\\공유서버\문서\엣지 실행해줘",
            "https://example.invalid/크롬 열어줘",
            "엣지 실행해줘 example.invalid",
            "크롬 열어줘 127.0.0.1:8080",
        )

    def test_ambiguous_or_quoted_speech(self):
        self.assert_rejected(
            "",
            "브라우저 열어줘",
            "크롬 아니면 엣지 실행해줘",
            "크롬 열어줘도 될까?",
            "‘엣지 실행해줘’라고 말하면 돼?",
            "회의 끝나면 크롬 열어줘",
            "엣지 실행 방법 알려줘",
            "크롬북 열어줘",
        )
