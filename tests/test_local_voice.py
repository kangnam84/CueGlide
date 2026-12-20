"""No audio device, model, network or GUI is used."""

import os
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from cueglide.local_voice import transcribe


class LocalVoice(unittest.TestCase):
    def setUp(self):
        self.cancel = threading.Event()
        self.enterContext(patch.dict(os.environ, {"DOKKAEBI_VOICE_MODEL": "offline"}))
        os.environ.pop("DOKKAEBI_VOICE_DEVICE", None)
        self.enterContext(patch.object(Path, "is_dir", return_value=True))
        self.files = self.enterContext(patch.object(Path, "is_file", return_value=True))
        self.sd = MagicMock()
        self.sd.query_devices.return_value = {"default_samplerate": 48000.0}
        self.stream = self.sd.InputStream.return_value.__enter__.return_value
        self.stream.read.return_value = (MagicMock(), False)
        self.np = MagicMock()
        self.np.empty.side_effect = lambda size, dtype: MagicMock(size=size)
        self.whisper = MagicMock()
        self.model = self.whisper.WhisperModel.return_value
        self.model.transcribe.return_value = (
            iter([SimpleNamespace(text=" 도깨비"), SimpleNamespace(text=" 연습 ")]),
            None,
        )
        self.enterContext(
            patch.dict(
                sys.modules,
                {
                    "numpy": self.np,
                    "sounddevice": self.sd,
                    "faster_whisper": self.whisper,
                },
            )
        )

    def test_default_input_resampled_and_local_only(self):
        self.assertEqual(transcribe(self.cancel), "도깨비 연습")
        self.sd.query_devices.assert_called_once_with(None, "input")
        self.sd.InputStream.assert_called_once_with(
            device=None, channels=1, samplerate=48000, dtype="float32"
        )
        self.assertEqual(
            sum(c.args[0] for c in self.stream.read.call_args_list), 288000
        )
        self.np.arange.assert_any_call(96000)
        self.np.interp.assert_called_once()
        self.whisper.WhisperModel.assert_called_once_with(
            "offline", device="cpu", compute_type="int8", local_files_only=True
        )
        self.model.transcribe.assert_called_once_with(
            self.np.interp.return_value.astype.return_value,
            language="ko",
            task="transcribe",
            vad_filter=True,
        )

    def test_device_zero_native_rate(self):
        os.environ["DOKKAEBI_VOICE_DEVICE"] = "0"
        self.sd.query_devices.return_value = {"default_samplerate": 16000}
        transcribe(self.cancel)
        self.sd.query_devices.assert_called_once_with(0, "input")
        self.assertEqual(sum(c.args[0] for c in self.stream.read.call_args_list), 96000)
        self.np.interp.assert_not_called()

    def test_missing_tokenizer(self):
        self.files.side_effect = [True, False]
        with self.assertRaisesRegex(RuntimeError, "tokenizer.json"):
            transcribe(self.cancel)
        self.sd.InputStream.assert_not_called()
        self.whisper.WhisperModel.assert_not_called()

    def test_reject_network_path(self):
        os.environ["DOKKAEBI_VOICE_MODEL"] = "//server/share"
        with self.assertRaisesRegex(RuntimeError, "로컬"):
            transcribe(self.cancel)
        self.files.assert_not_called()
        self.sd.InputStream.assert_not_called()

    def test_invalid_device(self):
        os.environ["DOKKAEBI_VOICE_DEVICE"] = "-1"
        with self.assertRaisesRegex(RuntimeError, "마이크 번호"):
            transcribe(self.cancel)
        self.sd.InputStream.assert_not_called()

    def test_cancel_before_start(self):
        self.cancel.set()
        with self.assertRaisesRegex(RuntimeError, "취소"):
            transcribe(self.cancel)
        self.sd.query_devices.assert_not_called()

    def test_cancel_during_capture(self):
        def read(count):
            self.cancel.set()
            return MagicMock(), False

        self.stream.read.side_effect = read
        with self.assertRaisesRegex(RuntimeError, "취소"):
            transcribe(self.cancel)
        self.stream.read.assert_called_once()
        self.sd.InputStream.return_value.__exit__.assert_called_once()
        self.whisper.WhisperModel.assert_not_called()

    def test_cancel_discards_partial_result(self):
        def segments():
            yield SimpleNamespace(text="일부")
            self.cancel.set()

        self.model.transcribe.return_value = (segments(), None)
        with self.assertRaisesRegex(RuntimeError, "취소"):
            transcribe(self.cancel)

    def test_mic_error_is_sanitized(self):
        self.stream.read.side_effect = OSError("private")
        with self.assertRaisesRegex(RuntimeError, "마이크") as error:
            transcribe(self.cancel)
        self.assertNotIn("private", str(error.exception))
        self.whisper.WhisperModel.assert_not_called()

    def test_silence(self):
        self.model.transcribe.return_value = (iter([]), None)
        with self.assertRaisesRegex(RuntimeError, "감지되지"):
            transcribe(self.cancel)
