#!/usr/bin/env python3
"""Single-entry autonomous mainline orchestrator."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts import opencode_job_runner
from scripts import github_connector
from scripts import linear_connector
from scripts import symphony_orchestrator

RETRYABLE_STATES = {
    symphony_orchestrator.STATE_CODEX_FAILED,
    symphony_orchestrator.STATE_QUALITY_GATE_FAILED,
    symphony_orchestrator.STATE_PR_OPEN_FAILED,
}

SUCCESS_STATES = {
    symphony_orchestrator.STATE_HUMAN_DECISION_REQUIRED,
    symphony_orchestrator.STATE_LINEAR_UPDATED,
}

STOPPED_STATES = {
    symphony_orchestrator.STATE_PAUSED,
    symphony_orchestrator.STATE_CANCELLED,
}


def emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def issue_slug(issue_id: str) -> str:
    return issue_id.lower().replace("/", "-")


def repo_path(raw_repo: str) -> Path:
    return Path(raw_repo).resolve()


def run_root(repo: Path) -> Path:
    return repo / "artifacts" / "auto-mainline-runs"


def run_path_from_id(repo: Path, run_id: str, explicit_root: str | None = None) -> Path:
    root = Path(explicit_root).resolve() if explicit_root else run_root(repo)
    return root / run_id / "run.json"


def persist_run(run_path: Path, run: dict[str, Any]) -> dict[str, Any]:
    symphony_orchestrator.write_run(run_path, run)
    return run


def has_state(run: dict[str, Any], state: str) -> bool:
    events = run.get("events") if isinstance(run.get("events"), list) else []
    return any(isinstance(event, dict) and event.get("state") == state for event in events)


def ensure_clean_repo(repo: Path) -> None:
    result = subprocess.run(["git", "status", "--short"], cwd=repo, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git status failed in {repo}")
    if result.stdout.strip():
        raise RuntimeError("target repo has uncommitted changes; clean the worktree before auto_mainline run")


def ensure_branch(repo: Path, issue_id: str) -> str:
    branch = f"work/{issue_slug(issue_id)}"
    current = subprocess.run(["git", "branch", "--show-current"], cwd=repo, capture_output=True, text=True, check=False).stdout.strip()
    if current == branch:
        return branch
    check = subprocess.run(["git", "rev-parse", "--verify", branch], cwd=repo, capture_output=True, text=True, check=False)
    command = ["git", "switch", branch] if check.returncode == 0 else ["git", "switch", "-c", branch]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"failed to switch to {branch}")
    return branch


def run_opencode(repo: Path, run: dict[str, Any], opencode_binary: str) -> dict[str, Any]:
    prompt_path = Path(run["artifacts"]["prompt_path"])
    last_message_path = Path(run["artifacts"]["last_message_path"])
    stdout_path = Path(run["artifacts"]["stdout_path"])
    stderr_path = Path(run["artifacts"]["stderr_path"])
    prompt_text = prompt_path.read_text(encoding="utf-8")
    command = opencode_job_runner.build_opencode_command(repo, prompt_path, last_message_path, opencode_binary)
    try:
        result = subprocess.run(command, cwd=repo, input=prompt_text, capture_output=True, text=True, check=False, timeout=600)
    except OSError as exc:
        result = subprocess.CompletedProcess(command, 127, "", str(exc))
    except subprocess.TimeoutExpired:
        result = subprocess.CompletedProcess(command, 124, "", "OpenCode execution timed out after 600 seconds.")
    stdout_path.write_text(result.stdout or "", encoding="utf-8")
    stderr_path.write_text(result.stderr or "", encoding="utf-8")
    return {
        "command": command,
        "returncode": result.returncode,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
        "last_message_path": str(last_message_path),
    }


def maybe_run_quality_gate(repo: Path, run: dict[str, Any]) -> dict[str, Any]:
    issue = Path(run["artifacts"]["linear_issue"])
    pr = Path(run["artifacts"]["pr_draft"])
    handoff = Path(run["artifacts"]["handoff"])
    review_pack = Path(run["artifacts"]["review_pack"])
    manifest = Path(run["artifacts"]["manifest"])
    report = Path(run["artifacts"]["quality_gate_report"])
    script = repo / "scripts" / "run_quality_gate.py"
    if not script.is_file():
        return {"ok": False, "status": "MISSING", "reason": "quality gate script missing"}
    required = [issue, pr, handoff, review_pack, manifest]
    if not all(path.is_file() for path in required):
        return {"ok": False, "status": "MISSING", "reason": "required artifacts missing before quality gate"}
    command = [
        sys.executable,
        str(script),
        "--mode",
        "candidate",
        "--issue",
        str(issue),
        "--pr",
        str(pr),
        "--handoff",
        str(handoff),
        "--review-pack",
        str(review_pack),
        "--manifest",
        str(manifest),
        "--report",
        str(report),
    ]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, check=False)
    text = report.read_text(encoding="utf-8") if report.is_file() else ""
    status = "FAILED"
    if "Status: PASSED" in text:
        status = "PASSED"
    elif "Status: FAILED" not in text and result.returncode == 0:
        status = "UNKNOWN"
    return {
        "ok": result.returncode == 0 and status == "PASSED",
        "status": status,
        "returncode": result.returncode,
        "command": command,
        "stdout": result.stdout[-2000:],
        "stderr": result.stderr[-2000:],
        "report": str(report),
    }


def proof_lines(run: dict[str, Any], quality: dict[str, Any], pr_result: dict[str, Any] | None, branch: str) -> list[str]:
    lines = [
        f"Run id: {run['id']}",
        f"Branch: {branch}",
        f"Symphony mode: {run['symphony']['mode']}",
        f"Work item dir: {run['work_item_dir']}",
        f"Decision gate: {run.get('decision_gate', symphony_orchestrator.DECISION_GATE_NONE)}",
    ]
    if quality.get("report"):
        lines.append(f"Quality gate report: {quality['report']} ({quality['status']})")
    if pr_result and pr_result.get("url"):
        lines.append(f"Draft PR: {pr_result['url']}")
    if run.get("codex", {}).get("returncode") is not None:
        lines.append(f"Codex return code: {run['codex']['returncode']}")
    return lines


def build_pr_body(run: dict[str, Any], issue: dict[str, Any], quality: dict[str, Any]) -> str:
    path = Path(run["artifacts"]["pr_draft"])
    if path.is_file():
        text = path.read_text(encoding="utf-8").strip()
        if text:
            return text
    return "\n".join(
        [
            f"# Draft PR for {issue['id']}",
            "",
            f"- Linear issue: {issue['url']}",
            f"- Run id: {run['id']}",
            f"- Quality gate: {quality.get('status', 'MISSING')}",
            f"- Handoff: {run['artifacts']['handoff']}",
            f"- Review pack: {run['artifacts']['review_pack']}",
            f"- Manifest: {run['artifacts']['manifest']}",
            "",
            "Human merge only. This automation does not approve or merge.",
        ]
    )


def update_run_control(run: dict[str, Any], args: argparse.Namespace, *, retry_count: int | None = None) -> dict[str, Any]:
    repo_slug = ""
    try:
        repo_slug = github_connector.repo_slug(getattr(args, "repo_slug", None))
    except Exception:
        repo_slug = str(getattr(args, "repo_slug", "") or "")
    return symphony_orchestrator.update_control(
        run,
        repo_slug=repo_slug,
        base_branch=getattr(args, "base_branch", "main"),
        remote=getattr(args, "remote", "origin"),
        confirm_write=bool(getattr(args, "confirm_write", False)),
        retry_count=retry_count if retry_count is not None else int((run.get("control") or {}).get("retry_count", 0)),
    )


def control_stop_requested(run: dict[str, Any], run_path: Path, phase_label: str) -> dict[str, Any] | None:
    control = run.get("control") if isinstance(run.get("control"), dict) else {}
    if control.get("cancel_requested"):
        symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_NONE)
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_CANCELLED,
            f"Run cancelled before {phase_label}.",
            actor="human",
            severity="warn",
        )
        persist_run(run_path, run)
        return {"ok": False, "run": run, "stopped": "cancelled"}
    if control.get("pause_requested"):
        symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_HUMAN_START)
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_PAUSED,
            f"Pause requested before {phase_label}.",
            actor="human",
            severity="warn",
        )
        persist_run(run_path, run)
        return {"ok": False, "run": run, "stopped": "paused"}
    return None


def prepare_run(repo: Path, issue: dict[str, Any], args: argparse.Namespace, *, retry_count: int = 0, run: dict[str, Any] | None = None) -> tuple[dict[str, Any], Path]:
    if run is None:
        work_item_dir = repo / "artifacts" / issue_slug(str(issue["id"]))
        run = symphony_orchestrator.create_run(repo, issue, work_item_dir)
    run_path = Path(run["artifacts"]["run_path"])
    prompt = symphony_orchestrator.build_prompt(issue, Path(run["work_item_dir"]), repo)
    Path(run["artifacts"]["prompt_path"]).write_text(prompt, encoding="utf-8")
    update_run_control(run, args, retry_count=retry_count)
    persist_run(run_path, run)
    return run, run_path


def finalize_failure(
    run: dict[str, Any],
    run_path: Path,
    issue: dict[str, Any],
    args: argparse.Namespace,
    *,
    failure_state: str,
    blocker: str,
    branch: str,
    pr_result: dict[str, Any] | None,
) -> dict[str, Any]:
    quality = run.get("quality_gate") if isinstance(run.get("quality_gate"), dict) else {}
    symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_HUMAN_RETRY)
    proof = proof_lines(run, quality, pr_result, branch)
    comment = linear_connector.build_proof_comment(
        issue,
        run_state=failure_state,
        value_target=issue["outcome"],
        proof=proof,
        blocker=blocker,
        decision_needed="Review failure details and decide whether to retry, narrow scope, or cancel.",
        pr_url=pr_result.get("url", "") if pr_result else "",
    )
    issue_id = str(issue["id"])
    linear_state = linear_connector.transition_issue_state(issue_id, target_state="Blocked", confirm_write=args.confirm_write)
    linear_comment = linear_connector.comment_on_issue(issue_id, body=comment, confirm_write=args.confirm_write)
    run["linear"] = {
        **(run.get("linear") if isinstance(run.get("linear"), dict) else {}),
        "final_state": linear_state,
        "comment": linear_comment,
        "summary": linear_connector.issue_summary(issue, final_state=linear_state, latest_comment=linear_comment),
    }
    symphony_orchestrator.append_event(
        run,
        symphony_orchestrator.STATE_LINEAR_UPDATED,
        "Linear proof and failure state update prepared.",
        actor="linear",
        severity="warn",
        linear_target="Blocked",
    )
    symphony_orchestrator.append_event(
        run,
        failure_state,
        "Run stopped at a retryable failure gate.",
        actor="human",
        severity="warn",
    )
    persist_run(run_path, run)
    return {"ok": False, "run": run}


def continue_run(repo: Path, run: dict[str, Any], run_path: Path, issue: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    stop = control_stop_requested(run, run_path, "dispatch")
    if stop:
        return stop

    if not has_state(run, symphony_orchestrator.STATE_ELIGIBLE):
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_ELIGIBLE,
            "Issue passed the autonomous issue contract.",
            actor="linear",
        )
        symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_NONE)
        persist_run(run_path, run)

    branch = str(run.get("branch") or "")
    if not has_state(run, symphony_orchestrator.STATE_DISPATCHED):
        branch = ensure_branch(repo, str(issue["id"]))
        run["branch"] = branch
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_DISPATCHED,
            "Symphony adapter dispatched Codex.",
            actor="symphony",
            branch=branch,
        )
        run["linear"] = {
            **(run.get("linear") if isinstance(run.get("linear"), dict) else {}),
            "state_transition": linear_connector.transition_issue_state(str(issue["id"]), target_state="Implementing", confirm_write=args.confirm_write),
        }
        persist_run(run_path, run)
    elif not branch:
        branch = ensure_branch(repo, str(issue["id"]))
        run["branch"] = branch
        persist_run(run_path, run)

    stop = control_stop_requested(run, run_path, "Codex execution")
    if stop:
        return stop

    codex = run.get("codex") if isinstance(run.get("codex"), dict) else {}
    if "returncode" not in codex:
        symphony_orchestrator.append_event(run, symphony_orchestrator.STATE_CODEX_RUNNING, "OpenCode run started.", actor="opencode")
        persist_run(run_path, run)
        run["codex"] = run_opencode(repo, run, args.opencode_binary)
        persist_run(run_path, run)
        codex = run["codex"]
        if int(codex.get("returncode", 1)) != 0:
            symphony_orchestrator.append_event(
                run,
                symphony_orchestrator.STATE_CODEX_FAILED,
                "OpenCode execution failed before quality gate.",
                actor="opencode",
                severity="error",
                returncode=codex.get("returncode"),
            )
            persist_run(run_path, run)
            return finalize_failure(
                run,
                run_path,
                issue,
                args,
                failure_state=symphony_orchestrator.STATE_CODEX_FAILED,
                blocker="OpenCode execution failed before the quality gate.",
                branch=branch,
                pr_result=None,
            )

    stop = control_stop_requested(run, run_path, "quality gate")
    if stop:
        return stop

    quality = run.get("quality_gate") if isinstance(run.get("quality_gate"), dict) else {}
    if not quality:
        run["quality_gate"] = maybe_run_quality_gate(repo, run)
        quality = run["quality_gate"]
        quality_state = (
            symphony_orchestrator.STATE_QUALITY_GATE_PASSED
            if quality.get("status") == "PASSED"
            else symphony_orchestrator.STATE_QUALITY_GATE_FAILED
        )
        symphony_orchestrator.append_event(
            run,
            quality_state,
            "Quality gate evaluated.",
            actor="quality_gate",
            severity="info" if quality_state == symphony_orchestrator.STATE_QUALITY_GATE_PASSED else "warn",
            quality_status=quality.get("status"),
        )
        persist_run(run_path, run)

    stop = control_stop_requested(run, run_path, "draft PR")
    if stop:
        return stop

    github = run.get("github") if isinstance(run.get("github"), dict) else {}
    branch_status = github_connector.branch_push_status(repo, branch, args.remote)
    github["branch_status"] = branch_status
    run["github"] = github
    pr_result = github.get("pull_request") if isinstance(github.get("pull_request"), dict) else None

    if pr_result is None:
        if not branch_status.get("ready_for_pr"):
            pr_result = {"ok": False, "dry_run": not args.confirm_write, "error": "remote branch not available for PR creation"}
            github["pull_request"] = pr_result
            symphony_orchestrator.append_event(
                run,
                symphony_orchestrator.STATE_PR_OPEN_FAILED,
                "Draft PR could not be prepared because the remote branch is unavailable.",
                actor="github",
                severity="error",
            )
            persist_run(run_path, run)
            return finalize_failure(
                run,
                run_path,
                issue,
                args,
                failure_state=symphony_orchestrator.STATE_PR_OPEN_FAILED,
                blocker="Remote branch is not available for draft PR creation.",
                branch=branch,
                pr_result=pr_result,
            )
        try:
            pr_result = github_connector.create_or_update_draft_pr(
                repo_name=github_connector.repo_slug((run.get("control") or {}).get("repo_slug") or None),
                title=f"{issue['id']}: {issue['title']}",
                body=build_pr_body(run, issue, quality),
                head_branch=branch,
                base_branch=args.base_branch,
                confirm_write=args.confirm_write,
            )
            github["pull_request"] = pr_result
            symphony_orchestrator.append_event(
                run,
                symphony_orchestrator.STATE_PR_OPENED,
                "Draft PR prepared.",
                actor="github",
                pr_url=pr_result.get("url", ""),
            )
            persist_run(run_path, run)
        except Exception as exc:
            pr_result = {"ok": False, "dry_run": not args.confirm_write, "error": str(exc)}
            github["pull_request"] = pr_result
            symphony_orchestrator.append_event(
                run,
                symphony_orchestrator.STATE_PR_OPEN_FAILED,
                "Draft PR creation failed.",
                actor="github",
                severity="error",
                error=str(exc),
            )
            persist_run(run_path, run)
            return finalize_failure(
                run,
                run_path,
                issue,
                args,
                failure_state=symphony_orchestrator.STATE_PR_OPEN_FAILED,
                blocker="Draft PR creation failed.",
                branch=branch,
                pr_result=pr_result,
            )

    if quality.get("status") != "PASSED":
        return finalize_failure(
            run,
            run_path,
            issue,
            args,
            failure_state=symphony_orchestrator.STATE_QUALITY_GATE_FAILED,
            blocker="Quality gate failed.",
            branch=branch,
            pr_result=pr_result,
        )

    symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_HUMAN_MERGE)
    proof = proof_lines(run, quality, pr_result, branch)
    comment = linear_connector.build_proof_comment(
        issue,
        run_state=symphony_orchestrator.STATE_PR_OPENED,
        value_target=issue["outcome"],
        proof=proof,
        blocker="None",
        decision_needed="Review the draft PR and choose merge, redirect, or follow-up work.",
        pr_url=pr_result.get("url", "") if pr_result else "",
    )
    linear_state = linear_connector.transition_issue_state(str(issue["id"]), target_state="Review", confirm_write=args.confirm_write)
    linear_comment = linear_connector.comment_on_issue(str(issue["id"]), body=comment, confirm_write=args.confirm_write)
    run["linear"] = {
        **(run.get("linear") if isinstance(run.get("linear"), dict) else {}),
        "final_state": linear_state,
        "comment": linear_comment,
        "summary": linear_connector.issue_summary(issue, final_state=linear_state, latest_comment=linear_comment),
    }
    symphony_orchestrator.append_event(
        run,
        symphony_orchestrator.STATE_LINEAR_UPDATED,
        "Linear proof and review-state update prepared.",
        actor="linear",
        linear_target="Review",
    )
    symphony_orchestrator.append_event(
        run,
        symphony_orchestrator.STATE_HUMAN_DECISION_REQUIRED,
        "Automation reached the human merge decision gate.",
        actor="human",
    )
    persist_run(run_path, run)
    return {"ok": True, "run": run}


def discover_command(args: argparse.Namespace) -> dict[str, Any]:
    return linear_connector.discover(team_key=args.team_key, team_id=args.team_id, limit=args.limit)


def run_command(args: argparse.Namespace) -> dict[str, Any]:
    repo = repo_path(args.repo)
    ensure_clean_repo(repo)
    issue = linear_connector.fetch_issue(args.issue)
    eligible, reasons = linear_connector.evaluate_issue(issue)
    run, run_path = prepare_run(repo, issue, args)
    if not eligible:
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_DISCOVERED,
            "Issue is ineligible for autonomous execution.",
            actor="linear",
            severity="warn",
            reasons=reasons,
        )
        persist_run(run_path, run)
        comment = linear_connector.build_proof_comment(
            issue,
            run_state=symphony_orchestrator.STATE_DISCOVERED,
            value_target=issue["outcome"],
            proof=[f"Ineligible: {reason}" for reason in reasons],
            blocker="Issue contract incomplete.",
            decision_needed="Complete the issue contract before dispatch.",
        )
        linear = linear_connector.comment_on_issue(args.issue, body=comment, confirm_write=args.confirm_write)
        run["linear"] = {"comment": linear, "summary": linear_connector.issue_summary(issue, latest_comment=linear)}
        persist_run(run_path, run)
        return {"ok": False, "run": run, "eligible": False, "reasons": reasons}
    return continue_run(repo, run, run_path, issue, args)


def load_existing_run(args: argparse.Namespace) -> tuple[Path, dict[str, Any]]:
    repo = repo_path(args.repo)
    path = run_path_from_id(repo, args.run_id, getattr(args, "run_root", None))
    if not path.is_file():
        raise RuntimeError(f"run not found: {path}")
    return path, symphony_orchestrator.load_run(path)


def status_command(args: argparse.Namespace) -> dict[str, Any]:
    _, run = load_existing_run(args)
    return {"ok": True, "run": run}


def pause_command(args: argparse.Namespace) -> dict[str, Any]:
    run_path, run = load_existing_run(args)
    symphony_orchestrator.update_control(run, pause_requested=True)
    if run.get("status") not in {symphony_orchestrator.STATE_CODEX_RUNNING, symphony_orchestrator.STATE_PAUSED}:
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_PAUSED,
            "Pause requested and applied at a safe stage boundary.",
            actor="human",
            severity="warn",
        )
        symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_HUMAN_START)
    persist_run(run_path, run)
    return {"ok": True, "run": run}


def cancel_command(args: argparse.Namespace) -> dict[str, Any]:
    run_path, run = load_existing_run(args)
    symphony_orchestrator.update_control(run, cancel_requested=True)
    if run.get("status") != symphony_orchestrator.STATE_CANCELLED:
        symphony_orchestrator.append_event(
            run,
            symphony_orchestrator.STATE_CANCELLED,
            "Run cancelled by human control command.",
            actor="human",
            severity="warn",
        )
        symphony_orchestrator.set_decision_gate(run, symphony_orchestrator.DECISION_GATE_NONE)
    persist_run(run_path, run)
    return {"ok": True, "run": run}


def resume_command(args: argparse.Namespace) -> dict[str, Any]:
    run_path, run = load_existing_run(args)
    repo = repo_path(args.repo)
    issue = run.get("issue") if isinstance(run.get("issue"), dict) else {}
    if not issue:
        raise RuntimeError("run is missing issue payload")
    if run.get("status") in SUCCESS_STATES:
        return {"ok": True, "run": run, "message": "run already completed"}
    symphony_orchestrator.update_control(run, pause_requested=False, cancel_requested=False)
    if run.get("status") == symphony_orchestrator.STATE_PAUSED:
        resume_from = str((run.get("control") or {}).get("last_safe_resume_state") or symphony_orchestrator.STATE_DISCOVERED)
        symphony_orchestrator.append_event(
            run,
            resume_from,
            "Run resumed from the last safe resume state.",
            actor="human",
        )
    persist_run(run_path, run)
    return continue_run(repo, run, run_path, issue, args)


def retry_command(args: argparse.Namespace) -> dict[str, Any]:
    old_run_path, old_run = load_existing_run(args)
    if old_run.get("status") not in RETRYABLE_STATES:
        raise RuntimeError(f"run is not retryable from status {old_run.get('status')}")
    repo = repo_path(args.repo)
    ensure_clean_repo(repo)
    issue = old_run.get("issue") if isinstance(old_run.get("issue"), dict) else {}
    if not issue:
        raise RuntimeError("run is missing issue payload")
    retry_count = int(((old_run.get("control") or {}).get("retry_count")) or 0) + 1
    run, run_path = prepare_run(repo, issue, args, retry_count=retry_count)
    run["retry_of"] = old_run.get("id", old_run_path.parent.name)
    symphony_orchestrator.append_event(
        run,
        symphony_orchestrator.STATE_DISCOVERED,
        "Retry run created from a previous failed run.",
        actor="human",
        retried_from=run["retry_of"],
    )
    persist_run(run_path, run)
    return continue_run(repo, run, run_path, issue, args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Autonomous single-repo mainline orchestrator.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("discover")
    d.add_argument("--team-key")
    d.add_argument("--team-id")
    d.add_argument("--limit", type=int, default=20)

    r = sub.add_parser("run")
    r.add_argument("--issue", required=True)
    r.add_argument("--repo", required=True)
    r.add_argument("--repo-slug")
    r.add_argument("--opencode-binary", default="opencode")
    r.add_argument("--base-branch", default="main")
    r.add_argument("--remote", default="origin")
    r.add_argument("--confirm-write", action="store_true")

    for name in ("status", "pause", "cancel", "resume", "retry"):
        p = sub.add_parser(name)
        p.add_argument("--run-id", required=True)
        p.add_argument("--repo", required=True)
        p.add_argument("--run-root")
        p.add_argument("--repo-slug")
        p.add_argument("--opencode-binary", default="opencode")
        p.add_argument("--base-branch", default="main")
        p.add_argument("--remote", default="origin")
        p.add_argument("--confirm-write", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "discover":
            emit(discover_command(args))
        elif args.cmd == "run":
            emit(run_command(args))
        elif args.cmd == "status":
            emit(status_command(args))
        elif args.cmd == "pause":
            emit(pause_command(args))
        elif args.cmd == "cancel":
            emit(cancel_command(args))
        elif args.cmd == "resume":
            emit(resume_command(args))
        elif args.cmd == "retry":
            emit(retry_command(args))
        else:
            raise RuntimeError(f"Unknown command: {args.cmd}")
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "error": str(exc)})
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
