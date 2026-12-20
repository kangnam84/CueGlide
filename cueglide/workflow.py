"""Snapshot-only workflow. The caller owns window binding, approval and input."""

import re
from threading import Lock

from .core import Target
from .dokkaebi import compact, resolve
from .tasks import _RISK, Step

_EXTRA_RISK = re.compile(r"비번|암호|확정|endmeeting|password|subscribe|erase|format")


def _unsafe(label: str) -> bool:
    name = compact(label)
    return bool(_RISK.search(name) or _EXTRA_RISK.search(name))


_ROLES = {
    "Button",
    "CheckBox",
    "RadioButton",
    "TabItem",
    "MenuItem",
    "ListItem",
    "TreeItem",
    "Hyperlink",
}


def _same_control(before: Target, rows: list[Target]) -> Target | None:
    hits = [row for row in rows if row.key == before.key]
    if len(hits) == 1 and (hits[0].label, hits[0].role) == (before.label, before.role):
        return hits[0]
    return None


class Workflow:
    """One preview per attempt. After begin, only observation can release it."""

    def __init__(self, steps: list[Step]):
        self.steps = list(steps)
        self.index = 0
        self._lock = Lock()
        self._preview: Target | None = None
        self._pending: Target | None = None
        self._watch = ""
        self.message = "작업이 없습니다." if self.done else "현재 단계를 미리 보세요."

    @property
    def done(self) -> bool:
        return self.index >= len(self.steps)

    @property
    def current(self) -> Step | None:
        return None if self.done else self.steps[self.index]

    def _advance(self, reason: str) -> None:
        self.index += 1
        self._pending = None
        self._watch = ""
        self.message = reason + (
            " 작업을 마쳤습니다." if self.done else " 다음 단계를 미리 보세요."
        )

    def prepare(self, rows: list[Target]) -> Target | None:
        with self._lock:
            self._preview = None
            step = self.current
            if self._pending is not None or step is None:
                return None
            self._watch = ""
            hits = resolve(step.query, rows)
            if len(hits) != 1:
                self.message = (
                    "대상을 하나로 정할 수 없습니다. 창과 항목 이름을 확인하세요."
                )
                return None
            target = hits[0]
            if (
                _unsafe(step.query)
                or _unsafe(target.label)
                or target.role not in _ROLES
                or not target.key
                or _same_control(target, rows) is None
            ):
                self.message = "안전한 대상인지 확인할 수 없습니다. 직접 확인하세요."
                return None
            if step.state is not None:
                if (
                    step.state not in (0, 1)
                    or target.role != "CheckBox"
                    or target.toggle not in (0, 1)
                ):
                    self.message = "체크 상태를 읽을 수 없습니다. 직접 확인하세요."
                    return None
                if target.toggle == step.state:
                    if step.expect and len(resolve(step.expect, rows)) != 1:
                        self.message = (
                            "이미 원하는 상태입니다. 기대 항목을 직접 확인하세요."
                        )
                    else:
                        self._advance("이미 원하는 상태여서 클릭을 생략했습니다.")
                    return None

            # A label present before the click cannot prove that it worked.
            watch = step.expect
            if not watch and step.state is None and self.index + 1 < len(self.steps):
                watch = self.steps[self.index + 1].query
            if watch and not resolve(watch, rows):
                self._watch = watch
            if step.expect and not self._watch:
                self.message = "기대 항목이 이미 보입니다. 진행 상태를 직접 확인하세요."
                return None
            self._preview = target
            if not self._watch and (
                target.role != "CheckBox" or target.toggle not in (0, 1)
            ):
                self.message = (
                    f"‘{target.label}’ 클릭 결과를 자동으로 확인할 수 없습니다. "
                    "실행하면 미확인 상태로 남습니다. 승인 전에 취소하고 "
                    "‘=> 결과 항목’을 지정하거나 직접 진행하세요."
                )
            else:
                self.message = (
                    f"‘{target.label}’ 위치와 창을 확인한 뒤 한 번만 승인하세요."
                )
            return target

    def begin(self, target: Target) -> None:
        """Call immediately before input. A rejected attempt needs a fresh preview."""
        with self._lock:
            preview, self._preview = self._preview, None
            if preview is None or preview != target or self._pending is not None:
                raise ValueError(
                    "승인 대상이 바뀌었거나 이미 사용되었습니다. 진행 상태를 확인하세요."
                )
            self._pending = preview
            self.message = (
                "결과 미확인 상태입니다. 다시 클릭하지 말고 화면을 재확인하세요."
            )

    def observe(self, rows: list[Target]) -> bool:
        """Return True only on the poll that verifies and advances one step."""
        with self._lock:
            before = self._pending
            step = self.current
            if before is None or step is None:
                return False
            after = _same_control(before, rows)
            appeared = bool(self._watch) and len(resolve(self._watch, rows)) == 1
            if step.state is not None and (after is None or after.toggle != step.state):
                return False
            if step.expect and not appeared:
                return False
            changed = (
                before.role == "CheckBox"
                and before.toggle in (0, 1)
                and after is not None
                and after.toggle == 1 - before.toggle
            )
            if step.state is None and not (appeared or changed):
                return False
            self._advance("단계 결과를 확인했습니다.")
            return True
