#!/usr/bin/env python3
"""Prepare a local pull request draft from issue and quality gate artifacts.

This script writes Markdown only. It does not create GitHub PRs or call APIs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import shlex
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a local PR draft Markdown file.")
    parser.add_argument("--issue", required=True, help="Local issue draft path.")
    parser.add_argument("--quality-gate", required=True, help="Quality gate report path.")
    parser.add_argument("--output", default="pr_draft.md", help="Output PR draft path.")
    parser.add_argument("--linear-url", default="PLACEHOLDER_MANUAL_LINEAR_URL", help="Manual Linear issue URL.")
    parser.add_argument("--developer-branch", default="PLACEHOLDER_DEVELOPER_BRANCH", help="Developer Agent branch name.")
    parser.add_argument("--handoff", default="PLACEHOLDER_HANDOFF_PATH", help="Developer-to-Evaluator handoff path.")
    parser.add_argument("--review-pack", default="PLACEHOLDER_REVIEW_PACK_PATH", help="Review pack path.")
    parser.add_argument("--manifest", default="PLACEHOLDER_MANIFEST_PATH", help="Artifact manifest path.")
    parser.add_argument("--freshness-status", default="PLACEHOLDER_PENDING", help="Artifact freshness check status.")
    parser.add_argument("--quality-gate-mode", default="template", choices=("template", "candidate"), help="Quality gate mode recorded in evidence command.")
    parser.add_argument("--pr-validation-target", default="PR_TEMPLATE.md", help="PR file path used by the quality gate evidence command.")
    parser.add_argument("--scope-summary", default="PLACEHOLDER_SUMMARIZE_IMPLEMENTED_CHANGE", help="Concrete in-scope change summary for generated PR drafts.")
    return parser.parse_args()


def read_required(path: str) -> str:
    file_path = Path(path)
    if not file_path.exists():
        raise ValueError(f"missing file: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"not a file: {file_path}")
    return file_path.read_text(encoding="utf-8")


def first_heading(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            title = line.removeprefix("# ").strip()
            return title.replace("Linear Issue Draft: ", "") or fallback
    return fallback


def quality_status(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("Status: "):
            return line.removeprefix("Status: ").strip()
    return "PLACEHOLDER_QUALITY_GATE_STATUS_UNKNOWN"


def quality_gate_command(issue_path: str, pr_validation_target: str, gate_path: str, mode: str, handoff: str, review_pack: str, manifest: str) -> str:
    parts = ["python3", "scripts/run_quality_gate.py"]
    if mode == "candidate":
        parts.extend(["--mode", "candidate"])
    parts.extend(["--issue", issue_path, "--pr", pr_validation_target])
    if mode == "candidate":
        parts.extend(["--handoff", handoff, "--review-pack", review_pack, "--manifest", manifest])
    parts.extend(["--report", gate_path])
    return " ".join(shlex.quote(part) for part in parts)


def build_pr_draft(
    issue_path: str,
    issue_text: str,
    gate_path: str,
    gate_text: str,
    linear_url: str,
    developer_branch: str,
    handoff: str,
    review_pack: str,
    manifest: str,
    freshness_status: str,
    quality_gate_mode: str,
    pr_validation_target: str,
    scope_summary: str,
) -> str:
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    title = first_heading(issue_text, "PLACEHOLDER_TASK_TITLE")
    gate_status = quality_status(gate_text)
    gate_command = quality_gate_command(issue_path, pr_validation_target, gate_path, quality_gate_mode, handoff, review_pack, manifest)
    return f"""# Pull Request

## Summary

- Implements task draft: {title}
- Uses local evidence generated from `{issue_path}`.
- Status: LOCAL_DRAFT_ONLY generated at {generated_at}.

## Task Link

- Linear issue: {linear_url}
- Local issue draft: {issue_path}

## Scope

In scope:

- {scope_summary}

Out of scope:

- Real external API calls.
- Automatic merge.
- Automatic deletion.
- Browser/RPA automation for subscription-only tools.
- Symphony implementation.

## Developer Agent Evidence

- Developer branch: {developer_branch}
- Handoff: {handoff}
- Review pack: {review_pack}
- Artifact manifest: {manifest}
- Freshness check: {freshness_status}

## Evidence

Commands run:

```bash
{gate_command}
```

Output summary:

```text
Quality gate status: {gate_status}
```

## Quality Gate

- CI status: PLACEHOLDER_PENDING_UNTIL_GITHUB_ACTIONS_RUNS
- Evidence validation: {gate_status}
- Scope boundary check: {gate_status}
- Placeholder honesty check: {gate_status}
- Optional manual review notes: PLACEHOLDER_NOT_REQUIRED

## Evaluator Verdict

- Verdict: PLACEHOLDER_EVALUATOR_VERDICT_PENDING
- Rationale: PLACEHOLDER_EVALUATOR_RATIONALE_PENDING

## Human Merge Decision

- Decision: REQUIRED
- Decision maker: HUMAN_ONLY

## Merge Policy

This PR must be merged manually by a human after CI, quality gate evidence, and
residual risk are checked. No automation in this repository may merge it.

## Archive

- Notion archive: PLACEHOLDER_NOT_CONNECTED
- n8n notification/reporting: PLACEHOLDER_NOT_CONNECTED
"""


def main() -> int:
    args = parse_args()
    try:
        issue_text = read_required(args.issue)
        gate_text = read_required(args.quality_gate)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    output = Path(args.output)
    if output.exists() and output.is_dir():
        print(f"error: output path is a directory: {output}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        build_pr_draft(
            args.issue,
            issue_text,
            args.quality_gate,
            gate_text,
            args.linear_url,
            args.developer_branch,
            args.handoff,
            args.review_pack,
            args.manifest,
            args.freshness_status,
            args.quality_gate_mode,
            args.pr_validation_target,
            args.scope_summary,
        ),
        encoding="utf-8",
    )
    print(f"created local PR draft: {output}")
    print("note: no GitHub API call was made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
