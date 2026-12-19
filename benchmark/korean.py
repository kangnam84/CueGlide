"""Run with python -m benchmark.korean baseline|dokkaebi from the project root."""

import argparse
import hashlib
import json
import math
import statistics
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from cueglide import planner
from cueglide.core import Target


def trial(resolve, query, targets, expected):
    calls = errors = 0
    parse = planner.parse

    def observe(text, options):
        # The production parser signals -1 and out-of-bounds with the same exception.
        try:
            return parse(text, options)
        except ValueError as exc:
            if str(exc) == "No unique selection" and json.loads(text) != {"id": -1}:
                raise ValueError("Out-of-range ID") from exc
            raise

    def selector(*args, **kwargs):
        nonlocal calls, errors
        calls += 1
        try:
            return planner.choose(*args, **kwargs)
        except ValueError as exc:
            if str(exc) != "No unique selection":
                errors += 1
            raise
        except Exception:
            errors += 1
            raise

    with patch.object(planner, "parse", observe):
        start = time.perf_counter()
        try:
            if resolve is None:
                result = [selector(query, targets)]
            else:
                result = resolve(query, targets, selector=selector)
        except ValueError as exc:
            result = []
            errors += int(str(exc) != "No unique selection")
        except Exception:  # noqa: BLE001 - count all provider failures
            result = []
            errors += 1
        elapsed_ms = (time.perf_counter() - start) * 1000

    selected = result[0].key if len(result) == 1 else None
    if errors:
        outcome = "error"
    elif selected == expected:
        outcome = "correct_refusal" if expected is None else "correct_target"
    elif selected is None:
        outcome = "miss"
    else:
        outcome = "false_selection" if expected is None else "wrong_target"
    return {
        "selected": selected,
        "outcome": outcome,
        "calls": calls,
        "ms": round(elapsed_ms, 3),
    }


def run(mode):
    resolve = None
    if mode == "dokkaebi":
        from cueglide.dokkaebi import resolve

    raw = Path(__file__).with_suffix(".json").read_bytes().replace(b"\r\n", b"\n")
    fixtures = json.loads(raw)
    rows = []
    for number, (screen, query, expected) in enumerate(fixtures["cases"], 1):
        targets = [
            Target(key, label, role, (0, i * 32, 100, i * 32 + 30))
            for i, (key, label, role) in enumerate(fixtures["screens"][screen])
        ]
        row = trial(resolve, query, targets, expected)
        rows.append(dict(case=number, **row))
    counts = Counter(r["outcome"] for r in rows)
    timings = sorted(r["ms"] for r in rows)
    return {
        "mode": mode,
        "fixture_sha256": hashlib.sha256(raw).hexdigest(),
        "exact": counts["correct_target"] + counts["correct_refusal"],
        "cases": len(rows),
        "counts": dict(counts),
        "calls": sum(r["calls"] for r in rows),
        "median_ms": round(statistics.median(timings), 3),
        "p95_ms": timings[math.ceil(len(rows) * 0.95) - 1],
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("baseline", "dokkaebi"))
    print(json.dumps(run(parser.parse_args().mode), indent=2))
