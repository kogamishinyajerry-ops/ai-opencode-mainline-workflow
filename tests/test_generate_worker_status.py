import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts" / "generate_worker_status.py"


ARTIFACT_FILES = {
    "issue": "linear_issue_draft.md",
    "pr": "pr_draft.md",
    "quality_gate": "quality_gate_report.md",
    "handoff": "handoff.md",
    "review_pack": "review_pack.md",
    "delivery_brief": "delivery_brief.md",
}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def init_git_repo(repo: Path) -> None:
    git(repo, "init")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test User")
    write(repo / ".gitignore", "artifacts/\ndashboard/\n")
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-m", "init")


def write_manifest(item_dir: Path) -> None:
    repo = item_dir.parents[1]
    artifacts = []
    for role, filename in ARTIFACT_FILES.items():
        path = item_dir / filename
        artifacts.append(
            {
                "role": role,
                "path": str(path),
                "sha256": file_hash(path),
                "size_bytes": path.stat().st_size,
                "mtime_ns": path.stat().st_mtime_ns,
            }
        )
    write(
        item_dir / "manifest.json",
        json.dumps(
            {
                "schema_version": 1,
                "work_item": item_dir.name,
                "git_root": str(repo),
                "git_branch": git(repo, "branch", "--show-current"),
                "git_head": git(repo, "rev-parse", "HEAD"),
                "git_status_short": git(repo, "status", "--short"),
                "artifacts": artifacts,
            },
            indent=2,
        ),
    )


def make_work_item(repo: Path, name: str = "sample-work") -> Path:
    item_dir = repo / "artifacts" / name
    write(item_dir / "linear_issue_draft.md", "# Linear Issue Draft\n\nNo external API calls.\n")
    write(item_dir / "pr_draft.md", "# PR Draft\n\nDeveloper Agent Evidence.\n")
    write(item_dir / "quality_gate_report.md", "# Quality Gate Report\n\nStatus: PASSED\nMode: candidate\n")
    write(item_dir / "handoff.md", "# Handoff\n\nDeveloper stops here. Evaluator owns acceptance verdict. Human owns merge.\n")
    write(item_dir / "review_pack.md", "# Review Pack\n\nCommit: abc123\n")
    write(
        item_dir / "delivery_brief.md",
        "# 项目转述员交付播报\n\n## 一句话结论\n\n已生成。\n\n## 这次实现了什么\n\n- 演示交付播报。\n",
    )
    write(item_dir / "archive_summary.md", "# Archive\n\n- Human merge decision: PLACEHOLDER_HUMAN_MERGE_PENDING\n")
    write_manifest(item_dir)
    return item_dir


def make_mainline_run(repo: Path, *, status: str = "HUMAN_DECISION_REQUIRED", quality_status: str = "PASSED", decision_gate: str = "NEEDS_HUMAN_MERGE_DECISION", pr_exists: bool = True, comment_status: str = "DRY_RUN_PREPARED") -> None:
    run_dir = repo / "artifacts" / "auto-mainline-runs" / "run-1"
    write(
        run_dir / "run.json",
        json.dumps(
            {
                "id": "run-1",
                "created_at": "2026-05-01T00:00:00+00:00",
                "updated_at": "2026-05-01T00:00:00+00:00",
                "status": status,
                "decision_gate": decision_gate,
                "issue": {"id": "JER-9", "title": "Automate the bounded loop"},
                "work_item_dir": str(repo / "artifacts" / "sample-work"),
                "quality_gate": {"status": quality_status},
                "codex": {"returncode": 0},
                "control": {"pause_requested": False, "cancel_requested": False, "retry_count": 0},
                "github": {
                    "pull_request": {"url": "https://github.com/owner/repo/pull/9" if pr_exists else ""},
                    "pull_request_summary": {"exists": pr_exists, "draft": pr_exists},
                },
                "linear": {
                    "summary": {
                        "linear_state_name": "In Review",
                        "latest_comment_status": comment_status,
                    }
                },
                "events": [],
            },
            indent=2,
        ),
    )


class GenerateWorkerStatusTests(unittest.TestCase):
    def run_generator(self, repo: Path, output: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(GENERATOR), "--repo", str(repo), "--output", str(output)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

    def test_generates_local_only_dashboard_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            make_work_item(repo)
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(data["local_only"])
            self.assertEqual(data["external_api_calls"], "DISALLOWED_AND_NOT_USED")
            self.assertEqual(data["summary"]["n8n_status"], "PLACEHOLDER_NOT_CONNECTED")
            self.assertEqual(data["summary"]["human_intervention"], "WAITING")
            self.assertIn("active_project", data)
            self.assertEqual(data["active_project"]["name"], "repo")
            self.assertIn("project_understanding", data)
            self.assertIn("sample-work", data["project_understanding"]["project_goal"])
            self.assertIn("liaison_brief", data)
            self.assertIn("human_intervention", data)
            self.assertEqual(data["work_items"][0]["status"], "WAITING")
            self.assertEqual(data["work_items"][0]["manifest"]["status"], "FRESH")
            self.assertEqual(data["work_items"][0]["delivery_brief"]["status"], "PRESENT")
            self.assertEqual(data["liaison_brief"]["delivery_brief"]["status"], "PRESENT")
            liaison_workers = [worker for worker in data["workers"] if worker["name"] == "Project Liaison"]
            self.assertEqual(liaison_workers[0]["status"], "WAITING")
            active_worker_names = {worker["name"] for worker in data["workers"]}
            inactive_worker_names = {worker["name"] for worker in data["inactive_workers"]}
            self.assertNotIn("n8n Bell Tower", active_worker_names)
            self.assertNotIn("Notion Archivist", active_worker_names)
            self.assertIn("n8n Bell Tower", inactive_worker_names)
            self.assertIn("Notion Archivist", inactive_worker_names)
            n8n_workers = [worker for worker in data["inactive_workers"] if worker["name"] == "n8n Bell Tower"]
            self.assertEqual(n8n_workers[0]["status"], "PLACEHOLDER")
            self.assertIn("没有调用", n8n_workers[0]["hidden_reason"])
            self.assertIn("no external API calls", result.stdout)

    def test_feedback_inbox_does_not_override_latest_work_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            make_work_item(repo, "sample-work")
            write(repo / "artifacts" / "liaison-inbox" / "feedback.md", "# User Feedback\n\n现在交付了吗？\n")
            write(
                repo / "artifacts" / "liaison-inbox" / "feedback.json",
                json.dumps(
                    {
                        "id": "feedback",
                        "feedback": "现在交付了吗？",
                        "status": "WAITING_CONFIRMATION",
                        "decision": "READY_FOR_DEVELOPMENT",
                        "created_at": "2026-04-30T00:00:00+00:00",
                        "updated_at": "2026-04-30T00:00:00+00:00",
                    }
                ),
            )
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["latest_work_item"], "sample-work")
            self.assertEqual(data["work_items"][0]["id"], "sample-work")
            self.assertEqual(data["feedback_items"][0]["id"], "feedback")
            self.assertIn("user_view", data["feedback_items"][0])
            self.assertIn("还没开始改", data["feedback_items"][0]["user_view"]["handling_summary"])
            self.assertIn("feedback:feedback", data["event_log"][0])

    def test_stale_manifest_blocks_work_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            item_dir = make_work_item(repo)
            write(item_dir / "pr_draft.md", "# PR Draft\n\nChanged after manifest.\n")
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["work_items"][0]["manifest"]["status"], "STALE")
            self.assertEqual(data["work_items"][0]["status"], "BLOCKED")
            self.assertIn("pr", data["work_items"][0]["manifest"]["stale_roles"])
            gate_workers = [worker for worker in data["workers"] if worker["name"] == "Gate Keeper"]
            self.assertEqual(gate_workers[0]["status"], "BLOCKED")

    def test_git_context_mismatch_blocks_work_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            make_work_item(repo)
            write(repo / "tracked.txt", "changed git context\n")
            git(repo, "add", "tracked.txt")
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            manifest = data["work_items"][0]["manifest"]
            self.assertEqual(manifest["status"], "STALE")
            self.assertEqual(data["work_items"][0]["status"], "BLOCKED")
            self.assertIn("git_context", manifest["stale_roles"])
            self.assertIn("git_status_short mismatch", manifest["message"])

    def test_artifact_only_descendant_commit_keeps_manifest_fresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            make_work_item(repo)
            git(repo, "add", "-f", "artifacts/sample-work")
            git(repo, "commit", "-m", "add artifact bundle")
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            manifest = data["work_items"][0]["manifest"]
            self.assertEqual(manifest["status"], "FRESH")
            self.assertEqual(data["work_items"][0]["status"], "WAITING")

    def test_clean_work_branch_with_handoff_marks_developer_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            git(repo, "switch", "-c", "work/sample")
            make_work_item(repo)
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            developers = [worker for worker in data["workers"] if worker["name"] == "Codex Builder"]
            self.assertEqual(developers[0]["status"], "READY")

    def test_mainline_drift_marks_automation_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_git_repo(repo)
            make_work_item(repo)
            make_mainline_run(repo, status="HUMAN_DECISION_REQUIRED", quality_status="FAILED", decision_gate="NEEDS_HUMAN_RETRY", pr_exists=True, comment_status="DRY_RUN_PREPARED")
            output = repo / "dashboard" / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["automation"]["status"], "BLOCKED")
            self.assertTrue(data["automation"]["drift"])
            self.assertEqual(data["summary"]["human_intervention"], "BLOCKED")
            active_worker_names = {worker["name"] for worker in data["workers"]}
            self.assertIn("Symphony Conductor", active_worker_names)
            self.assertIn("GitHub Courier", active_worker_names)
            self.assertTrue(any("run-drift:run-1" in item for item in data["event_log"]))

    def test_missing_repo_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "missing"
            output = Path(tmp) / "state.json"

            result = self.run_generator(repo, output)

            self.assertEqual(result.returncode, 2)
            self.assertIn("repo path is missing", result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
