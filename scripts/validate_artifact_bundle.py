#!/usr/bin/env python3
"""Validate consistency across local workflow artifacts.

This script is local-only. It reads Markdown artifacts, checks that evidence
references the submitted files, and exits non-zero on stale or inconsistent data.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate local workflow artifact bundle consistency.")
    parser.add_argument("--issue", required=True, help="Local issue draft path.")
    parser.add_argument("--pr", required=True, help="Local PR draft path.")
    parser.add_argument("--quality-gate", required=True, help="Quality gate report path.")
    parser.add_argument("--handoff", required=True, help="Developer-to-evaluator handoff path.")
    parser.add_argument("--review-pack", required=True, help="Review pack path.")
    parser.add_argument("--expected-branch", help="Expected Developer branch name.")
    parser.add_argument("--expected-commit", help="Expected commit prefix or full hash in review pack.")
    parser.add_argument("--manifest", help="Artifact manifest path. Used to bind review pack commit to manifest git_head when --expected-commit is omitted.")
    parser.add_argument("--pr-url", help="GitHub PR URL when a PR exists.")
    return parser.parse_args()


def read_required(path: str) -> str:
    file_path = Path(path)
    if not file_path.exists():
        raise ValueError(f"missing file: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"not a file: {file_path}")
    return file_path.read_text(encoding="utf-8")


def equivalent_path_present(text: str, path: str) -> bool:
    target = str(Path(path))
    resolved = str(Path(path).resolve())
    return target in text or resolved in text


def review_pack_commit(review_text: str) -> str | None:
    match = re.search(r"Last commit:\s*`([^`]+)`", review_text)
    if not match:
        return None
    return match.group(1).strip()


def commit_token(commit_line: str) -> str:
    return commit_line.split(maxsplit=1)[0].strip()


def commits_match(actual_line: str | None, expected: str | None) -> bool:
    if not actual_line or not expected:
        return False
    actual = commit_token(actual_line)
    expected = expected.strip()
    return actual.startswith(expected) or expected.startswith(actual)


def manifest_git_head(path: str | None) -> str | None:
    if not path:
        return None
    manifest_path = Path(path)
    if not manifest_path.exists() or not manifest_path.is_file():
        raise ValueError(f"missing manifest: {manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid manifest json: {exc}") from exc
    head = data.get("git_head")
    if not isinstance(head, str) or not head.strip():
        raise ValueError("manifest missing git_head")
    return head.strip()


def validate_quality_report(text: str) -> list[str]:
    errors: list[str] = []
    lines = [line.strip() for line in text.splitlines()]
    if "Status: PASSED" not in lines:
        errors.append("quality gate status is not PASSED")
    if "Mode: candidate" not in lines:
        errors.append("quality gate report is not candidate mode")
    if "### Candidate artifact requirements" not in text:
        errors.append("quality gate report missing candidate artifact requirements")
    if "### Validate completed handoff" not in text:
        errors.append("quality gate report missing completed handoff validation")
    if any(line in {"Status: FAILED", "- Status: FAILED"} for line in lines):
        errors.append("quality gate report contains failed status")
    return errors


def validate_bundle(args: argparse.Namespace, issue_text: str, pr_text: str, quality_text: str, handoff_text: str, review_text: str) -> list[str]:
    errors: list[str] = []

    errors.extend(validate_quality_report(quality_text))
    if not equivalent_path_present(quality_text, args.pr):
        errors.append("quality gate did not validate submitted PR draft")
    if not equivalent_path_present(pr_text, args.issue):
        errors.append("PR draft does not reference submitted issue draft")
    if not equivalent_path_present(pr_text, args.quality_gate):
        errors.append("PR draft does not reference submitted quality gate report")
    if not equivalent_path_present(handoff_text, args.issue):
        errors.append("handoff does not reference submitted issue draft")
    if not equivalent_path_present(handoff_text, args.pr):
        errors.append("handoff does not reference submitted PR draft")
    if not equivalent_path_present(handoff_text, args.quality_gate):
        errors.append("handoff does not reference submitted quality gate report")
    if not equivalent_path_present(handoff_text, args.review_pack):
        errors.append("handoff does not reference submitted review pack")
    if "Developer stops here" not in handoff_text:
        errors.append("handoff missing developer stop line")
    if args.pr_url and "pr is not opened" in handoff_text.lower():
        errors.append("handoff says PR is not opened even though --pr-url was supplied")
    if args.expected_branch:
        if args.expected_branch not in pr_text:
            errors.append("PR draft does not reference expected branch")
        if args.expected_branch not in handoff_text:
            errors.append("handoff does not reference expected branch")
        if args.expected_branch not in review_text:
            errors.append("review pack does not reference expected branch")
    if args.expected_commit:
        commit = review_pack_commit(review_text)
        if not commits_match(commit, args.expected_commit):
            errors.append("review pack commit does not match expected commit")
    elif getattr(args, "manifest_git_head", None):
        commit = review_pack_commit(review_text)
        if not commits_match(commit, args.manifest_git_head):
            errors.append("review pack commit does not match manifest git_head")

    # Issue text is intentionally read even when no direct assertions are needed,
    # so missing or unreadable issue files are caught uniformly.
    if not issue_text.strip():
        errors.append("issue draft is empty")
    return errors


def main() -> int:
    args = parse_args()
    try:
        issue_text = read_required(args.issue)
        pr_text = read_required(args.pr)
        quality_text = read_required(args.quality_gate)
        handoff_text = read_required(args.handoff)
        review_text = read_required(args.review_pack)
        args.manifest_git_head = manifest_git_head(args.manifest)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    errors = validate_bundle(args, issue_text, pr_text, quality_text, handoff_text, review_text)
    if errors:
        print("artifact bundle validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("artifact bundle validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
