import sqlite3
import tempfile
import unittest
from pathlib import Path

from pti.storage import Database


class ScanFailureClassTests(unittest.TestCase):
    def test_finish_scan_run_persists_failure_class(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(Path(directory) / "state/intelligence.db")
            db.initialize()
            db.start_scan_run("run-1", "2026-10-24T00:00:00Z")
            db.finish_scan_run("run-1", "SCAN_NOT_EVALUATED", 3, 2,
                               "2026-10-24T00:01:00Z", 0, failure_class="RATE_LIMIT")
            with db._connect() as connection:
                row = connection.execute(
                    "SELECT status, failure_count, failure_class FROM scan_runs WHERE run_id='run-1'"
                ).fetchone()
            self.assertEqual(tuple(row), ("SCAN_NOT_EVALUATED", 2, "RATE_LIMIT"))

    def test_initialize_adds_failure_class_to_legacy_scan_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state/intelligence.db"
            path.parent.mkdir(parents=True)
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE scan_runs (run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, "
                "completed_at TEXT, status TEXT, request_count INTEGER NOT NULL DEFAULT 0, "
                "candidate_count INTEGER NOT NULL DEFAULT 0, failure_count INTEGER NOT NULL DEFAULT 0)"
            )
            connection.commit()
            connection.close()

            Database(path).initialize()
            connection = sqlite3.connect(path)
            columns = {row[1] for row in connection.execute("PRAGMA table_info(scan_runs)")}
            connection.close()
            self.assertIn("failure_class", columns)


if __name__ == "__main__":
    unittest.main()
