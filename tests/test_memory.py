import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cueglide.memory import Memory, _dpapi


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root)))
        self.memory = Memory()

    def test_session_is_private_and_never_written(self):
        self.memory.add("user", "안녕")
        self.memory.add("assistant", "반갑습니다")
        self.memory.history()[0]["content"] = "변경"
        self.assertEqual(
            self.memory.history(),
            [
                {"role": "user", "content": "안녕"},
                {"role": "assistant", "content": "반갑습니다"},
            ],
        )
        with self.assertRaises(ValueError):
            self.memory.add("system", "지시")
        self.assertEqual(Memory().history(), [])
        self.memory.clear_chat()
        self.assertEqual(self.memory.history(), [])
        self.assertEqual(self.memory.names(), [])
        self.assertIsNone(self.memory.recall("없음"))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_reject_sensitive_names_and_values(self):
        for text in (
            "비 밀 번 호",
            "암호",
            "비번",
            "API_KEY",
            "인증번호",
            "PＡSSword",
            "access-token",
            "Bearer example",
            "OTP 123456",
            "sk-example12345",
            "-----BEGIN PRIVATE KEY-----",
            "",
            "   ",
        ):
            for pair in [(text, "내용"), ("제목", text)]:
                with self.subTest(pair=pair), self.assertRaises(ValueError):
                    self.memory.remember(*pair)
        self.assertEqual(list(self.root.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_explicit_round_trip_and_forget(self):
        steps = "1. 설정 열기\n2. Open the display settings and select the monitor"
        self.memory.add("user", "session-only")
        self.memory.remember(" favorite ", steps)
        self.memory.clear_chat()
        other = Memory(self.root / "Dokkaebi")
        self.assertEqual(other.recall("favorite"), steps)
        self.assertEqual(other.history(), [])
        other.remember("a", "initial-value")
        self.assertEqual(self.memory.names(), ["a", "favorite"])
        (file,) = (self.root / "Dokkaebi").iterdir()
        data = file.read_bytes()
        self.assertEqual(
            json.loads(_dpapi(data, protect=False)),
            {"favorite": steps, "a": "initial-value"},
        )
        for plain in (b"favorite", b"initial-value", b"session-only"):
            self.assertNotIn(plain, data)
        self.memory.remember("a", "수정")
        self.assertEqual(other.recall("a"), "수정")
        other.forget("favorite")
        other.forget("favorite")
        self.assertIsNone(self.memory.recall("favorite"))
        self.assertEqual(Memory().names(), ["a"])

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_corrupt_file_never_overwritten(self):
        self.memory.remember("작업", "열기")
        (file,) = (self.root / "Dokkaebi").iterdir()
        file.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "메모"):
            self.memory.remember("추가", "닫기")
        self.assertEqual(file.read_bytes(), b"broken")

    def test_encryption_failure_never_writes_plaintext(self):
        with (
            patch("cueglide.memory._dpapi", side_effect=OSError),
            self.assertRaisesRegex(ValueError, "메모"),
        ):
            self.memory.remember("작업", "열기")
        self.assertEqual(list(self.root.iterdir()), [])
