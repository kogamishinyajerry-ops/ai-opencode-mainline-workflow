import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDITOR = ROOT / "scripts" / "audit_repo_readiness.py"


REQUIRED_FILES = [
    "AGENTS.md",
    "WORKFLOW.md",
    "README.md",
    ".github/workflows/ci.yml",
    "scripts/run_quality_gate.py",
    "scripts/prepare_handoff.py",
    "scripts/validate_handoff.py",
    "scripts/archive_work_item.py",
    "scripts/check_artifact_freshness.py",
    "scripts/write_artifact_manifest.py",
    "scripts/validate_artifact_bundle.py",
    "scripts/generate_worker_status.py",
    "scripts/project_liaison_agent.py",
    "scripts/generate_delivery_brief.py",
    "scripts/demo_red_event_scenario.py",
    "scripts/check_integrations.py",
    "scripts/serve_dashboard.py",
    "dashboard/index.html",
    "dashboard/app.js",
    "dashboard/styles.css",
    "HANDOFF_TEMPLATE.md",
    "docs/maturity-checklist.md",
    "docs/n8n-local-setup.md",
    "docs/project-tracking-control-panel.md",
]


def make_repo(root: Path, *, git: bool = True, missing: tuple[str, ...] = ()) -> None:
    if git:
        (root / ".git").mkdir()
    for directory in ["scripts", "tests", ".github/workflows", "docs", "dashboard"]:
        (root / directory).mkdir(parents=True, exist_ok=True)
    files = {
        "AGENTS.md": """# Agent Contract

This repository is local-only and does not call real external APIs.
No browser/RPA automation is allowed for subscription-only model tools.
Human merge is the only merge authority. Do not auto-merge pull requests.
Unavailable integrations must stay as PLACEHOLDER_NOT_CONNECTED.
Scripts use Python standard library only.
""",
        "WORKFLOW.md": """# Workflow

Linear -> Codex -> GitHub PR/CI -> Automated Quality Gate -> Human Merge -> Notion/n8n Archive

Stage 0 is a local-only skeleton. It does not provide Linear API issue creation,
GitHub API PR creation, Claude API review calls, browser/RPA automation,
Notion API writes, n8n webhook calls, or automatic merges.

After human merge, archive summaries can be copied manually. Future automation
must remain a documented connector candidate until explicitly connected.
""",
        "README.md": """# Workflow Skeleton

Current guarantees:
- Python standard library scripts only.
- Local Markdown artifacts only.
- No external API calls.
- No automatic merge.
- No browser/RPA automation.
- Honest PLACEHOLDER_NOT_CONNECTED integrations only.
""",
        ".github/workflows/ci.yml": """name: CI
on: [push, pull_request]
jobs:
  local-checks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python scripts/run_quality_gate.py --report quality_gate_report.md
""",
        "scripts/run_quality_gate.py": """#!/usr/bin/env python3
import argparse
import subprocess
import sys


def main() -> int:
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
""",
        "scripts/prepare_handoff.py": """#!/usr/bin/env python3
from pathlib import Path


def prepare(output: str) -> None:
    Path(output).write_text("Developer stops here. Status: PASSED", encoding="utf-8")
""",
        "scripts/validate_handoff.py": """#!/usr/bin/env python3
from pathlib import Path

STOP_LINE = "Developer stops here. Evaluator owns acceptance verdict. Human owns merge."


def validate(path: str) -> bool:
    text = Path(path).read_text(encoding="utf-8")
    return STOP_LINE in text and "Quality Gate Report" in text and "Review Pack" in text
""",
        "scripts/archive_work_item.py": """#!/usr/bin/env python3
from pathlib import Path


def archive(output: str) -> None:
    Path(output).write_text("local archive summary for manual Notion/n8n handoff", encoding="utf-8")
""",
        "scripts/validate_artifact_bundle.py": """#!/usr/bin/env python3
from pathlib import Path


def validate(path: str) -> bool:
    return Path(path).is_file()
""",
        "scripts/write_artifact_manifest.py": """#!/usr/bin/env python3
from pathlib import Path


def write_manifest(output: str) -> None:
    Path(output).write_text("{}", encoding="utf-8")
""",
        "scripts/check_artifact_freshness.py": """#!/usr/bin/env python3
from pathlib import Path


def check_manifest(path: str) -> bool:
    return Path(path).is_file()
""",
        "scripts/generate_worker_status.py": """#!/usr/bin/env python3
import json
from pathlib import Path


def generate(output: str) -> None:
    Path(output).write_text(json.dumps({"local_only": True, "external_api_calls": "DISALLOWED_AND_NOT_USED"}), encoding="utf-8")
""",
        "scripts/check_integrations.py": """#!/usr/bin/env python3
import urllib.request


def check() -> str:
    return "read-only integration health check"
""",
        "scripts/project_liaison_agent.py": """#!/usr/bin/env python3
from pathlib import Path


def write_feedback(output: str) -> None:
    Path(output).write_text("LOCAL_ONLY feedback", encoding="utf-8")
""",
        "scripts/codex_job_runner.py": """#!/usr/bin/env python3
import subprocess


def command() -> list[str]:
    return ["codex", "exec", "-m", "gpt-5.4", "-c", "model_reasoning_effort=\\\"xhigh\\\""]
""",
        "scripts/generate_delivery_brief.py": """#!/usr/bin/env python3
from pathlib import Path


def write_brief(output: str) -> None:
    Path(output).write_text("LOCAL_ONLY delivery brief", encoding="utf-8")
""",
        "scripts/demo_red_event_scenario.py": """#!/usr/bin/env python3
from pathlib import Path


def write_demo(output: str) -> None:
    Path(output).write_text("LOCAL_ONLY red event demo", encoding="utf-8")
""",
        "scripts/serve_dashboard.py": """#!/usr/bin/env python3
import webbrowser


def open_local(url: str) -> None:
    webbrowser.open(url)
""",
        "dashboard/index.html": """<!doctype html>
<html><head><title>Worker Board</title></head><body>No external API calls.</body></html>
""",
        "dashboard/app.js": """const externalApiCalls = "DISALLOWED_AND_NOT_USED";
console.log(externalApiCalls);
""",
        "dashboard/styles.css": """body { font-family: monospace; }
""",
        "HANDOFF_TEMPLATE.md": """# Developer To Evaluator Handoff

## Issue Authority
## Developer Branch
## Changed Files
## Commands Run
## Quality Gate Report
## PR Draft
## Review Pack
## Risks And Gaps
## Developer Stop Line

Developer stops here. Evaluator owns acceptance verdict. Human owns merge.
""",
        "docs/maturity-checklist.md": """# Maturity Checklist

## Ready Now
- [x] Local Git repo exists.
- [x] Quality gate runner exists.
- [x] Scripts use Python standard library only.

## Manual Until Explicitly Connected
- [ ] Merge PRs.
- [ ] Copy archive summaries into Notion.

## Future Integration Candidates
- Linear issue creation from local draft.
- Notion archive write after human merge.

## Still Explicitly Out Of Scope
- Browser/RPA automation for Claude subscription.
- Automatic merge.
""",
        "docs/n8n-local-setup.md": """# n8n Local Setup

Local Docker setup is documented here.
""",
        "docs/project-tracking-control-panel.md": """# Project Tracking Control Panel

Project Liaison translates user feedback into local workflow intent.
""",
        "tests/test_placeholder.py": """import unittest


class PlaceholderTests(unittest.TestCase):
    def test_placeholder(self):
        self.assertTrue(True)
""",
    }
    for file_name, content in files.items():
        if file_name not in missing:
            (root / file_name).parent.mkdir(parents=True, exist_ok=True)
            (root / file_name).write_text(content, encoding="utf-8")
    if "scripts/" in missing:
        for path in (root / "scripts").glob("*"):
            path.unlink()
        (root / "scripts").rmdir()
    if "tests/" in missing:
        for path in (root / "tests").glob("*"):
            path.unlink()
        (root / "tests").rmdir()


class AuditRepoReadinessTests(unittest.TestCase):
    def run_auditor(self, repo: Path, report: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(AUDITOR),
                "--repo",
                str(repo),
                "--output",
                str(report),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

    def test_ready_repo_writes_deterministic_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)

            first = self.run_auditor(repo, report)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertTrue(report.exists())
            first_text = report.read_text(encoding="utf-8")
            second = self.run_auditor(repo, report)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertTrue(report.exists())
            second_text = report.read_text(encoding="utf-8")

            self.assertEqual(first_text, second_text)
            self.assertIn("Status: READY", first_text)
            self.assertIn("Git repository: present", first_text)
            self.assertIn("RR-SURFACE | PASS | AGENTS.md:1 | present file", first_text)
            self.assertIn("RR-LOCAL-ONLY | PASS | AGENTS.md:1", first_text)
            self.assertIn("RR-FORBIDDEN-AUTOMATION | PASS | scripts/run_quality_gate.py:1", first_text)
            self.assertIn("RR-NO-AUTO-MERGE | PASS | .github/workflows/ci.yml:1", first_text)
            self.assertIn("RR-PLACEHOLDER-HONESTY | PASS | README.md:1", first_text)
            self.assertIn("RR-STDLIB | PASS | scripts/archive_work_item.py:1", first_text)
            self.assertIn("RR-QUALITY-GATE | PASS | .github/workflows/ci.yml:1", first_text)
            self.assertIn("scripts/prepare_handoff.py | READY", first_text)
            self.assertIn("scripts/validate_artifact_bundle.py | READY", first_text)
            self.assertIn("scripts/write_artifact_manifest.py | READY", first_text)
            self.assertIn("scripts/check_artifact_freshness.py | READY", first_text)
            self.assertIn("scripts/generate_worker_status.py | READY", first_text)
            self.assertIn("scripts/check_integrations.py | READY", first_text)
            self.assertIn("scripts/serve_dashboard.py | READY", first_text)
            self.assertIn("dashboard/index.html | READY", first_text)
            self.assertIn("docs/n8n-local-setup.md | READY", first_text)
            self.assertIn("RR-HANDOFF | PASS | HANDOFF_TEMPLATE.md:1", first_text)
            self.assertIn("RR-READINESS-BOUNDARY | PASS | docs/maturity-checklist.md:1", first_text)
            self.assertIn("No external API calls were made.", first_text)
            self.assertFalse((repo / "readiness.md").exists())

    def test_missing_required_surfaces_report_needs_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo, missing=("WORKFLOW.md", "tests/"))

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 1)
            self.assertTrue(report.exists())
            text = report.read_text(encoding="utf-8")
            self.assertIn("Status: NEEDS_WORK", text)
            self.assertIn("RR-SURFACE | FAIL | WORKFLOW.md | missing file", text)
            self.assertIn("RR-SURFACE | FAIL | tests/ | missing directory", text)

    def test_non_git_repo_report_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo, git=False)

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 2)
            self.assertTrue(report.exists())
            text = report.read_text(encoding="utf-8")
            self.assertIn("Status: BLOCKED", text)
            self.assertIn("Git repository: missing", text)

    def test_external_api_and_non_stdlib_imports_fail_with_file_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)
            (repo / "scripts" / "call_api.py").write_text(
                "import requests\n\nrequests.get('https://api.example.test')\n",
                encoding="utf-8",
            )

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 1)
            text = report.read_text(encoding="utf-8")
            self.assertIn("RR-FORBIDDEN-AUTOMATION | FAIL | scripts/call_api.py:3", text)
            self.assertIn("external API or network call", text)
            self.assertIn("RR-STDLIB | FAIL | scripts/call_api.py:1", text)
            self.assertIn("non-stdlib import: requests", text)

    def test_explicit_deepseek_prototype_network_script_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)
            (repo / "scripts" / "serve_reading_personality.py").write_text(
                "import urllib.request\nimport webbrowser\n\n"
                "def call(url):\n"
                "    webbrowser.open('http://127.0.0.1:8891/')\n"
                "    return urllib.request.urlopen(url)\n",
                encoding="utf-8",
            )

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 0, report.read_text(encoding="utf-8"))

    def test_browser_rpa_and_auto_merge_paths_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)
            (repo / "scripts" / "browser_merge.py").write_text(
                "import pyautogui\nimport subprocess\n\n"
                "pyautogui.click(10, 10)\n"
                "subprocess.run(['gh', 'pr', 'merge', '--auto'], check=False)\n",
                encoding="utf-8",
            )

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 1)
            text = report.read_text(encoding="utf-8")
            self.assertIn("RR-FORBIDDEN-AUTOMATION | FAIL | scripts/browser_merge.py:4", text)
            self.assertIn("browser/RPA automation", text)
            self.assertIn("RR-NO-AUTO-MERGE | FAIL | scripts/browser_merge.py:5", text)
            self.assertIn("auto-merge command", text)

    def test_local_only_and_placeholder_honesty_claims_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)
            (repo / "README.md").write_text(
                "# Workflow Skeleton\n\n"
                "The Notion API integration is implemented and production ready.\n"
                "Claude browser automation ships completed reviews.\n",
                encoding="utf-8",
            )

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 1)
            text = report.read_text(encoding="utf-8")
            self.assertIn("RR-LOCAL-ONLY | FAIL | README.md:1", text)
            self.assertIn("missing local-first/no-external-write guarantee", text)
            self.assertIn("RR-PLACEHOLDER-HONESTY | FAIL | README.md:3", text)
            self.assertIn("external integration claimed as implemented", text)
            self.assertIn("RR-FORBIDDEN-AUTOMATION | FAIL | README.md:4", text)

    def test_quality_gate_handoff_and_readiness_boundary_failures_are_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)
            (repo / ".github" / "workflows" / "ci.yml").write_text(
                "name: CI\non: [push]\njobs:\n  noop:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n",
                encoding="utf-8",
            )
            (repo / "scripts" / "run_quality_gate.py").write_text(
                "#!/usr/bin/env python3\n\ndef main():\n    return 0\n",
                encoding="utf-8",
            )
            (repo / "HANDOFF_TEMPLATE.md").write_text(
                "# Handoff\n\nDeveloper accepts and can merge automatically.\n",
                encoding="utf-8",
            )
            (repo / "docs" / "maturity-checklist.md").write_text(
                "# Maturity Checklist\n\n## Ready Now\n- [x] Everything is connected.\n",
                encoding="utf-8",
            )

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 1)
            text = report.read_text(encoding="utf-8")
            self.assertIn("RR-QUALITY-GATE | FAIL | .github/workflows/ci.yml:1", text)
            self.assertIn("CI does not run scripts/run_quality_gate.py", text)
            self.assertIn("RR-QUALITY-GATE | FAIL | scripts/run_quality_gate.py:1", text)
            self.assertIn("quality gate does not run unittest discovery", text)
            self.assertIn("RR-HANDOFF | FAIL | HANDOFF_TEMPLATE.md:1", text)
            self.assertIn("missing Developer Stop Line", text)
            self.assertIn("RR-NO-AUTO-MERGE | FAIL | HANDOFF_TEMPLATE.md:3", text)
            self.assertIn("RR-READINESS-BOUNDARY | FAIL | docs/maturity-checklist.md:1", text)
            self.assertIn("missing manual/future/out-of-scope readiness boundaries", text)

    def test_scanner_marker_literals_do_not_count_as_forbidden_behavior(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            report = Path(tmp) / "readiness.md"
            make_repo(repo)
            (repo / "scripts" / "scanner.py").write_text(
                "FORBIDDEN = ('requests.', 'pyautogui.', 'gh pr merge', '--auto')\n",
                encoding="utf-8",
            )

            result = self.run_auditor(repo, report)

            self.assertEqual(result.returncode, 0, report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
