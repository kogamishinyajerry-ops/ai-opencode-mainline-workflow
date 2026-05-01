import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import project_registry


class ProjectRegistryTests(unittest.TestCase):
    def test_list_projects_includes_startup_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "dashboard"
            repo = Path(tmp) / "repo"
            repo.mkdir()

            projects = project_registry.list_projects(dashboard, repo)

            self.assertEqual(projects[0]["name"], "repo")
            self.assertEqual(projects[0]["repo_path"], str(repo.resolve()))
            self.assertEqual(projects[0]["source"], "startup-repo")

    def test_register_and_select_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "dashboard"
            fallback = Path(tmp) / "fallback"
            target = Path(tmp) / "target"
            fallback.mkdir()
            target.mkdir()

            registered = project_registry.register_project(
                dashboard,
                fallback,
                {
                    "name": "Target Project",
                    "repo_path": str(target),
                    "repo_slug": "owner/target",
                    "linear_team_key": "TGT",
                },
            )
            selected = project_registry.select_project(dashboard, fallback, registered["id"])
            active = project_registry.active_project(dashboard, fallback)

            self.assertEqual(selected["id"], registered["id"])
            self.assertEqual(active["repo_slug"], "owner/target")
            self.assertEqual(active["linear_team_key"], "TGT")

    def test_select_missing_project_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "dashboard"
            fallback = Path(tmp) / "fallback"
            fallback.mkdir()

            with self.assertRaises(ValueError):
                project_registry.select_project(dashboard, fallback, "missing")

    def test_remove_active_project_falls_back_to_startup_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "dashboard"
            fallback = Path(tmp) / "fallback"
            target = Path(tmp) / "target"
            fallback.mkdir()
            target.mkdir()
            registered = project_registry.register_project(
                dashboard,
                fallback,
                {"name": "Target Project", "repo_path": str(target)},
            )
            project_registry.select_project(dashboard, fallback, registered["id"])

            active = project_registry.remove_project(dashboard, fallback, registered["id"])

            self.assertEqual(active["repo_path"], str(fallback.resolve()))

    def test_remove_missing_project_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            dashboard = Path(tmp) / "dashboard"
            fallback = Path(tmp) / "fallback"
            fallback.mkdir()

            with self.assertRaises(ValueError):
                project_registry.remove_project(dashboard, fallback, "missing")


if __name__ == "__main__":
    unittest.main()
