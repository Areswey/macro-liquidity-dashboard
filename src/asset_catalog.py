from __future__ import annotations

from dataclasses import dataclass

from .catalog import IndicatorDef


@dataclass(frozen=True)
class AssetDef:
    asset_id: str
    name: str
    category: str
    source_name: str
    remote_id: str


ASSET_RELATION_ASSETS = [
    AssetDef("BTC", "BTC", "BTC", "Binance 现货 BTCUSDT", "BTCUSDT"),
    AssetDef("SP500", "美股指数（标普 500）", "美股指数", "FRED SP500", "SP500"),
]

ASSET_RELATION_START_DATES = {
    "BTC": "2017-08-17",
    "SP500": "2016-05-02",
}

ASSET_RELATION_PERIODS = [
    {"id": "d", "name": "日"},
    {"id": "w", "name": "周"},
    {"id": "m", "name": "月"},
]

INDICATOR_UNITS = {
    "BAMLH0A0HYM2": "%",
    "VIXCLS": "指数点",
}

EVENT_INDICATOR_IDS = {"EVENT_POLITICAL_CYCLE", "EVENT_FED_RATE_DECISION"}

EVENT_INDICATORS = [
    {
        "series_id": "EVENT_POLITICAL_CYCLE",
        "name": "美国政治周期",
        "frequency": "event",
        "unit": "时间点",
        "render_type": "event",
    },
    {
        "series_id": "EVENT_FED_RATE_DECISION",
        "name": "美联储加降息会议",
        "frequency": "event",
        "unit": "时间点",
        "render_type": "event",
    },
]

def asset_relation_start_date(asset_id: str) -> str:
    return ASSET_RELATION_START_DATES.get(asset_id, ASSET_RELATION_START_DATES["BTC"])


def asset_payload(asset: AssetDef) -> dict:
    return {
        "asset_id": asset.asset_id,
        "name": asset.name,
        "category": asset.category,
        "source_name": asset.source_name,
        "remote_id": asset.remote_id,
        "start_date": asset_relation_start_date(asset.asset_id),
        "unit": "收盘价",
    }


def indicator_payload(indicator: IndicatorDef) -> dict:
    return {
        "series_id": indicator.series_id,
        "name": indicator.name_zh,
        "frequency": indicator.frequency,
        "unit": indicator_unit(indicator),
        "render_type": "line",
    }


def event_indicator_payload(series_id: str) -> dict:
    for item in EVENT_INDICATORS:
        if item["series_id"] == series_id:
            return dict(item)
    return dict(EVENT_INDICATORS[0])


def filter_events_for_indicator(series_id: str, events: list) -> list:
    if series_id == "EVENT_FED_RATE_DECISION":
        return [event for event in events if event.kind in {"fed_hike", "fed_cut"}]
    if series_id == "EVENT_POLITICAL_CYCLE":
        return [event for event in events if event.kind == "political"]
    return []


def indicator_unit(indicator: IndicatorDef) -> str:
    return INDICATOR_UNITS.get(indicator.series_id, "原始值")
