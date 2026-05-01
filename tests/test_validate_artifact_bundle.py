import subprocess
import sys
import tempfile
import unittest
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate_artifact_bundle.py"

ISSUE = """# Linear Issue Draft: Example

## Task Authority

- Status: LOCAL_DRAFT_ONLY

## Problem

Example.

## Scope

Out of scope:

- Real external API calls.

## Acceptance Criteria

- [ ] Works.

## Evidence Required

- Commands run: `python3 -m unittest discover -s tests -v`

## Quality Gate

- Human merge decision: REQUIRED
"""

PR_DRAFT = """# Pull Request

## Summary

Example PR.

## Task Link

- Local issue draft: {issue}

## Scope

In scope:

- Example concrete scope.

Out of scope:

- Real external API calls.
- Automatic merge.

## Developer Agent Evidence

- Developer branch: work/example
- Handoff: {handoff}

## Evidence

Commands run:

```bash
python3 scripts/run_quality_gate.py --issue {issue} --pr {pr} --report {quality}
```

Output summary:

```text
Quality gate status: PASSED
```

## Quality Gate

- Evidence validation: PASSED

## Evaluator Verdict

- Verdict: ACCEPT_WITH_NOTES

## Human Merge Decision

- Decision: REQUIRED

## Merge Policy

No automation in this repository may merge it.
"""

QUALITY = """# Quality Gate Report

Status: PASSED
Mode: candidate

## Checks

### Candidate artifact requirements

- Status: PASSED

### Validate completed handoff

- Status: PASSED

### Issue and PR evidence validation

- Status: PASSED
- Command: `python scripts/check_task_evidence.py --issue {issue} --pr {pr}`
"""

HANDOFF = """# Developer To Evaluator Handoff

## Issue Authority

- Local issue draft: {issue}
- Linear URL: LOCAL_ONLY_NO_LINEAR_URL

## Developer Branch

- Branch: work/example
- Base branch: work/base

## Changed Files

- scripts/example.py

## Commands Run

```bash
python3 scripts/run_quality_gate.py --issue {issue} --pr {pr} --report {quality}
```

## Quality Gate Report

- Report: {quality}
- Status: PASSED

## PR Draft

- Draft: {pr}

## Review Pack

- Pack: {review}

## Risks And Gaps

- GitHub PR #99 is opened as a draft; human merge remains required.

## Developer Stop Line

Developer stops here. Evaluator owns acceptance verdict. Human owns merge.
"""

REVIEW = """# Review Pack

## Local Git Metadata

- Branch: `work/example`
- Last commit: `abc1234 feat: example`
- Working tree status:

```text
PLACEHOLDER_EMPTY_GIT_OUTPUT
```
"""


class ValidateArtifactBundleTests(unittest.TestCase):
    def write_bundle(self, tmp_path: Path, *, stale_pr=False, stale_handoff=False, stale_review=False):
        issue = tmp_path / "issue.md"
        pr = tmp_path / "pr.md"
        quality = tmp_path / "quality.md"
        handoff = tmp_path / "handoff.md"
        review = tmp_path / "review.md"
        issue.write_text(ISSUE, encoding="utf-8")
        pr_for_quality = "PR_TEMPLATE.md" if stale_pr else str(pr)
        handoff_risk = "GitHub PR is not opened until evaluator review confirms the handoff is reviewable." if stale_handoff else "GitHub PR #99 is opened as a draft; human merge remains required."
        review_commit = "old9999 feat: stale" if stale_review else "abc1234 feat: example"
        pr.write_text(PR_DRAFT.format(issue=issue, pr=pr, quality=quality, handoff=handoff), encoding="utf-8")
        quality.write_text(QUALITY.format(issue=issue, pr=pr_for_quality), encoding="utf-8")
        handoff.write_text(HANDOFF.format(issue=issue, pr=pr, quality=quality, review=review).replace("GitHub PR #99 is opened as a draft; human merge remains required.", handoff_risk), encoding="utf-8")
        review.write_text(REVIEW.replace("abc1234 feat: example", review_commit), encoding="utf-8")
        return issue, pr, quality, handoff, review

    def run_validator(self, *args):
        return subprocess.run([sys.executable, str(VALIDATOR), *args], cwd=ROOT, capture_output=True, text=True)

    def test_complete_bundle_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp))
            result = self.run_validator(
                "--issue", str(issue),
                "--pr", str(pr),
                "--quality-gate", str(quality),
                "--handoff", str(handoff),
                "--review-pack", str(review),
                "--expected-branch", "work/example",
                "--expected-commit", "abc1234",
                "--pr-url", "https://github.example/pull/99",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("artifact bundle validation passed", result.stdout)

    def test_quality_gate_must_validate_actual_pr_draft(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp), stale_pr=True)
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("quality gate did not validate submitted PR draft", result.stderr)

    def test_handoff_must_not_claim_pr_unopened_when_pr_url_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp), stale_handoff=True)
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review), "--pr-url", "https://github.example/pull/99")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("handoff says PR is not opened", result.stderr)

    def test_review_pack_commit_must_match_expected_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp), stale_review=True)
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review), "--expected-commit", "abc1234")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("review pack commit does not match expected commit", result.stderr)

    def test_manifest_git_head_binds_review_pack_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp))
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text(json.dumps({"git_head": "abc1234deadbeef"}), encoding="utf-8")
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review), "--manifest", str(manifest))
            self.assertEqual(result.returncode, 0, result.stderr)

            review.write_text(REVIEW.replace("abc1234 feat: example", "old9999 feat: stale"), encoding="utf-8")
            stale = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review), "--manifest", str(manifest))
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn("review pack commit does not match manifest git_head", stale.stderr)

    def test_template_mode_quality_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp))
            quality.write_text(quality.read_text(encoding="utf-8").replace("Mode: candidate", "Mode: template"), encoding="utf-8")
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("quality gate report is not candidate mode", result.stderr)

    def test_failed_subcheck_in_quality_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp))
            quality.write_text(quality.read_text(encoding="utf-8").replace("- Status: PASSED", "- Status: FAILED", 1), encoding="utf-8")
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("quality gate report contains failed status", result.stderr)

    def test_missing_candidate_steps_in_quality_report_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue, pr, quality, handoff, review = self.write_bundle(Path(tmp))
            quality.write_text(quality.read_text(encoding="utf-8").replace("### Candidate artifact requirements", "### Removed"), encoding="utf-8")
            result = self.run_validator("--issue", str(issue), "--pr", str(pr), "--quality-gate", str(quality), "--handoff", str(handoff), "--review-pack", str(review))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("quality gate report missing candidate artifact requirements", result.stderr)


if __name__ == "__main__":
    unittest.main()
