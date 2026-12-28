import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from pti.capability_intelligence import CapabilityStore
from pti.github_api import ApiResult
from pti.upstream_intelligence import Fingerprint, check_upstream
from pti.upstream_review import CodexDeltaReviewer, host_delta_queue, review_pending_deltas


class Provider:
    request_count = 1

    def __init__(self, fingerprint):
        self.fingerprint = fingerprint

    def fetch(self, source, previous):
        return self.fingerprint


class UpstreamReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "intelligence.db"
        self.store = CapabilityStore(self.path)
        self.store.upsert_source("github:1", "GITHUB_REPOSITORY", "owner/tool", "https://github.com/owner/tool", 1)
        self.store.upsert_implementation("impl:tool", "github:1", "Tool", "TOOL")
        self.store.set_personal_state("IMPLEMENTATION", "impl:tool", "VALIDATION_FAILED", "prior isolation blocker")
        base = Fingerprint("a" * 40, "v1", "2026-09-01T00:00:00Z", "b" * 40,
                           "2026-09-01T00:00:00Z", "2026-09-01T00:00:00Z")
        changed = Fingerprint("c" * 40, "v2", "2026-09-29T00:00:00Z", "d" * 40,
                              "2026-09-29T00:00:00Z", "2026-09-29T00:00:00Z",
                              release_notes="Adds worktree isolation, but rollback remains unknown")
        check_upstream(self.store, Provider(base), now="2026-09-29T00:00:00Z", force=True)
        check_upstream(self.store, Provider(changed), now="2026-09-29T01:00:00Z", force=True)

    def tearDown(self):
        self.temp.cleanup()

    def test_review_records_bounded_evidence_and_does_not_change_activation(self):
        seen = []

        def reviewer(packet):
            seen.append(packet)
            return {"outcome": "REVALIDATION_REQUIRED", "evidence": "v2 adds worktree isolation; rollback is not verified."}

        result = review_pending_deltas(self.store, reviewer, now="2026-09-29T02:00:00Z")
        self.assertEqual(result["reviewed"], 1)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["change"]["old_release_tag"], "v1")
        self.assertIn("worktree isolation", seen[0]["change"]["summary"])
        review = self.store.list_delta_reviews()[0]
        self.assertEqual(review["status"], "REVIEWED")
        self.assertEqual(review["review_outcome"], "REVALIDATION_REQUIRED")
        self.assertEqual(self.store.get_source_freshness("github:1")["review_freshness"], "CURRENT")
        states = self.store.get_implementation("impl:tool")["personal_states"]
        self.assertEqual([row["state"] for row in states], ["VALIDATION_FAILED"])
        self.assertEqual(review_pending_deltas(self.store, reviewer)["reviewed"], 0)

    def test_followup_preserves_baseline_and_rejects_a_late_answer(self):
        previous = self.store.list_delta_reviews("PENDING")[0]
        self.store.record_delta_review_failure(previous["id"], "TIMEOUT")
        minor = Fingerprint("e" * 40, "v2", None, "d" * 40, None, None, commit_message="fix typo")
        checked = check_upstream(self.store, Provider(minor), force=True)
        self.assertEqual(checked["reviews_queued"], 1)
        archived, current = self.store.list_delta_reviews()
        self.assertEqual(archived["status"], "SUPERSEDED")
        self.assertEqual(archived["review_attempts"], 1)
        self.assertEqual(current["review_attempts"], 1)
        self.assertEqual(current["old_head_sha"], previous["old_head_sha"])
        self.assertEqual(current["new_head_sha"], minor.head_sha)
        self.assertIn("worktree isolation", current["change_summary"])
        self.assertIn("fix typo", current["change_summary"])
        self.assertEqual(check_upstream(self.store, Provider(minor), force=True)["reviews_queued"], 0)
        with self.assertRaisesRegex(ValueError, "pending delta"):
            self.store.complete_delta_review(previous["id"], "REVIEW_UPDATED", "old answer", "today")
        self.assertEqual(self.store.list_delta_reviews("PENDING"), [current])

    def test_exhausted_and_stale_changes_do_not_block_a_later_review(self):
        first = self.store.list_delta_reviews("PENDING")[0]
        for _ in range(3):
            self.store.record_delta_review_failure(first["id"], "TIMEOUT")
        for n in (2, 3):
            key = f"github:{n}"
            self.store.upsert_source(key, "GITHUB_REPOSITORY", f"owner/tool{n}", f"https://github.com/owner/tool{n}", n)
            base = Fingerprint("a"*40, "v1", None, None, None, None)
            new = Fingerprint("d"*40, "v2", None, None, None, None)
            self.store.record_source_baseline(key, base, "2026-09-29T01:00:00Z")
            self.store.record_source_check(key, new, "2026-09-29T02:00:00Z", True, True,
                                           "REVIEW_UPDATED", "RELEASE_TAG", "new release")
        with self.store._connect() as c:
            c.execute("UPDATE source_freshness SET current_head_sha='moved' WHERE source_id='github:2'")
        queue = host_delta_queue(self.store, 1)
        self.assertEqual([r["reason"] for r in queue["blocked"]], ["RETRIES_EXHAUSTED", "REFRESH_REQUIRED"])
        self.assertEqual(queue["ready"][0]["repository"], "owner/tool3")
        self.assertNotIn("packet", queue)
        seen = []
        def review(packet):
            seen.append(packet["source"]["repository"])
            return {"outcome": "REVIEW_UPDATED", "evidence": "release notes inspected"}
        result = review_pending_deltas(self.store, review, limit=1)
        self.assertEqual((result["reviewed"], result["skipped_exhausted"], result["skipped_stale"]), (1, 1, 1))
        self.assertEqual(seen, ["owner/tool3"])
        self.assertEqual(self.store.list_delta_reviews("PENDING")[0]["review_attempts"], 3)

    def test_change_during_review_cannot_close_or_charge_the_successor(self):
        def reviewer(packet):
            later = Fingerprint("e"*40, "v3", None, None, None, None)
            check_upstream(self.store, Provider(later), force=True)
            return {"outcome": "REVIEW_UPDATED", "evidence": "reviewed v2 only"}
        result = review_pending_deltas(self.store, reviewer)
        self.assertEqual((result["failed"], result["reviewed"]), (1, 0))
        current, = self.store.list_delta_reviews("PENDING")
        self.assertEqual((current["new_release_tag"], current["review_attempts"]), ("v3", 0))
        self.assertIsNone(current["review_evidence"])
        self.assertEqual(self.store.get_source_freshness("github:1")["review_freshness"], "STALE")

    def test_insufficient_evidence_stays_pending(self):
        result = review_pending_deltas(self.store, lambda packet: {
            "outcome": "INSUFFICIENT_EVIDENCE", "evidence": "Release note does not establish rollback behavior."
        })
        self.assertEqual(result["reviewed"], 0)
        self.assertEqual(result["failed"], 1)
        review = self.store.list_delta_reviews()[0]
        self.assertEqual(review["status"], "PENDING")
        self.assertEqual(review["review_attempts"], 1)
        self.assertEqual(self.store.get_source_freshness("github:1")["review_freshness"], "STALE")

    def test_reviewer_error_does_not_erase_pending_change(self):
        def reviewer(packet):
            raise RuntimeError("unavailable")

        result = review_pending_deltas(self.store, reviewer)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(self.store.list_delta_reviews()[0]["status"], "PENDING")
        self.assertEqual(self.store.get_source_freshness("github:1")["review_freshness"], "STALE")

    def test_detected_change_is_not_an_automatic_upgrade(self):
        self.assertEqual(self.store.get_implementation("impl:tool")["lifecycle_state"], "OBSERVED")
        self.assertIsNone(self.store.list_delta_reviews()[0]["review_outcome"])

    def test_codex_reviewer_uses_read_only_ephemeral_delta_packet(self):
        reviewer = CodexDeltaReviewer(Path(__file__).resolve().parents[1])
        seen = {}

        def run(command, **kwargs):
            seen["command"] = command
            seen["prompt"] = kwargs["input_text"]
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"outcome":"REVALIDATION_REQUIRED","evidence":"v2 claims isolation; local revalidation remains necessary."}',
                encoding="utf-8",
            )
            return CompletedProcess(command, 0)

        with patch.object(reviewer.client, "compare_commits", return_value=ApiResult(raw={
            "ahead_by": 1, "total_commits": 1,
            "commits": [{"commit": {"message": "fix: isolate worktree"}}],
            "files": [{"filename": "src/worktree.py"}],
        })), patch("pti.upstream_review.run_with_tree_timeout", side_effect=run):
            result = review_pending_deltas(self.store, reviewer)

        self.assertEqual(result["reviewed"], 1)
        self.assertIn("--sandbox", seen["command"])
        self.assertEqual(seen["command"][seen["command"].index("--sandbox") + 1], "read-only")
        self.assertIn("--ephemeral", seen["command"])
        self.assertIn("src/worktree.py", seen["prompt"])
        self.assertEqual(self.store.get_implementation("impl:tool")["lifecycle_state"], "OBSERVED")


if __name__ == "__main__":
    unittest.main()
