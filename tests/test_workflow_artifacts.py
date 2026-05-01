import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.prepare_pr_draft import quality_gate_command
PYTHON = sys.executable


class WorkflowArtifactTests(unittest.TestCase):
    def test_quality_gate_command_quotes_paths_with_spaces(self):
        command = quality_gate_command(
            "/tmp/issue draft.md",
            "/tmp/pr draft.md",
            "/tmp/quality gate.md",
            "candidate",
            "/tmp/handoff file.md",
            "/tmp/review pack.md",
            "/tmp/manifest file.json",
        )

        self.assertIn("'/tmp/issue draft.md'", command)
        self.assertIn("'/tmp/pr draft.md'", command)
        self.assertIn("'/tmp/handoff file.md'", command)
        self.assertIn("'/tmp/review pack.md'", command)
        self.assertIn("'/tmp/manifest file.json'", command)

    def test_prepare_pr_draft_generates_valid_local_pr_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue = tmp_path / "issue.md"
            quality_report = tmp_path / "quality_gate.md"
            pr_draft = tmp_path / "pr_draft.md"
            handoff = tmp_path / "handoff.md"
            review_pack = tmp_path / "review_pack.md"
            manifest = tmp_path / "manifest.json"

            subprocess.run(
                [
                    PYTHON,
                    "scripts/create_linear_issue_draft.py",
                    "--title",
                    "Artifact workflow readiness",
                    "--type",
                    "feature",
                    "--priority",
                    "P2",
                    "--summary",
                    "Verify local artifact workflow readiness.",
                    "--acceptance",
                    "PR draft is generated locally.",
                    "--output",
                    str(issue),
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [
                    PYTHON,
                    "scripts/run_quality_gate.py",
                    "--issue",
                    str(issue),
                    "--pr",
                    "PR_TEMPLATE.md",
                    "--report",
                    str(quality_report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )

            result = subprocess.run(
                [
                    PYTHON,
                    "scripts/prepare_pr_draft.py",
                    "--issue",
                    str(issue),
                    "--quality-gate",
                    str(quality_report),
                    "--output",
                    str(pr_draft),
                    "--pr-validation-target",
                    str(pr_draft),
                    "--quality-gate-mode",
                    "candidate",
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review_pack),
                    "--manifest",
                    str(manifest),
                    "--freshness-status",
                    "PENDING_UNTIL_MANIFEST_GENERATED",
                    "--scope-summary",
                    "Implemented a local artifact workflow test change.",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            text = pr_draft.read_text(encoding="utf-8")
            self.assertIn("# Pull Request", text)
            self.assertIn("Artifact workflow readiness", text)
            self.assertIn("Quality Gate", text)
            self.assertIn("Implemented a local artifact workflow test change.", text)
            self.assertIn("No automation in this repository may merge it", text)
            self.assertIn(f"--pr {pr_draft}", text)
            self.assertIn("--mode candidate", text)
            self.assertIn(f"--handoff {handoff}", text)
            self.assertIn(f"--review-pack {review_pack}", text)
            self.assertIn(f"--manifest {manifest}", text)
            self.assertIn(f"Artifact manifest: {manifest}", text)
            self.assertIn("Freshness check: PENDING_UNTIL_MANIFEST_GENERATED", text)

            validation = subprocess.run(
                [PYTHON, "scripts/check_task_evidence.py", "--pr", str(pr_draft)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(validation.returncode, 0, validation.stderr)

    def test_archive_work_item_generates_notion_n8n_ready_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue = tmp_path / "issue.md"
            quality_report = tmp_path / "quality_gate.md"
            pr_draft = tmp_path / "pr_draft.md"
            archive = tmp_path / "archive.md"

            subprocess.run(
                [
                    PYTHON,
                    "scripts/create_linear_issue_draft.py",
                    "--title",
                    "Archive readiness",
                    "--summary",
                    "Verify archive summary generation.",
                    "--output",
                    str(issue),
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [
                    PYTHON,
                    "scripts/run_quality_gate.py",
                    "--issue",
                    str(issue),
                    "--pr",
                    "PR_TEMPLATE.md",
                    "--report",
                    str(quality_report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [
                    PYTHON,
                    "scripts/prepare_pr_draft.py",
                    "--issue",
                    str(issue),
                    "--quality-gate",
                    str(quality_report),
                    "--output",
                    str(pr_draft),
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )

            result = subprocess.run(
                [
                    PYTHON,
                    "scripts/archive_work_item.py",
                    "--issue",
                    str(issue),
                    "--pr",
                    str(pr_draft),
                    "--quality-gate",
                    str(quality_report),
                    "--output",
                    str(archive),
                    "--decision",
                    "PLACEHOLDER_HUMAN_MERGE_PENDING",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            text = archive.read_text(encoding="utf-8")
            self.assertIn("# Work Item Archive Summary", text)
            self.assertIn("Archive readiness", text)
            self.assertIn("PLACEHOLDER_NOT_CONNECTED", text)
            self.assertIn("PLACEHOLDER_HUMAN_MERGE_PENDING", text)
            self.assertIn("No external API calls were made", text)


if __name__ == "__main__":
    unittest.main()
