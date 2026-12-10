"""CSV persistence, migration, and validation for TaskPilot."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pandas as pd

from taskpilot.dependencies import (
    dependent_task_names,
    serialize_predecessor_ids,
    stored_predecessor_ids,
    validate_predecessors,
)
from taskpilot.importance import evaluate_importance

LEGACY_COLUMNS = ["id", "task_name", "due_date", "importance", "estimated_hours", "estimated_max_hours", "completed"]
METADATA_COLUMNS = [
    "project",
    "assignee",
    "status",
    "description",
    "created_at",
    "updated_at",
    "completed_at",
    "auto_importance",
    "importance_method",
    "importance_reason",
    "importance_source",
    "impact_level",
    "impact_source",
    "predecessor_ids",
]
COLUMNS = LEGACY_COLUMNS + METADATA_COLUMNS
PROJECT_COLUMNS = ["project", "created_at"]

DEFAULT_PROJECT = "미분류"
DEFAULT_ASSIGNEE = "미지정"
DEFAULT_STATUS = "대기"
ACTIVE_STATUS = "진행 중"
COMPLETED_STATUS = "완료"
VALID_STATUSES = {"대기", ACTIVE_STATUS, "검토 중", COMPLETED_STATUS}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _is_blank(value: object) -> bool:
    return value is None or (not isinstance(value, str) and pd.isna(value)) or (
        isinstance(value, str) and not value.strip()
    )


def _text_or_default(value: object, default: str) -> str:
    return default if _is_blank(value) else str(value).strip()


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if _is_blank(value):
        return False
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def _normalize_tasks(tasks: pd.DataFrame) -> pd.DataFrame:
    """Add missing v2 fields and synchronize legacy completed/status values."""
    normalized = tasks.copy()
    now = _now_iso()

    for column in LEGACY_COLUMNS:
        if column not in normalized.columns:
            normalized[column] = pd.Series(dtype="object")
    # Legacy single-duration records use the same value as their safe maximum.
    normalized["estimated_max_hours"] = normalized["estimated_max_hours"].where(
        ~normalized["estimated_max_hours"].map(_is_blank), normalized["estimated_hours"]
    )

    completed = normalized["completed"].map(_as_bool)
    raw_status = normalized["status"] if "status" in normalized.columns else pd.Series("", index=normalized.index)
    status = raw_status.map(lambda value: _text_or_default(value, ""))
    valid_status = status.isin(VALID_STATUSES)

    # A valid explicit 완료 status means completed. Existing completed=True values
    # also remain completed even if they predate the status column.
    completed = completed | (valid_status & (status == COMPLETED_STATUS))
    normalized["completed"] = completed.astype(bool)
    normalized["status"] = status.where(valid_status, ACTIVE_STATUS)
    normalized.loc[normalized["completed"], "status"] = COMPLETED_STATUS
    normalized.loc[
        ~normalized["completed"] & (normalized["status"] == COMPLETED_STATUS), "status"
    ] = ACTIVE_STATUS

    normalized["project"] = (
        normalized["project"].map(lambda value: _text_or_default(value, DEFAULT_PROJECT))
        if "project" in normalized.columns
        else DEFAULT_PROJECT
    )
    normalized["assignee"] = (
        normalized["assignee"].map(lambda value: _text_or_default(value, DEFAULT_ASSIGNEE))
        if "assignee" in normalized.columns
        else DEFAULT_ASSIGNEE
    )
    normalized["description"] = (
        normalized["description"].map(lambda value: _text_or_default(value, ""))
        if "description" in normalized.columns
        else ""
    )
    normalized["created_at"] = (
        normalized["created_at"].map(lambda value: _text_or_default(value, now))
        if "created_at" in normalized.columns
        else now
    )
    normalized["updated_at"] = (
        normalized["updated_at"].map(lambda value: _text_or_default(value, now))
        if "updated_at" in normalized.columns
        else now
    )
    normalized["completed_at"] = (
        normalized["completed_at"].map(lambda value: _text_or_default(value, ""))
        if "completed_at" in normalized.columns
        else ""
    )
    normalized.loc[~normalized["completed"], "completed_at"] = ""
    normalized["auto_importance"] = (
        normalized["auto_importance"].map(lambda value: _text_or_default(value, ""))
        if "auto_importance" in normalized.columns
        else ""
    )
    normalized["importance_method"] = (
        normalized["importance_method"].map(
            lambda value: _text_or_default(value, "기존 값 보존")
        )
        if "importance_method" in normalized.columns
        else "기존 값 보존"
    )
    normalized["importance_reason"] = (
        normalized["importance_reason"].map(
            lambda value: _text_or_default(value, "기존 업무: 자동 중요도 평가 미적용")
        )
        if "importance_reason" in normalized.columns
        else "기존 업무: 자동 중요도 평가 미적용"
    )
    normalized["importance_source"] = (
        normalized["importance_source"].map(
            lambda value: _text_or_default(value, "기존 값")
        )
        if "importance_source" in normalized.columns
        else "기존 값"
    )
    normalized["impact_level"] = (
        normalized["impact_level"].map(lambda value: _normalize_impact_level(value, "미확인"))
        if "impact_level" in normalized.columns
        else "미확인"
    )
    normalized["impact_source"] = (
        normalized["impact_source"].map(lambda value: _text_or_default(value, "기존 값"))
        if "impact_source" in normalized.columns
        else "기존 값"
    )
    normalized["predecessor_ids"] = (
        normalized["predecessor_ids"].map(
            lambda value: serialize_predecessor_ids(stored_predecessor_ids(value))
        )
        if "predecessor_ids" in normalized.columns
        else "[]"
    )

    extra_columns = [column for column in normalized.columns if column not in COLUMNS]
    return normalized[COLUMNS + extra_columns]


def load_tasks(csv_path: str | Path) -> pd.DataFrame:
    """Load and migrate a legacy or v2 CSV without losing existing task values."""
    path = Path(csv_path)
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    tasks = pd.read_csv(path, keep_default_na=False)
    normalized = _normalize_tasks(tasks)
    # Persist schema migration immediately so subsequent runs use the v2 structure.
    normalized.to_csv(path, index=False)
    return normalized


def _save_tasks(csv_path: str | Path, tasks: pd.DataFrame) -> None:
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _normalize_tasks(tasks).to_csv(path, index=False)


def _validate_task_fields(
    task_name: str, due_date: date, importance: int | None, estimated_hours: float | None, estimated_max_hours: float | None = None
) -> tuple[str, str, int | None, float, float]:
    """Validate user-entered legacy task fields and return CSV-ready values."""
    name = task_name.strip()
    if not name:
        raise ValueError("업무명은 비워둘 수 없습니다.")
    if not isinstance(due_date, date):
        raise ValueError("마감일 형식이 올바르지 않습니다.")
    if importance is not None and not 1 <= int(importance) <= 5:
        raise ValueError("중요도는 1~5 사이여야 합니다.")
    if estimated_hours is None:
        raise ValueError("예상 소요 시간은 0보다 커야 합니다.")
    minimum = float(estimated_hours)
    maximum = minimum if estimated_max_hours is None else float(estimated_max_hours)
    if minimum <= 0 or maximum <= 0 or minimum > maximum:
        raise ValueError("예상 소요 시간은 0보다 크고 최소 시간은 최대 시간을 초과할 수 없습니다.")
    return name, due_date.isoformat(), (int(importance) if importance is not None else None), minimum, maximum


def _importance_values(
    task_name: str,
    description: str | None,
    importance: int | None,
    importance_override: int | None,
) -> tuple[int, int, str, str, str]:
    """Return stored importance plus automatic assessment metadata."""
    assessment = evaluate_importance(task_name, description or "")
    automatic_score = int(assessment["importance"])
    override = importance_override if importance_override is not None else importance
    if override is None:
        return (
            automatic_score,
            automatic_score,
            str(assessment["method"]),
            str(assessment["reason"]),
            "자동 평가",
        )
    if not 1 <= int(override) <= 5:
        raise ValueError("중요도 보정값은 1~5 사이여야 합니다.")
    return (
        int(override),
        automatic_score,
        str(assessment["method"]),
        str(assessment["reason"]),
        "사용자 보정",
    )


def _normalize_impact_level(value: object, default: str) -> str:
    """Normalize impact labels while retaining a safe legacy default."""
    text = _text_or_default(value, default)
    aliases = {"고객사/서비스": "고객/서비스", "고객 서비스": "고객/서비스"}
    normalized = aliases.get(text, text)
    if normalized not in {"개인", "팀", "고객/서비스", "미확인"}:
        return default
    return normalized


def _automatic_impact_values(task_name: str, description: str) -> tuple[str, str]:
    """Derive a separately stored impact label from the existing rule assessment."""
    assessment = evaluate_importance(task_name, description)
    return _normalize_impact_level(assessment["impact_scope"], "미확인"), "자동 추정"


def _validate_status(status: str | None) -> str:
    normalized = _text_or_default(status, DEFAULT_STATUS)
    if normalized not in VALID_STATUSES:
        raise ValueError("상태는 대기, 진행 중, 검토 중, 완료 중 하나여야 합니다.")
    return normalized


def _task_match(tasks: pd.DataFrame, task_id: int) -> pd.Series:
    match = tasks["id"].astype(int) == int(task_id)
    if not match.any():
        raise ValueError("해당 업무를 찾을 수 없습니다.")
    return match


def add_task(
    csv_path: str | Path,
    task_name: str,
    due_date: date,
    importance: int | None = None,
    estimated_hours: float | None = None,
    estimated_max_hours: float | None = None,
    *,
    project: str | None = None,
    assignee: str | None = None,
    status: str | None = None,
    description: str | None = None,
    importance_override: int | None = None,
    predecessor_ids: object = None,
) -> dict:
    """Validate, automatically assess, add, and persist a v2.1 task."""
    name, due_date_text, provided_importance, normalized_hours, normalized_max_hours = _validate_task_fields(
        task_name, due_date, importance, estimated_hours, estimated_max_hours
    )
    normalized_description = _text_or_default(description, "")
    (
        normalized_importance,
        auto_importance,
        importance_method,
        importance_reason,
        importance_source,
    ) = _importance_values(name, normalized_description, provided_importance, importance_override)
    normalized_status = _validate_status(status)
    normalized_project = _text_or_default(project, DEFAULT_PROJECT)
    normalized_assignee = _text_or_default(assignee, DEFAULT_ASSIGNEE)
    now = _now_iso()
    tasks = load_tasks(csv_path)
    duplicate = (
        (tasks["task_name"].astype(str) == name)
        & (tasks["due_date"].astype(str) == due_date_text)
        & (tasks["project"].astype(str) == normalized_project)
        & (tasks["assignee"].astype(str) == normalized_assignee)
    )
    if duplicate.any():
        raise ValueError("동일한 업무명·마감일·프로젝트·담당자 조합이 이미 등록되어 있습니다.")
    next_id = int(tasks["id"].max()) + 1 if not tasks.empty else 1
    normalized_predecessors = validate_predecessors(tasks, next_id, predecessor_ids)
    impact_level, impact_source = _automatic_impact_values(name, normalized_description)
    row = {
        "id": next_id,
        "task_name": name,
        "due_date": due_date_text,
        "importance": normalized_importance,
        "estimated_hours": normalized_hours,
        "estimated_max_hours": normalized_max_hours,
        "completed": normalized_status == COMPLETED_STATUS,
        "project": normalized_project,
        "assignee": normalized_assignee,
        "status": normalized_status,
        "description": normalized_description,
        "created_at": now,
        "updated_at": now,
        "completed_at": now if normalized_status == COMPLETED_STATUS else "",
        "auto_importance": auto_importance,
        "importance_method": importance_method,
        "importance_reason": importance_reason,
        "importance_source": importance_source,
        "impact_level": impact_level,
        "impact_source": impact_source,
        "predecessor_ids": serialize_predecessor_ids(normalized_predecessors),
    }
    tasks = pd.concat([tasks, pd.DataFrame([row])], ignore_index=True)
    _save_tasks(csv_path, tasks)
    return row


def update_completion(csv_path: str | Path, task_id: int, completed: bool) -> None:
    """Persist completion and its matching status in one atomic CSV update."""
    tasks = load_tasks(csv_path)
    match = _task_match(tasks, task_id)
    was_complete = bool(tasks.loc[match, "completed"].iloc[0])
    is_complete = bool(completed)
    tasks.loc[match, "completed"] = is_complete
    tasks.loc[match, "status"] = COMPLETED_STATUS if is_complete else ACTIVE_STATUS
    if is_complete and not was_complete:
        tasks.loc[match, "completed_at"] = _now_iso()
    elif not is_complete:
        tasks.loc[match, "completed_at"] = ""
    tasks.loc[match, "updated_at"] = _now_iso()
    _save_tasks(csv_path, tasks)


def update_task(
    csv_path: str | Path,
    task_id: int,
    task_name: str,
    due_date: date,
    importance: int | None,
    estimated_hours: float,
    estimated_max_hours: float | None = None,
    *,
    project: str | None = None,
    assignee: str | None = None,
    status: str | None = None,
    description: str | None = None,
    importance_override: int | None = None,
    predecessor_ids: object = None,
) -> None:
    """Update a task and retain either automatic or user-corrected importance."""
    name, due_date_text, provided_importance, normalized_hours, normalized_max_hours = _validate_task_fields(
        task_name, due_date, importance, estimated_hours, estimated_max_hours
    )
    tasks = load_tasks(csv_path)
    match = _task_match(tasks, task_id)
    was_complete = bool(tasks.loc[match, "completed"].iloc[0])
    normalized_description = (
        _text_or_default(description, "")
        if description is not None
        else str(tasks.loc[match, "description"].iloc[0])
    )
    (
        normalized_importance,
        auto_importance,
        importance_method,
        importance_reason,
        importance_source,
    ) = _importance_values(name, normalized_description, provided_importance, importance_override)
    impact_level, impact_source = _automatic_impact_values(name, normalized_description)
    existing_predecessors = tasks.loc[match, "predecessor_ids"].iloc[0]
    normalized_predecessors = validate_predecessors(
        tasks,
        task_id,
        existing_predecessors if predecessor_ids is None else predecessor_ids,
    )
    tasks.loc[match, ["task_name", "due_date", "importance", "estimated_hours", "estimated_max_hours"]] = [
        name,
        due_date_text,
        normalized_importance,
        normalized_hours,
        normalized_max_hours,
    ]
    if project is not None:
        tasks.loc[match, "project"] = _text_or_default(project, DEFAULT_PROJECT)
    if assignee is not None:
        tasks.loc[match, "assignee"] = _text_or_default(assignee, DEFAULT_ASSIGNEE)
    if description is not None:
        tasks.loc[match, "description"] = normalized_description
    tasks.loc[match, ["auto_importance", "importance_method", "importance_reason", "importance_source"]] = [
        str(auto_importance),
        importance_method,
        importance_reason,
        importance_source,
    ]
    tasks.loc[match, ["impact_level", "impact_source", "predecessor_ids"]] = [
        impact_level,
        impact_source,
        serialize_predecessor_ids(normalized_predecessors),
    ]
    if status is not None:
        normalized_status = _validate_status(status)
        is_complete = normalized_status == COMPLETED_STATUS
        tasks.loc[match, "status"] = normalized_status
        tasks.loc[match, "completed"] = is_complete
        if is_complete and not was_complete:
            tasks.loc[match, "completed_at"] = _now_iso()
        elif not is_complete:
            tasks.loc[match, "completed_at"] = ""
    tasks.loc[match, "updated_at"] = _now_iso()
    _save_tasks(csv_path, tasks)


def load_projects(csv_path: str | Path) -> pd.DataFrame:
    """Load the local project catalog, tolerating a missing file or blank values."""
    path = Path(csv_path)
    if not path.exists():
        return pd.DataFrame(columns=PROJECT_COLUMNS)
    projects = pd.read_csv(path, keep_default_na=False)
    for column in PROJECT_COLUMNS:
        if column not in projects.columns:
            projects[column] = ""
    projects["project"] = projects["project"].map(
        lambda value: _text_or_default(value, "")
    )
    projects = projects[projects["project"] != ""].drop_duplicates("project").reset_index(drop=True)
    projects["created_at"] = projects["created_at"].map(
        lambda value: _text_or_default(value, _now_iso())
    )
    projects[PROJECT_COLUMNS].to_csv(path, index=False)
    return projects[PROJECT_COLUMNS]


def create_project(csv_path: str | Path, project: str) -> None:
    """Register a unique project name in a separate local CSV catalog."""
    project_name = _text_or_default(project, "")
    if not project_name:
        raise ValueError("프로젝트명은 비워둘 수 없습니다.")
    projects = load_projects(csv_path)
    if project_name not in projects["project"].tolist():
        projects = pd.concat(
            [projects, pd.DataFrame([{"project": project_name, "created_at": _now_iso()}])],
            ignore_index=True,
        )
        path = Path(csv_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        projects[PROJECT_COLUMNS].to_csv(path, index=False)


def list_project_names(projects_path: str | Path, tasks: pd.DataFrame) -> list[str]:
    """Return registered and already-used project names for dropdown selection."""
    registered = load_projects(projects_path)["project"].tolist()
    used = [
        project
        for project in tasks.get("project", pd.Series(dtype="object")).tolist()
        if _text_or_default(project, "")
    ]
    return sorted(set(registered + used))


def list_assignees(tasks: pd.DataFrame) -> list[str]:
    """Return existing non-default assignees for optional dropdown selection."""
    assignees = tasks.get("assignee", pd.Series(dtype="object")).tolist()
    return sorted(
        {
            assignee
            for assignee in assignees
            if _text_or_default(assignee, "") and assignee != DEFAULT_ASSIGNEE
        }
    )


def filter_tasks(
    tasks: pd.DataFrame,
    *,
    query: str = "",
    project: str | None = None,
    assignee: str | None = None,
    status: str | None = None,
) -> pd.DataFrame:
    """Filter tasks by text/metadata and sort results by earliest due date."""
    filtered = tasks.copy()
    if query.strip():
        search_text = query.strip()
        matches_name = filtered["task_name"].astype(str).str.contains(search_text, case=False, na=False)
        matches_description = filtered["description"].astype(str).str.contains(
            search_text, case=False, na=False
        )
        filtered = filtered[matches_name | matches_description]
    for column, value in (("project", project), ("assignee", assignee), ("status", status)):
        if value and value != "전체":
            filtered = filtered[filtered[column] == value]
    if filtered.empty:
        return filtered.reset_index(drop=True)
    filtered["due_date"] = pd.to_datetime(filtered["due_date"], errors="raise")
    return filtered.sort_values("due_date", ascending=True).reset_index(drop=True)


def delete_task(csv_path: str | Path, task_id: int) -> None:
    """Delete an existing task unless another task directly depends on it."""
    tasks = load_tasks(csv_path)
    match = _task_match(tasks, task_id)
    dependent_names = dependent_task_names(tasks, task_id)
    if dependent_names:
        raise ValueError(
            "다른 업무가 이 업무를 선행 업무로 참조하고 있어 삭제할 수 없습니다: "
            + ", ".join(dependent_names)
        )
    _save_tasks(csv_path, tasks.loc[~match].reset_index(drop=True))
