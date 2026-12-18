from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.asset_relation import asset_relation_start_date, build_asset_relation_payload
from src.catalog import build_indicator_catalog
from src.config import AppConfig
from src.db import connect, init_db, upsert_asset_relation_prices, upsert_raw_points


def _test_config(tmp_dir: str) -> AppConfig:
    base_dir = Path(tmp_dir)
    return AppConfig(
        base_dir=base_dir,
        db_path=base_dir / "db.sqlite3",
        logs_dir=base_dir / "logs",
        start_date="2026-01-01",
        update_time_beijing="08:00",
        port=8787,
        indicator_catalog=build_indicator_catalog(),
    )


class TestAssetRelation(unittest.TestCase):
    def test_default_start_dates_follow_asset_data_sources(self):
        self.assertEqual(asset_relation_start_date("BTC"), "2017-08-17")
        self.assertEqual(asset_relation_start_date("SP500"), "2016-05-02")

    def test_payload_clamps_btc_before_exchange_start(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2017-08-16", 100), ("2017-08-17", 110), ("2017-08-18", 121)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2017-08-16", 4.0), ("2017-08-18", 5.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "BAMLH0A0HYM2", "d", "1900-01-01", "2017-08-18")

            self.assertEqual(payload["start"], "2017-08-17")
            self.assertEqual([item["date"] for item in payload["points"]], ["2017-08-17", "2017-08-18"])
            self.assertEqual([item["asset_return_pct"] for item in payload["points"]], [0.0, 10.0])

    def test_daily_relation_uses_asset_dates_and_keeps_latest_indicator_value(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-01-01", 100), ("2026-01-02", 110), ("2026-01-03", 121)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2026-01-01", 4.0), ("2026-01-03", 5.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "BAMLH0A0HYM2", "d", "2026-01-01", "2026-01-03")

            self.assertEqual(payload["status"], "可展示")
            self.assertEqual([item["date"] for item in payload["points"]], ["2026-01-01", "2026-01-02", "2026-01-03"])
            self.assertEqual([item["asset_return_pct"] for item in payload["points"]], [0.0, 10.0, 21.0])
            self.assertEqual([item["indicator_value"] for item in payload["points"]], [4.0, 4.0, 5.0])
            self.assertEqual([item["indicator_date"] for item in payload["points"]], ["2026-01-01", "2026-01-01", "2026-01-03"])

    def test_relation_can_carry_indicator_value_from_before_start(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-01-02", 100), ("2026-01-03", 110)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2025-12-31", 4.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "BAMLH0A0HYM2", "d", "2026-01-01", "2026-01-03")

            self.assertEqual(payload["status"], "可展示")
            self.assertEqual([item["date"] for item in payload["points"]], ["2026-01-02", "2026-01-03"])
            self.assertEqual([item["indicator_value"] for item in payload["points"]], [4.0, 4.0])
            self.assertEqual([item["indicator_date"] for item in payload["points"]], ["2025-12-31", "2025-12-31"])

    def test_weekly_relation_uses_last_valid_point_in_each_week(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-01-05", 100), ("2026-01-09", 120), ("2026-01-12", 150)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2026-01-06", 4.0), ("2026-01-09", 4.5), ("2026-01-12", 5.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "BAMLH0A0HYM2", "w", "2026-01-01", "2026-01-20")

            self.assertEqual([item["date"] for item in payload["points"]], ["2026-01-09", "2026-01-12"])
            self.assertEqual([item["asset_return_pct"] for item in payload["points"]], [0.0, 25.0])
            self.assertEqual([item["indicator_value"] for item in payload["points"]], [4.5, 5.0])

    def test_relation_returns_data_shortage_when_common_points_are_not_enough(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-01-01", 100)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2026-01-01", 4.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "BAMLH0A0HYM2", "d", "2026-01-01", "2026-01-03")

            self.assertEqual(payload["status"], "数据不足，暂不展示")
            self.assertEqual(payload["points"], [])

    def test_relation_marks_us_political_cycle_events(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2025-01-19", 100), ("2025-01-20", 105), ("2025-01-21", 110)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2025-01-19", 4.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "EVENT_POLITICAL_CYCLE", "d", "2025-01-19", "2025-01-21")

            event_types = {item["event_type"] for item in payload["event_markers"]}
            self.assertIn("us_presidential_inauguration", event_types)
            inauguration = next(item for item in payload["event_markers"] if item["event_type"] == "us_presidential_inauguration")
            self.assertEqual(inauguration["event_date"], "2025-01-20")
            self.assertEqual(inauguration["date"], "2025-01-20")

    def test_relation_marks_us_midterm_election_events(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-11-02", 100), ("2026-11-03", 105), ("2026-11-04", 110)])
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2026-11-02", 4.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "EVENT_POLITICAL_CYCLE", "d", "2026-11-02", "2026-11-04")

            event_types = {item["event_type"] for item in payload["event_markers"]}
            self.assertIn("us_midterm_election", event_types)
            midterm = next(item for item in payload["event_markers"] if item["event_type"] == "us_midterm_election")
            self.assertEqual(midterm["event_date"], "2026-11-03")
            self.assertEqual(midterm["date"], "2026-11-03")

    def test_political_cycle_is_selectable_as_standalone_indicator(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-11-02", 100), ("2026-11-03", 105), ("2026-11-04", 110)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "EVENT_POLITICAL_CYCLE", "d", "2026-11-02", "2026-11-04")

            selectable_ids = {item["series_id"] for item in payload["available_indicators"]}
            self.assertIn("EVENT_POLITICAL_CYCLE", selectable_ids)
            self.assertEqual(payload["indicator"]["series_id"], "EVENT_POLITICAL_CYCLE")
            self.assertEqual([item["indicator_value"] for item in payload["points"]], [0.0, -1.0, 0.0])
            self.assertEqual(payload["points"][1]["indicator_label"], "中期选举")
            self.assertTrue(payload["event_markers"])

    def test_vix_is_selectable_as_funding_indicator(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2026-01-01", 100), ("2026-01-02", 110)])
                upsert_raw_points(conn, "VIXCLS", [("2026-01-01", 15.0), ("2026-01-02", 16.0)])
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "VIXCLS", "d", "2026-01-01", "2026-01-02")

            selectable_ids = {item["series_id"] for item in payload["available_indicators"]}
            self.assertIn("VIXCLS", selectable_ids)
            self.assertEqual(payload["indicator"]["series_id"], "VIXCLS")
            self.assertEqual(payload["indicator"]["unit"], "指数点")
            self.assertEqual([item["indicator_value"] for item in payload["points"]], [15.0, 16.0])

    def test_relation_marks_fed_hike_and_cut_events(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(
                    conn,
                    "BTC",
                    [
                        ("2026-01-01", 100),
                        ("2026-01-02", 101),
                        ("2026-01-03", 102),
                        ("2026-01-04", 103),
                    ],
                )
                upsert_raw_points(conn, "BAMLH0A0HYM2", [("2026-01-01", 4.0)])
                upsert_raw_points(
                    conn,
                    "DFEDTARU",
                    [
                        ("2026-01-01", 4.25),
                        ("2026-01-02", 4.5),
                        ("2026-01-03", 4.5),
                        ("2026-01-04", 4.25),
                    ],
                )
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "EVENT_FED_RATE_DECISION", "d", "2026-01-01", "2026-01-04")

            event_types = [item["event_type"] for item in payload["event_markers"]]
            self.assertIn("fed_rate_hike", event_types)
            self.assertIn("fed_rate_cut", event_types)
            event_dates = {item["event_type"]: item["event_date"] for item in payload["event_markers"]}
            self.assertEqual(event_dates["fed_rate_hike"], "2026-01-02")
            self.assertEqual(event_dates["fed_rate_cut"], "2026-01-04")

    def test_fed_rate_decisions_are_selectable_as_standalone_indicator(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = _test_config(tmp_dir)
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(
                    conn,
                    "BTC",
                    [
                        ("2026-01-01", 100),
                        ("2026-01-02", 101),
                        ("2026-01-03", 102),
                        ("2026-01-04", 103),
                    ],
                )
                upsert_raw_points(
                    conn,
                    "DFEDTARU",
                    [
                        ("2026-01-01", 4.25),
                        ("2026-01-02", 4.5),
                        ("2026-01-03", 4.5),
                        ("2026-01-04", 4.25),
                    ],
                )
                conn.commit()

            payload = build_asset_relation_payload(cfg, "BTC", "EVENT_FED_RATE_DECISION", "d", "2026-01-01", "2026-01-04")

            selectable_ids = {item["series_id"] for item in payload["available_indicators"]}
            self.assertIn("EVENT_FED_RATE_DECISION", selectable_ids)
            self.assertEqual(payload["indicator"]["series_id"], "EVENT_FED_RATE_DECISION")
            self.assertEqual([item["indicator_value"] for item in payload["points"]], [0.0, 1.0, 0.0, -1.0])
            self.assertEqual(payload["points"][1]["indicator_label"], "加息")
            self.assertEqual(payload["points"][3]["indicator_label"], "降息")

if __name__ == "__main__":
    unittest.main()
