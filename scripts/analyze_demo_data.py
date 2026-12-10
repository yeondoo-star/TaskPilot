#!/usr/bin/env python3
"""Read-only Hermes operations analysis over TaskPilot synthetic demo data."""
from __future__ import annotations
import json
import sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskpilot.demo_store import DemoSessionStore
from taskpilot.dependencies import stored_predecessor_ids


def analyze(today: date) -> dict:
    tasks = DemoSessionStore({}, today=today).load_tasks()
    statuses = tasks["status"].value_counts().sort_index().to_dict()
    overdue = tasks[(tasks["status"] != "완료") & (tasks["due_date"] < today.isoformat())]
    dependencies = [
        {"id": int(row.id), "task_name": row.task_name, "predecessor_ids": stored_predecessor_ids(row.predecessor_ids)}
        for row in tasks.itertuples(index=False) if stored_predecessor_ids(row.predecessor_ids)
    ]
    return {"analysis_date_kst": today.isoformat(), "task_count": len(tasks), "status_distribution": statuses,
            "overdue_tasks": overdue[["id", "task_name", "due_date"]].to_dict("records"), "dependencies": dependencies}

if __name__ == "__main__":
    print(json.dumps(analyze(date.today()), ensure_ascii=False, indent=2))
