import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pti import local_inventory as li


class LocalInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve() / "pti"
        self.home = Path(self.temp.name).resolve() / "home"
        self.root.mkdir()
        self.home.mkdir()
        (self.root/"config").mkdir()
        (self.root/li.POLICY).write_text(json.dumps({"enabled":True,
            "protected_skills":["custom","gone","retired"], "retired_intentionally":["retired"]}),encoding="utf-8")
        self.custom = self.home/".codex/skills/custom/SKILL.md"
        self.custom.parent.mkdir(parents=True)
        self.custom.write_text("---\nname: custom\n---\nold",encoding="utf-8")
        (self.home/".agents/skills").mkdir(parents=True)
        self.registry = {"status":"OBSERVED","skills":[{"name":"custom","scope":"user","enabled":True,
                        "path":str(self.custom),"description":"custom"}],"error_count":0}
    def tearDown(self):
        self.temp.cleanup()
    def observe(self, previous=None):
        with patch.object(li,"_list_registered",return_value=json.loads(json.dumps(self.registry))):
            return li.inventory(self.root,home=self.home,previous=previous)
    def test_registered_and_missing_distinguished(self):
        value=self.observe()
        self.assertEqual(value["summary"]["enabled"],1)
        actions={(r["subject"],r["action"]) for r in value["recommendations"]}
        self.assertIn(("custom","PRESERVE_CUSTOM"),actions)
        self.assertIn(("gone","INVESTIGATE_MISSING"),actions)
        self.assertNotIn(("retired","INVESTIGATE_MISSING"),actions)
        self.assertFalse(value["automatic_update"])
    def test_change_from_real_prior_no_repair(self):
        first=self.observe()
        self.custom.write_text("new content",encoding="utf-8")
        second=self.observe(first)
        self.assertTrue(any(x["action"]=="REVIEW_CONTENT_CHANGE" for x in second["recommendations"]))
        self.assertEqual(self.custom.read_text(encoding="utf-8"),"new content")
    def test_managed_version_move_is_one_review_not_add_and_remove(self):
        def reg(version, repo="tool@market", enabled=True):
            return {"name":"tool:entry","scope":"user","enabled":enabled,
                    "path":f"/cache/{repo}/{version}/skills/entry/SKILL.md",
                    "sha256":"a" if version=="1" else "b", "protected":False,
                    "integrity":"ENTRY_READABLE",
                    "source":{"class":"MANAGED_PLUGIN_CACHE", "identity":repo,
                              "version":version,"rollback":"HOST_MANAGED_ONLY"}}
        old = reg("1")
        new = reg("2")
        result = li.suggestions([new],[],{},{"status":"OBSERVED","skills":[old]})
        self.assertEqual([x["action"] for x in result],["REVIEW_MANAGED_VERSION_CHANGE"])
        self.assertIn("1 -> 2",result[0]["reason"])
        self.assertIn("SHA-256 changed",result[0]["reason"])
        self.assertFalse(result[0]["automatic_change"])
        self.assertEqual(result[0]["rollback"],"HOST_MANAGED_ONLY")
        self.assertEqual((result[0]["before"]["sha256"],result[0]["after"]["sha256"]),("a","b"))
        self.assertEqual(result[0]["managed_identity"],"tool@market")
        # Different provider is a genuine addition/removal, not a relocation.
        result = li.suggestions([reg("2","tool@other")],[],{},{"status":"OBSERVED","skills":[old]})
        self.assertEqual({x["action"] for x in result},{"REVIEW_NEW_REGISTRATION","REVIEW_REMOVED_REGISTRATION"})
        # Duplicate current registrations prevent identity coalescing.
        duplicate = {**new,"path":new["path"]+"-second"}
        result = li.suggestions([new,duplicate],[],{},{"status":"OBSERVED","skills":[old]})
        self.assertNotIn("REVIEW_MANAGED_VERSION_CHANGE",{x["action"] for x in result})
        self.assertIn("REVIEW_DUPLICATE",{x["action"] for x in result})
        for before, after in (([old, old], [new]), ([old], [new, new])):
            result = li.suggestions(after, [], {}, {"status":"OBSERVED", "skills":before})
            self.assertNotIn("REVIEW_MANAGED_VERSION_CHANGE", {x["action"] for x in result})

    def test_managed_same_version_path_move_with_same_hash(self):
        row = {"name":"tool:entry","scope":"user","enabled":True,
               "path":"/old/entry.md","sha256":"unchanged","protected":False,
               "integrity":"ENTRY_READABLE","source":{"class":"MANAGED_PLUGIN_CACHE","identity":"tool@market","version":"1"}}
        new = {**row,"path":"/new/entry.md"}
        result = li.suggestions([new],[],{},{"status":"OBSERVED","skills":[row]})
        self.assertEqual([x["action"] for x in result],["REVIEW_MANAGED_ENTRY_RELOCATED"])
        self.assertIn("SHA-256 unchanged",result[0]["reason"])

    def test_partial_registry_never_missing_alarm(self):
        self.registry["error_count"]=1
        value=self.observe()
        self.assertEqual(value["status"],"PARTIAL")
        self.assertEqual(value["recommendations"],[])
    def test_outside_skill_opaque(self):
        outside=self.root/"SKILL.md"
        outside.write_text("unrelated",encoding="utf-8")
        self.registry["skills"][0]["path"]=str(outside)
        value=self.observe()
        self.assertIsNone(value["skills"][0]["sha256"])
        self.assertIsNone(value["skills"][0]["path"])
        self.assertEqual(value["skills"][0]["integrity"],"UNAVAILABLE_OR_OUT_OF_SCOPE")
    def test_duplicate_enabled_names_review(self):
        self.registry["skills"].append(dict(self.registry["skills"][0]))
        value=self.observe()
        self.assertTrue(any(x["action"]=="REVIEW_DUPLICATE" for x in value["recommendations"]))
    def test_failed_refresh_preserves_complete_baseline(self):
        first=self.observe()
        with patch.object(li,"inventory",return_value=first):
            self.assertEqual(li.refresh(self.root,force=True)["status"],"OBSERVED")
        prior=(self.root/li.STATE/"last-complete.json").read_bytes()
        partial={**first,"status":"PARTIAL","recommendations":[]}
        with patch.object(li,"inventory",return_value=partial):
            self.assertEqual(li.refresh(self.root,force=True)["status"],"PARTIAL")
        self.assertEqual((self.root/li.STATE/"last-complete.json").read_bytes(),prior)
        self.assertEqual(li.manifest_summary(self.root)["status"],"PARTIAL")
    def test_failed_report_cannot_mark_the_day_complete_or_swallow_changes(self):
        first = self.observe()
        first["observed_at"] = "2026-12-27T10:00:00Z"
        with patch.object(li, "inventory", return_value=first):
            li.refresh(self.root, force=True)
        self.custom.write_text("updated entry", encoding="utf-8")
        next_day = "2026-12-28T10:00:00Z"
        updated = self.observe(first)
        updated["observed_at"] = next_day
        directory = self.root / li.STATE
        durable = {p: p.read_bytes() for p in (directory / "latest.json", directory / "last-complete.json")}
        original = li._atomic

        def fail_report(root, path, text):
            if path.name == "maintenance.md":
                raise OSError("report unavailable")
            original(root, path, text)

        with patch.object(li, "inventory", return_value=updated) as probe:
            with patch.object(li, "_atomic", side_effect=fail_report), self.assertRaises(OSError):
                li.refresh(self.root, now=next_day)
            for path, content in durable.items():
                self.assertEqual(path.read_bytes(), content)
            result = li.refresh(self.root, now=next_day)
            self.assertEqual(probe.call_args.kwargs["previous"], first)
            self.assertEqual(probe.call_count, 2)
        self.assertEqual(result["status"], "OBSERVED")
        self.assertIn("REVIEW_CONTENT_CHANGE", (directory / "maintenance.md").read_text(encoding="utf-8"))

    def test_daily_skip(self):
        first=self.observe()
        first["observed_at"]="2026-12-27T10:00:00Z"
        with patch.object(li,"inventory",return_value=first) as probe:
            li.refresh(self.root,now="2026-12-27T10:00:00Z")
            self.assertEqual(li.refresh(self.root,now="2026-12-27T10:30:00Z")["status"],"NOT_DUE")
            self.assertEqual(probe.call_count,1)

    def test_cli_version_supports_desktop_and_standalone_names(self):
        self.assertEqual(li._cli_version("Codex Desktop/1.2.3 (Windows)"), "codex-cli/1.2.3")
        self.assertEqual(li._cli_version("codex-cli/1.2.3"), "codex-cli/1.2.3")
        self.assertIsNone(li._cli_version("unknown (tool/1.2.3)"))

    def test_registry_failure_does_not_hide_previous_complete_observation(self):
        with patch.object(li, "_list_registered", side_effect=OSError("failed")):
            result = li.inventory(self.root, home=self.home)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["recommendations"], [])

    def test_system_only_unlisted_is_observed_without_asking_for_repair(self):
        entry = self.home/".codex/skills/.system/host-only/SKILL.md"
        entry.parent.mkdir(parents=True)
        entry.write_text("host-managed", encoding="utf-8")
        value = self.observe()
        self.assertEqual(value["summary"]["managed_unlisted"], 1)
        self.assertNotIn(str(entry), [r["subject"] for r in value["recommendations"]])

    def test_no_policy_no_probe_and_string_false_cannot_enable_it(self):
        with patch.object(li, "_list_registered") as probe:
            (self.root / li.POLICY).unlink()
            self.assertEqual(li.refresh(self.root)["status"], "DISABLED")
            (self.root / li.POLICY).write_text('{"enabled":"false"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                li.refresh(self.root)
            probe.assert_not_called()

    def test_unsafe_relative_pin_is_rejected_before_reading(self):
        pin = {"url": "https://github.com/test/skills/tree/" + "a"*40 + "/custom",
               "files": {"../private": "a"*40}}
        (self.root/li.POLICY).write_text(json.dumps(
            {"enabled": True, "official_pins": {"custom": pin}}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "INVENTORY_PIN_FILE_REQUIRED"):
            li.read_policy(self.root)


if __name__=="__main__":
    unittest.main()
