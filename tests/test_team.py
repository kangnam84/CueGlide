"""A team claim needs distinct visible bb children, final reports and fresh runs."""

import json
import tempfile
import unittest
from pathlib import Path

from benchmark.team import ROLES, evidence, reports, roster


class TeamGate(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "id": f"thr_{i}",
                "parentThreadId": "parent",
                "environmentId": "env",
                "createdAt": i,
                "title": f"DOKKAEBI | {role} | task",
                "visibility": "visible",
                "status": "idle",
            }
            for i, role in enumerate(ROLES)
        ]

    def test_hidden_or_wrong_parent_fails(self):
        for change in (
            {"parentThreadId": "other"},
            {"environmentId": "other"},
            {"visibility": "hidden"},
            {"archivedAt": 1},
            {"id": "thr_1"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                roster([self.rows[0] | change, *self.rows[1:]], "parent", "env", ROLES)
        with self.assertRaises(ValueError):
            roster([], "parent", "env", ROLES)

    def test_missing_output(self):
        team = roster(self.rows, "parent", "env", ROLES)
        self.assertEqual(len(reports(team, lambda _: "검증 결과")), 3)
        with self.assertRaises(ValueError):
            reports(team, lambda _: " ")
        self.rows[1]["status"] = "active"
        with self.assertRaises(ValueError):
            reports(team, lambda _: "결과")

    def test_fresh_success_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            current = {"head": "a", "dirty": False}
            live = current | {
                "passed": True,
                "live": True,
                "browsers": True,
                "ultron": True,
                "skipped": 0,
            }
            (folder / "run-1.json").write_text(json.dumps(live))
            with self.assertRaises(ValueError):
                evidence(folder, current)
            model = current | {
                "passed": True,
                "model": True,
                "model_id_hash": "m",
                "dokkaebi": {"exact": 24},
            }
            (folder / "run-2.json").write_text(json.dumps(model))
            with self.assertRaises(ValueError):
                evidence(folder, current)
            (folder / "journey-1.json").write_text(
                json.dumps(current | {"passed": True, "context": True, "plan": True})
            )
            interaction = current | {
                "passed": True,
                "keyboard_chat": True,
                "browser": True,
                "voice": True,
                "audio_requested": True,
            }
            for key in (
                "passed",
                "keyboard_chat",
                "browser",
                "voice",
                "audio_requested",
            ):
                (folder / "interaction-1.json").write_text(
                    json.dumps(interaction | {key: False})
                )
                with self.assertRaises(ValueError):
                    evidence(folder, current)
            (folder / "interaction-2.json").write_text(json.dumps(interaction))
            self.assertEqual(evidence(folder, current)["live"], "run-1.json")
            for change in ({"dirty": True}, {"head": "b"}):
                with self.assertRaises(ValueError):
                    evidence(folder, current | change)
            (folder / "run-3.json").write_text(json.dumps(live | {"passed": False}))
            with self.assertRaises(ValueError):
                evidence(folder, current)
