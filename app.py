from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from taskpilot.analytics import (
    assignee_workload,
    dashboard_summary,
    deadline_buckets,
    project_progress,
)
from taskpilot.core import (
    explain_smart_recommendation,
    smart_excluded_tasks,
    smart_rank_tasks,
)
from taskpilot.importance import evaluate_importance
from taskpilot.demo_store import DemoSessionStore, resolve_runtime_mode
from taskpilot.nlp import kst_today as nlp_kst_today
from taskpilot.nlp import parse_natural_task
from taskpilot.planning import generate_daily_plan, kst_today
from taskpilot.reports import (
    build_weekly_report_markdown,
    weekly_report_data,
    weekly_summary_csv,
)
from taskpilot.storage import (
    ACTIVE_STATUS,
    COMPLETED_STATUS,
    DEFAULT_ASSIGNEE,
    DEFAULT_PROJECT,
    VALID_STATUSES,
    add_task,
    create_project,
    delete_task,
    filter_tasks,
    list_assignees,
    list_project_names,
    load_projects,
    load_tasks,
    update_task,
)

DATA_PATH = Path(__file__).parent / "data" / "tasks.csv"
PROJECTS_PATH = Path(__file__).parent / "data" / "projects.csv"
STATUS_OPTIONS = ["대기", ACTIVE_STATUS, "검토 중", COMPLETED_STATUS]
RUNTIME_MODE = resolve_runtime_mode()
DEMO_MODE = RUNTIME_MODE == "demo"

if DEMO_MODE:
    _demo_store = DemoSessionStore(st.session_state)
    def load_tasks(_path): return _demo_store.load_tasks()
    def load_projects(_path): return _demo_store.load_projects()
    def list_project_names(_path, tasks): return _demo_store.project_names(tasks)
    def create_project(_path, project): return _demo_store.create_project(project)
    def add_task(_path, *args, **kwargs): return _demo_store.add_task(*args, **kwargs)
    def update_task(_path, *args, **kwargs): return _demo_store.update_task(*args, **kwargs)
    def delete_task(_path, task_id): return _demo_store.delete_task(task_id)


def parse_predecessor_text(value: str) -> list[int]:
    """Convert the optional comma-separated UI value into dependency IDs."""
    text = value.strip()
    if not text:
        return []
    try:
        return [int(item.strip()) for item in text.split(",") if item.strip()]
    except ValueError as error:
        raise ValueError("선행 업무 ID는 쉼표로 구분한 양의 정수로 입력하세요.") from error

st.set_page_config(page_title="TaskPilot v2.1", page_icon="✅", layout="wide")
st.title("TaskPilot v2.1")
st.caption("프로젝트·담당자·상태·규칙 기반 자동 중요도 평가를 지원하는 로컬 업무 관리 MVP · 합성 데이터만 사용")

if DEMO_MODE:
    with st.sidebar:
        st.info("공개 체험용 데모입니다. 모든 데이터는 가상 합성 데이터이며 현재 세션에만 유지됩니다. 세션 종료·앱 재시작 시 사라질 수 있으므로 실제 회사·고객 정보나 개인정보를 입력하지 마세요.")
        reset_confirmed = st.checkbox("현재 세션의 데모 데이터를 초기화하는 것을 확인했습니다.", key="demo_reset_confirm")
        if st.button("데모 데이터 초기화", disabled=not reset_confirmed):
            _demo_store.reset()
            for key in ("daily_plan", "natural_parse_result", "importance_feedback"):
                st.session_state.pop(key, None)
            st.rerun()

all_tasks = load_tasks(DATA_PATH)
project_names = [DEFAULT_PROJECT] + [
    name for name in list_project_names(PROJECTS_PATH, all_tasks) if name != DEFAULT_PROJECT
]
assignee_names = list_assignees(all_tasks)

with st.sidebar:
    st.header("프로젝트 등록")
    with st.form("create_project_form", clear_on_submit=True):
        new_project = st.text_input("프로젝트명", max_chars=80, placeholder="예: 데이터 플랫폼")
        project_submitted = st.form_submit_button("프로젝트 등록")
    if project_submitted:
        try:
            create_project(PROJECTS_PATH, new_project)
        except ValueError as error:
            st.error(f"등록하지 못했습니다: {error}")
        else:
            st.success("프로젝트를 등록했습니다.")
            st.rerun()

    st.divider()
    st.header("업무 등록")
    st.caption("중요도는 업무명과 설명을 바탕으로 규칙 기반으로 자동 산정됩니다. 마감일과 예상 소요시간은 중요도에 반영하지 않습니다.")
    importance_feedback = st.session_state.pop("importance_feedback", None)
    if importance_feedback:
        st.success(f"업무를 CSV에 저장했습니다. 자동 산정 중요도: {importance_feedback['importance']}/5 · 영향도: {importance_feedback['impact_level']}")
        st.caption(f"판단 근거: {importance_feedback['reason']}")

    st.subheader("자연어 기반 업무 등록")
    st.caption("문장을 추출해도 저장되지 않습니다. 결과를 확인·수정한 뒤 아래 ‘업무 저장’을 눌러야만 CSV에 저장됩니다.")
    natural_text = st.text_area(
        "자연어 업무 입력",
        placeholder="예: 내일까지 고객사 피드백 정리 2시간",
        key="natural_task_input",
        max_chars=500,
    )
    if st.button("업무 정보 추출", key="extract_natural_task"):
        parsed = parse_natural_task(natural_text, reference_date=nlp_kst_today())
        st.session_state["natural_parse_result"] = parsed
        if parsed["task_name"]:
            st.session_state["new_task_name"] = parsed["task_name"]
        if parsed["due_date"] is not None:
            st.session_state["new_due_date"] = parsed["due_date"]
        if parsed["estimated_hours"] is not None:
            st.session_state["new_estimated_hours"] = parsed["estimated_hours"]
        st.rerun()

    natural_parse = st.session_state.get("natural_parse_result")
    if natural_parse:
        st.caption(f"추출 기준일: {natural_parse['reference_date'].isoformat()} (KST)")
        if natural_parse["warnings"]:
            st.warning(" · ".join(natural_parse["warnings"]))
        if natural_parse["notes"]:
            st.info(" · ".join(natural_parse["notes"]))
        preview = evaluate_importance(
            str(natural_parse["task_name"]),
            str(st.session_state.get("new_description", "")),
        )
        st.caption(
            f"자동 평가 미리보기: 중요도 {preview['importance']}/5 · 영향도 {preview['impact_scope']} · "
            f"판단 근거: {preview['reason']}"
        )

    st.session_state.setdefault("new_task_name", "")
    st.session_state.setdefault("new_due_date", nlp_kst_today())
    st.session_state.setdefault("new_estimated_hours", 1.0)
    st.session_state.setdefault("new_description", "")
    with st.form("add_task_form", clear_on_submit=True):
        task_name = st.text_input("업무명", max_chars=100, placeholder="예: 주간 보고서 작성", key="new_task_name")
        project = st.selectbox("프로젝트", project_names, key="new_project")
        assignee_choice = st.selectbox("기존 담당자 선택", ["직접 입력"] + assignee_names, key="new_assignee_choice")
        assignee_input = st.text_input("담당자", value=DEFAULT_ASSIGNEE, max_chars=50, key="new_assignee")
        status = st.selectbox("상태", STATUS_OPTIONS, index=0, key="new_status")
        due_date = st.date_input("마감일", key="new_due_date")
        estimated_hours = st.number_input(
            "예상 소요 시간", min_value=0.5, max_value=100.0, step=0.5, key="new_estimated_hours"
        )
        description = st.text_area("업무 설명", max_chars=1000, placeholder="업무의 목적·범위·완료 기준을 입력하세요.", key="new_description")
        predecessor_text = st.text_input("선행 업무 ID", placeholder="쉼표로 구분, 예: 1, 3", key="new_predecessor_ids")
        requires_confirmation = bool(natural_parse and natural_parse["needs_confirmation"])
        confirmed_natural_result = True
        if requires_confirmation:
            confirmed_natural_result = st.checkbox("경고를 확인했고, 수정한 등록 정보를 저장합니다.")
        submitted = st.form_submit_button("업무 저장")

    if submitted:
        assignee = assignee_choice if assignee_choice != "직접 입력" else assignee_input
        try:
            if not confirmed_natural_result:
                raise ValueError("추출 경고를 확인하고 등록 정보를 수정한 뒤 확인란을 선택하세요.")
            created = add_task(
                DATA_PATH,
                task_name,
                due_date,
                estimated_hours=estimated_hours,
                project=project,
                assignee=assignee,
                status=status,
                description=description,
                predecessor_ids=parse_predecessor_text(predecessor_text),
            )
        except (TypeError, ValueError) as error:
            st.error(f"저장하지 못했습니다: {error}")
        else:
            st.session_state["importance_feedback"] = {
                "importance": created["importance"],
                "impact_level": created["impact_level"],
                "reason": created["importance_reason"],
            }
            st.session_state.pop("natural_parse_result", None)
            st.rerun()

all_tasks = load_tasks(DATA_PATH)
total_count = len(all_tasks)
completed_count = int((all_tasks["status"] == COMPLETED_STATUS).sum()) if not all_tasks.empty else 0
active_count = total_count - completed_count

metric_all, metric_active, metric_completed = st.columns(3)
metric_all.metric("전체 업무", total_count)
metric_active.metric("진행 업무", active_count)
metric_completed.metric("완료 업무", completed_count)

dashboard_tab, plan_tab, tasks_tab, projects_tab, reports_tab = st.tabs(
    ["대시보드", "오늘 계획", "업무 목록", "프로젝트", "주간 보고서"]
)

with dashboard_tab:
    st.header("업무 현황 대시보드")
    dashboard_filter_left, dashboard_filter_right = st.columns(2)
    with dashboard_filter_left:
        dashboard_project = st.selectbox("대시보드 프로젝트 필터", ["전체"] + project_names)
    with dashboard_filter_right:
        dashboard_assignee = st.selectbox(
            "대시보드 담당자 필터", ["전체", DEFAULT_ASSIGNEE] + assignee_names
        )

    dashboard_tasks = filter_tasks(
        all_tasks, project=dashboard_project, assignee=dashboard_assignee
    )
    summary = dashboard_summary(dashboard_tasks, date.today())

    metric_row_one = st.columns(4)
    metric_row_one[0].metric("전체 업무", summary["total"])
    metric_row_one[1].metric("대기", summary["waiting"])
    metric_row_one[2].metric("진행 중", summary["in_progress"])
    metric_row_one[3].metric("검토 중", summary["in_review"])
    metric_row_two = st.columns(3)
    metric_row_two[0].metric("완료", summary["completed"])
    metric_row_two[1].metric("마감 초과", summary["overdue"])
    metric_row_two[2].metric("완료율", f"{summary['completion_rate']:.1f}%")

    if dashboard_tasks.empty:
        st.info("선택한 대시보드 조건에 맞는 업무가 없습니다.")
    else:
        st.caption("완료율 = 완료 업무 수 / 전체 업무 수 × 100")

    st.divider()
    top_left, top_right = st.columns((1.25, 1))
    smart_ranked_dashboard = smart_rank_tasks(
        dashboard_tasks, reference_tasks=all_tasks
    )
    smart_excluded_dashboard = smart_excluded_tasks(
        dashboard_tasks, reference_tasks=all_tasks
    )
    with top_left:
        st.header("오늘의 업무 TOP 3")
        if smart_ranked_dashboard.empty:
            st.info("선택한 조건에서 지금 추천 가능한 업무가 없습니다.")
        else:
            for index, task in smart_ranked_dashboard.head(3).iterrows():
                overdue = task["due_date"].date() < date.today()
                title = f"{index + 1}. {task['task_name']} · 추천 {int(task['smart_score'])}점"
                if overdue:
                    st.error(f"⚠️ 마감 초과 — {title}")
                else:
                    st.subheader(title)
                st.caption(
                    f"[{task['project']}] 담당: {task['assignee']} · 상태: {task['status']} · "
                    f"마감 {task['due_date'].date().isoformat()} · {explain_smart_recommendation(task)}"
                )

    with top_right:
        st.header("스마트 추천 점수 기준")
        st.markdown(
            "- **추천 점수 = 자동/보정 중요도×2 + 마감 임박 점수 + 마감 초과 가중치 + 실행 가능성 + 상태 점수 + 영향도 보정**\n"
            "- 중요도: 업무명·설명 기반 규칙 평가 1~5점(사용자 보정 가능) · 마감일·예상 소요시간은 중요도 산정에 포함하지 않음\n"
            "- 마감 임박: 당일/경과 5점, 1~2일 4점, 3~7일 3점, 8~14일 2점, 15일 이상 1점\n"
            "- 마감 초과: +5점 · 실행 가능성: 2시간 이하 +2점, 4시간 이하 +1점, 8시간 초과 -1점\n"
            "- 상태 점수: 진행 중 +2점, 검토 중 +1점, 대기 +0점\n"
            "- 영향도: 고객/서비스 영향의 중요도 1~3 업무에만 +1점으로 동점 보정합니다. 이미 높은 중요도에는 추가점이 없어 중복 가중을 막고, 미확인 영향도는 불이익이 없습니다.\n"
            "- 완료 업무와 선행 업무가 미완료인 업무는 추천에서 제외합니다.\n"
            "- 동점이면 마감일, 그다음 업무 ID가 빠른 순으로 고정 정렬합니다."
        )

    st.header("우선순위 자동 추천")
    if smart_ranked_dashboard.empty:
        st.info("추천할 미완료 업무가 없습니다.")
    else:
        for _, task in smart_ranked_dashboard.iterrows():
            overdue_label = " · ⚠️ 마감 초과" if task["due_date"].date() < date.today() else ""
            st.markdown(f"**{task['task_name']}** — 추천 {int(task['smart_score'])}점{overdue_label}")
            st.caption(
                f"프로젝트: {task['project']} · 담당: {task['assignee']} · 상태: {task['status']} · "
                f"마감: {task['due_date'].date().isoformat()} · 예상: {task['estimated_hours']}시간 · "
                f"추천 이유: {explain_smart_recommendation(task)}"
            )
            st.divider()

    st.header("추천 제외 업무")
    if smart_excluded_dashboard.empty:
        st.caption("현재 제외된 업무가 없습니다.")
    else:
        for _, task in smart_excluded_dashboard.iterrows():
            st.caption(
                f"{task['task_name']} · 제외 사유: {task['exclusion_reason']}"
            )

    st.header("프로젝트별 현황")
    project_stats = project_progress(dashboard_tasks, date.today())
    if project_stats.empty:
        st.info("표시할 프로젝트 업무가 없습니다.")
    else:
        st.bar_chart(project_stats.set_index("project")["progress_rate"], height=250)
        st.dataframe(project_stats, width="stretch", hide_index=True)

    st.header("담당자별 업무 부하")
    workload = assignee_workload(dashboard_tasks)
    if workload.empty:
        st.info("표시할 담당자 업무가 없습니다.")
    else:
        busiest = workload.iloc[0]
        if busiest["incomplete_hours"] > 0:
            st.warning(
                f"업무량 참고: **{busiest['assignee']}** 담당자의 미완료 예상 소요시간이 "
                f"{busiest['incomplete_hours']:.1f}시간으로 가장 많습니다. "
                "이는 등록된 예상 소요시간 기준이며 성과 평가는 아닙니다."
            )
        st.bar_chart(workload.set_index("assignee")["incomplete_hours"], height=250)
        st.dataframe(workload, width="stretch", hide_index=True)
        st.caption("미완료 업무량 = 완료 상태가 아닌 업무의 예상 소요시간 합계")

    st.header("마감 관리")
    deadlines = deadline_buckets(dashboard_tasks, date.today())
    today_column, soon_column, overdue_column = st.columns(3)
    for column, heading, bucket_name in (
        (today_column, "오늘 마감", "today"),
        (soon_column, "향후 3일 이내", "within_three_days"),
        (overdue_column, "마감 초과", "overdue"),
    ):
        with column:
            st.subheader(f"{heading} ({len(deadlines[bucket_name])})")
            if deadlines[bucket_name].empty:
                st.caption("해당 업무 없음")
            else:
                for _, task in deadlines[bucket_name].iterrows():
                    label = f"{task['task_name']} · {task['due_date'].isoformat()} · {task['assignee']}"
                    if bucket_name == "overdue":
                        st.error(f"⚠️ {label}")
                    else:
                        st.write(label)
    st.caption("마감 초과 업무는 마감일이 오늘보다 이전이고 완료 상태가 아닌 업무입니다.")

with plan_tab:
    st.header("오늘의 업무 계획")
    plan_date = kst_today()
    st.caption(
        f"계획 기준일: {plan_date.isoformat()} (KST) · "
        "스마트 추천 순서대로 남은 시간 안에 수행 가능한 업무를 순차 선택합니다."
    )
    plan_left, plan_right = st.columns((1, 3))
    with plan_left:
        available_hours = st.number_input(
            "오늘 사용 가능한 업무 시간",
            min_value=0.5,
            max_value=16.0,
            value=8.0,
            step=0.5,
            help="0.5~16시간 범위에서 0.5시간 단위로 입력합니다.",
        )
        generate_plan = st.button("오늘 계획 생성", type="primary")
    with plan_right:
        st.info(
            "업무 계획을 생성해도 업무 상태와 CSV 데이터는 변경되지 않습니다. "
            "가용 시간을 변경한 뒤 버튼을 다시 누르면 계획을 새로 계산합니다."
        )

    if generate_plan:
        st.session_state["daily_plan"] = generate_daily_plan(
            all_tasks,
            available_hours,
            reference_tasks=all_tasks,
        )

    daily_plan = st.session_state.get("daily_plan")
    if daily_plan is None:
        st.caption("가용 시간을 입력하고 ‘오늘 계획 생성’을 누르면 계획을 표시합니다.")
    else:
        if float(daily_plan["available_hours"]) != float(available_hours):
            st.warning("가용 시간이 변경되었습니다. ‘오늘 계획 생성’을 눌러 계획을 다시 계산하세요.")
        metric_count, metric_total, metric_remaining = st.columns(3)
        metric_count.metric("계획 업무 수", f"{daily_plan['planned_count']}건")
        metric_total.metric("전체 예상 소요시간", f"{daily_plan['total_hours']:.1f}시간")
        metric_remaining.metric("잔여 시간", f"{daily_plan['remaining_hours']:.1f}시간")

        st.subheader("계획에 포함된 업무")
        planned = daily_plan["planned"]
        if planned.empty:
            st.info("입력한 시간 안에 계획할 수 있는 업무가 없습니다.")
        else:
            for _, task in planned.iterrows():
                st.markdown(
                    f"**{int(task['planned_order'])}. {task['task_name']}** · "
                    f"[{task['project']}] · 추천 {int(task['smart_score'])}점"
                )
                st.caption(
                    f"예상 {float(task['estimated_hours']):.1f}시간 · "
                    f"누적 {float(task['cumulative_hours']):.1f}시간 · "
                    f"계획 후 잔여 {float(task['remaining_hours']):.1f}시간 · "
                    f"추천 근거: {explain_smart_recommendation(task)}"
                )

        st.subheader("계획에서 제외된 업무")
        excluded = daily_plan["excluded"]
        if excluded.empty:
            st.caption("제외된 업무가 없습니다.")
        else:
            for _, task in excluded.iterrows():
                st.caption(f"{task['task_name']} · 제외 사유: {task['exclusion_reason']}")

with tasks_tab:
    st.header("업무 목록")
    filter_left, filter_middle, filter_right, filter_status = st.columns(4)
    with filter_left:
        query = st.text_input("업무 검색", placeholder="업무명 또는 설명 검색")
    with filter_middle:
        selected_project = st.selectbox("프로젝트 필터", ["전체"] + project_names)
    with filter_right:
        selected_assignee = st.selectbox("담당자 필터", ["전체", DEFAULT_ASSIGNEE] + assignee_names)
    with filter_status:
        selected_status = st.selectbox("상태 필터", ["전체"] + STATUS_OPTIONS)

    visible_tasks = filter_tasks(
        all_tasks,
        query=query,
        project=selected_project,
        assignee=selected_assignee,
        status=selected_status,
    )
    st.caption(f"마감일 빠른 순으로 {len(visible_tasks)}건을 표시합니다.")

    if visible_tasks.empty:
        st.info("선택한 조건에 맞는 업무가 없습니다.")
    else:
        for _, task in visible_tasks.iterrows():
            task_id = int(task["id"])
            due = pd.to_datetime(task["due_date"]).date()
            is_completed = task["status"] == COMPLETED_STATUS
            overdue = not is_completed and due < date.today()
            overdue_text = " · ⚠️ 마감 초과" if overdue else ""
            with st.expander(
                f"[{task['status']}] [{task['project']}] {task['task_name']} · 담당 {task['assignee']}{overdue_text}"
            ):
                importance_source = task.get("importance_source", "기존 값")
                auto_importance = task.get("auto_importance", "")
                st.write(
                    f"마감일: {due.isoformat()} · 중요도: {int(task['importance'])}/5 ({importance_source}) · "
                    f"예상: {task['estimated_hours']}시간"
                )
                if importance_source == "자동 평가":
                    st.caption(
                        f"자동 산정 중요도 {auto_importance}/5 · 판단 근거: {task.get('importance_reason', '판단 근거가 부족합니다.') }"
                    )
                elif importance_source == "사용자 보정":
                    st.caption(
                        f"자동 산정 {auto_importance}/5에서 사용자 보정 · 판단 근거: {task.get('importance_reason', '')}"
                    )
                else:
                    st.caption("기존 업무의 중요도 값입니다. 자동 평가는 신규 업무부터 적용됩니다.")
                st.write(f"설명: {task['description'] or '등록된 설명이 없습니다.'}")

                st.subheader("업무 수정")
                current_project_index = project_names.index(task["project"]) if task["project"] in project_names else 0
                current_status_index = STATUS_OPTIONS.index(task["status"])
                edit_assignee_options = ["직접 입력"] + assignee_names
                with st.form(f"edit_task_{task_id}"):
                    edit_name = st.text_input("업무명", value=task["task_name"], key=f"name_{task_id}")
                    edit_project = st.selectbox(
                        "프로젝트", project_names, index=current_project_index, key=f"project_{task_id}"
                    )
                    edit_assignee_choice = st.selectbox(
                        "기존 담당자 선택", edit_assignee_options, key=f"assignee_choice_{task_id}"
                    )
                    edit_assignee_input = st.text_input(
                        "담당자", value=task["assignee"], max_chars=50, key=f"assignee_{task_id}"
                    )
                    edit_status = st.selectbox(
                        "상태", STATUS_OPTIONS, index=current_status_index, key=f"status_{task_id}"
                    )
                    edit_due = st.date_input("마감일", value=due, key=f"due_{task_id}")
                    edit_description = st.text_area(
                        "업무 설명", value=task["description"], max_chars=1000, key=f"description_{task_id}"
                    )
                    edit_use_override = st.checkbox(
                        "자동 산정 중요도를 직접 보정",
                        value=importance_source == "사용자 보정",
                        key=f"use_override_{task_id}",
                    )
                    edit_override = None
                    if edit_use_override:
                        edit_override = st.slider(
                            "보정 중요도", 1, 5, int(task["importance"]), key=f"importance_{task_id}"
                        )
                    else:
                        assessment = evaluate_importance(edit_name, edit_description)
                        st.caption(
                            f"저장 시 자동 산정 예정: {assessment['importance']}/5 · {assessment['reason']}"
                        )
                    edit_hours = st.number_input(
                        "예상 소요 시간",
                        min_value=0.5,
                        max_value=100.0,
                        value=float(task["estimated_hours"]),
                        step=0.5,
                        key=f"hours_{task_id}",
                    )
                    edit_submitted = st.form_submit_button("수정 저장")
                if edit_submitted:
                    edit_assignee = (
                        edit_assignee_choice
                        if edit_assignee_choice != "직접 입력"
                        else edit_assignee_input
                    )
                    try:
                        update_task(
                            DATA_PATH,
                            task_id,
                            edit_name,
                            edit_due,
                            edit_override if edit_use_override else None,
                            edit_hours,
                            project=edit_project,
                            assignee=edit_assignee,
                            status=edit_status,
                            description=edit_description,
                            importance_override=edit_override if edit_use_override else None,
                        )
                    except (TypeError, ValueError) as error:
                        st.error(f"수정하지 못했습니다: {error}")
                    else:
                        st.success("수정 내용을 CSV에 저장했습니다.")
                        st.rerun()

                st.subheader("업무 삭제")
                confirmed = st.checkbox(
                    "이 업무를 삭제하는 것을 확인했습니다.", key=f"confirm_delete_{task_id}"
                )
                if st.button("업무 삭제", key=f"delete_{task_id}", disabled=not confirmed):
                    try:
                        delete_task(DATA_PATH, task_id)
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        st.success("업무를 삭제했습니다.")
                        st.rerun()

with projects_tab:
    st.header("프로젝트별 업무 현황")
    project_catalog = load_projects(PROJECTS_PATH)
    if project_catalog.empty:
        st.info("사이드바에서 프로젝트를 등록하면 목록에 표시됩니다.")
    else:
        st.dataframe(project_catalog, width="stretch", hide_index=True)

    selected_summary_project = st.selectbox("프로젝트별 업무 조회", project_names, key="project_summary")
    project_tasks = filter_tasks(all_tasks, project=selected_summary_project)
    summary_total = len(project_tasks)
    summary_completed = int((project_tasks["status"] == COMPLETED_STATUS).sum()) if not project_tasks.empty else 0
    p_total, p_active, p_completed = st.columns(3)
    p_total.metric("전체", summary_total)
    p_active.metric("진행 중", summary_total - summary_completed)
    p_completed.metric("완료", summary_completed)
    if project_tasks.empty:
        st.info("이 프로젝트에 등록된 업무가 없습니다.")
    else:
        st.dataframe(
            project_tasks[
                ["task_name", "assignee", "status", "due_date", "importance", "estimated_hours", "description"]
            ],
            width="stretch",
            hide_index=True,
        )

with reports_tab:
    st.header("주간 업무 보고서")
    default_report_start = date.today() - timedelta(days=date.today().weekday())
    report_start = st.date_input("보고 기간 시작일", value=default_report_start)
    report = weekly_report_data(all_tasks, report_start)
    report_markdown = build_weekly_report_markdown(all_tasks, report_start)
    report_csv = weekly_summary_csv(all_tasks, report_start)

    st.caption(
        f"보고 기간: {report['period_start'].isoformat()} ~ {report['period_end'].isoformat()} · "
        "완료일이 없는 기존 완료 업무는 ‘완료일 미확인’으로 구분합니다."
    )
    st.subheader("보고서 미리보기")
    st.markdown(report_markdown)

    download_left, download_right = st.columns(2)
    with download_left:
        st.download_button(
            "Markdown 보고서 다운로드",
            data=report_markdown.encode("utf-8"),
            file_name=(
                f"taskpilot_weekly_report_{report['period_start'].isoformat()}_to_"
                f"{report['period_end'].isoformat()}.md"
            ),
            mime="text/markdown",
        )
    with download_right:
        st.download_button(
            "CSV 요약 다운로드",
            data=report_csv.to_csv(index=False).encode("utf-8-sig"),
            file_name=(
                f"taskpilot_weekly_summary_{report['period_start'].isoformat()}_to_"
                f"{report['period_end'].isoformat()}.csv"
            ),
            mime="text/csv",
        )

    with st.expander("보고서 근거 데이터"):
        st.write("해당 주 완료 업무")
        st.dataframe(report["completed_this_week"], width="stretch", hide_index=True)
        st.write("완료일 미확인 업무")
        st.dataframe(report["completed_at_unknown"], width="stretch", hide_index=True)
        st.write("지연 업무")
        st.dataframe(report["overdue"], width="stretch", hide_index=True)
