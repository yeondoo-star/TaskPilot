"""Pure Pandas calculations for the TaskPilot v2.0 dashboard."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

COMPLETED_STATUS = "완료"
STATUS_TO_METRIC = {
    "대기": "waiting",
    "진행 중": "in_progress",
    "검토 중": "in_review",
    "완료": "completed",
}
PROJECT_COLUMNS = ["project", "total", "completed", "progress_rate", "overdue"]
WORKLOAD_COLUMNS = ["assignee", "incomplete_count", "incomplete_hours", "completed_count"]


def _prepared(tasks: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with safe due-date and hours dtypes for dashboard calculations."""
    prepared = tasks.copy()
    if prepared.empty:
        return prepared
    prepared["due_date"] = pd.to_datetime(
        prepared["due_date"], errors="raise"
    ).dt.date.astype("object")
    prepared["estimated_hours"] = pd.to_numeric(
        prepared["estimated_hours"], errors="raise"
    ).astype(float)
    return prepared


def _incomplete(tasks: pd.DataFrame) -> pd.DataFrame:
    return tasks[tasks["status"] != COMPLETED_STATUS].copy()


def _overdue(tasks: pd.DataFrame, today: date) -> pd.DataFrame:
    active = _incomplete(tasks)
    if active.empty:
        return active
    return active[active["due_date"] < today].copy()


def dashboard_summary(tasks: pd.DataFrame, today: date) -> dict[str, int | float]:
    """Calculate status counts, overdue count, and completion percentage."""
    prepared = _prepared(tasks)
    total = len(prepared)
    completed = int((prepared["status"] == COMPLETED_STATUS).sum()) if total else 0
    return {
        "total": total,
        "waiting": int((prepared["status"] == "대기").sum()) if total else 0,
        "in_progress": int((prepared["status"] == "진행 중").sum()) if total else 0,
        "in_review": int((prepared["status"] == "검토 중").sum()) if total else 0,
        "completed": completed,
        "overdue": len(_overdue(prepared, today)),
        "completion_rate": round((completed / total) * 100, 1) if total else 0.0,
    }


def project_progress(tasks: pd.DataFrame, today: date) -> pd.DataFrame:
    """Calculate project totals, completion rate, and overdue count."""
    prepared = _prepared(tasks)
    if prepared.empty:
        return pd.DataFrame(columns=PROJECT_COLUMNS)
    rows = []
    for project, group in prepared.groupby("project", sort=True, dropna=False):
        total = len(group)
        completed = int((group["status"] == COMPLETED_STATUS).sum())
        rows.append(
            {
                "project": project,
                "total": total,
                "completed": completed,
                "progress_rate": round((completed / total) * 100, 1) if total else 0.0,
                "overdue": len(_overdue(group, today)),
            }
        )
    return pd.DataFrame(rows, columns=PROJECT_COLUMNS)


def assignee_workload(tasks: pd.DataFrame) -> pd.DataFrame:
    """Summarize open work count/hours and completed count by assignee."""
    prepared = _prepared(tasks)
    if prepared.empty:
        return pd.DataFrame(columns=WORKLOAD_COLUMNS)
    rows = []
    for assignee, group in prepared.groupby("assignee", sort=True, dropna=False):
        incomplete = _incomplete(group)
        rows.append(
            {
                "assignee": assignee,
                "incomplete_count": len(incomplete),
                "incomplete_hours": float(incomplete["estimated_hours"].sum()),
                "completed_count": int((group["status"] == COMPLETED_STATUS).sum()),
            }
        )
    return pd.DataFrame(rows, columns=WORKLOAD_COLUMNS).sort_values(
        ["incomplete_hours", "assignee"], ascending=[False, True]
    ).reset_index(drop=True)


def deadline_buckets(tasks: pd.DataFrame, today: date) -> dict[str, pd.DataFrame]:
    """Return active tasks due today, within the next three days, and overdue."""
    prepared = _prepared(tasks)
    active = _incomplete(prepared)
    if active.empty:
        empty = active.reset_index(drop=True)
        return {"today": empty, "within_three_days": empty, "overdue": empty}
    return {
        "today": active[active["due_date"] == today].sort_values("due_date").reset_index(drop=True),
        "within_three_days": active[
            (active["due_date"] > today) & (active["due_date"] <= today + timedelta(days=3))
        ].sort_values("due_date").reset_index(drop=True),
        "overdue": _overdue(active, today).sort_values("due_date").reset_index(drop=True),
    }
