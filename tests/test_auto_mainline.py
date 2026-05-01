import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import auto_mainline


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def init_repo(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True, capture_output=True, text=True)
    write(repo / ".gitignore", "artifacts/\n")
    write(repo / "README.md", "workflow repo\n")
    (repo / "scripts").mkdir(exist_ok=True)
    (repo / "scripts" / "run_quality_gate.py").write_text(
        "#!/usr/bin/env python3\n"
        "import argparse\n"
        "from pathlib import Path\n"
        "parser=argparse.ArgumentParser();\n"
        "parser.add_argument('--report'); args, _ = parser.parse_known_args();\n"
        "Path(args.report).write_text('# Quality Gate Report\\n\\nStatus: PASSED\\nMode: candidate\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", ".gitignore", "README.md", "scripts/run_quality_gate.py"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True, text=True)


def make_issue() -> dict:
    return {
        "id": "JER-9",
        "linear_id": "linear-9",
        "title": "Automate the bounded loop",
        "url": "https://linear.app/example/issue/jer-9",
        "repository": "ai-dev-mainline-workflow",
        "outcome": "Automate the bounded loop.",
        "acceptance": ["Quality gate passes"],
        "boundaries": ["Do not auto merge"],
        "evidence_required": ["PR draft", "quality gate report"],
        "team": {"states": {"nodes": [{"id": "todo", "name": "Todo", "type": "unstarted"}, {"id": "progress", "name": "In Progress", "type": "started"}, {"id": "review", "name": "In Review", "type": "started"}, {"id": "blocked", "name": "Blocked", "type": "started"}]}},
    }


class AutoMainlineTests(unittest.TestCase):
    def fake_codex(self, root: Path, repo: Path, work_item: str) -> Path:
        script = root / "fake-codex.sh"
        script.write_text(
            "#!/bin/sh\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  if [ \"$1\" = \"-o\" ]; then shift; echo 'done' > \"$1\"; fi\n"
            "  shift\n"
            "done\n"
            f"mkdir -p '{repo / 'artifacts' / work_item}'\n"
            f"cat > '{repo / 'artifacts' / work_item / 'linear_issue_draft.md'}' <<'EOF'\n# Linear Issue Draft\nEOF\n"
            f"cat > '{repo / 'artifacts' / work_item / 'pr_draft.md'}' <<'EOF'\n# Draft PR\nEOF\n"
            f"cat > '{repo / 'artifacts' / work_item / 'handoff.md'}' <<'EOF'\n# Handoff\nEOF\n"
            f"cat > '{repo / 'artifacts' / work_item / 'review_pack.md'}' <<'EOF'\n# Review Pack\nEOF\n"
            f"cat > '{repo / 'artifacts' / work_item / 'manifest.json'}' <<'EOF'\n{{\"artifacts\": []}}\nEOF\n"
            "exit 0\n",
            encoding="utf-8",
        )
        script.chmod(script.stat().st_mode | 0o111)
        return script

    def test_run_command_marks_ineligible_issue_without_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_repo(repo)
            issue = make_issue()
            issue["acceptance"] = []
            args = mock.Mock(issue="JER-9", repo=str(repo), repo_slug="owner/repo", codex_binary="codex", base_branch="main", remote="origin", confirm_write=False)
            with mock.patch.object(auto_mainline.linear_connector, "fetch_issue", return_value=issue), \
                 mock.patch.object(auto_mainline.linear_connector, "evaluate_issue", return_value=(False, ["missing acceptance"])), \
                 mock.patch.object(auto_mainline.linear_connector, "comment_on_issue", return_value={"ok": True, "dry_run": True}):
                result = auto_mainline.run_command(args)
            self.assertFalse(result["ok"])
            self.assertEqual(result["reasons"], ["missing acceptance"])

    def test_run_command_completes_local_flow_without_live_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_repo(repo)
            subprocess.run(["git", "switch", "-c", "work/jer-9"], cwd=repo, check=True, capture_output=True, text=True)
            issue = make_issue()
            fake_codex = self.fake_codex(Path(tmp), repo, "jer-9")
            args = mock.Mock(issue="JER-9", repo=str(repo), repo_slug="owner/repo", codex_binary=str(fake_codex), base_branch="main", remote="origin", confirm_write=False)
            with mock.patch.object(auto_mainline.linear_connector, "fetch_issue", return_value=issue), \
                 mock.patch.object(auto_mainline.linear_connector, "evaluate_issue", return_value=(True, [])), \
                 mock.patch.object(auto_mainline.linear_connector, "transition_issue_state", return_value={"ok": True, "dry_run": True}), \
                 mock.patch.object(auto_mainline.linear_connector, "comment_on_issue", return_value={"ok": True, "dry_run": True}), \
                 mock.patch.object(auto_mainline.github_connector, "branch_push_status", return_value={"ready_for_pr": True, "local_exists": True, "remote_exists": True}), \
                 mock.patch.object(auto_mainline.github_connector, "create_or_update_draft_pr", return_value={"ok": True, "dry_run": True, "url": "https://github.com/owner/repo/pull/9", "draft": True}), \
                 mock.patch.object(auto_mainline.github_connector, "repo_slug", return_value="owner/repo"):
                result = auto_mainline.run_command(args)
            self.assertTrue(result["ok"])
            run = result["run"]
            self.assertEqual(run["status"], "HUMAN_DECISION_REQUIRED")
            self.assertEqual(run["quality_gate"]["status"], "PASSED")
            self.assertTrue((repo / "artifacts" / "auto-mainline-runs").is_dir())
            self.assertEqual(run["decision_gate"], "NEEDS_HUMAN_MERGE_DECISION")

    def test_retry_command_creates_new_run_from_quality_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_repo(repo)
            issue = make_issue()
            args = mock.Mock(issue="JER-9", repo=str(repo), repo_slug="owner/repo", codex_binary="codex", base_branch="main", remote="origin", confirm_write=False)
            run, run_path = auto_mainline.prepare_run(repo, issue, args)
            run["quality_gate"] = {"status": "FAILED"}
            run["branch"] = "work/jer-9"
            auto_mainline.symphony_orchestrator.update_control(run, retry_count=0)
            auto_mainline.symphony_orchestrator.append_event(run, auto_mainline.symphony_orchestrator.STATE_QUALITY_GATE_FAILED, "quality failed", actor="quality_gate", severity="warn")
            auto_mainline.persist_run(run_path, run)

            retry_args = mock.Mock(run_id=run["id"], repo=str(repo), run_root=None, repo_slug="owner/repo", codex_binary=str(self.fake_codex(Path(tmp), repo, "jer-9")), base_branch="main", remote="origin", confirm_write=False)
            with mock.patch.object(auto_mainline.github_connector, "branch_push_status", return_value={"ready_for_pr": True, "local_exists": True, "remote_exists": True}), \
                 mock.patch.object(auto_mainline.github_connector, "create_or_update_draft_pr", return_value={"ok": True, "dry_run": True, "url": "https://github.com/owner/repo/pull/9", "draft": True}), \
                 mock.patch.object(auto_mainline.github_connector, "repo_slug", return_value="owner/repo"), \
                 mock.patch.object(auto_mainline.linear_connector, "transition_issue_state", return_value={"ok": True, "dry_run": True}), \
                 mock.patch.object(auto_mainline.linear_connector, "comment_on_issue", return_value={"ok": True, "dry_run": True}):
                result = auto_mainline.retry_command(retry_args)
            self.assertTrue(result["ok"])
            self.assertEqual(result["run"]["control"]["retry_count"], 1)

    def test_resume_command_continues_from_paused_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            init_repo(repo)
            issue = make_issue()
            args = mock.Mock(issue="JER-9", repo=str(repo), repo_slug="owner/repo", codex_binary=str(self.fake_codex(Path(tmp), repo, "jer-9")), base_branch="main", remote="origin", confirm_write=False)
            run, run_path = auto_mainline.prepare_run(repo, issue, args)
            run["branch"] = "work/jer-9"
            auto_mainline.symphony_orchestrator.update_control(run, pause_requested=True, last_safe_resume_state="ELIGIBLE")
            auto_mainline.symphony_orchestrator.append_event(run, auto_mainline.symphony_orchestrator.STATE_PAUSED, "paused", actor="human", severity="warn")
            auto_mainline.persist_run(run_path, run)

            resume_args = mock.Mock(run_id=run["id"], repo=str(repo), run_root=None, repo_slug="owner/repo", codex_binary=str(self.fake_codex(Path(tmp), repo, "jer-9")), base_branch="main", remote="origin", confirm_write=False)
            with mock.patch.object(auto_mainline.github_connector, "branch_push_status", return_value={"ready_for_pr": True, "local_exists": True, "remote_exists": True}), \
                 mock.patch.object(auto_mainline.github_connector, "create_or_update_draft_pr", return_value={"ok": True, "dry_run": True, "url": "https://github.com/owner/repo/pull/9", "draft": True}), \
                 mock.patch.object(auto_mainline.github_connector, "repo_slug", return_value="owner/repo"), \
                 mock.patch.object(auto_mainline.linear_connector, "transition_issue_state", return_value={"ok": True, "dry_run": True}), \
                 mock.patch.object(auto_mainline.linear_connector, "comment_on_issue", return_value={"ok": True, "dry_run": True}):
                result = auto_mainline.resume_command(resume_args)
            self.assertTrue(result["ok"])
            self.assertEqual(result["run"]["status"], "HUMAN_DECISION_REQUIRED")


if __name__ == "__main__":
    unittest.main()
