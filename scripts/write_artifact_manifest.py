#!/usr/bin/env python3
"""Write a local artifact manifest with hashes and git context."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write local workflow artifact manifest JSON.")
    parser.add_argument("--output", required=True, help="Manifest JSON output path.")
    parser.add_argument("--work-item", required=True, help="Work item identifier.")
    parser.add_argument("--issue", required=True, help="Issue draft path.")
    parser.add_argument("--pr", required=True, help="PR draft path.")
    parser.add_argument("--quality-gate", required=True, help="Quality gate report path.")
    parser.add_argument("--handoff", required=True, help="Handoff path.")
    parser.add_argument("--review-pack", required=True, help="Review pack path.")
    parser.add_argument("--delivery-brief", help="Optional Project Liaison delivery brief path.")
    parser.add_argument("--command", action="append", default=[], help="Command run for this artifact set. Repeatable.")
    return parser.parse_args()


def run_git(args: list[str]) -> str:
    try:
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    if result.returncode != 0:
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    return result.stdout.strip()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact(role: str, path_value: str) -> dict[str, object]:
    path = Path(path_value).resolve()
    if not path.exists() or not path.is_file():
        raise ValueError(f"missing artifact for {role}: {path}")
    stat = path.stat()
    return {
        "role": role,
        "path": str(path),
        "sha256": sha256(path),
        "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def build_manifest(args: argparse.Namespace) -> dict[str, object]:
    artifacts = [
        artifact("issue", args.issue),
        artifact("pr", args.pr),
        artifact("quality_gate", args.quality_gate),
        artifact("handoff", args.handoff),
        artifact("review_pack", args.review_pack),
    ]
    if args.delivery_brief:
        artifacts.append(artifact("delivery_brief", args.delivery_brief))
    return {
        "schema_version": 1,
        "work_item": args.work_item,
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "git_root": str(ROOT),
        "git_branch": run_git(["branch", "--show-current"]) or "PLACEHOLDER_EMPTY_GIT_BRANCH",
        "git_head": run_git(["rev-parse", "HEAD"]) or "PLACEHOLDER_EMPTY_GIT_HEAD",
        "git_status_short": run_git(["status", "--short"]),
        "commands": args.command,
        "artifacts": artifacts,
    }


def main() -> int:
    args = parse_args()
    output = Path(args.output)
    if output.exists() and output.is_dir():
        print(f"error: output path is a directory: {output}", file=sys.stderr)
        return 2
    try:
        manifest = build_manifest(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"created artifact manifest: {output}")
    print("note: no external API call was made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
