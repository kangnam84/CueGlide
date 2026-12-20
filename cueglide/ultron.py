"""Dedicated OpenUltron process. Keep the original installation untouched."""

from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import get_ident
from uuid import uuid4

from .core import Target
from .guidance import ERROR, STOP, Guidance, guide


@dataclass
class Turn:
    conversation: str
    query: str
    snapshot: object
    selector: object
    operation: object = None
    thread_id: int = field(default_factory=get_ident, init=False)
    result: Guidance | None = None


def install(brain):
    """Bind only in the dedicated launcher, before any HUD or server starts."""
    current = ContextVar("guide_turn", default=None)

    def events(conv, messages):
        turn = current.get()
        if (
            turn is None
            or turn.thread_id != get_ident()
            or turn.conversation != conv
            or turn.result is not None
            or messages != [{"role": "user", "content": turn.query}]
        ):
            yield STOP
            return
        turn.result = Guidance(ERROR, [])
        yield {"type": "tool", "name": "guide", "phase": "start"}
        try:
            turn.result = (
                turn.operation()
                if turn.operation is not None
                else guide(turn.query, turn.snapshot, turn.selector)
            )
        except Exception:  # noqa: BLE001 - isolate third-party UIA and network providers
            # Never expose UIA data, endpoint errors or exception text to the HUD.
            turn.result = Guidance(ERROR, [])
        yield {"type": "tool", "name": "guide", "phase": "end"}
        yield turn.result.text

    if not all(
        callable(getattr(brain, name, None))
        for name in ("reply_events", "reply_stream", "reply")
    ):
        raise RuntimeError("호환되는 OpenUltron 응답 API가 필요합니다.")

    def ask(query, snapshot, selector=None, *, operation=None):
        if brain.reply_events is not events:
            return Guidance(ERROR, [])
        turn = Turn(uuid4().hex, query, snapshot, selector, operation)
        token = current.set(turn)
        try:
            text, pending = brain.reply(
                turn.conversation, [{"role": "user", "content": query}]
            )
            if pending or turn.result is None or text != turn.result.text:
                return Guidance(ERROR, [])
            return Guidance(text, turn.result.rows)
        finally:
            current.reset(token)

    def route(query, operation):
        return ask(query, None, operation=operation)

    ask.route = route
    original = brain.reply_events
    verified = False
    brain.reply_events = events
    try:
        if brain.reply(uuid4().hex, [{"role": "user", "content": ""}]) != (STOP, False):
            raise ValueError
        # STOP alone also succeeds when a host loses the turn or rewrites messages.
        probe = Target("probe", "연습", "Button", (0, 0, 10, 10))
        answer = ask("연습 버튼 어디에 있나요?", lambda: [probe])
        verified = answer.rows == [probe]
    except Exception:  # noqa: BLE001 - reject incompatible third-party hosts
        # Host exceptions may contain private data.
        verified = False
    finally:
        if not verified:
            brain.reply_events = original
    if not verified:
        raise RuntimeError(
            "OpenUltron 응답 경로 검사에 실패했습니다. "
            "같은 스레드에서 원래 질문만 전달하는지 확인하세요."
        )
    return ask


def main():
    from . import windows

    windows.enable_dpi()
    from ultron.server import ultron_brain

    from .__main__ import main as panel

    panel(install(ultron_brain))


if __name__ == "__main__":
    main()
