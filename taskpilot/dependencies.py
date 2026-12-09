"""Dependency parsing and graph validation for TaskPilot tasks."""
from __future__ import annotations

import json
from collections.abc import Iterable

import pandas as pd

PREDECESSOR_COLUMN = "predecessor_ids"


def normalize_predecessor_ids(value: object) -> list[int]:
    """Return a stable, unique list of positive task IDs from API input."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            raw_values = json.loads(text)
        except json.JSONDecodeError as error:
            raise ValueError("선행 업무 ID는 JSON 배열 형식이어야 합니다.") from error
    elif isinstance(value, Iterable) and not isinstance(value, (bytes, bytearray, dict)):
        raw_values = list(value)
    else:
        raise ValueError("선행 업무 ID는 목록으로 입력해야 합니다.")

    if not isinstance(raw_values, list):
        raise ValueError("선행 업무 ID는 JSON 배열 형식이어야 합니다.")

    normalized: list[int] = []
    for raw_id in raw_values:
        if isinstance(raw_id, bool):
            raise ValueError("선행 업무 ID는 양의 정수여야 합니다.")
        try:
            task_id = int(raw_id)
        except (TypeError, ValueError) as error:
            raise ValueError("선행 업무 ID는 양의 정수여야 합니다.") from error
        if str(task_id) != str(raw_id).strip() if isinstance(raw_id, str) else task_id != raw_id:
            raise ValueError("선행 업무 ID는 양의 정수여야 합니다.")
        if task_id <= 0:
            raise ValueError("선행 업무 ID는 양의 정수여야 합니다.")
        if task_id not in normalized:
            normalized.append(task_id)
    return normalized


def serialize_predecessor_ids(predecessor_ids: object) -> str:
    """Store predecessor IDs as a compact JSON array suitable for CSV."""
    return json.dumps(normalize_predecessor_ids(predecessor_ids), ensure_ascii=False)


def stored_predecessor_ids(value: object) -> list[int]:
    """Read older or malformed persisted values safely during CSV migration."""
    try:
        return normalize_predecessor_ids(value)
    except ValueError:
        return []


def dependent_task_names(tasks: pd.DataFrame, predecessor_id: int) -> list[str]:
    """Return task names that declare the given task as a direct predecessor."""
    if tasks.empty or PREDECESSOR_COLUMN not in tasks.columns:
        return []
    names: list[str] = []
    for row in tasks.itertuples(index=False):
        if int(predecessor_id) in stored_predecessor_ids(getattr(row, PREDECESSOR_COLUMN)):
            names.append(str(getattr(row, "task_name")))
    return names


def validate_predecessors(
    tasks: pd.DataFrame, task_id: int, predecessor_ids: object
) -> list[int]:
    """Reject unknown, self-referencing, or cyclic predecessor relations."""
    normalized = normalize_predecessor_ids(predecessor_ids)
    candidate_id = int(task_id)
    existing_ids = set(tasks.get("id", pd.Series(dtype="int64")).astype(int).tolist())
    unknown = sorted(set(normalized) - existing_ids)
    if unknown:
        raise ValueError(f"존재하지 않는 선행 업무 ID입니다: {', '.join(map(str, unknown))}")
    if candidate_id in normalized:
        raise ValueError("업무는 자기 자신을 선행 업무로 지정할 수 없습니다.")

    graph: dict[int, list[int]] = {}
    for row in tasks.itertuples(index=False):
        row_id = int(getattr(row, "id"))
        graph[row_id] = stored_predecessor_ids(getattr(row, PREDECESSOR_COLUMN, "[]"))
    graph[candidate_id] = normalized

    visiting: set[int] = set()
    visited: set[int] = set()

    def visit(node: int) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        has_cycle = any(visit(parent) for parent in graph.get(node, []))
        visiting.remove(node)
        visited.add(node)
        return has_cycle

    if any(visit(node) for node in graph):
        raise ValueError("선행 업무 관계에 순환 참조가 있어 저장할 수 없습니다.")
    return normalized
