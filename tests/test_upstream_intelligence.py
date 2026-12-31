import tempfile
import sqlite3
from contextlib import closing
import unittest
from pathlib import Path

from pti.capability_intelligence import CapabilityStore
from pti.upstream_intelligence import (
    Fingerprint,
    GitHubFingerprintProvider,
    MonitorFailure,
    check_upstream,
    classify_change,
)
from pti.github_api import ApiFailure, ApiResult, RequestBudget


class StaticProvider:
    def __init__(self, fingerprint=None, failure=None):
        self.fingerprint = fingerprint
        self.failure = failure
        self.calls = []
        self.request_count = 0

    def fetch(self, source, previous):
        self.calls.append(source["source_id"])
        if self.failure:
            raise self.failure
        self.request_count += 1
        return self.fingerprint


class UpstreamIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "intelligence.db"
        self.store = CapabilityStore(self.path)
        self.store.upsert_source(
            "github:1", "GITHUB_REPOSITORY", "owner/archon",
            "https://github.com/owner/archon", 1,
        )
        self.store.upsert_implementation("impl:archon", "github:1", "archon", "TOOL", "FAILED_WITH_EXPLAINED_REASON")
        self.store.set_personal_state("IMPLEMENTATION", "impl:archon", "VALIDATION_FAILED", "isolation not established")
        self.base = Fingerprint(
            head_sha="a" * 40,
            release_tag="v1.0.0",
            release_published_at="2026-09-20T00:00:00Z",
            readme_sha="b" * 40,
            repository_updated_at="2026-09-20T00:00:00Z",
            repository_pushed_at="2026-09-20T00:00:00Z",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_first_run_captures_baseline_without_review_job(self):
        result = check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        freshness = self.store.get_source_freshness("github:1")
        self.assertEqual(result["baseline_captured"], 1)
        self.assertEqual(result["changes_detected"], 0)
        self.assertEqual(self.store.list_delta_reviews(), [])
        self.assertEqual(freshness["last_check_status"], "BASELINE_CAPTURED")
        self.assertEqual(freshness["review_freshness"], "UNKNOWN")
        self.assertIsNone(freshness["reviewed_head_sha"])
        self.assertIsNone(freshness["last_review"])

    def test_second_unchanged_run_reports_no_change(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        result = check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:01:00Z", force=True)
        self.assertEqual(result["no_change"], 1)
        self.assertEqual(self.store.get_source_freshness("github:1")["last_check_status"], "NO_CHANGE")
        self.assertEqual(self.store.list_delta_reviews(), [])

    def test_release_change_queues_one_review_and_preserves_old_review_version(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        changed = Fingerprint(
            head_sha="c" * 40,
            release_tag="v1.1.0",
            release_published_at="2026-09-29T00:00:00Z",
            readme_sha="d" * 40,
            repository_updated_at="2026-09-29T00:00:00Z",
            repository_pushed_at="2026-09-29T00:00:00Z",
            release_notes="Adds isolated execution and credential boundary controls",
        )
        first = check_upstream(self.store, StaticProvider(changed), now="2026-09-29T01:00:00Z", force=True)
        second = check_upstream(self.store, StaticProvider(changed), now="2026-09-29T01:01:00Z", force=True)
        freshness = self.store.get_source_freshness("github:1")
        self.assertEqual(first["changes_detected"], 1)
        self.assertEqual(first["reviews_queued"], 1)
        self.assertEqual(second["reviews_queued"], 0)
        self.assertEqual(len(self.store.list_delta_reviews()), 1)
        self.assertIsNone(freshness["reviewed_release_tag"])
        self.assertEqual(freshness["current_release_tag"], "v1.1.0")
        self.assertEqual(freshness["upstream_freshness"], "CHANGED")
        self.assertEqual(freshness["review_freshness"], "STALE")
        self.assertEqual(self.store.list_delta_reviews()[0]["suggested_outcome"], "REVALIDATION_REQUIRED")
        self.assertIsNone(self.store.list_delta_reviews()[0]["review_outcome"])

    def test_head_only_typo_does_not_queue_deep_review(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        changed = Fingerprint(
            head_sha="c" * 40,
            release_tag="v1.0.0",
            release_published_at="2026-09-20T00:00:00Z",
            readme_sha="b" * 40,
            repository_updated_at="2026-09-29T00:00:00Z",
            repository_pushed_at="2026-09-29T00:00:00Z",
            commit_message="docs: fix typo",
        )
        result = check_upstream(self.store, StaticProvider(changed), now="2026-09-29T01:00:00Z", force=True)
        self.assertEqual(result["changes_detected"], 1)
        self.assertEqual(result["reviews_queued"], 0)
        self.assertEqual(self.store.list_delta_reviews(), [])
        self.assertEqual(self.store.get_source_freshness("github:1")["review_freshness"], "UNKNOWN")

    def test_failure_is_classified_and_does_not_overwrite_baseline(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        for error_class in ("NETWORK", "RATE_LIMIT", "SYSTEM"):
            with self.subTest(error_class=error_class):
                result = check_upstream(
                    self.store,
                    StaticProvider(failure=MonitorFailure(error_class, "test failure")),
                    now="2026-09-29T01:00:00Z",
                    force=True,
                )
                self.assertEqual(result["failures"], 1)
                freshness = self.store.get_source_freshness("github:1")
                self.assertEqual(freshness["current_head_sha"], self.base.head_sha)
                self.assertEqual(freshness["last_error_class"], error_class)

    def test_initial_failure_recovers_to_persisted_baseline(self):
        failed = check_upstream(
            self.store,
            StaticProvider(failure=MonitorFailure("NETWORK", "offline")),
            now="2026-09-29T00:00:00Z",
        )
        self.assertEqual(failed["failures"], 1)
        blocked = check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:01:00Z")
        self.assertEqual(blocked["status"], "NOT_EVALUATED")
        self.assertEqual(blocked["checked"], 0)
        self.assertEqual(blocked["request_count"], 0)
        self.assertEqual(blocked["unresolved_failures"], 1)
        self.assertIsNone(self.store.get_source_freshness("github:1")["last_upstream_check"])
        from pti.upstream_intelligence import due_sources
        self.assertEqual(len(due_sources(self.store, "2026-09-29T06:00:00Z")), 1)
        recovered = check_upstream(
            self.store, StaticProvider(self.base), now="2026-09-29T06:00:00Z"
        )
        freshness = self.store.get_source_freshness("github:1")
        self.assertEqual(recovered["baseline_captured"], 1)
        self.assertEqual(freshness["current_head_sha"], self.base.head_sha)
        self.assertEqual(freshness["last_check_status"], "BASELINE_CAPTURED")
        self.assertIsNone(freshness["last_error_class"])
        self.assertEqual(freshness["last_upstream_check"], "2026-09-29T06:00:00Z")
        self.assertEqual(freshness["last_upstream_attempt"], freshness["last_upstream_check"])
        check_upstream(self.store, StaticProvider(failure=MonitorFailure("NETWORK", "offline")),
                       now="2026-09-30T00:00:00Z", force=True)
        self.assertEqual(self.store.get_source_freshness("github:1")["last_upstream_check"], freshness["last_upstream_check"])
        self.assertEqual(len(due_sources(self.store, "2026-09-30T06:00:00Z")), 1)
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-30T06:00:00Z")
        self.assertEqual(due_sources(self.store, "2026-10-01T06:00:00Z"), [])

    def test_unchanged_source_is_skipped_until_state_based_cadence(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        provider = StaticProvider(self.base)
        result = check_upstream(self.store, provider, now="2026-09-30T00:00:00Z")
        self.assertEqual(result["skipped_not_due"], 1)
        self.assertEqual(provider.calls, [])
        self.assertEqual(result["status"], "NOT_DUE")

    def test_legacy_failed_attempt_migrates_without_fabricating_success_or_losing_fingerprint(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("ALTER TABLE source_freshness DROP COLUMN last_upstream_attempt")
            connection.execute("UPDATE source_freshness SET last_upstream_check='2026-09-30T00:00:00Z', "
                               "last_check_status='CHECK_FAILED',last_error_class='NETWORK',last_error_code='NETWORK_ERROR'")
        row = self.store.get_source_freshness("github:1")
        self.assertEqual(row["current_head_sha"], self.base.head_sha)
        self.assertIsNone(row["last_upstream_check"])
        self.assertEqual(row["last_upstream_attempt"], "2026-09-30T00:00:00Z")
        self.assertEqual(row["last_error_code"], "NETWORK_ERROR")
        self.assertEqual(self.store.get_source_freshness("github:1"), row)

    def test_change_classification_requires_relevant_failed_project_evidence(self):
        only_version = Fingerprint(
            head_sha="c" * 40,
            release_tag="v1.1.0",
            release_published_at="2026-09-29T00:00:00Z",
            readme_sha="b" * 40,
            repository_updated_at="2026-09-29T00:00:00Z",
            repository_pushed_at="2026-09-29T00:00:00Z",
        )
        outcome = classify_change(self.base, only_version, "VALIDATION_FAILED")
        self.assertNotEqual(outcome["review_outcome"], "REVALIDATION_REQUIRED")
        self.assertTrue(outcome["queue_review"])

    def test_unchanged_release_notes_cannot_reopen_failed_project(self):
        head_only = Fingerprint(
            head_sha="c" * 40,
            release_tag=self.base.release_tag,
            release_published_at=self.base.release_published_at,
            readme_sha=self.base.readme_sha,
            repository_updated_at="2026-09-29T00:00:00Z",
            repository_pushed_at="2026-09-29T00:00:00Z",
            commit_message="docs: fix typo",
            release_notes="Old release mentions credential isolation",
        )
        outcome = classify_change(self.base, head_only, "VALIDATION_FAILED")
        self.assertFalse(outcome["queue_review"])
        self.assertEqual(outcome["review_outcome"], "NO_RELEVANT_CHANGE")

    def test_completed_delta_review_moves_reviewed_version_and_closes_queue(self):
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T00:00:00Z", force=True)
        changed = Fingerprint(
            head_sha="c" * 40,
            release_tag="v1.1.0",
            release_published_at="2026-09-29T00:00:00Z",
            readme_sha="b" * 40,
            repository_updated_at="2026-09-29T00:00:00Z",
            repository_pushed_at="2026-09-29T00:00:00Z",
            release_notes="Adds isolated execution controls",
        )
        check_upstream(self.store, StaticProvider(changed), now="2026-09-29T01:00:00Z", force=True)
        review = self.store.list_delta_reviews("PENDING")[0]
        with self.assertRaises(ValueError):
            self.store.complete_delta_review(review["id"], "REVALIDATION_REQUIRED", "", "2026-09-29T02:00:00Z")
        self.store.complete_delta_review(
            review["id"], "REVALIDATION_REQUIRED",
            "Release adds isolation controls, but rollback and credential boundaries still need an isolated test.",
            "2026-09-29T02:00:00Z",
        )
        freshness = self.store.get_source_freshness("github:1")
        self.assertEqual(self.store.list_delta_reviews("PENDING"), [])
        self.assertEqual(freshness["reviewed_release_tag"], "v1.1.0")
        self.assertEqual(freshness["review_freshness"], "CURRENT")
        self.assertEqual(freshness["last_review"], "2026-09-29T02:00:00Z")

    def test_github_provider_uses_cheap_metadata_when_unchanged(self):
        class Client:
            budget = RequestBudget(10)

            def __init__(self):
                self.calls = []

            def get_repository(self, owner, repo):
                self.calls.append("repository")
                self.budget.consume()
                return ApiResult(raw={
                    "id": 1,
                    "updated_at": "2026-09-20T00:00:00Z",
                    "pushed_at": "2026-09-20T00:00:00Z",
                })

        client = Client()
        provider = GitHubFingerprintProvider(client=client)
        current = provider.fetch(self.store.list_monitor_sources()[0], self.base)
        self.assertEqual(current, self.base)
        self.assertEqual(client.calls, ["repository"])

    def test_real_client_rate_limit_stops_calls_and_does_not_fail_untouched_sources(self):
        from pti.github_api import GitHubClient, HttpFailure
        from pti.capability_intelligence import upstream_backlog
        from unittest.mock import Mock
        for rid in (2, 3, 4):
            self.store.upsert_source(f"github:{rid}", "GITHUB_REPOSITORY", f"owner/repo{rid}",
                                     f"https://github.com/owner/repo{rid}", rid)
        at = "2026-09-29T01:00:00Z"
        self.store.record_source_baseline("github:4", self.base, at)
        transport = Mock()
        transport.get.side_effect = HttpFailure(403, "Forbidden", {"X-RateLimit-Remaining": "0"})
        client = GitHubClient(transport=transport, budget=RequestBudget(6), clock=lambda: 0)
        provider = GitHubFingerprintProvider(client=client)
        result = check_upstream(self.store, provider, now=at)
        self.assertEqual(transport.get.call_count, 1)
        self.assertEqual((result["failures"], result["deferred"], result["skipped_not_due"]), (1, 2, 1))
        self.assertEqual(result["failure_class"], "RATE_LIMIT")
        self.assertEqual(result["deferred_reason"], "RATE_LIMIT_DEFERRED")
        self.assertEqual(result["status"], "FAILED")
        self.assertIsNone(self.store.get_source_freshness("github:2"))
        self.assertEqual(self.store.get_source_freshness("github:1")["last_error_code"], "RATE_LIMIT")
        # Another pass in backoff issues no request and cannot count as success.
        retry = check_upstream(self.store, provider, now="2026-09-29T01:01:00Z")
        self.assertEqual(transport.get.call_count, 1)
        self.assertEqual(retry["request_count"], 0)
        self.assertEqual((retry["failures"], retry["deferred"], retry["status"]), (0, 2, "NOT_EVALUATED"))
        with closing(sqlite3.connect(self.path)) as db:
            failed, delayed = upstream_backlog(db)
            self.assertEqual([f["source_id"] for f in failed], ["github:1"])
            self.assertEqual({f["source_id"] for f in delayed}, {"github:2", "github:3"})
            self.assertEqual(db.execute("SELECT deferred_count, deferred_reason FROM upstream_check_runs "
                                        "WHERE run_id=?", (retry["run_id"],)).fetchone(),
                             (2, "RATE_LIMIT_DEFERRED"))
        good = check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T08:00:00Z")
        self.assertEqual((good["checked"], good["failures"], good["deferred"]), (3, 0, 0))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(upstream_backlog(db), ([], []))

    def test_budget_shortfall_preserves_prior_version_and_actual_error(self):
        from pti.github_api import GitHubClient, TransportResponse
        from unittest.mock import Mock
        self.store.upsert_source("github:2", "GITHUB_REPOSITORY", "owner/b", "https://github.com/owner/b", 2)
        check_upstream(self.store, StaticProvider(self.base), now="2026-09-29T01:00:00Z")
        before = self.store.get_source_freshness("github:2")
        transport = Mock()
        transport.get.return_value = TransportResponse({"id": 1, "updated_at": self.base.repository_updated_at,
                                                        "pushed_at": self.base.repository_pushed_at})
        client = GitHubClient(transport=transport, budget=RequestBudget(1))
        result = check_upstream(self.store, GitHubFingerprintProvider(client=client),
                                "2026-10-01T00:00:00Z", force=True)
        self.assertEqual((result["checked"], result["failures"], result["deferred"]), (1, 0, 1))
        self.assertEqual(result["status"], "PARTIAL_FAILURE")
        self.assertEqual(result["deferred_reason"], "REQUEST_BUDGET_EXCEEDED")
        self.assertIsNone(result["failure_class"])
        self.assertEqual(self.store.get_source_freshness("github:2"), before)
        self.assertEqual(transport.get.call_count, 1)

    def test_forbidden_without_quota_evidence_allows_other_sources_to_be_checked(self):
        from unittest.mock import Mock
        self.store.upsert_source("github:2", "GITHUB_REPOSITORY", "owner/b", "https://github.com/owner/b", 2)
        self.store.record_source_baseline("github:2", self.base, "2026-09-29T00:00:00Z")
        client = Mock(budget=RequestBudget(10))
        client.get_repository.side_effect = [
            ApiResult(failure=ApiFailure("HTTP_403", "forbidden")),
            ApiResult(raw={"id": 2, "updated_at": self.base.repository_updated_at,
                           "pushed_at": self.base.repository_pushed_at})]
        result = check_upstream(self.store, GitHubFingerprintProvider(client=client), force=True)
        self.assertEqual((result["checked"], result["deferred"], result["failures"]), (1, 0, 1))
        self.assertEqual(result["failure_class"], "UNAVAILABLE")

    def test_legacy_backlog_and_schema_migration_do_not_rewrite_history(self):
        from pti.capability_intelligence import upstream_backlog, initialize_capability_schema
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE upstream_check_runs(run_id TEXT PRIMARY KEY, failure_count INTEGER);
                INSERT INTO upstream_check_runs VALUES ('history',2);
            """)
            initialize_capability_schema(db)
            initialize_capability_schema(db)
            self.assertEqual(db.execute("SELECT failure_count,deferred_count,deferred_reason FROM upstream_check_runs "
                                        "WHERE run_id='history'").fetchone(), (2, 0, None))
        self.store.record_source_failure("github:1", "2026-09-29T00:00:00Z", "SYSTEM", "RATE_LIMIT_DEFERRED")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(upstream_backlog(db), ([], [{"source_id": "github:1", "reason": "RATE_LIMIT_DEFERRED"}]))
        self.assertEqual(self.store.list_source_failures(), [])
        self.assertEqual(self.store.get_source_freshness("github:1")["last_error_class"], "SYSTEM")

    def test_github_rate_limit_is_reported_without_mutating_fingerprint(self):
        class Client:
            budget = RequestBudget(10)

            def get_repository(self, owner, repo):
                self.budget.consume()
                return ApiResult(failure=ApiFailure("HTTP_403", "rate limit"))

        provider = GitHubFingerprintProvider(client=Client())
        result = check_upstream(self.store, provider, now="2026-09-29T01:00:00Z", force=True)
        self.assertEqual(result["failure_class"], "RATE_LIMIT")
        self.assertEqual(self.store.get_source_freshness("github:1")["last_error_class"], "RATE_LIMIT")

    def test_existing_radar_schedule_launches_upstream_check_separately(self):
        root = Path(__file__).resolve().parents[1]
        radar = (root / "run_scheduled_scan.ps1").read_text(encoding="utf-8")
        upstream = (root / "run_scheduled_upstream.ps1").read_text(encoding="utf-8")
        self.assertIn("run_scheduled_upstream.ps1", radar)
        self.assertIn("-WindowStyle Hidden", radar)
        self.assertIn("check-upstream", upstream)
        self.assertIn("upstream-check.error.log", upstream)
        self.assertNotIn("git pull", upstream.lower())


if __name__ == "__main__":
    unittest.main()
