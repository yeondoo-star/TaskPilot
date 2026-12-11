from datetime import date

import pandas as pd

from taskpilot.core import (
    available_work_hours,
    explain_recommendation,
    rank_tasks,
    schedule_risk_score,
    smart_rank_tasks,
)
from taskpilot.storage import (
    add_task,
    create_project,
    delete_task,
    filter_tasks,
    list_project_names,
    load_projects,
    load_tasks,
    update_completion,
    update_task,
)


def test_rank_tasks_excludes_completed_sorts_by_score_then_earlier_deadline():
    tasks = pd.DataFrame(
        [
            {"id": 1, "task_name": "Later tie", "due_date": "2026-11-10", "importance": 3, "estimated_hours": 2, "completed": False},
            {"id": 2, "task_name": "Earlier tie", "due_date": "2026-11-09", "importance": 3, "estimated_hours": 2, "completed": False},
            {"id": 3, "task_name": "Done", "due_date": "2026-11-04", "importance": 5, "estimated_hours": 1, "completed": True},
        ]
    )

    ranked = rank_tasks(tasks, today=date(2026, 11, 4))

    assert ranked["task_name"].tolist() == ["Earlier tie", "Later tie"]
    assert ranked["priority_score"].tolist() == [6, 6]
    assert "중요도 3/5" in explain_recommendation(ranked.iloc[0])
    assert "마감 임박 점수 3/5" in explain_recommendation(ranked.iloc[0])


def test_top_three_recommendations_keep_priority_order():
    tasks = pd.DataFrame(
        [
            {"id": 1, "task_name": "Low", "due_date": "2026-11-20", "importance": 1, "estimated_hours": 1, "completed": False},
            {"id": 2, "task_name": "Top", "due_date": "2026-11-04", "importance": 5, "estimated_hours": 1, "completed": False},
            {"id": 3, "task_name": "Second", "due_date": "2026-11-05", "importance": 5, "estimated_hours": 1, "completed": False},
            {"id": 4, "task_name": "Third", "due_date": "2026-11-06", "importance": 4, "estimated_hours": 1, "completed": False},
            {"id": 5, "task_name": "Completed", "due_date": "2026-11-04", "importance": 5, "estimated_hours": 1, "completed": True},
        ]
    )

    top_three = rank_tasks(tasks, today=date(2026, 11, 4)).head(3)

    assert top_three["task_name"].tolist() == ["Top", "Second", "Third"]


def test_rank_tasks_returns_empty_scored_table_when_every_task_is_completed():
    tasks = pd.DataFrame(
        [
            {
                "id": 1,
                "task_name": "Done",
                "due_date": "2026-11-04",
                "importance": 5,
                "estimated_hours": 1,
                "completed": True,
            }
        ]
    )

    ranked = rank_tasks(tasks, today=date(2026, 11, 4))

    assert ranked.empty
    assert ranked["importance"].dtype.kind in "iu"
    assert ranked["urgency_score"].dtype.kind in "iu"
    assert ranked["priority_score"].dtype.kind in "iu"


def test_available_work_hours_counts_kst_weekdays_through_deadline_and_zeroes_overdue():
    today = date(2026, 12, 10)  # Thursday

    assert available_work_hours("2026-12-10", today) == 8.0
    assert available_work_hours("2026-12-14", today) == 24.0
    assert available_work_hours("2026-12-09", today) == 0.0


def test_smart_ranking_falls_back_to_minimum_duration_and_adds_schedule_risk_band():
    tasks = pd.DataFrame(
        [
            {
                "id": 1,
                "task_name": "범위 없는 위험 업무",
                "due_date": "2026-12-10",
                "importance": 3,
                "estimated_hours": 9,
                "completed": False,
                "status": "대기",
                "predecessor_ids": "[]",
            }
        ]
    )

    ranked = smart_rank_tasks(tasks, today=date(2026, 12, 10))

    assert ranked.loc[0, "estimated_max_hours"] == 9.0
    assert ranked.loc[0, "schedule_available_hours"] == 8.0
    assert ranked.loc[0, "schedule_risk_score"] == 3
    assert ranked.loc[0, "smart_score"] == 13


def test_schedule_risk_uses_all_capacity_bands_and_does_not_bonus_overdue_work():
    today = date(2026, 12, 10)  # Thursday; deadline capacity is 8 hours.

    assert schedule_risk_score(9, "2026-12-10", today) == 3
    assert schedule_risk_score(8, "2026-12-10", today) == 1
    assert schedule_risk_score(6, "2026-12-10", today) == 0
    assert schedule_risk_score(99, "2026-12-09", today) == 0


def test_schedule_risk_uses_minimum_average_maximum_thresholds_and_selected_daily_capacity():
    today = date(2026, 12, 10)

    assert schedule_risk_score(6, "2026-12-10", today, minimum_hours=3, daily_capacity=5) == 1
    assert schedule_risk_score(6, "2026-12-10", today, minimum_hours=6, daily_capacity=5) == 3
    assert schedule_risk_score(6, "2026-12-10", today, minimum_hours=5, daily_capacity=5) == 2


def test_smart_ranking_reuses_selected_daily_capacity_for_schedule_risk():
    tasks = pd.DataFrame([{
        "id": 1, "task_name": "범위 업무", "due_date": "2026-12-10", "importance": 3,
        "estimated_hours": 3, "estimated_max_hours": 6, "completed": False,
        "status": "대기", "predecessor_ids": "[]",
    }])

    ranked = smart_rank_tasks(tasks, today=date(2026, 12, 10), daily_capacity=5)

    assert ranked.loc[0, "schedule_available_hours"] == 5.0
    assert ranked.loc[0, "schedule_risk_score"] == 1


def test_legacy_csv_is_migrated_without_losing_existing_task_values(tmp_path):
    csv_path = tmp_path / "legacy_tasks.csv"
    pd.DataFrame(
        [
            {"id": 1, "task_name": "Legacy active", "due_date": "2026-11-10", "importance": 3, "estimated_hours": 2, "completed": False},
            {"id": 2, "task_name": "Legacy done", "due_date": "2026-11-11", "importance": 4, "estimated_hours": 1, "completed": True},
        ]
    ).to_csv(csv_path, index=False)

    migrated = load_tasks(csv_path)
    saved = pd.read_csv(csv_path)

    assert migrated["id"].tolist() == [1, 2]
    assert migrated["task_name"].tolist() == ["Legacy active", "Legacy done"]
    assert migrated["due_date"].tolist() == ["2026-11-10", "2026-11-11"]
    assert migrated["importance"].tolist() == [3, 4]
    assert migrated["estimated_hours"].tolist() == [2, 1]
    assert migrated["project"].tolist() == ["미분류", "미분류"]
    assert migrated["assignee"].tolist() == ["미지정", "미지정"]
    assert migrated["status"].tolist() == ["진행 중", "완료"]
    assert migrated["completed"].tolist() == [False, True]
    assert migrated["description"].tolist() == ["", ""]
    assert migrated["created_at"].notna().all()
    assert migrated["updated_at"].notna().all()
    assert set(migrated.columns).issubset(saved.columns)


def test_new_metadata_fields_persist_and_completion_stays_in_sync(tmp_path):
    csv_path = tmp_path / "tasks.csv"

    created = add_task(
        csv_path,
        "Metadata task",
        date(2026, 11, 12),
        4,
        2.5,
        project="TaskPilot v2",
        assignee="홍길동",
        status="검토 중",
        description="마이그레이션 검증용 업무",
    )
    first_load = load_tasks(csv_path)
    update_completion(csv_path, created["id"], True)
    completed_load = load_tasks(csv_path)
    update_completion(csv_path, created["id"], False)
    reopened_load = load_tasks(csv_path)

    assert first_load.iloc[0]["project"] == "TaskPilot v2"
    assert first_load.iloc[0]["assignee"] == "홍길동"
    assert first_load.iloc[0]["status"] == "검토 중"
    assert first_load.iloc[0]["description"] == "마이그레이션 검증용 업무"
    assert first_load.iloc[0]["created_at"]
    assert first_load.iloc[0]["updated_at"]
    assert bool(completed_load.iloc[0]["completed"]) is True
    assert completed_load.iloc[0]["status"] == "완료"
    assert bool(reopened_load.iloc[0]["completed"]) is False
    assert reopened_load.iloc[0]["status"] == "진행 중"


def test_project_registration_and_task_filters_persist(tmp_path):
    tasks_path = tmp_path / "tasks.csv"
    projects_path = tmp_path / "projects.csv"

    create_project(projects_path, "고객 포털")
    create_project(projects_path, "데이터 플랫폼")
    first = add_task(
        tasks_path, "API 명세 작성", date(2026, 11, 12), 4, 2,
        project="고객 포털", assignee="민지", status="대기", description="초안 작성",
    )
    second = add_task(
        tasks_path, "ETL 점검", date(2026, 11, 8), 5, 3,
        project="데이터 플랫폼", assignee="준호", status="검토 중", description="배치 결과 확인",
    )
    update_task(
        tasks_path, second["id"], "ETL 점검", date(2026, 11, 8), 5, 3,
        project="데이터 플랫폼", assignee="민지", status="완료", description="검토 완료",
    )
    tasks = load_tasks(tasks_path)

    assert load_projects(projects_path)["project"].tolist() == ["고객 포털", "데이터 플랫폼"]
    assert list_project_names(projects_path, tasks) == ["고객 포털", "데이터 플랫폼"]
    assert filter_tasks(tasks, project="고객 포털")["task_name"].tolist() == ["API 명세 작성"]
    assert filter_tasks(tasks, assignee="민지")["task_name"].tolist() == ["ETL 점검", "API 명세 작성"]
    assert filter_tasks(tasks, status="완료")["task_name"].tolist() == ["ETL 점검"]
    assert filter_tasks(tasks, query="배치 결과")["task_name"].tolist() == []
    assert filter_tasks(tasks, query="검토 완료")["task_name"].tolist() == ["ETL 점검"]
    assert bool(tasks.loc[tasks["id"] == second["id"], "completed"].iloc[0]) is True
    assert bool(tasks.loc[tasks["id"] == first["id"], "completed"].iloc[0]) is False


def test_completed_at_is_recorded_on_completion_and_legacy_unknown_stays_blank(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    pd.DataFrame(
        [
            {"id": 1, "task_name": "Legacy done", "due_date": "2026-11-01", "importance": 3, "estimated_hours": 1, "completed": True}
        ]
    ).to_csv(csv_path, index=False)

    migrated = load_tasks(csv_path)
    assert migrated.iloc[0]["completed_at"] == ""

    created = add_task(csv_path, "New task", date(2026, 11, 12), 3, 1, status="진행 중")
    update_completion(csv_path, created["id"], True)
    completed = load_tasks(csv_path)
    completed_at = completed.loc[completed["id"] == created["id"], "completed_at"].iloc[0]
    assert completed_at

    update_completion(csv_path, created["id"], False)
    assert load_tasks(csv_path).loc[lambda frame: frame["id"] == created["id"], "completed_at"].iloc[0] == ""


def test_add_task_persists_and_completion_is_saved(tmp_path):
    csv_path = tmp_path / "tasks.csv"

    created = add_task(csv_path, "Write report", date(2026, 11, 12), 4, 2.5)
    update_completion(csv_path, created["id"], True)
    reloaded = load_tasks(csv_path)

    assert len(reloaded) == 1
    assert reloaded.iloc[0]["task_name"] == "Write report"
    assert bool(reloaded.iloc[0]["completed"]) is True


def test_task_can_be_edited_and_deleted_with_csv_persistence(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    created = add_task(csv_path, "Original", date(2026, 11, 12), 2, 1)

    update_task(csv_path, created["id"], "Updated", date(2026, 11, 15), 5, 3.5)
    update_completion(csv_path, created["id"], True)
    completed = load_tasks(csv_path)

    assert completed.iloc[0]["task_name"] == "Updated"
    assert completed.iloc[0]["due_date"] == "2026-11-15"
    assert int(completed.iloc[0]["importance"]) == 5
    assert float(completed.iloc[0]["estimated_hours"]) == 3.5
    assert bool(completed.iloc[0]["completed"]) is True

    update_completion(csv_path, created["id"], False)
    assert bool(load_tasks(csv_path).iloc[0]["completed"]) is False

    delete_task(csv_path, created["id"])
    assert load_tasks(csv_path).empty


def test_add_task_rejects_invalid_inputs(tmp_path):
    csv_path = tmp_path / "tasks.csv"

    try:
        add_task(csv_path, "   ", date(2026, 11, 12), 4, 2)
    except ValueError as error:
        assert "업무명" in str(error)
    else:
        raise AssertionError("빈 업무명을 거부해야 합니다.")

    try:
        add_task(csv_path, "Valid name", date(2026, 11, 12), 6, 2)
    except ValueError as error:
        assert "중요도" in str(error)
    else:
        raise AssertionError("범위 밖 중요도를 거부해야 합니다.")
