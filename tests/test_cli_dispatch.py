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
