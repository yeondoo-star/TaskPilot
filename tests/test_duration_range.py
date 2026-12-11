from datetime import date

import pandas as pd
import pytest

from taskpilot.storage import add_task, load_tasks


def test_legacy_csv_defaults_maximum_duration_to_existing_minimum(tmp_path):
    path = tmp_path / "legacy.csv"
    pd.DataFrame([{"id": 1, "task_name": "기존 업무", "due_date": "2026-12-12", "importance": 3, "estimated_hours": 2, "completed": False}]).to_csv(path, index=False)

    loaded = load_tasks(path)

    assert loaded.loc[0, "estimated_hours"] == 2
    assert loaded.loc[0, "estimated_max_hours"] == 2


def test_new_task_stores_valid_duration_range(tmp_path):
    created = add_task(tmp_path / "tasks.csv", "범위 업무", date(2026, 12, 12), estimated_hours=3, estimated_max_hours=6)

    assert created["estimated_hours"] == 3
    assert created["estimated_max_hours"] == 6


@pytest.mark.parametrize("minimum,maximum", [(0, 1), (2, 1), (1, 0)])
def test_invalid_duration_range_is_rejected(tmp_path, minimum, maximum):
    with pytest.raises(ValueError, match="예상 소요"):
        add_task(tmp_path / "tasks.csv", "잘못된 업무", date(2026, 12, 12), estimated_hours=minimum, estimated_max_hours=maximum)
