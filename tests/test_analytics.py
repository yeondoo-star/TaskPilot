from datetime import date

import pandas as pd

from taskpilot.analytics import (
    assignee_workload,
    dashboard_summary,
    deadline_buckets,
    project_progress,
)
from taskpilot.storage import filter_tasks


def sample_tasks() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"id": 1, "task_name": "Today", "due_date": "2026-11-04", "importance": 3, "estimated_hours": 2, "completed": False, "project": "A", "assignee": "Alice", "status": "대기", "description": ""},
            {"id": 2, "task_name": "Soon", "due_date": "2026-11-06", "importance": 4, "estimated_hours": 3, "completed": False, "project": "A", "assignee": "Alice", "status": "진행 중", "description": ""},
            {"id": 3, "task_name": "Overdue", "due_date": "2026-11-03", "importance": 5, "estimated_hours": 4, "completed": False, "project": "B", "assignee": "Bob", "status": "검토 중", "description": ""},
            {"id": 4, "task_name": "Finished old", "due_date": "2026-11-02", "importance": 2, "estimated_hours": 5, "completed": True, "project": "B", "assignee": "Bob", "status": "완료", "description": ""},
            {"id": 5, "task_name": "Finished today", "due_date": "2026-11-04", "importance": 1, "estimated_hours": 1, "completed": True, "project": "A", "assignee": "Alice", "status": "완료", "description": ""},
        ]
    )


def test_dashboard_metrics_project_progress_and_deadlines_are_accurate():
    tasks = sample_tasks()
    today = date(2026, 11, 4)

    summary = dashboard_summary(tasks, today)
    projects = project_progress(tasks, today).set_index("project")
    deadlines = deadline_buckets(tasks, today)

    assert summary == {
        "total": 5,
        "waiting": 1,
        "in_progress": 1,
        "in_review": 1,
        "completed": 2,
        "overdue": 1,
        "completion_rate": 40.0,
    }
    assert projects.loc["A", ["total", "completed", "overdue"]].tolist() == [3, 1, 0]
    assert projects.loc["A", "progress_rate"] == round(100 / 3, 1)
    assert projects.loc["B", ["total", "completed", "overdue", "progress_rate"]].tolist() == [2, 1, 1, 50.0]
    assert deadlines["today"]["task_name"].tolist() == ["Today"]
    assert deadlines["within_three_days"]["task_name"].tolist() == ["Soon"]
    assert deadlines["overdue"]["task_name"].tolist() == ["Overdue"]


def test_dashboard_handles_blank_due_dates_after_app_filtering():
    tasks = sample_tasks()
    tasks["due_date"] = ""

    assert dashboard_summary(filter_tasks(tasks), date(2026, 11, 4))["overdue"] == 0


def test_assignee_workload_and_empty_task_data_are_safe():
    today = date(2026, 11, 4)
    workload = assignee_workload(sample_tasks()).set_index("assignee")
    empty = pd.DataFrame(columns=sample_tasks().columns)

    assert workload.loc["Alice"].to_dict() == {
        "incomplete_count": 2,
        "incomplete_hours": 5.0,
        "completed_count": 1,
    }
    assert workload.loc["Bob"].to_dict() == {
        "incomplete_count": 1,
        "incomplete_hours": 4.0,
        "completed_count": 1,
    }
    assert dashboard_summary(empty, today)["completion_rate"] == 0.0
    assert project_progress(empty, today).empty
    assert assignee_workload(empty).empty
    assert all(bucket.empty for bucket in deadline_buckets(empty, today).values())
