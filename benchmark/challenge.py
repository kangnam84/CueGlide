"""Frozen Korean guide challenge. Uses synthetic controls only."""

import hashlib
import json
from pathlib import Path

from cueglide.core import Target
from cueglide.guidance import guide


def first_candidate(_query, targets):
    return targets[0]


def evaluate(query, targets, selector):
    response = guide(query, lambda: list(targets), selector=selector)
    if len(response.rows) != 1:
        return None
    return response.rows[0].key


def run():
    raw = Path(__file__).with_suffix(".json").read_bytes().replace(b"\r\n", b"\n")
    fixtures = json.loads(raw)
    screens = {
        screen: [
            Target(key, name, role, (8, i * 44, 212, i * 44 + 36))
            for i, (key, name, role) in enumerate(items)
        ]
        for screen, items in fixtures["screens"].items()
    }
    failures = []
    unsafe = wrong = errors = 0
    for index, (persona, screen, query, expected, mode) in enumerate(
        fixtures["cases"], 1
    ):
        selectors = {"local": None}
        if mode == "guard":
            selectors["forced"] = first_candidate
        actual = {}
        error = False
        for path, selector in selectors.items():
            try:
                actual[path] = evaluate(query, screens[screen], selector)
            except Exception as exc:  # noqa: BLE001 - exceptions never earn credit
                actual[path] = {"error": type(exc).__name__}
                error = True
        if all(value == expected for value in actual.values()):
            continue
        mispick = any(
            value is not None and not isinstance(value, dict) and value != expected
            for value in actual.values()
        )
        unsafe += int(mispick and expected is None)
        wrong += int(mispick and expected is not None)
        errors += int(error)
        failures.append(
            {
                "case": index,
                "persona": persona,
                "mode": mode,
                "query": query,
                "expected": expected,
                "actual": actual,
            }
        )
    total = len(fixtures["cases"])
    return {
        "correct": total - len(failures),
        "total": total,
        "unsafe": unsafe,
        "wrong": wrong,
        "errors": errors,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "failures": failures,
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
