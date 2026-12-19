"""Local guide turn. No tool calls, clicks, approvals or conversation history."""

from dataclasses import dataclass

from . import dokkaebi
from .core import Target


@dataclass
class Guidance:
    text: str
    rows: list[Target]


STOP = (
    "취소 요청이거나 뜻이 불분명해 멈췄습니다.\n"
    "취소하려면 더 입력할 필요가 없습니다.\n"
    "다시 찾으려면 항목 이름 하나만 입력하세요."
)
UNKNOWN = (
    "이 창에서 대상을 하나로 좁히지 못했습니다.\n"
    "선택한 창과 항목 이름을 확인하세요.\n"
    "전체 목록은 입력을 지우고 ‘찾기’를 누르세요."
)
ERROR = (
    "화면이나 항목을 확인할 수 없어 멈췄습니다.\n"
    "창을 보이게 한 뒤 ‘찾기’로 다시 시도하세요.\n"
    "계속 안 되면 해당 창에서 직접 확인하세요."
)


def guide(query, snapshot, selector=None):
    if query and dokkaebi.blocked(query):
        return Guidance(STOP, [])
    targets = snapshot()
    rows = dokkaebi.resolve(query, targets, selector) if query else targets
    if not rows:
        return Guidance(UNKNOWN, [])
    if len(rows) > 1 or not query:
        reason = (
            f"후보가 {len(rows)}개라 하나를 고르지 않았습니다."
            if query
            else f"검색어가 없어 전체 목록을 표시합니다({len(rows)}개)."
        )
        return Guidance(
            f"{reason}\n"
            "목록에서 하나씩 선택하면 위치만 표시됩니다.\n"
            "구분하기 어려우면 Esc로 취소하세요.",
            rows,
        )
    return Guidance(
        "한 곳의 위치만 표시합니다. 실행하지 않았습니다.\n"
        "작업할 창과 항목이 맞는지 확인하세요.\n"
        "확실하지 않으면 Esc로 취소하세요.",
        rows,
    )
