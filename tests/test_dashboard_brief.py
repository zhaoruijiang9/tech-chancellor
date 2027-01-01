import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pti.dashboard_brief import brief_key, explain, needs_isolation, review_dates, trial_record


class BriefTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "state").mkdir()
        self.notes = self.root / "state" / "dashboard-text.zh.json"
        self.summary = {"capability_entities": [], "infrastructure_entities": [], "method_entities": []}

    def test_isolation_warning_needs_explicit_contracts_for_all_routes(self):
        for adapter in ("BOUNDED_SCOPED", "BOUNDED_TEXT_TRANSFORM", "BOUNDED_CODE_EXTRACTION"):
            route = {"task_scope": [{"adapter_type": adapter}]}
            self.assertTrue(needs_isolation([route]))
            for other in ({}, {"task_scope": []}, {"task_scope": [{"adapter_type": "READ_ONLY_MARKDOWN_INDEX"}]}):
                self.assertFalse(needs_isolation([route, other]))
        self.assertFalse(needs_isolation([]))

    def test_review_dates_exclude_unfinished_and_orphan_history(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE chancellor_decisions(github_repository_id,imported_at);
            INSERT INTO chancellor_decisions VALUES(1,'2026-03-01 12:00:00'),(2,NULL);
        """)
        original = review_dates(db)
        self.assertEqual(set(original), {1, 2})
        self.assertEqual(original[2], ("", ""))
        db.executescript("""
            CREATE TABLE chancellor_decision_history(github_repository_id,imported_at);
            INSERT INTO chancellor_decision_history VALUES(1,'2025-10-05 12:00:00'),(99,'2025-01-01');
            CREATE TABLE stage_b_packet_state(repository_id,updated_at,state,projection_complete);
            INSERT INTO stage_b_packet_state VALUES(1,'2026-05-03 12:00:00','COMPLETE',1),
                (3,'2026-05-02 12:00:00','COMPLETE',1),(4,'2026-04-01','COMPLETE',0),
                (5,'2026-01-01','CLAIMED',1),(NULL,'2026-01-03','COMPLETE',1);
        """)
        dates = review_dates(db)
        local = lambda t: db.execute("SELECT date(?,'localtime')", (t + " 12:00:00",)).fetchone()[0]
        self.assertEqual(set(dates), {1, 2, 3})
        self.assertEqual(dates[1], (local("2025-10-05"), local("2026-05-03")))
        self.assertEqual(dates[3][0], dates[3][1])

    def test_capability_method_and_gate_are_disjoint_from_review_total(self):
        self.summary["capability_entities"].append({
            "capability_id": "PUBLIC_PAPER_RESEARCH", "personal_states": ["AVAILABLE"],
            "implementations": [{"source_name": "one/tool"}, {"source_name": "one/locked"},
                                {"source_name": "one/old", "lifecycle_state": "RETIRED"}],
        })
        self.summary["method_entities"].append({"method_id": "BMAD_VERIFICATION_LOOP", "source_name": "one/method"})
        cards = [{"repository_id": i, "repository": name, "human_category": "ARCHIVED"}
                 for i, name in enumerate(["one/TOOL", "one/locked", "one/method", "one/old"])]
        cards[1].update(human_category="HUMAN_DECISION", decision_kind="PERMISSION_REVIEW")
        explain(self.root, self.summary, cards, {0: ("2026-01-01", "2026-02-02"), 11: ("", "")},
                today=date(2026, 2, 2))
        self.assertEqual([c["brief"]["outcome"] for c in cards], ["tools", "pending", "methods", "held"])
        self.assertEqual(cards[1]["brief"]["reason"], "permissions")
        self.assertEqual(self.summary["reviews"]["from"], "2026-01-31")
        self.assertEqual([p["name"] for p in self.summary["reviews"]["projects"]], ["one/TOOL", None])

    def test_only_confirmed_execution_or_isolated_pass_counts_as_completed(self):
        record = {"outcome": "MARGINAL", "status": "SANDBOX_EVALUATED", "candidate_execution": True}
        self.assertEqual(trial_record({}, record), "little")
        for field in ["candidate_execution", "status"]:
            self.assertEqual(trial_record({}, {**record, field: "NOT_RUN"}), "none")
        self.assertEqual(trial_record({"isolated_test_status": "PASS"}, {}), "passed")
        self.assertEqual(trial_record({"static_analysis_status": "PASS"}, {}), "none")
        failed = dict(record, status="TRIAL_FAILED", candidate_execution="BUILD_OR_RUNTIME_ATTEMPTED")
        self.assertEqual(trial_record({}, failed), "incomplete")
        card = {"repository": "some/tool", "human_category": "ARCHIVED", "opportunity": {"trial_observation": failed}}
        explain(self.root, self.summary, [card], {})
        self.assertEqual(card["brief"]["reason"], "incomplete")
        self.assertEqual(card["brief"]["outcome"], "held")

    def test_local_short_description_expires_on_source_change_and_never_approves(self):
        card = {"repository": "one/item", "decision_kind": "FEEDBACK", "human_category": "HUMAN_DECISION",
                "human_summary": "Check documentation via MCP & Docker", "pinned_version": "v1",
                "opportunity": {"why_people_care": "可以用 CLI 获取最新结果。"}}
        note = {"title": "检查说明书", "advice": "有合适的任务再试。", "outcome": "tools", "ask": "<b>坏标签</b>"}
        self.notes.write_text(json.dumps({brief_key(card): note}), encoding="utf8")
        explain(self.root, self.summary, [card], {})
        self.assertEqual(card["brief"]["title"], note["title"])
        self.assertEqual(card["brief"]["outcome"], "pending")
        self.assertNotIn("detail", card["brief"])
        self.assertNotIn("ask", card["brief"])
        card.update(human_category="ARCHIVED", decision_kind=None, human_decision={"label": "WATCH"})
        explain(self.root, self.summary, [card], {})
        self.assertEqual(card["brief"]["title"], note["title"])
        self.assertNotIn("advice", card["brief"])
        card["pinned_version"] = "v2"
        explain(self.root, self.summary, [card], {})
        self.assertNotEqual(card["brief"]["title"], note["title"])
        self.assertNotIn("MCP", str(card["brief"]))
        self.assertNotIn("detail", card["brief"])

    def test_failed_check_does_not_imply_a_completed_software_trial(self):
        cards = [{"repository": f"owner/item{i}", "human_category": "VALIDATION_FAILED", "trial_record": trial}
                 for i, trial in enumerate(["none", "incomplete", "little"])]
        explain(self.root, self.summary, cards, {})
        self.assertIn("尚无试用记录", cards[0]["brief"]["label"])
        self.assertEqual(cards[1]["brief"]["reason"], "incomplete")
        self.assertEqual(cards[2]["brief"]["label"], "验证没通过")
        self.assertTrue(all(c["brief"]["outcome"] == "held" for c in cards))

    def test_plain_language_is_available_without_local_notes(self):
        card = {"repository": "owner/tool", "human_category": "EVALUATION_SUGGESTED",
                "opportunity": {"what_it_enables": "逐条核对引文", "why_people_care": "找出没有出处的数字。",
                                "next_action": "METHOD_TRIAL_RECOMMENDED"}}
        for data in ["not JSON", "[]", " " * 1_000_001]:
            self.notes.write_text(data, encoding="utf8")
            explain(self.root, self.summary, [card], {})
            self.assertEqual(card["brief"]["title"], "逐条核对引文")
            self.assertEqual(card["brief"]["detail"], "找出没有出处的数字。")
            self.assertEqual(card["brief"]["outcome"], "ideas")
            self.assertEqual(self.summary["reviews"]["projects"], [])
