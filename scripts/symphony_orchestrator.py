#!/usr/bin/env python3
"""MVP Symphony adapter for the autonomous mainline."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

STATE_DISCOVERED = "DISCOVERED"
STATE_ELIGIBLE = "ELIGIBLE"
STATE_DISPATCHED = "DISPATCHED"
STATE_CODEX_RUNNING = "CODEX_RUNNING"
STATE_CODEX_FAILED = "CODEX_FAILED"
STATE_PR_OPENED = "PR_OPENED"
STATE_PR_OPEN_FAILED = "PR_OPEN_FAILED"
STATE_CI_WAITING = "CI_WAITING"
STATE_QUALITY_GATE_PASSED = "QUALITY_GATE_PASSED"
STATE_QUALITY_GATE_FAILED = "QUALITY_GATE_FAILED"
STATE_LINEAR_UPDATED = "LINEAR_UPDATED"
STATE_HUMAN_DECISION_REQUIRED = "HUMAN_DECISION_REQUIRED"
STATE_PAUSED = "PAUSED"
STATE_CANCELLED = "CANCELLED"

DECISION_GATE_NONE = "NONE"
DECISION_GATE_HUMAN_START = "NEEDS_HUMAN_START"
DECISION_GATE_HUMAN_RETRY = "NEEDS_HUMAN_RETRY"
DECISION_GATE_HUMAN_MERGE = "NEEDS_HUMAN_MERGE_DECISION"

SAFE_RESUME_STATES = {
    STATE_DISCOVERED,
    STATE_ELIGIBLE,
    STATE_DISPATCHED,
    STATE_QUALITY_GATE_PASSED,
    STATE_QUALITY_GATE_FAILED,
    STATE_CODEX_FAILED,
    STATE_PR_OPENED,
    STATE_PR_OPEN_FAILED,
    STATE_LINEAR_UPDATED,
    STATE_HUMAN_DECISION_REQUIRED,
    STATE_PAUSED,
    STATE_CANCELLED,
}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def slugify(value: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", value)
    slug = "-".join(tokens[:8]) or "run"
    return slug[:80].lower()


def run_id(issue_id: str) -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{slugify(issue_id)}"


def create_run(repo: Path, issue: dict[str, Any], work_item_dir: Path, run_root: Path | None = None) -> dict[str, Any]:
    root = run_root or (repo / "artifacts" / "auto-mainline-runs")
    run_name = run_id(str(issue.get("id") or issue.get("title") or "run"))
    run_dir = root / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "id": run_name,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "repo": str(repo),
        "status": STATE_DISCOVERED,
        "decision_gate": DECISION_GATE_HUMAN_START,
        "issue": issue,
        "work_item_dir": str(work_item_dir),
        "symphony": {
            "mode": "adapter_mvp",
            "orchestrated": True,
            "sdk_connected": False,
            "note": "MVP adapter protocol; local Python runtime owns execution.",
        },
        "artifacts": {
            "prompt_path": str(run_dir / "prompt.md"),
            "last_message_path": str(run_dir / "codex-last-message.md"),
            "stdout_path": str(run_dir / "codex-stdout.txt"),
            "stderr_path": str(run_dir / "codex-stderr.txt"),
            "run_path": str(run_dir / "run.json"),
            "quality_gate_report": str(work_item_dir / "quality_gate_report.md"),
            "pr_draft": str(work_item_dir / "pr_draft.md"),
            "handoff": str(work_item_dir / "handoff.md"),
            "review_pack": str(work_item_dir / "review_pack.md"),
            "manifest": str(work_item_dir / "manifest.json"),
            "linear_issue": str(work_item_dir / "linear_issue_draft.md"),
        },
        "control": {
            "version": 1,
            "repo_slug": "",
            "base_branch": "main",
            "remote": "origin",
            "confirm_write": False,
            "pause_requested": False,
            "cancel_requested": False,
            "retry_count": 0,
            "last_safe_resume_state": STATE_DISCOVERED,
        },
        "events": [],
    }
    write_run(run_dir / "run.json", data)
    return data


def write_run(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_run(path: Path) -> dict[str, Any]:
    run = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(run, dict):
        raise RuntimeError(f"invalid run payload: {path}")
    control = run.get("control") if isinstance(run.get("control"), dict) else {}
    control.setdefault("version", 1)
    control.setdefault("repo_slug", "")
    control.setdefault("base_branch", "main")
    control.setdefault("remote", "origin")
    control.setdefault("confirm_write", False)
    control.setdefault("pause_requested", False)
    control.setdefault("cancel_requested", False)
    control.setdefault("retry_count", 0)
    control.setdefault("last_safe_resume_state", run.get("status") or STATE_DISCOVERED)
    run["control"] = control
    run.setdefault("decision_gate", DECISION_GATE_NONE)
    events = run.get("events")
    if not isinstance(events, list):
        run["events"] = []
    return run


def set_decision_gate(run: dict[str, Any], gate: str) -> dict[str, Any]:
    run["decision_gate"] = gate
    return run


def update_control(run: dict[str, Any], **values: Any) -> dict[str, Any]:
    control = run.get("control") if isinstance(run.get("control"), dict) else {}
    control.update(values)
    run["control"] = control
    return run


def append_event(
    run: dict[str, Any],
    state: str,
    detail: str,
    *,
    actor: str = "symphony",
    severity: str = "info",
    **extra: Any,
) -> dict[str, Any]:
    event = {
        "at": utc_now(),
        "state": state,
        "detail": detail,
        "actor": actor,
        "severity": severity,
    }
    if extra:
        event["extra"] = extra
    run["status"] = state
    run["updated_at"] = event["at"]
    events = run.get("events") if isinstance(run.get("events"), list) else []
    events.append(event)
    run["events"] = events
    if state in SAFE_RESUME_STATES:
        update_control(run, last_safe_resume_state=state)
    return run


def build_prompt(issue: dict[str, Any], work_item_dir: Path, control_repo: Path) -> str:
    acceptance = "\n".join(f"- {item}" for item in issue.get("acceptance", [])) or "- 无"
    boundaries = "\n".join(f"- {item}" for item in issue.get("boundaries", [])) or "- 无"
    evidence = "\n".join(f"- {item}" for item in issue.get("evidence_required", [])) or "- 无"
    return f"""你是单仓库自动主线里的 OpenCode 执行层（由Minimax-M2.7-highspeed驱动），当前由 Symphony MVP adapter 调度。

任务来源：真实 Linear issue `{issue.get('id')}`
标题：{issue.get('title')}
目标仓库：{issue.get('repository')}

## Outcome

{issue.get('outcome')}

## Acceptance

{acceptance}

## Boundaries

{boundaries}

## Evidence Required

{evidence}

## 执行要求

- 只实现这个 issue 的最小闭环改动，不扩大范围。
- 必须把工作产物写到 `{work_item_dir}`。
- 必须生成或刷新这些文件：
  - `linear_issue_draft.md`
  - `pr_draft.md`
  - `handoff.md`
  - `review_pack.md`
  - `manifest.json`
  - `quality_gate_report.md`
- 如果仓库里已有 `{control_repo / 'scripts' / 'run_quality_gate.py'}` 一类脚本，优先复用现有脚本，不自造新格式。
- 不自动 merge，不关闭 issue，不写 Notion/n8n。
- 最后说明测试/验证结果、风险、以及是否已达到人工决策点。
"""
