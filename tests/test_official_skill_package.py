import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti import official_skill_package as p
from pti.local_inventory import _git_blob


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / "config").mkdir()
        self.commit = "a" * 40
        self.pin = "b" * 40
        self.data = b"official skill"
        self.entry = {"name": "demo", "package_tree": self.pin, "entry_blob": _git_blob(self.data),
                      "url": p.REPO + "/tree/" + self.commit + "/" + p.PREFIX + "demo",
                      "local_status": "ENTRY_EXACT_MATCH", "protected": False, "managed": False}
        self.tree = {"sha": self.pin, "truncated": False, "tree": [
            {"path": "SKILL.md", "type": "blob", "mode": "100644", "sha": self.entry["entry_blob"], "size": len(self.data)}]}
        self.catalog = {"commit": self.commit, "status": "OBSERVED", "observed_at": "t", "skills": [self.entry]}
        self.policy = {"enabled": True, "official_skill_catalog": True,
                       "official_pins": {"demo": {"url": self.entry["url"],
                                                  "files": {"SKILL.md": self.entry["entry_blob"]}}}}
        (self.root / "config/local_inventory.json").write_text(json.dumps(self.policy), encoding="utf8")
        for name in (p.COMPLETE, p.LATEST):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(json.dumps(self.catalog), encoding="utf8")

    def test_bad_paths_and_special_modes(self):
        for row in ({"path": "../evil", "type": "blob", "mode": "100644", "sha": "c"*40, "size": 1},
                    {"path": "link", "type": "blob", "mode": "120000", "sha": "c"*40, "size": 1},
                    {"path": "skill.md", "type": "blob", "mode": "100644", "sha": "c"*40, "size": 1}):
            with self.assertRaises(ValueError):
                p.validate_tree({**self.tree, "tree": self.tree["tree"] + [row]}, self.entry)
        with self.assertRaises(ValueError):
            p.validate_tree({**self.tree, "truncated": True}, self.entry)

    def test_cache_does_not_fetch_and_refuses_stale_pin(self):
        with patch.object(p, "_fetch_json", return_value=self.tree) as fetch:
            result = p.inspect_package(self.root, "demo")
            self.assertEqual(result["status"], "VERIFIED_PACKAGE_METADATA")
            self.assertFalse(result["executed"])
            fetch.assert_called_once()
        with patch.object(p, "_fetch_json", side_effect=AssertionError("no network")):
            self.assertTrue(p.inspect_package(self.root, "demo", cached=True)["cached"])
            self.catalog["skills"][0]["package_tree"] = "c"*40
            (self.root / p.COMPLETE).write_text(json.dumps(self.catalog), encoding="utf8")
            self.assertEqual(p.inspect_package(self.root, "demo", cached=True)["status"], "NO_MATCHING_PACKAGE_METADATA")

    def test_automatic_observer_cache_first_and_network_backoff(self):
        policy = self.policy
        with patch.object(p, "read_policy", return_value=policy), patch.object(p, "_fetch_json", side_effect=OSError("unavailable")) as fetch:
            self.assertEqual(p.observe_pinned_packages(self.root, "2026-12-29")["status"], "PARTIAL")
            self.assertEqual(p.observe_pinned_packages(self.root, "2026-12-29")["status"], "PARTIAL")
            fetch.assert_called_once()
        with patch.object(p, "read_policy", return_value=policy), patch.object(p, "_fetch_json", return_value=self.tree) as fetch:
            self.assertEqual(p.observe_pinned_packages(self.root, "2026-12-30")["status"], "OBSERVED")
            self.assertTrue(p.observe_pinned_packages(self.root, "2026-12-30")["rows"][0]["cached"])
            fetch.assert_called_once()

    def test_scheduled_comparison_does_not_retain_local_names(self):
        comparison = {"status": "DIFFERENCE_REVIEW_REQUIRED", "matching": 1,
                      "modified": ["changed.py"], "missing": [], "extra_names_only": ["private.txt"]}
        with patch.object(p, "_fetch_json", return_value=self.tree), \
                patch.object(p, "compare_local", return_value=comparison):
            result = p.observe_pinned_packages(self.root, "2026-12-29")
        saved = (self.root / p.STATE / "official-package-maintenance.json").read_text(encoding="utf8")
        self.assertEqual(json.loads(saved), result)
        self.assertNotIn("private.txt", saved)
        self.assertNotIn("changed.py", saved)
        self.assertEqual(result["rows"][0]["local_comparison"]["extra_names_only_count"], 1)

    def test_previous_catalog_cannot_reenable_comparison_or_fetch(self):
        files = p.validate_tree(self.tree, self.entry)
        for change in ({"protected_skills": ["demo"]}, {"retired_intentionally": ["demo"]},
                       {"official_pins": {}}, {"enabled": False},
                       {"official_pins": {"demo": {"url": self.entry["url"].replace(self.commit, "a0"*20),
                                                     "files": {"SKILL.md": self.entry["entry_blob"]}}}}):
            with self.subTest(change=change), patch.object(p, "read_policy", return_value={**self.policy, **change}), \
                    patch.object(p, "inspect_package", side_effect=AssertionError("unexpected fetch")), \
                    patch.object(p, "_safe", side_effect=AssertionError("unexpected traversal")):
                self.assertEqual(p.compare_local(self.root, self.entry, self.catalog, files)["status"], "NOT_COMPARED")
                self.assertFalse(p.observe_pinned_packages(self.root).get("rows"))

    def test_rotates_more_than_two_pins(self):
        for name in ("next", "third"):
            url = self.entry["url"].removesuffix("demo") + name
            self.catalog["skills"].append({**self.entry, "name": name, "url": url})
            self.policy["official_pins"][name] = {"url": url, "files": {"SKILL.md": self.entry["entry_blob"]}}
        (self.root / p.COMPLETE).write_text(json.dumps(self.catalog), encoding="utf8")
        with patch.object(p, "read_policy", return_value=self.policy), patch.object(p, "_fetch_json", return_value=self.tree):
            first = p.observe_pinned_packages(self.root)
            second = p.observe_pinned_packages(self.root)
        self.assertEqual([r["name"] for r in first["rows"]], ["demo", "next"])
        self.assertEqual([r["name"] for r in second["rows"]], ["third", "demo"])

    def test_exact_pin_compare_and_extra_names_without_reading(self):
        home = self.root / "testhome"; dest = home / ".codex/skills/demo"; dest.mkdir(parents=True)
        (dest / "SKILL.md").write_bytes(self.data)
        registry = {"status": "OBSERVED", "registry": {"error_count": 0},
                    "skills": [{"name": "demo", "path": str(dest / "SKILL.md"), "scope": "user",
                                "git_blob": self.entry["entry_blob"], "enabled": True,
                  "source": {"class": "OFFICIAL_PIN", "source": self.entry["url"], "version": self.commit}}]}
        (self.root / p.STATE / "last-complete.json").write_text(json.dumps(registry), encoding="utf8")
        files = p.validate_tree(self.tree, self.entry)
        self.assertEqual(p.compare_local(self.root, self.entry, self.catalog, files, home=home)["status"], "EXACT_FILE_CONTENT_MATCH")
        (dest / "private.txt").write_text("do not read", encoding="utf8")
        result = p.compare_local(self.root, self.entry, self.catalog, files, home=home)
        self.assertEqual(result["extra_names_only"], ["private.txt"])
        self.assertEqual(result["status"], "DIFFERENCE_REVIEW_REQUIRED")
        (dest / "SKILL.md").write_bytes(b"changed")
        self.assertEqual(p.compare_local(self.root, self.entry, self.catalog, files, home=home)["modified"], ["SKILL.md"])
        self.entry["protected"] = True
        self.assertEqual(p.compare_local(self.root, self.entry, self.catalog, files, home=home)["status"], "NOT_COMPARED")


if __name__ == "__main__":
    unittest.main()
