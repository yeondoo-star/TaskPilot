"""Core priority calculation for TaskPilot."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from taskpilot.dependencies import stored_predecessor_ids


def urgency_score(due_date: object, today: date) -> int:
    """Return deadline urgency points from 1 to 5."""
    due = pd.to_datetime(due_date).date()
    days_remaining = (due - today).days
    if days_remaining <= 0:
        return 5
    if days_remaining <= 2:
        return 4
    if days_remaining <= 7:
        return 3
    if days_remaining <= 14:
        return 2
    return 1


def rank_tasks(tasks: pd.DataFrame, today: date | None = None) -> pd.DataFrame:
    """Exclude completed work and rank by importance plus deadline urgency."""
    current_date = today or date.today()
    ranked = tasks.copy()
    ranked["completed"] = ranked["completed"].astype(bool)
    ranked = ranked[~ranked["completed"]].copy()
    ranked["importance"] = pd.to_numeric(ranked["importance"], errors="raise").astype("int64")
    ranked["due_date"] = pd.to_datetime(ranked["due_date"], errors="raise")

    if ranked.empty:
        ranked["urgency_score"] = pd.Series(dtype="int64")
        ranked["priority_score"] = pd.Series(dtype="int64")
        return ranked

    ranked["urgency_score"] = ranked["due_date"].apply(
        lambda due: urgency_score(due, current_date)
    ).astype("int64")
    ranked["priority_score"] = (
        ranked["importance"].astype("int64") + ranked["urgency_score"].astype("int64")
    )
    return ranked.sort_values(
        by=["priority_score", "due_date"], ascending=[False, True]
    ).reset_index(drop=True)


def explain_recommendation(task: pd.Series) -> str:
    """Create a human-readable explanation for one ranking result."""
    return (
        f"중요도 {int(task['importance'])}/5 + "
        f"마감 임박 점수 {int(task['urgency_score'])}/5 = "
        f"우선순위 {int(task['priority_score'])}점"
    )


STATUS_SCORE = {"대기": 0, "진행 중": 2, "검토 중": 1}
COMPLETED_STATUS = "완료"
SMART_SCORE_COLUMNS = (
    "urgency_score",
    "importance_component",
    "overdue_bonus",
    "feasibility_score",
    "status_score",
    "impact_score",
    "schedule_available_hours",
    "schedule_risk_score",
    "smart_score",
)


def execution_feasibility_score(estimated_hours: object) -> int:
    """Score whether a task can be started in a short, practical work block."""
    hours = float(estimated_hours)
    if hours <= 2:
        return 2
    if hours <= 4:
        return 1
    if hours > 8:
        return -1
    return 0


def available_work_hours(due_date: object, today: date, daily_capacity: float = 8.0) -> float:
    """Return weekday work capacity from today through a deadline, inclusive."""
    due = pd.to_datetime(due_date).date()
    if due < today:
        return 0.0
    current = today
    hours = 0.0
    while current <= due:
        if current.weekday() < 5:
            hours += daily_capacity
        current += timedelta(days=1)
    return hours


def schedule_risk_score(
    maximum_hours: object,
    due_date: object,
    today: date,
    *,
    minimum_hours: object | None = None,
    daily_capacity: float = 8.0,
) -> int:
    """Score deadline capacity risk, reserving overdue handling for its own bonus."""
    due = pd.to_datetime(due_date).date()
    if due < today:
        return 0
    available = available_work_hours(due, today, daily_capacity)
    maximum = float(maximum_hours)
    minimum = maximum if minimum_hours is None else float(minimum_hours)
    average = (minimum + maximum) / 2
    if minimum > available:
        return 3
    if average > available:
        return 2
    if maximum >= available:
        return 1
    return 0


def impact_score(impact_level: object, importance: object) -> int:
    """Apply at most one impact point to avoid duplicating automatic importance logic.

    The existing automatic importance classifier already raises importance for
    customer/service incidents, deliveries, and builds. Impact therefore acts
    only as a bounded tie-breaker for lower-importance work. Legacy rows with
    unknown impact receive zero, not a penalty.
    """
    normalized_impact = str(impact_level or "미확인").strip()
    normalized_importance = int(importance)
    if normalized_impact == "고객/서비스" and normalized_importance <= 3:
        return 1
    return 0


def _is_completed(task: pd.Series) -> bool:
    return bool(task.get("completed", False)) or str(task.get("status", "")) == COMPLETED_STATUS


def _empty_scored_tasks(tasks: pd.DataFrame) -> pd.DataFrame:
    empty = tasks.copy()
    for column in SMART_SCORE_COLUMNS:
        empty[column] = pd.Series(dtype="int64")
    return empty


def _score_smart_tasks(tasks: pd.DataFrame, current_date: date, daily_capacity: float) -> pd.DataFrame:
    """Calculate v3 scores for tasks already confirmed as recommendable."""
    ranked = tasks.copy()
    if ranked.empty:
        return _empty_scored_tasks(ranked)

    ranked["importance"] = pd.to_numeric(ranked["importance"], errors="raise").astype("int64")
    ranked["estimated_hours"] = pd.to_numeric(
        ranked["estimated_hours"], errors="raise"
    ).astype(float)
    if "estimated_max_hours" not in ranked.columns:
        ranked["estimated_max_hours"] = ranked["estimated_hours"]
    else:
        ranked["estimated_max_hours"] = pd.to_numeric(
            ranked["estimated_max_hours"], errors="coerce"
        ).fillna(ranked["estimated_hours"]).astype(float)
    ranked["due_date"] = pd.to_datetime(ranked["due_date"], errors="raise")
    if "impact_level" not in ranked.columns:
        ranked["impact_level"] = "미확인"

    ranked["urgency_score"] = ranked["due_date"].apply(
        lambda due: urgency_score(due, current_date)
    ).astype("int64")
    ranked["importance_component"] = (ranked["importance"] * 2).astype("int64")
    ranked["overdue_bonus"] = (ranked["due_date"].dt.date < current_date).astype("int64") * 5
    ranked["feasibility_score"] = ranked["estimated_hours"].apply(
        execution_feasibility_score
    ).astype("int64")
    ranked["status_score"] = ranked.get("status", pd.Series("", index=ranked.index)).map(
        STATUS_SCORE
    ).fillna(0).astype("int64")
    ranked["impact_score"] = ranked.apply(
        lambda task: impact_score(task["impact_level"], task["importance"]), axis=1
    ).astype("int64")
    ranked["schedule_available_hours"] = ranked["due_date"].apply(
        lambda due: available_work_hours(due, current_date, daily_capacity)
    ).astype(float)
    ranked["schedule_risk_score"] = ranked.apply(
        lambda task: schedule_risk_score(
            task["estimated_max_hours"], task["due_date"], current_date,
            minimum_hours=task["estimated_hours"], daily_capacity=daily_capacity,
        ),
        axis=1,
    ).astype("int64")
    ranked["smart_score"] = (
        ranked["importance_component"]
        + ranked["urgency_score"]
        + ranked["overdue_bonus"]
        + ranked["feasibility_score"]
        + ranked["status_score"]
        + ranked["impact_score"]
        + ranked["schedule_risk_score"]
    ).astype("int64")
    return ranked.sort_values(
        by=["smart_score", "due_date", "id"], ascending=[False, True, True]
    ).reset_index(drop=True)


def smart_recommendation_results(
    tasks: pd.DataFrame,
    today: date | None = None,
    *,
    reference_tasks: pd.DataFrame | None = None,
    daily_capacity: float = 8.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ranked tasks and excluded tasks with deterministic Korean reasons."""
    current_date = today or date.today()
    candidates = tasks.copy().reset_index(drop=True)
    reference = (reference_tasks if reference_tasks is not None else tasks).copy().reset_index(drop=True)

    if candidates.empty:
        empty = _empty_scored_tasks(candidates)
        empty["exclusion_reason"] = pd.Series(dtype="object")
        return empty, empty

    reference_ids = set(reference.get("id", pd.Series(dtype="int64")).astype(int).tolist())
    completed_ids = {
        int(task["id"])
        for _, task in reference.iterrows()
        if _is_completed(task)
    }
    eligible_indexes: list[int] = []
    excluded_reasons: dict[int, str] = {}

    for index, task in candidates.iterrows():
        if _is_completed(task):
            excluded_reasons[index] = "완료된 업무"
            continue
        predecessors = stored_predecessor_ids(task.get("predecessor_ids", "[]"))
        unknown_ids = [task_id for task_id in predecessors if task_id not in reference_ids]
        if unknown_ids:
            excluded_reasons[index] = "선행 업무 확인 필요: " + ", ".join(map(str, unknown_ids))
            continue
        incomplete_ids = [task_id for task_id in predecessors if task_id not in completed_ids]
        if incomplete_ids:
            excluded_reasons[index] = "선행 업무 미완료: " + ", ".join(map(str, incomplete_ids))
            continue
        eligible_indexes.append(index)

    ranked = _score_smart_tasks(candidates.loc[eligible_indexes].copy(), current_date, daily_capacity)
    excluded = candidates.loc[sorted(excluded_reasons)].copy()
    excluded["exclusion_reason"] = [excluded_reasons[index] for index in sorted(excluded_reasons)]
    return ranked, excluded.reset_index(drop=True)


def smart_rank_tasks(
    tasks: pd.DataFrame,
    today: date | None = None,
    *,
    reference_tasks: pd.DataFrame | None = None,
    daily_capacity: float = 8.0,
) -> pd.DataFrame:
    """Rank only incomplete tasks whose predecessors are complete."""
    ranked, _ = smart_recommendation_results(tasks, today, reference_tasks=reference_tasks, daily_capacity=daily_capacity)
    return ranked


def smart_excluded_tasks(
    tasks: pd.DataFrame,
    today: date | None = None,
    *,
    reference_tasks: pd.DataFrame | None = None,
    daily_capacity: float = 8.0,
) -> pd.DataFrame:
    """Return completed or dependency-blocked tasks and their exclusion reasons."""
    _, excluded = smart_recommendation_results(tasks, today, reference_tasks=reference_tasks, daily_capacity=daily_capacity)
    return excluded


def explain_smart_recommendation(task: pd.Series) -> str:
    """Give a Korean explanation of each v3 smart recommendation."""
    parts = [
        f"중요도 {int(task['importance'])}/5 × 2 = {int(task['importance_component'])}",
        f"마감 임박 {int(task['urgency_score'])}점",
    ]
    if int(task["overdue_bonus"]) > 0:
        parts.append("마감 초과 가중치 +5")
    schedule_risk = int(task["schedule_risk_score"])
    if schedule_risk:
        parts.append(
            f"마감까지 가용 시간 {float(task['schedule_available_hours']):.1f}시간 대비 일정 위험 +{schedule_risk}"
        )
    feasibility = int(task["feasibility_score"])
    if feasibility > 0:
        parts.append(f"예상 {float(task['estimated_hours']):.1f}시간으로 실행 가능성 +{feasibility}")
    elif feasibility < 0:
        parts.append(f"예상 {float(task['estimated_hours']):.1f}시간으로 실행 가능성 {feasibility}")
    else:
        parts.append(f"예상 {float(task['estimated_hours']):.1f}시간")
    if int(task["status_score"]) > 0:
        parts.append(f"{task.get('status', '')} 상태 +{int(task['status_score'])}")

    impact = str(task.get("impact_level", "미확인"))
    adjustment = int(task["impact_score"])
    if adjustment:
        parts.append(f"영향도 {impact} +{adjustment} (낮은 중요도 업무의 동점 보정)")
    elif impact == "고객/서비스":
        parts.append("영향도 고객/서비스: 중요도에 이미 반영되어 추가점 없음")
    elif impact == "미확인":
        parts.append("영향도 미확인: 불이익 없음")
    else:
        parts.append(f"영향도 {impact}: 추가점 없음")

    source = str(task.get("importance_source", ""))
    automatic_score = task.get("auto_importance", "")
    importance_reason = str(task.get("importance_reason", "")).strip()
    if source == "자동 평가" and importance_reason:
        parts.append(f"자동 평가 근거: {importance_reason}")
    elif source == "사용자 보정" and importance_reason:
        parts.append(f"자동 평가 {automatic_score}/5점을 사용자 보정")
    elif source == "기존 값":
        parts.append("기존 중요도 값을 유지")
    parts.append(f"추천 점수 {int(task['smart_score'])}점")
    return " · ".join(parts)
