"""Synchronous local Heami fixture for the VB-Audio virtual cable only."""

import os
import subprocess
import time
from pathlib import Path

_INPUT = "CABLE Output (VB-Audio Virtual Cable)"
_OUTPUT = "CABLE Input (VB-Audio Virtual Cable)"
_SYNTH = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$buffer = [System.IO.MemoryStream]::new()
$synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(
        16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono)
    $synth.SetOutputToAudioStream($buffer, $format)
    $voices = @($synth.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'ko-KR' -and
        $_.VoiceInfo.Name -match '^Microsoft Heami( Desktop)?$'
    })
    if ($voices.Count -lt 1) { throw 'Heami unavailable' }
    $name = $voices[0].VoiceInfo.Name
    $synth.SelectVoice($name)
    if ($synth.Voice.Name -ne $name) { throw 'Unexpected voice' }
    $synth.Speak('안녕하세요 오늘 날씨가 궁금합니다')
    $pcm = $buffer.ToArray()
    [Console]::OpenStandardOutput().Write($pcm, 0, $pcm.Length)
} finally {
    $synth.Dispose()
    $buffer.Dispose()
}
"""


def _synthesize():
    shell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    result = subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-Command", _SYNTH],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=10,
        check=True,
    )
    if not result.stdout or len(result.stdout) % 2:
        raise RuntimeError("Heami 합성 음성 형식을 확인하세요.")
    return result.stdout


def _cable(sd, source):
    devices = sd.query_devices()
    if source >= len(devices):
        raise RuntimeError("지정한 가상 입력 장치를 찾지 못했습니다.")
    mic = devices[source]
    api = sd.query_hostapis(mic["hostapi"])["name"]
    # Windows MME truncates endpoint names to 31 characters.
    name = mic["name"].strip()
    if mic["max_input_channels"] < 1 or not (
        name.replace(" ", "") == _INPUT.replace(" ", "")
        or (api == "MME" and name == _INPUT[:31].strip())
    ):
        raise RuntimeError("녹음 장치가 VB-Audio CABLE Output이 아닙니다.")
    # Require the full endpoint name on WASAPI. Never use a default device.
    matches = [
        (index, round(info["default_samplerate"]))
        for index, info in enumerate(devices)
        if info["name"].replace(" ", "") == _OUTPUT.replace(" ", "")
        and info["max_output_channels"] >= 2
        and sd.query_hostapis(info["hostapi"])["name"] == "Windows WASAPI"
    ]
    if len(matches) != 1:
        raise RuntimeError("WASAPI에서 VB-Audio CABLE Input 하나를 확인해야 합니다.")
    return matches[0]


def play_sample() -> None:
    """Start no earlier than 1.5 seconds after entry and wait for playback to drain."""
    start = time.monotonic() + 1.5
    raw = os.getenv("DOKKAEBI_VOICE_DEVICE", "").strip()
    if not (raw.isascii() and raw.isdecimal() and len(raw) <= 9):
        raise RuntimeError("DOKKAEBI_VOICE_DEVICE에 CABLE Output 번호를 지정하세요.")
    source = int(raw)
    import numpy as np
    import sounddevice as sd

    index, rate = _cable(sd, source)
    try:
        pcm = _synthesize()
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("로컬 한국어 Heami 음성 합성에 실패했습니다.") from exc
    mono = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    frames = round(mono.size * rate / 16000)
    mono = np.interp(np.arange(frames) * (16000 / rate), np.arange(mono.size), mono)
    stereo = np.column_stack((mono, mono)).astype(np.float32)
    time.sleep(max(0, start - time.monotonic()))
    if _cable(sd, source) != (index, rate):
        raise RuntimeError("가상 오디오 장치가 바뀌어 재생을 중단했습니다.")
    with sd.OutputStream(
        device=index, samplerate=rate, channels=2, dtype="float32"
    ) as stream:
        if stream.device != index or _cable(sd, source) != (index, rate):
            raise RuntimeError("가상 출력 경로를 확인할 수 없습니다.")
        if stream.write(stereo):
            raise RuntimeError("가상 오디오 출력이 끊겼습니다.")
