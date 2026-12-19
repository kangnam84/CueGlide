"""Dedicated OpenUltron process. Keep the original installation untouched."""

from contextvars import ContextVar
from dataclasses import dataclass
from uuid import uuid4

from .guidance import ERROR, STOP, Guidance, guide


@dataclass
class Turn:
    conversation: str
    query: str
    snapshot: object
    selector: object
    result: Guidance | None = None


def install(brain):
    """Bind only in the dedicated launcher, before any HUD or server starts."""
    current = ContextVar("guide_turn", default=None)

    def events(conv, messages):
        turn = current.get()
        if (
            turn is None
            or turn.conversation != conv
            or turn.result is not None
            or messages != [{"role": "user", "content": turn.query}]
        ):
            yield STOP
            return
        turn.result = Guidance(ERROR, [])
        yield {"type": "tool", "name": "guide", "phase": "start"}
        try:
            turn.result = guide(turn.query, turn.snapshot, turn.selector)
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
    brain.reply_events = events
    # Verify that this version actually dispatches through our handler before
    # accepting user text. Never start the panel with an incompatible router.
    if brain.reply(uuid4().hex, [{"role": "user", "content": ""}]) != (STOP, False):
        raise RuntimeError(
            "OpenUltron 응답 경로가 달라 안내 모드를 시작할 수 없습니다."
        )

    def ask(query, snapshot, selector=None):
        turn = Turn(uuid4().hex, query, snapshot, selector)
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

    return ask


def main():
    from . import windows

    windows.enable_dpi()
    from ultron.server import ultron_brain

    from .__main__ import main as panel

    panel(install(ultron_brain))


if __name__ == "__main__":
    main()
