#!/usr/bin/env python3
"""Generate a local Markdown review pack.

This script combines local files only. Git metadata is optional and read from the
local repository when available. No external API calls are made.
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a local human/optional-AI review pack Markdown file.")
    parser.add_argument("--issue", required=True, help="Local issue draft Markdown path.")
    parser.add_argument("--output", required=True, help="Output review pack Markdown path.")
    parser.add_argument("--pr", default="PR_TEMPLATE.md", help="PR template or draft path.")
    parser.add_argument("--checklist", default="REVIEW_CHECKLIST.md", help="Quality gate checklist path.")
    parser.add_argument("--skip-git", action="store_true", help="Skip local git metadata collection.")
    return parser.parse_args()


def read_required(path: str) -> str:
    file_path = Path(path)
    if not file_path.exists():
        raise ValueError(f"missing file: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"not a file: {file_path}")
    return file_path.read_text(encoding="utf-8")


def run_git(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    if result.returncode != 0:
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    return result.stdout.strip() or "PLACEHOLDER_EMPTY_GIT_OUTPUT"


def git_metadata(skip_git: bool) -> str:
    if skip_git:
        return "Git metadata skipped by --skip-git."
    branch = run_git(["branch", "--show-current"])
    status = run_git(["status", "--short"])
    last_commit = run_git(["log", "-1", "--oneline"])
    return f"""- Branch: `{branch}`
- Last commit: `{last_commit}`
- Working tree status:

```text
{status}
```
"""


def build_review_pack(issue: str, pr: str, checklist: str, metadata: str) -> str:
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    return f"""# Review Pack

Generated at: {generated_at}

Status: LOCAL_ARTIFACT_ONLY

No Linear, GitHub, Notion, n8n, Claude, DeepSeek, or OpenAI API call was made.
This pack is for human review or optional manual AI copy-paste review only.

## Local Git Metadata

{metadata}

## Issue Draft

{issue}

## PR Draft Or Template

{pr}

## Quality Gate Checklist

{checklist}

## Manual Review Instructions

- Check task fit against the issue draft.
- Check evidence against the PR draft.
- Confirm CI status manually when a real PR exists.
- Confirm the automated quality gate result.
- Record optional manual AI notes separately if used.
- Do not merge automatically.
"""


def main() -> int:
    args = parse_args()
    try:
        issue = read_required(args.issue)
        pr = read_required(args.pr)
        checklist = read_required(args.checklist)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    output = Path(args.output)
    if output.exists() and output.is_dir():
        print(f"error: output path is a directory: {output}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(build_review_pack(issue, pr, checklist, git_metadata(args.skip_git)), encoding="utf-8")
    print(f"created local review pack: {output}")
    print("note: no external API call was made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
