import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "run_quality_gate.py"
MANIFEST_WRITER = ROOT / "scripts" / "write_artifact_manifest.py"


def write_candidate_bundle(tmp_path: Path, *, stale_pr_reference: bool = False):
    issue = tmp_path / "issue.md"
    pr = tmp_path / "pr.md"
    report = tmp_path / "quality_gate_report.md"
    handoff = tmp_path / "handoff.md"
    review = tmp_path / "review_pack.md"
    manifest = tmp_path / "manifest.json"
    issue.write_text(
        """# Linear Issue Draft: Candidate Example

## Task Authority

- Status: LOCAL_DRAFT_ONLY

## Problem

Example candidate task.

## Scope

Out of scope:

- Real external API calls.

## Acceptance Criteria

- [ ] Candidate quality gate passes.

## Evidence Required

- Commands run: `python3 scripts/run_quality_gate.py --mode candidate`

## Quality Gate

- Human merge decision: REQUIRED
""",
        encoding="utf-8",
    )
    issue_for_pr = tmp_path / "other_issue.md" if stale_pr_reference else issue
    pr.write_text(
        f"""# Pull Request

## Summary

Candidate PR.

## Task Link

- Local issue draft: {issue_for_pr}

## Scope

Out of scope:

- Real external API calls.
- Automatic merge.

## Developer Agent Evidence

- Developer branch: work/candidate
- Handoff: {handoff}

## Evidence

Commands run:

```bash
python3 scripts/run_quality_gate.py --mode candidate --issue {issue_for_pr} --pr {pr} --handoff {handoff} --review-pack {review} --manifest {manifest} --report {report}
```

## Quality Gate

- Evidence validation: PASSED

## Evaluator Verdict

- Verdict: PLACEHOLDER_EVALUATOR_VERDICT_PENDING

## Human Merge Decision

- Decision: REQUIRED

## Merge Policy

This PR must be merged manually by a human. No automation may merge it.
""",
        encoding="utf-8",
    )
    report.write_text("# Quality Gate Report\n\nStatus: PASSED\nMode: candidate\n", encoding="utf-8")
    handoff.write_text(
        f"""# Developer To Evaluator Handoff

## Issue Authority

- Local issue draft: {issue}
- Linear URL: LOCAL_ONLY_NO_LINEAR_URL

## Developer Branch

- Branch: work/candidate
- Base branch: main

## Changed Files

- scripts/example.py

## Commands Run

```bash
python3 scripts/run_quality_gate.py --mode candidate --issue {issue} --pr {pr} --handoff {handoff} --review-pack {review} --manifest {manifest} --report {report}
```

## Quality Gate Report

- Report: {report}
- Status: PASSED

## PR Draft

- Draft: {pr}

## Review Pack

- Pack: {review}

## Risks And Gaps

- No known unresolved risk.

## Developer Stop Line

Developer stops here. Evaluator owns acceptance verdict. Human owns merge.
""",
        encoding="utf-8",
    )
    review.write_text(
        """# Review Pack

## Local Git Metadata

- Branch: `work/candidate`
- Last commit: `abc1234 feat: candidate`
""",
        encoding="utf-8",
    )
    subprocess.run(
        [
            sys.executable,
            str(MANIFEST_WRITER),
            "--output",
            str(manifest),
            "--work-item",
            "candidate",
            "--issue",
            str(issue),
            "--pr",
            str(pr),
            "--quality-gate",
            str(report),
            "--handoff",
            str(handoff),
            "--review-pack",
            str(review),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return issue, pr, report, handoff, review, manifest


class RunQualityGateTests(unittest.TestCase):
    def test_quality_gate_passes_and_writes_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality_gate_report.md"
            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--issue",
                    str(ROOT / "LINEAR_ISSUE_TEMPLATE.md"),
                    "--pr",
                    str(ROOT / "PR_TEMPLATE.md"),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(report.exists())
            text = report.read_text(encoding="utf-8")
            self.assertIn("Status: PASSED", text)
            self.assertIn("No external API calls were made", text)
            self.assertIn("check_task_evidence.py --self-check", text)

    def test_quality_gate_fails_for_incomplete_issue_and_writes_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue = Path(tmp) / "bad_issue.md"
            report = Path(tmp) / "quality_gate_report.md"
            issue.write_text("# Linear Issue Draft: Missing Evidence\n", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--issue",
                    str(issue),
                    "--pr",
                    str(ROOT / "PR_TEMPLATE.md"),
                    "--report",
                    str(report),
                    "--skip-py-compile",
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(report.exists())
            text = report.read_text(encoding="utf-8")
            self.assertIn("Status: FAILED", text)
            self.assertIn("missing required section", text)

    def test_candidate_mode_rejects_template_pr_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality_gate_report.md"
            handoff = Path(tmp) / "handoff.md"
            review = Path(tmp) / "review.md"
            handoff.write_text("Developer stops here.\n## Quality Gate Report\n- Status: PASSED\n", encoding="utf-8")
            review.write_text("# Review Pack\n", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--mode",
                    "candidate",
                    "--issue",
                    str(ROOT / "LINEAR_ISSUE_TEMPLATE.md"),
                    "--pr",
                    "PR_TEMPLATE.md",
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            text = report.read_text(encoding="utf-8")
            self.assertIn("Mode: candidate", text)
            self.assertIn("candidate mode cannot validate PR_TEMPLATE.md", text)

    def test_candidate_mode_requires_handoff_and_review_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality_gate_report.md"
            pr = Path(tmp) / "pr.md"
            pr.write_text((ROOT / "PR_TEMPLATE.md").read_text(encoding="utf-8"), encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--mode",
                    "candidate",
                    "--issue",
                    str(ROOT / "LINEAR_ISSUE_TEMPLATE.md"),
                    "--pr",
                    str(pr),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            text = report.read_text(encoding="utf-8")
            self.assertIn("candidate mode requires --handoff", text)
            self.assertIn("candidate mode requires --review-pack", text)
            self.assertIn("candidate mode requires --manifest", text)

    def test_candidate_mode_validates_completed_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "quality_gate_report.md"
            pr = Path(tmp) / "pr.md"
            handoff = Path(tmp) / "handoff.md"
            review = Path(tmp) / "review.md"
            pr.write_text((ROOT / "PR_TEMPLATE.md").read_text(encoding="utf-8"), encoding="utf-8")
            handoff.write_text("# Handoff\n\nDeveloper stops here.\n", encoding="utf-8")
            review.write_text("# Review Pack\n", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--mode",
                    "candidate",
                    "--issue",
                    str(ROOT / "LINEAR_ISSUE_TEMPLATE.md"),
                    "--pr",
                    str(pr),
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review),
                    "--manifest",
                    str(Path(tmp) / "manifest.json"),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            text = report.read_text(encoding="utf-8")
            self.assertIn("Validate completed handoff", text)
            self.assertIn("missing required section", text)

    def test_candidate_mode_runs_bundle_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, report, handoff, review, manifest = write_candidate_bundle(Path(tmp), stale_pr_reference=True)

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--mode",
                    "candidate",
                    "--issue",
                    str(issue),
                    "--pr",
                    str(pr),
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review),
                    "--manifest",
                    str(manifest),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            text = report.read_text(encoding="utf-8")
            self.assertIn("Artifact bundle validation", text)
            self.assertIn("PR draft does not reference submitted issue draft", text)

    def test_candidate_mode_runs_manifest_freshness(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, report, handoff, review, manifest = write_candidate_bundle(Path(tmp))
            pr.write_text(pr.read_text(encoding="utf-8") + "\nStale edit after manifest.\n", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--mode",
                    "candidate",
                    "--issue",
                    str(issue),
                    "--pr",
                    str(pr),
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review),
                    "--manifest",
                    str(manifest),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            text = report.read_text(encoding="utf-8")
            self.assertIn("Manifest freshness", text)
            self.assertIn("hash mismatch for pr", text)

    def test_candidate_mode_rejects_unresolved_issue_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, report, handoff, review, manifest = write_candidate_bundle(Path(tmp))
            issue.write_text(
                issue.read_text(encoding="utf-8").replace("Example candidate task.", "PLACEHOLDER_PROBLEM_STATEMENT"),
                encoding="utf-8",
            )

            result = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--mode",
                    "candidate",
                    "--issue",
                    str(issue),
                    "--pr",
                    str(pr),
                    "--handoff",
                    str(handoff),
                    "--review-pack",
                    str(review),
                    "--manifest",
                    str(manifest),
                    "--report",
                    str(report),
                    "--skip-tests",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            text = report.read_text(encoding="utf-8")
            self.assertIn("unresolved candidate placeholder", text)
            self.assertIn("PLACEHOLDER_PROBLEM_STATEMENT", text)


if __name__ == "__main__":
    unittest.main()
