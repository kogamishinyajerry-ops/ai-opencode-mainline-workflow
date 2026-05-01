import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import linear_connector


class FakeResponse:
    def __init__(self, payload: dict, status: int = 200):
        self.payload = payload
        self.status = status

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def make_issue(identifier: str = "JER-1", *, eligible: bool = True) -> dict:
    description = """## Outcome

Ship the bounded feature.

## Acceptance

- [ ] CI passes

## Boundaries

- Do not widen scope

## Evidence Required

- [ ] Quality gate report

## Metadata

- Repository: ai-dev-mainline-workflow
- Desired state: Queued
- Agent eligible: Yes
"""
    if not eligible:
        description = "## Outcome\n\nMissing sections.\n"
    return {
        "id": "issue-linear-id",
        "identifier": identifier,
        "title": "Example issue",
        "description": description,
        "url": f"https://linear.app/example/issue/{identifier.lower()}",
        "state": {"id": "state-queued", "name": "Todo", "type": "unstarted"},
        "labels": {"nodes": [{"id": "label-1", "name": "agent:ready"}]},
        "project": {"id": "project-1", "name": "Project"},
        "team": {
            "id": "team-1",
            "key": "JER",
            "name": "Jerry",
            "states": {"nodes": [
                {"id": "state-queued", "name": "Todo", "type": "unstarted", "position": 1},
                {"id": "state-started", "name": "In Progress", "type": "started", "position": 2},
                {"id": "state-review", "name": "In Review", "type": "started", "position": 3},
                {"id": "state-blocked", "name": "Blocked", "type": "started", "position": 4},
            ]},
        },
    }


class LinearConnectorTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"LINEAR_API_KEY": "linear-example"}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def fake_open(self, payloads):
        queue = list(payloads)

        def _open(request, timeout=20):
            self.assertTrue(queue, "unexpected extra request")
            return FakeResponse(queue.pop(0))

        return _open

    def test_evaluate_issue_flags_missing_sections(self):
        issue = linear_connector.normalize_issue(make_issue(eligible=False))
        eligible, reasons = linear_connector.evaluate_issue(issue)
        self.assertFalse(eligible)
        self.assertIn("missing repository", reasons)
        self.assertIn("missing acceptance", reasons)

    def test_discover_returns_eligible_and_ineligible_lists(self):
        payload = {
            "data": {
                "teams": {"nodes": [{"id": "team-1", "key": "JER", "name": "Jerry"}]},
            }
        }
        discover_payload = {
            "data": {
                "team": {
                    "id": "team-1",
                    "key": "JER",
                    "name": "Jerry",
                    "issues": {"nodes": [make_issue("JER-1", eligible=True), make_issue("JER-2", eligible=False)]},
                }
            }
        }
        result = linear_connector.discover(team_key="JER", open_fn=self.fake_open([payload, discover_payload]))
        self.assertEqual(result["eligible_count"], 1)
        self.assertEqual(result["eligible"][0]["id"], "JER-1")
        self.assertEqual(result["ineligible"][0]["issue_id"], "JER-2")

    def test_comment_dry_run_returns_body(self):
        issue_payload = {"data": {"issue": make_issue()}}
        result = linear_connector.comment_on_issue("JER-1", body="proof text", open_fn=self.fake_open([issue_payload]))
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["body"], "proof text")

    def test_transition_issue_state_updates_when_live_write_enabled(self):
        issue_payload = {"data": {"issue": make_issue()}}
        mutation_payload = {
            "data": {
                "issueUpdate": {
                    "success": True,
                    "issue": {"id": "issue-linear-id", "identifier": "JER-1", "title": "Example issue", "state": {"id": "state-review", "name": "In Review", "type": "started"}},
                }
            }
        }
        with mock.patch.dict(os.environ, {"LIVE_WRITE": "1"}, clear=False):
            result = linear_connector.transition_issue_state(
                "JER-1",
                target_state="Review",
                confirm_write=True,
                open_fn=self.fake_open([issue_payload, mutation_payload]),
            )
        self.assertTrue(result["ok"])
        self.assertFalse(result["dry_run"])

    def test_issue_summary_includes_comment_status(self):
        issue = linear_connector.normalize_issue(make_issue())
        summary = linear_connector.issue_summary(issue, latest_comment={"ok": True, "dry_run": True})
        self.assertEqual(summary["latest_comment_status"], "DRY_RUN_PREPARED")
        self.assertTrue(summary["agent_eligible"])


if __name__ == "__main__":
    unittest.main()
