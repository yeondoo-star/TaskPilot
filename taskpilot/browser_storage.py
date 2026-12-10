"""Narrow, failure-safe adapter for TaskPilot's restricted Local Storage component."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from taskpilot.local_storage_component import taskpilot_local_storage


class BrowserStorage:
    """Access only the fixed TaskPilot component contract: read, write, remove."""

    def __init__(self, factory: Callable[[], Any] | None = None, component: Callable[..., Any] | None = None):
        self._storage: Any | None = None
        self._component = component
        self._error: str | None = None
        self._read_complete = False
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
    def error_message(self) -> str | None:
        return self._error

    def _call(self, operation: str, payload: dict[str, object] | None = None) -> object:
        if self._component is None:
            return None
        return self._component(operation=operation, payload=payload, key=f"taskpilot_demo_storage_{operation}")

    def read(self) -> object | None:
        if not self.available:
            self._read_complete = True
            return None
        try:
            if self._storage is not None:
                self._read_complete = True
                return self._storage.getItem("taskpilot.v3.demo.persistence")
            response = self._call("read")
            if not isinstance(response, dict) or response.get("ready") is not True:
                return None
            self._read_complete = True
            return response.get("value")
        except Exception as error:
            self._error = str(error)
            self._read_complete = True
            return None

    def write(self, payload: dict[str, object]) -> bool | None:
        if not self.available:
            return False
        try:
            if self._storage is not None:
                self._storage.setItem("taskpilot.v3.demo.persistence", payload, key="taskpilot_demo_storage_write")
                return True
            response = self._call("write", payload)
            if response is None:
                return None
            return bool(isinstance(response, dict) and response.get("ready") is True and response.get("ok") is True)
        except Exception as error:
            self._error = str(error)
            return False

    def clear(self) -> bool | None:
        if not self.available:
            return False
        try:
            if self._storage is not None:
                self._storage.eraseItem("taskpilot.v3.demo.persistence", key="taskpilot_demo_storage_remove")
                return True
            response = self._call("remove")
            if response is None:
                return None
            return bool(isinstance(response, dict) and response.get("ready") is True and response.get("ok") is True)
        except Exception as error:
            self._error = str(error)
            return False
