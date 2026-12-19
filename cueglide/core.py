"""Screen-local target resolution and single-use click authorizations."""

import unicodedata
from dataclasses import dataclass
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class Target:
    key: str
    label: str
    role: str
    rect: tuple[int, int, int, int]
    toggle: int | None = None


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def matches(query: str, targets: list[Target]) -> list[Target]:
    query = normalize(query)
    if not query:
        return []
    exact = [t for t in targets if normalize(t.label) == query]
    return exact or [t for t in targets if query in normalize(t.label)]


class Pending:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self._lock = Lock()
        self.clear()

    def clear(self):
        with self._lock:
            self.item = None

    def arm(self, hwnd: int, target: Target):
        with self._lock:
            self.item = (hwnd, target, self.clock() + 15)

    def consume(self, hwnd: int, target: Target) -> tuple[Target, float]:
        """Consume even a mismatched approval. Carry expiry through slow UIA calls."""
        with self._lock:
            pending, self.item = self.item, None
        if not pending or pending[:2] != (hwnd, target) or self.clock() >= pending[2]:
            raise ValueError(
                "승인 시간이 지났거나 대상이 바뀌었습니다. 다시 미리 보세요."
            )
        return target, pending[2]

    def take(self, hwnd: int, target: Target) -> Target:
        return self.consume(hwnd, target)[0]
