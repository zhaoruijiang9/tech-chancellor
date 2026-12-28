import os
import subprocess
import sys
import time
import unittest

from pti.process_bounds import run_with_tree_timeout


class ProcessBoundsTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows process-tree cleanup")
    def test_timeout_terminates_tree_and_returns_promptly(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            run_with_tree_timeout(["cmd", "/c", "ping -n 30 127.0.0.1 > nul"], timeout=1)
        self.assertLess(time.monotonic() - started, 15)

    def test_success_captures_output_and_input(self):
        code = "import sys; print(sys.stdin.read().strip().upper())"
        completed = run_with_tree_timeout([sys.executable, "-c", code],
                                          input_text="abc", timeout=30)
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(completed.stdout.strip(), "ABC")


if __name__ == "__main__":
    unittest.main()
