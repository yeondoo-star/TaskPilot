from __future__ import annotations

from datetime import date

from taskpilot.demo_store import DemoSessionStore, resolve_runtime_mode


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
