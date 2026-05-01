#!/usr/bin/env python3
"""Validate Developer Agent to Evaluator Agent handoff completeness.

This script reads local Markdown only. It does not call external APIs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REQUIRED_SECTIONS = (
    "## Issue Authority",
    "## Developer Branch",
    "## Changed Files",
    "## Commands Run",
    "## Quality Gate Report",
    "## PR Draft",
    "## Review Pack",
    "## Risks And Gaps",
    "## Developer Stop Line",
)

REQUIRED_PHRASES = (
    "Local issue draft:",
    "Branch:",
    "Report:",
    "Draft:",
    "Pack:",
)

STOP_LINE = "Developer stops here"

FORBIDDEN_CLAIMS = (
    "developer accepts",
    "developer approved",
    "automatic merge enabled",
    "auto merge enabled",
    "merged automatically",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate local multi-agent handoff Markdown.")
    parser.add_argument("--handoff", required=True, help="Developer-to-evaluator handoff Markdown path.")
    parser.add_argument("--allow-template", action="store_true", help="Validate template structure only; allows placeholders and pending statuses.")
    return parser.parse_args()


def read_text(path: str) -> str:
    file_path = Path(path)
    if not file_path.exists():
        raise ValueError(f"missing file: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"not a file: {file_path}")
    return file_path.read_text(encoding="utf-8")


def validate_handoff(text: str, allow_template: bool = False) -> list[str]:
    errors: list[str] = []
    for section in REQUIRED_SECTIONS:
        if section not in text:
            errors.append(f"missing required section {section!r}")
    for phrase in REQUIRED_PHRASES:
        if phrase not in text:
            errors.append(f"missing required field {phrase!r}")
    if STOP_LINE not in text:
        errors.append("missing explicit developer stop line")
    lowered = text.lower()
    for claim in FORBIDDEN_CLAIMS:
        if claim in lowered:
            errors.append(f"forbidden handoff claim {claim!r}")
    if not allow_template:
        if "PLACEHOLDER_" in text:
            errors.append("unresolved placeholder found in completed handoff")
        if "PENDING" in text.upper():
            errors.append("pending status found in completed handoff")
        if "Status: PASSED" not in text:
            errors.append("quality gate status must be PASSED")
    return errors


def main() -> int:
    args = parse_args()
    try:
        text = read_text(args.handoff)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    errors = validate_handoff(text, allow_template=args.allow_template)
    if errors:
        print("handoff validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("handoff validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
