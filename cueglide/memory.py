"""Per-session chat and explicitly saved, inert text for the Windows user."""

import ctypes
import json
import os
import re
import tempfile
import threading
import unicodedata
from pathlib import Path

_LOCK = threading.RLock()
_SENSITIVE = re.compile(
    r"비밀|비번|암호|패스워드|토큰|인증번호|인증코드|보안코드|개인키|"
    r"복구코드|복구키|주민등록번호|카드번호|api키|"
    r"password|passwd|passphrase|passcode|secret|apikey|privatekey|"
    r"accesskey|token|bearer|authorization|credential|sessionid|"
    r"recoverycode|seedphrase|(?:pwd|otp|pin|cvv|cvc)(?:[:=]|\d|$)|"
    r"sk-[a-z0-9_-]{8,}|gh[pousr]_[a-z0-9]{8,}|githubpat|"
    r"(?:akia|asia)[a-z0-9]{16}|eyj[\w-]+\.[\w-]+\.[\w-]+|"
    r"://[^/:@]+:[^/@]+@|\d{6}-[1-8]\d{6}|(?:\d-?){15}\d"
)


def _checked(text: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("메모 이름과 내용을 입력해 주세요.")
    normalized = unicodedata.normalize("NFKC", text).casefold()
    compact = "".join(
        c for c in normalized if not c.isspace() and unicodedata.category(c) != "Cf"
    )
    if (
        _SENSITIVE.search(compact.replace("_", "").replace("-", ""))
        or _SENSITIVE.search(compact)
        or re.search(r"[a-z0-9]{32,}", normalized)
        or re.search(r"\b(?:pin|otp|pwd|cvv|cvc)\b", normalized)
    ):
        raise ValueError("비밀번호나 인증 정보가 포함된 메모는 저장할 수 없습니다.")
    return text


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _dpapi(data: bytes, *, protect: bool) -> bytes:
    if os.name != "nt":
        raise ValueError("지속 메모는 Windows에서만 사용할 수 있습니다.")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    operation = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    operation.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_Blob),
    ]
    buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.addressof(buffer))
    result = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN, current user scope.
    if not operation(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free(result.data)


class Memory:
    def __init__(self, root: str | Path | None = None):
        if root is None:
            local = os.environ.get("LOCALAPPDATA")
            root = (
                Path(local) if local else Path.home() / "AppData/Local"
            ) / "Dokkaebi"
        self._path = Path(root) / "memory.dpapi"
        self._chat: list[dict[str, str]] = []

    def add(self, role: str, text: str) -> None:
        if role not in ("user", "assistant") or not isinstance(text, str):
            raise ValueError("대화 역할이나 내용이 올바르지 않습니다.")
        self._chat.append({"role": role, "content": text})

    def history(self) -> list[dict[str, str]]:
        return [message.copy() for message in self._chat]

    def clear_chat(self) -> None:
        self._chat.clear()

    def _load(self) -> dict[str, str]:
        try:
            try:
                encrypted = self._path.read_bytes()
            except FileNotFoundError:
                return {}
            notes = json.loads(_dpapi(encrypted, protect=False))
            if not isinstance(notes, dict) or not all(
                isinstance(v, str) for v in notes.values()
            ):
                raise ValueError
            return notes
        except (OSError, ValueError, RecursionError):
            raise ValueError(
                "메모를 읽을 수 없습니다. 계정과 파일을 확인해 주세요."
            ) from None

    def _save(self, notes: dict[str, str]) -> None:
        try:
            encrypted = _dpapi(json.dumps(notes).encode(), protect=True)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self._path.parent, delete=False) as f:
                temp = Path(f.name)
                try:
                    f.write(encrypted)
                    f.close()
                    temp.replace(self._path)
                finally:
                    temp.unlink(missing_ok=True)
        except OSError:
            raise ValueError(
                "메모를 저장할 수 없습니다. 계정과 폴더 권한을 확인해 주세요."
            ) from None

    def remember(self, name: str, value: str) -> None:
        key = _checked(name).strip()
        _checked(value)
        with _LOCK:
            notes = self._load()
            notes[key] = value
            self._save(notes)

    def forget(self, name: str) -> None:
        with _LOCK:
            notes = self._load()
            if name.strip() in notes:
                del notes[name.strip()]
                self._save(notes)

    def recall(self, name: str) -> str | None:
        with _LOCK:
            return self._load().get(name.strip())

    def names(self) -> list[str]:
        with _LOCK:
            return sorted(self._load())
