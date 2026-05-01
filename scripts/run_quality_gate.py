#!/usr/bin/env python3
"""Run the local automated quality gate.

The gate is deterministic and local-only. It compiles scripts, validates evidence
contracts, writes a Markdown report, and exits non-zero on failure. It does not
call external APIs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class StepResult:
    name: str
    command: str
    returncode: int
    stdout: str
    stderr: str

    @property
    def passed(self) -> bool:
        return self.returncode == 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run local quality gate checks.")
    parser.add_argument("--mode", default="template", choices=("template", "candidate"), help="Quality gate mode. Use candidate for real work-item acceptance artifacts.")
    parser.add_argument("--issue", default="LINEAR_ISSUE_TEMPLATE.md", help="Issue draft/template path.")
    parser.add_argument("--pr", default="PR_TEMPLATE.md", help="PR template/draft path.")
    parser.add_argument("--report", default="quality_gate_report.md", help="Markdown report output path.")
    parser.add_argument("--skip-py-compile", action="store_true", help="Skip Python script compilation.")
    parser.add_argument("--skip-tests", action="store_true", help="Skip unittest discovery. Useful when tests invoke this runner.")
    parser.add_argument("--handoff", help="Required in candidate mode: completed Developer-to-Evaluator handoff.")
    parser.add_argument("--review-pack", help="Required in candidate mode: generated review pack.")
    parser.add_argument("--manifest", help="Required in candidate mode: artifact manifest.")
    parser.add_argument("--expected-branch", help="Candidate bundle check: expected Developer branch.")
    parser.add_argument("--expected-commit", help="Candidate bundle check: expected commit prefix or full hash.")
    parser.add_argument("--pr-url", help="Candidate bundle check: GitHub PR URL when a PR exists.")
    return parser.parse_args()


def rel_or_abs(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def run_command(name: str, display_command: str, command: list[str], *, env: dict[str, str] | None = None) -> StepResult:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False, env=env)
    return StepResult(
        name=name,
        command=display_command,
        returncode=result.returncode,
        stdout=result.stdout.strip(),
        stderr=result.stderr.strip(),
    )


def compile_scripts_step() -> StepResult:
    scripts = sorted((ROOT / "scripts").glob("*.py"))
    command = [sys.executable, "-m", "py_compile", *[str(path) for path in scripts]]
    pycache_prefix = Path(tempfile.gettempdir()) / "ai-dev-mainline-workflow-pycache"
    pycache_prefix.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPYCACHEPREFIX"] = str(pycache_prefix)
    return run_command("Compile Python scripts", "python -m py_compile scripts/*.py", command, env=env)


def unit_tests_step() -> StepResult:
    return run_command(
        "Unit tests",
        "python -m unittest discover -s tests -v",
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
    )


def candidate_artifacts_step(issue: str, pr: str, handoff: str | None, review_pack: str | None, manifest: str | None) -> StepResult:
    errors: list[str] = []
    if Path(pr).name == "PR_TEMPLATE.md":
        errors.append("candidate mode cannot validate PR_TEMPLATE.md")
    if not handoff:
        errors.append("candidate mode requires --handoff")
    elif not Path(handoff).is_file():
        errors.append(f"candidate handoff is missing: {handoff}")
    if not review_pack:
        errors.append("candidate mode requires --review-pack")
    elif not Path(review_pack).is_file():
        errors.append(f"candidate review pack is missing: {review_pack}")
    if not manifest:
        errors.append("candidate mode requires --manifest")
    elif not Path(manifest).is_file():
        errors.append(f"candidate manifest is missing: {manifest}")
    for label, value in (("issue", issue), ("pr", pr)):
        if not Path(value).is_file():
            errors.append(f"candidate {label} artifact is missing: {value}")
    if errors:
        return StepResult(
            name="Candidate artifact requirements",
            command="candidate artifact validation",
            returncode=1,
            stdout="",
            stderr="\n".join(errors),
        )
    return StepResult(
        name="Candidate artifact requirements",
        command="candidate artifact validation",
        returncode=0,
        stdout="candidate artifacts are concrete and present",
        stderr="",
    )


def self_check_step() -> StepResult:
    return run_command(
        "Evidence validator self-check",
        "python scripts/check_task_evidence.py --self-check",
        [sys.executable, "scripts/check_task_evidence.py", "--self-check"],
    )


def template_validation_step(issue: str, pr: str, *, candidate: bool = False) -> StepResult:
    issue_path = Path(issue)
    pr_path = Path(pr)
    candidate_flag = " --candidate" if candidate else ""
    display = f"python scripts/check_task_evidence.py --issue {rel_or_abs(issue_path)} --pr {rel_or_abs(pr_path)}{candidate_flag}"
    command = [sys.executable, "scripts/check_task_evidence.py", "--issue", str(issue_path), "--pr", str(pr_path)]
    if candidate:
        command.append("--candidate")
    return run_command(
        "Issue and PR evidence validation",
        display,
        command,
    )


def handoff_validation_step(handoff: str) -> StepResult:
    handoff_path = Path(handoff)
    display = f"python scripts/validate_handoff.py --handoff {rel_or_abs(handoff_path)}"
    return run_command(
        "Validate completed handoff",
        display,
        [sys.executable, "scripts/validate_handoff.py", "--handoff", str(handoff_path)],
    )


def manifest_freshness_step(manifest: str) -> StepResult:
    manifest_path = Path(manifest)
    display = f"python scripts/check_artifact_freshness.py --manifest {rel_or_abs(manifest_path)} --ignore-role quality_gate"
    return run_command(
        "Manifest freshness",
        display,
        [
            sys.executable,
            "scripts/check_artifact_freshness.py",
            "--manifest",
            str(manifest_path),
            "--ignore-role",
            "quality_gate",
        ],
    )


def load_bundle_validator():
    module_path = ROOT / "scripts" / "validate_artifact_bundle.py"
    spec = importlib.util.spec_from_file_location("validate_artifact_bundle", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load validate_artifact_bundle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def artifact_bundle_validation_step(args: argparse.Namespace, current_results: list[StepResult]) -> StepResult:
    command_parts = [
        "python scripts/validate_artifact_bundle.py",
        "--issue",
        rel_or_abs(Path(args.issue)),
        "--pr",
        rel_or_abs(Path(args.pr)),
        "--quality-gate",
        rel_or_abs(Path(args.report)),
        "--handoff",
        rel_or_abs(Path(args.handoff or "")),
        "--review-pack",
        rel_or_abs(Path(args.review_pack or "")),
    ]
    if args.manifest:
        command_parts.extend(["--manifest", rel_or_abs(Path(args.manifest))])
    if args.expected_branch:
        command_parts.extend(["--expected-branch", args.expected_branch])
    if args.expected_commit:
        command_parts.extend(["--expected-commit", args.expected_commit])
    if args.pr_url:
        command_parts.extend(["--pr-url", args.pr_url])
    try:
        bundle = load_bundle_validator()
        bundle_args = argparse.Namespace(
            issue=args.issue,
            pr=args.pr,
            quality_gate=args.report,
            handoff=args.handoff,
            review_pack=args.review_pack,
            expected_branch=args.expected_branch,
            expected_commit=args.expected_commit,
            manifest=args.manifest,
            manifest_git_head=None,
            pr_url=args.pr_url,
        )
        issue_text = bundle.read_required(args.issue)
        pr_text = bundle.read_required(args.pr)
        handoff_text = bundle.read_required(args.handoff)
        review_text = bundle.read_required(args.review_pack)
        bundle_args.manifest_git_head = bundle.manifest_git_head(args.manifest)
        quality_text = build_report(current_results, mode=args.mode)
        errors = bundle.validate_bundle(bundle_args, issue_text, pr_text, quality_text, handoff_text, review_text)
    except Exception as exc:  # pragma: no cover - exercised through error text in integration tests
        errors = [str(exc)]
    if errors:
        return StepResult(
            name="Artifact bundle validation",
            command=" ".join(command_parts),
            returncode=1,
            stdout="",
            stderr="\n".join(f"- {error}" for error in errors),
        )
    return StepResult(
        name="Artifact bundle validation",
        command=" ".join(command_parts),
        returncode=0,
        stdout="artifact bundle validation passed",
        stderr="",
    )


def fenced(value: str) -> str:
    return value if value else "(no output)"


def build_report(results: list[StepResult], mode: str = "template") -> str:
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    passed = all(result.passed for result in results)
    status = "PASSED" if passed else "FAILED"
    parts = [
        "# Quality Gate Report",
        "",
        f"Generated at: {generated_at}",
        f"Status: {status}",
        f"Mode: {mode}",
        "",
        "No external API calls were made.",
        "",
        "## Checks",
        "",
    ]
    for result in results:
        check_status = "PASSED" if result.passed else "FAILED"
        parts.extend(
            [
                f"### {result.name}",
                "",
                f"- Status: {check_status}",
                f"- Exit code: {result.returncode}",
                f"- Command: `{result.command}`",
                "",
                "Stdout:",
                "",
                "```text",
                fenced(result.stdout),
                "```",
                "",
                "Stderr:",
                "",
                "```text",
                fenced(result.stderr),
                "```",
                "",
            ]
        )
    return "\n".join(parts)


def main() -> int:
    args = parse_args()
    results: list[StepResult] = []
    if args.mode == "candidate":
        results.append(candidate_artifacts_step(args.issue, args.pr, args.handoff, args.review_pack, args.manifest))
        if args.handoff:
            results.append(handoff_validation_step(args.handoff))
    if not args.skip_py_compile:
        results.append(compile_scripts_step())
    if not args.skip_tests:
        results.append(unit_tests_step())
    results.append(self_check_step())
    results.append(template_validation_step(args.issue, args.pr, candidate=args.mode == "candidate"))
    if args.mode == "candidate":
        if args.handoff and args.review_pack:
            results.append(artifact_bundle_validation_step(args, results))
        if args.manifest:
            results.append(manifest_freshness_step(args.manifest))

    report_path = Path(args.report)
    if report_path.exists() and report_path.is_dir():
        print(f"error: report path is a directory: {report_path}", file=sys.stderr)
        return 2
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(build_report(results, mode=args.mode), encoding="utf-8")

    failed = [result for result in results if not result.passed]
    if failed:
        print(f"quality gate failed; report written to {report_path}", file=sys.stderr)
        for result in failed:
            print(f"- {result.name}: exit {result.returncode}", file=sys.stderr)
        return 1

    print(f"quality gate passed; report written to {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
