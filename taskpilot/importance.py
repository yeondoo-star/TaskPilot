"""Deterministic, conservative rule-based importance assessment."""
from __future__ import annotations


ASSESSMENT_METHOD = "규칙 기반 v2.1"


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def evaluate_importance(task_name: object, description: object = "") -> dict[str, object]:
    """Assess task importance without using deadline or estimated effort.

    The rules intentionally require contextual combinations for the highest score.
    Documentation, training, and retrospective wording suppresses false incident
    escalation, and ambiguous work keeps a conservative default of 2.
    """
    name = str(task_name or "").strip()
    detail = str(description or "").strip()
    text = f"{name} {detail}".lower()

    documentation_context = _contains_any(
        text,
        ("매뉴얼", "문서", "정리", "교육", "훈련", "회고", "리뷰", "가이드", "오탈자"),
    )
    incident_signal = _contains_any(
        text,
        ("서비스 중단", "긴급 복구", "장애 발생", "장애 대응", "오류 대응", "복구"),
    )
    customer_signal = _contains_any(text, ("고객사", "고객", "서비스"))
    delivery_signal = _contains_any(text, ("납품", "납기", "검수", "계약", "산출물"))
    build_signal = _contains_any(text, ("개발", "구축", "배포", "릴리스", "구현"))
    operational_signal = _contains_any(text, ("운영", "점검", "회의", "보고", "정리", "관리"))

    if incident_signal and not documentation_context:
        impact = "고객사/서비스" if customer_signal else "팀"
        return {
            "importance": 5 if customer_signal else 4,
            "task_type": "장애 대응",
            "impact_scope": impact,
            "risk_level": "높음",
            "reason": "실제 장애 대응·복구 맥락이 확인되어 운영 중단 위험을 높게 반영했습니다.",
            "method": ASSESSMENT_METHOD,
        }

    if customer_signal and delivery_signal:
        return {
            "importance": 4,
            "task_type": "고객사 납품",
            "impact_scope": "고객사/서비스",
            "risk_level": "중간",
            "reason": "고객사 납품·계약·검수 맥락이 확인되어 납기 및 대외 영향 위험을 반영했습니다.",
            "method": ASSESSMENT_METHOD,
        }

    if documentation_context and (incident_signal or operational_signal):
        return {
            "importance": 2,
            "task_type": "일반 운영",
            "impact_scope": "개인",
            "risk_level": "낮음",
            "reason": "장애·운영 키워드가 있으나 매뉴얼·문서화·정리 맥락이므로 실제 장애로 판단하지 않았습니다.",
            "method": ASSESSMENT_METHOD,
        }

    if build_signal:
        return {
            "importance": 4 if customer_signal else 3,
            "task_type": "개발 및 구축",
            "impact_scope": "고객사/서비스" if customer_signal else "팀",
            "risk_level": "중간",
            "reason": "개발·구축 업무로 확인되어 변경 영향 범위를 보수적으로 반영했습니다.",
            "method": ASSESSMENT_METHOD,
        }

    if operational_signal:
        return {
            "importance": 2,
            "task_type": "일반 운영",
            "impact_scope": "팀",
            "risk_level": "낮음",
            "reason": "일반 운영 또는 내부 협업 업무로 분류했습니다. 높은 영향·위험 근거는 확인되지 않았습니다.",
            "method": ASSESSMENT_METHOD,
        }

    return {
        "importance": 2,
        "task_type": "일반 운영",
        "impact_scope": "개인",
        "risk_level": "낮음",
        "reason": "업무 유형·영향 범위·위험에 대한 판단 근거가 부족하여 보수적 기본값을 적용했습니다.",
        "method": ASSESSMENT_METHOD,
    }
