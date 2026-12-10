"""Narrow, failure-safe adapter for TaskPilot's restricted Local Storage component."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from taskpilot.demo_persistence import STORAGE_KEY
from taskpilot.local_storage_component import taskpilot_local_storage

CONSENT_KEY = f"{STORAGE_KEY}.consent"


class BrowserStorage:
    """Access only fixed TaskPilot storage operations and consent generations."""

    def __init__(self, factory: Callable[[], Any] | None = None, component: Callable[..., Any] | None = None):
        self._storage: Any | None = None
        self._component = component
        self._error: str | None = None
        self._read_complete = False
        self._active_token: str | None = None
        try:
            if factory is not None:
                self._storage = factory()
            elif self._component is None:
                self._component = taskpilot_local_storage
        except Exception as error:
            self._error = str(error)

    @property
    def available(self) -> bool:
        return (self._storage is not None or self._component is not None) and self._error is None

    @property
    def read_complete(self) -> bool:
        return self._read_complete

    @property
    def active_token(self) -> str | None:
        return self._active_token

    def _call(self, operation: str, payload: dict[str, object] | None = None, token: str | None = None) -> object:
        if self._component is None:
            return None
        return self._component(operation=operation, payload=payload, token=token, key=f"taskpilot_demo_storage_{operation}")

    @staticmethod
    def _ok(response: object) -> bool | None:
        if response is None:
            return None
        return bool(isinstance(response, dict) and response.get("ready") is True and response.get("ok") is True)

    def read(self) -> object | None:
        if not self.available:
            self._read_complete = True
            return None
        try:
            if self._storage is not None:
                record = self._storage.getItem(STORAGE_KEY)
                token = self._storage.getItem(CONSENT_KEY)
                self._read_complete = True
                if not isinstance(record, dict) or record.get("token") != token:
                    return None
                self._active_token = token if isinstance(token, str) else None
                return record.get("payload") if isinstance(record.get("payload"), dict) else None
            response = self._call("read")
            if not isinstance(response, dict) or response.get("ready") is not True:
                return None
            self._read_complete = True
            record = response.get("value")
            if not isinstance(record, dict):
                return None
            token = record.get("token")
            payload = record.get("payload")
            if not isinstance(token, str) or not isinstance(payload, dict):
                return None
            self._active_token = token
            return payload
        except Exception as error:
            self._error = str(error)
            self._read_complete = True
            return None

    def grant(self, token: str) -> bool | None:
        if not self.available or not isinstance(token, str) or len(token) < 16:
            return False
        try:
            if self._storage is not None:
                self._storage.setItem(CONSENT_KEY, token, key="taskpilot_demo_storage_grant")
                return True
            return self._ok(self._call("grant", token=token))
        except Exception as error:
            self._error = str(error)
            return False

    def write(self, payload: dict[str, object], token: str) -> bool | None:
        if not self.available:
            return False
        try:
            if self._storage is not None:
                if self._storage.getItem(CONSENT_KEY) != token:
                    return False
                self._storage.setItem(STORAGE_KEY, {"token": token, "payload": payload}, key="taskpilot_demo_storage_write")
                return True
            return self._ok(self._call("write", payload, token))
        except Exception as error:
            self._error = str(error)
            return False

    def clear(self) -> bool | None:
        if not self.available:
            return False
        try:
            if self._storage is not None:
                self._storage.eraseItem(STORAGE_KEY, key="taskpilot_demo_storage_remove_data")
                self._storage.eraseItem(CONSENT_KEY, key="taskpilot_demo_storage_remove_consent")
                return True
            return self._ok(self._call("remove"))
        except Exception as error:
            self._error = str(error)
            return False
