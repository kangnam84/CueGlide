"""Six-second Korean dictation using only a local faster-whisper model."""

import os
import threading
from pathlib import Path

_RATE = 16000
_SECONDS = 6


def _check(cancel):
    if cancel.is_set():
        raise RuntimeError("음성 입력을 취소했습니다.")


def _settings():
    raw = os.getenv("DOKKAEBI_VOICE_MODEL", "").strip()
    folder = Path(raw)
    # Without tokenizer.json faster-whisper can fall back to a remote tokenizer.
    try:
        if (
            not raw
            or raw.replace("\\", "/").startswith("//")
            or not folder.is_dir()
            or not (folder / "model.bin").is_file()
            or not (folder / "tokenizer.json").is_file()
        ):
            raise ValueError
    except (ValueError, OSError):
        raise RuntimeError(
            "DOKKAEBI_VOICE_MODEL에 model.bin과 tokenizer.json이 있는 "
            "로컬 한국어 지원 모델 폴더를 지정하세요."
        ) from None
    device = os.getenv("DOKKAEBI_VOICE_DEVICE", "").strip()
    if device and not (device.isascii() and device.isdecimal() and len(device) <= 9):
        raise RuntimeError("DOKKAEBI_VOICE_DEVICE에 마이크 번호를 입력하세요.")
    return str(folder), int(device) if device else None


def _record(sd, np, device, cancel):
    info = sd.query_devices(device, "input")
    rate = round(info["default_samplerate"])
    channels = 2 if info.get("max_input_channels", 1) == 2 else 1
    if rate <= 0:
        raise ValueError
    samples = np.empty(rate * _SECONDS, dtype=np.float32)
    block = max(1, rate // 10)
    _check(cancel)
    with sd.InputStream(
        device=device, channels=channels, samplerate=rate, dtype="float32"
    ) as stream:
        for start in range(0, samples.size, block):
            _check(cancel)
            count = min(block, samples.size - start)
            data, overflow = stream.read(count)
            if overflow:
                raise BufferError
            samples[start : start + count] = data[:, 0]
    _check(cancel)
    if rate != _RATE:
        positions = np.arange(_RATE * _SECONDS) * (rate / _RATE)
        samples = np.interp(positions, np.arange(samples.size), samples).astype(
            np.float32
        )
    return samples


def transcribe(cancel: threading.Event) -> str:
    """Return dictation only. The caller owns cancellation and any subsequent use."""
    _check(cancel)
    folder, device = _settings()
    error = "OpenUltron의 음성 입력 패키지를 확인하세요."
    try:
        import numpy as np
        import sounddevice as sd

        _check(cancel)
        error = "마이크 번호와 녹음 권한을 확인하고 다시 말씀해 주세요."
        samples = _record(sd, np, device, cancel)
        _check(cancel)
        error = "로컬 한국어 음성 모델을 불러올 수 없습니다. 모델 폴더를 확인하세요."
        from faster_whisper import WhisperModel

        model = WhisperModel(
            folder, device="cpu", compute_type="int8", local_files_only=True
        )
        _check(cancel)
        if not model.model.is_multilingual:
            raise ValueError
        error = "음성을 글로 변환하지 못했습니다. 다시 말씀해 주세요."
        segments, _ = model.transcribe(
            samples, language="ko", task="transcribe", vad_filter=True
        )
        parts = []
        for segment in segments:
            _check(cancel)
            parts.append(segment.text.strip())
        text = " ".join(filter(None, parts))
    except Exception:  # noqa: BLE001 - keep device and model diagnostics private
        _check(cancel)
        raise RuntimeError(error) from None
    _check(cancel)
    if not text:
        raise RuntimeError("음성이 감지되지 않았습니다. 다시 말씀해 주세요.")
    return text
