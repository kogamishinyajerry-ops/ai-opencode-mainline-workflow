#!/usr/bin/env python3
"""Linear connector for the single-repo autonomous mainline."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any, Callable

ENDPOINT = "https://api.linear.app/graphql"

STATE_DISCOVERED = "DISCOVERED"
STATE_ELIGIBLE = "ELIGIBLE"
STATE_DISPATCHED = "DISPATCHED"
STATE_CODEX_RUNNING = "CODEX_RUNNING"
STATE_PR_OPENED = "PR_OPENED"
STATE_CI_WAITING = "CI_WAITING"
STATE_QUALITY_GATE_PASSED = "QUALITY_GATE_PASSED"
STATE_QUALITY_GATE_FAILED = "QUALITY_GATE_FAILED"
STATE_LINEAR_UPDATED = "LINEAR_UPDATED"
STATE_HUMAN_DECISION_REQUIRED = "HUMAN_DECISION_REQUIRED"


def emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def auth_header() -> str | None:
    if os.environ.get("LINEAR_API_KEY"):
        return os.environ["LINEAR_API_KEY"]
    if os.environ.get("LINEAR_OAUTH_TOKEN"):
        return f"Bearer {os.environ['LINEAR_OAUTH_TOKEN']}"
    if os.environ.get("LINEAR_TOKEN"):
        token = os.environ["LINEAR_TOKEN"]
        return token if token.lower().startswith("bearer ") else f"Bearer {token}"
    return None


def graphql(
    query: str,
    variables: dict[str, Any] | None = None,
    *,
    timeout: int = 20,
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    auth = auth_header()
    if not auth:
        raise RuntimeError("No Linear credential found. Run `source ~/.zshrc` or export LINEAR_API_KEY.")
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps({"query": query, "variables": variables or {}}).encode("utf-8"),
        headers={
            "Authorization": auth,
            "Content-Type": "application/json",
            "User-Agent": "ai-dev-mainline-workflow/linear-connector",
        },
        method="POST",
    )
    opener = open_fn or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Linear HTTP {exc.code}: {raw}") from exc
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"], ensure_ascii=False))
    return payload.get("data") or {}


def section_lines(description: str, name: str) -> list[str]:
    lines = description.splitlines()
    wanted = name.lower()
    capture = False
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        heading = stripped.lstrip("#").strip().lower() if stripped.startswith("#") else None
        if heading == wanted:
            capture = True
            continue
        if capture and stripped.startswith("#"):
            break
        if capture:
            out.append(line.rstrip())
    return out


def clean_item(line: str) -> str:
    item = line.strip()
    item = re.sub(r"^[-*]\s+\[[ xX]\]\s+", "", item)
    item = re.sub(r"^[-*]\s+", "", item)
    return item.strip()


def section_items(description: str, name: str) -> list[str]:
    return [item for item in (clean_item(line) for line in section_lines(description, name)) if item]


def section_text(description: str, name: str) -> str | None:
    items = section_items(description, name)
    return " ".join(items) if items else None


def metadata(description: str, key: str) -> str | None:
    pattern = re.compile(rf"^[-*]?\s*{re.escape(key)}\s*:\s*(.+)$", re.I)
    for section in ("Metadata", "Context"):
        for line in section_lines(description, section):
            match = pattern.match(clean_item(line))
            if match:
                value = match.group(1).strip()
                if value and not value.startswith("["):
                    return value
    return None


def run_state(issue: dict[str, Any], labels: list[str]) -> str:
    label_set = {label.lower() for label in labels}
    if "agent:blocked" in label_set:
        return "Blocked"
    if "agent:review" in label_set:
        return "Review"
    state = issue.get("state") or {}
    state_type = str(state.get("type") or "").lower()
    state_name = str(state.get("name") or "").lower()
    if state_type == "completed":
        return "Done"
    if state_type == "canceled":
        return "Cancelled"
    if "review" in state_name:
        return "Review"
    if state_type == "started":
        return "Implementing"
    return "Queued"


def normalize_issue(issue: dict[str, Any]) -> dict[str, Any]:
    description = issue.get("description") or ""
    labels = [node["name"] for node in issue.get("labels", {}).get("nodes", []) if node.get("name")]
    desired_state = metadata(description, "Desired state")
    project = issue.get("project") or None
    return {
        "id": issue.get("identifier"),
        "linear_id": issue.get("id"),
        "title": issue.get("title"),
        "url": issue.get("url"),
        "description": description,
        "repository": metadata(description, "Repository"),
        "run_state": desired_state or run_state(issue, labels),
        "agent_eligible": (metadata(description, "Agent eligible") or "").lower() in {"yes", "true", "y"} or "agent:ready" in {label.lower() for label in labels},
        "labels": labels,
        "outcome": section_text(description, "Outcome") or issue.get("title"),
        "acceptance": section_items(description, "Acceptance"),
        "boundaries": section_items(description, "Boundaries"),
        "evidence_required": section_items(description, "Evidence Required"),
        "project": {"id": project.get("id"), "name": project.get("name")} if project else None,
        "linear_state": issue.get("state"),
        "team": issue.get("team") or {},
    }


def issue_summary(
    issue: dict[str, Any],
    *,
    final_state: dict[str, Any] | None = None,
    latest_comment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    current_state = final_state.get("issue", {}).get("state") if isinstance(final_state, dict) else None
    comment_state = "MISSING"
    if isinstance(latest_comment, dict):
        if latest_comment.get("dry_run"):
            comment_state = "DRY_RUN_PREPARED"
        elif latest_comment.get("ok"):
            comment_state = "WRITTEN"
    return {
        "issue_id": issue.get("id"),
        "repository": issue.get("repository"),
        "labels": issue.get("labels", []),
        "run_state": issue.get("run_state"),
        "linear_state_name": (current_state or issue.get("linear_state") or {}).get("name", ""),
        "linear_state_type": (current_state or issue.get("linear_state") or {}).get("type", ""),
        "latest_comment_status": comment_state,
        "agent_eligible": bool(issue.get("agent_eligible")),
    }


def evaluate_issue(item: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if str(item.get("run_state", "")).lower() != "queued":
        reasons.append("run_state is not Queued")
    if not item.get("agent_eligible"):
        reasons.append("issue is not agent eligible")
    for field in ("repository", "outcome"):
        if not item.get(field):
            reasons.append(f"missing {field}")
    for field in ("acceptance", "boundaries", "evidence_required"):
        if not item.get(field):
            reasons.append(f"missing {field}")
    return not reasons, reasons


def get_teams(*, open_fn: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    data = graphql(
        """
        query MainlineTeams {
          teams(first: 50) { nodes { id key name } }
        }
        """,
        open_fn=open_fn,
    )
    return [team for team in data["teams"]["nodes"] if isinstance(team, dict)]


def select_team(team_key: str | None = None, team_id: str | None = None, *, open_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    teams = get_teams(open_fn=open_fn)
    if team_key or team_id:
        for team in teams:
            if team_id and team.get("id") == team_id:
                return team
            if team_key and str(team.get("key", "")).lower() == team_key.lower():
                return team
        raise RuntimeError(f"Team not found. Available: {teams}")
    if len(teams) == 1:
        return teams[0]
    raise RuntimeError(f"Multiple teams found; pass --team-key or --team-id. Available: {teams}")


def discover(
    *,
    team_key: str | None = None,
    team_id: str | None = None,
    limit: int = 20,
    include_completed: bool = False,
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    team = select_team(team_key, team_id, open_fn=open_fn)
    data = graphql(
        f"""
        query MainlineDiscover($teamId: String!) {{
          team(id: $teamId) {{
            id key name
            issues(first: {max(1, min(limit, 100))}, orderBy: updatedAt) {{
              nodes {{
                id identifier title description url priority createdAt updatedAt
                state {{ id name type }}
                labels {{ nodes {{ id name }} }}
                assignee {{ id name }}
                project {{ id name }}
                team {{ id key name }}
              }}
            }}
          }}
        }}
        """,
        {"teamId": team["id"]},
        open_fn=open_fn,
    )
    selected = data["team"]
    raw = [issue for issue in selected["issues"]["nodes"] if include_completed or issue["state"]["type"] not in {"completed", "canceled"}]
    items = [normalize_issue(issue) for issue in raw]
    eligible: list[dict[str, Any]] = []
    ineligible: list[dict[str, Any]] = []
    for item in items:
        ok, reasons = evaluate_issue(item)
        if ok:
            eligible.append(item)
        else:
            ineligible.append({"issue_id": item["id"], "eligible": False, "reasons": reasons})
    return {
        "ok": True,
        "team": {"id": selected["id"], "key": selected["key"], "name": selected["name"]},
        "issue_count": len(items),
        "eligible_count": len(eligible),
        "eligible": eligible,
        "ineligible": ineligible,
        "issues": items,
        "write_ready": bool(auth_header()),
    }


def fetch_issue(issue_id: str, *, open_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    data = graphql(
        """
        query MainlineIssue($id: String!) {
          issue(id: $id) {
            id identifier title description url
            state { id name type }
            labels { nodes { id name } }
            project { id name }
            team {
              id key name
              states { nodes { id name type position } }
            }
          }
        }
        """,
        {"id": issue_id},
        open_fn=open_fn,
    )
    issue = data.get("issue")
    if not issue:
        raise RuntimeError(f"Issue not found: {issue_id}")
    return normalize_issue(issue)


def build_proof_comment(
    issue: dict[str, Any],
    *,
    run_state: str,
    value_target: str,
    proof: list[str],
    blocker: str = "None",
    decision_needed: str = "Review the draft PR and merge decision.",
    risk: str = "Low - bounded single-repo automation run",
    pr_url: str = "",
) -> str:
    pr_line = f"**Draft PR:** {pr_url}" if pr_url else "**Draft PR:** not opened"
    evidence = proof or ["No proof item provided."]
    return "\n".join(
        [
            "## Autonomous Mainline Update",
            "",
            f"**Issue:** {issue.get('id')} - {issue.get('title')}",
            f"**Value Target:** {value_target}",
            f"**Run State:** {run_state}",
            f"{pr_line}",
            f"**Risk:** {risk}",
            f"**Blocker:** {blocker}",
            "**Proof:**",
            *[f"- {item}" for item in evidence],
            f"**Decision Needed:** {decision_needed}",
            "",
            "This update was written by the single-repo Symphony adapter runtime. It intentionally omits secrets and raw terminal logs.",
            "",
        ]
    )


def comment_on_issue(
    issue_id: str,
    *,
    body: str,
    confirm_write: bool = False,
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    issue = fetch_issue(issue_id, open_fn=open_fn)
    if not confirm_write and os.environ.get("LIVE_WRITE") != "1":
        return {"ok": True, "dry_run": True, "issue": issue, "body": body}
    data = graphql(
        """
        mutation MainlineComment($input: CommentCreateInput!) {
          commentCreate(input: $input) {
            success
            comment { id url body issue { id identifier title url } }
          }
        }
        """,
        {"input": {"issueId": issue["linear_id"], "body": body}},
        open_fn=open_fn,
    )
    result = data["commentCreate"]
    return {"ok": bool(result["success"]), "dry_run": False, "issue": issue, "comment": result["comment"]}


def resolve_target_state(issue: dict[str, Any], target: str) -> dict[str, Any] | None:
    nodes = ((issue.get("team") or {}).get("states") or {}).get("nodes") or []
    lower = target.strip().lower()
    for state in nodes:
        name = str(state.get("name") or "").lower()
        if name == lower:
            return state
    if lower == "queued":
        for state in nodes:
            if str(state.get("type") or "").lower() == "unstarted":
                return state
    if lower == "implementing":
        for state in nodes:
            if str(state.get("type") or "").lower() == "started":
                return state
    if lower == "review":
        for state in nodes:
            name = str(state.get("name") or "").lower()
            if "review" in name:
                return state
    if lower == "done":
        for state in nodes:
            if str(state.get("type") or "").lower() == "completed":
                return state
    if lower == "blocked":
        for state in nodes:
            name = str(state.get("name") or "").lower()
            if "block" in name:
                return state
        for state in nodes:
            if str(state.get("type") or "").lower() == "started":
                return state
    return None


def transition_issue_state(
    issue_id: str,
    *,
    target_state: str,
    confirm_write: bool = False,
    open_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    issue = fetch_issue(issue_id, open_fn=open_fn)
    target = resolve_target_state(issue, target_state)
    if not target:
        return {
            "ok": False,
            "dry_run": not (confirm_write or os.environ.get("LIVE_WRITE") == "1"),
            "issue": issue,
            "target_state": target_state,
            "error": f"no matching Linear state found for {target_state}",
        }
    if not confirm_write and os.environ.get("LIVE_WRITE") != "1":
        return {"ok": True, "dry_run": True, "issue": issue, "target_state": target_state, "target": target}
    data = graphql(
        """
        mutation MainlineState($id: String!, $input: IssueUpdateInput!) {
          issueUpdate(id: $id, input: $input) {
            success
            issue { id identifier title state { id name type } }
          }
        }
        """,
        {"id": issue["linear_id"], "input": {"stateId": target["id"]}},
        open_fn=open_fn,
    )
    result = data["issueUpdate"]
    return {"ok": bool(result["success"]), "dry_run": False, "issue": result["issue"], "target_state": target_state}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Linear connector for the autonomous mainline.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("discover")
    d.add_argument("--team-key")
    d.add_argument("--team-id")
    d.add_argument("--limit", type=int, default=20)
    d.add_argument("--include-completed", action="store_true")

    i = sub.add_parser("issue")
    i.add_argument("--issue", required=True)

    c = sub.add_parser("comment")
    c.add_argument("--issue", required=True)
    c.add_argument("--body")
    c.add_argument("--run-state", default=STATE_LINEAR_UPDATED)
    c.add_argument("--value-target", default="Publish bounded proof to Linear.")
    c.add_argument("--proof", action="append", default=[])
    c.add_argument("--blocker", default="None")
    c.add_argument("--decision-needed", default="Review output and decide whether to merge.")
    c.add_argument("--risk", default="Low - bounded single-repo automation run")
    c.add_argument("--pr-url", default="")
    c.add_argument("--confirm-write", action="store_true")

    s = sub.add_parser("state")
    s.add_argument("--issue", required=True)
    s.add_argument("--target-state", required=True)
    s.add_argument("--confirm-write", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "discover":
            emit(discover(team_key=args.team_key, team_id=args.team_id, limit=args.limit, include_completed=args.include_completed))
        elif args.cmd == "issue":
            emit(fetch_issue(args.issue))
        elif args.cmd == "comment":
            issue = fetch_issue(args.issue)
            body = args.body or build_proof_comment(
                issue,
                run_state=args.run_state,
                value_target=args.value_target,
                proof=args.proof,
                blocker=args.blocker,
                decision_needed=args.decision_needed,
                risk=args.risk,
                pr_url=args.pr_url,
            )
            emit(comment_on_issue(args.issue, body=body, confirm_write=args.confirm_write))
        elif args.cmd == "state":
            emit(transition_issue_state(args.issue, target_state=args.target_state, confirm_write=args.confirm_write))
        else:
            raise RuntimeError(f"Unknown command: {args.cmd}")
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "error": str(exc)})
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
