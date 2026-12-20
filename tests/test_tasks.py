import unittest
from dataclasses import FrozenInstanceError

from cueglide.core import Target
from cueglide.dokkaebi import resolve
from cueglide.tasks import Step, parse


class TaskParsing(unittest.TestCase):
    def test_state(self):
        expected = [Step("모양", state=1), Step("알림", state=1)]
        for request in (
            "모양 켜고 알림 켜 줘",
            "모양 켜기 → 알림 켜기",
            "모양을 켜고 나서 알림을 켜주세요",
            "모양 켜기\r\n알림 켜기",
        ):
            with self.subTest(request=request):
                self.assertEqual(parse(request), expected)
        self.assertEqual(
            parse("모양 끄고, 그 다음 알림 꺼 줘"),
            [Step("모양", state=0), Step("알림", state=0)],
        )
        self.assertEqual(parse("알림 끄기 => 무음"), [Step("알림", "무음", 0)])
        with self.assertRaises(FrozenInstanceError):
            expected[0].state = 0

    def test_navigation(self):
        for request in (
            "설정 열고 모양 눌러 줘",
            "설정을 연 후 모양을 클릭해 주세요",
            "설정 열기 그리고 모양 누르기",
            "설정 그 다음 모양",
            "설정 누르고 그리고 모양 선택",
            "설정 → 모양",
        ):
            with self.subTest(request=request):
                self.assertEqual(parse(request), [Step("설정"), Step("모양")])
        self.assertEqual(
            parse("설정 => 모양 → 모양 => 테마"),
            [Step("설정", "모양"), Step("모양", "테마")],
        )
        steps = parse("주문 내역 열고 배송 조회 열어 줘")
        self.assertEqual(steps, [Step("주문 내역"), Step("배송 조회")])
        for step in steps:
            target = Target("row", step.query, "Button", (0, 0, 10, 10))
            self.assertEqual(resolve(step.query, [target]), [target])

    def rejected(self, *requests):
        for request in requests:
            with (
                self.subTest(request=request),
                self.assertRaisesRegex(ValueError, "[가-힣]"),
            ):
                parse(request)

    def test_limits(self):
        self.assertEqual(parse("설정"), [Step("설정")])
        self.assertEqual(len(parse("홈→설정→모양→테마→검색→도움말")), 6)
        self.rejected(
            None,
            "",
            " ",
            "홈→설정→모양→테마→검색→도움말→알림",
            "설정→",
            "→설정",
            "홈→→설정",
            "홈\n\n설정",
            "설정=>",
            "=>모양",
            "홈=>설정=>모양",
            "설정 열고",
            "켜고 알림 켜기",
            "설정\u200b",
            "설정\x00",
            "가" * 301,
        )

    def test_cancel_or_ambiguous(self):
        self.rejected(
            "취소",
            "설정 → 취소 버튼",
            "모양 켜고 알림 켜지 마",
            "모양 안 켜고 알림 켜 줘",
            "알림 끄지 말고 모양 켜",
            "설정 말고 모양",
            "설정 또는 모양",
            "설정과 모양 눌러",
            "모양 켜기 끄기",
            "그거 눌러 줘",
            "설정 → 아무거나",
            "설정 => 취소",
            "설정 → not now",
            "알림 켜도 될까?",
        )

    def test_risk_anywhere(self):
        self.rejected(
            "주문",
            "주문 내역 열고 주문 눌러 줘",
            "설정 → 결 제",
            "송금하고 설정 열어",
            "메일 보내기",
            "설정 => 삭제",
            "계정 탈퇴",
            "파일 지워 줘",
            "홈 → ＤＥＬＥＴＥ",
            "설치",
        )

    def test_consent_and_repetition(self):
        self.rejected(
            "넵",
            "확인했습니다",
            "알겠어요",
            "홈 → 확인 완료",
            "좋아요",
            "다음 계속 눌러 줘",
            "무한 클릭",
            "검색 결과가 나올 때까지",
            "알림 켜고 모양 세 번 클릭",
            "홈 12회",
            "다음 연타",
            "repeat next",
            "알림안켜고 모양 켜 줘",
            "알림 못끄기",
        )
