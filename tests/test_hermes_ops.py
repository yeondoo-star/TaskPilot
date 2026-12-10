from datetime import date
from scripts.analyze_demo_data import analyze
from scripts.verify_v3_results import verify


def test_analysis_reports_synthetic_statuses_overdue_and_dependencies_without_writing():
    result = analyze(date(2026, 12, 10))
    assert result["task_count"] == 8
    assert result["status_distribution"]["완료"] == 2
    assert result["overdue_tasks"][0]["task_name"] == "데모 서비스 점검"
    assert {item["id"] for item in result["dependencies"]} == {6, 8}


def test_verifier_confirms_scores_capacity_and_exclusions():
    result = verify(date(2026, 12, 10), hours=4.0)
    assert result["score_descending"] is True
    assert result["within_capacity"] is True
    assert result["blocked_task_excluded"] is True
    assert result["completed_task_excluded"] is True
