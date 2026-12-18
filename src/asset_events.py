from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class TimeEvent:
    event_date: str
    event_type: str
    label: str
    short_label: str
    kind: str


POLITICAL_EVENT_START_YEAR = 1937


def build_time_events(
    start: str,
    end: str,
    fed_rate_points: list[tuple[str, float]],
) -> list[TimeEvent]:
    start_date = date.fromisoformat(start)
    end_date = date.fromisoformat(end)
    events = _political_events(start_date, end_date)
    events.extend(_fed_rate_events(start_date, end_date, fed_rate_points))
    return sorted(events, key=lambda item: (item.event_date, item.event_type))


def build_event_markers(
    relation_points: list[dict],
    events: list[TimeEvent],
    period: str,
) -> list[dict]:
    if not relation_points or not events:
        return []
    markers: list[dict] = []
    point_dates = [date.fromisoformat(str(item["date"])) for item in relation_points]
    point_period_keys = [period_key(str(item["date"]), period) for item in relation_points]
    for event in events:
        event_date = date.fromisoformat(event.event_date)
        point_index = _event_point_index(event_date, point_dates, point_period_keys, period)
        if point_index is None:
            continue
        point = relation_points[point_index]
        markers.append(
            {
                "event_date": event.event_date,
                "date": point["date"],
                "point_index": point_index,
                "event_type": event.event_type,
                "label": event.label,
                "short_label": event.short_label,
                "kind": event.kind,
            }
        )
    return markers


def event_indicator_value(events: list[TimeEvent]) -> int:
    if not events:
        return 0
    if any(event.event_type == "fed_rate_hike" for event in events):
        return 1
    if any(event.event_type == "fed_rate_cut" for event in events):
        return -1
    if any(event.event_type == "us_presidential_inauguration" for event in events):
        return 1
    if any(event.event_type == "us_midterm_election" for event in events):
        return -1
    return 0


def period_key(point_date: str, period: str) -> str:
    try:
        point = date.fromisoformat(point_date)
    except ValueError:
        return ""
    if period == "w":
        year, week, _ = point.isocalendar()
        return f"{year}-W{week:02d}"
    if period == "m":
        return point_date[:7]
    return point_date


def _political_events(start_date: date, end_date: date) -> list[TimeEvent]:
    events: list[TimeEvent] = []
    for year in range(max(POLITICAL_EVENT_START_YEAR, start_date.year - 1), end_date.year + 2):
        if year % 4 == 1:
            inauguration = date(year, 1, 20)
            if start_date <= inauguration <= end_date:
                events.append(
                    TimeEvent(
                        inauguration.isoformat(),
                        "us_presidential_inauguration",
                        "美国总统上任",
                        "总统上任",
                        "political",
                    )
                )
        if year % 4 == 2:
            midterm = _us_general_election_day(year)
            if start_date <= midterm <= end_date:
                events.append(
                    TimeEvent(
                        midterm.isoformat(),
                        "us_midterm_election",
                        "美国中期选举",
                        "中期选举",
                        "political",
                    )
                )
    return events


def _us_general_election_day(year: int) -> date:
    current = date(year, 11, 1)
    while current.weekday() != 0:
        current += timedelta(days=1)
    return current + timedelta(days=1)


def _fed_rate_events(
    start_date: date,
    end_date: date,
    fed_rate_points: list[tuple[str, float]],
) -> list[TimeEvent]:
    events: list[TimeEvent] = []
    previous_value: float | None = None
    for point_date, point_value in fed_rate_points:
        current_date = date.fromisoformat(point_date)
        current_value = float(point_value)
        if previous_value is not None and not math.isclose(current_value, previous_value, rel_tol=1e-9, abs_tol=1e-9):
            if start_date <= current_date <= end_date:
                is_hike = current_value > previous_value
                events.append(
                    TimeEvent(
                        point_date,
                        "fed_rate_hike" if is_hike else "fed_rate_cut",
                        "美联储加息会议公布后" if is_hike else "美联储降息会议公布后",
                        "加息" if is_hike else "降息",
                        "fed_hike" if is_hike else "fed_cut",
                    )
                )
        previous_value = current_value
    return events


def _event_point_index(
    event_date: date,
    point_dates: list[date],
    point_period_keys: list[str],
    period: str,
) -> int | None:
    event_key = period_key(event_date.isoformat(), period)
    if period in {"w", "m"}:
        for index, point_key in enumerate(point_period_keys):
            if point_key == event_key:
                return index
    for index, point_date in enumerate(point_dates):
        if point_date >= event_date:
            return index
    return None
