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
            folder=Path(tmp)
            current={"head":"a","dirty":False}
            (folder/"run-1.json").write_text(json.dumps(current|{"passed":True,"required_not_passed":[]}))
            with self.assertRaises(ValueError): evidence(folder,current)
            live=current|{"passed":True,"cases":[{"id":g,"passed":True,"ms":1,"reason":"ok"} for g in "ABC"],
                "models":{"qwen-l40s":{"available":True,"reason":"ok","latency_ms":[1],"passed":True}}}
            path=folder/"hud-live-1.json"
            path.write_text(json.dumps(live))
            self.assertEqual(evidence(folder,current)["live"],path.name)
            for change in ({"dirty":True},{"head":"b"}):
                with self.assertRaises(ValueError): evidence(folder,current|change)
            for group in "ABC":
                bad=json.loads(json.dumps(live));bad['cases']=[c for c in bad['cases'] if c['id']!=group]
                path.write_text(json.dumps(bad))
                with self.assertRaises(ValueError): evidence(folder,current)
            path.write_text(json.dumps(live))
            (folder/'hud-live-2.json').write_text(json.dumps(live|{'passed':False}))
            with self.assertRaises(ValueError): evidence(folder,current)
