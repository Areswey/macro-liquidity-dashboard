from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class SeriesLatest:
    series_id: str
    latest_date: str | None


def get_latest_dates(conn: sqlite3.Connection, series_ids: list[str]) -> list[SeriesLatest]:
    if not series_ids:
        return []
    placeholders = ",".join(["?"] * len(series_ids))
    rows = conn.execute(
        f"""
        SELECT series_id, MAX(date) AS latest_date
        FROM raw_series
        WHERE series_id IN ({placeholders})
        GROUP BY series_id;
        """,
        series_ids,
    ).fetchall()
    latest_by_id = {str(row["series_id"]): row["latest_date"] for row in rows}
    return [SeriesLatest(series_id, latest_by_id.get(series_id)) for series_id in series_ids]


def get_asset_relation_latest_dates(conn: sqlite3.Connection, asset_ids: list[str]) -> list[SeriesLatest]:
    if not asset_ids:
        return []
    placeholders = ",".join(["?"] * len(asset_ids))
    rows = conn.execute(
        f"""
        SELECT asset_id, MAX(date) AS latest_date
        FROM asset_relation_prices
        WHERE asset_id IN ({placeholders})
        GROUP BY asset_id;
        """,
        asset_ids,
    ).fetchall()
    latest_by_id = {str(row["asset_id"]): row["latest_date"] for row in rows}
    return [SeriesLatest(asset_id, latest_by_id.get(asset_id)) for asset_id in asset_ids]


def get_asset_relation_date_bounds(conn: sqlite3.Connection, asset_id: str) -> tuple[str | None, str | None]:
    row = conn.execute(
        """
        SELECT MIN(date) AS first_date, MAX(date) AS latest_date
        FROM asset_relation_prices
        WHERE asset_id = ?;
        """,
        (asset_id,),
    ).fetchone()
    if row is None:
        return None, None
    return row["first_date"], row["latest_date"]


def fetch_points(
    conn: sqlite3.Connection,
    series_id: str,
    start: str,
    end: str,
) -> list[tuple[str, float]]:
    rows = conn.execute(
        """
        SELECT date, value
        FROM raw_series
        WHERE series_id = ?
          AND date >= ?
          AND date <= ?
        ORDER BY date ASC;
        """,
        (series_id, start, end),
    ).fetchall()
    return [(str(row["date"]), float(row["value"])) for row in rows]


def fetch_points_with_previous(
    conn: sqlite3.Connection,
    series_id: str,
    start: str,
    end: str,
) -> list[tuple[str, float]]:
    rows = conn.execute(
        """
        SELECT date, value
        FROM raw_series
        WHERE series_id = ?
          AND date <= ?
          AND (
            date >= ?
            OR date = (
              SELECT MAX(date)
              FROM raw_series
              WHERE series_id = ?
                AND date < ?
            )
          )
        ORDER BY date ASC;
        """,
        (series_id, end, start, series_id, start),
    ).fetchall()
    return [(str(row["date"]), float(row["value"])) for row in rows]


def fetch_asset_relation_prices(
    conn: sqlite3.Connection,
    asset_id: str,
    start: str,
    end: str,
) -> list[tuple[str, float]]:
    rows = conn.execute(
        """
        SELECT date, close
        FROM asset_relation_prices
        WHERE asset_id = ?
          AND date >= ?
          AND date <= ?
        ORDER BY date ASC;
        """,
        (asset_id, start, end),
    ).fetchall()
    return [(str(row["date"]), float(row["close"])) for row in rows]


def fetch_normalized(
    conn: sqlite3.Connection,
    series_id: str,
    field: str,
    start: str,
    end: str,
) -> list[tuple[str, float]]:
    rows = conn.execute(
        """
        SELECT date, value
        FROM normalized_series
        WHERE series_id = ?
          AND field = ?
          AND date >= ?
          AND date <= ?
        ORDER BY date ASC;
        """,
        (series_id, field, start, end),
    ).fetchall()
    return [(str(row["date"]), float(row["value"])) for row in rows]


def fetch_meta(conn: sqlite3.Connection) -> dict[str, dict[str, str]]:
    rows = conn.execute("SELECT * FROM series_meta;").fetchall()
    output: dict[str, dict[str, str]] = {}
    for row in rows:
        output[str(row["series_id"])] = {key: str(row[key]) for key in row.keys()}
    return output


def fetch_latest_scores(conn: sqlite3.Connection) -> dict[str, dict[str, float | str]]:
    rows = conn.execute(
        """
        SELECT score_id, date, value, coverage
        FROM factor_scores
        ORDER BY score_id, date DESC;
        """
    ).fetchall()
    output: dict[str, dict[str, float | str]] = {}
    for row in rows:
        score_id = str(row["score_id"])
        if score_id in output:
            continue
        output[score_id] = {
            "date": str(row["date"]),
            "value": float(row["value"]),
            "coverage": float(row["coverage"]),
        }
    return output
