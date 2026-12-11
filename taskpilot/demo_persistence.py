"""Validated browser-persistence payloads for the public TaskPilot demo.

This module is deliberately Streamlit-free. Browser localStorage is untrusted input;
it is only restored after schema and field validation. The UI bridge owns browser I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Mapping
from zoneinfo import ZoneInfo

import pandas as pd

KST = ZoneInfo("Asia/Seoul")
SCHEMA_VERSION = 1
RETENTION_DAYS = 7
STORAGE_KEY = "taskpilot.v3.demo.persistence"
MAX_RECORDS = 1_000
TASK_REQUIRED_COLUMNS = {
    "id", "task_name", "due_date", "importance", "estimated_hours", "completed",
    "project", "assignee", "status", "description", "created_at", "updated_at",
    "completed_at", "auto_importance", "importance_method", "importance_reason",
    "importance_source", "impact_level", "impact_source", "predecessor_ids",
}
PROJECT_REQUIRED_COLUMNS = {"project", "created_at"}


@dataclass(frozen=True)
class PayloadResult:
    status: str
    tasks: pd.DataFrame | None = None
    projects: pd.DataFrame | None = None
    last_mutation_at: datetime | None = None
    expires_at: datetime | None = None


def kst_now() -> datetime:
    """Return timezone-aware current time in the service's KST policy timezone."""
    return datetime.now(KST).replace(microsecond=0)


def frame_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Convert a DataFrame to JSON-safe records without dataframe index data."""
    return frame.where(pd.notna(frame), "").to_dict(orient="records")


def _parse_kst_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(KST)


def build_payload(tasks: pd.DataFrame, projects: pd.DataFrame, changed_at: datetime) -> dict[str, Any]:
    """Create a versioned browser payload after an actual task/project mutation."""
    moment = changed_at.astimezone(KST).replace(microsecond=0)
    expiry = moment + timedelta(days=RETENTION_DAYS)
    return {
        "schema_version": SCHEMA_VERSION,
        "last_mutation_at": moment.isoformat(),
        "expires_at": expiry.isoformat(),
        "tasks": frame_records(tasks),
        "projects": frame_records(projects),
    }


def parse_payload(value: object) -> dict[str, Any] | None:
    """Narrow an untrusted localStorage value to a mapping before validation."""
    if not isinstance(value, Mapping):
        return None
    return dict(value)


def _valid_task_frame(records: object) -> pd.DataFrame | None:
    if not isinstance(records, list) or len(records) > MAX_RECORDS or not all(isinstance(row, Mapping) for row in records):
        return None
    frame = pd.DataFrame(records)
    if not TASK_REQUIRED_COLUMNS.issubset(frame.columns):
        return None
    if "estimated_max_hours" not in frame.columns:
        frame["estimated_max_hours"] = frame["estimated_hours"]
    else:
        frame["estimated_max_hours"] = frame["estimated_max_hours"].where(frame["estimated_max_hours"].notna(), frame["estimated_hours"])
    if frame.empty:
        return frame.reindex(columns=sorted(TASK_REQUIRED_COLUMNS))
    try:
        ids = pd.to_numeric(frame["id"], errors="raise").astype(int)
        importance = pd.to_numeric(frame["importance"], errors="raise").astype(int)
        hours = pd.to_numeric(frame["estimated_hours"], errors="raise").astype(float)
        max_hours = pd.to_numeric(frame["estimated_max_hours"], errors="raise").astype(float)
        due_dates = pd.to_datetime(frame["due_date"], format="%Y-%m-%d", errors="raise")
    except (TypeError, ValueError):
        return None
    if (ids <= 0).any() or ids.duplicated().any() or not importance.between(1, 5).all() or (hours <= 0).any() or (max_hours < hours).any() or due_dates.isna().any():
        return None
    for field, limit in {"task_name": 100, "project": 80, "assignee": 50, "description": 1000}.items():
        if frame[field].map(lambda item: isinstance(item, str) and len(item) <= limit).eq(False).any():
            return None
    return frame.loc[:, list(frame.columns)].copy(deep=True)


def _valid_project_frame(records: object) -> pd.DataFrame | None:
    if not isinstance(records, list) or len(records) > MAX_RECORDS or not all(isinstance(row, Mapping) for row in records):
        return None
    frame = pd.DataFrame(records)
    if not PROJECT_REQUIRED_COLUMNS.issubset(frame.columns):
        return None
    if frame["project"].map(lambda item: isinstance(item, str) and 0 < len(item) <= 80).eq(False).any():
        return None
    return frame.loc[:, list(frame.columns)].copy(deep=True)


def evaluate_payload(value: object, now: datetime | None = None) -> PayloadResult:
    """Validate and classify browser data without mutating its TTL on read."""
    payload = parse_payload(value)
    if payload is None or payload.get("schema_version") != SCHEMA_VERSION:
        return PayloadResult("invalid")
    last_mutation_at = _parse_kst_timestamp(payload.get("last_mutation_at"))
    expires_at = _parse_kst_timestamp(payload.get("expires_at"))
    if last_mutation_at is None or expires_at is None or expires_at != last_mutation_at + timedelta(days=RETENTION_DAYS):
        return PayloadResult("invalid")
    current = (now or kst_now()).astimezone(KST)
    if current > expires_at:
        return PayloadResult("expired", last_mutation_at=last_mutation_at, expires_at=expires_at)
    tasks = _valid_task_frame(payload.get("tasks"))
    projects = _valid_project_frame(payload.get("projects"))
    if tasks is None or projects is None:
        return PayloadResult("invalid")
    return PayloadResult("valid", tasks=tasks, projects=projects, last_mutation_at=last_mutation_at, expires_at=expires_at)
