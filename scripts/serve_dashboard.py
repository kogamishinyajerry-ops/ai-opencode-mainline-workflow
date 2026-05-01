#!/usr/bin/env python3
"""Serve the local pixel dashboard with fresh state.

This is a local static server. It does not call external APIs unless
--check-integrations is explicitly provided, and even then integration checks are
read-only health probes.
"""

from __future__ import annotations

import argparse
import http.server
import importlib.util
import json
import os
import socket
import socketserver
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "dashboard"
RUNTIME_ENV_FILES: list[str] = []


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the local pixel worker dashboard.")
    parser.add_argument("--repo", default=str(ROOT), help="Repository path.")
    parser.add_argument("--host", default="127.0.0.1", help="Host/interface to bind.")
    parser.add_argument("--port", type=int, default=8876, help="Preferred port.")
    parser.add_argument("--open", action="store_true", help="Open the dashboard in the default browser.")
    parser.add_argument("--check-integrations", action="store_true", help="Run read-only integration health checks before serving.")
    parser.add_argument("--env-file", action="append", default=[], help="Env file passed to check_integrations.py. Repeatable.")
    parser.add_argument("--no-state-refresh", action="store_true", help="Do not regenerate dashboard/state.json before serving.")
    return parser.parse_args()


def load_module(path: Path, name: str):
    root_text = str(ROOT)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def registry_module():
    return load_module(ROOT / "scripts" / "project_registry.py", "project_registry")


def active_project(fallback_repo: Path, project_id: str = "") -> dict[str, object]:
    registry = registry_module()
    return registry.active_project(DASHBOARD, fallback_repo, project_id)


def project_repo(project: dict[str, object]) -> Path:
    return Path(str(project.get("repo_path") or ROOT)).expanduser().resolve()


def refresh_state(repo: Path, project: dict[str, object] | None = None) -> dict[str, object]:
    selected = project or active_project(repo)
    target_repo = project_repo(selected)
    generator = load_module(ROOT / "scripts" / "generate_worker_status.py", "generate_worker_status")
    state = generator.build_state(target_repo.resolve(), 8, active_project=selected, integrations_repo=ROOT)
    output = DASHBOARD / "state.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    import json

    output.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return state


def run_integration_check(env_files: list[str]) -> None:
    command = [sys.executable, str(ROOT / "scripts" / "check_integrations.py"), "--output", str(DASHBOARD / "integrations.json")]
    for env_file in env_files:
        command.extend(["--env-file", env_file])
    subprocess.run(
        command,
        cwd=ROOT,
        check=False,
    )


def load_runtime_env() -> None:
    if not RUNTIME_ENV_FILES:
        return
    checker = load_module(ROOT / "scripts" / "check_integrations.py", "check_integrations_runtime")
    checker.load_env_files(RUNTIME_ENV_FILES)


def port_available(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def choose_port(host: str, preferred: int) -> int:
    for port in range(preferred, preferred + 50):
        if port_available(host, port):
            return port
    raise RuntimeError(f"no available port from {preferred} to {preferred + 49}")


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def resolve_project_from_payload(payload: dict[str, object], fallback_repo: Path) -> dict[str, object]:
    project_id = str(payload.get("project_id") or "").strip()
    if project_id:
        registry = registry_module()
        return registry.require_project(DASHBOARD, fallback_repo, project_id)
    return active_project(fallback_repo, project_id)


def projects_response(repo: Path) -> tuple[int, dict[str, object]]:
    registry = registry_module()
    projects = registry.list_projects(DASHBOARD, repo)
    selected = active_project(repo)
    return 200, {"ok": True, "projects": projects, "active_project": selected}


def project_register_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    registry = registry_module()
    try:
        project = registry.register_project(DASHBOARD, repo, payload)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    project = registry.select_project(DASHBOARD, repo, str(project["id"]))
    state = refresh_state(repo, project)
    return 200, {"ok": True, "project": project, "state": state}


def project_select_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    project_id = str(payload.get("project_id") or payload.get("id") or "").strip()
    if not project_id:
        return 400, {"ok": False, "error": "缺少 project_id，无法切换项目。"}
    registry = registry_module()
    try:
        project = registry.select_project(DASHBOARD, repo, project_id)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    state = refresh_state(repo, project)
    return 200, {"ok": True, "active_project": project, "state": state}


def project_remove_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    project_id = str(payload.get("project_id") or payload.get("id") or "").strip()
    if not project_id:
        return 400, {"ok": False, "error": "缺少 project_id，无法移除项目。"}
    registry = registry_module()
    try:
        active = registry.remove_project(DASHBOARD, repo, project_id)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    state = refresh_state(repo, active)
    return 200, {"ok": True, "active_project": active, "state": state}


def feedback_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    try:
        project = resolve_project_from_payload(payload, repo)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    target_repo = project_repo(project)
    feedback = str(payload.get("feedback") or "").strip()
    intent = str(payload.get("intent") or "general").strip() or "general"
    urgency = str(payload.get("urgency") or "normal").strip() or "normal"
    if urgency not in {"normal", "urgent", "park"}:
        urgency = "normal"
    if not feedback:
        return 400, {
            "ok": False,
            "error": "请先输入你想调整的方向、问题或下一步指示。",
        }
    liaison = load_module(ROOT / "scripts" / "project_liaison_agent.py", "project_liaison_agent")
    state = liaison.load_state(DASHBOARD / "state.json")
    result = liaison.write_feedback_artifact(
        feedback,
        state=state,
        output_dir=target_repo / "artifacts" / "liaison-inbox",
        intent=intent,
        urgency=urgency,
    )
    refreshed = refresh_state(repo, project)
    result["state"] = refreshed
    result["feedback_items"] = refreshed.get("feedback_items", [])
    return 200, result


def start_opencode_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    try:
        project = resolve_project_from_payload(payload, repo)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    target_repo = project_repo(project)
    feedback_id = str(payload.get("feedback_id") or "").strip()
    if not feedback_id:
        return 400, {"ok": False, "error": "缺少反馈编号，无法启动 OpenCode。"}
    runner = load_module(ROOT / "scripts" / "opencode_job_runner.py", "opencode_job_runner")
    opencode_binary = str(payload.get("opencode_binary") or "opencode")
    status, response = runner.start_opencode_job(feedback_id, repo=target_repo, opencode_binary=opencode_binary, launch=True)
    refreshed = refresh_state(repo, project)
    response["state"] = refreshed
    response["feedback_items"] = refreshed.get("feedback_items", [])
    return status, response


def mainline_module():
    return load_module(ROOT / "scripts" / "auto_mainline.py", "auto_mainline")


def enrich_mainline_response(repo: Path, status: int, payload: dict[str, object], project: dict[str, object] | None = None) -> tuple[int, dict[str, object]]:
    refreshed = refresh_state(repo, project)
    payload["state"] = refreshed
    payload["mainline_runs"] = refreshed.get("mainline_runs", [])
    return status, payload


def mainline_discover_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    load_runtime_env()
    try:
        project = resolve_project_from_payload(payload, repo)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    module = mainline_module()
    args = argparse.Namespace(team_key=str(payload.get("team_key") or project.get("linear_team_key") or ""), team_id=str(payload.get("team_id") or ""), limit=int(payload.get("limit") or 20))
    result = module.discover_command(args)
    result["ok"] = bool(result.get("ok", True))
    return enrich_mainline_response(repo, 200 if result["ok"] else 400, result, project)


def mainline_run_response(payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    load_runtime_env()
    try:
        project = resolve_project_from_payload(payload, repo)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    target_repo = project_repo(project)
    issue = str(payload.get("issue") or "").strip()
    if not issue:
        return 400, {"ok": False, "error": "缺少 issue 编号，无法启动自动主线。"}
    module = mainline_module()
    args = argparse.Namespace(
        issue=issue,
        repo=str(payload.get("repo") or target_repo),
        repo_slug=str(payload.get("repo_slug") or project.get("repo_slug") or ""),
        codex_binary=str(payload.get("opencode_binary") or "opencode"),
        base_branch=str(payload.get("base_branch") or project.get("default_branch") or "main"),
        remote=str(payload.get("remote") or project.get("remote") or "origin"),
        confirm_write=bool(payload.get("confirm_write") or False),
    )
    result = module.run_command(args)
    result["action"] = "run"
    return enrich_mainline_response(repo, 200 if result.get("ok") else 409, result, project)


def mainline_control_response(action: str, payload: dict[str, object], repo: Path) -> tuple[int, dict[str, object]]:
    load_runtime_env()
    try:
        project = resolve_project_from_payload(payload, repo)
    except ValueError as exc:
        return 404, {"ok": False, "error": str(exc)}
    target_repo = project_repo(project)
    run_id = str(payload.get("run_id") or "").strip()
    if not run_id:
        return 400, {"ok": False, "error": "缺少 run_id，无法发送控制指令。"}
    module = mainline_module()
    args = argparse.Namespace(
        run_id=run_id,
        repo=str(payload.get("repo") or target_repo),
        run_root=str(payload.get("run_root") or ""),
        repo_slug=str(payload.get("repo_slug") or project.get("repo_slug") or ""),
        codex_binary=str(payload.get("opencode_binary") or "opencode"),
        base_branch=str(payload.get("base_branch") or project.get("default_branch") or "main"),
        remote=str(payload.get("remote") or project.get("remote") or "origin"),
        confirm_write=bool(payload.get("confirm_write") or False),
    )
    command = getattr(module, f"{action}_command")
    result = command(args)
    result["action"] = action
    status = 200 if result.get("ok") else 409
    return enrich_mainline_response(repo, status, result, project)


def make_handler(repo: Path) -> type[http.server.SimpleHTTPRequestHandler]:
    class DashboardHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *handler_args, **handler_kwargs):
            super().__init__(*handler_args, directory=str(DASHBOARD), **handler_kwargs)

        def send_json(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
            endpoint = self.path.split("?", 1)[0]
            if endpoint == "/api/projects":
                status, response = projects_response(repo)
                self.send_json(status, response)
                return
            super().do_GET()

        def do_POST(self) -> None:  # noqa: N802 - stdlib handler name
            endpoint = self.path.split("?", 1)[0]
            if endpoint not in {
                "/api/projects/register",
                "/api/projects/select",
                "/api/projects/remove",
                "/api/feedback",
                "/api/opencode/start",
                "/api/mainline/discover",
                "/api/mainline/run",
                "/api/mainline/pause",
                "/api/mainline/resume",
                "/api/mainline/retry",
                "/api/mainline/cancel",
            }:
                self.send_json(404, {"ok": False, "error": "本地接口不存在。"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(min(length, 128 * 1024)).decode("utf-8", errors="replace")
                payload = json.loads(raw or "{}")
            except (ValueError, json.JSONDecodeError):
                self.send_json(400, {"ok": False, "error": "反馈内容不是有效 JSON。"})
                return
            if not isinstance(payload, dict):
                self.send_json(400, {"ok": False, "error": "反馈内容必须是 JSON 对象。"})
                return
            if endpoint == "/api/feedback":
                status, response = feedback_response(payload, repo)
            elif endpoint == "/api/opencode/start":
                status, response = start_opencode_response(payload, repo)
            elif endpoint == "/api/projects/register":
                status, response = project_register_response(payload, repo)
            elif endpoint == "/api/projects/select":
                status, response = project_select_response(payload, repo)
            elif endpoint == "/api/projects/remove":
                status, response = project_remove_response(payload, repo)
            elif endpoint == "/api/mainline/discover":
                status, response = mainline_discover_response(payload, repo)
            elif endpoint == "/api/mainline/run":
                status, response = mainline_run_response(payload, repo)
            else:
                action = endpoint.rsplit("/", 1)[-1]
                status, response = mainline_control_response(action, payload, repo)
            self.send_json(status, response)

    return DashboardHandler


def main() -> int:
    args = parse_args()
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"error: repo path is missing or not a directory: {repo}", file=sys.stderr)
        return 2
    if not DASHBOARD.is_dir():
        print(f"error: dashboard directory missing: {DASHBOARD}", file=sys.stderr)
        return 2
    if not args.no_state_refresh:
        refresh_state(repo)
    if args.check_integrations:
        run_integration_check(args.env_file)
    global RUNTIME_ENV_FILES
    RUNTIME_ENV_FILES = list(args.env_file)
    load_runtime_env()
    port = choose_port(args.host, args.port)
    handler = make_handler(repo)
    url = f"http://{args.host}:{port}/"
    print(f"serving dashboard: {url}")
    print("feedback endpoint: POST /api/feedback writes local liaison artifacts only")
    print("opencode endpoint: POST /api/opencode/start starts OpenCode only after browser confirmation")
    print("project endpoints: GET /api/projects; POST /api/projects/{register,select,remove}")
    print("mainline endpoints: POST /api/mainline/{discover,run,pause,resume,retry,cancel}")
    print("press Ctrl-C to stop")
    if args.open:
        webbrowser.open(url)
    with ReusableTCPServer((args.host, port), handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped dashboard server")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
