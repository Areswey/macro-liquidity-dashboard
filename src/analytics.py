from __future__ import annotations

import math
from datetime import date, datetime, timezone
from statistics import mean

from .catalog import FUNDING_INDICATOR_IDS, SUPPORT_SERIES_IDS, IndicatorDef
from .config import AppConfig
from .db import (
    connect,
    fetch_latest_scores,
    fetch_meta,
    fetch_normalized,
    fetch_points,
    prune_normalized_series,
    prune_raw_series,
    prune_revisions,
    prune_series_meta,
    prune_source_runs,
    replace_normalized_fields,
    replace_scores,
    upsert_series_meta,
)
from .weekly import to_weekly_eop


DATE_MIN = "1900-01-01"
WINDOW_5Y_WEEKS = 260
MIN_VALID_INDICATORS = 1
FUNDING_SCORE_ID = "funding_status_index"
NORMALIZED_FIELDS = ["base", "funding_score"]


def refresh_analytics(cfg: AppConfig) -> None:
    with connect(cfg.db_path) as conn:
        updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        score_map: dict[str, list[tuple[str, float]]] = {}
        active_series_ids = [indicator.series_id for indicator in cfg.indicator_catalog] + SUPPORT_SERIES_IDS
        prune_series_meta(conn, active_series_ids)
        prune_raw_series(conn, active_series_ids)
        prune_revisions(conn, active_series_ids)
        prune_normalized_series(conn, active_series_ids, NORMALIZED_FIELDS)
        prune_source_runs(conn, ["fred"])
        for indicator in cfg.indicator_catalog:
            upsert_series_meta(
                conn,
                indicator.series_id,
                indicator.source_name,
                indicator.source_kind,
                indicator.remote_id,
                indicator.name_zh,
                indicator.module,
                indicator.frequency,
                indicator.transform,
                indicator.fill,
                indicator.kind,
                indicator.enabled,
                updated_at,
            )
            weekly_points = to_weekly_eop(fetch_points(conn, indicator.series_id, DATE_MIN, _today_str()))
            position_score = _rolling_percentile(weekly_points, WINDOW_5Y_WEEKS)
            funding_score = _directional_score(position_score, indicator.score_inverse)
            replace_normalized_fields(conn, indicator.series_id, "base", weekly_points)
            replace_normalized_fields(conn, indicator.series_id, "funding_score", funding_score)
            score_map[indicator.series_id] = funding_score
        replace_scores(conn, _build_funding_score_rows(score_map))
        conn.commit()


def build_dashboard_payload(cfg: AppConfig) -> dict:
    catalog_by_id = {item.series_id: item for item in cfg.indicator_catalog}
    with connect(cfg.db_path) as conn:
        latest_scores = fetch_latest_scores(conn)
        meta = fetch_meta(conn)
        rows = [_build_indicator_snapshot(conn, catalog_by_id[series_id], meta) for series_id in FUNDING_INDICATOR_IDS]

    valid_rows = [row for row in rows if row["score"] is not None]
    score_payload = latest_scores.get(FUNDING_SCORE_ID, {})
    score_value = score_payload.get("value")
    valid_count = len(valid_rows)
    top_easing: list[dict] = []
    top_tightening: list[dict] = []
    if valid_count < MIN_VALID_INDICATORS or score_value is None:
        state = "数据不足"
        summary = "数据不足，暂不判断。当前没有有效指标。"
        score_value = None
    else:
        state = _funding_state(float(score_value))
        top_easing = _top_easing(valid_rows)
        top_tightening = _top_tightening(valid_rows)
        easing_name = top_easing[0]["name"] if top_easing else "暂无"
        tightening_name = top_tightening[0]["name"] if top_tightening else "暂无"
        summary = f"当前宏观资金环境为“{state}”，主要原因是：{easing_name}，同时需要警惕：{tightening_name}。"

    history = _score_history_from_latest_rows(cfg)
    return {
        "score_id": FUNDING_SCORE_ID,
        "score": _round_or_none(score_value),
        "state": state,
        "summary": summary,
        "valid_count": valid_count,
        "required_count": MIN_VALID_INDICATORS,
        "change_1m": _period_change(history, 4),
        "change_3m": _period_change(history, 13),
        "top_easing": top_easing,
        "top_tightening": top_tightening,
        "indicators": rows,
    }


def _build_indicator_snapshot(conn, indicator: IndicatorDef, meta: dict[str, dict[str, str]]) -> dict:
    raw = fetch_points(conn, indicator.series_id, DATE_MIN, _today_str())
    weekly = fetch_normalized(conn, indicator.series_id, "base", DATE_MIN, _today_str())
    scores = fetch_normalized(conn, indicator.series_id, "funding_score", DATE_MIN, _today_str())
    latest_value = weekly[-1][1] if weekly else None
    latest_score = scores[-1][1] if scores else None
    latest_date = raw[-1][0] if raw else ""
    return {
        "series_id": indicator.series_id,
        "name": indicator.name_zh,
        "frequency": indicator.frequency,
        "frequency_label": _frequency_label(indicator.frequency),
        "latest_value": _round_or_none(latest_value),
        "score": _round_or_none(latest_score),
        "status": _indicator_state(latest_score),
        "change_1m": _period_change(weekly, 4),
        "change_3m": _period_change(weekly, 13),
        "data_status": _data_status(indicator, raw),
        "real_change_date": latest_date,
        "display_date": latest_date,
        "updated_at": meta.get(indicator.series_id, {}).get("updated_at", ""),
        "score_inverse": indicator.score_inverse,
    }


def _build_funding_score_rows(
    score_map: dict[str, list[tuple[str, float]]],
) -> list[tuple[str, str, float, float]]:
    all_dates = sorted({point_date for points in score_map.values() for point_date, _ in points})
    cursors = {series_id: 0 for series_id in score_map}
    latest_values: dict[str, float] = {}
    rows: list[tuple[str, str, float, float]] = []
    for point_date in all_dates:
        for series_id, points in score_map.items():
            cursor = cursors[series_id]
            while cursor < len(points) and points[cursor][0] <= point_date:
                latest_values[series_id] = points[cursor][1]
                cursor += 1
            cursors[series_id] = cursor
        values = [latest_values[series_id] for series_id in FUNDING_INDICATOR_IDS if series_id in latest_values]
        if not values:
            continue
        coverage = len(values) / len(FUNDING_INDICATOR_IDS)
        rows.append((FUNDING_SCORE_ID, point_date, round(mean(values), 4), round(coverage, 4)))
    return rows


def _score_history_from_latest_rows(cfg: AppConfig) -> list[tuple[str, float]]:
    with connect(cfg.db_path) as conn:
        rows = conn.execute(
            """
            SELECT date, value
            FROM factor_scores
            WHERE score_id = ?
            ORDER BY date ASC;
            """,
            (FUNDING_SCORE_ID,),
        ).fetchall()
    return [(str(row["date"]), float(row["value"])) for row in rows]


def _top_easing(rows: list[dict]) -> list[dict]:
    return [
        {"series_id": row["series_id"], "name": row["name"], "score": row["score"], "status": row["status"]}
        for row in sorted(rows, key=lambda item: item["score"] if item["score"] is not None else -1, reverse=True)[:3]
    ]


def _top_tightening(rows: list[dict]) -> list[dict]:
    return [
        {"series_id": row["series_id"], "name": row["name"], "score": row["score"], "status": row["status"]}
        for row in sorted(rows, key=lambda item: item["score"] if item["score"] is not None else 101)[:3]
    ]


def _funding_state(value: float) -> str:
    if value >= 80:
        return "明显放水"
    if value >= 60:
        return "偏宽松"
    if value >= 45:
        return "中性"
    if value >= 30:
        return "偏收紧"
    return "明显抽水"


def _indicator_state(value: float | None) -> str:
    if value is None:
        return "当前缺失"
    if value >= 80:
        return "明显放水"
    if value >= 60:
        return "偏宽松"
    if value >= 45:
        return "中性"
    if value >= 30:
        return "偏收紧"
    return "明显抽水"


def _data_status(indicator: IndicatorDef, points: list[tuple[str, float]]) -> str:
    if not points:
        return "当前缺失"
    if indicator.frequency == "m":
        return "低频延后"
    return "可直接参考"


def _frequency_label(frequency: str) -> str:
    return {"d": "日频", "w": "周频", "m": "月频"}.get(frequency, frequency)


def _period_change(points: list[tuple[str, float]], periods: int) -> float | None:
    if len(points) <= periods:
        return None
    return round(points[-1][1] - points[-1 - periods][1], 4)


def _directional_score(points: list[tuple[str, float]], inverse: bool) -> list[tuple[str, float]]:
    if not inverse:
        return points
    return [(point_date, round(100.0 - value, 4)) for point_date, value in points]


def _rolling_percentile(points: list[tuple[str, float]], window: int) -> list[tuple[str, float]]:
    output: list[tuple[str, float]] = []
    for index, (point_date, point_value) in enumerate(points):
        start_index = max(0, index - window + 1)
        sample = [value for _, value in points[start_index : index + 1]]
        if not sample:
            continue
        rank = sum(1 for value in sample if value <= point_value)
        output.append((point_date, round(100.0 * rank / len(sample), 4)))
    return output


def _round_or_none(value: object) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, 4)


def _today_str() -> str:
    return datetime.now(timezone.utc).date().isoformat()
