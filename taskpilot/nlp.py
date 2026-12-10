"""Conservative, rule-based Korean task text parsing without external services."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")

_DATE_PATTERNS = (
    ("relative_today", re.compile(r"오늘(?:까지)?")),
    ("relative_tomorrow", re.compile(r"내일(?:까지)?")),
    ("relative_day_after", re.compile(r"모레(?:까지)?")),
    ("days_after", re.compile(r"(?P<days>-?\d+)\s*일\s*후(?:까지)?")),
    ("iso", re.compile(r"(?P<year>\d{4})-(?P<month>\d{1,2})-(?P<day>\d{1,2})(?:까지)?")),
    ("korean_year", re.compile(r"(?P<year>\d{4})년\s*(?P<month>\d{1,2})월\s*(?P<day>\d{1,2})일(?:까지)?")),
    ("month_day", re.compile(r"(?P<month>\d{1,2})월\s*(?P<day>\d{1,2})일(?:까지)?")),
)
_DURATION_VALUE = r"(?:-?\d+(?:\.\d+)?|한|두|세)"
_TIME_PATTERN = re.compile(
    rf"(?<![\d.])(?P<hours>{_DURATION_VALUE})\s*시간(?:\s*(?P<minutes>-?\d+)\s*분)?|"
    r"(?<![\d.])(?P<only_minutes>-?\d+)\s*분|"
    r"반나절"
)
_DURATION_RANGE_PATTERNS = (
    re.compile(
        rf"(?:빠르면|빨리\s*하면|최소(?:는)?|minimum)\s*(?P<first>{_DURATION_VALUE})\s*시간\s*"
        rf"(?:,?\s*)(?:늦으면|느리면|최대(?:는)?|maximum)\s*(?P<second>{_DURATION_VALUE})\s*시간"
    ),
    re.compile(
        rf"(?P<first>{_DURATION_VALUE})\s*(?:시간)?\s*(?:~|〜|부터|에서|to)\s*"
        rf"(?P<second>{_DURATION_VALUE})\s*시간"
    ),
    re.compile(r"(?P<first>반나절|하루)\s*(?:~|〜|부터|에서|to)\s*(?P<second>반나절|하루)"),
)
_KOREAN_HOUR_VALUES = {"한": 1.0, "두": 2.0, "세": 3.0, "반나절": 4.0, "하루": 8.0}


def kst_today(now: datetime | None = None) -> date:
    """Return the current business date in Korea Standard Time."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(KST).date()


def _clean_task_name(text: str, spans: list[tuple[int, int]]) -> str:
    pieces: list[str] = []
    cursor = 0
    for start, end in sorted(spans):
        pieces.append(text[cursor:start])
        cursor = end
    pieces.append(text[cursor:])
    cleaned = " ".join("".join(pieces).split())
    cleaned = re.sub(r"\s*(?:해야\s*하는데|해야하는데|걸릴\s*것\s*같아|걸릴거같아)\s*", " ", cleaned)
    cleaned = re.sub(r"\s*정도\s*$", "", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned.strip(" ,.;:-")


def _date_matches(text: str) -> list[tuple[str, re.Match[str]]]:
    matches: list[tuple[str, re.Match[str]]] = []
    occupied: list[tuple[int, int]] = []
    for kind, pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            span = match.span()
            if any(span[0] < end and start < span[1] for start, end in occupied):
                continue
            matches.append((kind, match))
            occupied.append(span)
    return sorted(matches, key=lambda item: item[1].start())


def _parse_date(kind: str, match: re.Match[str], reference_date: date) -> tuple[date | None, str | None]:
    try:
        if kind == "relative_today":
            return reference_date, None
        if kind == "relative_tomorrow":
            return reference_date + timedelta(days=1), None
        if kind == "relative_day_after":
            return reference_date + timedelta(days=2), None
        if kind == "days_after":
            days = int(match.group("days"))
            if days < 1:
                return None, "N일 후의 N은 1 이상이어야 합니다."
            return reference_date + timedelta(days=days), None
        if kind in {"iso", "korean_year"}:
            return date(int(match.group("year")), int(match.group("month")), int(match.group("day"))), None
        candidate = date(reference_date.year, int(match.group("month")), int(match.group("day")))
        if candidate < reference_date:
            return None, "연도가 생략된 날짜가 이미 지나 사용자 확인이 필요합니다."
        return candidate, None
    except ValueError:
        return None, "유효하지 않은 날짜 표현이라 사용자 확인이 필요합니다."


def _parse_duration(match: re.Match[str]) -> tuple[float | None, str | None, str | None]:
    token = match.group(0)
    if token == "반나절":
        return 4.0, None, "반나절을 4시간으로 변환했습니다."
    if match.group("only_minutes") is not None:
        minutes = int(match.group("only_minutes"))
        hours = minutes / 60
    else:
        hours = _parse_duration_value(match.group("hours"))
        if match.group("minutes") is not None:
            hours += int(match.group("minutes")) / 60
    if hours <= 0:
        return None, "예상 소요시간은 0보다 커야 합니다.", None
    return hours, None, None


def _parse_duration_value(token: str) -> float:
    if token in _KOREAN_HOUR_VALUES:
        return _KOREAN_HOUR_VALUES[token]
    return float(token)


def _duration_ranges(text: str) -> list[tuple[re.Match[str], float | None, float | None, str | None]]:
    matches: list[tuple[re.Match[str], float | None, float | None, str | None]] = []
    for pattern in _DURATION_RANGE_PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < existing[0].end() and existing[0].start() < match.end() for existing in matches):
                continue
            minimum = _parse_duration_value(match.group("first"))
            maximum = _parse_duration_value(match.group("second"))
            error = None
            if minimum <= 0 or maximum <= 0:
                error = "예상 소요시간은 0보다 커야 합니다."
            elif minimum > maximum:
                error = "소요시간 범위의 최소값이 최대값보다 커 사용자 확인이 필요합니다."
            matches.append((match, minimum, maximum, error))
    return sorted(matches, key=lambda item: item[0].start())


def parse_natural_task(text: object, *, reference_date: date | None = None) -> dict[str, object]:
    """Extract task fields conservatively; unresolved values require confirmation."""
    raw_text = str(text or "").strip()
    base_date = reference_date or kst_today()
    warnings: list[str] = []
    notes: list[str] = []
    spans: list[tuple[int, int]] = []

    date_matches = _date_matches(raw_text)
    due_date: date | None = None
    if not date_matches:
        warnings.append("마감일을 찾지 못해 사용자 확인이 필요합니다.")
    elif len(date_matches) > 1:
        warnings.append("날짜 표현이 여러 개라 사용자 확인이 필요합니다.")
        spans.extend(match.span() for _, match in date_matches)
    else:
        kind, match = date_matches[0]
        due_date, error = _parse_date(kind, match, base_date)
        spans.append(match.span())
        if error:
            warnings.append(error)

    duration_ranges = _duration_ranges(raw_text)
    duration_matches = [
        match
        for match in _TIME_PATTERN.finditer(raw_text)
        if not any(match.start() < range_match.end() and range_match.start() < match.end() for range_match, *_ in duration_ranges)
    ]
    estimated_hours: float | None = None
    estimated_max_hours: float | None = None
    if not duration_ranges and not duration_matches:
        warnings.append("예상 소요시간을 찾지 못해 사용자 확인이 필요합니다.")
    elif len(duration_ranges) + len(duration_matches) > 1:
        warnings.append("소요시간 표현이 여러 개라 사용자 확인이 필요합니다.")
        spans.extend(match.span() for match, *_ in duration_ranges)
        spans.extend(match.span() for match in duration_matches)
    elif duration_ranges:
        duration_match, estimated_hours, estimated_max_hours, error = duration_ranges[0]
        spans.append(duration_match.span())
        if error:
            warnings.append(error)
    else:
        duration_match = duration_matches[0]
        estimated_hours, error, note = _parse_duration(duration_match)
        estimated_max_hours = estimated_hours
        spans.append(duration_match.span())
        if error:
            warnings.append(error)
        if note:
            notes.append(note)

    task_name = _clean_task_name(raw_text, spans)
    if not task_name:
        warnings.append("날짜와 시간을 제외한 업무명을 찾지 못해 사용자 확인이 필요합니다.")

    return {
        "task_name": task_name,
        "due_date": due_date,
        "estimated_hours": estimated_hours,
        "estimated_max_hours": estimated_max_hours,
        "average_estimated_hours": (
            (estimated_hours + estimated_max_hours) / 2
            if estimated_hours is not None and estimated_max_hours is not None
            else None
        ),
        "needs_confirmation": bool(warnings),
        "warnings": warnings,
        "notes": notes,
        "reference_date": base_date,
    }
