import json
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import serve_dashboard


class ServeDashboardTests(unittest.TestCase):
    @contextmanager
    def isolated_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "dashboard"
            dashboard.mkdir()
            with mock.patch.object(serve_dashboard, "DASHBOARD", dashboard):
                yield dashboard

    def test_feedback_response_rejects_empty_feedback(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.isolated_dashboard():
                status, payload = serve_dashboard.feedback_response({"feedback": "   "}, Path(tmp))

            self.assertEqual(status, 400)
            self.assertFalse(payload["ok"])
            self.assertIn("输入", payload["error"])

    def test_feedback_response_writes_local_liaison_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with self.isolated_dashboard() as dashboard:
                state_path = dashboard / "state.json"
                state_path.write_text(json.dumps({"work_items": []}), encoding="utf-8")
                status, payload = serve_dashboard.feedback_response(
                    {"feedback": "新增人工反馈入口，让用户只管宏观方向。", "intent": "general", "urgency": "normal"},
                    repo,
                )

            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            artifact = Path(payload["artifact"])
            self.assertTrue(artifact.is_file())
            self.assertTrue(str(artifact).startswith(str(repo.resolve() / "artifacts" / "liaison-inbox")))
            self.assertEqual(payload["decision"], "READY_FOR_DEVELOPMENT")
            self.assertIn("feedback_items", payload)
            self.assertIn("state", payload)
            self.assertEqual(payload["feedback_items"][0]["decision"], "READY_FOR_DEVELOPMENT")

    def test_start_codex_response_reports_missing_cli_without_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "artifacts" / "liaison-inbox").mkdir(parents=True)
            with self.isolated_dashboard() as dashboard:
                state_path = dashboard / "state.json"
                state_path.write_text(json.dumps({"work_items": []}), encoding="utf-8")
                status, feedback_payload = serve_dashboard.feedback_response(
                    {"feedback": "新增一个更明显的反馈处理台。", "intent": "general", "urgency": "normal"},
                    repo,
                )
                feedback_id = feedback_payload["feedback_item"]["id"]

                status, payload = serve_dashboard.start_codex_response(
                    {"feedback_id": feedback_id, "codex_binary": "/tmp/definitely-missing-codex-cli"},
                    repo,
                )

            self.assertEqual(status, 503)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["status"], "BLOCKED_AUTO_START_UNAVAILABLE")
            self.assertIn("manual_command", payload)

    def test_mainline_run_response_rejects_missing_issue(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.isolated_dashboard():
                status, payload = serve_dashboard.mainline_run_response({}, Path(tmp))
            self.assertEqual(status, 400)
            self.assertFalse(payload["ok"])
            self.assertIn("issue", payload["error"])

    def test_mainline_control_response_updates_state_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with self.isolated_dashboard():
                with mock.patch.object(serve_dashboard, "mainline_module") as module_factory:
                    fake_module = mock.Mock()
                    fake_module.pause_command.return_value = {"ok": True, "run": {"id": "run-1"}}
                    module_factory.return_value = fake_module
                    status, payload = serve_dashboard.mainline_control_response("pause", {"run_id": "run-1"}, repo)

            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertIn("state", payload)

    def test_projects_response_lists_startup_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with self.isolated_dashboard():
                status, payload = serve_dashboard.projects_response(repo)

            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["active_project"]["repo_path"], str(repo.resolve()))
            self.assertTrue(any(project["repo_path"] == str(repo.resolve()) for project in payload["projects"]))

    def test_project_register_selects_and_refreshes_target_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            startup_repo = Path(tmp) / "startup"
            target_repo = Path(tmp) / "target"
            startup_repo.mkdir()
            target_repo.mkdir()
            with self.isolated_dashboard():
                status, payload = serve_dashboard.project_register_response(
                    {
                        "name": "Target Project",
                        "repo_path": str(target_repo),
                        "repo_slug": "owner/target",
                        "linear_team_key": "TGT",
                        "default_branch": "develop",
                        "remote": "upstream",
                    },
                    startup_repo,
                )
                _, projects = serve_dashboard.projects_response(startup_repo)

            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["project"]["name"], "Target Project")
            self.assertEqual(payload["state"]["active_project"]["repo_path"], str(target_repo.resolve()))
            self.assertEqual(projects["active_project"]["repo_slug"], "owner/target")

    def test_project_select_unknown_returns_404(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.isolated_dashboard():
                status, payload = serve_dashboard.project_select_response({"project_id": "missing"}, Path(tmp))

            self.assertEqual(status, 404)
            self.assertFalse(payload["ok"])

    def test_mainline_run_response_uses_active_project_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            startup_repo = Path(tmp) / "startup"
            target_repo = Path(tmp) / "target"
            startup_repo.mkdir()
            target_repo.mkdir()
            with self.isolated_dashboard():
                serve_dashboard.project_register_response(
                    {
                        "name": "Target Project",
                        "repo_path": str(target_repo),
                        "repo_slug": "owner/target",
                        "default_branch": "develop",
                        "remote": "upstream",
                    },
                    startup_repo,
                )
                with mock.patch.object(serve_dashboard, "mainline_module") as module_factory:
                    fake_module = mock.Mock()
                    fake_module.run_command.return_value = {"ok": True, "run": {"id": "run-1"}}
                    module_factory.return_value = fake_module
                    status, payload = serve_dashboard.mainline_run_response({"issue": "TGT-1"}, startup_repo)
                    args = fake_module.run_command.call_args.args[0]

            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertEqual(args.repo, str(target_repo.resolve()))
            self.assertEqual(args.repo_slug, "owner/target")
            self.assertEqual(args.base_branch, "develop")
            self.assertEqual(args.remote, "upstream")


if __name__ == "__main__":
    unittest.main()
