from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from taskpilot.planning import generate_daily_plan


TODAY = date(2026, 12, 10)


def _task(
    task_id: int,
    name: str,
    *,
    importance: int = 3,
    due_date: str = "2026-12-15",
    estimated_hours: object = 1.0,
    estimated_max_hours: object | None = None,
    status: str = "대기",
    completed: bool = False,
    impact_level: str = "미확인",
    predecessor_ids: str = "[]",
    project: str = "테스트 프로젝트",
) -> dict[str, object]:
    return {
        "id": task_id,
        "task_name": name,
        "due_date": due_date,
        "importance": importance,
        "estimated_hours": estimated_hours,
        **({"estimated_max_hours": estimated_max_hours} if estimated_max_hours is not None else {}),
        "completed": completed,
        "status": status,
        "impact_level": impact_level,
        "predecessor_ids": predecessor_ids,
        "project": project,
        "importance_source": "자동 평가",
        "auto_importance": importance,
        "importance_reason": "테스트용 자동 평가",
    }


def test_four_hour_plan_selects_high_priority_skips_long_task_and_keeps_remaining_time():
    tasks = pd.DataFrame(
        [
            _task(1, "마감 초과 긴급 업무", importance=5, due_date="2026-12-09", estimated_hours=2.5, status="진행 중"),
            _task(2, "남은 시간보다 긴 업무", importance=4, due_date="2026-12-11", estimated_hours=3.0),
            _task(3, "다음 짧은 업무", importance=3, due_date="2026-12-13", estimated_hours=1.0),
        ]
    )
    before = tasks.copy(deep=True)

    plan = generate_daily_plan(tasks, 4.0, today=TODAY)

    assert plan["planned"]["id"].tolist() == [1, 3]
    assert plan["planned"]["planned_order"].tolist() == [1, 2]
    assert plan["planned"]["cumulative_hours"].tolist() == [2.5, 3.5]
    assert plan["planned_count"] == 2
    assert plan["total_hours"] == 3.5
    assert plan["remaining_hours"] == 0.5
    skipped = plan["excluded"].set_index("id")
    assert "남은 시간" in skipped.loc[2, "exclusion_reason"]
    pd.testing.assert_frame_equal(tasks, before)


def test_capacity_change_regenerates_plan_with_more_fitting_work():
    tasks = pd.DataFrame(
        [
            _task(1, "첫 업무", importance=5, due_date="2026-12-09", estimated_hours=2.5, status="진행 중"),
            _task(2, "둘째 업무", importance=4, due_date="2026-12-11", estimated_hours=3.0),
            _task(3, "셋째 업무", importance=3, due_date="2026-12-13", estimated_hours=1.0),
        ]
    )

    four_hour_plan = generate_daily_plan(tasks, 4.0, today=TODAY)
    six_hour_plan = generate_daily_plan(tasks, 6.0, today=TODAY)

    assert four_hour_plan["planned"]["id"].tolist() == [1, 3]
    assert six_hour_plan["planned"]["id"].tolist() == [1, 2]
    assert six_hour_plan["total_hours"] == 5.5
    assert six_hour_plan["remaining_hours"] == 0.5


def test_plan_excludes_completed_and_blocked_tasks_but_includes_overdue_work():
    tasks = pd.DataFrame(
        [
            _task(1, "마감 초과 업무", importance=3, due_date="2026-12-09", estimated_hours=1, status="진행 중"),
            _task(2, "완료 업무", completed=True, status="완료"),
            _task(3, "미완료 선행 업무", estimated_hours=1, status="진행 중"),
            _task(4, "차단된 후속 업무", predecessor_ids="[3]", estimated_hours=1),
        ]
    )

    plan = generate_daily_plan(tasks, 4.0, today=TODAY)
    excluded = plan["excluded"].set_index("id")

    assert plan["planned"].iloc[0]["id"] == 1
    assert excluded.loc[2, "exclusion_reason"] == "완료된 업무"
    assert "선행 업무 미완료" in excluded.loc[4, "exclusion_reason"]


def test_plan_handles_all_completed_no_fit_and_invalid_effort_without_crashing():
    all_completed = pd.DataFrame([_task(1, "완료", completed=True, status="완료")])
    complete_plan = generate_daily_plan(all_completed, 4.0, today=TODAY)
    assert complete_plan["planned"].empty
    assert complete_plan["remaining_hours"] == 4.0
    assert complete_plan["excluded"].iloc[0]["exclusion_reason"] == "완료된 업무"

    no_fit = pd.DataFrame([_task(2, "2시간 업무", estimated_hours=2.0)])
    no_fit_plan = generate_daily_plan(no_fit, 0.5, today=TODAY)
    assert no_fit_plan["planned"].empty
    assert "남은 시간" in no_fit_plan["excluded"].iloc[0]["exclusion_reason"]

    invalid_effort = pd.DataFrame(
        [
            _task(3, "누락 시간", estimated_hours=""),
            _task(4, "0시간", estimated_hours=0),
        ]
    )
    invalid_plan = generate_daily_plan(invalid_effort, 4.0, today=TODAY)
    assert invalid_plan["planned"].empty
    assert invalid_plan["excluded"]["exclusion_reason"].tolist() == [
        "예상 소요시간이 유효하지 않아 계획에서 제외",
        "예상 소요시간이 유효하지 않아 계획에서 제외",
    ]


@pytest.mark.parametrize("available_hours", [0, 0.25, 16.5, 17])
def test_plan_rejects_time_outside_half_hour_range(available_hours):
    with pytest.raises(ValueError, match="0.5~16"):
        generate_daily_plan(pd.DataFrame(), available_hours, today=TODAY)


def test_plan_uses_average_duration_and_reports_range_totals_and_maximum_overrun():
    tasks = pd.DataFrame([_task(1, "범위 업무", estimated_hours=2, estimated_max_hours=6)])

    plan = generate_daily_plan(tasks, 4.0, today=TODAY)

    assert plan["planned"]["estimated_average_hours"].tolist() == [4.0]
    assert plan["planned"]["cumulative_hours"].tolist() == [4.0]
    assert plan["minimum_total_hours"] == 2.0
    assert plan["maximum_total_hours"] == 6.0
    assert plan["average_total_hours"] == 4.0
    assert plan["total_hours"] == 4.0
    assert plan["potential_maximum_overrun_hours"] == 2.0


def test_default_plan_capacity_is_eight_hours_on_weekdays_and_zero_on_weekends():
    tasks = pd.DataFrame([_task(1, "업무", estimated_hours=1)])

    weekday_plan = generate_daily_plan(tasks, today=date(2026, 12, 10))
    weekend_plan = generate_daily_plan(tasks, today=date(2026, 12, 12))

    assert weekday_plan["available_hours"] == 8.0
    assert weekday_plan["planned_count"] == 1
    assert weekend_plan["available_hours"] == 0.0
    assert weekend_plan["planned"].empty
