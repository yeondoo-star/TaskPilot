#!/usr/bin/env python3
"""Read-only Hermes verifier for TaskPilot priority and daily-plan outputs."""
from __future__ import annotations
import json
import sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskpilot.core import smart_rank_tasks, smart_excluded_tasks
from taskpilot.demo_store import DemoSessionStore
from taskpilot.planning import generate_daily_plan


def verify(today: date, hours: float = 4.0) -> dict:
    tasks = DemoSessionStore({}, today=today).load_tasks()
    ranked = smart_rank_tasks(tasks, today=today, reference_tasks=tasks)
    excluded = smart_excluded_tasks(tasks, today=today, reference_tasks=tasks)
    plan = generate_daily_plan(tasks, hours, today=today, reference_tasks=tasks)
    scores = ranked["smart_score"].tolist()
    return {"verification_date_kst": today.isoformat(), "available_hours": hours,
            "score_descending": scores == sorted(scores, reverse=True),
            "ranked_task_ids": ranked["id"].astype(int).tolist(),
            "excluded": excluded[["id", "exclusion_reason"]].to_dict("records"),
            "plan_task_ids": plan["planned"]["id"].astype(int).tolist(),
            "plan_total_hours": plan["total_hours"], "plan_remaining_hours": plan["remaining_hours"],
            "within_capacity": plan["total_hours"] <= hours,
            "blocked_task_excluded": 6 in excluded["id"].astype(int).tolist(),
            "completed_task_excluded": 3 in excluded["id"].astype(int).tolist()}

if __name__ == "__main__":
    print(json.dumps(verify(date.today()), ensure_ascii=False, indent=2))
