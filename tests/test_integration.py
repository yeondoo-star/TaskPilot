from datetime import date

from taskpilot.analytics import assignee_workload, dashboard_summary, deadline_buckets, project_progress
from taskpilot.core import smart_rank_tasks
from taskpilot.reports import build_weekly_report_markdown, weekly_summary_csv
from taskpilot.storage import (
    add_task,
    create_project,
    delete_task,
    filter_tasks,
    load_tasks,
    update_task,
)


def test_end_to_end_taskpilot_workflow_with_persistence(tmp_path):
    tasks_path = tmp_path / "tasks.csv"
    projects_path = tmp_path / "projects.csv"
    today = date(2026, 11, 4)

    create_project(projects_path, "통합 검증")
    first = add_task(
        tasks_path,
        "지연 검증 업무",
        date(2026, 11, 3),
        5,
        2,
        project="통합 검증",
        assignee="연준",
        status="대기",
        description="통합 테스트용 지연 업무",
    )
    second = add_task(
        tasks_path,
        "다음 주 검증 업무",
        date(2026, 11, 12),
        3,
        4,
        project="통합 검증",
        assignee="민지",
        status="진행 중",
        description="주간 보고서 다음 주 마감 검증",
    )

    update_task(
        tasks_path,
        first["id"],
        "지연 검증 업무 수정",
        date(2026, 11, 3),
        5,
        2,
        project="통합 검증",
        assignee="연준",
        status="진행 중",
        description="수정된 지연 업무",
    )
    update_task(
        tasks_path,
        first["id"],
        "지연 검증 업무 수정",
        date(2026, 11, 3),
        5,
        2,
        project="통합 검증",
        assignee="연준",
        status="검토 중",
        description="수정된 지연 업무",
    )
    update_task(
        tasks_path,
        first["id"],
        "지연 검증 업무 수정",
        date(2026, 11, 3),
        5,
        2,
        project="통합 검증",
        assignee="연준",
        status="완료",
        description="수정된 지연 업무",
    )

    completed = load_tasks(tasks_path)
    first_row = completed.loc[completed["id"] == first["id"]].iloc[0]
    assert first_row["task_name"] == "지연 검증 업무 수정"
    assert first_row["status"] == "완료"
    assert bool(first_row["completed"]) is True
    assert first_row["completed_at"]

    update_task(
        tasks_path,
        first["id"],
        "지연 검증 업무 수정",
        date(2026, 11, 3),
        5,
        2,
        project="통합 검증",
        assignee="연준",
        status="대기",
        description="수정된 지연 업무",
    )
    persisted = load_tasks(tasks_path)
    first_row = persisted.loc[persisted["id"] == first["id"]].iloc[0]
    assert first_row["status"] == "대기"
    assert bool(first_row["completed"]) is False
    assert first_row["completed_at"] == ""

    assert filter_tasks(persisted, project="통합 검증")["id"].tolist() == [first["id"], second["id"]]
    assert filter_tasks(persisted, assignee="연준")["id"].tolist() == [first["id"]]
    assert smart_rank_tasks(persisted, today=today)["id"].tolist()[0] == first["id"]
    assert len(deadline_buckets(persisted, today)["overdue"]) == 1
    assert project_progress(persisted, today).iloc[0]["progress_rate"] == 0.0
    assert assignee_workload(persisted).set_index("assignee").loc["연준", "incomplete_hours"] == 2.0

    report = build_weekly_report_markdown(persisted, date(2026, 11, 4))
    summary_csv = weekly_summary_csv(persisted, date(2026, 11, 4))
    assert "다음 주 검증 업무" in report
    assert summary_csv.set_index("항목").loc["다음 주 마감 예정", "건수"] == 1

    delete_task(tasks_path, second["id"])
    remaining = load_tasks(tasks_path)
    assert remaining["id"].tolist() == [first["id"]]

    update_task(
        tasks_path,
        first["id"],
        "지연 검증 업무 수정",
        date(2026, 11, 3),
        5,
        2,
        project="통합 검증",
        assignee="연준",
        status="완료",
        description="수정된 지연 업무",
    )
    all_completed = load_tasks(tasks_path)
    assert smart_rank_tasks(all_completed, today=today).empty
    assert dashboard_summary(all_completed, today)["completion_rate"] == 100.0
