#!/usr/bin/env python3
"""Prepare a completed Developer-to-Evaluator handoff.

This script writes local Markdown only. It does not call Linear, GitHub, Notion,
n8n, Claude, DeepSeek, OpenAI, or any external API.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a completed local Developer-to-Evaluator handoff.")
    parser.add_argument("--issue", required=True, help="Local issue draft path.")
    parser.add_argument("--branch", required=True, help="Developer branch name.")
    parser.add_argument("--base-branch", default="main", help="Base branch name.")
    parser.add_argument("--changed-file", action="append", required=True, help="Changed file path. Repeatable.")
    parser.add_argument("--command", action="append", required=True, help="Command run as evidence. Repeatable.")
    parser.add_argument("--quality-gate", required=True, help="Quality gate report path.")
    parser.add_argument("--pr", required=True, help="PR draft path.")
    parser.add_argument("--review-pack", required=True, help="Review pack path.")
    parser.add_argument("--output", required=True, help="Output handoff Markdown path.")
    parser.add_argument("--linear-url", default="LOCAL_ONLY_NO_LINEAR_URL", help="Manual Linear URL, if available.")
    parser.add_argument("--pr-url", default="LOCAL_ONLY_NO_GITHUB_PR_URL", help="Manual GitHub PR URL, if available.")
    parser.add_argument("--risk", action="append", default=[], help="Known risk or gap. Repeatable.")
    return parser.parse_args()


def read_required(path: str) -> str:
    file_path = Path(path)
    if not file_path.exists():
        raise ValueError(f"missing file: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"not a file: {file_path}")
    return file_path.read_text(encoding="utf-8")


def quality_status(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("Status: "):
            return line.removeprefix("Status: ").strip()
    return "UNKNOWN"


def bullets(values: list[str]) -> str:
    return "\n".join(f"- {value}" for value in values)


def command_block(commands: list[str]) -> str:
    return "\n".join(commands)


def build_handoff(args: argparse.Namespace, gate_text: str) -> str:
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    risks = args.risk or ["No known unresolved risk."]
    status = quality_status(gate_text)
    return f"""# Developer To Evaluator Handoff

Generated at: {generated_at}

Status: LOCAL_ARTIFACT_ONLY

No external API calls were made. This handoff is local evidence for evaluator
review and does not approve, merge, archive, or notify automatically.

## Issue Authority

- Local issue draft: {args.issue}
- Linear URL: {args.linear_url}

## Developer Branch

- Branch: {args.branch}
- Base branch: {args.base_branch}

## Changed Files

{bullets(args.changed_file)}

## Commands Run

```bash
{command_block(args.command)}
```

## Quality Gate Report

- Report: {args.quality_gate}
- Status: {status}

## PR Draft

- Draft: {args.pr}
- GitHub PR URL: {args.pr_url}

## Review Pack

- Pack: {args.review_pack}

## Risks And Gaps

{bullets(risks)}

## Developer Stop Line

Developer stops here. Evaluator owns acceptance verdict. Human owns merge.
"""


def main() -> int:
    args = parse_args()
    try:
        read_required(args.issue)
        gate_text = read_required(args.quality_gate)
        read_required(args.pr)
        read_required(args.review_pack)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    output = Path(args.output)
    if output.exists() and output.is_dir():
        print(f"error: output path is a directory: {output}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(build_handoff(args, gate_text), encoding="utf-8")
    print(f"created local handoff: {output}")
    print("note: no external API call was made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
