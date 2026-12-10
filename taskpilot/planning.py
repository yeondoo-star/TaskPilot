"""Deterministic KST daily work-plan generation for TaskPilot."""
from __future__ import annotations

from datetime import date, datetime
from math import isfinite
from zoneinfo import ZoneInfo

import pandas as pd

from taskpilot.core import smart_recommendation_results

KST = ZoneInfo("Asia/Seoul")
PLAN_COLUMNS = (
    "estimated_average_hours",
    "planned_order",
    "cumulative_hours",
    "remaining_hours",
)
INVALID_EFFORT_REASON = "예상 소요시간이 유효하지 않아 계획에서 제외"


def kst_today() -> date:
    """Return the current calendar date in Korea Standard Time."""
    return datetime.now(KST).date()


def validate_available_hours(available_hours: object) -> float:
    """Accept only 0.5 to 16 hours in half-hour increments."""
    try:
        hours = float(available_hours)
    except (TypeError, ValueError) as error:
        raise ValueError("사용 가능 시간은 0.5~16시간 범위여야 합니다.") from error
    if not isfinite(hours) or not 0.5 <= hours <= 16 or round(hours * 2) != hours * 2:
        raise ValueError("사용 가능 시간은 0.5~16시간 범위에서 0.5시간 단위여야 합니다.")
    return hours


def default_available_hours(plan_date: date) -> float:
    """Return the default daily capacity for a KST calendar date."""
    return 8.0 if plan_date.weekday() < 5 else 0.0


def _empty_planned(tasks: pd.DataFrame) -> pd.DataFrame:
    empty = tasks.iloc[0:0].copy()
    for column in PLAN_COLUMNS:
        empty[column] = pd.Series(dtype="float64" if column != "planned_order" else "int64")
    return empty


def _with_reason(tasks: pd.DataFrame, reason: str) -> pd.DataFrame:
    excluded = tasks.copy()
    excluded["exclusion_reason"] = reason
    return excluded


def generate_daily_plan(
    tasks: pd.DataFrame,
    available_hours: object | None = None,
    *,
    today: date | None = None,
    reference_tasks: pd.DataFrame | None = None,
) -> dict[str, object]:
    """Build an explainable plan without mutating input tasks or persistent data.

    Eligible tasks are first ordered by the v3 smart recommendation rule. The
    planner selects work by the average of its minimum and maximum durations,
    continuing after tasks that do not fit in the remaining time.
    """
    plan_date = today or kst_today()
    capacity = (
        default_available_hours(plan_date)
        if available_hours is None
        else validate_available_hours(available_hours)
    )
    source = tasks.copy(deep=True).reset_index(drop=True)
    reference = reference_tasks.copy(deep=True) if reference_tasks is not None else source.copy(deep=True)

    if "estimated_hours" not in source.columns:
        effort_values = pd.Series(float("nan"), index=source.index, dtype="float64")
    else:
        effort_values = pd.to_numeric(source["estimated_hours"], errors="coerce")
    valid_effort = effort_values.notna() & (effort_values > 0)
    valid_tasks = source.loc[valid_effort].copy()
    if not valid_tasks.empty:
        valid_tasks["estimated_hours"] = effort_values.loc[valid_effort].astype(float)
        if "estimated_max_hours" not in source.columns:
            maximum_values = effort_values
        else:
            maximum_values = pd.to_numeric(source["estimated_max_hours"], errors="coerce")
            maximum_values = maximum_values.fillna(effort_values)
        valid_tasks["estimated_max_hours"] = maximum_values.loc[valid_effort].astype(float)
        valid_tasks["estimated_average_hours"] = (
            (valid_tasks["estimated_hours"] + valid_tasks["estimated_max_hours"]) / 2
        ).astype(float)

    ranked, recommendation_excluded = smart_recommendation_results(
        valid_tasks, plan_date, reference_tasks=reference, daily_capacity=capacity
    )
    invalid_effort = _with_reason(source.loc[~valid_effort].copy(), INVALID_EFFORT_REASON)

    remaining = capacity
    planned_rows: list[dict[str, object]] = []
    capacity_excluded_rows: list[dict[str, object]] = []
    for _, task in ranked.iterrows():
        effort = float(task["estimated_average_hours"])
        if effort <= remaining + 1e-9:
            cumulative = capacity - remaining + effort
            row = task.to_dict()
            row["planned_order"] = len(planned_rows) + 1
            row["cumulative_hours"] = round(cumulative, 1)
            row["remaining_hours"] = round(remaining - effort, 1)
            planned_rows.append(row)
            remaining -= effort
        else:
            row = task.to_dict()
            row["exclusion_reason"] = (
                f"남은 시간 {remaining:.1f}시간보다 평균 예상 소요시간 {effort:.1f}시간이 길어 계획에서 제외"
            )
            capacity_excluded_rows.append(row)

    planned = pd.DataFrame(planned_rows) if planned_rows else _empty_planned(ranked)
    capacity_excluded = (
        pd.DataFrame(capacity_excluded_rows)
        if capacity_excluded_rows
        else recommendation_excluded.iloc[0:0].copy()
    )
    excluded = pd.concat(
        [recommendation_excluded, invalid_effort, capacity_excluded],
        ignore_index=True,
        sort=False,
    )
    minimum_total_hours = round(float(planned.get("estimated_hours", pd.Series(dtype=float)).sum()), 1)
    maximum_total_hours = round(float(planned.get("estimated_max_hours", pd.Series(dtype=float)).sum()), 1)
    average_total_hours = round(float(planned.get("estimated_average_hours", pd.Series(dtype=float)).sum()), 1)
    potential_maximum_overrun_hours = round(max(0.0, maximum_total_hours - capacity), 1)
    return {
        "plan_date": plan_date,
        "available_hours": capacity,
        "planned": planned,
        "excluded": excluded,
        "planned_count": len(planned),
        "total_hours": average_total_hours,
        "minimum_total_hours": minimum_total_hours,
        "maximum_total_hours": maximum_total_hours,
        "average_total_hours": average_total_hours,
        "potential_maximum_overrun_hours": potential_maximum_overrun_hours,
        "remaining_hours": round(remaining, 1),
    }
