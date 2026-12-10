"""Restricted TaskPilot-only browser Local Storage Streamlit component."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit.components.v1 as components

_COMPONENT = components.declare_component(
    "taskpilot_restricted_local_storage",
    path=Path(__file__).with_name("local_storage_component"),
)


def taskpilot_local_storage(
    *, operation: str, payload: dict[str, object] | None = None, token: str | None = None, key: str
) -> Any:
    """Run fixed storage operations; arbitrary JavaScript is never accepted."""
    if operation not in {"read", "write", "remove", "grant"}:
        raise ValueError("허용되지 않은 브라우저 저장 작업입니다.")
    return _COMPONENT(operation=operation, payload=payload, token=token, key=key, default=None)
