from datetime import date

import pytest

from taskpilot.nlp import parse_natural_task
from taskpilot.storage import add_task, load_tasks


def test_confirmed_natural_result_saves_user_edited_fields_and_uses_automatic_assessment(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    extracted = parse_natural_task("내일까지 고객사 납품 산출물 검수 2시간", reference_date=date(2026, 12, 10))

    created = add_task(
        csv_path,
        extracted["task_name"],
        date(2026, 12, 15),  # User corrected the date before confirmation.
        estimated_hours=3.0,  # User corrected the estimate before confirmation.
        project="자연어 검증",
        description="사용자가 보완한 검수 범위",
    )
    reloaded = load_tasks(csv_path).iloc[0]

    assert created["due_date"] == "2026-12-15"
    assert created["estimated_hours"] == 3.0
    assert created["importance"] == 4
    assert created["impact_level"] == "고객/서비스"
    assert reloaded["task_name"] == "고객사 납품 산출물 검수"


def test_duplicate_task_save_is_rejected_without_creating_second_row(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    add_task(
        csv_path,
        "중복 방지 업무",
        date(2026, 12, 15),
        estimated_hours=2,
        project="자연어 검증",
        assignee="연준",
    )

    with pytest.raises(ValueError, match="동일한 업무"):
        add_task(
            csv_path,
            "중복 방지 업무",
            date(2026, 12, 15),
            estimated_hours=2,
            project="자연어 검증",
            assignee="연준",
        )

    assert len(load_tasks(csv_path)) == 1


def test_manual_task_with_different_project_remains_savable(tmp_path):
    csv_path = tmp_path / "tasks.csv"
    add_task(csv_path, "같은 이름 업무", date(2026, 12, 15), estimated_hours=1, project="A")
    add_task(csv_path, "같은 이름 업무", date(2026, 12, 15), estimated_hours=1, project="B")

    assert len(load_tasks(csv_path)) == 2
