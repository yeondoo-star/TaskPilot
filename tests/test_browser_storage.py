from __future__ import annotations

from pathlib import Path

from taskpilot.browser_storage import BrowserStorage
from taskpilot.demo_persistence import STORAGE_KEY


class FakeStorage:
    """Synchronous browser-local Storage model shared by simulated tabs."""

    def __init__(self, values=None, *, fail=False):
        self.values = dict(values or {})
        self.fail = fail
        self.erased: list[str] = []

    def getItem(self, key):
        if self.fail:
            raise RuntimeError("blocked")
        return self.values.get(key)

    def setItem(self, item_key, value, **kwargs):
        if self.fail:
            raise RuntimeError("blocked")
        self.values[item_key] = value

    def eraseItem(self, item_key, **kwargs):
        if self.fail:
            raise RuntimeError("blocked")
        self.erased.append(item_key)
        self.values.pop(item_key, None)


def test_browser_storage_reads_and_writes_only_taskpilot_key():
    fake = FakeStorage({"other.website": "keep"})
    storage = BrowserStorage(factory=lambda: fake)
    token = "new-consent-token"

    assert storage.grant(token) is True
    assert storage.read() is None
    assert storage.write({"schema_version": 1}, token) is True
    assert fake.values[STORAGE_KEY]["payload"] == {"schema_version": 1}
    assert fake.values["other.website"] == "keep"
    assert storage.clear() is True
    assert fake.erased == [STORAGE_KEY, f"{STORAGE_KEY}.consent"]


def test_revoked_token_cannot_restore_data_from_an_old_tab():
    shared_browser = FakeStorage()
    original_tab = BrowserStorage(factory=lambda: shared_browser)
    revoking_tab = BrowserStorage(factory=lambda: shared_browser)
    old_token = "consent-generation-one"

    assert original_tab.grant(old_token) is True
    assert original_tab.write({"task": "before revoke"}, old_token) is True
    assert revoking_tab.clear() is True
    assert original_tab.write({"task": "stale delayed write"}, old_token) is False
    assert original_tab.read() is None


def test_reconsent_does_not_revalidate_an_old_token():
    shared_browser = FakeStorage()
    first_tab = BrowserStorage(factory=lambda: shared_browser)
    second_tab = BrowserStorage(factory=lambda: shared_browser)

    assert first_tab.grant("generation-one-token") is True
    assert second_tab.clear() is True
    assert second_tab.grant("generation-two-token") is True
    assert first_tab.write({"task": "old"}, "generation-one-token") is False
    assert second_tab.write({"task": "current"}, "generation-two-token") is True
    assert second_tab.read() == {"task": "current"}


def test_browser_storage_reports_unavailable_without_breaking_demo():
    storage = BrowserStorage(factory=lambda: FakeStorage(fail=True))

    assert storage.available is True
    assert storage.read() is None
    assert storage.available is False
    assert storage.write({"schema_version": 1}, "token") is False
    assert storage.clear() is False


def test_component_serializes_consent_operations_with_web_locks():
    component_source = (Path(__file__).parents[1] / "taskpilot/local_storage_component/index.html").read_text()

    assert 'navigator.locks.request("taskpilot.v3.demo.persistence.lock"' in component_source
    assert "if (!navigator.locks)" in component_source


def test_restricted_component_accepts_only_structured_taskpilot_responses():
    responses = iter(
        [
            {"ready": True, "ok": True},
            {"ready": True, "value": None},
            {"ready": True, "ok": True},
            {"ready": True, "ok": True},
        ]
    )
    calls: list[dict[str, object]] = []

    def component(**kwargs):
        calls.append(kwargs)
        return next(responses)

    storage = BrowserStorage(component=component)

    assert storage.grant("current-consent-token") is True
    assert storage.read() is None
    assert storage.write({"schema_version": 1}, "current-consent-token") is True
    assert storage.clear() is True
    assert [call["operation"] for call in calls] == ["grant", "read", "write", "remove"]
    assert all("expression" not in call for call in calls)
