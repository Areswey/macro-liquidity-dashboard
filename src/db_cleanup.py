from __future__ import annotations

import sqlite3


def prune_series_meta(conn: sqlite3.Connection, active_series_ids: list[str]) -> None:
    if not active_series_ids:
        conn.execute("DELETE FROM series_meta;")
        return
    placeholders = ",".join(["?"] * len(active_series_ids))
    conn.execute(
        f"DELETE FROM series_meta WHERE series_id NOT IN ({placeholders});",
        active_series_ids,
    )


def prune_normalized_series(
    conn: sqlite3.Connection,
    active_series_ids: list[str],
    allowed_fields: list[str],
) -> None:
    if not active_series_ids:
        conn.execute("DELETE FROM normalized_series;")
        return
    series_placeholders = ",".join(["?"] * len(active_series_ids))
    params: list[str] = list(active_series_ids)
    if allowed_fields:
        field_placeholders = ",".join(["?"] * len(allowed_fields))
        params.extend(allowed_fields)
        conn.execute(
            f"""
            DELETE FROM normalized_series
            WHERE series_id NOT IN ({series_placeholders})
               OR field NOT IN ({field_placeholders});
            """,
            params,
        )
        return
    conn.execute(
        f"DELETE FROM normalized_series WHERE series_id NOT IN ({series_placeholders});",
        params,
    )


def prune_raw_series(conn: sqlite3.Connection, active_series_ids: list[str]) -> None:
    if not active_series_ids:
        conn.execute("DELETE FROM raw_series;")
        return
    placeholders = ",".join(["?"] * len(active_series_ids))
    conn.execute(
        f"DELETE FROM raw_series WHERE series_id NOT IN ({placeholders});",
        active_series_ids,
    )


def prune_revisions(conn: sqlite3.Connection, active_series_ids: list[str]) -> None:
    if not active_series_ids:
        conn.execute("DELETE FROM revisions;")
        return
    placeholders = ",".join(["?"] * len(active_series_ids))
    conn.execute(
        f"DELETE FROM revisions WHERE series_id NOT IN ({placeholders});",
        active_series_ids,
    )


def prune_source_runs(conn: sqlite3.Connection, active_source_names: list[str]) -> None:
    if not active_source_names:
        conn.execute("DELETE FROM source_runs;")
        return
    placeholders = ",".join(["?"] * len(active_source_names))
    conn.execute(
        f"DELETE FROM source_runs WHERE source_name NOT IN ({placeholders});",
        active_source_names,
    )
