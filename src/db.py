from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .db_cleanup import (
    prune_normalized_series,
    prune_raw_series,
    prune_revisions,
    prune_series_meta,
    prune_source_runs,
)
from .db_read import (
    SeriesLatest,
    fetch_asset_relation_prices,
    fetch_latest_scores,
    fetch_meta,
    fetch_normalized,
    fetch_points,
    fetch_points_with_previous,
    get_asset_relation_date_bounds,
    get_asset_relation_latest_dates,
    get_latest_dates,
)
from .db_schema import OBSOLETE_TABLES, init_db
from .db_write import (
    append_revisions,
    insert_source_run,
    replace_normalized_fields,
    replace_scores,
    upsert_asset_relation_prices,
    upsert_raw_points,
    upsert_series_meta,
)


@contextmanager
def connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        yield conn
    finally:
        conn.close()
