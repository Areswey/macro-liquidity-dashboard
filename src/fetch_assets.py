from __future__ import annotations

import json
import time
import urllib.parse
from datetime import date, datetime, timezone

from .asset_catalog import AssetDef, asset_relation_start_date
from .fetch_fred import _fred_observations, _http_get_text


def _asset_relation_points(asset: AssetDef, start: str, end: str, timeout_s: int = 30) -> list[tuple[str, float]]:
    start = max(start, asset_relation_start_date(asset.asset_id))
    if asset.asset_id == "BTC":
        return _binance_daily_closes(asset.remote_id, start, end, timeout_s=timeout_s)
    if asset.asset_id == "SP500":
        observations = _fred_observations(asset.remote_id, start, end, timeout_s=timeout_s)
        return [(point_date, value) for point_date, value in observations if value is not None]
    return []


def _binance_daily_closes(symbol: str, start: str, end: str, timeout_s: int = 30) -> list[tuple[str, float]]:
    start_ms = _date_to_ms(start)
    end_ms = _date_to_ms(end) + 24 * 60 * 60 * 1000 - 1
    output: list[tuple[str, float]] = []
    while start_ms <= end_ms:
        params = {
            "symbol": symbol,
            "interval": "1d",
            "startTime": str(start_ms),
            "endTime": str(end_ms),
            "limit": "1000",
        }
        url = "https://api.binance.com/api/v3/klines?" + urllib.parse.urlencode(params)
        payload = json.loads(_http_get_text(url, timeout_s=timeout_s))
        if not isinstance(payload, list) or not payload:
            break
        output.extend(_parse_binance_klines(payload))
        last_open_ms = int(payload[-1][0])
        next_start_ms = last_open_ms + 24 * 60 * 60 * 1000
        if next_start_ms <= start_ms:
            break
        start_ms = next_start_ms
        time.sleep(0.05)
    return output


def _parse_binance_klines(rows: list) -> list[tuple[str, float]]:
    output: list[tuple[str, float]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            continue
        try:
            point_date = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc).date().isoformat()
            output.append((point_date, float(row[4])))
        except (TypeError, ValueError):
            continue
    return output


def _date_to_ms(value: str) -> int:
    return int(datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc).timestamp() * 1000)
