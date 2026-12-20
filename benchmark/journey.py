"""Exercise OpenUltron with a real, explicitly configured model and synthetic text."""

import json
import time
from pathlib import Path

from cueglide import conversation, planner, tasks
from cueglide.guidance import Guidance
from cueglide.memory import Memory
from cueglide.ultron import install

from .harness import revision


def exercise(ask, server):
    session = Memory()

    def send(text, *, suggest=False):
        def operation():
            return Guidance(
                conversation.reply(server, session.history(), text, suggest=suggest), []
            )

        answer = ask.route(text, operation)
        if answer.rows:
            raise ValueError("Unexpected action")
        session.add("user", text)
        session.add("assistant", answer.text)
        return answer.text

    send("이번 대화에서 기억할 색은 민트색이야. 짧게 답해 줘.")
    recalled = send("무슨 색이었지? 색 이름만 대답해.")
    session.clear_chat()
    request = "모양 켜고 알림 켜 줘"
    draft = send(request, suggest=True)
    return {
        "context": "민트" in recalled,
        "plan": tasks.parse(draft) == tasks.parse(request),
    }


def main():
    from ultron.server import ultron_brain

    record = {**revision(), "passed": False}
    try:
        result = exercise(install(ultron_brain), planner.endpoint())
        record.update(result, passed=all(result.values()))
    except (RuntimeError, ValueError, KeyError, OSError):
        record["error"] = "Failed host or model response"
    folder = Path(".lab/receipts")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"journey-{time.time_ns()}.json"
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(path, record)
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
