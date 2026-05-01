#!/usr/bin/env python3
"""Start and track local OpenCode CLI jobs for dashboard feedback.

OpenCode替代Codex的job runner适配器。
OpenCode CLI: opencode run "prompt" --dir {repo} --format json --dangerously-skip-permissions

This helper only starts local OpenCode after an explicit dashboard request. It does
not call Linear, GitHub, Notion, n8n, or other external workflow APIs. OpenCode may
modify the local workspace when the user confirms the browser action.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INBOX = ROOT / "artifacts" / "liaison-inbox"
DEFAULT_JOB_DIR = ROOT / "artifacts" / "opencode-jobs"
DEFAULT_MODEL = "minimax-cn-coding-plan/MiniMax-M2.7-highspeed"
BLOCKED_AUTO_START_UNAVAILABLE = "BLOCKED_AUTO_START_UNAVAILABLE"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create, start, or run local OpenCode feedback jobs.")
    parser.add_argument("--repo", default=str(ROOT), help="Repository path.")
    parser.add_argument("--feedback-id", help="Feedback item id from artifacts/liaison-inbox.")
    parser.add_argument("--opencode-binary", default="opencode", help="OpenCode CLI binary path or name.")
    parser.add_argument("--job-dir", default=str(DEFAULT_JOB_DIR), help="Directory for job JSON and logs.")
    parser.add_argument("--launch", action="store_true", help="Launch the job asynchronously after creating it.")
    parser.add_argument("--run-job", help="Internal: run an existing job JSON and update its status.")
    return parser.parse_args()


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def find_feedback_json(repo: Path, feedback_id: str) -> Path:
    inbox = repo / "artifacts" / "liaison-inbox"
    candidate = inbox / f"{feedback_id}.json"
    if candidate.is_file():
        return candidate
    for path in inbox.glob("*.json"):
        data = load_json(path)
        if data.get("id") == feedback_id:
            return path
    raise ValueError(f"feedback item not found: {feedback_id}")


def build_prompt(feedback: dict[str, Any]) -> str:
    return f"""你是这套本地 AI 开发工作流里的 OpenCode Developer (由Minimax-M2.7-highspeed驱动)。

用户反馈：
{feedback.get('feedback', '')}

项目转述员判断：
- 结论：{feedback.get('decision', '')}
- 推荐模式：{feedback.get('recommended_mode', '')}
- 原因：{feedback.get('reason', '')}
- 下一步：{feedback.get('plain_next_step', '')}

执行边界：
- 只处理这条反馈对应的最小可交付改动。
- 不自动写 Linear、GitHub、Notion、n8n。
- 不自动 merge，不自动删除文件。
- 如果需求不够清晰，先补计划/交付说明，不要硬做。
- 完成后运行合适的本地测试，并说明验证结果。

重要：你现在运行在 OpenCode CLI 环境下。请直接执行任务，把结果写入到仓库中。
"""


def build_opencode_command(repo: Path, prompt_path: Path, opencode_binary: str = "opencode") -> list[str]:
    import shutil
    resolved = shutil.which(opencode_binary) if not Path(opencode_binary).is_file() else str(Path(opencode_binary))
    if not resolved:
        raise FileNotFoundError(opencode_binary)

    prompt_content = prompt_path.read_text(encoding="utf-8") if prompt_path.is_file() else ""

    return [
        resolved,
        "run",
        prompt_content,
        "--dir",
        str(repo),
        "--format",
        "json",
        "--dangerously-skip-permissions",
    ]


def trim_text(value: str, limit: int = 4000) -> str:
    if len(value) <= limit:
        return value
    return value[-limit:]


def stage_list(status: str) -> list[dict[str, str]]:
    labels = [
        ("已收到", "反馈已经写入本地收件箱。"),
        ("已转译", "项目转述员已经判断它属于计划、开发或交付说明。"),
        ("已入队", "反馈已经进入看板处理队列。"),
        ("等待确认", "需要你确认下一步，或启动 OpenCode 处理。"),
        ("处理中", "OpenCode 或人工流程正在处理。"),
        ("交付说明", "处理结果会回到交付播报。"),
    ]
    active_by_status = {
        "WAITING_CONFIRMATION": 3,
        "NEEDS_PLAN_INPUT": 3,
        "DELIVERY_BRIEF_READY": 5,
        "OPENCODE_QUEUED": 4,
        "OPENCODE_RUNNING": 4,
        "OPENCODE_PASSED": 5,
        "OPENCODE_FAILED": 4,
        BLOCKED_AUTO_START_UNAVAILABLE: 3,
    }
    active_index = active_by_status.get(status, 2)
    stages: list[dict[str, str]] = []
    for index, (label, detail) in enumerate(labels):
        state = "done" if index < active_index else "current" if index == active_index else "pending"
        stages.append({"label": label, "detail": detail, "state": state})
    return stages


def update_feedback(feedback_json: Path, **updates: Any) -> None:
    data = load_json(feedback_json)
    if not data:
        return
    data.update({key: value for key, value in updates.items() if key != "opencode"})
    opencode_data = data.get("opencode") if isinstance(data.get("opencode"), dict) else {}
    opencode_data.update(updates.get("opencode", {}))
    data["opencode"] = opencode_data
    data["updated_at"] = utc_now()
    status = str(data.get("status") or "")
    data["stages"] = stage_list(status)
    write_json(feedback_json, data)


def parse_ndjson_output(ndjson_text: str) -> list[dict[str, Any]]:
    events = []
    for line in ndjson_text.strip().split("\n"):
        line = line.strip()
        if line:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return events


def extract_execution_result(events: list[dict[str, Any]]) -> tuple[bool, str, list[str]]:
    success = False
    error_message = ""
    tool_results = []
    final_text = ""
    has_error = False

    for event in events:
        event_type = event.get("type", "")
        part = event.get("part", {})

        if event_type == "step_finish":
            reason = part.get("reason", "")
            if reason == "stop" and not has_error:
                success = True

        elif event_type == "tool_use":
            tool_name = part.get("tool", "")
            state = part.get("state", {})
            status = state.get("status", "")

            if status == "completed":
                output = state.get("output", "")
                tool_results.append(f"{tool_name}: {output}")
            elif status == "error":
                has_error = True
                error = state.get("error", "")
                tool_results.append(f"{tool_name} ERROR: {error}")
                error_message = error

        elif event_type == "text":
            final_text = part.get("text", "")

    if has_error:
        success = False

    return success, error_message, tool_results


def unavailable_job(repo: Path, feedback_json: Path, reason: str, job_dir: Path) -> dict[str, Any]:
    feedback = load_json(feedback_json)
    job_id = str(feedback.get("id") or feedback_json.stem)
    prompt_path = job_dir / f"{job_id}-prompt.md"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(build_prompt(feedback), encoding="utf-8")
    manual_command = f"opencode run \"$(cat {prompt_path})\" --dir {repo} --dangerously-skip-permissions"
    update_feedback(
        feedback_json,
        status=BLOCKED_AUTO_START_UNAVAILABLE,
        current_stage="自动启动不可用。请复制指令手动交给 OpenCode。",
        progress_percent=74,
        can_start_opencode=False,
        opencode={
            "status": BLOCKED_AUTO_START_UNAVAILABLE,
            "model": DEFAULT_MODEL,
            "reason": reason,
            "manual_command": manual_command,
            "prompt_path": str(prompt_path),
            "error": reason,
        },
    )
    return {
        "ok": False,
        "status": BLOCKED_AUTO_START_UNAVAILABLE,
        "error": reason,
        "manual_command": manual_command,
        "prompt_path": str(prompt_path),
    }


def create_job(repo: Path, feedback_json: Path, job_dir: Path, opencode_binary: str = "opencode") -> dict[str, Any]:
    feedback = load_json(feedback_json)
    if not feedback:
        raise ValueError(f"invalid feedback json: {feedback_json}")
    if feedback.get("decision") != "READY_FOR_DEVELOPMENT":
        raise ValueError("only READY_FOR_DEVELOPMENT feedback can start OpenCode")
    job_id = str(feedback.get("id") or feedback_json.stem)
    job_path = job_dir / f"{job_id}.json"
    prompt_path = job_dir / f"{job_id}-prompt.md"
    last_message_path = job_dir / f"{job_id}-last-message.md"
    stdout_path = job_dir / f"{job_id}-stdout.txt"
    stderr_path = job_dir / f"{job_id}-stderr.txt"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(build_prompt(feedback), encoding="utf-8")

    import shutil
    resolved = shutil.which(opencode_binary) if not Path(opencode_binary).is_file() else str(Path(opencode_binary))
    prompt_content = prompt_path.read_text(encoding="utf-8")
    command = [
        resolved,
        "run",
        prompt_content,
        "--dir",
        str(repo),
        "--format",
        "json",
        "--dangerously-skip-permissions",
    ]
    manual_command = f"opencode run \"$(cat {prompt_path})\" --dir {repo} --dangerously-skip-permissions"

    job = {
        "id": job_id,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "status": "OPENCODE_QUEUED",
        "job_path": str(job_path),
        "repo": str(repo),
        "feedback_id": job_id,
        "feedback_json": str(feedback_json),
        "model": DEFAULT_MODEL,
        "command": command,
        "manual_command": manual_command,
        "prompt_path": str(prompt_path),
        "last_message_path": str(last_message_path),
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
        "returncode": None,
        "error": "",
    }
    write_json(job_path, job)
    update_feedback(
        feedback_json,
        status="OPENCODE_QUEUED",
        current_stage="已生成 OpenCode 执行任务，等待启动。",
        progress_percent=78,
        can_start_opencode=False,
        opencode={
            "status": "OPENCODE_QUEUED",
            "model": DEFAULT_MODEL,
            "job_path": str(job_path),
            "manual_command": manual_command,
            "prompt_path": str(prompt_path),
            "last_message_path": str(last_message_path),
            "error": "",
        },
    )
    return job


def run_job_file(job_path: Path) -> int:
    job = load_json(job_path)
    if not job:
        print(f"error: invalid job json: {job_path}", file=sys.stderr)
        return 2
    feedback_json = Path(str(job.get("feedback_json")))
    job["status"] = "OPENCODE_RUNNING"
    job["started_at"] = utc_now()
    job["updated_at"] = job["started_at"]
    write_json(job_path, job)
    update_feedback(
        feedback_json,
        status="OPENCODE_RUNNING",
        current_stage="OpenCode 正在本地处理，请等待质量门和交付播报更新。",
        progress_percent=88,
        can_start_opencode=False,
        opencode={"status": "OPENCODE_RUNNING", "job_path": str(job_path), "error": ""},
    )
    stdout_path = Path(str(job["stdout_path"]))
    stderr_path = Path(str(job["stderr_path"]))
    command = [str(part) for part in job["command"]]

    env = os.environ.copy()
    env["OPENCODE_LOG_LEVEL"] = "ERROR"

    try:
        result = subprocess.run(
            command,
            cwd=str(job["repo"]),
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=600,
        )
    except OSError as exc:
        result = subprocess.CompletedProcess(command, 127, "", str(exc))
    except subprocess.TimeoutExpired:
        result = subprocess.CompletedProcess(command, 124, "", "OpenCode execution timed out after 600 seconds.")

    stdout_path.write_text(result.stdout or "", encoding="utf-8")
    stderr_path.write_text(result.stderr or "", encoding="utf-8")

    events = parse_ndjson_output(result.stdout or "")
    success, error_message, tool_results = extract_execution_result(events)

    status = "OPENCODE_PASSED" if success else "OPENCODE_FAILED"
    now = utc_now()

    final_text = ""
    for event in events:
        if event.get("type") == "text":
            final_text = event.get("part", {}).get("text", "")

    last_message_content = final_text or ("\n".join(tool_results) if tool_results else error_message)
    last_message_path = Path(str(job.get("last_message_path", "")))
    if last_message_path.parent.exists():
        last_message_path.write_text(last_message_content, encoding="utf-8")

    job.update(
        {
            "status": status,
            "updated_at": now,
            "finished_at": now,
            "returncode": 0 if success else (result.returncode or 1),
            "stdout_tail": trim_text(result.stdout or ""),
            "stderr_tail": trim_text(result.stderr or ""),
            "error": error_message if not success else "",
            "tool_results": tool_results,
            "final_text": trim_text(last_message_content, 2000),
        }
    )
    write_json(job_path, job)
    update_feedback(
        feedback_json,
        status=status,
        current_stage="OpenCode 已完成处理，等待看板刷新交付结果。" if status == "OPENCODE_PASSED" else "OpenCode 执行失败，请查看失败原因或复制指令手动处理。",
        progress_percent=100 if status == "OPENCODE_PASSED" else 92,
        can_start_opencode=False,
        opencode={
            "status": status,
            "job_path": str(job_path),
            "last_message_path": str(job.get("last_message_path") or ""),
            "returncode": 0 if success else (result.returncode or 1),
            "error": error_message if not success else "",
            "tool_results": tool_results,
        },
    )
    return 0 if success else 1


def start_opencode_job(
    feedback_id: str,
    *,
    repo: Path,
    opencode_binary: str = "opencode",
    job_dir: Path | None = None,
    launch: bool = True,
) -> tuple[int, dict[str, Any]]:
    job_dir = job_dir or (repo / "artifacts" / "opencode-jobs")
    try:
        feedback_json = find_feedback_json(repo, feedback_id)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    try:
        job = create_job(repo, feedback_json, job_dir, opencode_binary)
    except FileNotFoundError:
        return 503, unavailable_job(repo, feedback_json, f"没有找到 OpenCode CLI：{opencode_binary}", job_dir)
    except ValueError as exc:
        return 409, {"ok": False, "error": str(exc)}
    if launch:
        runner = Path(__file__).resolve()
        subprocess.Popen(
            [sys.executable, str(runner), "--run-job", str(job_dir / f"{job['id']}.json")],
            cwd=str(repo),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return 200, {"ok": True, "status": "OPENCODE_QUEUED", "job": job}


def main() -> int:
    args = parse_args()
    if args.run_job:
        return run_job_file(Path(args.run_job))
    if not args.feedback_id:
        print("error: --feedback-id is required unless --run-job is used", file=sys.stderr)
        return 2
    status, payload = start_opencode_job(
        args.feedback_id,
        repo=Path(args.repo).resolve(),
        opencode_binary=args.opencode_binary,
        job_dir=Path(args.job_dir).resolve(),
        launch=args.launch,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if status < 400 else 1


if __name__ == "__main__":
    raise SystemExit(main())