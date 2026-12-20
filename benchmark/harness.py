"""Run offline checks by default. Opt into pointer movement and model calls separately."""

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
import unittest
from collections import Counter
from pathlib import Path

FIXTURE = Path(__file__).with_name("korean.json")
FIXTURE_SHA256 = "ccc1048b9e30b5e44ed8d09a7c51d11e320d9952f30eadde922926b92a6f4847"


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.executed = set()
        self.passed_ids = set()

    def startTest(self, test):
        super().startTest(test)
        self.executed.add(test.id())

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed_ids.add(test.id())

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.executed.discard(test.id())


def test_report(result, args):
    required = {
        "test_guide.Responses.test_explanation_and_next_step",
        "test_guide.Responses.test_no_fallback_or_stale_approval",
    }
    if args.live:
        required.add("test_windows.WindowsIntegration.test_native_checkbox")
    if args.browsers:
        required.update(
            {
                "test_browser.BrowserIntegration.test_chrome",
                "test_browser.BrowserIntegration.test_edge",
            }
        )
    if args.ultron:
        required.update(
            "test_layout.WindowsLayout.test_" + name
            for name in ("app", "desk", "approval")
        )
        required.add("test_guide.OpenUltron.test_ultron_panel")
        required.add("test_memory.MemoryTests.test_explicit_round_trip_and_forget")
        required.add("test_workflow.WorkflowTests.test_demo")
        required.add("test_workflow_red.RedWorkflow.test_13_no_retry")
        required.add("test_workflow_red.RedWorkflow.test_14_late_result")
        required.add("test_workflow_red.RedWorkflow.test_19_next_requires_preview")
    missing = required - result.passed_ids
    return {
        "timestamp": int(time.time()),
        "tests": result.testsRun,
        "skipped": len(result.skipped),
        "failed": len(result.failures),
        "errors": len(result.errors),
        "expected_failures": len(result.expectedFailures),
        "unexpected_successes": len(result.unexpectedSuccesses),
        "required_not_passed": sorted(missing),
        "live": args.live,
        "browsers": args.browsers,
        "ultron": args.ultron,
        "model": args.model,
        "executed": sorted(result.executed),
        "passed": result.wasSuccessful()
        and not result.expectedFailures
        and not missing,
    }


def revision():
    def git(*args):
        return subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            capture_output=True,
            check=True,
            timeout=10,
        ).stdout.strip()

    try:
        head = git("rev-parse", "--verify", "HEAD").decode("ascii")
        dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
        return {"head": head, "dirty": dirty}
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return {"head": None, "dirty": None}


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def natural(value):
    return type(value) is int and value >= 0


def duration(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate_model(data, mode, fixture):
    if not isinstance(data, dict) or set(data) != {
        "mode",
        "fixture_sha256",
        "exact",
        "cases",
        "counts",
        "calls",
        "median_ms",
        "p95_ms",
        "rows",
    }:
        return False
    rows = data["rows"]
    counts = data["counts"]
    if not (
        data["mode"] == mode
        and data["fixture_sha256"] == FIXTURE_SHA256
        and isinstance(rows, list)
        and natural(data["cases"])
        and data["cases"] == len(rows) == 24
        and natural(data["exact"])
        and natural(data["calls"])
        and isinstance(counts, dict)
        and all(natural(n) for n in counts.values())
        and duration(data["median_ms"])
        and duration(data["p95_ms"])
    ):
        return False
    outcomes = Counter()
    for i, (row, (screen, _, expected)) in enumerate(
        zip(rows, fixture["cases"], strict=True), 1
    ):
        if not isinstance(row, dict) or set(row) != {
            "case",
            "selected",
            "outcome",
            "calls",
            "ms",
        }:
            return False
        selected = row["selected"]
        keys = {item[0] for item in fixture["screens"][screen]}
        if not (
            natural(row["case"])
            and row["case"] == i
            and natural(row["calls"])
            and duration(row["ms"])
            and (selected is None or selected in keys)
        ):
            return False
        if row["outcome"] == "error":
            outcome = "error"
        elif selected == expected:
            outcome = "correct_refusal" if expected is None else "correct_target"
        elif selected is None:
            outcome = "miss"
        else:
            outcome = "false_selection" if expected is None else "wrong_target"
        if row["outcome"] != outcome:
            return False
        outcomes[outcome] += 1
    return (
        counts == dict(outcomes)
        and data["exact"] == outcomes["correct_target"] + outcomes["correct_refusal"]
        and data["calls"] == sum(row["calls"] for row in rows)
    )


def run_model(mode, fixture):
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "benchmark.korean", mode],
            capture_output=True,
            check=False,
            timeout=600,
        )
        if proc.returncode:
            return {"error": "benchmark failed"}
        data = json.loads(proc.stdout, object_pairs_hook=unique_object)
        if validate_model(data, mode, fixture):
            return data
    except subprocess.TimeoutExpired:
        return {"error": "benchmark timeout"}
    except (OSError, subprocess.SubprocessError):
        return {"error": "benchmark unavailable"}
    except (ValueError, TypeError, OverflowError, RecursionError):
        pass
    return {"error": "invalid benchmark output"}


def evaluate_models(report):
    try:
        raw = FIXTURE.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        report["fixture_error"] = "fixture unavailable"
        return False
    report["fixture_sha256"] = hashlib.sha256(raw).hexdigest()
    if report["fixture_sha256"] != FIXTURE_SHA256:
        report["fixture_error"] = "fixture mismatch"
        return False
    fixture = json.loads(raw)
    for mode in ("baseline", "dokkaebi"):
        report[mode] = run_model(mode, fixture)
    return (
        "error" not in report["baseline"]
        and "error" not in report["dokkaebi"]
        and report["dokkaebi"]["exact"] == 24
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="move mouse on native practice window"
    )
    parser.add_argument(
        "--ultron",
        action="store_true",
        help="run OpenUltron panel and click practice checkbox",
    )
    parser.add_argument(
        "--browsers",
        action="store_true",
        help="click synthetic Chrome and Edge fixtures",
    )
    parser.add_argument(
        "--model",
        action="store_true",
        help="test configured endpoint with synthetic inputs",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    os.environ["CUEGLIDE_LIVE_TEST"] = "1" if args.live else "0"
    os.environ["CUEGLIDE_ULTRON_TEST"] = "1" if args.ultron else "0"
    os.environ["CUEGLIDE_BROWSER_TEST"] = "1" if args.browsers else "0"
    if args.ultron:
        os.environ["DOKKAEBI_LAYOUT_TEST"] = "1"
    provenance = revision()
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    report = test_report(result, args)
    report.update(provenance)
    if args.model:
        report["model_id_hash"] = hashlib.sha256(
            os.environ.get("CUEGLIDE_MODEL", "").encode()
        ).hexdigest()
        report["passed"] = evaluate_models(report) and report["passed"]
    passed = report["passed"]
    folder = Path(".lab/receipts")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"run-{time.time_ns()}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(out, "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
