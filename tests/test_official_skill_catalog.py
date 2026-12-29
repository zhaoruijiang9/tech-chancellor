import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti import official_skill_catalog as c
from pti.local_inventory import _git_blob


COMMIT = "a" * 40
TREE = "b" * 40
FOLDER = "c" * 40
ENTRY = "d" * 40
NAME = "pdf"


def tree(name=NAME, folder=FOLDER, entry=ENTRY):
    return {"sha": TREE, "truncated": False, "tree": [
        {"path": c.PREFIX + name, "type": "tree", "sha": folder},
        {"path": c.PREFIX + name + "/SKILL.md", "type": "blob", "sha": entry},
        {"path": c.PREFIX + name + "/nested/SKILL.md", "type": "blob", "sha": ENTRY},
        {"path": "skills/.system/demo/SKILL.md", "type": "blob", "sha": ENTRY}]}


def manifest(rows, status="OBSERVED", errors=0):
    return {"status": status, "registry": {"error_count": errors}, "skills": rows}


class OfficialSkillCatalogTests(unittest.TestCase):
    def test_complete_tree_and_exact_scope(self):
        value = c.parse_catalog(tree(), COMMIT, TREE)
        self.assertEqual(len(value["skills"]), 1)
        row = value["skills"][0]
        self.assertEqual(row["entry_blob"], ENTRY)
        self.assertEqual(row["package_tree"], FOLDER)
        self.assertIn(COMMIT, row["url"])
        for changed in ({"truncated": True}, {"sha": "0" * 40}, {"tree": [tree()["tree"][1]]}):
            with self.assertRaises(ValueError):
                c.parse_catalog({**tree(), **changed}, COMMIT, TREE)

    def test_git_links_and_incomplete_packages_cannot_replace_a_baseline(self):
        for index, mode in ((0, "160000"), (1, "120000")):
            value = tree()
            value["tree"][index]["mode"] = mode
            with self.assertRaises(ValueError):
                c.parse_catalog(value, COMMIT, TREE)
        partial = tree()
        partial["tree"].append({"type": "tree", "path": c.PREFIX + "new", "sha": FOLDER})
        with self.assertRaises(ValueError):
            c.parse_catalog(partial, COMMIT, TREE)

    def test_failed_report_does_not_commit_catalogue_or_swallow_change(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "config").mkdir()
            (root / "config/local_inventory.json").write_text(
                '{"enabled":true,"official_skill_catalog":true}', encoding="utf-8")
            first = c.parse_catalog(tree(), COMMIT, TREE)
            next_tree = "e" * 40
            second = c.parse_catalog({**tree(folder="f" * 40), "sha": next_tree}, COMMIT, next_tree)
            persist = c._atomic

            def fail_report(root, path, data):
                if path.suffix == ".md":
                    raise OSError("sensitive files")
                persist(root, path, data)

            with patch.object(c, "fetch_catalog", side_effect=[first, second, second]):
                c.refresh(root, "2026-12-01T03:00:00Z")
                with patch.object(c, "_atomic", side_effect=fail_report):
                    failure = c.refresh(root, "2026-12-02T03:00:00Z")
                self.assertEqual(failure["status"], "PARTIAL")
                self.assertNotIn("sensitive", str(failure))
                self.assertEqual(c.catalog_summary(root)["last_complete"], "2026-12-01T03:00:00Z")
                retry = c.refresh(root, "2026-12-03T03:00:00Z")
                self.assertEqual(retry["new_or_changed"], [NAME])

    def test_initial_baseline_not_novel_and_changed_package_even_same_entry(self):
        original = c.parse_catalog(tree(), COMMIT, TREE)
        first = c.compare_catalog(original, manifest([]), {}, {})
        self.assertTrue(first["baseline"])
        self.assertEqual(first["new_or_changed"], [])
        self.assertEqual(first["skills"][0]["local_status"], "NOT_IN_HOME_REGISTRY")
        altered = c.parse_catalog(tree(folder="f" * 40), COMMIT, TREE)
        second = c.compare_catalog(altered, manifest([]), {}, first)
        self.assertEqual(second["new_or_changed"], [NAME])
        self.assertEqual(second["skills"][0]["upstream_delta"], "CHANGED")

    def test_managed_namespace_and_unknown_and_protected_and_exact(self):
        source = c.parse_catalog(tree(), COMMIT, TREE)
        plugin = {"name": "pdf:pdf", "plugin_id": "pdf@host", "enabled": True, "git_blob": "0"*40}
        row = c.compare_catalog(source, manifest([plugin]), {}, {})["skills"][0]
        self.assertEqual(row["local_status"], "MANAGED_NAME_MATCH_NO_DIRECT_UPDATE")
        self.assertTrue(row["managed"])
        self.assertEqual(row["package_equivalence"], "NOT_PROVEN")
        row = c.compare_catalog(source, manifest([plugin], errors=1), {}, {})["skills"][0]
        self.assertEqual(row["local_status"], "LOCAL_REGISTRY_UNKNOWN")
        row = c.compare_catalog(source, manifest([]), {"retired_intentionally": [NAME]}, {})["skills"][0]
        self.assertEqual(row["local_status"], "INTENTIONALLY_RETIRED")
        exact = {"name": NAME, "enabled": True, "git_blob": ENTRY}
        row = c.compare_catalog(source, manifest([exact]), {"protected_skills": [NAME]}, {})["skills"][0]
        self.assertEqual(row["local_status"], "ENTRY_EXACT_MATCH")
        self.assertTrue(row["protected"])

    def test_refresh_failure_preserves_baseline_and_daily_no_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root/"config").mkdir()
            (root/"config/local_inventory.json").write_text('{"enabled":true,"official_skill_catalog":true}', encoding="utf-8")
            (root/c.STATE).mkdir(parents=True)
            (root/c.STATE/"latest.json").write_text(json.dumps(manifest([])), encoding="utf-8")
            source = c.parse_catalog(tree(), COMMIT, TREE)
            with patch.object(c, "fetch_catalog", side_effect=[source, OSError("private details")]) as fetch:
                first = c.refresh(root, "2026-12-01T03:00:00Z")
                failed = c.refresh(root, "2026-12-02T03:00:00Z")
                idle = c.refresh(root, "2026-12-02T04:00:00Z")
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(first["status"], "OBSERVED")
            self.assertEqual(failed["status"], "PARTIAL")
            self.assertNotIn("private details", str(failed))
            self.assertEqual(idle["status"], "NOT_DUE")
            self.assertEqual(c.catalog_summary(root)["last_complete"], "2026-12-01T03:00:00Z")

    def test_preview_exact_git_blob_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root/"config").mkdir()
            (root/"config/local_inventory.json").write_text('{"enabled":true,"official_skill_catalog":true}', encoding="utf-8")
            (root/c.STATE).mkdir(parents=True)
            data = b"---\nname: pdf\ndescription: sample explanation\n---\nuntrusted directions"
            oid = _git_blob(data)
            source = c.parse_catalog(tree(entry=oid), COMMIT, TREE)
            with patch.object(c, "fetch_catalog", return_value=source):
                c.refresh(root, "2026-12-01T03:00:00Z")
            reply = {"sha": oid, "encoding": "base64", "size": len(data),
                     "content": base64.b64encode(data).decode()}
            with patch.object(c, "_fetch_json", return_value=reply) as fetch:
                output = c.preview(root, NAME)
                fetch.assert_called_once_with(c.API+"/git/blobs/"+oid, 524288)
            self.assertEqual(output["status"], "VERIFIED_ENTRY_DESCRIPTION")
            self.assertFalse(output["executed"])
            self.assertNotIn("untrusted directions", str(output))
            with patch.object(c, "_fetch_json", return_value={**reply, "content": base64.b64encode(b"x"*len(data)).decode()}):
                self.assertEqual(c.preview(root, NAME)["status"], "PARTIAL")

            with patch.object(c, "_fetch_json", side_effect=AssertionError("network")), \
                 patch.object(c, "_atomic", side_effect=AssertionError("write")):
                cached = c.preview(root, NAME, cached=True)
            self.assertEqual(cached["status"], "VERIFIED_ENTRY_DESCRIPTION")
            self.assertEqual(cached["publisher_description"], "sample explanation")
            self.assertTrue(cached["cached"])
            self.assertEqual(cached["last_attempt_status"], "PARTIAL")
            self.assertFalse(cached["executed"])
            self.assertNotIn("untrusted directions", str(cached))
            # A catalogue update must never expose a preview of the old blob.
            with patch.object(c, "fetch_catalog", return_value=c.parse_catalog(tree(), COMMIT, TREE)):
                c.refresh(root, "2026-12-02T03:00:00Z")
            self.assertEqual(c.preview(root, NAME, cached=True)["status"], "NO_MATCHING_PREVIEW")

    def test_cached_catalog_filters_stale_results_without_network_or_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "config").mkdir()
            (root / "config/local_inventory.json").write_text(
                '{"enabled":true,"official_skill_catalog":true}', encoding="utf-8")
            self.assertEqual(c.cached_catalog(root)["status"], "NOT_OBSERVED")
            source = c.parse_catalog(tree(), COMMIT, TREE)
            source["skills"].extend(c.parse_catalog(tree(name="other"), COMMIT, TREE)["skills"])
            with patch.object(c, "fetch_catalog", side_effect=[source, OSError("details")]):
                c.refresh(root, "2026-12-01T03:00:00Z")
                c.refresh(root, "2026-12-02T03:00:00Z")
            with patch.object(c, "_fetch_json", side_effect=AssertionError("network")), \
                 patch.object(c, "_atomic", side_effect=AssertionError("write")):
                result = c.cached_catalog(root, queries=["Pd"], limit=1)
                self.assertTrue(result["catalog_stale"])
                self.assertEqual(result["observed_at"], "2026-12-01T03:00:00Z")
                self.assertEqual(result["last_attempt_status"], "PARTIAL")
                self.assertEqual([s["name"] for s in result["skills"]], [NAME])
                self.assertEqual(result["matched"], 1)
                self.assertEqual(c.cached_catalog(root, limit=1)["matched"], 2)
                self.assertEqual(c.cached_catalog(root, queries=["xyz"])["skills"], [])
                self.assertEqual(c.preview(root, "other", cached=True)["status"], "NO_MATCHING_PREVIEW")

    def test_only_plain_one_line_metadata_can_be_verified(self):
        for bad in ("|", ">-", "!!str x", "&anchor value", "*ref", '"half quote', "summary\n  continued"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                c._description(f"---\nname: pdf\ndescription: {bad}\n---\nbody", NAME)
        self.assertEqual(c._description("---\r\nname: pdf\r\ndescription: 'simple'\r\n---", NAME), "simple")

    def test_disabled_no_network(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(c, "fetch_catalog") as fetch:
            root = Path(directory).resolve()
            self.assertEqual(c.refresh(root)["status"], "DISABLED")
            self.assertEqual(c.preview(root, NAME)["status"], "DISABLED")
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
