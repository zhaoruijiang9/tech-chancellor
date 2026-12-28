import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti.host_review import (
    HostOpportunityReviewer, HostReviewPending, inventory, resolve_formal_decision, review_mode,
)


class HostReviewModeTests(unittest.TestCase):
    def test_default_is_codex_and_local_config_can_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "config/stage_b.json").write_text('{"model":"m"}', encoding="utf-8")
            self.assertEqual(review_mode(root), "CODEX")
            (root / "config/stage_b.local.json").write_text('{"reviewer":"HOST"}', encoding="utf-8")
            self.assertEqual(review_mode(root), "HOST")
            with patch.dict(os.environ, {"PTI_REVIEWER": "CODEX"}):
                self.assertEqual(review_mode(root), "CODEX")


class FormalHostReviewTests(unittest.TestCase):
    def test_request_lookup_stays_inside_queue(self):
        from pti.host_review import show
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "HOST_REVIEW_KEY_REQUIRED"):
                show(directory, "../outside.json")

    def test_request_then_decision_is_attributed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            schema = root / "schema.json"
            schema.write_text("{}", encoding="utf-8")
            packet = {"repository_identity": {"github_repository_id": 1}}

            with self.assertRaises(HostReviewPending) as pending:
                resolve_formal_decision(root, "p.json", packet, schema, "prompt")
            self.assertTrue(pending.exception.path.is_file())
            listing = inventory(root)
            self.assertEqual(listing["pending"], 1)

            decision_path = root / "state/host-review/decisions/p.json"
            decision_path.parent.mkdir(parents=True)
            decision_path.write_text(json.dumps({"ACTION": "WATCH"}), encoding="utf-8")
            self.assertEqual(resolve_formal_decision(root, "p.json", packet, schema, "prompt")["ACTION"], "WATCH")
            ledger = (root / "state/host-review/ledger.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(ledger[-1])["reviewer"], "HOST_AGENT")
            self.assertEqual(inventory(root)["pending"], 0)


class OpportunityHostReviewTests(unittest.TestCase):
    def test_opportunity_request_and_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            reviewer = HostOpportunityReviewer(root)
            packet = {"what": "value"}
            with self.assertRaises(HostReviewPending):
                reviewer(packet)
            requests = list((root / "state/host-review/opportunities").glob("*.request.json"))
            self.assertEqual(len(requests), 1)
            request = json.loads(requests[0].read_text(encoding="utf-8"))
            decision = {field: "x" for field in request["fields"]}
            Path(request["decision_path"]).write_text(json.dumps(decision), encoding="utf-8")
            self.assertEqual(reviewer(packet), decision)


if __name__ == "__main__":
    unittest.main()
