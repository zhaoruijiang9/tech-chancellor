import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti import official_release_watch as watch
from pti.official_release_watch import parse_metadata, compare

class ReleaseWatchTests(unittest.TestCase):
    def test_official_stable(self):
        value=parse_metadata({"name":"@openai/codex","version":"0.180.0",
                              "repository":{"url":"git+https://github.com/openai/codex.git"}})
        self.assertEqual(value["version"],"0.180.0")
        self.assertEqual(compare("0.179.0",value["version"]),"REVIEW_AVAILABLE_VERSION")
    def test_reject_unverified_package_and_prerelease(self):
        for version,url in [("0.181.0-alpha.28","git+https://github.com/openai/codex.git"),
                            ("0.180.0","git+https://github.com/example/codex.git")]:
            with self.assertRaises(ValueError):
                parse_metadata({"name":"@openai/codex","version":version,"repository":{"url":url}})
    def test_version_numeric_order_and_unknown(self):
        self.assertEqual(compare("0.9.0","0.180.0"),"REVIEW_AVAILABLE_VERSION")
        self.assertEqual(compare("0.180.0","0.180.0"),"CURRENT_STABLE")
        self.assertEqual(compare(None,"0.180.0"),"LOCAL_VERSION_UNKNOWN")

    def test_notes_require_same_repository_tag_and_stable_release(self):
        release = {"html_url": watch.REPOSITORY + "/releases/tag/rust-v1.2.3", "tag_name": "rust-v1.2.3",
                   "body": "# Changes\n- Improve MCP progress\n- Fix Windows paths",
                   "published_at": "2026-12-10T00:00:00Z", "draft": False, "prerelease": False}
        summary = watch.parse_notes(release, "1.2.3")
        self.assertEqual(set(summary["highlights"]), {"MCP", "WINDOWS"})
        for override in ({"tag_name": "rust-v1.2.4"}, {"html_url": "https://example.com/fake"},
                         {"prerelease": True}, {"draft": True}, {"published_at": "missing"}):
            with self.assertRaises(ValueError):
                watch.parse_notes({**release, **override}, "1.2.3")

    def test_failed_notes_keep_version_comparison_and_last_complete_without_retrying_same_day(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root/"config").mkdir()
            (root/"config/local_inventory.json").write_text(
                '{"enabled":true,"release_notes":true}', encoding="utf-8")
            state = root/watch.STATE
            state.mkdir(parents=True)
            (state/"latest.json").write_text(
                '{"status":"OBSERVED","registry":{"cli_version":"codex-cli/1.1.0"}}', encoding="utf-8")
            baseline = state/"official-release-last-complete.json"
            old = '{"published":{"version":"1.1.0"}}'
            baseline.write_text(old, encoding="utf-8")
            metadata = {"name":"@openai/codex","version":"1.2.3",
                        "repository":{"url":"git+https://github.com/openai/codex.git"}}
            with patch.object(watch, "_fetch_json", side_effect=[metadata, OSError("offline")]) as fetch:
                result = watch.refresh(root, now="2026-12-10T11:00:00Z")
                idle = watch.refresh(root, now="2026-12-10T11:01:00Z")
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(idle["status"], "NOT_DUE")
            self.assertEqual(result["comparison"], "REVIEW_AVAILABLE_VERSION")
            self.assertEqual(watch.release_summary(root)["notes_status"], "UNAVAILABLE")
            self.assertNotIn("offline", json.dumps(result))
            self.assertEqual(baseline.read_text(encoding="utf-8"), old)

    def test_empty_install_does_no_io_outside_project(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(watch, "_fetch_json") as fetch:
            root = Path(directory)
            self.assertEqual(watch.refresh(root)["status"], "DISABLED")
            self.assertEqual(watch.release_summary(root)["status"], "DISABLED")
            fetch.assert_not_called()
            self.assertFalse((root/watch.STATE).exists())


if __name__=="__main__":
    unittest.main()
