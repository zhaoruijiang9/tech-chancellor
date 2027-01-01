import json
import os
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pti.runtime_probe import _local_docker_info, probe_codex, probe_docker, process_metrics
from pti.secure_execution import ENDPOINT


class RuntimeProbeTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows process metrics")
    def test_process_metrics_reports_alive_process(self):
        metrics = process_metrics(os.getpid())
        self.assertIsNotNone(metrics)
        self.assertTrue(metrics["alive"])
        self.assertGreaterEqual(metrics["cpu_seconds"], 0)

    @unittest.skipUnless(os.name == "nt", "Windows process metrics")
    def test_process_metrics_reports_missing_process(self):
        metrics = process_metrics(999_999_999)
        self.assertTrue(metrics is None or not metrics["alive"])

    def test_codex_probe_reports_unreachable_network(self):
        with patch("pti.runtime_probe.shutil.which", return_value=r"C:\codex.cmd"), \
             patch("pti.runtime_probe.socket.create_connection", side_effect=OSError("blocked")):
            result = probe_codex(ttl=0)
        self.assertEqual(result["status"], "CONFIGURED")
        self.assertEqual(result["network"], "UNREACHABLE")

    def test_local_probe_is_bound_to_the_trial_engine_and_filters_host_data(self):
        info = {"ServerVersion": "27.0.1", "KernelVersion": "example-WSL2",
                "OSType": "linux", "MemoryLimit": True, "PidsLimit": True,
                "CpuCfsQuota": True}
        response = json.dumps(dict(info, Username="private", RegistryConfig={"token": "private"}))
        with patch.dict(os.environ, {"DOCKER_HOST": "tcp://unused.invalid", "DOCKER_CONTEXT": "other",
                                     "DOCKER_AUTH_CONFIG": "private"}), \
                patch("pti.runtime_probe.subprocess.run",
                      return_value=subprocess.CompletedProcess([], 0, response, "")) as run:
            result = _local_docker_info("docker.exe")
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["docker.exe", "--host", ENDPOINT, "info", "--format", "{{json .}}"])
        self.assertFalse({"DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_AUTH_CONFIG"} & set(run.call_args.kwargs["env"]))
        self.assertEqual(result["engine"], info)
        self.assertNotIn("private", json.dumps(result))

    def test_local_permission_error_does_not_imply_stopped(self):
        with patch("pti.runtime_probe.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 1, "", "Access is denied")):
            self.assertEqual(_local_docker_info("docker.exe")["status"], "UNKNOWN")

    def test_docker_probe_reports_running_and_stopped(self):
        version = json.dumps({"ServerVersion": "27.0.1"}) if os.name == "nt" else "27.0.1"
        with patch("pti.runtime_probe.shutil.which", return_value=r"C:\docker.exe"), \
             patch("pti.runtime_probe.subprocess.run",
                   return_value=SimpleNamespace(returncode=0, stdout=version, stderr="")):
            self.assertEqual(probe_docker(ttl=0)["status"], "RUNNING")
        with patch("pti.runtime_probe.shutil.which", return_value=r"C:\docker.exe"), \
             patch("pti.runtime_probe.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 1, "", "daemon not running")):
            self.assertEqual(probe_docker(ttl=0)["status"], "STOPPED")


if __name__ == "__main__":
    unittest.main()
