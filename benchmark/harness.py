"""Run offline checks by default. Opt into pointer movement and model calls separately."""

import argparse
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path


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
    suite = unittest.defaultTestLoader.discover("tests")

    def names(suite):
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                yield from names(test)
            else:
                yield test.id()

    discovered = set(names(suite))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.wasSuccessful() and result.testsRun > len(result.skipped)
    executed = discovered - {t.id() for t, _ in result.skipped}
    required = (["test_native_checkbox"] if args.live else []) + (
        ["test_chrome", "test_edge"] if args.browsers else []
    )
    required.extend(
        ["test_explanation_and_next_step", "test_no_fallback_or_stale_approval"]
    )
    if args.ultron:
        required.append("test_ultron_panel")
    passed = passed and all(
        any(test.endswith("." + name) for test in executed) for name in required
    )
    report = {
        "timestamp": int(time.time()),
        "tests": result.testsRun,
        "skipped": len(result.skipped),
        "failed": len(result.failures),
        "errors": len(result.errors),
        "live": args.live,
        "browsers": args.browsers,
        "ultron": args.ultron,
        "executed": sorted(executed),
    }
    if args.model:
        for mode in ("baseline", "dokkaebi"):
            proc = subprocess.run(
                [sys.executable, "-m", "benchmark.korean", mode],
                capture_output=True,
                check=False,
                text=True,
                timeout=600,
            )
            if proc.returncode:
                report[mode] = {"error": "benchmark failed"}
                passed = False
                continue
            report[mode] = json.loads(proc.stdout)
        candidate = report["dokkaebi"]
        baseline = report["baseline"]
        if "counts" in candidate and "counts" in baseline:
            counts = candidate["counts"]
            passed = (
                passed
                and candidate["fixture_sha256"] == baseline["fixture_sha256"]
                and candidate["exact"] == candidate["cases"] == 24
                and candidate["exact"] >= baseline["exact"]
                and not any(
                    counts.get(key)
                    for key in ("false_selection", "wrong_target", "error")
                )
            )
    report["passed"] = passed
    folder = Path(".lab/receipts")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"run-{time.time_ns()}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(out, "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
