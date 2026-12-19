"""Local guide turn. No tool calls, clicks, approvals or conversation history."""

from dataclasses import dataclass

from . import dokkaebi
from .core import Target


@dataclass
class Guidance:
    text: str
    rows: list[Target]


STOP = "취소·부정 또는 불완전한 요청일 수 있어 멈췄습니다. 위치를 보려면 버튼 이름 하나만 입력하세요."
UNKNOWN = "대상을 하나로 좁히지 못했습니다. 창을 확인하거나 입력을 지우고 찾기를 눌러 목록에서 골라 주세요."
ERROR = "화면을 읽거나 후보를 확인할 수 없어 중단했습니다. 창을 보이게 두고 모델 없이 찾기를 시도하세요."


def guide(query, snapshot, selector=None):
    if query and dokkaebi.blocked(query):
        return Guidance(STOP, [])
    targets = snapshot()
    rows = dokkaebi.resolve(query, targets, selector) if query else targets
    if not rows:
        return Guidance(UNKNOWN, [])
    if len(rows) > 1 or not query:
        return Guidance(
            f"후보 {len(rows)}개입니다. 목록에서 하나씩 선택해 위치를 확인하세요.", rows
        )
    return Guidance(
        "후보 한 곳을 표시합니다. 위치를 확인한 뒤 필요하면 실행 준비를 누르세요.", rows
    )
