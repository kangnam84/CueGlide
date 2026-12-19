"""Replay pinned Windows input methods with synthetic controls and a recording OS."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.request import Request, urlopen


MCP = (
    "CursorTouch/Windows-MCP",
    "b4733e65edf49b401cb3dd507e6a8ef1daa4284d",
    "src/windows_mcp/desktop/service.py",
    "512ae5f5dffba9539bcd51e2a0676e5c4b3788d5d0af205a151d5bcadb825bbf",
)
UFO = (
    "microsoft/UFO",
    "eae3c0a8d168c47cb10df0652e293e092eda1078",
    "ufo/automator/ui_control/controller.py",
    "6d9cefcc743a23044d1d4b1aa50ef1247e6734a5fbd5cbf51134ba2599fd5db9",
)

# Coordinates below are relative to a fictional 1024 x 768 application window.
CONTROLS = [
    ("주소창 및 검색창", 140, 40, 912, 76),
    ("이전 페이지", 10, 40, 40, 72),
    ("새로고침", 80, 40, 112, 72),
    ("Download PDF", 730, 316, 861, 357),
    ("다음 페이지", 895, 690, 999, 725),
    ("도움말", 970, 94, 1000, 114),
]
CASES = [
    ("주소 입력하는 곳을 가리켜 줘", 0),
    ("Show me the back button", 1),
    ("페이지 다시 불러오기", 2),
    ("PDF 받는 곳", 3),
    ("Next page", 4),
    ("Where do I get help?", 5),
]


def source(pin, directory):
    repo, revision, path, digest = pin
    if directory:
        text = (directory / path).read_text(encoding="utf-8")
    else:
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/{path}"
        with urlopen(url, timeout=30) as response:
            text = response.read().decode("utf-8").replace("\r\n", "\n")
    if hashlib.sha256(text.encode()).hexdigest() != digest:
        raise ValueError(f"Unexpected source for {repo}. Check the pinned commit.")
    return ast.parse(text)


def methods(tree, cls, names, **bindings):
    """Compile only the named methods. No module setup, decorators or OS bindings."""
    parent = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == cls)
    body = [
        f for f in parent.body if isinstance(f, ast.FunctionDef) and f.name in names
    ]
    if len(body) != len(names) or any(f.decorator_list for f in body):
        raise ValueError(f"Unexpected methods on {cls}")
    scope = dict(
        bindings,
        __builtins__=dict(
            float=float,
            int=int,
            isinstance=isinstance,
            list=list,
            range=range,
            len=len,
            IndexError=IndexError,
        ),
    )
    exec(compile(ast.Module(body=body, type_ignores=[]), cls, "exec"), scope)
    return type(cls, (), {name: scope[name] for name in names})


def recorder():
    events = []

    def move(x, y, **kwargs):
        events.append(("point", x, y))

    def click(x, y, **kwargs):
        events.append(("click", x, y))

    return events, NS(moveTo=move, SetCursorPos=move, click=click, Click=click)


def adapters(mcp, ufo):
    events, sink = recorder()
    owner = NS(checkpoint_current=lambda: None, record_step_current=lambda: None)
    desktop = methods(
        mcp,
        "Desktop",
        ["click", "get_coordinates_from_label"],
        get_controller=lambda: owner,
        uia=sink,
        control_overlay=NS(ripple=lambda *_: None),
    )()
    desktop._validate_screen_point = lambda *_: None
    desktop._modal_dialog_warning = lambda *_: ""
    receiver = methods(
        ufo,
        "ControlReceiver",
        [
            "transfrom_absolute_point_to_fractional",
            "transform_point",
            "mouse_move",
            "click_on_coordinates",
        ],
        pyautogui=sink,
    )()
    move = methods(ufo, "MouseMoveCommand", ["execute"])()
    move.receiver = receiver

    def run(engine, origin, chosen, action):
        events.clear()
        x, y = origin
        centers = [
            NS(center=NS(x=x + (left + right) // 2, y=y + (t + b) // 2))
            for _, left, t, right, b in CONTROLS
        ]
        if engine == "Windows-MCP":
            tree = NS(interactive_nodes=centers, scrollable_nodes=[])
            desktop.desktop_state = NS(tree_state=tree)
            desktop.click(
                desktop.get_coordinates_from_label(chosen),
                clicks=int(action == "click"),
            )
        else:
            rect = NS(left=x, top=y, width=lambda: 1024, height=lambda: 768)
            receiver.application = NS(rectangle=lambda: rect, set_focus=lambda: None)
            px, py = centers[chosen].center.x - x, centers[chosen].center.y - y
            if action == "point":
                move.params = {"x": px, "y": py}
                move.execute()
            else:
                receiver.click_on_coordinates({"x": px / 1024, "y": py / 768})
        if len(events) != 1:
            raise ValueError(f"Expected one event, got {events}")
        return events[0]

    return run


def select(query):
    """Optional shared selector. Only the synthetic labels and query leave this script."""
    labels = [f"{i}. {c[0]}" for i, c in enumerate(CONTROLS)]
    messages = [
        {"role": "system", "content": "Return only the matching control number."},
        {"role": "user", "content": "\n".join([*labels, query])},
    ]
    data = dict(
        model=os.environ["BENCH_MODEL"],
        messages=messages,
        temperature=0,
        max_tokens=256,
    )
    headers = {"Content-Type": "application/json"}
    if key := os.getenv("BENCH_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    url = os.environ["BENCH_BASE_URL"].rstrip("/") + "/chat/completions"
    with urlopen(Request(url, json.dumps(data).encode(), headers), timeout=45) as resp:
        answer = json.load(resp)["choices"][0]["message"]["content"] or ""
    return next((i for i in range(len(CONTROLS)) if answer.strip() == str(i)), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcp", type=Path, help="Local Windows-MCP checkout")
    parser.add_argument("--ufo", type=Path, help="Local UFO checkout")
    parser.add_argument(
        "--model", action="store_true", help="Use BENCH_* endpoint for target selection"
    )
    args = parser.parse_args()
    run = adapters(source(MCP, args.mcp), source(UFO, args.ufo))
    choices = [select(q) if args.model else target for q, target in CASES]
    print("Selected IDs:", choices)
    print(
        "Selection:", sum(i == t for i, (_, t) in zip(choices, CASES)), "/", len(CASES)
    )
    for engine in ("Windows-MCP", "UFO"):
        for action in ("point", "click"):
            hits = total = 0
            for x, y in [(0, 0), (340, 120), (-1400, 60)]:
                for chosen, (_, target) in zip(choices, CASES):
                    total += 1
                    if chosen is None:
                        continue
                    kind, px, py = run(engine, (x, y), chosen, action)
                    _, left, t, right, b = CONTROLS[target]
                    hits += int(
                        kind == action and left <= px - x < right and t <= py - y < b
                    )
            print(engine, action, hits, "/", total)


if __name__ == "__main__":
    main()
