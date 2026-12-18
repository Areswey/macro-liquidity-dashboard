from __future__ import annotations

import sqlite3


def upsert_series_meta(
    conn: sqlite3.Connection,
    series_id: str,
    source_name: str,
    source_kind: str,
    remote_id: str,
    name_zh: str,
    module: str,
    frequency: str,
    transform: str,
    fill: str,
    kind: str,
    enabled: bool,
    updated_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO series_meta(
          series_id, source_name, source_kind, remote_id, name_zh, module,
          frequency, transform, fill, kind, enabled, updated_at
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(series_id) DO UPDATE SET
          source_name=excluded.source_name,
          source_kind=excluded.source_kind,
          remote_id=excluded.remote_id,
          name_zh=excluded.name_zh,
          module=excluded.module,
          frequency=excluded.frequency,
          transform=excluded.transform,
          fill=excluded.fill,
          kind=excluded.kind,
          enabled=excluded.enabled,
          updated_at=excluded.updated_at;
        """,
        (
            series_id,
            source_name,
            source_kind,
            remote_id,
            name_zh,
            module,
            frequency,
            transform,
            fill,
            kind,
            1 if enabled else 0,
            updated_at,
        ),
    )


def upsert_raw_points(conn: sqlite3.Connection, series_id: str, points: list[tuple[str, float]]) -> None:
    if not points:
        return
    conn.executemany(
        """
        INSERT INTO raw_series(series_id, date, value)
        VALUES(?,?,?)
        ON CONFLICT(series_id, date) DO UPDATE SET value=excluded.value;
        """,
        [(series_id, point_date, point_value) for point_date, point_value in points],
    )


def upsert_asset_relation_prices(conn: sqlite3.Connection, asset_id: str, points: list[tuple[str, float]]) -> None:
    if not points:
        return
    conn.executemany(
        """
        INSERT INTO asset_relation_prices(asset_id, date, close)
        VALUES(?,?,?)
        ON CONFLICT(asset_id, date) DO UPDATE SET close=excluded.close;
        """,
        [(asset_id, point_date, point_value) for point_date, point_value in points],
    )


def append_revisions(
    conn: sqlite3.Connection,
    series_id: str,
    points: list[tuple[str, float]],
    versioned_at: str,
) -> None:
    if not points:
        return
    existing_rows = conn.execute(
        """
        SELECT date, value
        FROM raw_series
        WHERE series_id = ?;
        """,
        (series_id,),
    ).fetchall()
    existing = {str(row["date"]): float(row["value"]) for row in existing_rows}
    changed_rows: list[tuple[str, str, float, str]] = []
    for point_date, point_value in points:
        old_value = existing.get(point_date)
        if old_value is None or abs(old_value - point_value) < 1e-12:
            continue
        changed_rows.append((series_id, point_date, old_value, versioned_at))
    if not changed_rows:
        return
    conn.executemany(
        """
        INSERT OR IGNORE INTO revisions(series_id, date, raw_value, versioned_at)
        VALUES(?,?,?,?);
        """,
        changed_rows,
    )


def replace_normalized_fields(
    conn: sqlite3.Connection,
    series_id: str,
    field: str,
    points: list[tuple[str, float]],
) -> None:
    conn.execute(
        "DELETE FROM normalized_series WHERE series_id = ? AND field = ?;",
        (series_id, field),
    )
    if not points:
        return
    conn.executemany(
        """
        INSERT INTO normalized_series(series_id, date, field, value)
        VALUES(?,?,?,?);
        """,
        [(series_id, point_date, field, point_value) for point_date, point_value in points],
    )


def replace_scores(conn: sqlite3.Connection, scores: list[tuple[str, str, float, float]]) -> None:
    conn.execute("DELETE FROM factor_scores;")
    if not scores:
        return
    conn.executemany(
        """
        INSERT INTO factor_scores(score_id, date, value, coverage)
        VALUES(?,?,?,?);
        """,
        scores,
    )


def insert_source_run(
    conn: sqlite3.Connection,
    source_name: str,
    started_at: str,
    finished_at: str,
    ok: bool,
    message: str,
    series_count: int,
) -> None:
    conn.execute(
        """
        INSERT INTO source_runs(source_name, started_at, finished_at, ok, message, series_count)
        VALUES(?,?,?,?,?,?);
        """,
        (source_name, started_at, finished_at, 1 if ok else 0, message, series_count),
    )
