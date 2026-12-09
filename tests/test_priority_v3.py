from __future__ import annotations

from datetime import date

import pandas as pd

from taskpilot.core import (
    explain_smart_recommendation,
    smart_excluded_tasks,
    smart_rank_tasks,
)


TODAY = date(2026, 12, 10)


def _task(
    task_id: int,
    name: str,
    *,
    importance: int = 3,
    due_date: str = "2026-12-13",
    estimated_hours: float = 2,
    status: str = "대기",
    completed: bool = False,
    impact_level: str = "미확인",
    predecessor_ids: str = "[]",
) -> dict[str, object]:
    return {
        "id": task_id,
        "task_name": name,
        "due_date": due_date,
        "importance": importance,
        "estimated_hours": estimated_hours,
        "completed": completed,
        "status": status,
        "impact_level": impact_level,
        "predecessor_ids": predecessor_ids,
        "importance_source": "자동 평가",
        "auto_importance": importance,
        "importance_reason": "테스트용 규칙 기반 평가 결과",
    }


def test_impact_is_a_bounded_tie_breaker_without_double_counting_high_importance():
    tasks = pd.DataFrame(
        [
            _task(1, "팀 영향 동점 업무", impact_level="팀"),
            _task(2, "고객 영향 동점 업무", impact_level="고객/서비스"),
            _task(3, "고중요 고객 업무", importance=5, impact_level="고객/서비스"),
            _task(4, "고중요 팀 업무", importance=5, impact_level="팀"),
            _task(5, "기존 영향 미확인 업무", impact_level="미확인"),
        ]
    )

    ranked = smart_rank_tasks(tasks, today=TODAY)
    by_id = ranked.set_index("id")

    assert ranked.loc[ranked["id"].isin([1, 2]), "id"].tolist() == [2, 1]
    assert int(by_id.loc[2, "impact_score"]) == 1
    assert int(by_id.loc[1, "impact_score"]) == 0
    assert int(by_id.loc[3, "impact_score"]) == 0
    assert int(by_id.loc[4, "impact_score"]) == 0
    assert int(by_id.loc[3, "smart_score"]) == int(by_id.loc[4, "smart_score"])
    assert int(by_id.loc[5, "impact_score"]) == 0
    assert int(by_id.loc[5, "smart_score"]) == int(by_id.loc[1, "smart_score"])


def test_deadline_status_and_score_components_remain_visible_and_add_up():
    tasks = pd.DataFrame(
        [
            _task(
                1,
                "마감 초과 진행 업무",
                importance=2,
                due_date="2026-12-09",
                estimated_hours=10,
                status="진행 중",
                impact_level="고객/서비스",
            )
        ]
    )

    task = smart_rank_tasks(tasks, today=TODAY).iloc[0]
    expected_total = (
        int(task["importance_component"])
        + int(task["urgency_score"])
        + int(task["overdue_bonus"])
        + int(task["feasibility_score"])
        + int(task["status_score"])
        + int(task["impact_score"])
    )

    assert int(task["overdue_bonus"]) == 5
    assert int(task["status_score"]) == 2
    assert int(task["impact_score"]) == 1
    assert int(task["smart_score"]) == expected_total
    explanation = explain_smart_recommendation(task)
    assert "영향도 고객/서비스 +1" in explanation
    assert "마감 초과 가중치 +5" in explanation
    assert f"추천 점수 {expected_total}점" in explanation


def test_completed_and_blocked_tasks_are_excluded_then_unblocked_task_is_ranked():
    tasks = pd.DataFrame(
        [
            _task(1, "완료된 선행 업무", completed=True, status="완료"),
            _task(2, "완료 후 가능한 후속 업무", predecessor_ids="[1]"),
            _task(3, "미완료 선행 업무", status="진행 중"),
            _task(4, "차단된 후속 업무", predecessor_ids="[3]"),
            _task(5, "완료 업무", completed=True, status="완료"),
        ]
    )

    ranked = smart_rank_tasks(tasks, today=TODAY)
    excluded = smart_excluded_tasks(tasks, today=TODAY).set_index("id")

    assert 2 in ranked["id"].tolist()
    assert 4 not in ranked["id"].tolist()
    assert 1 not in ranked["id"].tolist()
    assert 5 not in ranked["id"].tolist()
    assert "선행 업무 미완료" in excluded.loc[4, "exclusion_reason"]
    assert excluded.loc[1, "exclusion_reason"] == "완료된 업무"
    assert excluded.loc[5, "exclusion_reason"] == "완료된 업무"


def test_exact_smart_score_ties_keep_due_date_then_id_order():
    tasks = pd.DataFrame(
        [
            _task(3, "나중 마감", importance=4, due_date="2026-12-25", impact_level="팀"),
            _task(2, "빠른 마감 높은 ID", due_date="2026-12-13", impact_level="팀"),
            _task(1, "빠른 마감 낮은 ID", due_date="2026-12-13", impact_level="팀"),
        ]
    )

    ranked = smart_rank_tasks(tasks, today=TODAY)

    assert ranked["id"].tolist() == [1, 2, 3]
