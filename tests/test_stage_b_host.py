import json
import tempfile
import unittest
from pathlib import Path

from pti.chancellor_contract import REQUIRED_FIELDS
from pti.models import RepositoryRecord
from pti.stage_b import run_stage_b
from pti.storage import Database


def decision():
    value = {field: "Bounded host review evidence" for field in REQUIRED_FIELDS}
    value.update(ACTION="WATCH", BEST_ROUTE="AI_AGENT")
    return value


class HostStageBTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "chancellor_pending").mkdir()
        (self.root / "config").mkdir()
        (self.root / "config/chancellor_decision.schema.json").write_text("{}", encoding="utf-8")
        (self.root / "config/stage_b.local.json").write_text('{"reviewer":"HOST"}', encoding="utf-8")
        Database(self.root / "state/intelligence.db").initialize()
        db = Database(self.root / "state/intelligence.db")
        db.upsert_repository(RepositoryRecord(1, "example/project-1", "https://github.com/example/project-1"))
        self.packet = self.root / "chancellor_pending/1.json"
        self.packet.write_text(json.dumps({
            "repository_identity": {"github_repository_id": 1,
                                    "canonical_owner_repo": "example/project-1",
                                    "url": "https://github.com/example/project-1"},
            "scan_run_id": "scan", "status": "PENDING_CODEX_REVIEW",
        }), encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def test_host_mode_requests_then_consumes_a_decision(self):
        first = run_stage_b(self.root, limit=1)
        self.assertEqual(first["status"], "CHANCELLOR_HOST_REVIEW_REQUIRED")
        self.assertEqual(len(first["host_reviews"]), 1)
        self.assertTrue(self.packet.is_file())
        request = self.root / "state/host-review/requests/1.json"
        self.assertTrue(request.is_file())
        state = Database(self.root / "state/intelligence.db")
        with state._connect() as connection:
            row = connection.execute(
                "SELECT state, attempt_count FROM stage_b_packet_state WHERE packet_name='1.json'"
            ).fetchone()
        self.assertEqual(tuple(row), ("AWAITING_HOST_REVIEW", 0))

        decision_path = self.root / "state/host-review/decisions/1.json"
        decision_path.parent.mkdir(parents=True)
        decision_path.write_text(json.dumps(decision()), encoding="utf-8")
        second = run_stage_b(self.root, limit=1)
        self.assertEqual(second["processed"], 1)
        self.assertTrue((self.root / "chancellor_pending/1.processed.json").is_file())
        self.assertTrue((self.root / "state/host-review/ledger.jsonl").is_file())


    def test_waiting_does_not_monopolize_slots_and_answer_beats_new_work(self):
        db = Database(self.root / "state/intelligence.db")
        for number in (2, 3):
            name = f"example/project-{number}"
            db.upsert_repository(RepositoryRecord(number, name, "https://github.com/" + name))
            packet = json.loads(self.packet.read_text(encoding="utf-8"))
            packet["repository_identity"].update(github_repository_id=number,
                                                  canonical_owner_repo=name, url="https://github.com/" + name)
            self.packet.with_name(f"{number}.json").write_text(json.dumps(packet), encoding="utf-8")
        first = run_stage_b(self.root, limit=1)
        second = run_stage_b(self.root, limit=1)
        self.assertEqual(first["host_reviews"][0]["packet"], "1.json")
        self.assertEqual(second["host_reviews"][0]["packet"], "2.json")
        answer = self.root / "state/host-review/decisions/2.json"
        answer.parent.mkdir()
        answer.write_text(json.dumps(decision()), encoding="utf-8")
        applied = run_stage_b(self.root, limit=1)
        self.assertEqual((applied["processed"], applied["host_waiting"]), (1, 1))
        self.assertTrue(self.packet.with_name("2.processed.json").exists())
        run_stage_b(self.root, limit=1)
        idle = run_stage_b(self.root, limit=1)
        self.assertEqual(idle["status"], "CHANCELLOR_HOST_REVIEW_REQUIRED")
        self.assertEqual((idle["claimed"], idle["host_waiting"]), (0, 2))
        self.assertEqual(idle["codex_invocations"], 0)

    def test_changed_evidence_cannot_consume_old_answer(self):
        run_stage_b(self.root, limit=1)
        answer = self.root / "state/host-review/decisions/1.json"
        answer.parent.mkdir()
        answer.write_text(json.dumps(decision()), encoding="utf-8")
        packet = json.loads(self.packet.read_text(encoding="utf-8"))
        packet["repository_evidence"] = {"readme": "different"}
        self.packet.write_text(json.dumps(packet), encoding="utf-8")
        result = run_stage_b(self.root, limit=1)
        self.assertEqual(result["processed"], 0)
        self.assertEqual(result["failures"][0]["code"], "HOST_REQUEST_STALE")
        self.assertFalse((self.root / "state/host-review/ledger.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
