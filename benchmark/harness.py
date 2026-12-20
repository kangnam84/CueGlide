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
import uuid
import tempfile
from collections import Counter
from pathlib import Path

FIXTURE = Path(__file__).with_name("korean.json")
FIXTURE_SHA256 = "ccc1048b9e30b5e44ed8d09a7c51d11e320d9952f30eadde922926b92a6f4847"


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def suite_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from suite_ids(item)
        else:
            yield item.id()


def save_unit_evidence(report, expected, prov, started, root):
    from . import evidence
    root = Path(root)
    passed = set(report.get('passed_ids', []))
    executed = set(report['executed'])
    cases = [dict(id=ident, status='pass' if ident in passed else 'fail' if ident in executed else 'skip',
                  failure_code=None if ident in passed else 'not_passed', trace=None, ms=None) for ident in expected]
    extra = {'expected_case_ids': list(expected), 'executed_case_ids': sorted(executed),
             'required_not_passed': report['required_not_passed'], 'seed': None, 'tier': 'offline',
             'scenario_hash': hashlib.sha256((root / 'benchmark/hud_live_scenarios.json').read_bytes()).hexdigest(),
             'fixture_hashes': {'benchmark/korean.json': hashlib.sha256((root / 'benchmark/korean.json').read_bytes()).hexdigest()},
             'runner_hash': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    receipt = evidence.build(kind='unit', run_id=uuid.uuid4().hex, cases=cases, prov=prov,
                             started=started, finished=time.time(), extra=extra)
    return evidence.atomic_write(receipt, root / '.lab/receipts')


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
        "hud_live": args.hud_live,
        "model": args.model,
        "executed": sorted(result.executed),
        "passed_ids": sorted(result.passed_ids),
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
    parser.add_argument("--hud-live", action="store_true", help="team lead only: serial HUD practice tests")
    parser.add_argument("--hud-ui", action="store_true", help="QA headless HUD checks")
    parser.add_argument("--tier", choices=['smoke','daily','full'], default='smoke')
    parser.add_argument("--models", default='qwen-l40s,claude-sonnet,codex-local')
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
    os.environ["CUEGLIDE_BROWSER_TEST"] = "1" if args.browsers else "0"
    from . import evidence
    started = time.time()
    shared_provenance = evidence.provenance(root)
    provenance = revision()
    suite = unittest.defaultTestLoader.discover("tests")
    expected = list(suite_ids(suite))
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    report = test_report(result, args)
    report.update(provenance)
    if args.model:
        report["model_id_hash"] = hashlib.sha256(
            os.environ.get("CUEGLIDE_MODEL", "").encode()
        ).hexdigest()
        report["passed"] = evaluate_models(report) and report["passed"]
    if args.hud_live:
        from .hud_live import run
        report["passed"] = run(tier=args.tier, models=args.models.split(','))["passed"] and report["passed"]
    if args.hud_ui:
        from .hud_ui import run as run_ui
        ui_report = run_ui()
        report["passed"] = ui_report.get("passed") is True and report["passed"]
    passed = report["passed"]
    folder = Path(".lab/receipts")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"run-{time.time_ns()}.json"
    report['evidence_ref'] = str(save_unit_evidence(report, expected, shared_provenance, started, root).relative_to(root)).replace('\\', '/')
    atomic_json(out, report)
    print(out, "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
