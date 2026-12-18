from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from .analytics import refresh_analytics
from .asset_catalog import ASSET_RELATION_ASSETS, asset_relation_start_date
from .catalog import FED_RATE_EVENT_SOURCE_IDS, IndicatorDef
from .config import AppConfig
from .db import (
    append_revisions,
    connect,
    get_asset_relation_date_bounds,
    get_asset_relation_latest_dates,
    get_latest_dates,
    init_db,
    insert_source_run,
    upsert_asset_relation_prices,
    upsert_raw_points,
    upsert_series_meta,
)
from .fetch_assets import _asset_relation_points, _parse_binance_klines
from .fetch_fred import _fred_observations, _http_get_text, _parse_fred_csv


@dataclass(frozen=True)
class FetchResult:
    series_id: str
    points_written: int
    updated_at: str
    ok: bool
    message: str


FED_RATE_EVENT_META = {
    "DFEDTAR": ("FRED", "fred", "DFEDTAR", "美联储目标利率", "event", "d", "raw", "raw", "event", True),
    "DFEDTARU": ("FRED", "fred", "DFEDTARU", "美联储目标利率上限", "event", "d", "raw", "raw", "event", True),
}


def update_all(cfg: AppConfig) -> list[FetchResult]:
    init_db(cfg.db_path)
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    today = datetime.now(timezone.utc).date().isoformat()
    catalog = [item for item in cfg.indicator_catalog if item.enabled]
    with connect(cfg.db_path) as conn:
        latest_dates = {
            item.series_id: item.latest_date
            for item in get_latest_dates(conn, [indicator.series_id for indicator in catalog])
        }

    results: list[FetchResult] = []
    for indicator in catalog:
        try:
            start = _series_start_date(cfg.start_date, latest_dates.get(indicator.series_id))
            observations = _fred_observations(indicator.remote_id, start, today)
            points = [(point_date, value) for point_date, value in observations if value is not None]
            results.append(_write_indicator_points(cfg, indicator, points, started_at))
            time.sleep(0.15)
        except Exception as exc:
            results.append(FetchResult(indicator.series_id, 0, started_at, False, str(exc)))
    results.extend(_fetch_support_sources(cfg, started_at, today, FED_RATE_EVENT_SOURCE_IDS))

    failure_messages = [f"{item.series_id}:{item.message}" for item in results if not item.ok]
    ok = not failure_messages
    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect(cfg.db_path) as conn:
        insert_source_run(conn, "fred", started_at, finished_at, ok, "OK" if ok else " | ".join(failure_messages[:5]), len(results))
        conn.commit()
    _update_asset_relation_prices(cfg)
    refresh_analytics(cfg)
    return results


def refresh_asset_relation_asset(cfg: AppConfig, asset_id: str, start: str, end: str, timeout_s: int = 8) -> int:
    assets = {asset.asset_id: asset for asset in ASSET_RELATION_ASSETS}
    asset = assets.get(asset_id)
    if asset is None:
        return 0
    with connect(cfg.db_path) as conn:
        first_date, latest_date = get_asset_relation_date_bounds(conn, asset.asset_id)
    requested_start = max(start, asset_relation_start_date(asset.asset_id))
    if first_date is None or requested_start < first_date:
        fetch_start = requested_start
    else:
        fetch_start = _series_start_date(requested_start, latest_date)
    points = _asset_relation_points(asset, fetch_start, end, timeout_s=timeout_s)
    with connect(cfg.db_path) as conn:
        upsert_asset_relation_prices(conn, asset.asset_id, points)
        conn.commit()
    return len(points)


def _fetch_support_sources(cfg: AppConfig, started_at: str, today: str, series_ids: list[str]) -> list[FetchResult]:
    with connect(cfg.db_path) as conn:
        latest_dates = {
            item.series_id: item.latest_date
            for item in get_latest_dates(conn, series_ids)
        }
    results: list[FetchResult] = []
    for series_id in series_ids:
        try:
            start = _series_start_date(cfg.start_date, latest_dates.get(series_id))
            observations = _fred_observations(series_id, start, today)
            points = [(point_date, value) for point_date, value in observations if value is not None]
            meta = FED_RATE_EVENT_META[series_id]
            with connect(cfg.db_path) as conn:
                upsert_series_meta(conn, series_id, *meta, started_at)
                append_revisions(conn, series_id, points, started_at)
                upsert_raw_points(conn, series_id, points)
                conn.commit()
            results.append(FetchResult(series_id, len(points), started_at, True, "OK"))
            time.sleep(0.15)
        except Exception as exc:
            results.append(FetchResult(series_id, 0, started_at, False, str(exc)))
    return results


def _write_indicator_points(
    cfg: AppConfig,
    indicator: IndicatorDef,
    points: list[tuple[str, float]],
    versioned_at: str,
) -> FetchResult:
    with connect(cfg.db_path) as conn:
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
            versioned_at,
        )
        append_revisions(conn, indicator.series_id, points, versioned_at)
        upsert_raw_points(conn, indicator.series_id, points)
        conn.commit()
    return FetchResult(indicator.series_id, len(points), versioned_at, True, "OK")


def _series_start_date(default_start: str, latest_date: str | None) -> str:
    if latest_date is None:
        return default_start
    return (date.fromisoformat(latest_date) - timedelta(days=10)).isoformat()


def _update_asset_relation_prices(cfg: AppConfig) -> None:
    today = datetime.now(timezone.utc).date().isoformat()
    with connect(cfg.db_path) as conn:
        latest_dates = {
            item.series_id: item.latest_date
            for item in get_asset_relation_latest_dates(conn, [asset.asset_id for asset in ASSET_RELATION_ASSETS])
        }
    for asset in ASSET_RELATION_ASSETS:
        try:
            default_start = max(cfg.start_date, asset_relation_start_date(asset.asset_id))
            start = _series_start_date(default_start, latest_dates.get(asset.asset_id))
            points = _asset_relation_points(asset, start, today)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, asset.asset_id, points)
                conn.commit()
            time.sleep(0.15)
        except Exception:
            continue
