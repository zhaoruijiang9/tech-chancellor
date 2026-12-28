import json
import tempfile
import unittest
from pathlib import Path

from pti.heartbeat import beat, latest


class HeartbeatTests(unittest.TestCase):
    def test_beat_appends_flushed_records_and_latest_returns_last(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            beat(root, "STAGE_B_START", run_id="abc", packets=3)
            beat(root, "STAGE_B_PACKET", run_id="abc", packet="one.json")

            record = latest(root)
            self.assertEqual(record["stage"], "STAGE_B_PACKET")
            self.assertEqual(record["reason_code"], "HEARTBEAT")
            self.assertEqual(record["run_id"], "abc")
            self.assertEqual(record["packet"], "one.json")

            lines = (root / "state/background-runner.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["stage"], "STAGE_B_START")

    def test_latest_returns_none_without_journal(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(latest(directory))


if __name__ == "__main__":
    unittest.main()
