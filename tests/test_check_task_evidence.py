import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts" / "check_task_evidence.py"


ISSUE_BASE = """# Linear Issue Draft: Candidate

## Task Authority

- Status: LOCAL_DRAFT_ONLY
- Linear URL: PLACEHOLDER_MANUAL_PASTE_AFTER_CREATION

## Problem

Candidate problem.

## Scope

In scope:

- Concrete implementation scope.

Out of scope:

- Real external API calls.

## Acceptance Criteria

- [ ] Candidate gate passes.

## Evidence Required

- Commands run:
  - `python3 scripts/run_quality_gate.py --mode candidate`
- Output summary:
  - `candidate quality gate passed`
- Files changed:
  - `scripts/example.py`
- Known risks:
  - `No known unresolved risk.`

## Quality Gate

- CI status: PLACEHOLDER_PENDING_UNTIL_GITHUB_ACTIONS_RUNS
- Evidence validation: PASSED
- Scope boundary check: PASSED
- Placeholder honesty check: PASSED
- Human merge decision: REQUIRED
"""

PR_BASE = """# Pull Request

## Summary

Candidate PR.

## Task Link

- Linear issue: PLACEHOLDER_MANUAL_LINEAR_URL
- Local issue draft: issue.md

## Scope

Out of scope:

- Real external API calls.
- Automatic merge.

## Developer Agent Evidence

- Developer branch: work/candidate
- Handoff: artifacts/candidate/handoff.md
- Review pack: artifacts/candidate/review_pack.md
- Artifact manifest: artifacts/candidate/manifest.json
- Freshness check: FRESH

## Evidence

Commands run:

```bash
python3 scripts/run_quality_gate.py --mode candidate
```

## Quality Gate

- CI status: PLACEHOLDER_PENDING_UNTIL_GITHUB_ACTIONS_RUNS
- Evidence validation: PASSED
- Scope boundary check: PASSED
- Placeholder honesty check: PASSED

## Evaluator Verdict

- Verdict: PLACEHOLDER_EVALUATOR_VERDICT_PENDING
- Rationale: PLACEHOLDER_EVALUATOR_RATIONALE_PENDING

## Human Merge Decision

- Decision: REQUIRED

## Merge Policy

This PR must be merged manually by a human. No automation may merge it.
"""


class CheckTaskEvidenceTests(unittest.TestCase):
    def run_checker(self, issue: Path, pr: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECKER), "--issue", str(issue), "--pr", str(pr), *extra],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

    def test_candidate_mode_allows_only_downstream_external_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue = Path(tmp) / "issue.md"
            pr = Path(tmp) / "pr.md"
            issue.write_text(ISSUE_BASE, encoding="utf-8")
            pr.write_text(PR_BASE, encoding="utf-8")

            result = self.run_checker(issue, pr, "--candidate")

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_candidate_mode_rejects_unresolved_work_item_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            issue = Path(tmp) / "issue.md"
            pr = Path(tmp) / "pr.md"
            issue.write_text(ISSUE_BASE.replace("Concrete implementation scope.", "PLACEHOLDER_IN_SCOPE_CHANGE"), encoding="utf-8")
            pr.write_text(PR_BASE, encoding="utf-8")

            result = self.run_checker(issue, pr, "--candidate")

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("PLACEHOLDER_IN_SCOPE_CHANGE", result.stderr)


if __name__ == "__main__":
    unittest.main()
