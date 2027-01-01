import json
import os
import sqlite3
import tempfile
import unittest
import base64
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from pti.health import health_report, _natural_validation, _task
from pti.capability_intelligence import CapabilityStore
from pti.storage import Database


class HealthReportTests(unittest.TestCase):
    def test_blocked_trials_count_only_the_intact_latest_sequence(self):
        from pti.health import _blocked_trial_runs
        from pti.opportunity_intelligence import _digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            directory = root / "state/autonomous-loop"
            directory.mkdir(parents=True)

            def receipt(n, **overrides):
                cycle = {"cycle_id": f"opportunity-{n:012x}", "trials_run": 0,
                         "completed_at": f"2026-12-01T00:00:{n:02d}Z",
                         "execution_origin": "CLI_OR_SCHEDULER_UNVERIFIED",
                         "automatic_trial": {"status": "RUNTIME_UNAVAILABLE"}, **overrides}
                cycle["evidence_digest"] = _digest(cycle)
                path = directory / ("cycle-" + cycle["cycle_id"] + ".json")
                path.write_text(json.dumps(cycle), encoding="utf8")
                os.utime(path, (1_700_000_000 + n, 1_700_000_000 + n))
                return cycle

            receipt(1)
            receipt(2, trials_run=1)
            receipt(3)
            latest = receipt(4)
            self.assertEqual(_blocked_trial_runs(root, latest), 2)
            receipt(2, execution_origin="DEVELOPMENT")
            self.assertEqual(_blocked_trial_runs(root, latest), 2)
            receipt(2)
            # Corrupt the middle receipt while preserving the file order.
            victim = directory / "cycle-opportunity-000000000002.json"
            victim.write_text(victim.read_text(encoding="utf8").replace("2026-", "2025-"), encoding="utf8")
            os.utime(victim, (1_700_000_002, 1_700_000_002))
            self.assertEqual(_blocked_trial_runs(root, latest), 2)
            receipt(2)
            self.assertEqual(_blocked_trial_runs(root, latest), 4)
            self.assertEqual(_blocked_trial_runs(root, dict(latest, trials_run=2)), 0)
            self.assertEqual(_blocked_trial_runs(root, dict(latest, evidence_digest="bad")), 1)
            self.assertEqual(_blocked_trial_runs(root, receipt(5, automatic_trial={"status": "IDLE"})), 0)

    def test_scheduler_detection_uses_structured_facts_instead_of_localized_labels(self):
        name = r"\PersonalTechIntelligence\PTI-Radar-Scan"
        facts = {"name": name, "status": "Ready", "last_result": "2147946720",
                 "action": r'wscript.exe "D:\personal-tech-intelligence\scripts\run_hidden.vbs"'}
        with patch("pti.health.os.name", "nt"), patch("pti.health.subprocess.run", return_value=SimpleNamespace(
                returncode=0, stdout=json.dumps({**facts, "last_result": "-2147020576"}))) as query:
            self.assertEqual(_task(name), facts)
        script = base64.b64decode(query.call_args.args[0][-1]).decode("utf-16-le")
        self.assertIn("Schedule.Service", script)
        self.assertNotIn("schtasks", script)

    def test_real_catchup_chain_passes_and_manual_origin_still_cannot_pass(self):
        snapshot = json.loads((Path(__file__).parent / "fixtures/chancellor-catchup-20261012.json").read_text())
        result = _natural_validation(snapshot)
        self.assertEqual(result["status"], "NATURAL_VALIDATION_PASS")
        self.assertEqual(result["instance_id"], "{f3e77876-ffd4-494d-8359-6c6605c4e578}")
        self.assertEqual(result["last_failure"]["id"], 332)
        snapshot["events"].append({"id": 110, "record_id": 80812,
                                  "instance_id": result["instance_id"], "at": "2026-10-12T02:12:11Z"})
        self.assertEqual(_natural_validation(snapshot)["status"], "NATURAL_VALIDATION_FAILED")

    @staticmethod
    def scheduler_snapshot():
        return {"name": r"\PersonalTechIntelligence\PTI-Chancellor", "event_status": "READABLE",
                "start_when_available": True,
                "events": [{"id": 153, "record_id": 10, "at": "2026-10-07T03:58:22Z"}]}

    @staticmethod
    def scheduler_chain(origin=107, result="0"):
        return [{"id": event_id, "record_id": 20 + index, "at": "2026-10-09T00:00:00Z",
                 "instance_id": "one-instance", "result_code": result if event_id == 201 else None}
                for index, event_id in enumerate([origin, 100, 200, 201, 102])]

    def test_only_complete_successful_timer_chain_revalidates_natural_failure(self):
        snapshot = self.scheduler_snapshot()
        for chain in (self.scheduler_chain(origin=110), self.scheduler_chain()[:-1],
                      self.scheduler_chain(result="1")):
            with self.subTest(chain=chain):
                snapshot["events"] = self.scheduler_snapshot()["events"] + chain
                self.assertEqual(_natural_validation(snapshot)["status"], "NATURAL_VALIDATION_FAILED")
        # A completion from another instance cannot complete this timer run.
        mixed = self.scheduler_chain()
        mixed[-1]["instance_id"] = "other-instance"
        snapshot["events"] = self.scheduler_snapshot()["events"] + mixed
        self.assertEqual(_natural_validation(snapshot)["status"], "NATURAL_VALIDATION_FAILED")
        snapshot["events"] = self.scheduler_snapshot()["events"] + self.scheduler_chain()
        result = _natural_validation(snapshot)
        self.assertEqual(result["status"], "NATURAL_VALIDATION_PASS")
        self.assertEqual(result["last_failure"]["record_id"], 10)
        snapshot["event_status"] = "UNAVAILABLE"
        self.assertEqual(_natural_validation(snapshot)["status"], "NOT_EVALUATED")

    def test_health_preserves_failure_through_fix_and_manual_success_until_natural_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            Database(root / "state/intelligence.db").initialize()
            snapshot = self.scheduler_snapshot()
            fix = {"task_name": snapshot["name"], "applied_at": "2026-10-08T11:00:00Z",
                   "changed_setting": "StartWhenAvailable", "after": True, "definition_delta_verified": True}
            def task(name):
                return {"name": name, "action": str(root), "last_result": "0", "status": "Ready"}
            with patch("pti.health._task", side_effect=task), patch("pti.health._scheduler_evidence",
                    return_value={snapshot["name"]: snapshot}):
                report = health_report(root)
                self.assertIn("SCHEDULER_NATURAL_VALIDATION_FAILED", report["issues"])
                (root / "state/scheduler-repair.json").write_text(json.dumps(fix), encoding="utf-8")
                snapshot["events"] += self.scheduler_chain(origin=110)
                report = health_report(root)
                self.assertIn("SCHEDULER_NATURAL_REVALIDATION_PENDING", report["issues"])
                self.assertEqual(report["tasks"][1]["natural_validation"]["last_failure"]["record_id"], 10)
                snapshot["start_when_available"] = False
                self.assertIn("SCHEDULER_NATURAL_VALIDATION_FAILED", health_report(root)["issues"])
                snapshot["start_when_available"] = True
                snapshot["events"] = self.scheduler_snapshot()["events"] + self.scheduler_chain()
                report = health_report(root)
                self.assertEqual(report["tasks"][1]["natural_validation"]["status"], "NATURAL_VALIDATION_PASS")
                self.assertNotIn("SCHEDULER_NATURAL_REVALIDATION_PENDING", report["issues"])
                snapshot["events"].append({"id": 332, "record_id": 30, "at": "2026-10-09T01:00:00Z"})
                self.assertIn("SCHEDULER_NATURAL_VALIDATION_FAILED", health_report(root)["issues"])

    def test_upstream_failure_is_visible_without_reclassifying_radar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "chancellor_pending").mkdir()
            path = root / "state" / "intelligence.db"
            Database(path).initialize()
            store = CapabilityStore(path)
            store.upsert_source("github:1", "GITHUB_REPOSITORY", "owner/tool", "https://github.com/owner/tool", 1)
            store.record_source_failure("github:1", "2026-09-29T01:00:00Z", "NETWORK", "NETWORK_ERROR")
            store.record_upstream_run({
                "run_id": "upstream-1",
                "started_at": "2026-09-29T01:00:00Z",
                "completed_at": "2026-09-29T01:01:00Z",
                "status": "FAILED",
                "checked": 0,
                "baseline_captured": 0,
                "no_change": 0,
                "changes_detected": 0,
                "failures": 1,
                "request_count": 1,
                "failure_class": "NETWORK",
            })
            with patch("pti.health._task", return_value={"name": "task", "last_result": "0"}):
                report = health_report(root)
            self.assertEqual(report["status"], "DEGRADED")
            self.assertIn("UPSTREAM_CHECK_NETWORK_FAILED", report["issues"])
            self.assertEqual(report["latest_upstream_run"]["status"], "FAILED")
            store.record_upstream_run({"run_id": "idle", "started_at": "2026-09-30T00:00:00Z",
                                      "completed_at": "2026-09-30T00:00:00Z", "status": "NO_CHANGE",
                                      "checked": 0, "request_count": 0, "baseline_captured": 0,
                                      "no_change": 0, "changes_detected": 0, "failures": 0,
                                      "failure_class": None})
            with patch("pti.health._task", return_value={"name": "task", "last_result": "0"}):
                report = health_report(root)
            self.assertEqual(report["background_processing_health"], "DEGRADED")
            self.assertIn("UPSTREAM_UNRESOLVED_FAILURE", report["issues"])

    def test_mixed_legacy_and_new_deferrals_never_look_like_additional_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "chancellor_pending").mkdir()
            path = root / "state" / "intelligence.db"
            Database(path).initialize()
            store = CapabilityStore(path)
            for rid in (1, 2, 3):
                store.upsert_source(f"github:{rid}", "GITHUB_REPOSITORY", f"owner/name{rid}",
                                    f"https://github.com/owner/name{rid}", rid)
            at = "2026-09-29T01:00:00Z"
            store.record_source_failure("github:1", at, "SYSTEM", "RATE_LIMIT_DEFERRED")
            store.record_source_failure("github:2", at, "UNAVAILABLE", "HTTP_404")
            store.record_upstream_run({"run_id": "upstream", "started_at": at, "completed_at": at,
                                       "status": "PARTIAL_FAILURE", "checked": 1, "baseline_captured": 1,
                                       "no_change": 0, "changes_detected": 0, "failures": 0, "request_count": 3,
                                       "deferred": 2, "deferred_reason": "REQUEST_BUDGET_EXCEEDED",
                                       "deferred_source_ids": ["github:1", "github:3"]})
            with patch("pti.health._task", return_value={"name": "task", "last_result": "0"}):
                report = health_report(root)
            self.assertEqual(report["upstream_deferred_count"], 2)
            self.assertEqual([x["source_id"] for x in report["unresolved_upstream_sources"]], ["github:2"])
            self.assertIn("UPSTREAM_DEFERRED", report["issues"])
            self.assertIn("UPSTREAM_UNRESOLVED_FAILURE", report["issues"])
            self.assertNotIn("UPSTREAM_CHECK_SYSTEM_FAILED", report["issues"])
            self.assertEqual(report["latest_upstream_run"]["deferred_count"], 2)

    def test_health_report_separates_legacy_history_from_runtime_health(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "state").mkdir()
            (root / "chancellor_pending").mkdir()
            connection = sqlite3.connect(root / "state" / "intelligence.db")
            connection.executescript("""
                CREATE TABLE scan_runs (run_id TEXT, started_at TEXT, completed_at TEXT);
                CREATE TABLE stage_b_runs (run_id TEXT, started_at TEXT, completed_at TEXT);
                CREATE TABLE chancellor_decision_history (github_repository_id INTEGER);
                INSERT INTO scan_runs VALUES ('s1', '2026-08-30T00:00:00Z', '2026-08-30T00:01:00Z');
                INSERT INTO stage_b_runs VALUES ('b1', '2026-08-30T00:02:00Z', '2026-08-30T00:03:00Z');
                INSERT INTO chancellor_decision_history VALUES (1);
                INSERT INTO chancellor_decision_history VALUES (1);
            """)
            connection.close()
            with patch("pti.health._task", return_value={"name": "task", "last_result": "0"}):
                result = health_report(root)
            self.assertEqual(result["status"], "DEGRADED_HISTORY_ONLY")
            self.assertIn("LEGACY_DUPLICATE_HISTORY_PRESERVED", result["issues"])
