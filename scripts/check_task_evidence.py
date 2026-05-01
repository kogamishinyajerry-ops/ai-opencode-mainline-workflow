#!/usr/bin/env python3
"""Validate local task evidence sections.

This script reads local Markdown only. It does not call external APIs.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ISSUE_REQUIRED_SECTIONS = (
    "## Task Authority",
    "## Problem",
    "## Scope",
    "## Acceptance Criteria",
    "## Evidence Required",
    "## Quality Gate",
)

PR_REQUIRED_SECTIONS = (
    "## Summary",
    "## Task Link",
    "## Scope",
    "## Developer Agent Evidence",
    "## Evidence",
    "## Quality Gate",
    "## Evaluator Verdict",
    "## Human Merge Decision",
    "## Merge Policy",
)

FORBIDDEN_CLAIMS = (
    "auto merge enabled",
    "automatically merge",
    "linear api connected",
    "notion api connected",
    "n8n webhook connected",
    "claude api connected",
    "deepseek api connected",
    "browser automation connected",
    "rpa automation connected",
)

ALLOWED_CANDIDATE_PLACEHOLDERS = {
    "PLACEHOLDER_MANUAL_LINEAR_URL",
    "PLACEHOLDER_MANUAL_PASTE_AFTER_CREATION",
    "PLACEHOLDER_PENDING_UNTIL_GITHUB_ACTIONS_RUNS",
    "PLACEHOLDER_EVALUATOR_VERDICT_PENDING",
    "PLACEHOLDER_EVALUATOR_RATIONALE_PENDING",
    "PLACEHOLDER_HUMAN_MERGE_PENDING",
    "PLACEHOLDER_HUMAN_MERGE_DECISION_PENDING",
    "PLACEHOLDER_MANUAL_GITHUB_PR_URL",
    "PLACEHOLDER_NOT_CONNECTED",
    "PLACEHOLDER_NOT_REQUIRED",
}

PLACEHOLDER_PATTERN = re.compile(r"\b(?:PLACEHOLDER|PENDING_UNTIL)[A-Z0-9_]*\b")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate local issue and PR evidence Markdown.")
    parser.add_argument("--issue", help="Local Linear issue draft Markdown path.")
    parser.add_argument("--pr", help="PR Markdown/template path.")
    parser.add_argument("--candidate", action="store_true", help="Reject unresolved work-item placeholders for candidate artifacts.")
    parser.add_argument("--self-check", action="store_true", help="Run built-in validation sample for CI.")
    return parser.parse_args()


def read_text(path: str) -> str:
    file_path = Path(path)
    if not file_path.exists():
        raise ValueError(f"missing file: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"not a file: {file_path}")
    return file_path.read_text(encoding="utf-8")


def validate_sections(name: str, text: str, required_sections: tuple[str, ...]) -> list[str]:
    errors: list[str] = []
    for section in required_sections:
        if section not in text:
            errors.append(f"{name}: missing required section {section!r}")
    lowered = text.lower()
    for claim in FORBIDDEN_CLAIMS:
        if claim in lowered:
            errors.append(f"{name}: contains forbidden integration claim {claim!r}")
    if "Human merge" not in text and "human" not in lowered:
        errors.append(f"{name}: missing human merge gate language")
    if "Quality Gate" not in text:
        errors.append(f"{name}: missing quality gate language")
    if "PLACEHOLDER" in text and "placeholder" not in lowered:
        errors.append(f"{name}: placeholders are present but not described honestly")
    return errors


def validate_candidate_placeholders(name: str, text: str) -> list[str]:
    tokens = sorted(set(PLACEHOLDER_PATTERN.findall(text)))
    unresolved = [token for token in tokens if token not in ALLOWED_CANDIDATE_PLACEHOLDERS]
    if not unresolved:
        return []
    return [
        f"{name}: unresolved candidate placeholder {token!r}; replace it with concrete evidence before candidate quality gate"
        for token in unresolved
    ]


def validate_issue_text(text: str, *, candidate: bool = False) -> list[str]:
    errors = validate_sections("issue", text, ISSUE_REQUIRED_SECTIONS)
    if "LOCAL_DRAFT_ONLY" not in text:
        errors.append("issue: missing LOCAL_DRAFT_ONLY status")
    if "No external API" not in text and "external API calls" not in text:
        errors.append("issue: missing no-external-API boundary")
    if candidate:
        errors.extend(validate_candidate_placeholders("issue", text))
    return errors


def validate_pr_text(text: str, *, candidate: bool = False) -> list[str]:
    errors = validate_sections("pr", text, PR_REQUIRED_SECTIONS)
    if "No automation" not in text and "No script" not in text:
        errors.append("pr: missing no-auto-merge automation boundary")
    if candidate:
        errors.extend(validate_candidate_placeholders("pr", text))
    return errors


def run_self_check() -> list[str]:
    issue_sample = """# Linear Issue Draft: Sample

## Task Authority

- Status: LOCAL_DRAFT_ONLY

## Problem

Sample problem.

## Scope

Out of scope:

- Real external API calls.

## Acceptance Criteria

- [ ] Sample criterion.

## Evidence Required

- Commands run: `python -m py_compile scripts/*.py`

## Quality Gate

- Quality Gate: PLACEHOLDER_PENDING
- Human merge decision: REQUIRED
"""
    pr_sample = """# Pull Request

## Summary

Sample summary.

## Task Link

- Linear issue: PLACEHOLDER_MANUAL_LINEAR_URL

## Scope

Out of scope: automatic merge.

## Developer Agent Evidence

- Developer branch: work/sample
- Handoff: artifacts/sample/handoff.md

## Evidence

Commands run: `python scripts/check_task_evidence.py --self-check`

## Quality Gate

- Quality Gate: PLACEHOLDER_PENDING

## Evaluator Verdict

- Verdict: PLACEHOLDER_EVALUATOR_VERDICT_PENDING

## Human Merge Decision

- Decision: REQUIRED

## Merge Policy

This PR must be merged manually by a human. No automation may merge it.
"""
    return validate_issue_text(issue_sample) + validate_pr_text(pr_sample)


def main() -> int:
    args = parse_args()
    errors: list[str] = []

    if args.self_check:
        errors.extend(run_self_check())
    else:
        if not args.issue and not args.pr:
            print("error: pass --self-check or at least one of --issue/--pr", file=sys.stderr)
            return 2
        if args.issue:
            try:
                errors.extend(validate_issue_text(read_text(args.issue), candidate=args.candidate))
            except ValueError as exc:
                errors.append(str(exc))
        if args.pr:
            try:
                errors.extend(validate_pr_text(read_text(args.pr), candidate=args.candidate))
            except ValueError as exc:
                errors.append(str(exc))

    if errors:
        print("task evidence check failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("task evidence check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
