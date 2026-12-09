from datetime import date

import pandas as pd

from taskpilot.core import explain_smart_recommendation, smart_rank_tasks
from taskpilot.importance import evaluate_importance
from taskpilot.storage import add_task, load_tasks, update_task


def test_actual_incident_response_scores_higher_than_general_administration():
    incident = evaluate_importance(
        "서비스 장애 대응 및 긴급 복구",
        "고객사 서비스가 중단되어 즉시 복구가 필요합니다.",
    )
    administration = evaluate_importance(
        "회의록 정리",
        "이번 주 내부 회의 내용을 문서로 정리합니다.",
    )

    assert incident["importance"] == 5
    assert incident["task_type"] == "장애 대응"
    assert incident["impact_scope"] == "고객사/서비스"
    assert incident["risk_level"] == "높음"
    assert incident["importance"] > administration["importance"]


def test_customer_delivery_is_assessed_as_high_but_not_automatically_maximum():
    assessment = evaluate_importance(
        "고객사 납품 산출물 최종 검수",
        "계약된 데이터 플랫폼 구축 결과를 고객사에 납품합니다.",
    )

    assert assessment["task_type"] == "고객사 납품"
    assert assessment["impact_scope"] == "고객사/서비스"
    assert assessment["risk_level"] == "중간"
    assert assessment["importance"] == 4


def test_incident_manual_documentation_is_not_mistaken_for_live_incident():
    assessment = evaluate_importance(
        "장애 대응 매뉴얼 정리",
        "기존 매뉴얼의 오탈자를 정리하고 문서 형식을 통일합니다.",
    )

    assert assessment["task_type"] == "일반 운영"
    assert assessment["importance"] <= 2
    assert "문서화" in assessment["reason"]


def test_ambiguous_task_uses_conservative_default_and_is_deterministic():
    first = evaluate_importance("확인", "")
    second = evaluate_importance("확인", "")

    assert first == second
    assert first["importance"] == 2
    assert "판단 근거가 부족" in first["reason"]


def test_new_tasks_store_auto_assessment_and_optional_user_override(tmp_path):
    csv_path = tmp_path / "tasks.csv"

    automatic = add_task(
        csv_path,
        "서비스 장애 대응",
        date(2026, 11, 12),
        estimated_hours=2,
        description="고객사 서비스 중단을 긴급 복구합니다.",
    )
    corrected = add_task(
        csv_path,
        "회의록 정리",
        date(2026, 11, 13),
        estimated_hours=1,
        description="내부 회의 문서화",
        importance_override=4,
    )
    reloaded = load_tasks(csv_path).set_index("id")

    assert automatic["importance"] == 5
    assert automatic["auto_importance"] == 5
    assert automatic["importance_source"] == "자동 평가"
    assert automatic["importance_method"] == "규칙 기반 v2.1"
    assert "장애 대응" in automatic["importance_reason"]
    assert corrected["importance"] == 4
    assert corrected["auto_importance"] == 2
    assert corrected["importance_source"] == "사용자 보정"
    assert int(reloaded.loc[automatic["id"], "importance"]) == 5
    assert reloaded.loc[corrected["id"], "importance_source"] == "사용자 보정"

    ranked = smart_rank_tasks(reloaded.reset_index(), today=date(2026, 11, 4))
    explanation = explain_smart_recommendation(ranked.iloc[0])
    assert "자동 평가 근거" in explanation
    assert "장애 대응" in explanation


def test_existing_importance_is_preserved_and_empty_or_completed_data_remains_safe(tmp_path):
    csv_path = tmp_path / "legacy.csv"
    pd.DataFrame(
        [
            {
                "id": 1,
                "task_name": "기존 업무",
                "due_date": "2026-11-12",
                "importance": 4,
                "estimated_hours": 1,
                "completed": True,
            }
        ]
    ).to_csv(csv_path, index=False)

    migrated = load_tasks(csv_path)
    assert int(migrated.iloc[0]["importance"]) == 4
    assert migrated.iloc[0]["importance_source"] == "기존 값"
    assert migrated.iloc[0]["auto_importance"] == ""

    update_task(
        csv_path,
        1,
        "기존 업무",
        date(2026, 11, 12),
        None,
        1,
        description="",
    )
    assert load_tasks(csv_path).iloc[0]["importance_source"] == "자동 평가"
