from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IndicatorDef:
    series_id: str
    name_zh: str
    module: str
    source_name: str
    source_kind: str
    remote_id: str
    frequency: str
    transform: str
    fill: str
    kind: str
    score_inverse: bool
    enabled: bool = True


def _indicator(
    series_id: str,
    name_zh: str,
    remote_id: str,
    frequency: str,
    score_inverse: bool,
) -> IndicatorDef:
    return IndicatorDef(
        series_id=series_id,
        name_zh=name_zh,
        module="funding",
        source_name="FRED",
        source_kind="fred",
        remote_id=remote_id,
        frequency=frequency,
        transform="raw",
        fill="raw",
        kind="macro",
        score_inverse=score_inverse,
    )


def build_indicator_catalog() -> list[IndicatorDef]:
    return [
        _indicator("BAMLH0A0HYM2", "高收益债利差", "BAMLH0A0HYM2", "d", True),
        _indicator("VIXCLS", "美股 VIX", "VIXCLS", "d", True),
    ]


FUNDING_INDICATOR_IDS = [item.series_id for item in build_indicator_catalog()]
FED_RATE_EVENT_SOURCE_IDS = ["DFEDTAR", "DFEDTARU"]
SUPPORT_SERIES_IDS = FED_RATE_EVENT_SOURCE_IDS[:]
