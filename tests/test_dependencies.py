from __future__ import annotations

from datetime import date
import json

import pandas as pd
import pytest

from taskpilot.storage import add_task, delete_task, load_tasks, update_task


def test_legacy_csv_migrates_impact_and_dependency_fields_without_changing_legacy_values(tmp_path):
    csv_path = tmp_path / "legacy_tasks.csv"
    pd.DataFrame(
        [
            {
                "id": 7,
                "task_name": "기존 업무",
                "due_date": "2026-12-15",
                "importance": 4,
                "estimated_hours": 2.5,
                "completed": False,
            }
        ]
    ).to_csv(csv_path, index=False)

    migrated = load_tasks(csv_path)
    saved = pd.read_csv(csv_path, keep_default_na=False)

    assert migrated.loc[0, "id"] == 7
    assert migrated.loc[0, "task_name"] == "기존 업무"
    assert migrated.loc[0, "importance"] == 4
    assert migrated.loc[0, "impact_level"] == "미확인"
    assert migrated.loc[0, "impact_source"] == "기존 값"
    assert migrated.loc[0, "predecessor_ids"] == "[]"
    assert {"impact_level", "impact_source", "predecessor_ids"}.issubset(saved.columns)


def test_new_task_persists_auto_impact_and_valid_predecessor_ids(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    predecessor = add_task(
        csv_path,
        "개발 기반 작업",
        date(2026, 12, 15),
        estimated_hours=2,
        description="내부 개발 작업입니다.",
    )
    dependent = add_task(
        csv_path,
        "고객 서비스 배포",
        date(2026, 12, 16),
        estimated_hours=1,
        description="고객 서비스에 배포합니다.",
        predecessor_ids=[predecessor["id"]],
    )

    stored = load_tasks(csv_path).set_index("id")

    assert predecessor["impact_level"] == "팀"
    assert predecessor["impact_source"] == "자동 추정"
    assert dependent["impact_level"] == "고객/서비스"
    assert json.loads(stored.loc[dependent["id"], "predecessor_ids"]) == [predecessor["id"]]


def test_predecessor_cycle_is_rejected_when_editing_existing_task(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    first = add_task(csv_path, "첫 업무", date(2026, 12, 15), estimated_hours=1)
    second = add_task(
        csv_path,
        "둘째 업무",
        date(2026, 12, 16),
        estimated_hours=1,
        predecessor_ids=[first["id"]],
    )

    with pytest.raises(ValueError, match="순환"):
        update_task(
            csv_path,
            first["id"],
            "첫 업무",
            date(2026, 12, 15),
            None,
            1,
            predecessor_ids=[second["id"]],
        )


def test_deleting_referenced_predecessor_is_blocked_without_breaking_relation(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    predecessor = add_task(csv_path, "선행 업무", date(2026, 12, 15), estimated_hours=1)
    dependent = add_task(
        csv_path,
        "후속 업무",
        date(2026, 12, 16),
        estimated_hours=1,
        predecessor_ids=[predecessor["id"]],
    )

    with pytest.raises(ValueError, match="후속 업무"):
        delete_task(csv_path, predecessor["id"])

    stored = load_tasks(csv_path).set_index("id")
    assert predecessor["id"] in stored.index
    assert json.loads(stored.loc[dependent["id"], "predecessor_ids"]) == [predecessor["id"]]
