from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from taskpilot.demo_store import DemoSessionStore, resolve_runtime_mode

KST = ZoneInfo("Asia/Seoul")


def test_new_demo_session_uses_kst_relative_synthetic_sample_data():
    state: dict[str, object] = {}

    store = DemoSessionStore(state, today=date(2026, 12, 10))
    tasks = store.load_tasks()

    assert not tasks.empty
    assert date.fromisoformat(tasks.loc[tasks["task_name"] == "데모 서비스 점검", "due_date"].iloc[0]) == date(2026, 12, 9)
    assert date.fromisoformat(tasks.loc[tasks["task_name"] == "데모 고객 피드백 정리", "due_date"].iloc[0]) == date(2026, 12, 11)
    assert {"완료", "진행 중", "검토 중", "대기"}.issubset(set(tasks["status"]))


def test_public_deployment_forces_demo_for_missing_or_invalid_mode_setting():
    assert resolve_runtime_mode({"TASKPILOT_PUBLIC_DEPLOYMENT": "1"}) == "demo"
    assert resolve_runtime_mode({"TASKPILOT_PUBLIC_DEPLOYMENT": "true", "TASKPILOT_MODE": "local"}) == "demo"
    assert resolve_runtime_mode({"TASKPILOT_PUBLIC_DEPLOYMENT": "true", "TASKPILOT_MODE": "unknown"}) == "demo"
    assert resolve_runtime_mode({}) == "demo"
    assert resolve_runtime_mode({"TASKPILOT_MODE": "local"}) == "demo"
    assert resolve_runtime_mode({"TASKPILOT_MODE": "local", "TASKPILOT_ALLOW_LOCAL_STORAGE": "true"}) == "local"


def test_two_demo_sessions_are_isolated_and_reset_affects_only_current_session():
    state_a: dict[str, object] = {}; state_b: dict[str, object] = {}
    a = DemoSessionStore(state_a, today=date(2026, 12, 10)); b = DemoSessionStore(state_b, today=date(2026, 12, 10))
    baseline_b = len(b.load_tasks())
    created = a.add_task("세션 A 추가 업무", date(2026, 12, 12), estimated_hours=1, project="서비스 운영", assignee="가상 담당자 민준")
    assert len(a.load_tasks()) == baseline_b + 1
    assert len(b.load_tasks()) == baseline_b
    a.delete_task(created["id"])
    a.reset()
    assert len(a.load_tasks()) == baseline_b
    assert len(b.load_tasks()) == baseline_b


def test_consent_controls_browser_payload_and_task_mutation_refreshes_its_ttl():
    state: dict[str, object] = {}
    store = DemoSessionStore(
        state,
        today=date(2026, 12, 10),
        now=lambda: datetime(2026, 12, 10, 9, tzinfo=KST),
    )

    assert store.browser_payload() is None
    store.grant_storage_consent()
    payload = store.browser_payload()
    assert payload is not None
    assert payload["last_mutation_at"] == "2026-12-10T09:00:00+09:00"

    store._now = lambda: datetime(2026, 12, 11, 10, tzinfo=KST)  # test clock injection
    store.add_task("저장 대상 업무", date(2026, 12, 12), estimated_hours=1)
    changed = store.browser_payload()
    assert changed is not None
    assert changed["last_mutation_at"] == "2026-12-11T10:00:00+09:00"


def test_demo_task_update_preserves_numeric_auto_importance_and_duration_range():
    store = DemoSessionStore({}, today=date(2026, 12, 10))
    created = store.add_task(
        "범위 수정 업무", date(2026, 12, 12), estimated_hours=3, estimated_max_hours=6
    )

    store.update_task(
        created["id"], "범위 수정 업무", date(2026, 12, 12), None,
        estimated_hours=4, estimated_max_hours=8,
    )

    updated = store.load_tasks().loc[lambda frame: frame["id"] == created["id"]].iloc[0]
    assert updated["estimated_hours"] == 4.0
    assert updated["estimated_max_hours"] == 8.0
    assert int(updated["auto_importance"]) == 2


def test_browser_payload_hydrates_only_after_consent_and_expired_data_resets():
    source_state: dict[str, object] = {}
    source = DemoSessionStore(source_state, today=date(2026, 12, 10), now=lambda: datetime(2026, 12, 10, 9, tzinfo=KST))
    source.grant_storage_consent()
    source.add_task("복원 업무", date(2026, 12, 12), estimated_hours=1)
    payload = source.browser_payload()

    restored_state: dict[str, object] = {}
    restored = DemoSessionStore(restored_state, today=date(2026, 12, 20), now=lambda: datetime(2026, 12, 12, 9, tzinfo=KST))
    assert restored.hydrate_browser_payload(payload) == "valid"
    assert "복원 업무" in restored.load_tasks()["task_name"].tolist()

    expired_state: dict[str, object] = {}
    expired = DemoSessionStore(expired_state, today=date(2026, 12, 20), now=lambda: datetime(2026, 12, 18, 10, tzinfo=KST))
    assert expired.hydrate_browser_payload(payload) == "expired"
    assert "복원 업무" not in expired.load_tasks()["task_name"].tolist()


def test_revoking_consent_removes_only_taskpilot_persistence_state():
    state: dict[str, object] = {"unrelated_session_value": "keep"}
    store = DemoSessionStore(state, today=date(2026, 12, 10), now=lambda: datetime(2026, 12, 10, 9, tzinfo=KST))
    store.grant_storage_consent()

    store.revoke_storage_consent()

    assert store.storage_consent is False
    assert store.browser_payload() is None
    assert state["unrelated_session_value"] == "keep"
