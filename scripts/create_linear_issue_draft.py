#!/usr/bin/env python3
"""Create a local Linear issue draft as Markdown.

This script writes local files only. It does not call Linear or any external API.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

VALID_TYPES = ("feature", "bug", "docs", "chore", "refactor", "research")
VALID_PRIORITIES = ("P0", "P1", "P2", "P3")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a local Linear issue draft Markdown file.")
    parser.add_argument("--title", required=True, help="Issue title.")
    parser.add_argument("--type", default="feature", choices=VALID_TYPES, help="Issue type.")
    parser.add_argument("--priority", default="P2", choices=VALID_PRIORITIES, help="Issue priority.")
    parser.add_argument("--output", default="linear_issue_draft.md", help="Output Markdown path.")
    parser.add_argument("--summary", default="PLACEHOLDER_PROBLEM_STATEMENT", help="Problem summary.")
    parser.add_argument("--owner", default="PLACEHOLDER_OWNER", help="Human or agent owner label.")
    parser.add_argument(
        "--acceptance",
        action="append",
        default=[],
        help="Acceptance criterion. May be passed multiple times.",
    )
    return parser.parse_args()


def checkbox_items(items: list[str], fallback: list[str]) -> str:
    values = items or fallback
    return "\n".join(f"- [ ] {item}" for item in values)


def build_markdown(args: argparse.Namespace) -> str:
    created_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    acceptance = checkbox_items(
        args.acceptance,
        [
            "Requested artifact or behavior exists.",
            "Implementation stays within declared scope.",
            "Local verification commands are recorded.",
            "Placeholders are honestly labeled.",
        ],
    )
    return f"""# Linear Issue Draft: {args.title}

## Task Authority

- Source: Linear
- Status: LOCAL_DRAFT_ONLY
- Created At: {created_at}
- Linear URL: PLACEHOLDER_MANUAL_PASTE_AFTER_CREATION
- Owner: {args.owner}
- Priority: {args.priority}
- Type: {args.type}

## Problem

{args.summary}

## Scope

In scope:

- PLACEHOLDER_IN_SCOPE_CHANGE

Out of scope:

- Real external API calls.
- Automatic merge.
- Automatic deletion.
- Unrequested platform expansion.
- Browser/RPA automation for subscription-only tools.

## Acceptance Criteria

{acceptance}

## Evidence Required

- Commands run:
  - `PLACEHOLDER_COMMAND`
- Output summary:
  - `PLACEHOLDER_OUTPUT_SUMMARY`
- Files changed:
  - `PLACEHOLDER_FILE_PATH`
- Known risks:
  - `PLACEHOLDER_RISK_OR_NONE`

## Quality Gate

- CI status: PLACEHOLDER_PENDING
- Evidence validation: PLACEHOLDER_PENDING
- Scope boundary check: PLACEHOLDER_PENDING
- Placeholder honesty check: PLACEHOLDER_PENDING
- Human merge decision: REQUIRED

## Archive Notes

- Notion summary: PLACEHOLDER_NOT_CONNECTED
- n8n weekly report: PLACEHOLDER_NOT_CONNECTED
- Optional manual review notes: PLACEHOLDER_NOT_REQUIRED
"""


def main() -> int:
    args = parse_args()
    output = Path(args.output)
    if output.exists() and output.is_dir():
        print(f"error: output path is a directory: {output}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(build_markdown(args), encoding="utf-8")
    print(f"created local Linear issue draft: {output}")
    print("note: no Linear API call was made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
