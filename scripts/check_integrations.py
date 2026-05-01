#!/usr/bin/env python3
"""Check real connector readiness using local environment variables.

The checks are read-only health probes. They do not create issues, write Notion
pages, trigger n8n webhooks, create PRs, call model completions, merge, or delete.
Secrets are never printed or written to the report.
"""

from __future__ import annotations

import argparse
import shlex
import json
import os
import time
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

CONNECTED = "CONNECTED"
AUTH_MISSING = "AUTH_MISSING"
CONFIG_MISSING = "CONFIG_MISSING"
AUTH_FAILED = "AUTH_FAILED"
UNREACHABLE = "UNREACHABLE"
SKIPPED = "SKIPPED"
RUNNING_NO_API_KEY = "RUNNING_NO_API_KEY"
NOT_REQUIRED_CODEX_RUNTIME = "NOT_REQUIRED_CODEX_RUNTIME"

DEFAULT_TIMEOUT = 10


@dataclass(frozen=True)
class CheckResult:
    service: str
    status: str
    env: list[str]
    endpoint: str
    detail: str
    next_step: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check real integration readiness from local environment variables.")
    parser.add_argument("--env-file", action="append", default=[], help="Optional env file to parse for export KEY=VALUE lines without executing it. Repeatable.")
    parser.add_argument("--output", default="dashboard/integrations.json", help="JSON report output path.")
    parser.add_argument("--markdown", help="Optional Markdown report output path.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="HTTP timeout seconds.")
    parser.add_argument("--retries", type=int, default=2, help="Retries for transient network failures.")
    parser.add_argument("--skip-network", action="store_true", help="Only report env presence; do not call remote APIs.")
    return parser.parse_args()


def load_env_files(paths: list[str]) -> list[str]:
    loaded: list[str] = []
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("export "):
                stripped = stripped[len("export ") :].strip()
            if "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            if not key.replace("_", "").isalnum():
                continue
            if not any(marker in key.upper() for marker in ("LINEAR", "DEEPSEEK", "N8N", "NOTION", "GITHUB", "OPENAI", "ANTHROPIC")):
                continue
            try:
                parsed = shlex.split(value, comments=False, posix=True)
                clean_value = parsed[0] if parsed else ""
            except ValueError:
                clean_value = value.strip().strip("'\"")
            if clean_value and not os.environ.get(key):
                os.environ[key] = clean_value
                loaded.append(key)
    return sorted(set(loaded))


def env_first(names: list[str]) -> tuple[str | None, str | None]:
    for name in names:
        value = os.environ.get(name)
        if value:
            return name, value
    return None, None


def env_presence(names: list[str]) -> list[str]:
    return [name for name in names if os.environ.get(name)]


def request_json(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: int,
    opener: Callable[..., Any] | None = None,
    retries: int = 0,
) -> tuple[int, dict[str, Any] | list[Any] | None, str]:
    request = urllib.request.Request(url=url, data=body, headers=headers, method=method)
    open_fn = opener or urllib.request.urlopen
    last_error = ""
    attempts = max(0, retries) + 1
    for attempt in range(attempts):
        try:
            with open_fn(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
                parsed: dict[str, Any] | list[Any] | None
                try:
                    parsed = json.loads(raw) if raw else None
                except json.JSONDecodeError:
                    parsed = None
                return int(response.status), parsed, ""
        except urllib.error.HTTPError as exc:
            return int(exc.code), None, exc.reason or "HTTP error"
        except urllib.error.URLError as exc:
            last_error = str(exc.reason)
        except TimeoutError as exc:
            last_error = str(exc)
        if attempt < attempts - 1:
            time.sleep(0.5 * (attempt + 1))
    return 0, None, last_error


def status_from_http(code: int) -> str:
    if 200 <= code < 300:
        return CONNECTED
    if code in {401, 403}:
        return AUTH_FAILED
    if code == 0:
        return UNREACHABLE
    return UNREACHABLE


def github_check(timeout: int, skip_network: bool = False, retries: int = 0) -> CheckResult:
    token_name, token = env_first(["GITHUB_TOKEN", "GH_TOKEN"])
    repo = os.environ.get("GITHUB_REPO", "")
    env = env_presence(["GITHUB_TOKEN", "GH_TOKEN", "GITHUB_REPO"])
    if not token:
        return CheckResult("github", AUTH_MISSING, env, "https://api.github.com/user", "GitHub token is not present.", "Set GITHUB_TOKEN or GH_TOKEN with repo read access.")
    if skip_network:
        return CheckResult("github", SKIPPED, env, "https://api.github.com/user", "Token is present; network check skipped.", "Run without --skip-network to verify API access.")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "ai-dev-mainline-workflow"}
    code, data, error = request_json("GET", "https://api.github.com/user", headers, None, timeout, retries=retries)
    status = status_from_http(code)
    detail = "GitHub API user endpoint reachable." if status == CONNECTED else f"GitHub API check failed: HTTP {code} {error}".strip()
    if status == CONNECTED and repo:
        repo_url = f"https://api.github.com/repos/{repo}"
        repo_code, _, repo_error = request_json("GET", repo_url, headers, None, timeout, retries=retries)
        repo_status = status_from_http(repo_code)
        if repo_status != CONNECTED:
            return CheckResult("github", repo_status, env, repo_url, f"GitHub token works, but repo check failed: HTTP {repo_code} {repo_error}".strip(), "Confirm GITHUB_REPO and token repo permissions.")
        detail = "GitHub API and configured repository are reachable."
    return CheckResult("github", status, env, "https://api.github.com/user", detail, "Ready for read-only PR/repo checks." if status == CONNECTED else "Refresh token or permissions.")


def notion_check(timeout: int, skip_network: bool = False, retries: int = 0) -> CheckResult:
    token_name, token = env_first(["NOTION_API_KEY", "NOTION_TOKEN"])
    env = env_presence(["NOTION_API_KEY", "NOTION_TOKEN", "NOTION_DATABASE_ID", "NOTION_PAGE_ID"])
    endpoint = "https://api.notion.com/v1/users/me"
    if not token:
        return CheckResult("notion", AUTH_MISSING, env, endpoint, "Notion token is not present.", "Create an internal integration and set NOTION_API_KEY.")
    if skip_network:
        return CheckResult("notion", SKIPPED, env, endpoint, "Token is present; network check skipped.", "Run without --skip-network to verify API access.")
    headers = {"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28", "User-Agent": "ai-dev-mainline-workflow"}
    code, _, error = request_json("GET", endpoint, headers, None, timeout, retries=retries)
    status = status_from_http(code)
    detail = "Notion API bot endpoint reachable." if status == CONNECTED else f"Notion API check failed: HTTP {code} {error}".strip()
    return CheckResult("notion", status, env, endpoint, detail, "Share target Notion pages/databases with the integration before writes are enabled." if status == CONNECTED else "Refresh NOTION_API_KEY or share workspace access.")


def linear_check(timeout: int, skip_network: bool = False, retries: int = 0) -> CheckResult:
    token_name, token = env_first(["LINEAR_API_KEY", "LINEAR_TOKEN"])
    env = env_presence(["LINEAR_API_KEY", "LINEAR_TOKEN", "LINEAR_TEAM_ID", "LINEAR_PROJECT_ID"])
    endpoint = "https://api.linear.app/graphql"
    if not token:
        return CheckResult("linear", AUTH_MISSING, env, endpoint, "Linear token is not present.", "Create a Linear personal API key and set LINEAR_API_KEY.")
    if skip_network:
        return CheckResult("linear", SKIPPED, env, endpoint, "Token is present; network check skipped.", "Run without --skip-network to verify API access.")
    query = json.dumps({"query": "query Viewer { viewer { id name } }"}).encode("utf-8")
    headers = {"Authorization": token, "Content-Type": "application/json", "User-Agent": "ai-dev-mainline-workflow"}
    code, data, error = request_json("POST", endpoint, headers, query, timeout, retries=retries)
    status = status_from_http(code)
    if status == CONNECTED and isinstance(data, dict) and data.get("errors"):
        status = AUTH_FAILED
    detail = "Linear GraphQL viewer endpoint reachable." if status == CONNECTED else f"Linear API check failed: HTTP {code} {error}".strip()
    return CheckResult("linear", status, env, endpoint, detail, "Ready for future read-only issue sync; writes still need explicit approval." if status == CONNECTED else "Set LINEAR_API_KEY with workspace access.")


def n8n_check(timeout: int, skip_network: bool = False, retries: int = 0) -> CheckResult:
    base_url = os.environ.get("N8N_BASE_URL") or os.environ.get("N8N_URL")
    token_name, token = env_first(["N8N_API_KEY", "N8N_TOKEN"])
    webhook = os.environ.get("N8N_WEBHOOK_URL")
    env = env_presence(["N8N_BASE_URL", "N8N_URL", "N8N_API_KEY", "N8N_TOKEN", "N8N_WEBHOOK_URL"])
    if not base_url:
        detail = "n8n base URL is not present. Webhook URL alone is not probed because that may trigger a workflow."
        return CheckResult("n8n", CONFIG_MISSING, env, "PLACEHOLDER_N8N_BASE_URL", detail, "Set N8N_BASE_URL and N8N_API_KEY for safe public API health checks.")
    if not token:
        health_endpoint = urllib.parse.urljoin(base_url.rstrip("/") + "/", "healthz")
        if skip_network:
            return CheckResult("n8n", SKIPPED, env, health_endpoint, "n8n base URL is present; network check skipped.", "Create an n8n API key and set N8N_API_KEY.")
        code, _, error = request_json("GET", health_endpoint, {"User-Agent": "ai-dev-mainline-workflow"}, None, timeout, retries=retries)
        if status_from_http(code) == CONNECTED:
            return CheckResult("n8n", RUNNING_NO_API_KEY, env, health_endpoint, "n8n health endpoint is reachable, but API key is not present.", "Create an n8n API key and set N8N_API_KEY for public API checks.")
        return CheckResult("n8n", UNREACHABLE, env, health_endpoint, f"n8n health check failed: HTTP {code} {error}".strip(), "Check that n8n is running and N8N_BASE_URL is correct.")
    endpoint = urllib.parse.urljoin(base_url.rstrip("/") + "/", "api/v1/workflows?limit=1")
    if skip_network:
        return CheckResult("n8n", SKIPPED, env, endpoint, "n8n config is present; network check skipped.", "Run without --skip-network to verify API access.")
    headers = {"X-N8N-API-KEY": token, "Accept": "application/json", "User-Agent": "ai-dev-mainline-workflow"}
    code, _, error = request_json("GET", endpoint, headers, None, timeout, retries=retries)
    status = status_from_http(code)
    detail = "n8n public API workflow endpoint reachable." if status == CONNECTED else f"n8n API check failed: HTTP {code} {error}".strip()
    return CheckResult("n8n", status, env, endpoint, detail, "Ready for future notification/sync workflows; no webhook was triggered." if status == CONNECTED else "Check N8N_BASE_URL and N8N_API_KEY.")


def openai_check(timeout: int, skip_network: bool = False, retries: int = 0) -> CheckResult:
    token_name, token = env_first(["OPENAI_API_KEY"])
    env = env_presence(["OPENAI_API_KEY", "OPENAI_BASE_URL"])
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    endpoint = f"{base_url}/models"
    if not token:
        return CheckResult("openai", NOT_REQUIRED_CODEX_RUNTIME, env, "Codex runtime", "OpenAI API key is not required because this workflow runs inside Codex.", "No action needed unless a later phase adds direct OpenAI API automation.")
    if skip_network:
        return CheckResult("openai", SKIPPED, env, endpoint, "Token is present; network check skipped.", "Run without --skip-network to verify API access.")
    headers = {"Authorization": f"Bearer {token}", "User-Agent": "ai-dev-mainline-workflow"}
    code, _, error = request_json("GET", endpoint, headers, None, timeout, retries=retries)
    status = status_from_http(code)
    detail = "OpenAI models endpoint reachable." if status == CONNECTED else f"OpenAI API check failed: HTTP {code} {error}".strip()
    return CheckResult("openai", status, env, endpoint, detail, "Optional; not required for the local dashboard." if status == CONNECTED else "Set or refresh OPENAI_API_KEY if needed.")


def deepseek_check(timeout: int, skip_network: bool = False, retries: int = 0) -> CheckResult:
    token_name, token = env_first(["DEEPSEEK_API_KEY"])
    env = env_presence(["DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL"])
    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    endpoint = f"{base_url}/models"
    if not token:
        return CheckResult("deepseek", AUTH_MISSING, env, endpoint, "DeepSeek API key is not present.", "Set DEEPSEEK_API_KEY if you want API-backed summaries later.")
    if skip_network:
        return CheckResult("deepseek", SKIPPED, env, endpoint, "Token is present; network check skipped.", "Run without --skip-network to verify API access.")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "ai-dev-mainline-workflow"}
    code, _, error = request_json("GET", endpoint, headers, None, timeout, retries=retries)
    status = status_from_http(code)
    detail = "DeepSeek models endpoint reachable." if status == CONNECTED else f"DeepSeek API check failed: HTTP {code} {error}".strip()
    return CheckResult("deepseek", status, env, endpoint, detail, "Optional auxiliary connector; not a merge gate." if status == CONNECTED else "Set or refresh DEEPSEEK_API_KEY if needed.")


def anthropic_check(timeout: int, skip_network: bool = False) -> CheckResult:
    token_name, token = env_first(["ANTHROPIC_API_KEY"])
    env = env_presence(["ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_DEFAULT_OPUS_MODEL"])
    endpoint = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    if not token:
        return CheckResult("anthropic", AUTH_MISSING, env, endpoint, "Anthropic API key is not present; Claude subscription remains manual/off-chain.", "No action needed unless you later add API-backed Claude review.")
    if skip_network:
        return CheckResult("anthropic", SKIPPED, env, endpoint, "Token is present; network check skipped.", "Run without --skip-network to verify API access.")
    # Anthropic may not expose a universal cheap read endpoint for all accounts; avoid model calls.
    return CheckResult("anthropic", SKIPPED, env, endpoint, "ANTHROPIC_API_KEY is present, but no model call was made by this health check.", "Keep Claude optional/manual unless API review is explicitly added.")


def result_to_dict(result: CheckResult) -> dict[str, Any]:
    return {
        "service": result.service,
        "status": result.status,
        "env_present": result.env,
        "endpoint": result.endpoint,
        "detail": result.detail,
        "next_step": result.next_step,
    }


def build_report(results: list[CheckResult]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "local_only_secrets": True,
        "mutation_calls": "DISALLOWED_AND_NOT_USED",
        "secrets_redacted": True,
        "env_file_values_loaded": "REDACTED",
        "services": [result_to_dict(result) for result in results],
    }


def build_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Integration Health Report",
        "",
        "Secrets are redacted. Checks are read-only unless explicitly stated otherwise.",
        "No issue creation, Notion write, n8n webhook trigger, PR creation, merge, or delete was performed.",
        "",
        "| Service | Status | Env Present | Endpoint | Next Step |",
        "| --- | --- | --- | --- | --- |",
    ]
    for service in report["services"]:
        env = ", ".join(service["env_present"]) or "none"
        endpoint = str(service["endpoint"]).replace("|", "/")
        next_step = str(service["next_step"]).replace("|", "/")
        lines.append(f"| {service['service']} | {service['status']} | {env} | {endpoint} | {next_step} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    load_env_files(args.env_file)
    results = [
        github_check(args.timeout, args.skip_network, args.retries),
        notion_check(args.timeout, args.skip_network, args.retries),
        linear_check(args.timeout, args.skip_network, args.retries),
        n8n_check(args.timeout, args.skip_network, args.retries),
        openai_check(args.timeout, args.skip_network, args.retries),
        deepseek_check(args.timeout, args.skip_network, args.retries),
        anthropic_check(args.timeout, args.skip_network),
    ]
    report = build_report(results)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown:
        markdown = Path(args.markdown)
        markdown.parent.mkdir(parents=True, exist_ok=True)
        markdown.write_text(build_markdown(report), encoding="utf-8")
    print(f"integration health report written to {output}")
    if args.markdown:
        print(f"integration health markdown written to {args.markdown}")
    for result in results:
        print(f"{result.service}: {result.status}")
    failed = [result for result in results if result.status in {AUTH_FAILED, UNREACHABLE}]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
