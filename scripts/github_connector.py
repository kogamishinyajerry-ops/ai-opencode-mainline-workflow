#!/usr/bin/env python3
"""GitHub draft PR connector for the autonomous mainline."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

API_BASE = "https://api.github.com"


def emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def auth_token() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def repo_slug(explicit: str | None = None) -> str:
    value = explicit or os.environ.get("GITHUB_REPO") or ""
    if value.count("/") != 1:
        raise RuntimeError("GitHub repo slug missing. Pass --repo-slug or set GITHUB_REPO=owner/name.")
    return value


def request_json(
    method: str,
    url: str,
    *,
    body: dict[str, Any] | None = None,
    timeout: int = 20,
    open_fn: Callable[..., Any] | None = None,
) -> tuple[int, dict[str, Any] | list[Any] | None]:
    token = auth_token()
    if not token:
        raise RuntimeError("GitHub token missing. Set GITHUB_TOKEN or GH_TOKEN.")
    encoded = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=encoded,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "ai-dev-mainline-workflow/github-connector",
        },
        method=method,
    )
    opener = open_fn or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            return int(response.status), json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        detail = json.loads(raw) if raw else {"message": exc.reason}
        return int(exc.code), detail


def git_output(repo: Path, *args: str) -> tuple[int, str]:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return result.returncode, result.stdout.strip()


def branch_push_status(repo: Path, branch: str, remote: str = "origin") -> dict[str, Any]:
    local_code, local_head = git_output(repo, "rev-parse", "--verify", branch)
    current_code, current_branch = git_output(repo, "branch", "--show-current")
    upstream_code, upstream = git_output(repo, "rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}")
    remote_code, remote_refs = git_output(repo, "ls-remote", "--heads", remote, branch)
    return {
        "ok": local_code == 0,
        "branch": branch,
        "current_branch": current_branch if current_code == 0 else "",
        "local_exists": local_code == 0,
        "local_head": local_head if local_code == 0 else "",
        "remote": remote,
        "remote_exists": remote_code == 0 and bool(remote_refs),
        "upstream": upstream if upstream_code == 0 else "",
        "ready_for_pr": local_code == 0 and remote_code == 0 and bool(remote_refs),
    }


def find_pull_request(
    *,
    repo_name: str,
    head_branch: str,
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any] | None:
    owner = repo_name.split("/", 1)[0]
    query = urllib.parse.urlencode({"head": f"{owner}:{head_branch}", "state": "open"})
    code, payload = request_json("GET", f"{API_BASE}/repos/{repo_name}/pulls?{query}", open_fn=open_fn)
    if code >= 400:
        raise RuntimeError(f"GitHub PR lookup failed: HTTP {code} {payload}")
    if isinstance(payload, list) and payload:
        first = payload[0]
        return {
            "number": first.get("number"),
            "url": first.get("html_url"),
            "draft": bool(first.get("draft")),
            "state": first.get("state"),
            "title": first.get("title"),
        }
    return None


def pull_request_summary(
    *,
    repo_name: str,
    head_branch: str,
    pr_url: str = "",
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    existing = find_pull_request(repo_name=repo_name, head_branch=head_branch, open_fn=open_fn)
    if not existing:
        return {
            "exists": False,
            "url": pr_url,
            "draft": False,
            "state": "missing",
            "head_branch": head_branch,
            "base_matches": False,
        }
    return {
        "exists": True,
        "url": str(existing.get("url") or pr_url),
        "draft": bool(existing.get("draft")),
        "state": str(existing.get("state") or ""),
        "title": str(existing.get("title") or ""),
        "number": existing.get("number"),
        "head_branch": head_branch,
        "base_matches": True,
    }


def create_or_update_draft_pr(
    *,
    repo_name: str,
    title: str,
    body: str,
    head_branch: str,
    base_branch: str = "main",
    confirm_write: bool = False,
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    existing = find_pull_request(repo_name=repo_name, head_branch=head_branch, open_fn=open_fn)
    payload = {
        "title": title,
        "body": body,
        "head": head_branch,
        "base": base_branch,
        "draft": True,
    }
    if not confirm_write and os.environ.get("LIVE_WRITE") != "1":
        return {
            "ok": True,
            "dry_run": True,
            "existing": existing,
            "repo": repo_name,
            "head_branch": head_branch,
            "base_branch": base_branch,
            "payload": payload,
        }
    if existing:
        code, response = request_json(
            "PATCH",
            f"{API_BASE}/repos/{repo_name}/pulls/{existing['number']}",
            body={"title": title, "body": body, "base": base_branch},
            open_fn=open_fn,
        )
    else:
        code, response = request_json("POST", f"{API_BASE}/repos/{repo_name}/pulls", body=payload, open_fn=open_fn)
    if code >= 400 or not isinstance(response, dict):
        raise RuntimeError(f"GitHub draft PR mutation failed: HTTP {code} {response}")
    return {
        "ok": True,
        "dry_run": False,
        "repo": repo_name,
        "number": response.get("number"),
        "url": response.get("html_url"),
        "draft": bool(response.get("draft")),
        "title": response.get("title"),
        "existing": existing,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GitHub connector for draft PR management.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("branch")
    b.add_argument("--repo", default=".")
    b.add_argument("--branch", required=True)
    b.add_argument("--remote", default="origin")

    p = sub.add_parser("pr")
    p.add_argument("--repo-slug")
    p.add_argument("--title", required=True)
    p.add_argument("--body-file")
    p.add_argument("--head-branch", required=True)
    p.add_argument("--base-branch", default="main")
    p.add_argument("--confirm-write", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "branch":
            emit(branch_push_status(Path(args.repo).resolve(), args.branch, args.remote))
        elif args.cmd == "pr":
            if not args.body_file:
                raise RuntimeError("--body-file is required")
            body = Path(args.body_file).read_text(encoding="utf-8")
            emit(
                create_or_update_draft_pr(
                    repo_name=repo_slug(args.repo_slug),
                    title=args.title,
                    body=body,
                    head_branch=args.head_branch,
                    base_branch=args.base_branch,
                    confirm_write=args.confirm_write,
                )
            )
        else:
            raise RuntimeError(f"Unknown command: {args.cmd}")
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "error": str(exc)})
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
