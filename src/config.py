from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .catalog import IndicatorDef, build_indicator_catalog


@dataclass(frozen=True)
class AppConfig:
    base_dir: Path
    db_path: Path
    logs_dir: Path
    start_date: str
    update_time_beijing: str
    port: int
    indicator_catalog: list[IndicatorDef]


def load_config(base_dir: Path) -> AppConfig:
    cfg_path = base_dir / "config.json"
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    data_dir = base_dir / "data"
    logs_dir = base_dir / "logs"
    catalog = build_indicator_catalog()
    return AppConfig(
        base_dir=base_dir,
        db_path=data_dir / "db.sqlite3",
        logs_dir=logs_dir,
        start_date=str(raw.get("start_date", "2000-01-01")).strip(),
        update_time_beijing=str(raw.get("update_time_beijing", "08:00")).strip(),
        port=int(raw.get("port", 8787)),
        indicator_catalog=catalog,
    )
