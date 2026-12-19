"""Screen-local target resolution and single-use click authorizations."""

import unicodedata
from dataclasses import dataclass
from time import monotonic


@dataclass(frozen=True)
class Target:
    key: str
    label: str
    role: str
    rect: tuple[int, int, int, int]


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
        self.clear()

    def clear(self):
        self.item = None

    def arm(self, hwnd: int, target: Target):
        self.item = (hwnd, target, self.clock() + 15)

    def take(self, hwnd: int, target: Target):
        pending = self.item
        self.clear()
        if not pending or pending[:2] != (hwnd, target) or self.clock() >= pending[2]:
            raise ValueError("Preview again / 다시 미리 보세요")
        return target
