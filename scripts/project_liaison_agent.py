#!/usr/bin/env python3
"""Translate user-facing project feedback into local workflow intent.

This is a deterministic local helper. It does not call external APIs. It writes
plain Markdown artifacts that an OpenCode Developer or Planner can consume later.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE = ROOT / "dashboard" / "state.json"
DEFAULT_OUTPUT_DIR = ROOT / "artifacts" / "liaison-inbox"

READY_FOR_DEVELOPMENT = "READY_FOR_DEVELOPMENT"
NEEDS_PLAN_DISCUSSION = "NEEDS_PLAN_DISCUSSION"
DELIVERY_REVIEW = "DELIVERY_REVIEW"
WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
NEEDS_PLAN_INPUT = "NEEDS_PLAN_INPUT"
DELIVERY_BRIEF_READY = "DELIVERY_BRIEF_READY"

DEFAULT_OPENCODE_MODEL = "minimax-cn-coding-plan/MiniMax-M2.7-highspeed"

ACTION_WORDS = (
    "新增",
    "增加",
    "修复",
    "删除",
    "去掉",
    "改成",
    "优化",
    "汉化",
    "接入",
    "配置",
    "测试",
    "打包",
    "搁置",
    "实现",
    "展示",
    "提供",
    "记录",
    "生成",
)

UNCLEAR_MARKERS = (
    "随便",
    "你看着办",
    "更好",
    "高级",
    "智能",
    "完美",
    "成熟",
    "好用",
    "感觉",
    "不清楚",
    "可能",
)

STRATEGY_MARKERS = (
    "目标",
    "战略",
    "定位",
    "方向",
    "体验",
    "用户",
    "价值",
    "为什么",
    "是否应该",
    "先讨论",
)

DELIVERY_MARKERS = (
    "交付",
    "验收",
    "完成了吗",
    "能用了吗",
    "下一步",
    "怎么用",
    "说明",
)

USER_VIEW_DEFAULT_REASON = "项目转述员正在整理这条意见。"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a local project liaison feedback artifact.")
    parser.add_argument("--feedback", help="User feedback text.")
    parser.add_argument("--feedback-file", help="Path containing user feedback text.")
    parser.add_argument("--intent", default="general", help="User-selected intent label from dashboard.")
    parser.add_argument("--urgency", default="normal", choices=("normal", "urgent", "park"), help="User-selected urgency.")
    parser.add_argument("--state", default=str(DEFAULT_STATE), help="Dashboard state JSON path.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory for local Markdown artifact.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable result JSON.")
    return parser.parse_args()


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def slugify(value: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", value)
    slug = "-".join(tokens[:8]) or "feedback"
    return slug[:80]


def feedback_id(stamp: str, feedback: str) -> str:
    return f"{stamp}-{slugify(feedback)}"


def read_feedback(args: argparse.Namespace) -> str:
    if args.feedback_file:
        path = Path(args.feedback_file)
        if not path.is_file():
            raise ValueError(f"feedback file missing: {path}")
        return path.read_text(encoding="utf-8").strip()
    return str(args.feedback or "").strip()


def load_state(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def has_actionable_change(feedback: str) -> bool:
    return any(word in feedback for word in ACTION_WORDS)


def asks_for_strategy(feedback: str) -> bool:
    return any(word in feedback for word in STRATEGY_MARKERS)


def asks_for_delivery(feedback: str) -> bool:
    return any(word in feedback for word in DELIVERY_MARKERS)


def classify_feedback(feedback: str, *, intent: str = "general", urgency: str = "normal") -> dict[str, str]:
    text = feedback.strip()
    if not text:
        return {
            "decision": NEEDS_PLAN_DISCUSSION,
            "reason": "还没有输入反馈内容。",
            "recommended_mode": "PLAN_FIRST",
            "plain_next_step": "请先用一句话说明你想改变什么，或者你希望项目朝哪个方向走。",
        }
    if asks_for_delivery(text) and not has_actionable_change(text):
        return {
            "decision": DELIVERY_REVIEW,
            "reason": "这更像是在询问交付状态或下一步使用方式。",
            "recommended_mode": "DELIVERY_BRIEF",
            "plain_next_step": "项目转述员应先用通俗语言说明已完成、未完成、风险和可体验入口。",
        }
    actionable = has_actionable_change(text)
    too_broad = (len(text) < 18 and not actionable) or (any(marker in text for marker in UNCLEAR_MARKERS) and not actionable)
    if intent == "strategy" or (asks_for_strategy(text) and not actionable) or too_broad:
        return {
            "decision": NEEDS_PLAN_DISCUSSION,
            "reason": "反馈涉及方向、体验或目标，但还不足以直接交给开发执行。",
            "recommended_mode": "PLAN_FIRST",
            "plain_next_step": "先进入计划讨论：项目转述员把问题拆成 2-3 个选择，让用户确认方向后再开发。",
        }
    if urgency == "park":
        return {
            "decision": NEEDS_PLAN_DISCUSSION,
            "reason": "用户选择暂时搁置，需要先确认边界和恢复条件。",
            "recommended_mode": "PLAN_FIRST",
            "plain_next_step": "先记录搁置原因、恢复条件和不再投入的范围。",
        }
    return {
        "decision": READY_FOR_DEVELOPMENT,
        "reason": "反馈包含明确动作，可以转成一个本地任务草稿。",
        "recommended_mode": "DEVELOPER_WORKFLOW",
        "plain_next_step": "创建任务草稿，进入正式开发工作流；开发完成后再由项目转述员向用户说明结果。",
    }


def latest_work_item(state: dict[str, Any]) -> dict[str, Any]:
    items = state.get("work_items")
    if isinstance(items, list) and items and isinstance(items[0], dict):
        return items[0]
    return {}


def human_intervention_summary(state: dict[str, Any]) -> dict[str, Any]:
    latest = latest_work_item(state)
    workers = state.get("workers") if isinstance(state.get("workers"), list) else []
    blocked = [worker for worker in workers if isinstance(worker, dict) and worker.get("status") == "BLOCKED"]
    waiting_human = [worker for worker in workers if isinstance(worker, dict) and worker.get("name") == "Human Captain" and worker.get("status") == "WAITING"]
    if blocked:
        return {
            "required": True,
            "level": "BLOCKED",
            "headline": "有环节卡住，需要先处理。",
            "reason": f"{blocked[0].get('name', '某个环节')} 处于阻塞状态。",
            "ask": "请决定：是修复阻塞、缩小范围，还是暂停这个任务。",
        }
    if waiting_human or latest.get("status") == "WAITING":
        return {
            "required": True,
            "level": "WAITING",
            "headline": "现在主要等你拍板。",
            "reason": "自动检查和交接材料已经到位，但最终方向或合并决定必须由人确认。",
            "ask": "请确认是否继续、调整方向、进入验收，或暂时搁置。",
        }
    return {
        "required": False,
        "level": "NO_ACTION_REQUIRED",
        "headline": "当前没有必须由你处理的卡点。",
        "reason": "看板没有发现阻塞或等待人工合并的最新任务。",
        "ask": "你可以继续观察，或输入新的方向反馈。",
    }


def build_liaison_brief(state: dict[str, Any]) -> dict[str, Any]:
    summary = state.get("summary") if isinstance(state.get("summary"), dict) else {}
    intervention = human_intervention_summary(state)
    latest = latest_work_item(state)
    delivery = latest.get("delivery_brief") if isinstance(latest, dict) else None
    if not isinstance(delivery, dict):
        delivery = {"status": "MISSING", "path": "", "headline": "还没有生成交付播报。"}
    return {
        "headline": intervention["headline"],
        "needs_human": intervention,
        "latest_work": latest.get("id", summary.get("latest_work_item", "还没有任务")),
        "delivery_brief": delivery,
        "can_do_now": [
            "用通俗语言告诉你每个环节在做什么。",
            "提示是否需要你做方向选择或交付确认。",
            "接收你的反馈，并转成计划讨论或正式开发任务。",
            "在交付时说明实现了什么、还没实现什么、下一步怎么体验。",
        ],
        "cannot_do_yet": [
            "不会替你做战略方向决定。",
            "不会自动合并、自动删除或自动写外部系统。",
            "不会把含糊反馈直接丢给开发；会先进入计划讨论。",
            "n8n/Notion 自动归档仍需要后续明确接入。",
        ],
        "currently_improving": [
            "把工程状态翻译成用户能读懂的项目状态。",
            "把人工反馈转成可执行任务或计划问题。",
            "减少需要用户审计底层技术细节的地方。",
        ],
    }


def workflow_translation(feedback: str, classification: dict[str, str]) -> str:
    if classification["decision"] == READY_FOR_DEVELOPMENT:
        return "把用户反馈整理成本地任务草稿，然后进入 OpenCode Developer -> 质量门 -> 交付说明。"
    if classification["decision"] == DELIVERY_REVIEW:
        return "先生成交付播报：已完成、未完成、如何体验、需要用户确认什么。"
    return "先进入计划讨论。项目转述员用 2-3 个通俗选项和用户确认方向，再决定是否开发。"


def status_for_classification(classification: dict[str, str]) -> tuple[str, str, int, bool]:
    decision = classification["decision"]
    if decision == READY_FOR_DEVELOPMENT:
        return WAITING_CONFIRMATION, "等待你确认是否启动 OpenCode 自动处理。", 72, True
    if decision == DELIVERY_REVIEW:
        return DELIVERY_BRIEF_READY, "已转为交付说明问题，请查看交付播报。", 82, False
    return NEEDS_PLAN_INPUT, "需要先把方向讨论清楚，再进入开发。", 66, False


def decision_summary(decision: str) -> str:
    if decision == READY_FOR_DEVELOPMENT:
        return "系统理解：这是一个可以直接进入开发的具体改动。"
    if decision == DELIVERY_REVIEW:
        return "系统理解：你是在问交付状态、结果或下一步怎么体验。"
    return "系统理解：这条意见还需要先讨论计划或方向，再决定怎么做。"


def handling_summary(status: str, decision: str) -> tuple[str, str, str]:
    if status in {WAITING_CONFIRMATION, "NOT_STARTED"}:
        return (
            "WAITING",
            "还没开始",
            "处理结果：已收到，但还没开始改。需要你确认后才会启动 OpenCode。",
        )
    if status == NEEDS_PLAN_INPUT:
        return (
            "WAITING",
            "等你拍板",
            "处理结果：暂时不会直接开发，要先把方向和边界讲清楚。",
        )
    if status == DELIVERY_BRIEF_READY or decision == DELIVERY_REVIEW:
        return (
            "READY",
            "已转成交付说明",
            "处理结果：这条意见已经按交付说明处理，不会额外扩开发范围。",
        )
    if status == "CODEX_QUEUED":
        return (
            "ACTIVE",
            "准备处理中",
            "处理结果：已经进入开发队列，马上会开始处理这条意见。",
        )
    if status == "CODEX_RUNNING":
        return (
            "ACTIVE",
            "处理中",
            "处理结果：正在按这条意见改动本地项目。",
        )
    if status == "CODEX_PASSED":
        return (
            "READY",
            "已处理",
            "处理结果：这条意见已经处理完成，正在等待交付播报刷新。",
        )
    if status == "CODEX_FAILED":
        return (
            "BLOCKED",
            "处理失败",
            "处理结果：OpenCode 执行失败，这条意见还没有完整落地。",
        )
    if status == "BLOCKED_AUTO_START_UNAVAILABLE":
        return (
            "BLOCKED",
            "卡住了",
            "处理结果：系统知道要改什么，但自动启动 OpenCode 失败了。",
        )
    return (
        "WAITING",
        "等待中",
        "处理结果：这条意见已经入队，等待进入下一步。",
    )


def result_hint(status: str, decision: str) -> str:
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
    state, label, handling_text = handling_summary(status, decision)
    data["user_view"] = {
        "decision_summary": decision_summary(decision),
        "decision_reason": f"判断原因：{reason}",
        "handling_state": state,
        "handling_label": label,
        "handling_summary": handling_text,
        "result_hint": result_hint(status, decision),
    }
    return data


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
        WAITING_CONFIRMATION: 3,
        NEEDS_PLAN_INPUT: 3,
        DELIVERY_BRIEF_READY: 5,
        "CODEX_QUEUED": 4,
        "CODEX_RUNNING": 4,
        "CODEX_PASSED": 5,
        "CODEX_FAILED": 4,
        "BLOCKED_AUTO_START_UNAVAILABLE": 3,
    }
    active_index = active_by_status.get(status, 2)
    stages: list[dict[str, str]] = []
    for index, (label, detail) in enumerate(labels):
        state = "done" if index < active_index else "current" if index == active_index else "pending"
        stages.append({"label": label, "detail": detail, "state": state})
    return stages


def build_feedback_record(
    *,
    item_id: str,
    created_at: str,
    feedback: str,
    classification: dict[str, str],
    artifact_path: Path,
    intent: str,
    urgency: str,
) -> dict[str, Any]:
    status, current_stage, progress, can_start = status_for_classification(classification)
    record = {
        "id": item_id,
        "created_at": created_at,
        "updated_at": created_at,
        "feedback": feedback,
        "intent": intent,
        "urgency": urgency,
        "decision": classification["decision"],
        "reason": classification["reason"],
        "recommended_mode": classification["recommended_mode"],
        "plain_next_step": classification["plain_next_step"],
        "status": status,
        "current_stage": current_stage,
        "progress_percent": progress,
        "can_start_opencode": can_start,
        "artifact": str(artifact_path),
        "json_path": str(artifact_path.with_suffix(".json")),
        "opencode": {
            "status": "NOT_STARTED",
            "model": DEFAULT_OPENCODE_MODEL,
            "manual_command": "",
            "job_path": "",
            "last_message_path": "",
            "error": "",
        },
        "stages": stage_list(status),
    }
    return enrich_feedback_record(record)


def write_feedback_record(path: Path, record: dict[str, Any]) -> None:
    path.write_text(json.dumps(enrich_feedback_record(record), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_feedback_record(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return enrich_feedback_record(data) if isinstance(data, dict) else {}


def list_feedback_items(output_dir: Path, limit: int = 5) -> list[dict[str, Any]]:
    if not output_dir.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in output_dir.glob("*.json"):
        record = read_feedback_record(path)
        if record:
            records.append(record)
    records.sort(key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""), reverse=True)
    return records[: max(limit, 0)]


def build_artifact(feedback: str, classification: dict[str, str], state: dict[str, Any], *, intent: str, urgency: str) -> str:
    brief = build_liaison_brief(state)
    delivery = brief["delivery_brief"]
    delivery_path = delivery.get("path") or "尚未生成"
    return f"""# 项目转述员反馈单

生成时间：{utc_now()}

状态：LOCAL_ONLY

这份反馈单只写入本地文件，不调用外部 API，不自动创建任务，不自动合并。

## 给用户的通俗结论

{classification['plain_next_step']}

## 用户原话

> {feedback}

## 用户选择

- 反馈类型：{intent}
- 紧急程度：{urgency}

## 清晰度判断

- 结论：{classification['decision']}
- 原因：{classification['reason']}
- 推荐模式：{classification['recommended_mode']}

## 转译给工作流

{workflow_translation(feedback, classification)}

## 当前项目播报

- 最新任务：{brief['latest_work']}
- 是否需要人工介入：{brief['needs_human']['level']}
- 交付播报：{delivery.get('status')}
- 交付播报位置：{delivery_path}
- 原因：{brief['needs_human']['reason']}
- 建议问用户：{brief['needs_human']['ask']}

## 后续动作

- 如果结论是 `READY_FOR_DEVELOPMENT`：创建本地任务草稿，再进入正式开发工作流。
- 如果结论是 `NEEDS_PLAN_DISCUSSION`：先向用户解释 2-3 个选择，等待用户批准后再开发。
- 如果结论是 `DELIVERY_REVIEW`：先生成面向用户的交付说明，不新增开发范围。
"""


def write_feedback_artifact(
    feedback: str,
    *,
    state: dict[str, Any],
    output_dir: Path,
    intent: str = "general",
    urgency: str = "normal",
) -> dict[str, Any]:
    classification = classify_feedback(feedback, intent=intent, urgency=urgency)
    output_dir.mkdir(parents=True, exist_ok=True)
    created_at = utc_now()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    item_id = feedback_id(stamp, feedback)
    filename = f"{item_id}.md"
    path = output_dir / filename
    path.write_text(build_artifact(feedback, classification, state, intent=intent, urgency=urgency), encoding="utf-8")
    record = build_feedback_record(
        item_id=item_id,
        created_at=created_at,
        feedback=feedback,
        classification=classification,
        artifact_path=path,
        intent=intent,
        urgency=urgency,
    )
    write_feedback_record(path.with_suffix(".json"), record)
    return {
        "ok": True,
        "decision": classification["decision"],
        "recommended_mode": classification["recommended_mode"],
        "plain_next_step": classification["plain_next_step"],
        "delivery_brief": build_liaison_brief(state)["delivery_brief"],
        "artifact": str(path),
        "feedback_item": record,
        "feedback_items": list_feedback_items(output_dir),
    }


def main() -> int:
    args = parse_args()
    try:
        feedback = read_feedback(args)
        state = load_state(Path(args.state))
        result = write_feedback_artifact(
            feedback,
            state=state,
            output_dir=Path(args.output_dir),
            intent=args.intent,
            urgency=args.urgency,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"liaison feedback artifact created: {result['artifact']}")
        print(f"decision: {result['decision']}")
        print(result["plain_next_step"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
