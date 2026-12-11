from datetime import date

from datetime import datetime, timezone

import pytest

from taskpilot.importance import evaluate_importance
from taskpilot.nlp import kst_today, parse_natural_task


def test_parse_tomorrow_task_extracts_name_due_date_and_hours():
    result = parse_natural_task(
        "내일까지 고객사 피드백 정리 2시간",
        reference_date=date(2026, 12, 10),
    )

    assert result["task_name"] == "고객사 피드백 정리"
    assert result["due_date"] == date(2026, 12, 11)
    assert result["estimated_hours"] == 2.0
    assert result["needs_confirmation"] is False


@pytest.mark.parametrize(
    ("text", "expected_date"),
    [
        ("오늘 시스템 점검 1시간", date(2026, 12, 10)),
        ("모레 주간 업무 보고서 작성 90분", date(2026, 12, 12)),
        ("3일 후 시스템 점검 1.5시간", date(2026, 12, 13)),
    ],
)
def test_parse_relative_dates_in_kst_reference(text, expected_date):
    result = parse_natural_task(text, reference_date=date(2026, 12, 10))

    assert result["due_date"] == expected_date
    assert result["needs_confirmation"] is False


def test_kst_today_converts_utc_datetime_to_korean_business_date():
    assert kst_today(datetime(2026, 12, 10, 15, 30, tzinfo=timezone.utc)) == date(2026, 12, 11)


@pytest.mark.parametrize(
    ("text", "expected_date", "expected_name"),
    [
        ("2026-12-15 프로젝트 제안서 작성 2시간", date(2026, 12, 15), "프로젝트 제안서 작성"),
        ("2026년 12월 15일까지 프로젝트 제안서 작성 2시간", date(2026, 12, 15), "프로젝트 제안서 작성"),
        ("12월 15일까지 프로젝트 제안서 작성 반나절", date(2026, 12, 15), "프로젝트 제안서 작성"),
    ],
)
def test_parse_absolute_dates_and_remove_expressions_from_task_name(text, expected_date, expected_name):
    result = parse_natural_task(text, reference_date=date(2026, 12, 10))

    assert result["due_date"] == expected_date
    assert result["task_name"] == expected_name


def test_past_yearless_date_requires_confirmation_without_guessing_year():
    result = parse_natural_task("12월 9일 보고서 작성 1시간", reference_date=date(2026, 12, 10))

    assert result["due_date"] is None
    assert result["needs_confirmation"] is True
    assert "연도가 생략된 날짜" in " ".join(result["warnings"])


@pytest.mark.parametrize(
    ("text", "expected_hours"),
    [
        ("내일 검토 2시간", 2.0),
        ("내일 검토 1.5시간", 1.5),
        ("내일 검토 90분", 1.5),
        ("내일 검토 1시간 30분", 1.5),
    ],
)
def test_parse_supported_duration_expressions(text, expected_hours):
    result = parse_natural_task(text, reference_date=date(2026, 12, 10))

    assert result["estimated_hours"] == expected_hours
    assert result["needs_confirmation"] is False


def test_half_day_is_converted_to_four_hours_with_note():
    result = parse_natural_task("12월 15일까지 제안서 작성 반나절", reference_date=date(2026, 12, 10))

    assert result["estimated_hours"] == 4.0
    assert "반나절을 4시간" in " ".join(result["notes"])


def test_colloquial_half_day_duration_returns_a_complete_range_and_clean_task_name():
    result = parse_natural_task(
        "내일까지 인프라 구성 해야하는데 반나절 걸릴거같아",
        reference_date=date(2026, 12, 10),
    )

    assert result["task_name"] == "인프라 구성"
    assert result["estimated_hours"] == 4.0
    assert result["estimated_max_hours"] == 4.0
    assert result["average_estimated_hours"] == 4.0
    assert result["needs_confirmation"] is False


def test_colloquial_duration_range_removes_trailing_degree_word_from_task_name():
    result = parse_natural_task(
        "내일까지 인프라 구성해야 하는데 빠르면 3시간 늦으면 6시간 정도 걸릴 것 같아",
        reference_date=date(2026, 12, 10),
    )

    assert result["task_name"] == "인프라 구성"
    assert result["estimated_hours"] == 3.0
    assert result["estimated_max_hours"] == 6.0


@pytest.mark.parametrize(
    ("text", "expected_minimum", "expected_maximum"),
    [
        ("내일 서버 배포 빠르면 두 시간 늦으면 세 시간", 2.0, 3.0),
        ("내일 서버 배포 최소 2시간 최대 4시간", 2.0, 4.0),
        ("내일 API 설계 2~4시간", 2.0, 4.0),
        ("내일 API 설계 2시간에서 4시간", 2.0, 4.0),
        ("내일 API 설계 2시간 to 4시간", 2.0, 4.0),
        ("내일 리서치 반나절에서 하루", 4.0, 8.0),
    ],
)
def test_duration_range_phrases_extract_minimum_maximum_and_average(text, expected_minimum, expected_maximum):
    result = parse_natural_task(text, reference_date=date(2026, 12, 10))

    assert result["estimated_hours"] == expected_minimum
    assert result["estimated_max_hours"] == expected_maximum
    assert result["average_estimated_hours"] == (expected_minimum + expected_maximum) / 2
    assert result["needs_confirmation"] is False


@pytest.mark.parametrize(("text", "expected_hours"), [("내일 문서 작성 한 시간", 1.0), ("내일 문서 작성 두 시간", 2.0), ("내일 문서 작성 세 시간", 3.0)])
def test_korean_numeral_hours_are_parsed_as_single_duration(text, expected_hours):
    result = parse_natural_task(text, reference_date=date(2026, 12, 10))

    assert result["estimated_hours"] == expected_hours
    assert result["estimated_max_hours"] == expected_hours
    assert result["average_estimated_hours"] == expected_hours
    assert result["needs_confirmation"] is False


def test_multiple_unrelated_duration_expressions_require_confirmation():
    result = parse_natural_task("내일 인프라 구성 2~4시간, 문서 검토 1시간", reference_date=date(2026, 12, 10))

    assert result["estimated_hours"] is None
    assert result["estimated_max_hours"] is None
    assert result["average_estimated_hours"] is None
    assert result["needs_confirmation"] is True
    warnings = result["warnings"]
    assert isinstance(warnings, list)
    assert any("소요시간 표현이 여러 개" in warning for warning in warnings)


@pytest.mark.parametrize(
    "text",
    ["내일 고객사 검토", "고객사 검토 2시간", "내일 모레 검토 2시간", "내일 검토 1시간 30분 20분", "내일 검토 0시간", "내일 검토 -1시간", "2026-02-30 검토 1시간"],
)
def test_missing_ambiguous_or_invalid_expressions_require_confirmation(text):
    result = parse_natural_task(text, reference_date=date(2026, 12, 10))

    assert result["needs_confirmation"] is True


def test_natural_result_can_feed_existing_importance_and_impact_assessment():
    result = parse_natural_task("내일까지 고객사 납품 산출물 검수 2시간", reference_date=date(2026, 12, 10))
    assessment = evaluate_importance(result["task_name"], "사용자 입력 설명")

    assert assessment["importance"] == 4
    assert assessment["impact_scope"] == "고객사/서비스"
    assert "raw_text" not in result
