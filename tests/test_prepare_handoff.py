import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARER = ROOT / "scripts" / "prepare_handoff.py"
VALIDATOR = ROOT / "scripts" / "validate_handoff.py"


class PrepareHandoffTests(unittest.TestCase):
    def make_inputs(self, tmp_path: Path):
        issue = tmp_path / "issue.md"
        quality = tmp_path / "quality_gate.md"
        pr = tmp_path / "pr.md"
        review = tmp_path / "review_pack.md"
        issue.write_text("# Linear Issue Draft: Example\n", encoding="utf-8")
        quality.write_text("# Quality Gate Report\n\nStatus: PASSED\n", encoding="utf-8")
        pr.write_text("# Pull Request\n", encoding="utf-8")
        review.write_text("# Review Pack\n", encoding="utf-8")
        return issue, quality, pr, review

    def test_prepares_completed_handoff_that_validator_accepts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue, quality, pr, review = self.make_inputs(tmp_path)
            handoff = tmp_path / "handoff.md"

            result = subprocess.run(
                [
                    sys.executable,
                    str(PREPARER),
                    "--issue",
                    str(issue),
                    "--branch",
                    "work/example",
                    "--base-branch",
                    "work/base",
                    "--changed-file",
                    "scripts/example.py",
                    "--command",
                    "python3 -m unittest discover -s tests -v",
                    "--quality-gate",
                    str(quality),
                    "--pr",
                    str(pr),
                    "--review-pack",
                    str(review),
                    "--risk",
                    "No known unresolved risk.",
                    "--output",
                    str(handoff),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            text = handoff.read_text(encoding="utf-8")
            self.assertIn("Branch: work/example", text)
            self.assertIn("Base branch: work/base", text)
            self.assertIn("scripts/example.py", text)
            self.assertIn("Status: PASSED", text)
            self.assertIn("Developer stops here", text)
            self.assertNotIn("PLACEHOLDER_", text)

            validation = subprocess.run(
                [sys.executable, str(VALIDATOR), "--handoff", str(handoff)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(validation.returncode, 0, validation.stderr)

    def test_refuses_missing_evidence_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            issue, quality, pr, review = self.make_inputs(tmp_path)
            handoff = tmp_path / "handoff.md"

            result = subprocess.run(
                [
                    sys.executable,
                    str(PREPARER),
                    "--issue",
                    str(issue),
                    "--branch",
                    "work/example",
                    "--changed-file",
                    "scripts/example.py",
                    "--command",
                    "python3 -m unittest discover -s tests -v",
                    "--quality-gate",
                    str(quality),
                    "--pr",
                    str(pr),
                    "--review-pack",
                    str(review.with_name("missing_review_pack.md")),
                    "--output",
                    str(handoff),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 2)
            self.assertIn("missing file", result.stderr)
            self.assertFalse(handoff.exists())


if __name__ == "__main__":
    unittest.main()
