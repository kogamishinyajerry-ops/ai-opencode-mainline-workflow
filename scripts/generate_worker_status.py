#!/usr/bin/env python3
"""Generate local worker status JSON for the pixel dashboard.

This script is deterministic and local-only. It reads repository files, artifact
Markdown/JSON, and local git metadata. It does not call external APIs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

READY = "READY"
ACTIVE = "ACTIVE"
WAITING = "WAITING"
BLOCKED = "BLOCKED"
PLACEHOLDER = "PLACEHOLDER"
MISSING = "MISSING"
READY_FOR_DEVELOPMENT = "READY_FOR_DEVELOPMENT"
DELIVERY_REVIEW = "DELIVERY_REVIEW"
WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
NEEDS_PLAN_INPUT = "NEEDS_PLAN_INPUT"
DELIVERY_BRIEF_READY = "DELIVERY_BRIEF_READY"
USER_VIEW_DEFAULT_REASON = "项目转述员正在整理这条意见。"

KNOWN_ARTIFACTS = {
    "issue": "linear_issue_draft.md",
    "pr": "pr_draft.md",
    "quality_gate": "quality_gate_report.md",
    "handoff": "handoff.md",
    "review_pack": "review_pack.md",
    "delivery_brief": "delivery_brief.md",
    "manifest": "manifest.json",
    "archive": "archive_summary.md",
}
WORK_ITEM_MARKERS = {
    KNOWN_ARTIFACTS["issue"],
    KNOWN_ARTIFACTS["pr"],
    KNOWN_ARTIFACTS["quality_gate"],
    KNOWN_ARTIFACTS["handoff"],
    KNOWN_ARTIFACTS["review_pack"],
    KNOWN_ARTIFACTS["manifest"],
}
FEEDBACK_INBOX = "liaison-inbox"
AUTO_MAINLINE_RUNS = "auto-mainline-runs"


def feedback_decision_summary(decision: str) -> str:
    if decision == READY_FOR_DEVELOPMENT:
        return "系统理解：这是一个可以直接进入开发的具体改动。"
    if decision == DELIVERY_REVIEW:
        return "系统理解：你是在问交付状态、结果或下一步怎么体验。"
    return "系统理解：这条意见还需要先讨论计划或方向，再决定怎么做。"


def feedback_handling_summary(status: str, decision: str) -> tuple[str, str, str]:
    if status in {WAITING_CONFIRMATION, "NOT_STARTED"}:
        return (
            WAITING,
            "还没开始",
            "处理结果：已收到，但还没开始改。需要你确认后才会启动 Codex。",
        )
    if status == NEEDS_PLAN_INPUT:
        return (
            WAITING,
            "等你拍板",
            "处理结果：暂时不会直接开发，要先把方向和边界讲清楚。",
        )
    if status == DELIVERY_BRIEF_READY or decision == DELIVERY_REVIEW:
        return (
            READY,
            "已转成交付说明",
            "处理结果：这条意见已经按交付说明处理，不会额外扩开发范围。",
        )
    if status == "CODEX_QUEUED":
        return (
            ACTIVE,
            "准备处理中",
            "处理结果：已经进入开发队列，马上会开始处理这条意见。",
        )
    if status == "CODEX_RUNNING":
        return (
            ACTIVE,
            "处理中",
            "处理结果：正在按这条意见改动本地项目。",
        )
    if status == "CODEX_PASSED":
        return (
            READY,
            "已处理",
            "处理结果：这条意见已经处理完成，正在等待交付播报刷新。",
        )
    if status == "CODEX_FAILED":
        return (
            BLOCKED,
            "处理失败",
            "处理结果：Codex 执行失败，这条意见还没有完整落地。",
        )
    if status == "BLOCKED_AUTO_START_UNAVAILABLE":
        return (
            BLOCKED,
            "卡住了",
            "处理结果：系统知道要改什么，但自动启动 Codex 失败了。",
        )
    return (
        WAITING,
        "等待中",
        "处理结果：这条意见已经入队，等待进入下一步。",
    )


def feedback_result_hint(status: str, decision: str) -> str:
    if status == "CODEX_PASSED":
        return "结果入口：刷新后看交付播报，就能知道具体改了什么。"
    if status == "CODEX_FAILED":
        return "结果入口：先处理失败原因，再决定是否重试。"
    if status == "BLOCKED_AUTO_START_UNAVAILABLE":
        return "结果入口：可复制下方手动指令继续。"
    if status == DELIVERY_BRIEF_READY or decision == DELIVERY_REVIEW:
        return "结果入口：直接看交付播报即可。"
    if status in {WAITING_CONFIRMATION, "NOT_STARTED", NEEDS_PLAN_INPUT}:
        return "结果入口：等你确认或补充边界后，才会继续处理。"
    return "结果入口：处理完成后，会回到交付播报告诉你结果。"


def enrich_feedback_record(record: dict[str, Any]) -> dict[str, Any]:
    data = dict(record)
    decision = str(data.get("decision") or "")
    reason = str(data.get("reason") or USER_VIEW_DEFAULT_REASON)
    status = str(data.get("status") or "")
    state, label, handling_text = feedback_handling_summary(status, decision)
    data["user_view"] = {
        "decision_summary": feedback_decision_summary(decision),
        "decision_reason": f"判断原因：{reason}",
        "handling_state": state,
        "handling_label": label,
        "handling_summary": handling_text,
        "result_hint": feedback_result_hint(status, decision),
    }
    return data


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate local pixel dashboard worker status JSON.")
    parser.add_argument("--repo", default=".", help="Repository path to inspect.")
    parser.add_argument("--output", default="dashboard/state.json", help="JSON output path.")
    parser.add_argument("--limit", type=int, default=8, help="Maximum work items to include.")
    return parser.parse_args()


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def run_git(repo: Path, args: list[str]) -> str:
    try:
        result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    if result.returncode != 0:
        return "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE"
    return result.stdout.strip()


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_status(text: str, label: str = "Status") -> str:
    pattern = re.compile(rf"^{re.escape(label)}:\s*([A-Z0-9_\-]+)\s*$", re.MULTILINE)
    match = pattern.search(text)
    if match:
        return match.group(1)
    bullet_pattern = re.compile(rf"^-\s*{re.escape(label)}:\s*([A-Z0-9_\-]+)\s*$", re.MULTILINE)
    bullet_match = bullet_pattern.search(text)
    if bullet_match:
        return bullet_match.group(1)
    return MISSING


def extract_human_decision(text: str) -> str:
    match = re.search(r"^- Human merge decision:\s*(.+)$", text, re.MULTILINE)
    if not match:
        return MISSING
    return " ".join(match.group(1).split())


def extract_section(markdown: str, heading: str) -> str:
    pattern = re.compile(rf"^##\s+{re.escape(heading)}\s*$", re.MULTILINE)
    match = pattern.search(markdown)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^##\s+", markdown[start:], flags=re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)
    return markdown[start:end].strip()


def extract_bullets(text: str, limit: int = 4) -> list[str]:
    bullets: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("- "):
            bullets.append(line.removeprefix("- ").strip())
        if len(bullets) >= limit:
            break
    return [bullet for bullet in bullets if bullet]


def delivery_brief_summary(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {
            "status": MISSING,
            "path": str(path),
            "headline": "还没有生成交付播报。",
            "implemented": [],
            "limitations": [],
            "experience": [],
            "decision_needed": [],
        }
    text = read_text(path)
    headline = extract_section(text, "一句话结论").replace("\n", " ").strip() or "交付播报已生成。"
    return {
        "status": "PRESENT",
        "path": str(path),
        "headline": headline,
        "implemented": extract_bullets(extract_section(text, "这次实现了什么")),
        "limitations": extract_bullets(extract_section(text, "现在还不能做什么")),
        "experience": extract_bullets(extract_section(text, "怎么体验")),
        "decision_needed": extract_bullets(extract_section(text, "需要你决定什么")),
    }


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


def git_success(repo: Path, args: list[str]) -> bool:
    try:
        result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def git_changed_paths(repo: Path, base: str) -> list[str] | None:
    try:
        result = subprocess.run(["git", "diff", "--name-only", f"{base}..HEAD"], cwd=repo, capture_output=True, text=True, check=False, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def artifact_only_descendant_context(data: dict[str, Any], actual: dict[str, str]) -> bool:
    root = Path(str(data.get("git_root") or "."))
    expected_head = str(data.get("git_head") or "")
    work_item = str(data.get("work_item") or "")
    if not expected_head or not work_item:
        return False
    if data.get("git_branch") != actual["git_branch"]:
        return False
    if actual["git_status_short"]:
        return False
    if not git_success(root, ["merge-base", "--is-ancestor", expected_head, "HEAD"]):
        return False
    changed_paths = git_changed_paths(root, expected_head)
    if changed_paths is None or not changed_paths:
        return False
    allowed_prefix = f"artifacts/{work_item}"
    expected_dirty_paths = status_paths(str(data.get("git_status_short") or ""))
    return paths_are_under(changed_paths, allowed_prefix) and paths_are_under(expected_dirty_paths, allowed_prefix)


def check_manifest_git_context(data: dict[str, Any]) -> list[str]:
    root = Path(str(data.get("git_root") or "."))
    expected = {
        "git_branch": data.get("git_branch"),
        "git_head": data.get("git_head"),
        "git_status_short": data.get("git_status_short"),
    }
    actual = {
        "git_branch": run_git(root, ["branch", "--show-current"]) or "PLACEHOLDER_EMPTY_GIT_BRANCH",
        "git_head": run_git(root, ["rev-parse", "HEAD"]) or "PLACEHOLDER_EMPTY_GIT_HEAD",
        "git_status_short": run_git(root, ["status", "--short"]),
    }
    if expected == actual or artifact_only_descendant_context(data, actual):
        return []
    errors: list[str] = []
    for key, expected_value in expected.items():
        if expected_value != actual[key]:
            errors.append(f"{key} mismatch: expected {expected_value!r}, got {actual[key]!r}")
    return errors


def manifest_freshness(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"status": MISSING, "stale_roles": [], "message": "manifest missing"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": BLOCKED, "stale_roles": [], "message": f"manifest invalid: {exc}"}
    artifacts = data.get("artifacts")
    if not isinstance(artifacts, list):
        return {"status": BLOCKED, "stale_roles": [], "message": "manifest artifacts must be a list"}
    git_errors = check_manifest_git_context(data)
    stale_roles: list[str] = []
    missing_roles: list[str] = []
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            stale_roles.append("UNKNOWN")
            continue
        role = str(artifact.get("role") or "UNKNOWN")
        artifact_path = Path(str(artifact.get("path") or ""))
        expected_hash = str(artifact.get("sha256") or "")
        if not artifact_path.is_file():
            missing_roles.append(role)
            continue
        try:
            actual_hash = sha256(artifact_path)
        except OSError:
            stale_roles.append(role)
            continue
        if expected_hash != actual_hash:
            stale_roles.append(role)
    if missing_roles:
        return {"status": BLOCKED, "stale_roles": missing_roles, "message": "manifest references missing artifacts"}
    if stale_roles:
        return {"status": "STALE", "stale_roles": stale_roles, "message": "artifact hashes changed after manifest"}
    if git_errors:
        return {"status": "STALE", "stale_roles": ["git_context"], "message": "; ".join(git_errors)}
    return {"status": "FRESH", "stale_roles": [], "message": "artifact hashes and git context match manifest"}


def artifact_presence(item_dir: Path) -> dict[str, bool]:
    return {role: (item_dir / filename).is_file() for role, filename in KNOWN_ARTIFACTS.items()}


def work_item_status(presence: dict[str, bool], quality_status: str, freshness: dict[str, Any], human_decision: str) -> str:
    if quality_status == "FAILED" or freshness["status"] in {BLOCKED, "STALE"}:
        return BLOCKED
    if quality_status == "PASSED" and freshness["status"] == "FRESH":
        if human_decision.startswith("PLACEHOLDER") or human_decision in {MISSING, ""}:
            return WAITING
        return READY
    if presence.get("issue") or presence.get("pr") or presence.get("handoff"):
        return ACTIVE
    return WAITING


def collect_work_items(repo: Path, limit: int) -> list[dict[str, Any]]:
    artifacts_dir = repo / "artifacts"
    if not artifacts_dir.is_dir():
        return []
    item_dirs = [path for path in artifacts_dir.iterdir() if path.is_dir() and is_work_item_dir(path)]
    item_dirs.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
    items: list[dict[str, Any]] = []
    for item_dir in item_dirs[: max(limit, 0)]:
        presence = artifact_presence(item_dir)
        quality_text = read_text(item_dir / KNOWN_ARTIFACTS["quality_gate"])
        archive_text = read_text(item_dir / KNOWN_ARTIFACTS["archive"])
        quality_status = extract_status(quality_text)
        human_decision = extract_human_decision(archive_text)
        freshness = manifest_freshness(item_dir / KNOWN_ARTIFACTS["manifest"])
        delivery = delivery_brief_summary(item_dir / KNOWN_ARTIFACTS["delivery_brief"])
        items.append(
            {
                "id": item_dir.name,
                "path": str(item_dir.relative_to(repo)),
                "status": work_item_status(presence, quality_status, freshness, human_decision),
                "quality_gate": quality_status,
                "manifest": freshness,
                "delivery_brief": delivery,
                "human_decision": human_decision,
                "artifacts": presence,
                "updated_at_ns": item_dir.stat().st_mtime_ns,
            }
        )
    return items


def is_work_item_dir(path: Path) -> bool:
    """Ignore auxiliary artifact folders such as feedback inboxes."""
    return any((path / marker).exists() for marker in WORK_ITEM_MARKERS)


def collect_feedback_items(repo: Path, limit: int = 5) -> list[dict[str, Any]]:
    inbox = repo / "artifacts" / FEEDBACK_INBOX
    if not inbox.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for path in inbox.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            items.append(enrich_feedback_record(data))
    items.sort(key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""), reverse=True)
    return items[: max(limit, 0)]


def collect_mainline_runs(repo: Path, limit: int = 5) -> list[dict[str, Any]]:
    run_root = repo / "artifacts" / AUTO_MAINLINE_RUNS
    if not run_root.is_dir():
        return []
    runs: list[dict[str, Any]] = []
    for path in run_root.glob("*/run.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        github = data.get("github") if isinstance(data.get("github"), dict) else {}
        pull_request = github.get("pull_request") if isinstance(github.get("pull_request"), dict) else {}
        quality = data.get("quality_gate") if isinstance(data.get("quality_gate"), dict) else {}
        codex = data.get("codex") if isinstance(data.get("codex"), dict) else {}
        issue = data.get("issue") if isinstance(data.get("issue"), dict) else {}
        linear = data.get("linear") if isinstance(data.get("linear"), dict) else {}
        github_summary = github.get("pull_request_summary") if isinstance(github.get("pull_request_summary"), dict) else {}
        linear_summary = linear.get("summary") if isinstance(linear.get("summary"), dict) else {}
        control = data.get("control") if isinstance(data.get("control"), dict) else {}
        runs.append(
            {
                "id": str(data.get("id") or path.parent.name),
                "status": str(data.get("status") or MISSING),
                "decision_gate": str(data.get("decision_gate") or "NONE"),
                "updated_at": str(data.get("updated_at") or data.get("created_at") or ""),
                "path": str(path.relative_to(repo)),
                "issue_id": str(issue.get("id") or ""),
                "issue_title": str(issue.get("title") or ""),
                "pr_url": str(pull_request.get("url") or ""),
                "pr_exists": bool(github_summary.get("exists")) if github_summary else bool(pull_request.get("url")),
                "pr_draft": bool(github_summary.get("draft")) if github_summary else bool(pull_request.get("draft")),
                "quality_status": str(quality.get("status") or MISSING),
                "codex_returncode": codex.get("returncode"),
                "work_item_dir": str(data.get("work_item_dir") or ""),
                "linear_state_name": str(linear_summary.get("linear_state_name") or ""),
                "linear_comment_status": str(linear_summary.get("latest_comment_status") or "MISSING"),
                "pause_requested": bool(control.get("pause_requested")),
                "cancel_requested": bool(control.get("cancel_requested")),
                "retry_count": int(control.get("retry_count") or 0),
            }
        )
    runs.sort(key=lambda item: item["updated_at"], reverse=True)
    return runs[: max(limit, 0)]


def latest_item(work_items: list[dict[str, Any]]) -> dict[str, Any] | None:
    return work_items[0] if work_items else None


def latest_run(runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    return runs[0] if runs else None


def detect_run_drift(run: dict[str, Any]) -> list[str]:
    drift: list[str] = []
    status = str(run.get("status") or "")
    if status == "PR_OPENED" and not run.get("pr_exists"):
        drift.append("run says PR_OPENED but no draft PR was found")
    if status == "LINEAR_UPDATED" and run.get("linear_comment_status") not in {"WRITTEN", "DRY_RUN_PREPARED"}:
        drift.append("run says LINEAR_UPDATED but no proof comment result is recorded")
    if status == "HUMAN_DECISION_REQUIRED" and run.get("quality_status") != "PASSED":
        drift.append("run says HUMAN_DECISION_REQUIRED but quality gate is not passed")
    return drift


def load_integrations(repo: Path) -> dict[str, str]:
    path = repo / "dashboard" / "integrations.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    services = data.get("services")
    if not isinstance(services, list):
        return {}
    result: dict[str, str] = {}
    for service in services:
        if isinstance(service, dict):
            name = str(service.get("service") or "").lower()
            status = str(service.get("status") or "")
            if name and status:
                result[name] = status
    return result


def connector_worker_status(status: str) -> str:
    if status == "CONNECTED":
        return READY
    if status in {"AUTH_FAILED", "UNREACHABLE"}:
        return BLOCKED
    if status in {"AUTH_MISSING", "CONFIG_MISSING", "SKIPPED", "RUNNING_NO_API_KEY"}:
        return WAITING
    if status == "NOT_REQUIRED_CODEX_RUNTIME":
        return READY
    return PLACEHOLDER


def worker(name: str, role: str, status: str, location: str, detail: str, current_task: str) -> dict[str, str]:
    return {
        "name": name,
        "role": role,
        "status": status,
        "location": location,
        "detail": detail,
        "current_task": current_task,
    }


def split_workers(workers: list[dict[str, str]], runs: list[dict[str, Any]], work_items: list[dict[str, Any]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    latest = latest_item(work_items)
    latest_mainline = latest_run(runs)
    active_names = {"Project Liaison", "Linear Scout", "Codex Builder", "Gate Keeper", "Human Captain"}
    if latest_mainline:
        active_names.update({"Symphony Conductor", "GitHub Courier"})
    if latest and latest.get("artifacts", {}).get("review_pack"):
        active_names.add("Evaluator")
    active: list[dict[str, str]] = []
    inactive: list[dict[str, str]] = []
    for item in workers:
        if item["name"] in active_names:
            active.append(item)
        else:
            hidden = dict(item)
            hidden["hidden_reason"] = "当前项目没有调用这个外部工人"
            inactive.append(hidden)
    return active, inactive


def build_all_workers(
    repo: Path,
    branch: str,
    dirty: bool,
    work_items: list[dict[str, Any]],
    feedback_items: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    integrations: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    latest = latest_item(work_items)
    latest_feedback = feedback_items[0] if feedback_items else {}
    latest_mainline = latest_run(runs)
    latest_drift = detect_run_drift(latest_mainline) if latest_mainline else []
    integrations = integrations if integrations is not None else load_integrations(repo)
    task_id = latest["id"] if latest else str(latest_feedback.get("id") or "PLACEHOLDER_NO_WORK_ITEM")
    quality = latest["quality_gate"] if latest else MISSING
    freshness = latest["manifest"]["status"] if latest else MISSING
    human_decision = latest["human_decision"] if latest else MISSING

    intake_status = READY if latest else WAITING
    if latest_mainline and latest_mainline["status"] in {"DISCOVERED", "ELIGIBLE", "DISPATCHED", "PAUSED"}:
        intake_status = ACTIVE
    developer_status = WAITING
    feedback_status = str(latest_feedback.get("status") or "")
    if latest_mainline and latest_mainline["status"] == "CODEX_RUNNING":
        developer_status = ACTIVE
    elif latest_mainline and latest_mainline["status"] == "CODEX_FAILED":
        developer_status = BLOCKED
    elif feedback_status == "CODEX_RUNNING":
        developer_status = ACTIVE
    elif dirty:
        developer_status = ACTIVE
    elif latest and latest["artifacts"].get("handoff") and latest["artifacts"].get("review_pack"):
        developer_status = READY
    elif branch.startswith("work/"):
        developer_status = ACTIVE
    gate_status = READY if quality == "PASSED" else BLOCKED if quality == "FAILED" else WAITING
    if latest_mainline and latest_mainline["quality_status"] == "FAILED":
        gate_status = BLOCKED
    elif latest_mainline and latest_mainline["quality_status"] == "PASSED":
        gate_status = READY
    if latest and latest["manifest"]["status"] in {BLOCKED, "STALE"}:
        gate_status = BLOCKED
    if latest_drift:
        gate_status = BLOCKED
    evaluator_status = WAITING
    if latest and latest["artifacts"].get("handoff") and latest["artifacts"].get("review_pack"):
        evaluator_status = READY if quality == "PASSED" else WAITING
    if latest_mainline and latest_mainline["decision_gate"] in {
        "NEEDS_HUMAN_START",
        "NEEDS_HUMAN_RETRY",
        "NEEDS_HUMAN_MERGE_DECISION",
    }:
        human_status = WAITING
    else:
        human_status = WAITING if human_decision.startswith("PLACEHOLDER") or human_decision == MISSING else READY
    linear_status = connector_worker_status(integrations.get("linear", ""))
    github_status = connector_worker_status(integrations.get("github", ""))
    notion_status = connector_worker_status(integrations.get("notion", ""))
    n8n_status = connector_worker_status(integrations.get("n8n", ""))
    symphony_status = WAITING
    if latest_mainline:
        if latest_mainline["status"] in {"DISCOVERED", "ELIGIBLE", "DISPATCHED", "CODEX_RUNNING", "PAUSED"}:
            symphony_status = ACTIVE
        elif latest_mainline["status"] in {"QUALITY_GATE_FAILED", "CODEX_FAILED", "PR_OPEN_FAILED", "CANCELLED"}:
            symphony_status = BLOCKED
        else:
            symphony_status = READY
    if latest_mainline and latest_mainline["status"] in {"PR_OPENED", "HUMAN_DECISION_REQUIRED"}:
        github_status = READY
    elif latest_mainline and latest_mainline["status"] == "PR_OPEN_FAILED":
        github_status = BLOCKED

    liaison_status = WAITING if latest and latest["status"] in {WAITING, BLOCKED} else READY
    if feedback_status in {"WAITING_CONFIRMATION", "NEEDS_PLAN_INPUT", "DELIVERY_BRIEF_READY"}:
        liaison_status = ACTIVE

    return [
        worker("Project Liaison", "plain-language project relay", liaison_status, "Briefing Desk", "Translates project status and user feedback. If a request is unclear, it routes to planning before development.", task_id),
        worker("Linear Scout", "task intake", linear_status if integrations.get("linear") else intake_status, "Issue Desk", f"Linear connector: {integrations.get('linear', 'PLACEHOLDER_NOT_CONNECTED')}. Latest autonomous run: {latest_mainline['status'] if latest_mainline else 'NOT_STARTED'}.", latest_mainline["issue_id"] if latest_mainline else task_id),
        worker("Symphony Conductor", "run orchestration", symphony_status, "Dispatch Deck", f"Symphony adapter mode: adapter_mvp. Latest run: {latest_mainline['id'] if latest_mainline else 'NOT_STARTED'}.", latest_mainline["issue_id"] if latest_mainline else task_id),
        worker("Codex Builder", "implementation", developer_status, "Workshop", f"Branch: {branch or 'PLACEHOLDER_EMPTY_BRANCH'}; dirty tree: {dirty}", task_id),
        worker("GitHub Courier", "PR/CI truth", github_status, "Remote Gate", f"GitHub connector: {integrations.get('github', 'PLACEHOLDER_NOT_CONNECTED')}. Latest draft PR: {latest_mainline['pr_url'] if latest_mainline and latest_mainline['pr_url'] else 'LOCAL_ONLY_NO_GITHUB_PR_URL'}.", latest_mainline["issue_id"] if latest_mainline else task_id),
        worker("Gate Keeper", "quality gate", gate_status, "Test Forge", f"Latest quality gate: {quality}; manifest: {freshness}", task_id),
        worker("Evaluator", "read-only review", evaluator_status, "Review Tower", "Reviews handoff, PR draft, review pack, and manifest. Does not patch or merge.", task_id),
        worker("Human Captain", "merge authority", human_status, "Merge Bridge", f"Human decision: {latest_mainline['decision_gate'] if latest_mainline else human_decision}", task_id),
        worker("Notion Archivist", "long-term memory", notion_status, "Archive Library", f"Notion connector: {integrations.get('notion', 'PLACEHOLDER_NOT_CONNECTED')}. Writes still require explicit approval.", task_id),
        worker("n8n Bell Tower", "notification relay", n8n_status, "Signal Tower", f"n8n connector: {integrations.get('n8n', 'PLACEHOLDER_NOT_CONNECTED')}. No webhook is triggered by health checks.", task_id),
    ]


def build_workers(
    repo: Path,
    branch: str,
    dirty: bool,
    work_items: list[dict[str, Any]],
    feedback_items: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    integrations: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    active, _ = split_workers(build_all_workers(repo, branch, dirty, work_items, feedback_items, runs, integrations), runs, work_items)
    return active


def build_inactive_workers(
    repo: Path,
    branch: str,
    dirty: bool,
    work_items: list[dict[str, Any]],
    feedback_items: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    integrations: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    _, inactive = split_workers(build_all_workers(repo, branch, dirty, work_items, feedback_items, runs, integrations), runs, work_items)
    return inactive


def build_human_intervention(work_items: list[dict[str, Any]], runs: list[dict[str, Any]]) -> dict[str, Any]:
    latest_mainline = latest_run(runs)
    latest_drift = detect_run_drift(latest_mainline) if latest_mainline else []
    if latest_drift:
        return {
            "required": True,
            "level": "BLOCKED",
            "headline": "自动主线状态不一致，需要先处理。",
            "reason": latest_drift[0],
            "ask": "请先决定：修复对账漂移、重试自动主线，还是取消这次运行。",
        }
    if latest_mainline:
        gate = str(latest_mainline.get("decision_gate") or "NONE")
        if gate == "NEEDS_HUMAN_START":
            return {
                "required": True,
                "level": "WAITING",
                "headline": "自动主线在等你批准发车。",
                "reason": "任务已经合格，但还没有继续推进到下一阶段。",
                "ask": "请决定：继续运行、暂停观察，或直接取消这次主线。",
            }
        if gate == "NEEDS_HUMAN_RETRY":
            return {
                "required": True,
                "level": "BLOCKED",
                "headline": "自动主线失败后在等你拍板。",
                "reason": f"当前失败状态：{latest_mainline.get('status', MISSING)}。",
                "ask": "请决定：重试、缩小范围后重做，还是取消这次运行。",
            }
        if gate == "NEEDS_HUMAN_MERGE_DECISION":
            return {
                "required": True,
                "level": "WAITING",
                "headline": "自动主线已经到最终人工决策门。",
                "reason": "PR、质量门和 Linear proof 已准备好，剩下是你的最终方向或合并决定。",
                "ask": "请决定：进入体验/验收、继续优化，或做最终 merge 决策。",
            }
    latest = latest_item(work_items)
    if not latest:
        return {
            "required": False,
            "level": "NO_ACTION_REQUIRED",
            "headline": "还没有进入正式任务。",
            "reason": "当前没有本地任务证据。",
            "ask": "你可以输入一个方向反馈，让项目转述员先整理成任务或计划问题。",
        }
    if latest["status"] == BLOCKED:
        return {
            "required": True,
            "level": "BLOCKED",
            "headline": "最新任务卡住了，需要先处理。",
            "reason": "自动检查失败、证据过期，或某个交付材料缺失。",
            "ask": "请决定：修复阻塞、缩小范围，还是暂时搁置。",
        }
    if latest["status"] == WAITING:
        return {
            "required": True,
            "level": "WAITING",
            "headline": "最新任务正在等人工确认。",
            "reason": "开发和检查材料已到位，但是否继续、验收或合并必须由人决定。",
            "ask": "请确认：体验交付、继续优化、调整方向，或搁置。",
        }
    return {
        "required": False,
        "level": "NO_ACTION_REQUIRED",
        "headline": "当前没有必须由你处理的卡点。",
        "reason": "最新任务没有阻塞或等待人工拍板。",
        "ask": "你可以继续观察，或输入新的项目方向反馈。",
    }


def build_liaison_brief(work_items: list[dict[str, Any]], integrations: dict[str, str], feedback_items: list[dict[str, Any]], runs: list[dict[str, Any]]) -> dict[str, Any]:
    intervention = build_human_intervention(work_items, runs)
    latest = latest_item(work_items)
    delivery = latest.get("delivery_brief") if latest else None
    delivery_present = isinstance(delivery, dict) and delivery.get("status") == "PRESENT"
    return {
        "headline": intervention["headline"],
        "latest_work": latest["id"] if latest else "还没有正式任务",
        "delivery_brief": delivery if isinstance(delivery, dict) else delivery_brief_summary(Path("__missing_delivery_brief__")),
        "needs_human": intervention,
        "can_do_now": [
            "实时说明每个环节在做什么。",
            "提示哪些地方需要你做方向选择或交付确认。",
            "接收你的反馈，并转成计划讨论或正式开发任务。",
            "把最新反馈显示为可见处理卡片。",
            "交付时用通俗语言说明实现了什么、还不能做什么、下一步怎么体验。",
            "已能展示最新交付播报。" if delivery_present else "交付播报生成器已就绪，等待最新任务生成播报。",
        ],
        "cannot_do_yet": [
            "不会替你决定战略方向。",
            "不会自动合并、自动删除或自动写外部系统。",
            "不会把含糊反馈直接交给开发；会先进入计划讨论。",
            "n8n/Notion 自动归档仍需要后续明确授权和接入。",
        ],
        "currently_improving": [
            "把工程状态翻译成宏观项目状态。",
            "把人工反馈转成清晰任务或计划问题。",
            "减少用户需要审计底层技术细节的地方。",
        ],
        "external_tool_summary": {
            "linear": integrations.get("linear", "PLACEHOLDER_NOT_CONNECTED"),
            "github": integrations.get("github", "PLACEHOLDER_NOT_CONNECTED"),
            "notion": integrations.get("notion", "PLACEHOLDER_NOT_CONNECTED"),
            "n8n": integrations.get("n8n", "PLACEHOLDER_NOT_CONNECTED"),
        },
        "latest_feedback": feedback_items[0] if feedback_items else {},
    }


def build_project_understanding(
    repo: Path,
    work_items: list[dict[str, Any]],
    feedback_items: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    active_project: dict[str, Any] | None = None,
) -> dict[str, str]:
    latest_mainline = latest_run(runs)
    latest = latest_item(work_items)
    latest_feedback = feedback_items[0] if feedback_items else {}
    project_name = str((active_project or {}).get("name") or repo.name)
    if latest_mainline:
        goal = latest_mainline.get("issue_title") or latest_mainline.get("issue_id") or project_name
        gate = latest_mainline.get("decision_gate") or "NONE"
        status = latest_mainline.get("status") or MISSING
        quality = latest_mainline.get("quality_status") or MISSING
        return {
            "project_goal": f"{project_name} 当前围绕 {goal} 推进。",
            "current_phase": f"自动主线阶段：{status}。",
            "what_is_happening": f"系统正在跟踪 Linear issue {latest_mainline.get('issue_id') or 'UNKNOWN'}，质量门状态是 {quality}。",
            "why_it_matters": "这决定当前工作能否进入 PR/验收，或者需要先重试、缩小范围、取消。",
            "user_decision_needed": build_human_intervention(work_items, runs)["ask"] if gate != "NONE" else "当前没有必须由你处理的自动主线决策。",
        }
    if latest:
        delivery = latest.get("delivery_brief") if isinstance(latest.get("delivery_brief"), dict) else {}
        headline = str(delivery.get("headline") or latest["id"])
        return {
            "project_goal": f"{project_name} 当前最新事项是 {latest['id']}。",
            "current_phase": f"本地事项状态：{latest['status']}；质量门：{latest['quality_gate']}。",
            "what_is_happening": headline,
            "why_it_matters": "这条事项决定当前交付材料是否足够新、质量门是否可用、是否需要人工确认。",
            "user_decision_needed": build_human_intervention(work_items, runs)["ask"],
        }
    if latest_feedback:
        return {
            "project_goal": f"{project_name} 正在等待把反馈转成计划或任务。",
            "current_phase": f"最新反馈状态：{latest_feedback.get('status', 'WAITING')}。",
            "what_is_happening": str(latest_feedback.get("feedback") or "项目转述员已收到反馈。"),
            "why_it_matters": "反馈只有被转成清晰任务或计划问题后，才适合进入自动开发主线。",
            "user_decision_needed": str(latest_feedback.get("plain_next_step") or "等待你确认方向或补充边界。"),
        }
    return {
        "project_goal": f"{project_name} 已接入控制台，但还没有正式任务。",
        "current_phase": "等待任务输入。",
        "what_is_happening": "当前没有自动主线 run、交付事项或反馈队列。",
        "why_it_matters": "控制台需要一个 Linear issue、本地事项或用户反馈作为管控对象。",
        "user_decision_needed": "请选择一个项目、输入反馈，或从 Linear 选择一个 agent-ready issue。",
    }


def build_automation_summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    latest = latest_run(runs)
    if not latest:
        return {
            "status": "NOT_STARTED",
            "headline": "自动主线还没有正式启动。",
            "detail": "先从 Linear 选择一个合格 issue，再启动单仓库自动主线。",
            "next_action": "运行 auto_mainline discover / run，或在目标仓库里先准备好 agent:ready issue。",
            "latest_run": {},
        }
    drift = detect_run_drift(latest)
    status = "BLOCKED" if drift else latest["status"]
    if latest["decision_gate"] == "NEEDS_HUMAN_START":
        next_action = "现在由你决定是否继续发车、暂停，或直接取消这次自动主线。"
    elif latest["decision_gate"] == "NEEDS_HUMAN_RETRY":
        next_action = "现在由你决定是否重试、缩小范围后重做，或取消这次自动主线。"
    elif latest["decision_gate"] == "NEEDS_HUMAN_MERGE_DECISION":
        next_action = "现在由你看 PR、质量门和 Linear proof，然后做最终方向或 merge 决策。"
    else:
        next_action = "当前没有新增人工控制指令。继续观察状态，或根据需要发送暂停/取消/恢复命令。"
    return {
        "status": status,
        "headline": f"最新自动主线：{latest['issue_id'] or latest['id']}",
        "detail": (
            f"运行状态：{latest['status']}；决策门：{latest['decision_gate']}；质量门：{latest['quality_status']}；"
            f"PR：{latest['pr_url'] or '未打开'}；Linear：{latest['linear_state_name'] or '未记录'}。"
        ),
        "next_action": next_action,
        "drift": drift,
        "latest_run": latest,
    }


def build_event_log(work_items: list[dict[str, Any]], feedback_items: list[dict[str, Any]], runs: list[dict[str, Any]]) -> list[str]:
    if not work_items and not feedback_items and not runs:
        return ["No local artifacts found. Create an issue draft to wake the workers."]
    events: list[str] = []
    for run in runs[:3]:
        events.append(f"run:{run['id']}: status={run['status']} quality={run['quality_status']} issue={run['issue_id'] or 'UNKNOWN'}")
        for drift in detect_run_drift(run):
            events.append(f"run-drift:{run['id']}: {drift}")
    for item in feedback_items[:3]:
        events.append(f"feedback:{item.get('id')}: status={item.get('status')} decision={item.get('decision')}")
    for item in work_items[:5]:
        events.append(f"{item['id']}: status={item['status']} quality={item['quality_gate']} manifest={item['manifest']['status']}")
    return events


def build_state(
    repo: Path,
    limit: int,
    *,
    active_project: dict[str, Any] | None = None,
    integrations_repo: Path | None = None,
) -> dict[str, Any]:
    branch = run_git(repo, ["branch", "--show-current"])
    head = run_git(repo, ["rev-parse", "--short", "HEAD"])
    status_short = run_git(repo, ["status", "--short"])
    dirty = bool(status_short and status_short != "PLACEHOLDER_GIT_METADATA_NOT_AVAILABLE")
    work_items = collect_work_items(repo, limit)
    feedback_items = collect_feedback_items(repo, 5)
    runs = collect_mainline_runs(repo, 5)
    integrations = load_integrations(integrations_repo or repo)
    human_intervention = build_human_intervention(work_items, runs)
    liaison_brief = build_liaison_brief(work_items, integrations, feedback_items, runs)
    automation = build_automation_summary(runs)
    all_workers = build_all_workers(repo, branch, dirty, work_items, feedback_items, runs, integrations)
    active_workers, inactive_workers = split_workers(all_workers, runs, work_items)
    state = {
        "schema_version": 1,
        "generated_at": utc_now(),
        "local_only": True,
        "external_api_calls": "DISALLOWED_AND_NOT_USED",
        "active_project": active_project or {
            "id": repo.name,
            "name": repo.name,
            "repo_path": str(repo),
            "repo_slug": "",
            "linear_team_key": "",
            "default_branch": "main",
            "remote": "origin",
            "enabled": True,
        },
        "repo": {
            "path": str(repo),
            "branch": branch,
            "head": head,
            "dirty": dirty,
            "status_short": status_short,
        },
        "summary": {
            "work_item_count": len(work_items),
            "feedback_count": len(feedback_items),
            "mainline_run_count": len(runs),
            "latest_work_item": latest_item(work_items)["id"] if latest_item(work_items) else "PLACEHOLDER_NO_WORK_ITEM",
            "latest_mainline_run": latest_run(runs)["id"] if latest_run(runs) else "NOT_STARTED",
            "human_intervention": human_intervention["level"],
            "linear_status": integrations.get("linear", "PLACEHOLDER_NOT_CONNECTED"),
            "github_status": integrations.get("github", "PLACEHOLDER_NOT_CONNECTED"),
            "n8n_status": integrations.get("n8n", "PLACEHOLDER_NOT_CONNECTED"),
            "notion_status": integrations.get("notion", "PLACEHOLDER_NOT_CONNECTED"),
            "merge_mode": "HUMAN_ONLY",
        },
        "human_intervention": human_intervention,
        "liaison_brief": liaison_brief,
        "project_understanding": build_project_understanding(repo, work_items, feedback_items, runs, active_project),
        "automation": automation,
        "workers": active_workers,
        "inactive_workers": inactive_workers,
        "work_items": work_items,
        "feedback_items": feedback_items,
        "mainline_runs": runs,
        "event_log": build_event_log(work_items, feedback_items, runs),
    }
    return state


def main() -> int:
    args = parse_args()
    repo = Path(args.repo).expanduser().resolve()
    if not repo.exists() or not repo.is_dir():
        print(f"error: repo path is missing or not a directory: {repo}", file=sys.stderr)
        return 2
    output = Path(args.output)
    if not output.is_absolute():
        output = repo / output
    if output.exists() and output.is_dir():
        print(f"error: output path is a directory: {output}", file=sys.stderr)
        return 2
    state = build_state(repo, args.limit)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"worker status generated: {output}")
    print("note: no external API calls were made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
