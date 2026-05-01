#!/usr/bin/env python3
"""Check local artifact manifest freshness by comparing file hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REQUIRED_ROLES = {"issue", "pr", "quality_gate", "handoff", "review_pack"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check workflow artifact manifest freshness.")
    parser.add_argument("--manifest", required=True, help="Artifact manifest JSON path.")
    parser.add_argument("--ignore-role", action="append", default=[], help="Artifact role to skip for hash checking. Repeatable.")
    parser.add_argument("--ignore-git-context", action="store_true", help="Skip git branch/head/status comparison.")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_git(root: Path, args: list[str]) -> str:
    try:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    if result.returncode != 0:
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    return result.stdout.strip()


def git_success(root: Path, args: list[str]) -> bool:
    try:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def git_changed_paths(root: Path, base: str) -> list[str] | None:
    try:
        result = subprocess.run(["git", "diff", "--name-only", f"{base}..HEAD"], cwd=root, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def status_paths(status_short: str) -> list[str]:
    paths: list[str] = []
    for line in status_short.splitlines():
        if len(line) > 3 and line[2] == " ":
            value = line[3:]
        else:
            parts = line.split(maxsplit=1)
            value = parts[1] if len(parts) > 1 else ""
        if " -> " in value:
            value = value.rsplit(" -> ", maxsplit=1)[-1]
        if value:
            paths.append(value)
    return paths


def paths_are_under(paths: list[str], prefix: str) -> bool:
    normalized_prefix = prefix.rstrip("/") + "/"
    return all(path == prefix.rstrip("/") or path.startswith(normalized_prefix) for path in paths)


def artifact_only_descendant_context(manifest: dict[str, object], actual: dict[str, str]) -> bool:
    root = Path(str(manifest.get("git_root") or "."))
    expected_head = str(manifest.get("git_head") or "")
    work_item = str(manifest.get("work_item") or "")
    if not expected_head or not work_item:
        return False
    if manifest.get("git_branch") != actual["git_branch"]:
        return False
    if actual["git_status_short"]:
        return False
    if not git_success(root, ["merge-base", "--is-ancestor", expected_head, "HEAD"]):
        return False
    changed_paths = git_changed_paths(root, expected_head)
    if changed_paths is None or not changed_paths:
        return False
    allowed_prefix = f"artifacts/{work_item}"
    expected_dirty_paths = status_paths(str(manifest.get("git_status_short") or ""))
    return paths_are_under(changed_paths, allowed_prefix) and paths_are_under(expected_dirty_paths, allowed_prefix)


def check_git_context(manifest: dict[str, object]) -> list[str]:
    root = Path(str(manifest.get("git_root") or "."))
    expected = {
        "git_branch": manifest.get("git_branch"),
        "git_head": manifest.get("git_head"),
        "git_status_short": manifest.get("git_status_short"),
    }
    actual = {
        "git_branch": run_git(root, ["branch", "--show-current"]) or "PLACEHOLDER_EMPTY_GIT_BRANCH",
        "git_head": run_git(root, ["rev-parse", "HEAD"]) or "PLACEHOLDER_EMPTY_GIT_HEAD",
        "git_status_short": run_git(root, ["status", "--short"]),
    }
    if expected == actual or artifact_only_descendant_context(manifest, actual):
        return []
    errors: list[str] = []
    for key, expected_value in expected.items():
        if expected_value != actual[key]:
            errors.append(f"{key} mismatch: expected {expected_value!r}, got {actual[key]!r}")
    return errors


def main() -> int:
    args = parse_args()
    manifest_path = Path(args.manifest)
    if not manifest_path.exists() or not manifest_path.is_file():
        print(f"error: missing manifest: {manifest_path}", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"error: invalid manifest json: {exc}", file=sys.stderr)
        return 2

    ignored_roles = set(args.ignore_role)
    artifacts = manifest.get("artifacts")
    errors: list[str] = []
    if not isinstance(artifacts, list):
        errors.append("manifest artifacts must be a list")
        artifacts = []
    roles = {str(artifact.get("role", "")) for artifact in artifacts if isinstance(artifact, dict)}
    for role in sorted(REQUIRED_ROLES - roles):
        errors.append(f"missing required artifact role: {role}")
    if not args.ignore_git_context:
        errors.extend(check_git_context(manifest))

    for artifact in artifacts:
        if not isinstance(artifact, dict):
            errors.append("artifact entry is not an object")
            continue
        role = artifact.get("role", "unknown")
        if role in ignored_roles:
            continue
        path = Path(str(artifact.get("path", "")))
        expected_hash = artifact.get("sha256")
        if not path.exists() or not path.is_file():
            errors.append(f"missing artifact {role}: {path}")
            continue
        actual_hash = sha256(path)
        if actual_hash != expected_hash:
            errors.append(f"hash mismatch for {role}: {path}")

    if errors:
        print("artifact freshness check failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("artifact freshness check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
