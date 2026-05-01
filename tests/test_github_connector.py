import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import github_connector


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def read(self):
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class GitHubConnectorTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_example", "GITHUB_REPO": "owner/repo"}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def fake_open(self, payloads):
        queue = list(payloads)

        def _open(request, timeout=20):
            self.assertTrue(queue, "unexpected extra request")
            return FakeResponse(queue.pop(0))

        return _open

    def init_repo(self, repo: Path) -> None:
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True, capture_output=True, text=True)
        (repo / "README.md").write_text("hi\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True, text=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True, text=True)
        subprocess.run(["git", "switch", "-c", "work/test"], cwd=repo, check=True, capture_output=True, text=True)

    def test_create_or_update_draft_pr_dry_run(self):
        lookup = []
        result = github_connector.create_or_update_draft_pr(
            repo_name="owner/repo",
            title="JER-1: Example",
            body="body",
            head_branch="work/test",
            confirm_write=False,
            open_fn=self.fake_open([lookup]),
        )
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["payload"]["draft"], True)

    def test_create_or_update_draft_pr_live_update_existing(self):
        lookup = [{"number": 12, "html_url": "https://github.com/owner/repo/pull/12", "draft": True, "state": "open", "title": "Old"}]
        update = {"number": 12, "html_url": "https://github.com/owner/repo/pull/12", "draft": True, "title": "New"}
        with mock.patch.dict(os.environ, {"LIVE_WRITE": "1"}, clear=False):
            result = github_connector.create_or_update_draft_pr(
                repo_name="owner/repo",
                title="New",
                body="body",
                head_branch="work/test",
                confirm_write=True,
                open_fn=self.fake_open([lookup, update]),
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["number"], 12)

    def test_branch_push_status_reports_missing_remote_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.init_repo(repo)
            status = github_connector.branch_push_status(repo, "work/test")
            self.assertTrue(status["local_exists"])
            self.assertFalse(status["remote_exists"])
            self.assertFalse(status["ready_for_pr"])

    def test_pull_request_summary_reports_existing_draft(self):
        lookup = [{"number": 12, "html_url": "https://github.com/owner/repo/pull/12", "draft": True, "state": "open", "title": "Old"}]
        summary = github_connector.pull_request_summary(
            repo_name="owner/repo",
            head_branch="work/test",
            open_fn=self.fake_open([lookup]),
        )
        self.assertTrue(summary["exists"])
        self.assertTrue(summary["draft"])
        self.assertEqual(summary["url"], "https://github.com/owner/repo/pull/12")


if __name__ == "__main__":
    unittest.main()
