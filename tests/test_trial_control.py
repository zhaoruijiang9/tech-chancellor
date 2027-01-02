"""Pause and readiness checks use only fake clients and empty local queues."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from pti.activation_worker import activate_completed_trial, run_activation_worker
from pti.autonomous_trial import run_auto_trial
from pti.capability_trial import run_trial
from pti.common_runtime import RuntimeUnavailable
from pti.entrypoint import main
from pti.secure_execution import SandboxRejected
from pti.trial_control import trial_policy
from pti.trial_preparation import prepare_opportunity
from pti.trial_readiness import check_trials, ensure_trial_engine


class TrialControlTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        (self.root / "state/secure_execution/docker-config").mkdir(parents=True)
        self.control = self.root / "state/trial-control.local.json"
        (self.root / "state/secure_execution.local.json").write_text("{}", encoding="utf-8")

    def policy(self, mode, start=False):
        self.control.write_text(json.dumps({"version": 1, "mode": mode, "start_docker_when_needed": start}),
                                encoding="utf-8")

    def test_policy_cannot_be_enabled_by_malformed_or_truncated_file(self):
        self.assertEqual(trial_policy(self.root), {"mode": "AUTO", "start_docker_when_needed": False})
        for entry in ("", "{}", "a" * 2049, "null", '{"mode":"AUTO","version":true,"start_docker_when_needed":true}'):
            self.control.write_text(entry, encoding="utf-8")
            self.assertEqual(trial_policy(self.root)["reason"], "INVALID_TRIAL_CONTROL")
            self.assertFalse(trial_policy(self.root)["start_docker_when_needed"])
            self.assertEqual(run_auto_trial(self.root, None)["status"], "PAUSED")

    def test_pause_blocks_every_automatic_path_before_queue_fetch_model_or_startup(self):
        self.policy("CHECK_ONLY", True)
        self.assertFalse(trial_policy(self.root)["start_docker_when_needed"])
        with patch("pti.autonomous_trial._run_auto_trial_one") as worker, \
             patch("pti.trial_preparation._prepare") as prepare, \
             patch("pti.trial_readiness.DockerWSL2Backend") as docker:
            self.assertFalse(run_auto_trial(self.root, None)["candidate_execution"])
            self.assertEqual(run_activation_worker(self.root, None), [{"status": "PAUSED"}])
            self.assertEqual(activate_completed_trial(self.root, None, 1, {}, {})["status"], "PAUSED")
            self.assertEqual(prepare_opportunity(self.root, None, {})["status"], "PAUSED")
            with self.assertRaisesRegex(ValueError, "TRIALS_PAUSED"):
                run_trial(self.root, None, 1, None, None, {}, None, "", 1)
            with self.assertRaisesRegex(RuntimeUnavailable, "CHECK_ONLY"):
                ensure_trial_engine(self.root)
            for action in ("activation-run", "gap-activate"):
                with patch("sys.argv", ["run.py", action]), contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(self.root), 0)
                    self.assertFalse(json.loads(output.getvalue())["candidate_execution"])
            for stub in (worker, prepare, docker):
                stub.assert_not_called()
        self.assertFalse((self.root / "state/intelligence.db").exists())

    @patch("pti.trial_readiness._desktop_application", return_value=Path("fake"))
    @patch("pti.trial_readiness._start_desktop")
    @patch("pti.trial_readiness._local_docker_info")
    @patch("pti.trial_readiness.DockerWSL2Backend")
    def test_start_only_with_opt_in_stopped_and_time_then_recheck_original_limits(self, client, info, start, app):
        ensure_trial_engine(self.root)
        info.assert_not_called()
        self.policy("AUTO", True)
        for status in ("RUNNING", "UNKNOWN"):
            info.return_value = {"status": status}
            ensure_trial_engine(self.root)
        info.return_value = {"status": "STOPPED"}
        with self.assertRaisesRegex(RuntimeUnavailable, "BUDGET_EXHAUSTED"):
            ensure_trial_engine(self.root, {"deadline": time.monotonic() + 1})
        start.assert_not_called()
        client.return_value.health.side_effect = SandboxRejected("BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST")
        with self.assertRaisesRegex(RuntimeUnavailable, "BACKEND_CHANGED_REPEAT_CONTAINMENT_TEST"):
            ensure_trial_engine(self.root)
        start.assert_called_once()
        self.assertEqual(client.return_value.health.call_count, 4)
        app.return_value = None
        with self.assertRaisesRegex(RuntimeUnavailable, "DESKTOP_INSTALL_NOT_CONFIRMED"):
            ensure_trial_engine(self.root)
        start.assert_called_once()

    @patch("pti.trial_readiness._desktop_application", return_value=Path("fake"))
    @patch("pti.trial_readiness._start_desktop")
    @patch("pti.trial_readiness._verified_config", return_value=({}, {}))
    @patch("pti.trial_readiness.registered_python", return_value={"image": "verified_python"})
    @patch("pti.trial_readiness.load_profile", return_value=({"node_image": "verified_node"}, {}))
    @patch("pti.trial_readiness.DockerWSL2Backend")
    def test_check_only_inspects_local_images_without_pull_and_sanitizes_errors(self, client, profile, py, verified, start, app):
        self.policy("AUTO", True)
        backend = client.return_value
        backend.health.return_value = {"status": "HEALTHY", "server_version": "1"}
        backend.config = {"approved_images": ["verified_cli"]}
        backend._call.return_value = (0, "linux/amd64", "")
        result = check_trials(self.root)
        self.assertEqual(result["status"], "READY")
        self.assertFalse(result["candidate_execution"])
        self.assertEqual([call.args[-1] for call in backend._call.call_args_list],
                         ["verified_cli", "verified_python", "verified_node"])
        for call in backend._call.call_args_list:
            self.assertEqual(call.args[:2], ("image", "inspect"))
        profile.side_effect = SandboxRejected("profile-secret")
        self.assertEqual(check_trials(self.root)["runtimes"]["NODE"], "RISK_PROFILE_UNVERIFIED")
        backend._call.return_value = (1, "", "No such image: private")
        self.assertEqual(check_trials(self.root)["runtimes"]["CLI"], "IMAGE_NOT_FOUND")
        backend.health.side_effect = SandboxRejected("DOCKER_COMMAND_FAILED_info:do-not-log")
        result = check_trials(self.root)
        self.assertEqual(result["engine"], "ENGINE_UNREACHABLE")
        self.assertNotIn("do-not-log", str(result))
        start.assert_not_called()

    def test_new_and_waiting_sources_take_turns_and_download_errors_are_not_completed_trials(self):
        rows = [{"opportunity_id": key, "next_action": "PREPARATION_UNAVAILABLE" if retry else "TRIAL_RECOMMENDED",
                 "observed_at": day, "source":{"type":"OTHER"}, "risk":{"tier":1},
                 "automatic_trial":{"at":day} if retry else None}
                for key, day, retry in (("retry2","02",True),("new2","06",False),
                                        ("retry1","01",True),("new1","05",False))]
        unavailable = {"status":"PREPARATION_UNAVAILABLE","reason":"TIMEOUT","preparation_invoked":True}
        with patch("pti.autonomous_trial.list_opportunities", return_value={"items":rows}), \
             patch("pti.autonomous_trial._prepared_review", return_value=(None,None)), \
             patch("pti.trial_preparation.prepare_opportunity", return_value=unavailable) as prepare:
            report = run_auto_trial(self.root, None, max_preparations=4)
        self.assertEqual([c.args[2]["opportunity_id"] for c in prepare.call_args_list],
                         ["new1","retry1","new2","retry2"])
        self.assertEqual(report["trials_run"], 0)
        self.assertEqual(report["status"], "PREPARATION_UNAVAILABLE")

    def test_prior_failed_preparation_does_not_block_every_other_project(self):
        from test_proactive_trial_renewal import ProactiveTrialTests
        fixture = ProactiveTrialTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with patch("pti.trial_preparation._prepare", side_effect=RuntimeUnavailable("ENGINE_UNREACHABLE")) as prepare:
            first = prepare_opportunity(fixture.root, fixture.db, fixture.op, now="2026-01-01T00:00:00Z")
            waiting = prepare_opportunity(fixture.root, fixture.db, fixture.op, now="2026-01-01T01:00:00Z")
            later = prepare_opportunity(fixture.root, fixture.db, fixture.op, now="2026-01-01T05:00:00Z")
        self.assertTrue(first["infrastructure_failure"])
        self.assertFalse(waiting["preparation_invoked"])
        self.assertFalse(waiting["infrastructure_failure"])
        self.assertTrue(later["preparation_invoked"])
        self.assertEqual(prepare.call_count, 2)
