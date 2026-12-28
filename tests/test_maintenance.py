import os
import tempfile
import time
import unittest
from pathlib import Path

from pti.maintenance import inventory


class MaintenanceInventoryTests(unittest.TestCase):
    def _age(self, path: Path, days: float) -> None:
        stamp = time.time() - days * 86400
        os.utime(path, (stamp, stamp))

    def test_inventory_reports_only_expired_entries_and_deletes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "state/activation_work/old-job"
            new = root / "state/activation_work/new-job"
            quarantine = root / "quarantine/old.zip"
            reports = root / "reports/old-run.json"
            for path in (old, new):
                path.mkdir(parents=True)
                (path / "source.txt").write_text("x" * 100, encoding="utf-8")
            quarantine.parent.mkdir(parents=True)
            quarantine.write_text("x" * 50, encoding="utf-8")
            reports.parent.mkdir(parents=True)
            reports.write_text("x" * 25, encoding="utf-8")
            self._age(old, 30)
            self._age(quarantine, 40)
            self._age(reports, 40)

            result = inventory(root)
            by_name = {item["name"]: item for item in result["categories"]}
            activation = by_name["activation_work"]
            self.assertEqual(activation["entries"], 2)
            self.assertEqual(activation["candidate_entries"], 1)
            self.assertEqual(activation["candidates"][0]["name"], "old-job")
            self.assertEqual(by_name["quarantine"]["candidate_entries"], 1)
            self.assertEqual(by_name["reports"]["candidate_entries"], 1)
            self.assertEqual(result["status"], "DRY_RUN")
            self.assertFalse(result["apply_supported"])
            self.assertEqual(old.joinpath("source.txt").read_text(encoding="utf-8"), "x" * 100)

    def test_inventory_handles_missing_roots(self):
        with tempfile.TemporaryDirectory() as directory:
            result = inventory(directory)
            self.assertEqual(result["candidate_entries"], 0)
            self.assertTrue(all(not item["present"] for item in result["categories"]))


if __name__ == "__main__":
    unittest.main()
