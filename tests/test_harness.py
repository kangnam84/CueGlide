"""Offline receipt tests. Never launch a model, a desktop or a nested discovery."""

import io
import json
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmark import harness


def sample(mode):
    fixtures = json.loads(harness.FIXTURE.read_bytes())
    rows = [
        {
            "case": i,
            "selected": key,
            "calls": 1,
            "ms": 1,
            "outcome": "correct_target" if key else "correct_refusal",
        }
        for i, (_, _, key) in enumerate(fixtures["cases"], 1)
    ]
    return {
        "mode": mode,
        "fixture_sha256": harness.FIXTURE_SHA256,
        "exact": 24,
        "cases": 24,
        "counts": {"correct_target": 15, "correct_refusal": 9},
        "calls": 24,
        "median_ms": 1,
        "p95_ms": 1,
        "rows": rows,
    }


def required_suite():
    class Responses(unittest.TestCase):
        def test_explanation_and_next_step(self):
            pass

        def test_no_fallback_or_stale_approval(self):
            pass

    Responses.__module__ = "test_guide"
    Responses.__qualname__ = "Responses"
    return unittest.TestLoader().loadTestsFromTestCase(Responses)


class Harness(unittest.TestCase):
    def receipt(self, baseline, candidate):
        def response(value):
            if isinstance(value, Exception):
                return value
            raw = value if isinstance(value, bytes) else json.dumps(value).encode()
            return subprocess.CompletedProcess([], 0, raw)

        output = io.StringIO()
        with (
            patch.object(harness.sys, "argv", ["harness", "--model"]),
            patch.object(harness, "os", environ={"CUEGLIDE_MODEL": "test"}),
            patch.object(
                unittest.defaultTestLoader, "discover", return_value=required_suite()
            ),
            patch.object(
                harness, "revision", return_value={"head": "a" * 40, "dirty": True}
            ),
            patch.object(
                subprocess, "run", side_effect=[response(baseline), response(candidate)]
            ),
            patch.object(Path, "mkdir"),
            patch.object(Path, "write_text") as write,
            redirect_stderr(io.StringIO()),
            redirect_stdout(output),
        ):
            code = harness.main()
        write.assert_called_once()
        report = json.loads(write.call_args.args[0])
        self.assertEqual(code, 0 if report["passed"] else 1)
        self.assertEqual(
            output.getvalue().split()[-1], "PASS" if report["passed"] else "FAIL"
        )
        return report

    def test_valid_receipt(self):
        report = self.receipt(sample("baseline"), sample("dokkaebi"))
        self.assertTrue(report["passed"])
        self.assertTrue(report["dirty"])
        self.assertEqual(report["head"], "a" * 40)

    def test_valid_miss_allowed_only_for_baseline(self):
        def miss(mode):
            data = sample(mode)
            data["rows"][0].update(selected=None, outcome="miss")
            data["counts"].update(correct_target=14, miss=1)
            data["exact"] = 23
            return data

        self.assertTrue(self.receipt(miss("baseline"), sample("dokkaebi"))["passed"])
        self.assertFalse(self.receipt(sample("baseline"), miss("dokkaebi"))["passed"])

    def test_duplicate_json_key(self):
        raw = '{"exact": 24,' + json.dumps(sample("baseline"))[1:]
        self.assertFalse(self.receipt(raw.encode(), sample("dokkaebi"))["passed"])

    def test_invalid_output_on_either_side_writes_fail(self):
        for bad in (
            b"",
            b"{",
            b"\xff",
            None,
            [],
            {},
            subprocess.TimeoutExpired("model", 600),
        ):
            with self.subTest(bad=bad):
                for report in (
                    self.receipt(bad, sample("dokkaebi")),
                    self.receipt(sample("baseline"), bad),
                ):
                    self.assertFalse(report["passed"])

    def test_missing_fields_and_inconsistent_results(self):
        baseline = sample("baseline")
        for field in baseline:
            with self.subTest(field=field):
                bad = baseline.copy()
                del bad[field]
                self.assertFalse(self.receipt(bad, sample("dokkaebi"))["passed"])
        for change in (
            {"rows": []},
            {"counts": {}},
            {"mode": "baseline"},
            {"exact": True},
            {"extra": 1},
            {"p95_ms": float("nan")},
            {"calls": 0},
        ):
            with self.subTest(change=change):
                self.assertFalse(
                    self.receipt(baseline, sample("dokkaebi") | change)["passed"]
                )
        for change in ({"case": 2}, {"selected": "save"}, {"selected": []}, {"ms": -1}):
            with self.subTest(change=change):
                bad = sample("dokkaebi")
                bad["rows"][0].update(change)
                self.assertFalse(self.receipt(baseline, bad)["passed"])

    def test_same_wrong_digest_and_changed_local_fixture(self):
        wrong = {"fixture_sha256": "0" * 64}
        report = self.receipt(sample("baseline") | wrong, sample("dokkaebi") | wrong)
        self.assertFalse(report["passed"])
        with (
            patch.object(harness, "FIXTURE") as fixture,
            patch.object(subprocess, "run") as run,
        ):
            fixture.read_bytes.return_value = b"{}"
            self.assertFalse(harness.evaluate_models({}))
            run.assert_not_called()

    def test_revision_does_not_record_paths(self):
        with patch.object(
            subprocess,
            "run",
            side_effect=[
                Mock(stdout=b"a" * 40 + b"\n"),
                Mock(stdout=b"?? private.txt\n"),
            ],
        ):
            self.assertEqual(harness.revision(), {"head": "a" * 40, "dirty": True})

    def test_skip_and_expected_failure_cannot_pass(self):
        class Other(unittest.TestCase):
            def test_explanation_and_next_step(self):
                pass

            @unittest.expectedFailure
            def test_known_bug(self):
                self.fail()

        for kind in ("method", "class", "expected", "live", "browsers", "ultron"):
            with self.subTest(kind=kind):
                suite = required_suite()
                first = next(iter(suite))
                if kind == "method":
                    cls = type(first)
                    cls.test_explanation_and_next_step = unittest.skip("disabled")(
                        cls.test_explanation_and_next_step
                    )
                if kind == "class":
                    type(first).setUpClass = Mock(
                        side_effect=unittest.SkipTest("disabled")
                    )
                suite.addTest(Other("test_explanation_and_next_step"))
                if kind == "expected":
                    suite.addTest(Other("test_known_bug"))
                result = unittest.TextTestRunner(
                    stream=io.StringIO(), resultclass=harness.RecordedResult
                ).run(suite)
                self.assertTrue(result.wasSuccessful())
                if kind in ("method", "class"):
                    self.assertEqual(len(result.skipped), 1)
                args = SimpleNamespace(
                    model=False,
                    live=kind == "live",
                    browsers=kind == "browsers",
                    ultron=kind == "ultron",
                )
                self.assertFalse(harness.test_report(result, args)["passed"])
