from __future__ import annotations

import unittest

from src.server import _asset_cache_covers_range


class TestServerAssetCache(unittest.TestCase):
    def test_asset_cache_covers_recent_market_data_without_blocking_refresh(self):
        self.assertTrue(_asset_cache_covers_range("2016-05-02", "2026-05-08", "2016-05-02", "2026-05-11"))

    def test_asset_cache_does_not_cover_missing_history_or_stale_data(self):
        self.assertFalse(_asset_cache_covers_range("2021-05-11", "2026-05-08", "2016-05-02", "2026-05-11"))
        self.assertFalse(_asset_cache_covers_range("2016-05-02", "2026-04-30", "2016-05-02", "2026-05-11"))


if __name__ == "__main__":
    unittest.main()
