import unittest

from src.catalog import FUNDING_INDICATOR_IDS, build_indicator_catalog


class TestCatalog(unittest.TestCase):
    def test_catalog_keeps_only_active_funding_indicators(self):
        catalog = build_indicator_catalog()
        self.assertEqual(len(catalog), 2)
        self.assertEqual(FUNDING_INDICATOR_IDS, ["BAMLH0A0HYM2", "VIXCLS"])

    def test_catalog_ids_and_frequencies_match_plan(self):
        catalog = build_indicator_catalog()
        self.assertEqual(
            [(item.series_id, item.frequency) for item in catalog],
            [("BAMLH0A0HYM2", "d"), ("VIXCLS", "d")],
        )

    def test_catalog_uses_only_automatic_fred_sources(self):
        for item in build_indicator_catalog():
            self.assertEqual(item.source_kind, "fred")
            self.assertEqual(item.kind, "macro")


if __name__ == "__main__":
    unittest.main()
