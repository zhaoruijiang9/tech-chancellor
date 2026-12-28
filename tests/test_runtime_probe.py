import os
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pti.runtime_probe import probe_codex, probe_docker, process_metrics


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

    def test_docker_probe_reports_running_and_stopped(self):
        with patch("pti.runtime_probe.shutil.which", return_value=r"C:\docker.exe"), \
             patch("pti.runtime_probe.subprocess.run",
                   return_value=SimpleNamespace(returncode=0, stdout="27.0.1\n", stderr="")):
            self.assertEqual(probe_docker(ttl=0)["status"], "RUNNING")
        with patch("pti.runtime_probe.shutil.which", return_value=r"C:\docker.exe"), \
             patch("pti.runtime_probe.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 1, "", "daemon not running")):
            self.assertEqual(probe_docker(ttl=0)["status"], "STOPPED")


if __name__ == "__main__":
    unittest.main()
