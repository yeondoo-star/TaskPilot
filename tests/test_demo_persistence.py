from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from taskpilot.demo_persistence import (
    KST,
    STORAGE_KEY,
    build_payload,
    evaluate_payload,
    frame_records,
    parse_payload,
)


def _frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    tasks = pd.DataFrame(
        [
            {
                "id": 1,
                "task_name": "합성 업무",
                "due_date": "2026-12-12",
                "importance": 3,
                "estimated_hours": 1.0,
                "completed": False,
                "project": "합성 프로젝트",
                "assignee": "가상 담당자",
                "status": "대기",
                "description": "합성 설명",
                "created_at": "2026-12-10T09:00:00",
                "updated_at": "2026-12-10T09:00:00",
                "completed_at": "",
                "auto_importance": "3",
                "importance_method": "규칙 기반",
                "importance_reason": "합성 근거",
                "importance_source": "자동 평가",
                "impact_level": "개인",
                "impact_source": "자동 추정",
                "predecessor_ids": "[]",
            }
        ]
    )
    projects = pd.DataFrame([{"project": "합성 프로젝트", "created_at": "2026-12-10T09:00:00"}])
    return tasks, projects


def test_build_payload_keeps_only_taskpilot_schema_and_kst_ttl():
    tasks, projects = _frames()
    changed_at = datetime(2026, 12, 10, 14, 30, tzinfo=KST)

    payload = build_payload(tasks, projects, changed_at)

    assert STORAGE_KEY.startswith("taskpilot.v3.")
    assert payload["schema_version"] == 1
    assert payload["last_mutation_at"] == "2026-12-10T14:30:00+09:00"
    assert payload["expires_at"] == "2026-12-17T14:30:00+09:00"
    assert payload["tasks"] == frame_records(tasks)
    assert "other_site_key" not in payload


def test_valid_payload_restores_frames_without_using_server_csv():
    tasks, projects = _frames()
    payload = build_payload(tasks, projects, datetime(2026, 12, 10, 9, tzinfo=KST))

    result = evaluate_payload(payload, datetime(2026, 12, 16, 23, tzinfo=KST))

    assert result.status == "valid"
    assert result.tasks is not None and result.projects is not None
    assert result.tasks.to_dict("records") == [{**tasks.to_dict("records")[0], "estimated_max_hours": 1.0}]
    assert result.projects.to_dict("records") == projects.to_dict("records")


def test_expired_payload_is_not_restored_after_seven_days():
    tasks, projects = _frames()
    payload = build_payload(tasks, projects, datetime(2026, 12, 10, 9, tzinfo=KST))

    result = evaluate_payload(payload, datetime(2026, 12, 17, 9, 0, 1, tzinfo=KST))

    assert result.status == "expired"
    assert result.tasks is None


def test_invalid_or_schema_mismatched_payload_is_rejected_safely():
    assert evaluate_payload({"schema_version": 99}, datetime(2026, 12, 10, tzinfo=KST)).status == "invalid"
    assert evaluate_payload({"schema_version": 1, "tasks": "wrong"}, datetime(2026, 12, 10, tzinfo=KST)).status == "invalid"
    assert parse_payload("not a mapping") is None


def test_reading_payload_does_not_extend_expiry_but_new_payload_after_mutation_does():
    tasks, projects = _frames()
    original = build_payload(tasks, projects, datetime(2026, 12, 10, 9, tzinfo=KST))
    evaluate_payload(original, datetime(2026, 12, 12, 12, tzinfo=KST))
    changed = build_payload(tasks, projects, datetime(2026, 12, 12, 12, tzinfo=KST))

    assert original["expires_at"] == "2026-12-17T09:00:00+09:00"
    assert changed["expires_at"] == "2026-12-19T12:00:00+09:00"
