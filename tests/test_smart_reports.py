from datetime import date

import pandas as pd

from taskpilot.core import explain_smart_recommendation, smart_rank_tasks
from taskpilot.reports import (
    build_weekly_report_markdown,
    weekly_report_data,
    weekly_summary_csv,
)


def smart_tasks() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"id": 1, "task_name": "임박 고중요", "due_date": "2026-11-05", "importance": 5, "estimated_hours": 2, "completed": False, "status": "대기", "project": "A", "assignee": "민지", "completed_at": ""},
            {"id": 2, "task_name": "마감초과", "due_date": "2026-11-03", "importance": 3, "estimated_hours": 10, "completed": False, "status": "진행 중", "project": "A", "assignee": "준호", "completed_at": ""},
            {"id": 3, "task_name": "장기 고중요", "due_date": "2026-11-20", "importance": 5, "estimated_hours": 10, "completed": False, "status": "검토 중", "project": "B", "assignee": "민지", "completed_at": ""},
            {"id": 4, "task_name": "완료 업무", "due_date": "2026-11-04", "importance": 5, "estimated_hours": 1, "completed": True, "status": "완료", "project": "B", "assignee": "준호", "completed_at": "2026-11-04T09:00:00"},
        ]
    )


def test_smart_priority_is_deterministic_and_excludes_completed_tasks():
    ranked = smart_rank_tasks(smart_tasks(), today=date(2026, 11, 4))

    assert ranked["task_name"].tolist() == ["마감초과", "임박 고중요", "장기 고중요"]
    assert ranked["smart_score"].tolist() == [17, 16, 11]
    assert "완료 업무" not in ranked["task_name"].tolist()
    assert "마감 초과 가중치 +5" in explain_smart_recommendation(ranked.iloc[0])
    assert "10.0시간" in explain_smart_recommendation(ranked.iloc[0])


def test_weekly_report_handles_multiple_legacy_completed_tasks_without_dates():
    tasks = pd.DataFrame(
        [
            {"id": 1, "task_name": "Unknown one", "due_date": "2026-11-01", "importance": 1, "estimated_hours": 1, "completed": True, "status": "완료", "project": "A", "assignee": "민지", "completed_at": ""},
            {"id": 2, "task_name": "Unknown two", "due_date": "2026-11-02", "importance": 1, "estimated_hours": 1, "completed": True, "status": "완료", "project": "A", "assignee": "민지", "completed_at": ""},
        ]
    )

    report = weekly_report_data(tasks, date(2026, 11, 2))

    assert report["completed_this_week"].empty
    assert len(report["completed_at_unknown"]) == 2


def test_weekly_report_uses_completed_at_and_does_not_invent_missing_dates():
    tasks = pd.DataFrame(
        [
            {"id": 1, "task_name": "이번 주 완료", "due_date": "2026-11-04", "importance": 3, "estimated_hours": 2, "completed": True, "status": "완료", "project": "A", "assignee": "민지", "completed_at": "2026-11-04T09:00:00"},
            {"id": 2, "task_name": "완료일 미확인", "due_date": "2026-11-05", "importance": 2, "estimated_hours": 1, "completed": True, "status": "완료", "project": "A", "assignee": "민지", "completed_at": ""},
            {"id": 3, "task_name": "지연 업무", "due_date": "2026-11-03", "importance": 5, "estimated_hours": 4, "completed": False, "status": "진행 중", "project": "B", "assignee": "준호", "completed_at": ""},
            {"id": 4, "task_name": "다음 주 마감", "due_date": "2026-11-12", "importance": 4, "estimated_hours": 3, "completed": False, "status": "검토 중", "project": "B", "assignee": "준호", "completed_at": ""},
        ]
    )

    report = weekly_report_data(tasks, date(2026, 11, 4))
    markdown = build_weekly_report_markdown(tasks, date(2026, 11, 4))
    csv_summary = weekly_summary_csv(tasks, date(2026, 11, 4))

    assert report["period_end"] == date(2026, 11, 10)
    assert report["summary"]["completion_rate"] == 50.0
    assert report["completed_this_week"]["task_name"].tolist() == ["이번 주 완료"]
    assert report["completed_at_unknown"]["task_name"].tolist() == ["완료일 미확인"]
    assert report["overdue"]["task_name"].tolist() == ["지연 업무"]
    assert report["next_week_due"]["task_name"].tolist() == ["다음 주 마감"]
    assert "완료일 미확인: 1건" in markdown
    assert "이번 주 완료" in markdown
    assert csv_summary.set_index("항목").loc["다음 주 마감 예정", "건수"] == 1
