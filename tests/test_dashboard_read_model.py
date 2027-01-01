import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti.bootstrap import initialize_project
from pti.dashboard_read_model import DashboardReadModel
from pti.models import RepositoryRecord
from pti.storage import Database
from pti.capability_intelligence import CapabilityStore


class DashboardReadModelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "config").mkdir()
        (self.root / "config" / "discovery.json").write_text(json.dumps({}), encoding="utf-8")
        (self.root / "config" / "local_capability_profile.json").write_text(json.dumps({}), encoding="utf-8")
        initialize_project(self.root, self.root / "config" / "discovery.json", self.root / "config" / "local_capability_profile.json")
        (self.root / "README.md").write_text("# Hello\n\nA document.", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_empty_database_is_a_valid_empty_state(self):
        model = DashboardReadModel(self.root)
        snapshot = model.snapshot()
        self.assertEqual(snapshot["counts"]["total"], 0)
        self.assertEqual(snapshot["recent_discoveries"], [])
        self.assertEqual(snapshot["validating"], [])
        self.assertTrue(any(item["path"] == "README.md" for item in model.documents()))
        self.assertEqual(snapshot["capability_entities"], [])
        self.assertEqual(snapshot["method_entities"], [])
        self.assertEqual(snapshot["stale_reviews"], [])

    def test_version_advice_requires_exact_latest_target_and_plain_summary(self):
        from pti.upstream_intelligence import Fingerprint
        store = CapabilityStore(self.root / "state/intelligence.db")
        store.upsert_source("github:7", "GITHUB_REPOSITORY", "owner/tool", "https://github.com/owner/tool", 7)
        model = DashboardReadModel(self.root)
        stamp = "2026-10-01T12:00:00Z"

        def revision(letter, tag=None):
            return Fingerprint(letter * 40, tag, None, None, None, None)

        store.record_source_baseline("github:7", revision("a"), stamp)
        digest = "1" * 64
        intro = "新版改变了读取方式，换版本前要再试一次。"
        for target, text, expected in [
            (revision("b"), f"HOST_REVIEW {digest} {intro}technical notes", intro),
            (revision("b", "v2"), "旧记录没有独立的中文摘要。", ""),
            (revision("c", "v2"), f"HOST_REVIEW {digest} Changed HTTP 响应。", ""),
            (revision("d", "v2"), f"HOST_REVIEW {digest} <script>代码</script>。", ""),
        ]:
            store.record_source_check("github:7", target, stamp, True, True, "REVIEW_UPDATED",
                                      "HEAD_SHA", "third party release text")
            pending = model.workspace()["summary"]
            self.assertEqual(pending["version_reviews"], [])
            self.assertEqual(len(pending["stale_reviews"]), 1)
            record = store.list_delta_reviews("PENDING")[0]
            store.complete_delta_review(record["id"], "REVALIDATION_REQUIRED", text, stamp)
            current = model.workspace()["summary"]
            self.assertFalse(current["stale_reviews"])
            self.assertEqual(len(current["version_reviews"]), 1)
            item = current["version_reviews"][0]
            self.assertEqual(item["review_outcome"], "REVALIDATION_REQUIRED")
            self.assertEqual(item["summary"], expected)
            self.assertNotIn(digest, json.dumps(item))
            self.assertNotIn("third party", json.dumps(item))
        # A newer head alone invalidates version-specific advice even if no
        # new review was requested and the release tag did not change.
        store.record_source_check("github:7", revision("e", "v2"), stamp, True, False, None, "HEAD_SHA")
        self.assertFalse(model.workspace()["summary"]["version_reviews"])

    def test_manual_status_refresh_bypasses_only_the_probe_cache(self):
        model = DashboardReadModel(self.root)
        with patch("pti.health.probe_codex", return_value={}) as codex, \
                patch("pti.health.probe_docker", return_value={}) as docker, \
                patch("pti.health._task", return_value={"name": "test", "status": "NOT_INSTALLED"}):
            model.runtime()
            for probe in (codex, docker):
                probe.assert_called_once_with()
            model.runtime(refresh=True)
            for probe in (codex, docker):
                probe.assert_called_with(ttl=0)

    def test_host_handoff_does_not_require_or_probe_a_separate_cli_connection(self):
        model = DashboardReadModel(self.root)
        with patch.dict("os.environ", {"PTI_REVIEWER": "HOST"}), \
                patch("pti.health.probe_codex", side_effect=AssertionError("unrelated network request")), \
                patch("pti.health.probe_docker", return_value={"status": "STOPPED"}) as docker, \
                patch("pti.health._task", return_value={"name": "test", "status": "NOT_INSTALLED"}):
            health = model.runtime(refresh=True)["health"]
        docker.assert_called_once_with(ttl=0)
        self.assertEqual(health["runtime_probes"]["codex"]["status"], "NOT_REQUIRED")
        self.assertNotIn("CODEX_NETWORK_UNREACHABLE", health["issues"])

    def test_large_archive_preserves_projects_beyond_the_public_listing_limit(self):
        from pti.opportunity_intelligence import record_opportunity, list_opportunities
        from test_opportunity_intelligence import opportunity
        # Reuse one real profile while creating distinct, valid test receipts.
        with patch("pti.opportunity_intelligence.personal_snapshot", return_value={}):
            for i in range(501):
                data = opportunity()
                name = f"example/tool-{i}"
                data.update(recommendation="NO_ACTION", output_kind="NO_ACTION")
                data["source"].update(name=name, url=f"https://github.com/{name}")
                record_opportunity(self.root, data)
            short = list_opportunities(self.root, 650, include_no_action=True)
            self.assertEqual(len(short["items"]), 500)
            self.assertFalse(short["errors"])
            full = DashboardReadModel(self.root).workspace()
            self.assertEqual(len(full["items"]), 501)
            self.assertEqual(full["summary"]["counts"]["reviewed_projects"], 0)
            self.assertNotIn("personal_snapshot", json.dumps(full))

    def test_upstream_monitor_failure_is_a_visible_dashboard_reminder(self):
        with patch("pti.dashboard_read_model.health_report", return_value={
            "status": "DEGRADED", "issues": ["UPSTREAM_CHECK_NETWORK_FAILED"],
        }):
            snapshot = DashboardReadModel(self.root).snapshot()
        self.assertEqual(snapshot["status"], "提醒")

    def test_capability_entity_is_distinct_from_source_and_shows_implementation(self):
        store = CapabilityStore(self.root / "state" / "intelligence.db")
        store.upsert_source("github:1", "GITHUB_REPOSITORY", "owner/archify", "https://github.com/owner/archify", 1)
        store.upsert_implementation("impl:archify", "github:1", "Archify", "TOOL", "USED")
        store.upsert_capability("ARCHITECTURE_VIEW", "项目架构可视化", "生成可检验的架构视图")
        store.link_implementation_capability("impl:archify", "ARCHITECTURE_VIEW", "NEW_CAPABILITY", "controlled use")
        store.set_personal_state("CAPABILITY", "ARCHITECTURE_VIEW", "USED", "real use")
        store.set_personal_state("CAPABILITY", "ARCHITECTURE_VIEW", "AVAILABLE", "controlled trial")
        store.upsert_capability('ISOLATED_EXECUTION','执行底座','Qualified containment')
        store.set_personal_state('CAPABILITY','ISOLATED_EXECUTION','AVAILABLE','qualified substrate')

        snapshot = DashboardReadModel(self.root).snapshot()

        self.assertEqual(snapshot["counts"]["reviewed_projects"], 0)
        self.assertEqual(snapshot["counts"]["used_capabilities"], 1)
        self.assertEqual(snapshot['counts']['user_capabilities'],1)
        self.assertEqual(snapshot['counts']['infrastructure_capabilities'],1)
        self.assertEqual(len(snapshot['infrastructure_entities']),1)
        self.assertEqual(snapshot["capability_entities"][0]["capability_id"], "ARCHITECTURE_VIEW")
        self.assertEqual(snapshot["capability_entities"][0]["implementations"][0]["source_name"], "owner/archify")

    def test_method_entities_need_real_workflow_evidence(self):
        store = CapabilityStore(self.root / "state" / "intelligence.db")
        store.upsert_method("SPEC", None, "规格先行", "Define acceptance first")
        store.record_method_evidence("SPEC", "DISTILLED_REFERENCE", "docs/spec.md", "notes", False)
        self.assertEqual(DashboardReadModel(self.root).snapshot()["method_entities"], [])
        store.record_method_evidence("SPEC", "WORKFLOW_MECHANISM", "skills/spec/SKILL.md", "Codex skill", True)
        store.record_method_evidence("SPEC", "VERIFIED_USE", "reports/task.md", "used", True)
        self.assertEqual(DashboardReadModel(self.root).snapshot()["method_entities"][0]["method_id"], "SPEC")

    def test_document_path_traversal_is_rejected(self):
        model = DashboardReadModel(self.root)
        with self.assertRaises(ValueError):
            model.document_text("../README.md")
        with self.assertRaises(ValueError):
            model.document_text("C:/Windows/win.ini")

    def _blocked_source(self):
        db = Database(self.root / "state" / "intelligence.db")
        db.upsert_repository(RepositoryRecord(7, "owner/repo", "https://github.com/owner/repo"))
        db.record_chancellor_decision(7, {
            "ACTION": "CANDIDATE_FOR_QUARANTINE",
            "BEST_ROUTE": "QUANT_DATA",
            "WHAT_IS_IT": "A test capability",
        }, "test.json")
        db.upsert_activation({
            "github_repository_id": 7,
            "activation_tier": "TIER_2_LOW_PRIVILEGE_LOCAL_TOOL",
            "activation_state": "BLOCKED_HUMAN",
            "evidence_maturity": "REVIEWED",
            "pinned_version": None,
            "static_analysis_status": "BOUNDARY_REVIEWED",
            "isolated_test_status": "NOT_RUN",
            "trial_status": "NOT_ENABLED",
            "rollback_status": "UNKNOWN",
            "notes": "Awaiting a human choice.",
        })

        return db

    def _advice(self, name="owner/repo", *, tier=2, recommendation="TRIAL_RECOMMENDED"):
        from pti.opportunity_intelligence import record_opportunity
        from test_opportunity_intelligence import opportunity
        item = opportunity()
        item["source"].update(name=name, url="https://github.com/" + name)
        item["evidence"][0]["url"] = item["source"]["url"] + "/releases/tag/v2"
        item["risk"]["tier"] = tier
        item["recommendation"] = recommendation
        if recommendation == "NO_ACTION":
            item["output_kind"] = "NO_ACTION"
        record_opportunity(self.root, item)

    def _snapshot(self):
        with patch("pti.health.probe_codex", return_value={}), patch("pti.health.probe_docker", return_value={}), \
                patch("pti.health._task", return_value={"name": "test", "status": "NOT_INSTALLED"}):
            return DashboardReadModel(self.root).snapshot()

    def test_registered_github_alias_keeps_active_workflow_and_links_to_evidence(self):
        from pti.opportunity_intelligence import list_opportunities
        path = self.root / "state" / "intelligence.db"
        Database(path).upsert_repository(RepositoryRecord(7, "owner/repo", "https://github.com/owner/repo"))
        store = CapabilityStore(path)
        store.upsert_source("github:7", "GITHUB_REPOSITORY", "owner/repo", "https://github.com/owner/repo", 7)
        self._advice()
        active = list_opportunities(self.root, 1)["items"][0]
        active["source"].update(type="GITHUB_REPOSITORY", name="Owner/Repo")
        old = dict(active, history_only=True, next_action="RECOMPARE", workflow="previous")
        model = DashboardReadModel(self.root)
        for items in ([active, old], [old, active]):
            with patch("pti.opportunity_intelligence.opportunity_inventory", return_value={"items": items}):
                cards = model.capabilities()
                self.assertEqual(len(cards), 1)
                self.assertEqual(cards[0]["repository"], "owner/repo")
                self.assertEqual(cards[0]["source_id"], "github:7")
                self.assertEqual(cards[0]["opportunity"]["workflow"], active["workflow"])
                self.assertFalse(cards[0]["runnable"])
        for invalid in ({"url": "https://github.com/elsewhere/repo"}, {"name": "unknown/repo"}):
            bad = dict(active, source={**active["source"], **invalid})
            with patch("pti.opportunity_intelligence.opportunity_inventory", return_value={"items": [bad]}):
                self.assertEqual(model.capabilities(), [])

    def test_fast_workspace_avoids_probes_and_historical_profiles(self):
        self._blocked_source()
        self._advice()
        model = DashboardReadModel(self.root)
        expected = self._snapshot()
        with patch("pti.dashboard_read_model.health_report", side_effect=AssertionError("slow probe")), \
                patch("pti.dashboard_read_model.secure_execution_status", side_effect=AssertionError("slow probe")):
            fast = model.workspace()
        self.assertEqual(fast["summary"]["counts"], expected["counts"])
        self.assertEqual(fast["summary"]["opportunities"]["items"][0]["opportunity_id"],
                         expected["opportunities"]["items"][0]["opportunity_id"])
        self.assertNotIn("personal_snapshot", json.dumps(fast))
        self.assertNotIn("not_adopted_cards", fast["summary"])
        self.assertNotIn("health", fast["summary"])
        self.assertEqual(len(fast["items"]), 1)
        self.assertIn("personal_snapshot", model.capabilities()[0]["opportunity"])

    def test_human_feedback_resolves_the_visible_decision_prompt(self):
        db = self._blocked_source()
        before = DashboardReadModel(self.root).capabilities()[0]
        self.assertEqual(before["decision_kind"], "FEEDBACK")
        self.assertTrue(before["requires_human_decision"])
        self.assertIsNone(before["human_decision"])

        db.record_feedback(7, "WATCH", "Keep it under observation.")
        after = DashboardReadModel(self.root).capabilities()[0]
        self.assertFalse(after["requires_human_decision"])
        self.assertEqual(after["human_decision"]["label"], "WATCH")

        snapshot = self._snapshot()
        self.assertEqual(snapshot["health"]["human_waiting"], 0)
        self.assertEqual(snapshot["health"]["blocked_activation_records"], 1)

    def test_archived_advice_clears_only_the_obsolete_choice_not_the_underlying_gate(self):
        db = self._blocked_source()
        self._advice(recommendation="NO_ACTION")
        model = DashboardReadModel(self.root)
        previous = db.path.read_bytes()
        card, = model.capabilities()
        self.assertEqual(card["human_category"], "ARCHIVED")
        self.assertEqual(card["lifecycle_status"], card["human_category_label"])
        self.assertFalse(card["human_action_required"])
        self.assertFalse(card["requires_human_decision"])
        self.assertEqual(card["activation_state"], "BLOCKED_HUMAN")
        self.assertFalse(card["runnable"])
        self.assertEqual(self._snapshot()["pending_cards"], [])
        self.assertEqual(db.path.read_bytes(), previous)

    def test_low_risk_advice_cannot_replace_a_current_formal_decision(self):
        self._blocked_source()
        self._advice()
        card, = DashboardReadModel(self.root).capabilities()
        self.assertEqual(card["human_category"], "HUMAN_DECISION")
        self.assertEqual(card["decision_kind"], "FEEDBACK")
        self.assertFalse(card["runnable"])

    def test_human_gates_and_advice_are_distinct_from_queued_validation(self):
        self._blocked_source()
        self._advice("example/permission", tier=3)
        self._advice("example/advice")
        snapshot = self._snapshot()
        cards = {item["repository"]: item for item in snapshot["pending_cards"]}
        self.assertEqual(set(cards), {"owner/repo", "example/permission"})
        self.assertEqual(cards["owner/repo"]["decision_kind"], "FEEDBACK")
        review = cards["example/permission"]
        self.assertEqual(review["decision_kind"], "PERMISSION_REVIEW")
        self.assertTrue(review["requires_human_decision"])
        self.assertFalse(review["runnable"])
        self.assertEqual(snapshot["counts"]["evaluation_suggestions"], 1)
        self.assertEqual(snapshot["counts"]["waiting_validation"], 0)
        self.assertEqual(snapshot["counts"]["human_gated"], 2)
        self.assertEqual(snapshot["health"]["human_waiting"], 2)
        self.assertEqual(snapshot["health"]["feedback_waiting"], 1)
        self.assertEqual(snapshot["health"]["permission_review"], 1)
        self.assertEqual(snapshot["health"]["blocked_activation_records"], 1)

    def test_human_library_projection_separates_capabilities_methods_and_pending_work(self):
        db = Database(self.root / "state" / "intelligence.db")

        def add(repository_id, repository, action, activation_state):
            db.upsert_repository(RepositoryRecord(
                repository_id, repository, f"https://github.com/{repository}"
            ))
            db.record_chancellor_decision(repository_id, {
                "ACTION": action,
                "BEST_ROUTE": "AI_AGENT",
                "WHAT_IS_IT": repository,
            }, f"{repository_id}.json")
            db.upsert_activation({
                "github_repository_id": repository_id,
                "activation_tier": "TIER_2_LOW_PRIVILEGE_LOCAL_TOOL" if action == "CANDIDATE_FOR_QUARANTINE" else "TIER_0_KNOWLEDGE_PATTERN",
                "activation_state": activation_state,
                "evidence_maturity": "USED" if activation_state == "USED" else "REVIEWED",
                "pinned_version": "abc123" if activation_state == "USED" else None,
                "static_analysis_status": "PASS" if activation_state == "USED" else "NOT_RUN",
                "isolated_test_status": "PASS" if activation_state == "USED" else "NOT_RUN",
                "trial_status": "ENABLED_CONTROLLED" if activation_state == "USED" else "NOT_ENABLED",
                "rollback_status": "READY",
                "notes": "test",
            })

        add(1, "tt-a1i/archify", "CANDIDATE_FOR_QUARANTINE", "USED")
        db.record_real_use(1, "test-project", "architecture", "USED_SUCCESSFULLY", "test output", real_task_evidence=True)
        add(2, "github/spec-kit", "REFERENCE_ONLY", "ACTIVE_PATTERN")
        add(3, "bmad-code-org/BMAD-METHOD", "REFERENCE_ONLY", "ACTIVE_PATTERN")
        add(4, "FoundationAgents/MetaGPT", "IGNORE", "ACTIVE_PATTERN")
        add(5, "TauricResearch/TradingAgents", "REFERENCE_ONLY", "BLOCKED_HUMAN")
        add(6, "nieledran/backtesting-engine", "CANDIDATE_FOR_QUARANTINE", "BLOCKED_HUMAN")
        db.record_feedback(6, "APPROVE_FOR_REVIEW", "Approved once.")
        CapabilityStore(self.root / "state" / "intelligence.db").migrate_reviewed_sources()

        model = DashboardReadModel(self.root)
        cards = {item["repository"]: item for item in model.capabilities()}
        snapshot = model.snapshot()

        self.assertEqual(cards["tt-a1i/archify"]["human_category"], "USED")
        self.assertEqual(cards["github/spec-kit"]["human_category"], "ARCHIVED")
        self.assertEqual(cards["github/spec-kit"]["item_kind"], "METHOD_SOURCE")
        self.assertEqual(cards["FoundationAgents/MetaGPT"]["human_category"], "NOT_ADOPTED")
        self.assertEqual(cards["TauricResearch/TradingAgents"]["human_category"], "HUMAN_DECISION")
        self.assertTrue(cards["TauricResearch/TradingAgents"]["requires_human_decision"])
        self.assertEqual(cards["nieledran/backtesting-engine"]["human_category"], "ARCHIVED")
        self.assertFalse(cards["nieledran/backtesting-engine"]["requires_human_decision"])
        self.assertEqual(snapshot["counts"]["usable"], 1)
        self.assertEqual(snapshot["counts"]["adopted_methods"], 0)
        self.assertEqual(snapshot["counts"]["processing"], 0)
        self.assertEqual(snapshot["counts"]["waiting_validation"], 0)
        self.assertEqual(snapshot["counts"]["watchlist"], 0)
        self.assertEqual(len(snapshot["my_capabilities_cards"]), 1)
        self.assertEqual(snapshot["my_capabilities_cards"][0]["capability_id"], "PROJECT_ARCHITECTURE_VISUALIZATION")
        self.assertEqual(len(snapshot["method_cards"]), 0)


if __name__ == "__main__":
    unittest.main()
