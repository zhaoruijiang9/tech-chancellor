import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
        from pti.host_review import pending_reviews
        limited = pending_reviews(self.root, limit=1)
        self.assertEqual((limited["count"], limited["waiting"], limited["unrequested"]), (2, 2, 1))
        self.assertEqual(len(limited["requests"]), 1)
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

    def _health(self):
        from pti.health import health_report
        with patch("pti.health.probe_codex", return_value={}), patch("pti.health.probe_docker", return_value={}), \
                patch("pti.health._task", return_value={"name": "task", "status": "NOT_INSTALLED"}):
            return health_report(self.root)

    def test_pending_view_only_lists_current_handoffs_and_never_imports(self):
        from pti.host_review import pending_reviews, inventory, show
        self.assertEqual(pending_reviews(self.root)["unrequested"], 1)
        run_stage_b(self.root, limit=1)
        listing = pending_reviews(self.root)
        self.assertEqual((listing["count"], listing["waiting"], listing["answer_present"]), (1, 1, 0))
        item, = listing["requests"]
        self.assertEqual(item["key"], "1.json")
        self.assertEqual(item["state"], "WAITING_FOR_ANSWER")
        self.assertEqual(show(self.root, item["key"])["packet_name"], self.packet.name)
        self.assertNotIn("prompt", json.dumps(listing))
        answer = self.root / "state/host-review/decisions/1.json"
        answer.parent.mkdir()
        answer.write_text(json.dumps(decision()), encoding="utf-8")
        listing = pending_reviews(self.root)
        self.assertEqual((listing["waiting"], listing["answer_present"]), (0, 1))
        self.assertEqual(listing["requests"][0]["state"], "ANSWER_PRESENT")
        report = self._health()
        self.assertEqual((report["host_waiting"], report["host_ready"], report["automatable_pending"]), (0, 1, 1))
        self.assertFalse((self.root / "state/host-review/ledger.jsonl").exists())
        self.assertTrue(self.packet.is_file())
        self.assertEqual(run_stage_b(self.root, limit=1)["processed"], 1)
        self.assertEqual(pending_reviews(self.root)["count"], 0)
        self.assertEqual(inventory(self.root)["count"], 1)

    def test_pending_view_detects_stale_unanswered_packet_without_writing(self):
        from pti.host_review import pending_reviews
        run_stage_b(self.root, limit=1)
        request = self.root / "state/host-review/requests/1.json"
        original = request.read_bytes()
        packet = json.loads(self.packet.read_text(encoding="utf-8"))
        packet["repository_evidence"] = {"readme": "changed private text"}
        self.packet.write_text(json.dumps(packet), encoding="utf-8")
        listing = pending_reviews(self.root)
        self.assertEqual((listing["count"], listing["waiting"], listing["needs_attention"]), (1, 0, 1))
        self.assertEqual(listing["requests"][0]["reason"], "HOST_REQUEST_STALE")
        self.assertNotIn("changed private text", json.dumps(listing))
        report = self._health()
        self.assertEqual(report["host_needs_attention"], 1)
        self.assertIn("HOST_REVIEW_NEEDS_ATTENTION", report["issues"])
        self.assertEqual(request.read_bytes(), original)
        self.assertFalse((self.root / "state/host-review/ledger.jsonl").exists())

    def test_missing_or_invalid_request_is_blocked_without_recreating_it(self):
        from pti.host_review import pending_reviews
        run_stage_b(self.root, limit=1)
        request = self.root / "state/host-review/requests/1.json"
        request.write_text("invalid private content", encoding="utf-8")
        self.assertEqual(pending_reviews(self.root)["requests"][0]["reason"], "HOST_REQUEST_UNAVAILABLE")
        request.unlink()
        item, = pending_reviews(self.root)["requests"]
        self.assertEqual(item["reason"], "HOST_REQUEST_MISSING")
        self.assertNotIn("key", item)
        self.assertFalse(request.exists())
        with patch.dict("os.environ", PTI_REVIEWER="CODEX"):
            self.assertEqual(pending_reviews(self.root)["count"], 0)
        with patch("pti.opportunity_intelligence.personal_snapshot", side_effect=ValueError("private")):
            self.assertEqual(pending_reviews(self.root)["requests"][0]["reason"], "HOST_PROFILE_UNAVAILABLE")

    def test_host_packet_corruption_or_loss_is_visible_but_a_completed_marker_is_inactive(self):
        from pti.host_review import pending_reviews
        run_stage_b(self.root, limit=1)
        self.packet.write_text("broken", encoding="utf-8")
        self.assertEqual(pending_reviews(self.root)["requests"][0]["reason"], "INVALID_PACKET")
        self.packet.unlink()
        self.assertEqual(pending_reviews(self.root)["requests"][0]["reason"], "MISSING_PACKET")
        report = self._health()
        self.assertEqual((report["host_needs_attention"], report["automatable_pending"]), (1, 0))
        self.packet.with_name("1.processed.json").write_text("{}", encoding="utf-8")
        self.assertEqual(pending_reviews(self.root)["count"], 0)

    def test_pending_opportunity_key_is_the_pinned_packet_digest(self):
        from pti.host_review import pending_reviews, HostReviewPending, HostOpportunityReviewer, mark_pending
        from pti.opportunity_intelligence import _digest, personal_snapshot
        snapshot = personal_snapshot(self.root)
        packet = json.loads(self.packet.read_text(encoding="utf-8"))
        packet["autonomous_opportunity"] = {"profile_digest": _digest(snapshot)}
        packet["personal_capability_snapshot"] = snapshot
        self.packet.write_text(json.dumps(packet), encoding="utf-8")
        with self.assertRaises(HostReviewPending):
            HostOpportunityReviewer(self.root)(packet)
        mark_pending(Database(self.root / "state/intelligence.db"), self.packet.name, packet)
        item, = pending_reviews(self.root)["requests"]
        self.assertEqual((item["kind"], item["key"]), ("OPPORTUNITY", _digest(packet)))
        packet["autonomous_opportunity"]["profile_digest"] = "0" * 64
        self.packet.write_text(json.dumps(packet), encoding="utf-8")
        report = pending_reviews(self.root)
        self.assertEqual(report["needs_attention"], 1)
        self.assertEqual(report["requests"][0]["reason"], "OPPORTUNITY_PROFILE_CHANGED_REQUEUE_REQUIRED")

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
