"""Narrow, failure-safe adapter for TaskPilot's browser localStorage component."""
from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from taskpilot.demo_persistence import STORAGE_KEY


class BrowserStorage:
    """Access only TaskPilot's namespaced browser key; never clear site-wide storage."""

    def __init__(self, factory: Callable[[], Any] | None = None):
        self._storage: Any | None = None
        self._evaluate: Callable[..., Any] | None = None
        self._error: str | None = None
        self._read_complete = False
        try:
            if factory is None:
                # This component executes localStorage calls in its persistent component
                # context and was released for current Streamlit compatibility in 2026.
                from streamlit_js_eval import streamlit_js_eval
                self._evaluate = streamlit_js_eval
            else:
                self._storage = factory()
        except Exception as error:  # browser privacy mode/component failures must keep demo usable
            self._error = str(error)

    @property
    def available(self) -> bool:
        return (self._storage is not None or self._evaluate is not None) and self._error is None

    @property
    def read_complete(self) -> bool:
        return self._read_complete

    @property
    def error_message(self) -> str | None:
        return self._error

    def _run(self, expression: str, component_key: str) -> Any:
        if self._evaluate is None:
            return None
        return self._evaluate(js_expressions=expression, key=component_key)

    def read(self) -> object | None:
        if not self.available:
            self._read_complete = True
            return None
        try:
            if self._storage is not None:
                self._read_complete = True
                return self._storage.getItem(STORAGE_KEY)
            raw = self._run(
                f"JSON.stringify({{ready:true,value:localStorage.getItem({json.dumps(STORAGE_KEY)})}})",
                "taskpilot_demo_storage_read",
            )
            if not isinstance(raw, str):
                return None
            envelope = json.loads(raw)
            if not isinstance(envelope, dict) or envelope.get("ready") is not True:
                return None
            self._read_complete = True
            value = envelope.get("value")
            return json.loads(value) if isinstance(value, str) else None
        except Exception as error:
            self._error = str(error)
            self._read_complete = True
            return None

    def write(self, payload: dict[str, object]) -> bool | None:
        """Return True when confirmed, None while the browser component is pending."""
        if not self.available:
            return False
        try:
            if self._storage is not None:
                self._storage.setItem(STORAGE_KEY, payload, key="taskpilot_demo_storage_write")
                return True
            result = self._run(
                f"localStorage.setItem({json.dumps(STORAGE_KEY)}, {json.dumps(json.dumps(payload, ensure_ascii=False))}); 'ok'",
                "taskpilot_demo_storage_write",
            )
            return True if result == "ok" else None
        except Exception as error:
            self._error = str(error)
            return False

    def clear(self) -> bool:
        if not self.available:
            return False
        try:
            if self._storage is not None:
                self._storage.eraseItem(STORAGE_KEY, key="taskpilot_demo_storage_erase")
            else:
                self._run(f"localStorage.removeItem({json.dumps(STORAGE_KEY)}); 'ok'", "taskpilot_demo_storage_erase")
            return True
        except Exception as error:
            self._error = str(error)
            return False
