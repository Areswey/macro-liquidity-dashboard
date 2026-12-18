from __future__ import annotations

import unittest

import tempfile
from pathlib import Path
from unittest.mock import patch

from src.catalog import build_indicator_catalog
from src.config import AppConfig
from src.db import connect, fetch_asset_relation_prices, init_db, upsert_asset_relation_prices
from src.fetch import (
    _http_get_text,
    _parse_binance_klines,
    _parse_fred_csv,
    refresh_asset_relation_asset,
    update_all,
)


class TestFetchHelpers(unittest.TestCase):
    def test_parse_fred_csv_keeps_missing_values_as_none(self):
        csv_text = "\n".join(
            [
                "observation_date,BAMLH0A0HYM2",
                "2026-01-01,4.20",
                "2026-01-02,.",
                "2026-01-03,4.15",
            ]
        )
        self.assertEqual(
            _parse_fred_csv(csv_text, "BAMLH0A0HYM2"),
            [("2026-01-01", 4.2), ("2026-01-02", None), ("2026-01-03", 4.15)],
        )

    def test_parse_binance_klines_keeps_close_price(self):
        rows = [
            [1767225600000, "100", "110", "90", "105.5"],
            [1767312000000, "105.5", "112", "101", "110.25"],
        ]
        self.assertEqual(
            _parse_binance_klines(rows),
            [("2026-01-01", 105.5), ("2026-01-02", 110.25)],
        )

    def test_http_get_text_falls_back_to_curl_when_python_request_fails(self):
        class DummyResult:
            returncode = 0
            stdout = b"ok"
            stderr = b""

        with patch("urllib.request.urlopen", side_effect=OSError("dns failed")):
            with patch("subprocess.run", return_value=DummyResult()) as run:
                self.assertEqual(_http_get_text("https://api.binance.com/api/v3/time"), "ok")
        self.assertEqual(run.call_args[0][0][0], "curl")

    def test_update_all_records_support_source_failures(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            cfg = AppConfig(
                base_dir=base_dir,
                db_path=base_dir / "db.sqlite3",
                logs_dir=base_dir / "logs",
                start_date="2026-01-01",
                update_time_beijing="08:00",
                port=8787,
                indicator_catalog=build_indicator_catalog(),
            )
            init_db(cfg.db_path)

            def fake_fred(series_id, start, end):
                if series_id == "DFEDTAR":
                    raise RuntimeError("rate missing")
                return [("2026-01-01", 1.0), ("2026-01-02", 1.2)]

            with patch("src.fetch._fred_observations", side_effect=fake_fred):
                with patch("src.fetch._update_asset_relation_prices"):
                    with patch("src.fetch.refresh_analytics"):
                        results = update_all(cfg)

            self.assertFalse(next(item for item in results if item.series_id == "DFEDTAR").ok)
            with connect(cfg.db_path) as conn:
                row = conn.execute(
                    "SELECT ok, message, series_count FROM source_runs ORDER BY run_id DESC LIMIT 1;"
                ).fetchone()
            self.assertEqual(row["ok"], 0)
            self.assertIn("DFEDTAR:rate missing", row["message"])
            self.assertEqual(row["series_count"], 4)

    def test_refresh_backfills_when_requested_start_is_before_cached_data(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            cfg = AppConfig(
                base_dir=base_dir,
                db_path=base_dir / "db.sqlite3",
                logs_dir=base_dir / "logs",
                start_date="2000-01-01",
                update_time_beijing="08:00",
                port=8787,
                indicator_catalog=build_indicator_catalog(),
            )
            init_db(cfg.db_path)
            with connect(cfg.db_path) as conn:
                upsert_asset_relation_prices(conn, "BTC", [("2021-05-11", 50000), ("2021-05-12", 51000)])
                conn.commit()

            with patch("src.fetch._asset_relation_points", return_value=[("2017-08-17", 100), ("2017-08-18", 110)]) as fetch_points:
                written = refresh_asset_relation_asset(cfg, "BTC", "2017-08-17", "2026-05-11", timeout_s=8)

            self.assertEqual(written, 2)
            self.assertEqual(fetch_points.call_args.args[1], "2017-08-17")
            with connect(cfg.db_path) as conn:
                dates = [item[0] for item in fetch_asset_relation_prices(conn, "BTC", "2017-08-17", "2021-05-12")]
            self.assertEqual(dates, ["2017-08-17", "2017-08-18", "2021-05-11", "2021-05-12"])


if __name__ == "__main__":
    unittest.main()
