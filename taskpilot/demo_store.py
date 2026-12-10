"""Session and consent-aware synthetic data store for the public TaskPilot demo."""
from __future__ import annotations

from collections.abc import Callable, MutableMapping
from datetime import date, datetime, timedelta
import os
from pathlib import Path

import pandas as pd

from taskpilot.demo_persistence import PayloadResult, build_payload, evaluate_payload, kst_now
from taskpilot.nlp import kst_today

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_TASKS_PATH = ROOT / "data" / "sample_tasks.csv"
SAMPLE_PROJECTS_PATH = ROOT / "data" / "sample_projects.csv"
TASKS_KEY = "taskpilot_demo_tasks"
PROJECTS_KEY = "taskpilot_demo_projects"
CONSENT_KEY = "taskpilot_demo_storage_consent"
LAST_MUTATION_KEY = "taskpilot_demo_last_mutation_at"
EXPIRES_AT_KEY = "taskpilot_demo_expires_at"


def resolve_runtime_mode(environ: dict[str, str] | None = None) -> str:
    """Resolve mode without allowing a public deployment to select local storage."""
    values = os.environ if environ is None else environ
    public = str(values.get("TASKPILOT_PUBLIC_DEPLOYMENT", "")).strip().lower()
    if public in {"1", "true", "yes"}:
        return "demo"
    requested = str(values.get("TASKPILOT_MODE", "demo")).strip().lower()
    local_allowed = str(values.get("TASKPILOT_ALLOW_LOCAL_STORAGE", "")).strip().lower()
    if requested == "local" and local_allowed in {"1", "true", "yes"}:
        return "local"
    return "demo"


def _sample_frames(today: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    tasks = pd.read_csv(SAMPLE_TASKS_PATH, keep_default_na=False)
    offsets = pd.to_numeric(tasks.pop("due_offset_days"), errors="raise")
    tasks["due_date"] = [(today + timedelta(days=int(offset))).isoformat() for offset in offsets]
    now = f"{today.isoformat()}T09:00:00"
    for column in ("created_at", "updated_at"):
        tasks[column] = now
    tasks.loc[tasks["status"] == "완료", "completed_at"] = now
    projects = pd.read_csv(SAMPLE_PROJECTS_PATH, keep_default_na=False)
    if "estimated_max_hours" not in tasks.columns:
        tasks["estimated_max_hours"] = tasks["estimated_hours"]
    else:
        tasks["estimated_max_hours"] = pd.to_numeric(tasks["estimated_max_hours"], errors="coerce").fillna(tasks["estimated_hours"])
    return tasks, projects


class DemoSessionStore:
    """One browser session's demo data with optional, validated browser persistence."""

    def __init__(
        self,
        session_state: MutableMapping[str, object],
        *,
        today: date | None = None,
        now: Callable[[], datetime] = kst_now,
    ):
        self._state = session_state
        self._today = today or kst_today()
        self._now = now

    def _ensure_initialized(self) -> None:
        if TASKS_KEY not in self._state or PROJECTS_KEY not in self._state:
            tasks, projects = _sample_frames(self._today)
            self._state[TASKS_KEY] = tasks
            self._state[PROJECTS_KEY] = projects

    def _set_frames(self, tasks: pd.DataFrame, projects: pd.DataFrame) -> None:
        self._state[TASKS_KEY] = tasks.copy(deep=True)
        self._state[PROJECTS_KEY] = projects.copy(deep=True)

    @property
    def storage_consent(self) -> bool:
        return bool(self._state.get(CONSENT_KEY, False))

    @property
    def last_mutation_at(self) -> str | None:
        value = self._state.get(LAST_MUTATION_KEY)
        return value if isinstance(value, str) and value else None

    @property
    def expires_at(self) -> str | None:
        value = self._state.get(EXPIRES_AT_KEY)
        return value if isinstance(value, str) and value else None

    @property
    def persistence_result(self) -> PayloadResult | None:
        value = self._state.get("taskpilot_demo_persistence_result")
        return value if isinstance(value, PayloadResult) else None

    def _mark_mutated(self) -> None:
        if not self.storage_consent:
            return
        self._ensure_initialized()
        payload = build_payload(
            self._state[TASKS_KEY],  # type: ignore[arg-type]
            self._state[PROJECTS_KEY],  # type: ignore[arg-type]
            self._now(),
        )
        self._state[LAST_MUTATION_KEY] = payload["last_mutation_at"]
        self._state[EXPIRES_AT_KEY] = payload["expires_at"]

    def grant_storage_consent(self) -> None:
        self._ensure_initialized()
        self._state[CONSENT_KEY] = True
        self._mark_mutated()

    def revoke_storage_consent(self) -> None:
        self._state[CONSENT_KEY] = False
        self._state.pop(LAST_MUTATION_KEY, None)
        self._state.pop(EXPIRES_AT_KEY, None)

    def browser_payload(self, *, force: bool = False) -> dict[str, object] | None:
        """Return TaskPilot-only browser data without extending its TTL on reads."""
        if not self.storage_consent and not force:
            return None
        self._ensure_initialized()
        changed_at = self._now()
        stored = self._state.get(LAST_MUTATION_KEY)
        if isinstance(stored, str):
            try:
                changed_at = datetime.fromisoformat(stored)
            except ValueError:
                pass
        return build_payload(
            self._state[TASKS_KEY],  # type: ignore[arg-type]
            self._state[PROJECTS_KEY],  # type: ignore[arg-type]
            changed_at,
        )

    def hydrate_browser_payload(self, payload: object) -> str:
        """Restore trusted schema data or reset expired/corrupt browser content safely."""
        result = evaluate_payload(payload, self._now())
        self._state["taskpilot_demo_persistence_result"] = result
        if result.status == "valid":
            assert result.tasks is not None and result.projects is not None
            self._set_frames(result.tasks, result.projects)
            self._state[CONSENT_KEY] = True
            self._state[LAST_MUTATION_KEY] = result.last_mutation_at.isoformat() if result.last_mutation_at else ""
            self._state[EXPIRES_AT_KEY] = result.expires_at.isoformat() if result.expires_at else ""
        else:
            if result.status == "expired":
                self._state[CONSENT_KEY] = True
                self.reset(mark_mutation=True)
            else:
                self.reset(mark_mutation=False)
                self.revoke_storage_consent()
        return result.status

    def load_tasks(self) -> pd.DataFrame:
        self._ensure_initialized()
        return self._state[TASKS_KEY].copy(deep=True)  # type: ignore[union-attr]

    def load_projects(self) -> pd.DataFrame:
        self._ensure_initialized()
        return self._state[PROJECTS_KEY].copy(deep=True)  # type: ignore[union-attr]

    def _save_tasks(self, tasks: pd.DataFrame) -> None:
        self._state[TASKS_KEY] = tasks.copy(deep=True)
        self._mark_mutated()

    def _save_projects(self, projects: pd.DataFrame) -> None:
        self._state[PROJECTS_KEY] = projects.copy(deep=True)
        self._mark_mutated()

    def project_names(self, tasks: pd.DataFrame) -> list[str]:
        projects = self.load_projects().get("project", pd.Series(dtype="object")).tolist()
        used = tasks.get("project", pd.Series(dtype="object")).tolist()
        return sorted(set(str(item) for item in projects + used if str(item).strip()))

    def create_project(self, project: str) -> None:
        name = str(project or "").strip()
        if not name:
            raise ValueError("프로젝트명은 비워둘 수 없습니다.")
        projects = self.load_projects()
        if name not in projects["project"].tolist():
            row = {"project": name, "created_at": self._now().replace(tzinfo=None).isoformat(timespec="seconds")}
            self._save_projects(pd.concat([projects, pd.DataFrame([row])], ignore_index=True))

    def add_task(self, task_name: str, due_date: date, importance: int | None = None, estimated_hours: float | None = None, estimated_max_hours: float | None = None, **kwargs: object) -> dict:
        from taskpilot.storage import _automatic_impact_values, _importance_values, _text_or_default, _validate_status, _validate_task_fields
        from taskpilot.dependencies import serialize_predecessor_ids, validate_predecessors
        tasks = self.load_tasks()
        name, due_text, provided, hours, max_hours = _validate_task_fields(task_name, due_date, importance, estimated_hours, estimated_max_hours)
        project = _text_or_default(kwargs.get("project"), "미분류")
        assignee = _text_or_default(kwargs.get("assignee"), "미지정")
        duplicate = ((tasks["task_name"].astype(str) == name) & (tasks["due_date"].astype(str) == due_text) & (tasks["project"].astype(str) == project) & (tasks["assignee"].astype(str) == assignee))
        if duplicate.any():
            raise ValueError("동일한 업무명·마감일·프로젝트·담당자 조합이 이미 등록되어 있습니다.")
        description = _text_or_default(kwargs.get("description"), "")
        score, auto, method, reason, source = _importance_values(name, description, provided, kwargs.get("importance_override"))
        status = _validate_status(kwargs.get("status"))
        next_id = int(tasks["id"].max()) + 1 if not tasks.empty else 1
        predecessors = validate_predecessors(tasks, next_id, kwargs.get("predecessor_ids"))
        impact, impact_source = _automatic_impact_values(name, description)
        now = self._now().replace(tzinfo=None).isoformat(timespec="seconds")
        row = {"id": next_id, "task_name": name, "due_date": due_text, "importance": score, "estimated_hours": hours, "estimated_max_hours": max_hours, "completed": status == "완료", "project": project, "assignee": assignee, "status": status, "description": description, "created_at": now, "updated_at": now, "completed_at": now if status == "완료" else "", "auto_importance": auto, "importance_method": method, "importance_reason": reason, "importance_source": source, "impact_level": impact, "impact_source": impact_source, "predecessor_ids": serialize_predecessor_ids(predecessors)}
        self._save_tasks(pd.concat([tasks, pd.DataFrame([row])], ignore_index=True))
        return row

    def update_task(self, task_id: int, task_name: str, due_date: date, importance: int | None, estimated_hours: float, estimated_max_hours: float | None = None, **kwargs: object) -> None:
        tasks = self.load_tasks()
        match = tasks["id"].astype(int) == int(task_id)
        if not match.any():
            raise ValueError("해당 업무를 찾을 수 없습니다.")
        from taskpilot.storage import _automatic_impact_values, _importance_values, _text_or_default, _validate_status, _validate_task_fields
        from taskpilot.dependencies import serialize_predecessor_ids, validate_predecessors
        name, due_text, provided, hours, max_hours = _validate_task_fields(task_name, due_date, importance, estimated_hours, estimated_max_hours)
        description = _text_or_default(kwargs.get("description"), "")
        score, auto, method, reason, source = _importance_values(name, description, provided, kwargs.get("importance_override"))
        status = _validate_status(kwargs.get("status", tasks.loc[match, "status"].iloc[0]))
        predecessors = validate_predecessors(tasks, task_id, kwargs.get("predecessor_ids", tasks.loc[match, "predecessor_ids"].iloc[0]))
        impact, impact_source = _automatic_impact_values(name, description)
        values = {"task_name": name, "due_date": due_text, "importance": score, "estimated_hours": hours, "estimated_max_hours": max_hours, "project": _text_or_default(kwargs.get("project"), "미분류"), "assignee": _text_or_default(kwargs.get("assignee"), "미지정"), "status": status, "completed": status == "완료", "description": description, "auto_importance": str(auto), "importance_method": method, "importance_reason": reason, "importance_source": source, "impact_level": impact, "impact_source": impact_source, "predecessor_ids": serialize_predecessor_ids(predecessors), "updated_at": self._now().replace(tzinfo=None).isoformat(timespec="seconds")}
        for key, value in values.items():
            tasks.loc[match, key] = value
        self._save_tasks(tasks)

    def delete_task(self, task_id: int) -> None:
        from taskpilot.dependencies import dependent_task_names
        tasks = self.load_tasks()
        if dependent_task_names(tasks, task_id):
            raise ValueError("다른 업무가 이 업무를 선행 업무로 참조하고 있어 삭제할 수 없습니다.")
        self._save_tasks(tasks[tasks["id"].astype(int) != int(task_id)].reset_index(drop=True))

    def reset(self, *, mark_mutation: bool = True) -> None:
        tasks, projects = _sample_frames(self._today)
        self._set_frames(tasks, projects)
        if mark_mutation:
            self._mark_mutated()
