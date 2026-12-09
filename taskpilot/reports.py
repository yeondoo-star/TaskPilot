"""Deterministic weekly reporting for TaskPilot local CSV data."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from taskpilot.analytics import assignee_workload, dashboard_summary, project_progress

COMPLETED_STATUS = "완료"


def _prepare(tasks: pd.DataFrame) -> pd.DataFrame:
    prepared = tasks.copy()
    if prepared.empty:
        return prepared
    prepared["due_date"] = pd.to_datetime(prepared["due_date"], errors="raise").dt.date
    if "completed_at" not in prepared.columns:
        prepared["completed_at"] = ""
    prepared["completed_at_parsed"] = pd.to_datetime(
        prepared["completed_at"].replace("", pd.NA), errors="coerce"
    )
    return prepared


def _task_lines(tasks: pd.DataFrame, date_column: str = "due_date") -> list[str]:
    if tasks.empty:
        return ["- 해당 업무 없음"]
    return [
        f"- {row.task_name} | 프로젝트: {row.project} | 담당: {row.assignee} | "
        f"{date_column}: {getattr(row, date_column).date().isoformat() if date_column == 'completed_at_parsed' else getattr(row, date_column).isoformat()}"
        for row in tasks.itertuples(index=False)
    ]


def weekly_report_data(tasks: pd.DataFrame, period_start: date) -> dict[str, object]:
    """Build factual weekly report aggregates from stored dates and statuses only."""
    period_end = period_start + timedelta(days=6)
    prepared = _prepare(tasks)
    if prepared.empty:
        completed_this_week = prepared.copy()
        completed_at_unknown = prepared.copy()
        active = prepared.copy()
        overdue = prepared.copy()
        next_week_due = prepared.copy()
    else:
        completed = prepared[prepared["status"] == COMPLETED_STATUS].copy()
        period_start_timestamp = pd.Timestamp(period_start)
        period_end_timestamp = pd.Timestamp(period_end)
        completed_this_week = completed[
            completed["completed_at_parsed"].notna()
            & (completed["completed_at_parsed"] >= period_start_timestamp)
            & (completed["completed_at_parsed"] <= period_end_timestamp)
        ].copy()
        completed_at_unknown = completed[completed["completed_at_parsed"].isna()].copy()
        active = prepared[prepared["status"] != COMPLETED_STATUS].copy()
        overdue = active[active["due_date"] < period_end].sort_values("due_date").reset_index(drop=True)
        next_week_start = period_end + timedelta(days=1)
        next_week_due = active[
            (active["due_date"] >= next_week_start)
            & (active["due_date"] <= period_end + timedelta(days=7))
        ].sort_values("due_date").reset_index(drop=True)

    return {
        "period_start": period_start,
        "period_end": period_end,
        "summary": dashboard_summary(prepared, period_end),
        "project_progress": project_progress(prepared, period_end),
        "assignee_workload": assignee_workload(prepared),
        "completed_this_week": completed_this_week,
        "completed_at_unknown": completed_at_unknown,
        "in_progress": active,
        "overdue": overdue,
        "next_week_due": next_week_due,
    }


def build_weekly_report_markdown(tasks: pd.DataFrame, period_start: date) -> str:
    """Render a factual Markdown report without synthesizing work outcomes."""
    report = weekly_report_data(tasks, period_start)
    summary = report["summary"]
    lines = [
        "# TaskPilot 주간 업무 보고서",
        "",
        f"- 보고 기간: {report['period_start'].isoformat()} ~ {report['period_end'].isoformat()}",
        f"- 전체 완료율: {summary['completion_rate']:.1f}% ({summary['completed']} / {summary['total']}건)",
        f"- 완료일 미확인: {len(report['completed_at_unknown'])}건",
        "",
        "## 프로젝트별 업무 현황",
    ]
    project_stats = report["project_progress"]
    if project_stats.empty:
        lines.append("- 해당 업무 없음")
    else:
        for row in project_stats.itertuples(index=False):
            lines.append(
                f"- {row.project}: 전체 {row.total}건, 완료 {row.completed}건, "
                f"진행률 {row.progress_rate:.1f}%, 지연 {row.overdue}건"
            )

    lines.extend(["", "## 담당자별 업무 현황"])
    workload = report["assignee_workload"]
    if workload.empty:
        lines.append("- 해당 업무 없음")
    else:
        for row in workload.itertuples(index=False):
            lines.append(
                f"- {row.assignee}: 미완료 {row.incomplete_count}건 / {row.incomplete_hours:.1f}시간, "
                f"완료 {row.completed_count}건"
            )

    sections = [
        ("해당 주 완료 업무", "completed_this_week", "completed_at_parsed"),
        ("현재 진행 중 업무", "in_progress", "due_date"),
        ("지연 업무", "overdue", "due_date"),
        ("다음 주 마감 예정 업무", "next_week_due", "due_date"),
    ]
    for heading, key, date_column in sections:
        lines.extend(["", f"## {heading}"])
        lines.extend(_task_lines(report[key], date_column))
    lines.extend(
        [
            "",
            "※ 완료 시각이 저장되지 않은 기존 완료 업무는 ‘완료일 미확인’으로만 집계하며, "
            "이번 주 완료 업무에 임의로 포함하지 않습니다.",
        ]
    )
    return "\n".join(lines) + "\n"


def weekly_summary_csv(tasks: pd.DataFrame, period_start: date) -> pd.DataFrame:
    """Return a compact CSV-ready summary for weekly report download."""
    report = weekly_report_data(tasks, period_start)
    summary = report["summary"]
    return pd.DataFrame(
        [
            {"항목": "보고 기간", "건수": f"{report['period_start'].isoformat()} ~ {report['period_end'].isoformat()}"},
            {"항목": "전체 업무", "건수": summary["total"]},
            {"항목": "완료 업무", "건수": summary["completed"]},
            {"항목": "전체 완료율(%)", "건수": summary["completion_rate"]},
            {"항목": "해당 주 완료", "건수": len(report["completed_this_week"])},
            {"항목": "완료일 미확인", "건수": len(report["completed_at_unknown"])},
            {"항목": "현재 진행 중", "건수": len(report["in_progress"])},
            {"항목": "지연 업무", "건수": len(report["overdue"])},
            {"항목": "다음 주 마감 예정", "건수": len(report["next_week_due"])},
        ]
    )
