import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate_handoff.py"

VALID_HANDOFF = """# Developer To Evaluator Handoff

## Issue Authority

- Local issue draft: artifacts/example/linear_issue_draft.md
- Linear URL: https://linear.example/AI-1

## Developer Branch

- Branch: work/example-feature
- Base branch: main

## Changed Files

- scripts/example.py
- tests/test_example.py

## Commands Run

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run_quality_gate.py --report artifacts/example/quality_gate_report.md
```

## Quality Gate Report

- Report: artifacts/example/quality_gate_report.md
- Status: PASSED

## PR Draft

- Draft: artifacts/example/pr_draft.md

## Review Pack

- Pack: artifacts/example/review_pack.md

## Risks And Gaps

- None identified.

## Developer Stop Line

Developer stops here. Evaluator owns acceptance verdict. Human owns merge.
"""

TEMPLATE_HANDOFF = """# Developer To Evaluator Handoff

## Issue Authority

- Local issue draft: PLACEHOLDER_LOCAL_ISSUE_DRAFT
- Linear URL: PLACEHOLDER_MANUAL_LINEAR_URL

## Developer Branch

- Branch: work/PLACEHOLDER_SHORT_TASK_NAME
- Base branch: main

## Changed Files

- PLACEHOLDER_CHANGED_FILE

## Commands Run

```bash
PLACEHOLDER_COMMAND
```

## Quality Gate Report

- Report: PLACEHOLDER_QUALITY_GATE_REPORT
- Status: PLACEHOLDER_PENDING

## PR Draft

- Draft: PLACEHOLDER_PR_DRAFT

## Review Pack

- Pack: PLACEHOLDER_REVIEW_PACK

## Risks And Gaps

- PLACEHOLDER_RISK_OR_NONE

## Developer Stop Line

Developer stops here. Evaluator owns acceptance verdict. Human owns merge.
"""


class ValidateHandoffTests(unittest.TestCase):
    def run_validator(self, text, *extra_args):
        with tempfile.TemporaryDirectory() as tmp:
            handoff = Path(tmp) / "handoff.md"
            handoff.write_text(text, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(VALIDATOR), "--handoff", str(handoff), *extra_args],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            return result

    def test_complete_handoff_passes(self):
        result = self.run_validator(VALID_HANDOFF)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("handoff validation passed", result.stdout)

    def test_missing_quality_gate_fails(self):
        result = self.run_validator(VALID_HANDOFF.replace("## Quality Gate Report", "## Gate"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required section", result.stderr)

    def test_missing_developer_stop_line_fails(self):
        result = self.run_validator(VALID_HANDOFF.replace("Developer stops here", "Developer continues"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing explicit developer stop line", result.stderr)

    def test_placeholder_template_fails_as_completed_handoff(self):
        result = self.run_validator(TEMPLATE_HANDOFF)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unresolved placeholder", result.stderr)
        self.assertIn("pending status", result.stderr)

    def test_template_structure_can_be_checked_explicitly(self):
        result = self.run_validator(TEMPLATE_HANDOFF, "--allow-template")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
