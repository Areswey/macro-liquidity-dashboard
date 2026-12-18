from __future__ import annotations

import math

from .asset_catalog import (
    ASSET_RELATION_ASSETS,
    ASSET_RELATION_PERIODS,
    EVENT_INDICATOR_IDS,
    EVENT_INDICATORS,
    asset_payload,
    asset_relation_start_date,
    event_indicator_payload,
    filter_events_for_indicator,
    indicator_payload,
    indicator_unit,
)
from .asset_events import TimeEvent, build_event_markers, build_time_events, event_indicator_value, period_key
from .catalog import FED_RATE_EVENT_SOURCE_IDS
from .config import AppConfig
from .db import connect, fetch_asset_relation_prices, fetch_points, fetch_points_with_previous


def build_asset_relation_payload(
    cfg: AppConfig,
    asset_id: str,
    indicator_id: str,
    period: str,
    start: str,
    end: str,
) -> dict:
    assets_by_id = {item.asset_id: item for item in ASSET_RELATION_ASSETS}
    indicators_by_id = {item.series_id: item for item in cfg.indicator_catalog}
    asset = assets_by_id.get(asset_id) or ASSET_RELATION_ASSETS[0]
    start = max(start, asset_relation_start_date(asset.asset_id))
    is_event_indicator = indicator_id in EVENT_INDICATOR_IDS
    indicator = indicators_by_id.get(indicator_id) or (None if is_event_indicator else cfg.indicator_catalog[0])
    period = _normalize_period(period)

    with connect(cfg.db_path) as conn:
        asset_points = fetch_asset_relation_prices(conn, asset.asset_id, start, end)
        indicator_points = [] if is_event_indicator else fetch_points_with_previous(conn, indicator.series_id, start, end)
        fed_rate_points = _load_fed_rate_points(conn, end)

    all_events = build_time_events(start, end, fed_rate_points)
    if is_event_indicator:
        selected_events = filter_events_for_indicator(indicator_id, all_events)
        relation_points = _build_event_indicator_points(asset_points, selected_events, period)
        event_markers = build_event_markers(relation_points, selected_events, period)
        selected_indicator_payload = event_indicator_payload(indicator_id)
    else:
        relation_points = _build_common_points(asset_points, indicator_points, period)
        event_markers = []
        selected_indicator_payload = indicator_payload(indicator)
    status = "可展示" if len(relation_points) >= 2 else "数据不足，暂不展示"
    if len(relation_points) < 2:
        relation_points = []
        event_markers = []

    return {
        "asset": asset_payload(asset),
        "indicator": selected_indicator_payload,
        "period": period,
        "period_label": _period_label(period),
        "start": start,
        "end": end,
        "status": status,
        "points": relation_points,
        "event_markers": event_markers,
        "available_assets": [asset_payload(item) for item in ASSET_RELATION_ASSETS],
        "available_indicators": [
            {"series_id": item.series_id, "name": item.name_zh, "frequency": item.frequency, "unit": indicator_unit(item)}
            for item in cfg.indicator_catalog
        ]
        + EVENT_INDICATORS,
        "available_periods": ASSET_RELATION_PERIODS,
    }


def _load_fed_rate_points(conn, end: str) -> list[tuple[str, float]]:
    merged: dict[str, float] = {}
    for series_id in FED_RATE_EVENT_SOURCE_IDS:
        for point_date, point_value in fetch_points(conn, series_id, "1900-01-01", end):
            if _is_finite(point_value):
                merged[point_date] = float(point_value)
    return sorted(merged.items(), key=lambda item: item[0])


def _build_common_points(
    asset_points: list[tuple[str, float]],
    indicator_points: list[tuple[str, float]],
    period: str,
) -> list[dict]:
    assets = _resample_last_valid(asset_points, period)
    indicators = _resample_last_valid(indicator_points, period)
    indicator_items = sorted(indicators.items())
    indicator_index = -1
    output: list[dict] = []
    for key, (asset_date, asset_price) in sorted(assets.items()):
        while indicator_index + 1 < len(indicator_items) and indicator_items[indicator_index + 1][0] <= key:
            indicator_index += 1
        if indicator_index < 0 or asset_price <= 0:
            continue
        indicator_date, indicator_value = indicator_items[indicator_index][1]
        output.append(
            {
                "date": asset_date,
                "asset_price": _round(asset_price),
                "asset_return_pct": 0.0,
                "indicator_value": _round(indicator_value),
                "indicator_date": indicator_date,
            }
        )
    return _with_asset_return(output)


def _build_event_indicator_points(
    asset_points: list[tuple[str, float]],
    events: list[TimeEvent],
    period: str,
) -> list[dict]:
    assets = _resample_last_valid(asset_points, period)
    if len(assets) < 2:
        return []
    events_by_key: dict[str, list[TimeEvent]] = {}
    for event in events:
        events_by_key.setdefault(period_key(event.event_date, period), []).append(event)

    output: list[dict] = []
    for key, (asset_date, asset_price) in sorted(assets.items()):
        if asset_price <= 0:
            continue
        matched_events = events_by_key.get(key, [])
        output.append(
            {
                "date": asset_date,
                "asset_price": _round(asset_price),
                "asset_return_pct": 0.0,
                "indicator_value": float(event_indicator_value(matched_events)),
                "indicator_date": matched_events[-1].event_date if matched_events else asset_date,
                "indicator_label": "、".join(event.short_label for event in matched_events),
            }
        )
    return _with_asset_return(output)


def _with_asset_return(points: list[dict]) -> list[dict]:
    if len(points) < 2:
        return []
    first_price = points[0]["asset_price"]
    if first_price <= 0:
        return []
    for item in points:
        item["asset_return_pct"] = _round((item["asset_price"] / first_price - 1.0) * 100.0)
    return points


def _resample_last_valid(points: list[tuple[str, float]], period: str) -> dict[str, tuple[str, float]]:
    output: dict[str, tuple[str, float]] = {}
    for point_date, value in sorted(points):
        if not _is_finite(value):
            continue
        key = period_key(point_date, period)
        if key:
            output[key] = (point_date, float(value))
    return output


def _normalize_period(period: str) -> str:
    period = str(period or "d").strip().lower()
    return period if period in {"d", "w", "m"} else "d"


def _period_label(period: str) -> str:
    return {"d": "日", "w": "周", "m": "月"}.get(period, "日")


def _round(value: float) -> float:
    return round(float(value), 4)


def _is_finite(value: object) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False
