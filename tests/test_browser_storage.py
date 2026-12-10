from __future__ import annotations

from taskpilot.browser_storage import BrowserStorage
from taskpilot.demo_persistence import STORAGE_KEY


class FakeStorage:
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

    assert storage.read() is None
    assert storage.write({"schema_version": 1}) is True
    assert fake.values[STORAGE_KEY] == {"schema_version": 1}
    assert fake.values["other.website"] == "keep"
    assert storage.clear() is True
    assert fake.erased == [STORAGE_KEY]


def test_browser_storage_reports_unavailable_without_breaking_demo():
    storage = BrowserStorage(factory=lambda: FakeStorage(fail=True))

    assert storage.available is True
    assert storage.read() is None
    assert storage.available is False
    assert storage.write({"schema_version": 1}) is False
    assert storage.clear() is False


def test_restricted_component_accepts_only_structured_taskpilot_responses():
    responses = iter(
        [
            {"ready": True, "value": {"schema_version": 1}},
            {"ready": True, "ok": True},
            {"ready": True, "ok": True},
        ]
    )
    calls: list[dict[str, object]] = []

    def component(**kwargs):
        calls.append(kwargs)
        return next(responses)

    storage = BrowserStorage(component=component)

    assert storage.read() == {"schema_version": 1}
    assert storage.read_complete is True
    assert storage.write({"schema_version": 1}) is True
    assert storage.clear() is True
    assert [call["operation"] for call in calls] == ["read", "write", "remove"]
    assert all("expression" not in call for call in calls)
