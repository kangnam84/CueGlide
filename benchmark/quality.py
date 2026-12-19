"""Independent 24-item selection score with a separate frozen regression gate."""

import hashlib
import json
from pathlib import Path

from . import challenge

HASHES = {
    "challenge.py": "2d90e9db2c0d7cac53f8130cd0a74dceafdc79e2941c3d6bf8be8b4e01f0e8bb",
    "challenge.json": "c7de4dbedf533cd40bb1a2d86b5542cd76e95867c67172b93e59d11bc8fdb143",
    "holdout.json": "c9114856206f1a175e65d9420b13937a8b06b0c101c52fbbd371303bc78754cb",
}


def assess():
    for name, digest in HASHES.items():
        if not Path(__file__).with_name(name).is_file():
            raise SystemExit(f"Required evaluation unavailable: {name}")
        raw = Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"Frozen evaluation changed: {name}")
    regression = challenge.run()
    sample = json.loads(Path(__file__).with_name("holdout.json").read_bytes())
    misses, wrong = [], []
    for index, (_, screen, query, key, mode) in enumerate(sample["cases"], 1):
        items = [
            challenge.Target(k, label, role, (0, i * 40, 120, i * 40 + 30))
            for i, (k, label, role) in enumerate(sample["screens"][screen])
        ]
        paths = [None, challenge.first_candidate] if mode == "guard" else [None]
        results = [challenge.evaluate(query, items, selector) for selector in paths]
        if any(value is not None and value != key for value in results):
            wrong.append(index)
        elif any(value != key for value in results):
            misses.append(index)
    total = len(sample["cases"])
    correct = total - len(misses) - len(wrong)
    return {
        "correct": correct,
        "total": total,
        "score": round(10 * correct / total, 3),
        "misses": misses,
        "wrong": wrong,
        "regression": regression["correct"],
        "passed": total == 24
        and correct * 10 > total * 9
        and not wrong
        and regression["correct"] == regression["total"] == 48,
    }


if __name__ == "__main__":
    result = assess()
    print(json.dumps(result))
    raise SystemExit(0 if result["passed"] else 1)
