#!/usr/bin/env python3
"""Local project registry for the dashboard control plane."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def slugify(value: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", value)
    return "-".join(tokens[:8]).lower() or "project"


def registry_path(dashboard_dir: Path) -> Path:
    return dashboard_dir / "projects.local.json"


def active_path(dashboard_dir: Path) -> Path:
    return dashboard_dir / "active-project.json"


def fallback_project(repo: Path) -> dict[str, Any]:
    resolved = repo.expanduser().resolve()
    return {
        "id": slugify(resolved.name),
        "name": resolved.name,
        "repo_path": str(resolved),
        "repo_slug": "",
        "linear_team_key": "",
        "default_branch": "main",
        "remote": "origin",
        "enabled": True,
        "source": "startup-repo",
    }


def normalize_project(raw: dict[str, Any], fallback_repo: Path | None = None) -> dict[str, Any]:
    repo_value = str(raw.get("repo_path") or fallback_repo or "").strip()
    if not repo_value:
        raise ValueError("repo_path is required")
    repo_path = Path(repo_value).expanduser().resolve()
    name = str(raw.get("name") or repo_path.name)
    project_id = str(raw.get("id") or slugify(name or repo_path.name))
    return {
        "id": project_id,
        "name": name,
        "repo_path": str(repo_path),
        "repo_slug": str(raw.get("repo_slug") or ""),
        "linear_team_key": str(raw.get("linear_team_key") or ""),
        "default_branch": str(raw.get("default_branch") or "main"),
        "remote": str(raw.get("remote") or "origin"),
        "enabled": bool(raw.get("enabled", True)),
        "source": str(raw.get("source") or "registry"),
    }


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def list_projects(dashboard_dir: Path, fallback_repo: Path) -> list[dict[str, Any]]:
    data = read_json(registry_path(dashboard_dir))
    raw_projects = data.get("projects")
    projects: list[dict[str, Any]] = []
    if isinstance(raw_projects, list):
        for raw in raw_projects:
            if isinstance(raw, dict):
                try:
                    projects.append(normalize_project(raw))
                except ValueError:
                    continue
    fallback = fallback_project(fallback_repo)
    if not any(project["id"] == fallback["id"] for project in projects):
        projects.insert(0, fallback)
    return projects


def active_project(dashboard_dir: Path, fallback_repo: Path, project_id: str = "") -> dict[str, Any]:
    projects = list_projects(dashboard_dir, fallback_repo)
    wanted = project_id.strip()
    if not wanted:
        active = read_json(active_path(dashboard_dir))
        wanted = str(active.get("id") or "")
    for project in projects:
        if project["id"] == wanted and project.get("enabled", True):
            return project
    for project in projects:
        if project.get("enabled", True):
            return project
    return fallback_project(fallback_repo)


def require_project(dashboard_dir: Path, fallback_repo: Path, project_id: str) -> dict[str, Any]:
    wanted = project_id.strip()
    if not wanted:
        raise ValueError("project_id is required")
    for project in list_projects(dashboard_dir, fallback_repo):
        if project["id"] == wanted:
            if not project.get("enabled", True):
                raise ValueError(f"project is disabled: {wanted}")
            return project
    raise ValueError(f"project not found: {wanted}")


def persist_projects(dashboard_dir: Path, projects: list[dict[str, Any]]) -> None:
    write_json(registry_path(dashboard_dir), {"projects": projects})


def register_project(dashboard_dir: Path, fallback_repo: Path, payload: dict[str, Any]) -> dict[str, Any]:
    project = normalize_project(payload, fallback_repo)
    if not Path(project["repo_path"]).is_dir():
        raise ValueError(f"repo path is missing: {project['repo_path']}")
    projects = [item for item in list_projects(dashboard_dir, fallback_repo) if item["id"] != project["id"]]
    projects.append(project)
    projects.sort(key=lambda item: item["name"].lower())
    persist_projects(dashboard_dir, projects)
    return project


def select_project(dashboard_dir: Path, fallback_repo: Path, project_id: str) -> dict[str, Any]:
    project = require_project(dashboard_dir, fallback_repo, project_id)
    write_json(active_path(dashboard_dir), {"id": project["id"]})
    return project


def remove_project(dashboard_dir: Path, fallback_repo: Path, project_id: str) -> dict[str, Any]:
    fallback = fallback_project(fallback_repo)
    if project_id == fallback["id"]:
        raise ValueError("startup fallback project cannot be removed")
    current_projects = list_projects(dashboard_dir, fallback_repo)
    if not any(item["id"] == project_id for item in current_projects):
        raise ValueError(f"project not found: {project_id}")
    previous_active = str(read_json(active_path(dashboard_dir)).get("id") or "")
    projects = [item for item in current_projects if item["id"] != project_id]
    persist_projects(dashboard_dir, projects)
    if previous_active == project_id:
        return select_project(dashboard_dir, fallback_repo, fallback["id"])
    return active_project(dashboard_dir, fallback_repo)
