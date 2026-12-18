from __future__ import annotations

import sqlite3
from pathlib import Path


OBSOLETE_TABLES = [
    "asset_prices",
    "bubble_scores",
    "correlations",
    "regime_snapshots",
    "series_values",
]


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS series_meta (
              series_id TEXT PRIMARY KEY,
              source_name TEXT NOT NULL,
              source_kind TEXT NOT NULL,
              remote_id TEXT NOT NULL,
              name_zh TEXT NOT NULL,
              module TEXT NOT NULL,
              frequency TEXT NOT NULL,
              transform TEXT NOT NULL,
              fill TEXT NOT NULL,
              kind TEXT NOT NULL,
              enabled INTEGER NOT NULL,
              updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS raw_series (
              series_id TEXT NOT NULL,
              date TEXT NOT NULL,
              value REAL NOT NULL,
              PRIMARY KEY (series_id, date)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS normalized_series (
              series_id TEXT NOT NULL,
              date TEXT NOT NULL,
              field TEXT NOT NULL,
              value REAL NOT NULL,
              PRIMARY KEY (series_id, date, field)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS factor_scores (
              score_id TEXT NOT NULL,
              date TEXT NOT NULL,
              value REAL NOT NULL,
              coverage REAL NOT NULL,
              PRIMARY KEY (score_id, date)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS source_runs (
              run_id INTEGER PRIMARY KEY AUTOINCREMENT,
              source_name TEXT NOT NULL,
              started_at TEXT NOT NULL,
              finished_at TEXT NOT NULL,
              ok INTEGER NOT NULL,
              message TEXT NOT NULL,
              series_count INTEGER NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS revisions (
              series_id TEXT NOT NULL,
              date TEXT NOT NULL,
              raw_value REAL NOT NULL,
              versioned_at TEXT NOT NULL,
              PRIMARY KEY (series_id, date, versioned_at)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS asset_relation_prices (
              asset_id TEXT NOT NULL,
              date TEXT NOT NULL,
              close REAL NOT NULL,
              PRIMARY KEY (asset_id, date)
            );
            """
        )
        for table_name in OBSOLETE_TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {table_name};")
        conn.commit()
    finally:
        conn.close()
