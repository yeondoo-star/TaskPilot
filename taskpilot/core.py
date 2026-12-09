"""Core priority calculation for TaskPilot."""
from __future__ import annotations

from datetime import date

import pandas as pd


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


def smart_rank_tasks(tasks: pd.DataFrame, today: date | None = None) -> pd.DataFrame:
    """Rule-based deterministic ranking using deadline, effort, and workflow state."""
    current_date = today or date.today()
    ranked = tasks.copy()
    ranked["completed"] = ranked["completed"].astype(bool)
    if "status" in ranked.columns:
        ranked = ranked[(~ranked["completed"]) & (ranked["status"] != "완료")].copy()
    else:
        ranked = ranked[~ranked["completed"]].copy()
    ranked["importance"] = pd.to_numeric(ranked["importance"], errors="raise").astype("int64")
    ranked["estimated_hours"] = pd.to_numeric(
        ranked["estimated_hours"], errors="raise"
    ).astype(float)
    ranked["due_date"] = pd.to_datetime(ranked["due_date"], errors="raise")

    if ranked.empty:
        for column in (
            "urgency_score",
            "importance_component",
            "overdue_bonus",
            "feasibility_score",
            "status_score",
            "smart_score",
        ):
            ranked[column] = pd.Series(dtype="int64")
        return ranked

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
    ranked["smart_score"] = (
        ranked["importance_component"]
        + ranked["urgency_score"]
        + ranked["overdue_bonus"]
        + ranked["feasibility_score"]
        + ranked["status_score"]
    ).astype("int64")
    return ranked.sort_values(
        by=["smart_score", "due_date", "id"], ascending=[False, True, True]
    ).reset_index(drop=True)


def explain_smart_recommendation(task: pd.Series) -> str:
    """Give a Korean explanation of each rule-based smart recommendation."""
    parts = [
        f"중요도 {int(task['importance'])}/5 × 2 = {int(task['importance_component'])}",
        f"마감 임박 {int(task['urgency_score'])}점",
    ]
    if int(task["overdue_bonus"]) > 0:
        parts.append("마감 초과 가중치 +5")
    feasibility = int(task["feasibility_score"])
    if feasibility > 0:
        parts.append(f"예상 {float(task['estimated_hours']):.1f}시간으로 실행 가능성 +{feasibility}")
    elif feasibility < 0:
        parts.append(f"예상 {float(task['estimated_hours']):.1f}시간으로 실행 가능성 {feasibility}")
    else:
        parts.append(f"예상 {float(task['estimated_hours']):.1f}시간")
    if int(task["status_score"]) > 0:
        parts.append(f"{task.get('status', '')} 상태 +{int(task['status_score'])}")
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
