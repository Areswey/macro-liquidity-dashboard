from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.db import OBSOLETE_TABLES, init_db


class TestDatabaseCleanup(unittest.TestCase):
    def test_init_db_drops_obsolete_tables(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "db.sqlite3"
            init_db(db_path)
            conn = sqlite3.connect(db_path)
            try:
                for table_name in OBSOLETE_TABLES:
                    conn.execute(f"CREATE TABLE {table_name}(id INTEGER);")
                conn.commit()
            finally:
                conn.close()

            init_db(db_path)

            conn = sqlite3.connect(db_path)
            try:
                tables = {
                    str(row[0])
                    for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table';").fetchall()
                }
            finally:
                conn.close()
            self.assertTrue(set(OBSOLETE_TABLES).isdisjoint(tables))
            self.assertIn("asset_relation_prices", tables)


if __name__ == "__main__":
    unittest.main()
