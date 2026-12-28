import io
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from pti import entrypoint


class CliDispatchTests(unittest.TestCase):
    """The dispatch table must reach its stores; a local import used to shadow them."""

    def invoke(self, action, *extra, patches=None):
        with tempfile.TemporaryDirectory() as tmp:
            with ExitStack() as stack:
                for target, value in (patches or {}).items():
                    stack.enter_context(patch(target, value))
                stack.enter_context(patch.object(sys, "argv", ["run.py", action, *extra]))
                with redirect_stdout(io.StringIO()):
                    return entrypoint.main(Path(tmp))

    def test_migrate_capabilities_reaches_store(self):
        self.assertEqual(self.invoke("migrate-capabilities"), 0)

    def test_check_upstream_reaches_store(self):
        with patch("pti.entrypoint.check_upstream", return_value={"failures": 0}) as check:
            self.assertEqual(self.invoke("check-upstream"), 0)
        self.assertTrue(check.called)

    def test_review_upstream_reaches_store(self):
        with patch("pti.entrypoint.review_pending_deltas",
                   return_value={"failed": 0, "skipped_exhausted": 0}) as review:
            self.assertEqual(self.invoke("review-upstream"), 0)
        self.assertTrue(review.called)

    def test_host_upstream_listing_never_invokes_codex(self):
        with patch("pti.host_review.review_mode", return_value="HOST"), \
             patch("pti.entrypoint.CodexDeltaReviewer") as reviewer:
            self.assertEqual(self.invoke("review-upstream"), 0)
        reviewer.assert_not_called()

    def test_host_completion_requires_matching_snapshot_and_records_digest(self):
        from contextlib import redirect_stderr
        from pti.capability_intelligence import CapabilityStore
        from pti.upstream_intelligence import Fingerprint
        from pti.storage import Database
        from pti.upstream_review import host_delta_queue
        from pti.opportunity_intelligence import _digest
        with tempfile.TemporaryDirectory() as tmp, patch("pti.host_review.review_mode", return_value="HOST"):
            root = Path(tmp)
            db = Database(root / "state/intelligence.db")
            db.initialize()
            store = CapabilityStore(db.path)
            store.upsert_source("github:1", "GITHUB_REPOSITORY", "owner/example",
                                "https://github.com/owner/example", 1)
            before = Fingerprint("a"*40, "v1", None, None, None, None)
            after = Fingerprint("b"*40, "v2", None, None, None, None)
            store.record_source_baseline("github:1", before, "2026-10-01T00:00:00Z")
            store.record_source_check("github:1", after, "2026-10-02T00:00:00Z", True, True,
                                      "REVIEW_UPDATED", "RELEASE_TAG", "release notes")
            row, = store.list_delta_reviews("PENDING")
            packet = host_delta_queue(store, review_id=row["id"])
            args = ["run.py", "review-delta", "--review-id", str(row["id"]),
                    "--review-outcome", "REVIEW_UPDATED", "--review-evidence", "from v2 notes"]
            with patch.object(sys, "argv", args + ["--review-digest", "0"*64]), \
                 redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                entrypoint.main(root)
            self.assertEqual(store.list_delta_reviews("PENDING"), [row])
            digest = _digest(packet["packet"])
            with patch.object(sys, "argv", args + ["--review-digest", digest]), redirect_stdout(io.StringIO()):
                self.assertEqual(entrypoint.main(root), 0)
            completed, = store.list_delta_reviews("REVIEWED")
            self.assertIn("HOST_REVIEW " + digest, completed["review_evidence"])

    def test_review_delta_reaches_store(self):
        with patch("pti.entrypoint.CapabilityStore.complete_delta_review", return_value=None):
            self.assertEqual(self.invoke("review-delta", "--review-id", "1"), 0)

    def test_prune_and_pending_count_are_read_only(self):
        self.assertEqual(self.invoke("prune"), 0)
        self.assertEqual(self.invoke("pending-count"), 0)

    def test_host_review_lists_an_empty_queue(self):
        self.assertEqual(self.invoke("host-review"), 0)

    def test_health_on_uninitialized_root_reports_without_crashing(self):
        self.assertEqual(self.invoke("health"), 1)

    def test_unknown_action_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.invoke("not-a-real-action")


if __name__ == "__main__":
    unittest.main()
