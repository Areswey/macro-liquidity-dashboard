from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from src.analytics import FUNDING_SCORE_ID, build_dashboard_payload, refresh_analytics
from src.catalog import FUNDING_INDICATOR_IDS, SUPPORT_SERIES_IDS, build_indicator_catalog
from src.config import AppConfig
from src.db import connect, fetch_latest_scores, init_db, upsert_raw_points, upsert_series_meta


def make_config(base_dir: Path) -> AppConfig:
    data_dir = base_dir / "data"
    logs_dir = base_dir / "logs"
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    return AppConfig(
        base_dir=base_dir,
        db_path=data_dir / "db.sqlite3",
        logs_dir=logs_dir,
        start_date="2020-01-01",
        update_time_beijing="08:00",
        port=8787,
        indicator_catalog=build_indicator_catalog(),
    )


class TestAnalytics(unittest.TestCase):
    def test_refresh_analytics_outputs_single_funding_score(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = make_config(Path(tmp_dir))
            init_db(cfg.db_path)
            start = date.today() - timedelta(days=90 * 7)
            with connect(cfg.db_path) as conn:
                for index, indicator in enumerate(cfg.indicator_catalog):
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
                        "2026-05-03T00:00:00+00:00",
                    )
                    points = []
                    for week in range(90):
                        value = 100 + index * 2 + week
                        if indicator.score_inverse:
                            value = 200 - index * 2 - week
                        points.append(((start + timedelta(days=week * 7)).isoformat(), float(value)))
                    upsert_raw_points(conn, indicator.series_id, points)
                upsert_series_meta(
                    conn,
                    "OLD_SERIES",
                    "旧来源",
                    "legacy",
                    "OLD_SERIES",
                    "旧指标",
                    "legacy",
                    "d",
                    "raw",
                    "raw",
                    "macro",
                    True,
                    "2026-05-03T00:00:00+00:00",
                )
                conn.executemany(
                    "INSERT INTO normalized_series(series_id, date, field, value) VALUES(?,?,?,?);",
                    [
                        ("OLD_SERIES", "2026-01-01", "zscore", 1.0),
                        (cfg.indicator_catalog[0].series_id, "2026-01-01", "zscore", 1.0),
                    ],
                )
                upsert_raw_points(conn, "OLD_SERIES", [("2026-01-01", 1.0)])
                upsert_series_meta(
                    conn,
                    SUPPORT_SERIES_IDS[0],
                    "FRED",
                    "fred",
                    SUPPORT_SERIES_IDS[0],
                    "美联储目标利率",
                    "event",
                    "d",
                    "raw",
                    "raw",
                    "event",
                    True,
                    "2026-05-03T00:00:00+00:00",
                )
                upsert_raw_points(conn, SUPPORT_SERIES_IDS[0], [("2026-01-01", 4.25), ("2026-01-02", 4.5)])
                conn.execute(
                    "INSERT INTO revisions(series_id, date, raw_value, versioned_at) VALUES(?,?,?,?);",
                    ("OLD_SERIES", "2026-01-01", 1.0, "2026-05-03T00:00:00+00:00"),
                )
                conn.executemany(
                    """
                    INSERT INTO source_runs(source_name, started_at, finished_at, ok, message, series_count)
                    VALUES(?,?,?,?,?,?);
                    """,
                    [
                        ("manual", "2026-05-03T00:00:00+00:00", "2026-05-03T00:00:01+00:00", 1, "old", 1),
                        ("fred", "2026-05-03T00:00:00+00:00", "2026-05-03T00:00:01+00:00", 1, "ok", 2),
                    ],
                )
                conn.commit()

            refresh_analytics(cfg)
            dashboard = build_dashboard_payload(cfg)

            with connect(cfg.db_path) as conn:
                latest_scores = fetch_latest_scores(conn)

            self.assertIn(FUNDING_SCORE_ID, latest_scores)
            self.assertEqual(len(dashboard["indicators"]), 2)
            self.assertEqual(dashboard["valid_count"], 2)
            self.assertIn(dashboard["state"], {"明显放水", "偏宽松", "中性", "偏收紧", "明显抽水"})
            self.assertEqual(len(dashboard["top_easing"]), 2)
            self.assertEqual(len(dashboard["top_tightening"]), 2)
            self.assertEqual(set(latest_scores), {FUNDING_SCORE_ID})
            with connect(cfg.db_path) as conn:
                fields = [
                    str(row["field"])
                    for row in conn.execute("SELECT DISTINCT field FROM normalized_series ORDER BY field;").fetchall()
                ]
                meta_ids = [
                    str(row["series_id"])
                    for row in conn.execute("SELECT series_id FROM series_meta ORDER BY series_id;").fetchall()
                ]
                raw_ids = [
                    str(row["series_id"])
                    for row in conn.execute("SELECT DISTINCT series_id FROM raw_series ORDER BY series_id;").fetchall()
                ]
                revision_ids = [
                    str(row["series_id"])
                    for row in conn.execute("SELECT DISTINCT series_id FROM revisions ORDER BY series_id;").fetchall()
                ]
                source_names = [
                    str(row["source_name"])
                    for row in conn.execute("SELECT DISTINCT source_name FROM source_runs ORDER BY source_name;").fetchall()
                ]
            self.assertEqual(fields, ["base", "funding_score"])
            self.assertEqual(meta_ids, sorted(FUNDING_INDICATOR_IDS + [SUPPORT_SERIES_IDS[0]]))
            self.assertEqual(raw_ids, sorted(FUNDING_INDICATOR_IDS + [SUPPORT_SERIES_IDS[0]]))
            self.assertEqual(revision_ids, [])
            self.assertEqual(source_names, ["fred"])

    def test_dashboard_refuses_to_judge_without_indicator_data(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = make_config(Path(tmp_dir))
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                conn.commit()

            refresh_analytics(cfg)
            dashboard = build_dashboard_payload(cfg)

            self.assertEqual(dashboard["state"], "数据不足")
            self.assertIsNone(dashboard["score"])
            self.assertEqual(dashboard["top_easing"], [])
            self.assertEqual(dashboard["top_tightening"], [])
            self.assertIn("数据不足", dashboard["summary"])


if __name__ == "__main__":
    unittest.main()
