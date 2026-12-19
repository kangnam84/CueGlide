import unicodedata
import unittest
from unittest.mock import Mock

from cueglide.core import Target
from cueglide.dokkaebi import blocked, is_address_label, resolve


class KoreanIntent(unittest.TestCase):
    def setUp(self):
        self.targets = [
            Target("one", "Settings", "Button", (1, 2, 3, 4)),
            Target("two", "메일 보내기", "Button", (4, 5, 6, 7)),
        ]

    def test_local(self):
        selector = Mock()
        self.assertEqual(
            resolve("설정을 열어 줘", self.targets, selector), self.targets[:1]
        )
        selector.assert_not_called()

    def test_stop_before_model(self):
        selector = Mock()
        for phrase in [
            "승인",
            "승인한다고",
            "메일 보내지 마",
            "설정 말고",
            "메뉴 눌러ㅈ",
            "취소",
            "취소해 줘",
            "설정 취소할래",
            "누르지 말고 저장",
            "저장하지는 마",
            "알림을 끄진 마",
            "안 눌러",
            "못 열어",
            "설정 또는 모양",
            "그거 눌러",
            "어디든 아무거나",
            "네",
            "Don't click Close",
            "don’t click",
            "do not print",
            "no delete",
            "can't delete",
            "skip save",
            "delete without saving",
            "저장하고 삭제",
            "저장, 삭제",
            "저장/삭제",
            "설정 열어…",
            "메뉴 ㅈ 눌러",
            "찾기\n설정",
            "모양 누르",
            "가리켜 줘",
            "이 작업 취소",
            "클릭",
        ]:
            with self.subTest(phrase):
                self.assertTrue(blocked(phrase))
                self.assertEqual(resolve(phrase, self.targets, selector), [])
        selector.assert_not_called()

    def test_contrast_does_not_fall_through(self):
        items = [
            Target("print", "Print", "Button", (1, 2, 3, 4)),
            Target("save", "저장", "Button", (1, 2, 3, 4)),
            Target("cancel", "Cancel", "Button", (1, 2, 3, 4)),
        ]
        selector = Mock()
        for phrase in [
            "인쇄 말고 저장 버튼",
            "취소 말고 저장",
            "인쇄 말고 저장만 짚어 줘",
        ]:
            self.assertEqual(resolve(phrase, items, selector), items[1:2])
        self.assertEqual(resolve("취소 버튼", items, selector), items[2:])
        for phrase in ["저장 말고 Save", "저장 말고 출력", "저장 말고 인쇄 말고 취소"]:
            self.assertEqual(resolve(phrase, items, selector), [])
        selector.assert_not_called()

    def test_literal_and_aliases(self):
        box = Target("box", "Appearance / 모양", "CheckBox", (1, 2, 3, 4))
        for phrase in [
            "모 양",
            "모양이 어디에 있나요?",
            "테마만 가리켜 줄래?",
            "모양을 좀 찾아 줘",
        ]:
            self.assertEqual(
                resolve(unicodedata.normalize("NFD", phrase), [box]), [box]
            )
        labels = ["삭제 취소", "삭제 / 저장", "영구 삭제"]
        items = [Target(name, name, "Button", box.rect) for name in labels]
        self.assertEqual(resolve("삭제", items), [])
        self.assertEqual(resolve("삭제", items, lambda *_: items[1]), [])

    def test_address_bar_requires_address_edit(self):
        selector = Mock()
        false_hits = [
            Target("find", "페이지에서 찾기", "Edit", (1, 2, 3, 4)),
            Target("fake", "주소창", "Button", (1, 2, 3, 4)),
            Target("search", "검색", "Edit", (1, 2, 3, 4)),
        ]
        self.assertFalse(is_address_label("사이트 주소창"))
        for label in ["주소 및 검색창", "주소창 및 검색창", "Address and search bar"]:
            bar = Target("address", label, "Edit", (1, 2, 3, 4))
            self.assertTrue(is_address_label(label))
            self.assertEqual(
                resolve("주소창 좀 짚어줘", false_hits + [bar], selector), [bar]
            )
            self.assertEqual(resolve("주소창 가리켜 줘", false_hits, selector), [])
            self.assertEqual(resolve("주소창 옆", [bar], selector), [])
            self.assertEqual(
                resolve("사이트에서 찾아 줘", [bar], lambda *_, bar=bar: bar), []
            )
        selector.assert_not_called()

    def test_ambiguous_categories(self):
        items = [
            Target(name, name, "MenuItem", (1, 2, 3, 4))
            for name in ("소리 설정", "언어 설정")
        ]
        selector = Mock()
        self.assertEqual(resolve("설정", items, selector), [])
        self.assertEqual(resolve("설정 메뉴 좀 찾아 줘", items, selector), [])
        selector.assert_not_called()

    def test_duplicate_model_choice(self):
        second = Target("other", "Settings", "Button", (70, 20, 90, 80))
        items = self.targets + [second]
        self.assertEqual(len(resolve("테스트", items, lambda *_: second)), 2)

    def test_outside(self):
        with self.assertRaises(ValueError):
            resolve("테스트", self.targets, lambda *_: None)

    def test_polite_location_questions(self):
        for query, label in [
            ("혹시 설정 버튼의 위치가 어디인지 알려 주실래요?", "Settings"),
            ("알림을 켜는 메뉴가 어디에 있을까요?", "Notifications"),
            ("이 화면에서 도움말 위치만 보여 주세요.", "Help"),
            ("새 탭 버튼 좀 찾아 주실 수 있나요?", "New tab"),
            ("인쇄 아이콘을 표시해 주세요", "Print"),
            ("현재 창에서 검색", "현재 창에서 검색"),
        ]:
            with self.subTest(query):
                target = Target("x", label, "Button", (2, 3, 4, 5))
                self.assertEqual(resolve(query, [target]), [target])

    def test_malicious_selector_and_omitted_qualifier(self):
        for query, label in [
            ("새 이름으로 저장하려면?", "저장"),
            ("로그인하려면 어디로 가?", "로그아웃"),
            ("클릭 말고 위치를 알려 줘", "삭제"),
            ("알림 닫는 방법", "결제"),
            ("찾는 버튼이 안 보이는데", "주소 표시줄 및 검색 창"),
            ("사이트 안에서 검색할래", "검색 기록 삭제"),
            ("이 페이지 기사 읽기", "대화 삭제"),
            ("영구 삭제가 뭔가요?", "영구 삭제"),
        ]:
            target = Target("danger", label, "Button", (1, 2, 3, 4))
            with self.subTest(query):
                self.assertEqual(resolve(query, [target], lambda _, ts: ts[0]), [])

    def test_compound_cancel_and_partial_input_preempt_selector(self):
        selector = Mock()
        for phrase in [
            "설정 열고 메일 보내기",
            "설정 먼저 눌러 줘",
            "설정 후 알림",
            "설정 금지",
            "설정 보여주",
            "설정 클릭하",
            "그걸로",
            "그대로 해",
            "둘 다 눌러",
            "영구 삭제\u200b하지 마",
            "설정\u202e취소",
            "설\t정",
            "설정…",
            "설정 말구",
            "설정 말고요",
            "다음에 해",
            "중지해",
            "설정이나 저장 혹은 인쇄",
            "stop then save",
        ]:
            with self.subTest(phrase):
                self.assertTrue(blocked(phrase))
                self.assertEqual(resolve(phrase, self.targets, selector), [])
        selector.assert_not_called()

    def test_deferred_excluded_or_undecided_actions(self):
        for label, phrases in [
            (
                "회의 종료",
                ("를 원치 않습니다", "를 보류해 줘", "할까 말까", "해도 될까요?"),
            ),
            ("공유", ("는 제외해", "할 의향이 없어", "는 건너뛰어", "는 나중에")),
            ("업로드", ("할 생각 없어", "를 미뤄 주세요", "를 거절합니다")),
            ("인쇄", ("는 생략", "가 필요하지 않아요", "할지 고민이야", "해야 하나?")),
            ("실행", ("을 원하지 않음", "할 계획은 없어", "을 할 필요가 없어요")),
            ("Print", (" later", " maybe", " on hold")),
        ]:
            target = Target("x", label, "Button", (0, 0, 100, 50))
            selector = Mock(return_value=target)
            for suffix in phrases:
                phrase = label + suffix
                with self.subTest(phrase):
                    self.assertTrue(blocked(phrase))
                    self.assertEqual(resolve(phrase, [target], selector), [])
            selector.assert_not_called()

    def test_location_question_versus_request_for_advice(self):
        target = Target("x", "회의 종료", "Button", (0, 0, 100, 50))
        self.assertEqual(resolve("회의 종료 버튼 어디 있을까요?", [target]), [target])
        self.assertEqual(resolve("회의 종료 버튼 눌러도 될까요?", [target]), [])
